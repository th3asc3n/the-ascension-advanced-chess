"""Regression checks for legal ECO data, lessons, tactical scores and UI bounds."""
import importlib.machinery
import importlib.util
import io
import os
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame
import chess
import chess.engine
import chess.pgn
from opening_catalog import position_key, search_key
from position_analysis import analyse, static_score, meter_value, MATE

loader = importlib.machinery.SourceFileLoader("advanced_game", str(ROOT / "advanced_chess.pyw"))
spec = importlib.util.spec_from_loader(loader.name, loader)
game = importlib.util.module_from_spec(spec)
sys.modules[loader.name] = game
loader.exec_module(game)
catalog = game.opening_catalog


class CatalogTests(unittest.TestCase):
    def test_all_lines_are_legal_and_sorted(self):
        self.assertGreaterEqual(len(catalog.entries), 3800)
        names = [search_key(e.name) for e in catalog.entries]
        self.assertEqual(names, sorted(names))
        for entry in catalog.entries:
            bd = chess.Board()
            for ply, move in enumerate(entry.moves):
                self.assertIn(move, bd.legal_moves, entry.name)
                bd.push(move)
                self.assertEqual(position_key(bd), entry.positions[ply + 1])
            self.assertIn(catalog.entries.index(entry), catalog.named[position_key(bd)])

    def test_search_name_eco_moves_and_accents(self):
        for query in ("sicilian najdorf", "B90", "Nf3", "reti", "grunfeld"):
            self.assertTrue(catalog.search(query), query)
        self.assertEqual(catalog.search("there is no such opening xyz"), [])

    def test_recognition_transposition_and_departure(self):
        canonical, transpose = chess.Board(), chess.Board()
        for san in "d4 d5 c4 e6 Nf3 Nf6 Nc3".split():
            canonical.push_san(san)
        for san in "Nf3 Nf6 c4 e6 Nc3 d5 d4".split():
            transpose.push_san(san)
        self.assertEqual(position_key(canonical), position_key(transpose))
        self.assertEqual(catalog.recognize(canonical), catalog.recognize(transpose))
        self.assertIn("Queen's Gambit", catalog.recognize(transpose).name)
        named = catalog.recognize(canonical)
        canonical.push(next(iter(canonical.legal_moves)))
        self.assertIsNotNone(catalog.recognize(canonical))
        canonical.pop()
        self.assertEqual(catalog.recognize(canonical), named)
        self.assertIsNone(catalog.recognize(chess.Board()))

    def test_position_key_preserves_castling_and_legal_ep(self):
        bd = chess.Board()
        other = bd.copy()
        other.castling_rights = 0
        self.assertNotEqual(position_key(bd), position_key(other))
        for san in "e4 a6 e5 d5".split():
            bd.push_san(san)
        other = bd.copy()
        other.ep_square = None
        self.assertNotEqual(position_key(bd), position_key(other))


class AnalysisTests(unittest.TestCase):
    def test_symmetry_and_perspective(self):
        self.assertEqual(static_score(chess.Board()), 0)
        bd = chess.Board("4k3/8/8/8/8/8/Q7/4K3 w - - 0 1")
        self.assertGreater(static_score(bd), 800)
        self.assertEqual(static_score(bd), -static_score(bd.mirror()))
        self.assertGreater(meter_value(500, chess.WHITE), 0)
        self.assertLess(meter_value(500, chess.BLACK), 0)
        self.assertGreater(meter_value(500, chess.BLACK, False), 0)
        self.assertGreater(meter_value(2000), meter_value(900))
        self.assertLess(meter_value(2000), 1)

    def test_mate_and_draw(self):
        bd = chess.Board("7k/5Q2/6K1/8/8/8/8/8 w - - 0 1")
        result = analyse(bd, seconds=1)
        self.assertIsNotNone(result.best_move)
        bd.push(result.best_move)
        self.assertTrue(bd.is_checkmate())
        self.assertGreater(result.white_cp, MATE - 100)
        self.assertIsNotNone(result.mate)
        for fen in ("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",
                    "7k/8/6K1/8/8/8/8/8 w - - 0 1"):
            self.assertEqual(analyse(chess.Board(fen)).white_cp, 0)

    def test_capture_and_no_board_mutation(self):
        bd = chess.Board("4k3/8/8/8/8/8/q7/R3K3 w Q - 0 1")
        before = bd.fen()
        result = analyse(bd, seconds=.4, max_depth=3)
        self.assertEqual(result.best_move.uci(), "a1a2")
        self.assertEqual(bd.fen(), before)
        self.assertGreater(result.depth, 0)

    def test_quiescence_sees_hanging_queen(self):
        # White can win a rook with Qxd5, but c6xd5 would lose the queen.
        bd = chess.Board("4k3/8/2p5/3r4/8/8/8/3QK3 w - - 0 1")
        result = analyse(bd, seconds=.8, max_depth=1)
        self.assertNotEqual(result.best_move, chess.Move.from_uci("d1d5"))

    def test_automatic_draws(self):
        bd = chess.Board()
        for _ in range(4):
            for san in "Nf3 Nf6 Ng1 Ng8".split():
                bd.push_san(san)
        self.assertEqual(analyse(bd).white_cp, 0)


