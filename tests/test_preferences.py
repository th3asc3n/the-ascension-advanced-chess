"""Portable difficulty persistence and coherent UCI game identities."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

import chess
import chess.engine
import pygame
from test_chess import game
import chess_preferences as preferences


class PreferencesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "settings.json"

    def test_missing_and_malformed_file_use_default(self):
        self.assertEqual(preferences.load_elo(self.path), 900)
        self.path.write_text("not JSON")
        self.assertEqual(preferences.load_elo(self.path), 900)
        self.path.write_text('[2400]')
        self.assertEqual(preferences.load_elo(self.path), 900)

    def test_selected_2400_survives_reload(self):
        self.assertTrue(preferences.save_elo(2400, self.path))
        self.assertEqual(preferences.load_elo(self.path), 2400)

    def test_every_saved_integer_level_round_trips_without_float_drift(self):
        values = range(400, 2801)
        with patch.object(game, "load_elo", side_effect=values):
            for value in values:
                self.assertEqual(game.EloSlider().elo(), value)

    def test_invalid_values_do_not_become_ratings(self):
        for value in (True, None, "2400", -1, 9999, float("nan")):
            self.path.write_text(json.dumps({"elo": value}))
            self.assertEqual(preferences.load_elo(self.path), 900)
            self.assertFalse(preferences.save_elo(value, self.path))

    def test_other_settings_are_preserved_and_utf8_bom_is_accepted(self):
        self.path.write_text(json.dumps({"elo": 900, "future": "keep"}), encoding="utf-8-sig")
        self.assertTrue(preferences.save_elo(1800, self.path))
        self.assertEqual(json.loads(self.path.read_text()), {"elo": 1800, "future": "keep"})

    def test_failed_atomic_replace_preserves_old_file(self):
        preferences.save_elo(2400, self.path)
        with patch.object(preferences.os, "replace", side_effect=PermissionError("fixture")):
            self.assertFalse(preferences.save_elo(1400, self.path))
        self.assertEqual(preferences.load_elo(self.path), 2400)
        self.assertEqual(list(self.path.parent.glob(".settings-*.tmp")), [])

    @unittest.skipUnless(sys.platform == "win32", "Windows portable layout")
    def test_frozen_portable_settings_live_beside_executable(self):
        with patch.object(sys, "frozen", True, create=True), \
             patch.object(sys, "executable", str(self.path.parent / "The Ascension Advanced Chess.exe")):
            self.assertEqual(preferences.settings_path(), self.path)

    def test_slider_click_and_release_save_and_new_slider_restores(self):
        old_rect, old_value = game.elo_slider.rect.copy(), game.elo_slider.value
        try:
            game.elo_slider.rect = pygame.Rect(0, 0, 200, 18)
            with patch.object(game, "save_elo", side_effect=lambda value: preferences.save_elo(value, self.path)):
                game.elo_slider.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(200, 9)))
                self.assertEqual(preferences.load_elo(self.path), 2800)
                game.elo_slider.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=(40, 9)))
                game.elo_slider.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=(40, 9)))
                self.assertEqual(preferences.load_elo(self.path), 880)
            with patch.object(game, "load_elo", side_effect=lambda: preferences.load_elo(self.path)):
                restored = game.EloSlider()
                self.assertEqual(restored.elo(), 880)
        finally:
            game.elo_slider.rect, game.elo_slider.value = old_rect, old_value
            game.elo_slider.dragging = False

    def test_exit_action_saves_last_selection(self):
        old = game.elo_slider.value
        game.elo_slider.value = game.elo_to_slider(2400)
        try:
            with patch.object(game, "save_elo", side_effect=lambda value: preferences.save_elo(value, self.path)), \
                 patch.object(game, "stop_stockfish"), patch("pygame.quit"), \
                 patch("sys.exit", side_effect=SystemExit):
                with self.assertRaises(SystemExit):
                    game.button_action("exit")
            self.assertEqual(preferences.load_elo(self.path), 2400)
        finally:
            game.elo_slider.value = old


class EngineContextTests(unittest.TestCase):
    def setUp(self):
        game.analysis_pending = None
        game.analysis_pool.submit(lambda: None).result(timeout=5)
        game.analysis_future = None
        game.board = chess.Board()
        game.reset_adjudication()
        game.engine_requested = True
        game.engine_busy = False
        game.stockfish_engine = None
        game.elo_slider.value = 100
        game.current_menu = "main"
        game.current_puzzle = None

    def tearDown(self):
        game.stockfish_engine = None
        game.engine_requested = False

    def test_analysis_and_play_share_context_and_new_game_changes_it(self):
        class Engine:
            options = {}
            contexts = []
            def analyse(self, board, limit, **kwargs):
                self.contexts.append(kwargs["game"])
                move = next(iter(board.legal_moves))
                return {"pv": [move], "score": chess.engine.PovScore(chess.engine.Cp(0), board.turn), "depth": 1}
            def play(self, board, limit, **kwargs):
                self.contexts.append(kwargs["game"])
                return chess.engine.PlayResult(next(iter(board.legal_moves)), None)
        engine = Engine()
        game.stockfish_engine = engine
        old = game.rules
        old_signature = game.analysis_signature()
        game.analyse_snapshot(game.board.copy(), engine, "fixture")
        game.stockfish_move_if_available()
        with patch.object(game, "update_advantage"):
            game.reset_game()
        self.assertIsNot(game.rules, old)
        self.assertNotEqual(game.analysis_signature(), old_signature)
        game.analyse_snapshot(game.board.copy(), engine, "fixture")
        game.stockfish_move_if_available()
        self.assertEqual(engine.contexts, [old, old, game.rules, game.rules])

    def test_failed_configuration_is_not_reported_as_ready(self):
        class Engine:
            options = {"Hash": chess.engine.Option("Hash", "spin", 16, 1, 64, None)}
            def configure(self, options):
                raise RuntimeError("fixture configuration failure")
            def quit(self):
                pass
        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory) / "fixture.exe"
            executable.touch()
            with patch("chess.engine.SimpleEngine.popen_uci", return_value=Engine()):
                self.assertFalse(game.start_engine_path(str(executable)))
        self.assertIsNone(game.stockfish_engine)
        self.assertIn("configuration failure", game.engine_last_error)

    def test_play_does_not_continue_after_configuration_failure(self):
        class Engine:
            options = {"Hash": chess.engine.Option("Hash", "spin", 16, 1, 64, None)}
            def configure(self, options):
                raise RuntimeError("fixture")
            def play(self, *args, **kwargs):
                raise AssertionError("Engine must not play after rejected settings")
            def quit(self):
                pass
        game.stockfish_engine = Engine()
        self.assertIsNone(game.stockfish_move_if_available())
        self.assertFalse(game.engine_requested)
