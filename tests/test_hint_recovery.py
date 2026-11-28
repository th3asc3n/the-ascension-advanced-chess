"""Regressions for a real middlegame where v1.0.0 returned no hint forever."""
from concurrent.futures import Future
import unittest
from unittest.mock import patch

import chess
import pygame
from test_chess import game
from position_analysis import Analysis, Search, analyse, MATE
from move_advice import hint_text

SCREENSHOT_FEN = "r2q2k1/3p2p1/bp2p3/p1pnN1rp/P1PP2P1/1P2PP1P/3BQ3/R4RK1 w - - 1 21"


class HintRecoveryTests(unittest.TestCase):
    def setUp(self):
        game.board = chess.Board(SCREENSHOT_FEN)
        game.reset_adjudication()
        game.current_menu = "main"
        game.current_puzzle = None
        game.current_game_mode = "Normal Chess"
        game.one_player = True
        game.human_color = chess.WHITE
        game.show_hints = True
        game.flipped = False
        game.hint_analysis = game.hint_signature = None
        game.analysis_pending = None
        game.engine_requested = False
        game.stockfish_engine = None
        game.clear_player_selection()
        # Earlier UI tests may have queued analysis. Drain it before injecting
        # deadlines into the shared Search class so only this test is affected.
        game.analysis_pool.submit(lambda: None).result(timeout=5)
        game.analysis_future = None

    def finished_worker(self, value=None, error=None):
        future = Future()
        if error:
            future.set_exception(error)
        else:
            future.set_result(value)
        game.analysis_request = game.analysis_signature()
        game.analysis_future = future
        game.analysis_pending = None
        return future

    def test_screenshot_position_returns_a_legal_hint_at_normal_budget(self):
        before = game.board.fen()
        result, source = game.analyse_snapshot(game.board, None, "Built-in")
        self.assertIn(result.best_move, game.board.legal_moves)
        self.assertGreater(len(result.candidates), 0)
        self.assertGreater(result.nodes, 0)
        self.assertNotIn("Analyzing", hint_text(game.board, result))
        self.assertEqual(game.board.fen(), before)

    def test_timeout_before_first_tactical_node_keeps_a_labeled_legal_estimate(self):
        before = game.board.fen()
        with patch.object(Search, "check_time", side_effect=TimeoutError):
            result = analyse(game.board, seconds=.5, multipv=3)
        self.assertEqual(result.depth, 0)
        self.assertIn(result.best_move, game.board.legal_moves)
        self.assertEqual(len(result.candidates), 3)
        label = hint_text(game.board, result)
        self.assertIn("Quick estimate:", label)
        self.assertNotIn("Close:", label)
        self.assertNotIn("Analyzing", label)
        self.assertEqual(game.board.fen(), before)

    def test_zero_time_budget_and_black_turn_still_provide_legal_moves(self):
        for board in (game.board, game.board.mirror()):
            before = board.fen()
            result = analyse(board, seconds=0, multipv=3)
            self.assertEqual(result.depth, 0)
            self.assertIn(result.best_move, board.legal_moves)
            self.assertEqual(result.candidates[0].move, result.best_move)
            self.assertEqual(board.fen(), before)

    def test_emergency_estimate_avoids_the_reported_queen_losing_capture(self):
        result = analyse(game.board, seconds=0, multipv=3)
        self.assertNotEqual(result.best_move, chess.Move.from_uci("c4d5"))
        self.assertEqual(result.depth, 0)
        self.assertIn(result.best_move, game.board.legal_moves)

    def test_later_timeout_preserves_last_completed_depth(self):
        board = chess.Board()
        root_count = board.legal_moves.count()
        with patch.object(Search, "negamax", side_effect=[-50] * root_count + [TimeoutError]):
            result = analyse(board, seconds=1, max_depth=4, multipv=3)
        self.assertEqual(result.depth, 1)
        self.assertEqual(result.white_cp, 50)
        self.assertIn(result.best_move, board.legal_moves)
        self.assertNotIn("Quick estimate:", hint_text(board, result))

    def test_multipv_pruning_matches_exhaustive_root_scores(self):
        original = chess.Board("4k3/8/2p5/3r4/8/8/8/3QK3 w - - 0 1")
        for board in (original, original.mirror()):
            search = Search(5)
            search.quiescence_limit = 2
            sign = 1 if board.turn else -1
            scores = []
            for move in list(board.legal_moves):
                board.push(move)
                try:
                    scores.append(-search.negamax(board, 0, -MATE * 2, MATE * 2, 1))
                finally:
                    board.pop()
            result = analyse(board, seconds=5, max_depth=1, multipv=3)
            self.assertEqual(result.depth, 1)
            self.assertEqual([sign * candidate.white_cp for candidate in result.candidates],
                             sorted(scores, reverse=True)[:3])

    def test_worker_failure_finishes_pending_state_with_legal_advice(self):
        self.finished_worker(error=RuntimeError("forced analysis failure"))
        game.poll_analysis()
        self.assertIsNotNone(game.current_hint())
        self.assertIn(game.current_hint().move, game.board.legal_moves)
        self.assertIn("analysis unavailable", game.advantage_source)
        self.assertNotIn("Analyzing", hint_text(game.board, game.hint_analysis))

    def test_empty_completed_result_does_not_leave_analyzing_text(self):
        self.finished_worker((Analysis(160, 0, 0, None), "Built-in"))
        game.poll_analysis()
        self.assertIsNotNone(game.current_hint())
        self.assertIn("Quick estimate:", hint_text(game.board, game.hint_analysis))

    def test_stale_worker_error_cannot_replace_newer_position_state(self):
        self.finished_worker(error=RuntimeError("old failure"))
        game.board.push(next(iter(game.board.legal_moves)))
        game.advantage_cp = 42
        game.advantage_source = "New position"
        game.poll_analysis()
        self.assertEqual(game.advantage_cp, 42)
        self.assertEqual(game.advantage_source, "New position")
        self.assertIsNone(game.hint_analysis)

    def test_selected_knight_legal_markers_work_both_board_orientations(self):
        board_rect, _, size = game.get_layout()
        for flipped in (False, True):
            game.flipped = flipped
            game.selected_square = chess.E5
            game.draw_game()
            for move in game.legal_moves_from(chess.E5):
                rect = game.square_to_rect(move.to_square, board_rect, size)
                if game.board.is_capture(move):
                    count = pygame.mask.from_threshold(game.canvas.subsurface(rect), (230, 80, 80), (1, 1, 1, 255)).count()
                    self.assertGreater(count, 0)
                else:
                    self.assertEqual(tuple(game.canvas.get_at(rect.center))[:3], (55, 140, 220))

    def test_quick_mate_estimate_keeps_correct_mate_distance_and_draws_have_no_hint(self):
        board = chess.Board("7k/5Q2/6K1/8/8/8/8/8 w - - 0 1")
        result = analyse(board, seconds=0)
        self.assertEqual(result.mate, 1)
        board.push(result.best_move)
        self.assertTrue(board.is_checkmate())
        drawn = chess.Board("7k/8/6K1/8/8/8/8/8 w - - 0 1")
        self.assertIsNone(analyse(drawn, seconds=0).best_move)
