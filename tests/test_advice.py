"""Behavior checks for engine hints, two humans, and seamless opening play."""
from concurrent.futures import Future
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import chess
import chess.engine
import pygame
from test_chess import game
from position_analysis import Analysis, Candidate, analyse
from move_advice import explain_move, hint_text, close_alternatives


class AdviceTests(unittest.TestCase):
    def setUp(self):
        game.board = chess.Board()
        game.move_log = []
        game.reset_adjudication()
        game.current_menu = "main"
        game.current_puzzle = None
        game.current_game_mode = "Normal Chess"
        game.one_player = True
        game.human_color = chess.WHITE
        game.flipped = False
        game.pending_promotion = None
        game.show_hints = True
        game.hint_analysis = game.hint_signature = None
        game.analysis_pending = None
        game.engine_requested = False
        game.stockfish_engine = None
        browser = game.opening_browser
        browser.saved = None
        browser.selected = None
        browser.practice = browser.live = browser.focus = False
        browser.one_player = True
        browser.query = ""
        browser.filter()
        game.clear_player_selection()

    def lesson(self, one_player=True, side=chess.WHITE):
        game.one_player, game.human_color = one_player, side
        browser = game.opening_browser
        browser.enter()
        browser.choose(next(i for i, entry in enumerate(game.opening_catalog.entries)
                            if entry.name == "Italian Game"))
        browser.practice = True
        return browser

    def complete(self, browser):
        while browser.expected_move():
            if not game.one_player or game.board.turn == browser.side:
                self.assertTrue(game.attempt_move(browser.expected_move().from_square,
                                                  browser.expected_move().to_square))
            else:
                browser.auto_reply()

    def install_hint(self, move="e2e4", cp=30):
        item = Candidate(chess.Move.from_uci(move), cp)
        game.hint_analysis = Analysis(cp, 3, 100, item.move, candidates=(item,))
        game.hint_signature = game.analysis_signature()
        return item

    def test_mode_and_side_pairs_have_equal_widths_and_same_rows(self):
        panel = game.get_layout()[1]
        game.layout_buttons(panel)
        for left, right in (("one_player", "two_players"), ("play_white", "play_black")):
            a, b = (next(button.rect for button in game.buttons if button.action == name)
                    for name in (left, right))
            self.assertEqual(a.top, b.top)
            self.assertLessEqual(abs(a.width - b.width), 1)
            self.assertFalse(a.colliderect(b))

    def test_black_flips_and_cpu_plays_white_once(self):
        game.button_action("play_black")
        self.assertTrue(game.flipped)
        self.assertFalse(game.is_human_turn())
        with patch.object(game, "choose_ai_move", return_value=chess.Move.from_uci("e2e4")):
            for _ in range(40):
                game.advance_computer_turn()
        self.assertEqual(len(game.board.move_stack), 1)
        self.assertTrue(game.is_human_turn())
        game.reset_game()
        self.assertTrue(game.flipped)
        game.button_action("play_white")
        self.assertFalse(game.flipped)

    def test_two_people_can_play_both_colors_without_cpu(self):
        game.button_action("two_players")
        with patch.object(game, "make_ai_move") as cpu:
            for uci in ("e2e4", "e7e5", "g1f3", "b8c6"):
                move = chess.Move.from_uci(uci)
                self.assertTrue(game.is_human_turn())
                self.assertTrue(game.attempt_move(move.from_square, move.to_square))
                for _ in range(30):
                    game.advance_computer_turn()
            cpu.assert_not_called()
        self.assertEqual(len(game.board.move_stack), 4)
        self.assertFalse(game.flipped)

    def test_force_cpu_in_two_player_moves_only_once(self):
        game.button_action("two_players")
        with patch.object(game, "choose_ai_move", return_value=chess.Move.from_uci("e2e4")):
            game.button_action("cpu_now")
        with patch.object(game, "make_ai_move") as cpu:
            for _ in range(60):
                game.advance_computer_turn()
            cpu.assert_not_called()
        self.assertEqual(len(game.board.move_stack), 1)
        self.assertTrue(game.attempt_move(chess.E7, chess.E5))

    def test_mode_change_clears_drag_and_pending_promotion(self):
        game.selected_square = chess.E2
        game.dragging = True
        game.pending_promotion = (chess.A7, chess.A8)
        game.button_action("two_players")
        self.assertIsNone(game.selected_square)
        self.assertIsNone(game.pending_promotion)
        self.assertFalse(game.dragging)

    def test_lesson_finishes_into_live_game_for_both_cpu_sides(self):
        for side in chess.COLORS:
            browser = self.lesson(side=side)
            self.complete(browser)
            self.assertTrue(browser.live)
            self.assertFalse(browser.practice)
            self.assertEqual(game.current_menu, "openings")
            count = len(game.board.move_stack)
            if game.board.turn != side:
                with patch.object(game, "choose_ai_move", return_value=next(iter(game.board.legal_moves))):
                    for _ in range(18):
                        game.advance_computer_turn()
            self.assertTrue(game.is_human_turn())
            move = next(iter(game.board.legal_moves))
            self.assertTrue(game.attempt_move(move.from_square, move.to_square))
            self.assertGreater(len(game.board.move_stack), count)
            self.assertEqual(browser.notes_scroll.offset, browser.notes_scroll.maximum)
            final = game.board.fen()
            browser.leave()
            self.assertEqual(game.board.fen(), final)

    def test_two_player_lesson_requires_both_people_and_stays_two_player(self):
        browser = self.lesson(one_player=False)
        with patch.object(game, "make_ai_move") as cpu:
            before = game.board.fen()
            for _ in range(30):
                game.advance_computer_turn()
            self.assertEqual(before, game.board.fen())
            self.complete(browser)
            for _ in range(30):
                game.advance_computer_turn()
            cpu.assert_not_called()
        self.assertTrue(browser.live)
        for _ in range(2):
            move = next(iter(game.board.legal_moves))
            self.assertTrue(game.attempt_move(move.from_square, move.to_square))
        browser.leave()
        self.assertFalse(game.one_player)

    def test_reopening_lesson_preview_does_not_discard_live_game_progress(self):
        browser = self.lesson(one_player=False)
        self.complete(browser)
        for _ in range(2):
            game.make_normal_move(next(iter(game.board.legal_moves)))
        original = game.board.fen()
        browser.leave()
        browser.enter()
        self.assertFalse(browser.live)
        browser.leave()
        self.assertEqual(game.board.fen(), original)

    def test_equal_position_names_an_opening_only_when_current_position_matches(self):
        move = chess.Move.from_uci("g1f3")
        result = Analysis(0, 3, 10, move, candidates=(Candidate(move, 0),))
        self.assertIn("Opening:", hint_text(game.board, result, game.opening_catalog))
        game.board = chess.Board("4k3/8/8/8/8/8/Q7/4K3 w - - 0 1")
        move = next(iter(game.board.legal_moves))
        result = Analysis(0, 3, 10, move, candidates=(Candidate(move, 0),))
        self.assertNotIn("Opening:", hint_text(game.board, result, game.opening_catalog))

    def test_opening_controls_and_search_fit_without_continue_button(self):
        browser = self.lesson()
        panel = game.get_layout()[1]
        browser.layout(panel)
        self.assertNotIn("continue", browser.controls)
        rects = list(browser.controls.values()) + [browser.search_rect, browser.list_scroll.rect,
                                                 browser.notes_scroll.rect]
        for index, rect in enumerate(rects):
            self.assertTrue(panel.contains(rect))
            for other in rects[index + 1:]:
                self.assertFalse(rect.colliderect(other))
        self.assertNotIn("two_players", browser.controls)
        self.assertNotIn("one_player", browser.controls)
        for name, value in (("play_white", False), ("play_black", True)):
            event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                       pos=browser.controls[name].center)
            self.assertTrue(browser.event(event, event.pos))
            self.assertEqual(game.flipped, value)

    def test_current_hint_tracks_turn_and_discards_old_positions(self):
        game.one_player = False
        self.install_hint()
        self.assertIsNotNone(game.current_hint())
        game.show_hints = False
        self.assertIsNone(game.current_hint())
        game.show_hints = True
        game.make_normal_move(chess.Move.from_uci("e2e4"))
        self.assertIsNone(game.current_hint())
        self.install_hint("e7e5", -20)
        self.assertIsNotNone(game.current_hint())

    def test_no_hint_during_cpu_turn_or_finished_game(self):
        self.install_hint()
        game.human_color = chess.BLACK
        self.assertIsNone(game.current_hint())
        game.board = chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
        self.assertIsNone(game.current_hint())

    def test_completed_background_analysis_supplies_hint_and_meter_together(self):
        item = Candidate(chess.Move.from_uci("e2e4"), 35)
        future = Future()
        future.set_result((Analysis(35, 4, 1000, item.move, candidates=(item,)), "Test engine"))
        game.analysis_future = future
        game.analysis_request = game.analysis_signature()
        game.analysis_pending = None
        game.poll_analysis()
        self.assertEqual(game.current_hint(), item)
        self.assertEqual(game.advantage_cp, 35)

    def test_builtin_ranks_candidates_without_inventing_percentages(self):
        result = analyse(game.board, seconds=1, max_depth=1, multipv=3)
        self.assertEqual(len(result.candidates), 3)
        self.assertEqual(result.candidates[0].move, result.best_move)
        self.assertEqual([c.white_cp for c in result.candidates],
                         sorted([c.white_cp for c in result.candidates], reverse=True))
        self.assertTrue(all(c.winning_chance(chess.WHITE) is None for c in result.candidates))
        game.board.push_san("e4")
        result = analyse(game.board, seconds=1, max_depth=1, multipv=3)
        self.assertEqual([c.white_cp for c in result.candidates],
                         sorted([c.white_cp for c in result.candidates]))

    def test_close_alternatives_follow_black_perspective(self):
        game.board.push_san("e4")
        moves = list(game.board.legal_moves)[:3]
        candidates = tuple(Candidate(move, cp) for move, cp in zip(moves, (-70, -55, 50)))
        result = Analysis(-70, 3, 10, moves[0], candidates=candidates)
        self.assertEqual(close_alternatives(game.board, result), [candidates[1]])
        self.assertIn("Close:", hint_text(game.board, result))

    def test_explanations_report_observable_moves(self):
        self.assertIn("occupies the center", explain_move(game.board, chess.Move.from_uci("e2e4")))
        game.board.push_san("e4")
        game.board.push_san("e5")
        reason = explain_move(game.board, chess.Move.from_uci("g1f3"))
        self.assertIn("develops the knight", reason)
        self.assertIn("attacks the pawn on e5", reason)
        self.assertEqual(explain_move(game.board, chess.Move.from_uci("a1a8")), "")

    def test_modeled_win_fill_uses_correct_color_and_draw_is_separate(self):
        candidate = Candidate(chess.Move.from_uci("e2e4"), 25, white_wdl=(200, 700, 100))
        self.assertAlmostEqual(candidate.winning_chance(chess.WHITE), .2)
        self.assertAlmostEqual(candidate.winning_chance(chess.BLACK), .1)
        self.assertIsNone(Candidate(candidate.move, 25, white_wdl=(0, 0, 0)).winning_chance(chess.WHITE))

    def test_real_uci_protocol_returns_pv_wdl_and_restores_play_strength(self):
        stub = Path(__file__).with_name("uci_stub.py")
        engine = chess.engine.SimpleEngine.popen_uci([sys.executable, str(stub)],
                                                     **game.hidden_engine_popen_args())
        try:
            engine.configure({"UCI_LimitStrength": True, "Skill Level": 2})
            result, source = game.analyse_snapshot(chess.Board(), engine, "Protocol test")
            self.assertEqual(source, "Protocol test")
            self.assertEqual(result.best_move, chess.Move.from_uci("e2e4"))
            self.assertEqual(len(result.candidates), 3)
            self.assertEqual(result.candidates[0].pv[1], chess.Move.from_uci("e7e5"))
            self.assertAlmostEqual(result.candidates[0].winning_chance(chess.WHITE), .4)
            # python-chess restores the target playing configuration on the next command.
            played = engine.play(chess.Board(), chess.engine.Limit(time=.01), info=chess.engine.INFO_ALL)
            self.assertIn("limited=True skill=2", played.info.get("string", ""))
        finally:
            engine.quit()


if __name__ == "__main__":
    unittest.main()
