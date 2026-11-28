import json
from pathlib import Path
import unittest
from unittest.mock import patch
import chess
import chess.variant
import pygame
from test_chess import game, ROOT
from puzzle_training import prove, lines, PuzzleSession
from game_clock import GameClock
from chess_variants import VARIANTS, TRAINING, create, engine_supports
from chess_rules import automatic_result
from position_analysis import terminal_score, Search, MATE


class ClockTests(unittest.TestCase):
    def setUp(self):
        self.time = 0
        self.clock = GameClock(now=lambda: self.time)

    def test_default_off_and_countdown_increment(self):
        c = self.clock
        self.assertEqual(c.mode, "Off")
        self.assertFalse(c.space(True))
        c.set_mode("Auto", True)
        c.space(True)
        self.time = 12
        c.moved(False)
        self.assertEqual(c.seconds(True), 593)
        self.time = 22
        self.assertEqual(c.seconds(False), 590)
        self.assertEqual(c.label(False), "09:50")
        c.space(False)
        self.time = 100
        self.assertEqual(c.seconds(False), 590)
        c.space(False)
        self.time = 110
        self.assertEqual(c.seconds(False), 580)

    def test_manual_clock_counts_until_space_then_switches_once(self):
        c = self.clock
        c.set_mode("Manual", True)
        c.space(True)
        self.time = 10
        c.moved(False)
        self.time = 15
        self.assertEqual(c.seconds(True), 585)
        self.assertEqual(c.seconds(False), 600)
        c.space(False)
        self.assertEqual(c.seconds(True), 590)
        self.assertFalse(c.running)
        self.time = 20
        self.assertEqual(c.seconds(False), 595)

    def test_no_increment_after_mate_and_timeout_freezes(self):
        c = self.clock
        c.set_mode("Auto", True)
        c.space(True)
        self.time = 5
        c.moved(False, finished=True)
        self.assertEqual(c.seconds(True), 595)
        self.assertIsNone(c.running)
        c.reset()
        c.space(True)
        self.time = 606
        c.settle()
        self.assertTrue(c.flagged)
        self.assertFalse(c.space(True))
        self.assertEqual(c.seconds(True), 0)

    def test_undo_restores_both_times_and_active_side(self):
        c = self.clock
        c.set_mode("Auto", True)
        c.space(True)
        self.time = 10
        c.record()
        c.moved(False)
        self.time = 20
        c.undo(1)
        self.assertTrue(c.running)
        self.assertEqual(c.seconds(True), 590)
        self.assertEqual(c.seconds(False), 600)


class PuzzleProofTests(unittest.TestCase):
    def test_every_shipped_puzzle_and_all_defenses_and_finishes(self):
        totals = {"keys": 0, "lines": 0}
        self.assertGreaterEqual(len(game.PUZZLES), 40)
        for puzzle in game.PUZZLES:
            root = chess.Board(puzzle["fen"])
            proof = prove(puzzle["fen"], puzzle["type"])
            self.assertTrue(proof, puzzle["name"])
            for key, branches in proof.items():
                totals["keys"] += 1
                board = root.copy()
                board.push_uci(key)
                if puzzle["type"] == "Mate in 2":
                    self.assertEqual(set(branches), {m.uci() for m in board.legal_moves})
                else:
                    self.assertTrue(board.is_checkmate())
            for line in lines(puzzle):
                totals["lines"] += 1
                session = PuzzleSession(puzzle)
                board = root.copy()
                for index, token in enumerate(line):
                    move = chess.Move.from_uci(token)
                    if index % 2 == 0:
                        self.assertTrue(session.accepted(board, move))
                    self.assertIn(move, board.legal_moves)
                    session.played.append(token)
                    board.push(move)
                self.assertTrue(board.is_checkmate())
        (ROOT / "verification" / "puzzle-proof-totals.json").write_text(json.dumps(totals), encoding="utf-8")

    def test_reported_position_accepts_each_mating_move(self):
        puzzle = next(p for p in game.PUZZLES if p["name"] == "Three Mating Nets")
        proof = prove(puzzle["fen"], puzzle["type"])
        self.assertTrue({"c4c1", "c6h1", "a3a1"}.issubset(proof))
        self.assertGreaterEqual(len(proof), 3)

    def test_mate_in_two_cannot_hide_an_immediate_mate(self):
        puzzle = next(p for p in game.PUZZLES if p["type"] == "Mate in 1")
        self.assertFalse(prove(puzzle["fen"], "Mate in 2"))


