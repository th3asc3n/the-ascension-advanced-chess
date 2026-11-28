"""Strength-band boundaries, native UCI targets, saved engine choice and startup."""
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch
import chess
import chess.engine
from test_chess import game
import chess_preferences as preferences
from strength_levels import strength_band, elo_to_slider, training_error_probability
from window_startup import maximize_display


class FakeEngine:
    options = {
        "UCI_Elo": chess.engine.Option("UCI_Elo", "spin", 1320, 1320, 3190, None),
        "UCI_LimitStrength": chess.engine.Option("UCI_LimitStrength", "check", False, None, None, None),
        "Skill Level": chess.engine.Option("Skill Level", "spin", 20, 0, 20, None),
    }

    def __init__(self):
        self.config = {}
        self.id = {"name": "Fixture engine"}

    def configure(self, config):
        self.config.update(config)

    def play(self, board, limit, **kwargs):
        return chess.engine.PlayResult(board.parse_san("e4"), None)

    def analyse(self, board, limit, **kwargs):
        self.analysis_options = kwargs["options"]
        return {"pv": [board.parse_san("e4")], "score": chess.engine.PovScore(chess.engine.Cp(20), chess.WHITE), "depth": 12}

    def quit(self):
        pass


class StrengthTests(unittest.TestCase):
    def setUp(self):
        self.old = game.stockfish_engine, game.stockfish_path, game.engine_requested, game.elo_slider.value
        game.stockfish_engine = FakeEngine()
        game.engine_requested = True
        game.engine_busy = False
        game.board = chess.Board()
        game.current_puzzle = None
        game.current_menu = "main"
        game.reset_adjudication()

    def tearDown(self):
        game.stockfish_engine, game.stockfish_path, game.engine_requested, game.elo_slider.value = self.old

    def test_band_boundaries_match_the_requested_scale(self):
        boundaries = {400: "Beginner", 799: "Beginner", 800: "Novice", 1200: "Intermediate",
                      1600: "Club", 2000: "Expert", 2200: "Candidate Master", 2300: "FIDE Master",
                      2399: "FIDE Master", 2400: "International Master", 2499: "International Master",
                      2500: "Grand Master", 2800: "Grand Master"}
        for elo, label in boundaries.items():
            self.assertEqual(strength_band(elo), label)

    def test_native_target_sent_at_every_supported_band(self):
        for elo in (1320, 1599, 1600, 2000, 2200, 2300, 2400, 2499, 2500, 2600, 2800):
            game.elo_slider.value = elo_to_slider(elo)
            self.assertTrue(game.configure_stockfish_strength())
            self.assertTrue(game.stockfish_engine.config["UCI_LimitStrength"])
            self.assertEqual(game.stockfish_engine.config["UCI_Elo"], elo)
            self.assertIn("native ELO target", game.strength_feedback())

    def test_below_native_floor_never_enables_full_strength_or_skill_escalation(self):
        for elo in (400, 800, 1200, 1319):
            game.elo_slider.value = elo_to_slider(elo)
            self.assertTrue(game.configure_stockfish_strength())
            self.assertTrue(game.stockfish_engine.config["UCI_LimitStrength"])
            self.assertEqual(game.stockfish_engine.config["UCI_Elo"], 1320)
            self.assertEqual(game.stockfish_engine.config["Skill Level"], 0)
            self.assertIn("training estimate", game.strength_feedback())
        errors = [training_error_probability(elo, 1320) for elo in range(400, 1321)]
        self.assertEqual(errors, sorted(errors, reverse=True))
        self.assertEqual(errors[0], .8)
        self.assertEqual(errors[-1], 0)

    def test_training_errors_only_use_legal_moves_and_stop_at_native_floor(self):
        game.elo_slider.value = elo_to_slider(400)
        alternative = chess.Move.from_uci("d2d4")
        with patch.object(game.random, "random", return_value=0), patch.object(game.random, "choice", return_value=alternative):
            self.assertEqual(game.stockfish_move_if_available(), alternative)
        game.elo_slider.value = elo_to_slider(2500)
        with patch.object(game.random, "random", return_value=0), patch.object(game.random, "choice", side_effect=AssertionError("No training noise at native GM target")):
            self.assertEqual(game.stockfish_move_if_available(), chess.Move.from_uci("e2e4"))

    def test_hints_use_full_selected_engine_strength_independently_of_opponent_level(self):
        game.elo_slider.value = elo_to_slider(400)
        result, source = game.analyse_snapshot(chess.Board(), game.stockfish_engine, "Fixture")
        self.assertEqual(source, "Fixture")
        self.assertEqual(result.best_move, chess.Move.from_uci("e2e4"))
        self.assertFalse(game.stockfish_engine.analysis_options["UCI_LimitStrength"])
        self.assertEqual(game.stockfish_engine.analysis_options["Skill Level"], 20)
        game.configure_stockfish_strength()
        self.assertTrue(game.stockfish_engine.config["UCI_LimitStrength"])
        self.assertEqual(game.stockfish_engine.config["UCI_Elo"], 1320)

    def test_extended_scale_preserves_existing_2400_and_saves_grand_master(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            preferences.save_elo(2400, path)
            with patch.object(game, "load_elo", return_value=preferences.load_elo(path)):
                slider = game.EloSlider()
            self.assertEqual(slider.elo(), 2400)
            self.assertAlmostEqual(slider.value, 83.333333333)
            self.assertEqual(slider.title(), "International Master")
            self.assertTrue(preferences.save_elo(2800, path))
            self.assertEqual(preferences.load_elo(path), 2800)
            self.assertFalse(preferences.save_elo(2801, path))

    def test_saved_engine_can_be_replaced_by_basic_and_restored(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            executable = Path(folder).resolve() / "fixture.exe"
            executable.write_text("Fixture only; never executed")
            preferences.save_elo(2400, path)
            preferences.save_engine_path(str(executable), path)
            with patch.object(game, "load_engine_path", return_value=str(executable)), \
                 patch("chess.engine.SimpleEngine.popen_uci", return_value=FakeEngine()), \
                 patch.object(game, "save_engine_path", side_effect=lambda value:preferences.save_engine_path(value,path)), \
                 patch.object(game, "choose_engine_executable_dialog", return_value=str(executable)), \
                 patch.object(game, "update_advantage"):
                self.assertTrue(game.initialize_preferred_engine(force=True))
                self.assertTrue(game.engine_requested)
                game.cycle_engine_mode()
                self.assertFalse(game.engine_requested)
                self.assertIsNone(preferences.load_engine_path(path))
                game.cycle_engine_mode()
                self.assertTrue(game.engine_requested)
                self.assertEqual(preferences.load_engine_path(path), str(executable))
                self.assertEqual(preferences.load_elo(path), 2400)


class StartupTests(unittest.TestCase):
    def test_normal_display_is_maximized_at_startup(self):
        window = SimpleNamespace(maximize=Mock())
        display = SimpleNamespace(get_driver=lambda: "windows")
        self.assertTrue(maximize_display(SimpleNamespace(display=display), lambda: window))
        window.maximize.assert_called_once_with()

    def test_headless_startup_never_opens_or_manipulates_a_native_window(self):
        factory = Mock(side_effect=AssertionError("Native window access during background test"))
        self.assertFalse(maximize_display(SimpleNamespace(display=SimpleNamespace(get_driver=lambda:"dummy")),factory))
        factory.assert_not_called()
        self.assertFalse(game.STARTUP_MAXIMIZED)

    def test_headless_run_does_not_autolaunch_the_user_engine(self):
        with patch.object(game, "start_engine_path") as start:
            self.assertFalse(game.initialize_preferred_engine())
        start.assert_not_called()
