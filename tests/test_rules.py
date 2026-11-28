"""Automatic draw adjudication with no added controls or clocks."""
import io
import unittest
from concurrent.futures import Future

import chess
import chess.pgn
from test_chess import game
from chess_rules import automatic_result, proven_dead_position


class RulesTests(unittest.TestCase):
    def setUp(self):
        self.position()

    def position(self, fen=chess.STARTING_FEN):
        game.reset_adjudication()
        game.board = chess.Board(fen)
        self.assertTrue(game.board.is_valid(), fen)
        game.one_player = False
        game.human_color = chess.WHITE
        game.current_menu = "main"
        game.current_game_mode = "Normal Chess"
        game.current_puzzle = None
        game.pending_promotion = None
        game.game_over_sound_played = False
        game.selected_square = None
        game.dragging = False
        game.move_log = []
        game.last_move = None
        game.update_message()

    def play(self, text):
        for san in text.split():
            self.assertTrue(game.make_normal_move(game.board.parse_san(san)), san)

    def attempt(self, uci):
        move = chess.Move.from_uci(uci)
        return game.attempt_move(move.from_square, move.to_square)

    def assert_locked(self):
        before = game.board.fen()
        moves = list(game.board.legal_moves)
        self.assertTrue(moves)
        move = moves[0]
        self.assertFalse(game.is_human_turn())
        self.assertFalse(game.attempt_move(move.from_square, move.to_square))
        self.assertFalse(game.make_normal_move(move))
        game.make_ai_move()
        game.button_action("cpu_now")
        game.pending_promotion = (move.from_square, move.to_square)
        game.promote_to(chess.QUEEN)
        self.assertIsNone(game.pending_promotion)
        self.assertEqual(game.board.fen(), before)

    def test_threefold_ends_automatically(self):
        self.play("Nf3 Nf6 Ng1 Ng8 " * 2)
        self.assertIn("threefold repetition", game.message)
        self.assertIn("automatic", game.message)
        self.assertEqual(game.game_result().pgn, "1/2-1/2")
        self.assertEqual(len(game.board.move_stack), 8)
        self.assert_locked()

    def test_future_third_occurrence_does_not_end_early(self):
        self.play("Nf3 Nf6 Ng1 Ng8 Nf3 Nf6 Ng1")
        self.assertTrue(game.board.can_claim_threefold_repetition())
        self.assertFalse(game.board.is_repetition(3))
        self.assertIsNone(game.game_result())
        self.assertTrue(self.attempt("f6g8"))
        self.assertEqual(len(game.board.move_stack), 8)
        self.assertIn("threefold", game.message)

    def test_two_occurrences_do_not_draw(self):
        self.play("Nf3 Nf6 Ng1 Ng8")
        self.assertIsNone(game.game_result())
        self.assertTrue(game.is_human_turn())

    def test_repetition_distinguishes_castling_rights(self):
        self.position("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
        self.play("Rh2 Rh7 Rh1 Rh8 " * 2)
        self.assertFalse(game.board.is_repetition(3))
        self.assertIsNone(game.game_result())

    def test_repetition_distinguishes_legal_en_passant(self):
        self.position("4k1n1/8/8/3pP3/8/8/8/4K1N1 w - d6 0 1")
        self.play("Nf3 Nf6 Ng1 Ng8 " * 2)
        self.assertFalse(game.board.is_repetition(3))
        self.assertIsNone(game.game_result())
        self.play("Nf3")
        self.assertIn("threefold", game.message)

    def test_fivefold_imported_position_reports_specific_rule(self):
        for san in ("Nf3 Nf6 Ng1 Ng8 " * 4).split():
            game.board.push_san(san)
        game.update_message()
        self.assertIn("fivefold", game.message)
        self.assert_locked()

    def test_fifty_moves_is_automatic(self):
        self.position("7k/8/8/8/8/8/R7/K7 w - - 100 51")
        self.assertIn("50-move", game.message)
        self.assertIn("automatic", game.message)
        self.assert_locked()

    def test_fifty_moves_only_after_completed_move(self):
        self.position("7k/8/8/8/8/8/R1P5/K7 w - - 99 50")
        self.assertTrue(game.board.can_claim_fifty_moves())
        self.assertIsNone(game.game_result())
        self.assertTrue(self.attempt("a2a3"))
        self.assertEqual(game.board.halfmove_clock, 100)
        self.assertEqual(game.board.peek().uci(), "a2a3")
        self.assertIn("50-move", game.message)
        self.assert_locked()

    def test_pawn_move_and_capture_reset_fifty_move_counter(self):
        self.position("7k/8/8/8/8/8/R1P5/K7 w - - 99 50")
        self.assertTrue(self.attempt("c2c3"))
        self.assertEqual(game.board.halfmove_clock, 0)
        self.assertIsNone(game.game_result())
        self.position("7k/b7/8/8/8/8/R7/K7 w - - 99 50")
        self.assertTrue(self.attempt("a2a7"))
        self.assertEqual(game.board.halfmove_clock, 0)
        self.assertIsNone(game.game_result())

    def test_seventyfive_imported_position_is_automatic(self):
        self.position("7k/8/8/8/8/8/R7/K7 w - - 150 76")
        self.assertIn("75-move", game.message)
        self.assert_locked()

    def test_checkmate_precedes_fifty_and_seventyfive_draws(self):
        for counter in (100, 150):
            self.position(f"7k/6Q1/6K1/8/8/8/8/8 b - - {counter} 75")
            self.assertEqual(game.game_result().pgn, "1-0")
            self.assertEqual(game.message, "Checkmate. White wins.")
        self.position("7k/5Q2/6K1/8/8/8/8/8 w - - 99 50")
        self.assertTrue(self.attempt("f7g7"))
        self.assertEqual(game.board.halfmove_clock, 100)
        self.assertEqual(game.game_result().pgn, "1-0")

    def test_insufficient_material_blocks_input(self):
        self.position("7k/8/8/8/8/8/8/K7 w - - 0 1")
        self.assertIn("insufficient material", game.message)
        self.assert_locked()

    def test_locked_pawn_dead_position_and_mirror(self):
        bd = chess.Board("7k/8/8/p1p1p1p1/P1P1P1P1/8/8/K7 w - - 0 1")
        for position in (bd, bd.mirror()):
            self.position(position.fen())
            self.assertTrue(proven_dead_position(game.board))
            self.assertIn("dead position", game.message)
            self.assertEqual(game.terminal_score(game.board), 0)
            self.assert_locked()

    def test_breakable_positions_are_not_falsely_drawn(self):
        for fen in ("7k/8/8/p7/P7/8/8/K7 w - - 0 1",
                    "7k/8/8/8/8/8/1P6/K7 w - - 0 1",
                    "7k/8/8/8/8/8/8/KNN5 w - - 0 1"):
            self.position(fen)
            self.assertFalse(proven_dead_position(game.board), fen)
            self.assertIsNone(game.game_result())

    def test_undo_reopens_automatic_draw(self):
        self.play("Nf3 Nf6 Ng1 Ng8 " * 2)
        game.undo_move()
        self.assertIsNone(game.game_result())
        self.assertTrue(game.is_human_turn())
        self.assertTrue(self.attempt("f6h5"))
        self.assertIsNone(game.game_result())

    def test_new_game_clears_result(self):
        self.play("Nf3 Nf6 Ng1 Ng8 " * 2)
        game.reset_game()
        self.assertIsNone(game.game_result())
        self.assertEqual(game.board.fen(), chess.STARTING_FEN)

    def test_opening_study_restores_previous_final_result(self):
        self.play("Nf3 Nf6 Ng1 Ng8 " * 2)
        original = game.board.fen()
        game.opening_browser.enter()
        index = next(i for i,e in enumerate(game.opening_catalog.entries) if e.name == "Italian Game")
        game.opening_browser.choose(index)
        self.assertIsNone(game.game_result())
        game.opening_browser.leave()
        self.assertEqual(game.board.fen(), original)
        self.assertIn("threefold", game.game_result().reason)
        self.assert_locked()

    def test_pgn_records_completed_repetition_and_result(self):
        self.play("Nf3 Nf6 Ng1 Ng8 " * 2)
        exported = game.move_history.pgn(game.board, game.game_result())
        parsed = chess.pgn.read_game(io.StringIO(exported))
        self.assertEqual(parsed.headers["Result"], "1/2-1/2")
        self.assertEqual(tuple(parsed.mainline_moves()), tuple(game.board.move_stack))
        self.assertEqual(len(tuple(parsed.mainline_moves())), 8)

    def test_final_meter_ignores_stale_worker(self):
        from position_analysis import Analysis
        old_signature = game.analysis_signature()
        self.play("Nf3 Nf6 Ng1 Ng8 " * 2)
        future = Future()
        future.set_result((Analysis(900, 4, 500, None), "old position"))
        game.analysis_request = old_signature
        game.analysis_future = future
        game.analysis_pending = None
        game.poll_analysis()
        self.assertEqual(game.advantage_cp, 0)
        self.assertEqual(game.advantage_display, 0)
        self.assertEqual(game.advantage_source, "Final position")

    def test_no_added_controls_and_full_width_force_cpu(self):
        actions = {b.action for b in game.buttons}
        self.assertFalse(actions & {"controls_menu", "claim_draw", "clock_preset", "resign", "offer_draw", "accept_draw", "decline_draw"})
        self.assertEqual(game.game_clock.mode, "Off")
        self.assertFalse(hasattr(game, "request_draw_claim"))
        _, panel, _ = game.get_layout()
        game.layout_buttons(panel)
        force = next(b for b in game.buttons if b.action == "cpu_now")
        self.assertEqual(force.rect.width, panel.width - 36)

    def test_external_engine_is_launched_without_console(self):
        import os, subprocess
        if os.name == "nt":
            self.assertEqual(game.hidden_engine_popen_args()["creationflags"], subprocess.CREATE_NO_WINDOW)

    def test_lesson_practice_cannot_continue_after_a_draw(self):
        from unittest.mock import patch
        self.play("Nf3 Nf6 Ng1 Ng8 " * 2)
        drawn = game.board.copy()
        browser = game.opening_browser
        browser.enter()
        browser.choose(next(i for i,e in enumerate(game.opening_catalog.entries) if e.name == "Italian Game"))
        game.board = drawn
        browser.practice = True
        browser.side = chess.BLACK
        with patch.object(browser, "seek") as seek:
            browser.auto_reply()
            seek.assert_not_called()
        self.assertFalse(browser.attempt(chess.Move.from_uci("e2e4")))
        browser.leave()


class CoreRulesTests(unittest.TestCase):
    setUp = RulesTests.setUp
    position = RulesTests.position
    play = RulesTests.play
    attempt = RulesTests.attempt
    assert_locked = RulesTests.assert_locked

    def test_core_castling_and_lost_rights(self):
        bare = "r3k2r/8/8/8/8/8/8/R3K2R"
        self.position(bare + " w KQkq - 0 1")
        self.assertTrue(self.attempt("e1g1"))
        self.assertEqual(game.board.piece_at(chess.F1), chess.Piece(chess.ROOK, chess.WHITE))
        self.position(bare + " b KQkq - 0 1")
        self.assertTrue(self.attempt("e8c8"))
        self.assertEqual(game.board.piece_at(chess.D8), chess.Piece(chess.ROOK, chess.BLACK))
        self.position(bare + " w KQkq - 0 1")
        self.play("Rh2 Rh7 Rh1 Rh8")
        self.assertFalse(self.attempt("e1g1"))
        self.position(bare + " w KQkq - 0 1")
        self.play("Kf1 Kf8 Ke1 Ke8")
        self.assertFalse(self.attempt("e1c1"))

    def test_core_castling_cannot_cross_or_enter_check(self):
        for fen in ("4kr2/8/8/8/8/8/8/R3K2R w KQ - 0 1",
                    "4r1k1/8/8/8/8/8/8/R3K2R w KQ - 0 1",
                    "4k1r1/8/8/8/8/8/8/R3K2R w KQ - 0 1"):
            self.position(fen)
            self.assertFalse(self.attempt("e1g1"))

    def test_core_en_passant_capture_expiry_and_pin(self):
        self.play("e4 a6 e5 d5")
        self.assertTrue(self.attempt("e5d6"))
        self.assertIsNone(game.board.piece_at(chess.D5))
        self.position()
        self.play("e4 a6 e5 d5 h3 h6")
        self.assertFalse(self.attempt("e5d6"))
        self.position("4k3/3p4/8/r3P2K/8/8/8/8 b - - 0 1")
        self.assertTrue(self.attempt("d7d5"))
        self.assertFalse(self.attempt("e5d6"))

    def test_core_all_promotions_both_colors_and_capture(self):
        for fen, uci, square, color in (
            ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1", "a7a8", chess.A8, chess.WHITE),
            ("4k3/8/8/8/8/8/p7/4K3 b - - 0 1", "a2a1", chess.A1, chess.BLACK),
            ("r6k/1P6/8/8/8/8/8/4K3 w - - 0 1", "b7a8", chess.A8, chess.WHITE),
        ):
            for ptype in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT):
                self.position(fen)
                self.assertTrue(self.attempt(uci))
                game.promote_to(ptype)
                self.assertEqual(game.board.piece_at(square), chess.Piece(ptype, color))

    def test_core_checks_pins_and_stalemate(self):
        self.position("4r1k1/8/8/8/8/8/4R3/4K3 w - - 0 1")
        self.assertFalse(self.attempt("e2f2"))
        self.assertTrue(self.attempt("e2e8"))
        self.position("4r1k1/8/8/8/8/8/P7/4K3 w - - 0 1")
        self.assertFalse(self.attempt("a2a3"))
        self.assertTrue(self.attempt("e1d1"))
        self.position("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
        self.assertIn("stalemate", game.message)
        self.assertFalse(self.attempt("h8h7"))