class UpgradeInterfaceTests(unittest.TestCase):
    def setUp(self):
        game.game_clock.set_mode("Off", True)
        game.reset_game()
        game.one_player = True
        game.human_color = chess.WHITE
        game.opening_browser.selected = None
        game.opening_browser.replaying = False

    def tearDown(self):
        game.puzzle_coach.cancel()
        game.game_clock.set_mode("Off", True)
        game.reset_game()

    def test_back_position_theme_and_all_pages_fit(self):
        panel = game.get_layout()[1]
        positions = []
        for menu in ("puzzles", "games", "openings"):
            game.current_menu = menu
            game.layout_buttons(panel)
            rect = (game.opening_browser.controls["back"] if menu == "openings"
                    else next(b.rect for b in game.buttons if b.action == "back_main"))
            positions.append(rect.copy())
            game.draw_game()
            pygame.image.save(game.canvas, str(ROOT / "verification" / (menu + "-next.png")))
            visible = [b.rect for b in game.buttons if b.rect.width]
            for index, item in enumerate(visible):
                self.assertTrue(panel.contains(item))
                for other in visible[index + 1:]:
                    self.assertFalse(item.colliderect(other))
        self.assertTrue(all(rect == positions[0] for rect in positions))
        game.current_menu = "main"
        game.draw_game()
        pygame.image.save(game.canvas, str(ROOT / "verification" / "main-next.png"))

    def test_all_games_remain_in_menu_and_external_engine_gate(self):
        for action in ("game_pawns", "game_knights", "game_bishops", "game_rooks", "game_queens", "game_random"):
            game.button_action(action)
            self.assertEqual(game.current_menu, "games")
        class Engine:
            options = {}
        for name in VARIANTS:
            game.button_action("variant:" + name)
            self.assertEqual(game.current_menu, "games")
            self.assertEqual(game.current_game_mode, name)
            self.assertGreater(game.board.legal_moves.count(), 0)
            self.assertFalse(engine_supports(Engine(), game.board))
        for name in TRAINING:
            game.button_action("variant:" + name)
            self.assertTrue(game.board.is_valid(), name)
            self.assertIsNone(game.game_result(), name)
            self.assertEqual(game.current_menu, "games")

    def test_variant_objectives_are_wins_not_draws_or_checkmate(self):
        hill = chess.variant.KingOfTheHillBoard("7k/8/8/8/3K4/8/8/8 b - - 0 1")
        result = automatic_result(hill)
        self.assertTrue(result.winner)
        self.assertNotIn("Checkmate", result.reason)
        self.assertEqual(terminal_score(hill), MATE)
        race = chess.variant.RacingKingsBoard("7K/8/8/8/8/8/8/k7 b - - 0 1")
        self.assertTrue(automatic_result(race).winner)
        anti = chess.variant.AntichessBoard("7k/8/8/8/8/8/8/8 w - - 0 1")
        self.assertTrue(automatic_result(anti).winner)

    def test_antichess_search_cannot_pass_a_compulsory_losing_capture(self):
        board = chess.variant.AntichessBoard("8/8/8/8/8/8/p7/R7 w - - 0 1")
        self.assertEqual([m.uci() for m in board.legal_moves], ["a1a2"])
        score = Search(.5).quiescence(board, -MATE * 2, MATE * 2, 0, remaining=0)
        self.assertLessEqual(score, -MATE + 2)

    def test_opening_tree_search_replay_and_position_labels(self):
        b = game.opening_browser
        b.query = ""
        b.expanded.clear()
        b.filter()
        self.assertTrue(all(row[0] == "letter" for row in b.rows))
        b.expanded.add("I")
        b.rebuild_rows()
        self.assertTrue(any(row[0] == "entry" for row in b.rows))
        b.query = "Italian Game"
        b.filter()
        self.assertTrue(all(all(word in b.catalog.entries[i].name.casefold() for word in ("italian", "game")) for i in b.results))
        b.enter()
        b.choose(b.results[0])
        b.layout(game.get_layout()[1])
        click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=b.controls["play"].center)
        b.event(click, click.pos)
        self.assertTrue(b.replaying)
        for _ in range(len(b.entry.moves) + 2):
            b.next_replay = 0
            b.tick()
        self.assertTrue(b.replaying)
        self.assertFalse(b.live)
        self.assertEqual(game.current_menu, "openings")
        b.leave()
        board = chess.Board()
        for san in "Nf3 d5 d4 Nf6 c4 e6".split():
            board.push_san(san)
        canonical = chess.Board()
        for san in "d4 d5 c4 e6 Nf3 Nf6".split():
            canonical.push_san(san)
        self.assertEqual(game.opening_catalog.status(board), game.opening_catalog.status(canonical))

    def test_puzzle_replay_loops_and_routine_resumes_auto_next(self):
        game.load_puzzle("Mate in 1")
        coach = game.puzzle_coach
        stamp = [0.0]
        with patch.object(coach, "now", lambda: stamp[0]):
            coach.start(hint=True)
            for _ in range(30):
                stamp[0] += 1.1
                coach.tick()
                if game.board.is_checkmate():
                    self.assertIn("Replay", game.message)
            self.assertTrue(coach.notation)
            self.assertTrue(coach.replay)
            self.assertIsNotNone(coach.session)
            game.load_puzzle("Mate in 1")
            self.assertFalse(coach.replay)
            old = game.current_puzzle
            move = chess.Move.from_uci(next(iter(coach.session.proof)))
            self.assertTrue(game.attempt_puzzle_move(move))
            self.assertTrue(game.puzzle_solved)
            stamp[0] += 2
            coach.tick()
            self.assertIsNot(game.current_puzzle, old)
            self.assertEqual(game.current_puzzle["type"], "Mate in 1")


if __name__ == "__main__":
    unittest.main()