class InterfaceTests(unittest.TestCase):
    def setUp(self):
        game.reset_adjudication()
        game.current_menu = "main"
        game.current_puzzle = None
        game.current_game_mode = "Normal Chess"
        game.board = chess.Board()
        game.move_log = []
        game.one_player = True
        game.human_color = chess.WHITE
        game.opening_browser.saved = None
        game.opening_browser.practice = False
        game.opening_browser.live = False
        game.opening_browser.one_player = True
        game.opening_browser.selected = None
        game.move_history.signature = None

    def choose_italian(self):
        browser = game.opening_browser
        index = next(i for i, e in enumerate(catalog.entries) if e.name == "Italian Game")
        browser.choose(index)
        return browser

    def test_main_panel_no_overlap_and_history_below_exit(self):
        _, panel, _ = game.get_layout()
        game.layout_buttons(panel)
        rects = [b.rect for b in game.buttons if b.rect.width]
        rects += [game.sound_volume_slider.rect, game.elo_slider.rect,
                  game.move_history.toggle_rect, game.move_history.copy_rect,
                  game.move_history.scroll.rect]
        for i, rect in enumerate(rects):
            self.assertTrue(panel.contains(rect), rect)
            for other in rects[i + 1:]:
                self.assertFalse(rect.colliderect(other), (rect, other))
        exit_rect = next(b.rect for b in game.buttons if b.action == "exit")
        self.assertGreater(game.move_history.toggle_rect.top, exit_rect.bottom)
        self.assertEqual(game.move_history.scroll.rect.height, 54)

    def test_search_accepts_clipboard_paste(self):
        browser = game.opening_browser
        browser.query = ""
        browser.focus = True
        paste = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_v, mod=pygame.KMOD_CTRL)
        with patch("pygame.scrap.get_text", return_value="Italian\nGame"):
            self.assertTrue(browser.event(paste, (0, 0)))
        self.assertEqual(browser.query, "Italian Game")
        self.assertTrue(browser.results)
        self.assertTrue(all(all(word in catalog.entries[i].name.casefold()
                                for word in ("italian", "game")) for i in browser.results))
        browser.focus = False

    def test_opening_preview_practice_both_sides_and_navigation(self):
        browser = game.opening_browser
        browser.enter()
        self.choose_italian()
        for side in chess.COLORS:
            browser.side = side
            browser.practice = True
            browser.seek(0)
            while browser.expected_move():
                move = browser.expected_move()
                if game.board.turn == side:
                    self.assertTrue(browser.attempt(move))
                else:
                    browser.auto_reply()
            self.assertEqual(tuple(game.board.move_stack), browser.entry.moves)
            browser.seek(2)
            self.assertEqual(len(game.board.move_stack), 2)
            browser.seek(0)
            self.assertEqual(game.board.fen(), chess.STARTING_FEN)
        browser.leave()

    def test_wrong_move_and_restore_original_game(self):
        game.board.push_san("d4")
        game.move_log = ["d4"]
        original = game.board.fen()
        browser = game.opening_browser
        browser.enter()
        self.choose_italian()
        browser.practice = True
        self.assertFalse(browser.attempt(chess.Move.from_uci("a2a3")))
        self.assertEqual(browser.ply, 0)
        browser.leave()
        self.assertEqual(game.board.fen(), original)
        self.assertEqual(game.move_log, ["d4"])

    def test_continue_selected_side(self):
        browser = game.opening_browser
        browser.enter()
        self.choose_italian()
        browser.side = chess.BLACK
        browser.seek(3)
        browser.leave(keep=True)
        self.assertEqual(len(game.board.move_stack), 3)
        self.assertEqual(game.human_color, chess.BLACK)
        self.assertTrue(game.flipped)

    def test_history_pgn_replays_and_scrolls(self):
        for san in "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O".split():
            game.board.push_san(san)
        history = game.move_history
        history.layout(game.get_layout()[1])
        history.refresh(game.board)
        self.assertGreater(history.scroll.offset, 0)
        self.assertEqual(history.rows[0], [1, "e4", "e5"])
        pgn = history.pgn(game.board)
        parsed = chess.pgn.read_game(io.StringIO(pgn))
        self.assertEqual(tuple(parsed.mainline_moves()), tuple(game.board.move_stack))

    def test_history_custom_start_keeps_fen(self):
        bd = chess.Board("4k3/8/8/8/8/8/p7/4K3 b - - 0 17")
        bd.push_san("a1=Q+")
        exported = game.move_history.pgn(bd)
        parsed = chess.pgn.read_game(io.StringIO(exported))
        self.assertEqual(parsed.board().fen(), bd.root().fen())
        self.assertEqual(parsed.end().board().fen(), bd.fen())

    def test_undo_pending_cpu_and_puzzle_progress(self):
        game.board.push_san("e4")
        game.move_log = ["e4"]
        game.undo_move()
        self.assertEqual(len(game.board.move_stack), 0)
        for san in "e4 e5 Nf3".split():
            game.board.push_san(san)
        game.move_log = ["e4", "e5", "Nf3"]
        game.undo_move()
        self.assertEqual(len(game.board.move_stack), 2)
        game.current_puzzle = {"type": "Mate in 2", "rating": 1000}
        game.puzzle_progress = 2
        game.undo_move()
        self.assertEqual(game.puzzle_progress, 0)

    def test_force_cpu_on_human_turn(self):
        game.elo_slider.value = 0
        game.button_action("cpu_now")
        self.assertEqual(len(game.board.move_stack), 1)

    def test_uci_native_limits_and_restore(self):
        class FakeEngine:
            options = {
                "UCI_LimitStrength": chess.engine.Option("UCI_LimitStrength", "check", False, None, None, None),
                "UCI_Elo": chess.engine.Option("UCI_Elo", "spin", 2000, 1500, 3000, None),
                "Skill Level": chess.engine.Option("Skill Level", "spin", 20, 0, 20, None),
            }
            config = {}
            def configure(self, options):
                self.config.update(options)
        fake = FakeEngine()
        game.stockfish_engine = fake
        try:
            game.elo_slider.value = 80
            game.configure_stockfish_strength()
            self.assertTrue(fake.config["UCI_LimitStrength"])
            game.elo_slider.value = 10
            game.configure_stockfish_strength()
            self.assertTrue(fake.config["UCI_LimitStrength"])
            self.assertEqual(fake.config["UCI_Elo"], 1500)
            self.assertEqual(fake.config["Skill Level"], 0)
        finally:
            game.stockfish_engine = None

    def test_stale_analysis_is_discarded(self):
        from concurrent.futures import Future
        from position_analysis import Analysis
        future = Future()
        future.set_result((Analysis(800, 4, 100, None), "stale"))
        game.analysis_request = game.analysis_signature()
        game.board.push_san("e4")
        game.analysis_future = future
        game.analysis_pending = None
        game.advantage_cp = 17
        game.poll_analysis()
        self.assertEqual(game.advantage_cp, 17)

    def test_render_states(self):
        game.current_menu = "main"
        game.draw_game()
        pygame.image.save(game.canvas, str(ROOT / "verification" / "main.png"))
        browser = game.opening_browser
        browser.enter()
        self.choose_italian()
        browser.seek(3)
        game.draw_game()
        pygame.image.save(game.canvas, str(ROOT / "verification" / "openings.png"))
        browser.leave()


if __name__ == "__main__":
    try:
        unittest.main(verbosity=2)
    finally:
        game.analysis_pool.shutdown(wait=True, cancel_futures=True)
        pygame.quit()
