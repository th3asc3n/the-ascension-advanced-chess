"""Two-stage hints finish the current legal line without rewinding progress."""
import unittest
from unittest.mock import patch
import chess
from test_chess import game


class PuzzleHintTests(unittest.TestCase):
    def setUp(self):
        self.stamp = [0.0]
        self.clock = patch.object(game.puzzle_coach, "now", lambda: self.stamp[0])
        self.clock.start()
        game.game_clock.set_mode("Off", chess.WHITE)

    def tearDown(self):
        game.puzzle_coach.cancel()
        game.exit_mode_to_main()
        self.clock.stop()

    def load(self, puzzle):
        with patch.object(game, "choose_puzzle", return_value=puzzle):
            game.load_puzzle(puzzle["type"])
        return game.puzzle_coach

    def finish(self, coach):
        for _ in range(30):
            self.stamp[0] += 1.2
            coach.tick()
            if game.board.is_checkmate():
                return
        self.fail("Replay never reached checkmate")

    def test_second_hint_finishes_every_mate_two_and_first_hint_only_shows_direction(self):
        for puzzle in (p for p in game.PUZZLES if p["type"] == "Mate in 2"):
            with self.subTest(puzzle=puzzle["name"]):
                coach = self.load(puzzle)
                before = game.board.fen()
                game.button_action("puzzle_hint")
                self.assertFalse(coach.replay)
                self.assertEqual(game.board.fen(), before)
                self.assertIn(coach.cue.uci(), coach.session.proof)
                self.assertIn("again", game.message)
                game.button_action("puzzle_hint")
                self.assertTrue(coach.replay)
                self.finish(coach)
                self.assertEqual(len(game.board.move_stack), 3)

    def test_second_hint_continues_after_the_player_move_and_defense(self):
        puzzle = next(p for p in game.PUZZLES if p["type"] == "Mate in 2")
        coach = self.load(puzzle)
        game.button_action("puzzle_hint")
        key = next(iter(coach.session.proof))
        self.assertTrue(game.attempt_puzzle_move(chess.Move.from_uci(key)))
        game.make_puzzle_cpu_reply()
        prefix = tuple(game.board.move_stack)
        self.assertEqual(len(prefix), 2)
        self.assertIsNone(coach.cue)
        game.button_action("puzzle_hint")
        self.assertEqual(coach.step, 2)
        self.assertEqual(tuple(game.board.move_stack), prefix)
        self.finish(coach)
        self.assertEqual(tuple(game.board.move_stack[:2]), prefix)

    def test_hints_requested_at_the_final_position_do_not_reset_the_board(self):
        coach = self.load(next(p for p in game.PUZZLES if p["type"] == "Mate in 2"))
        key = next(iter(coach.session.proof))
        game.attempt_puzzle_move(chess.Move.from_uci(key))
        game.make_puzzle_cpu_reply()
        before = game.board.fen()
        game.button_action("puzzle_hint")
        self.assertEqual(game.board.fen(), before)
        self.assertFalse(coach.replay)
        finishing = coach.cue
        game.button_action("puzzle_hint")
        self.assertEqual(coach.step, 2)
        game.button_action("puzzle_hint")
        self.assertEqual(coach.step, 2)
        self.finish(coach)
        self.assertEqual(game.board.peek(), finishing)

    def test_mate_one_and_show_solution_keep_their_looping_replay(self):
        coach = self.load(next(p for p in game.PUZZLES if p["type"] == "Mate in 1"))
        game.button_action("puzzle_hint")
        self.assertTrue(coach.replay)
        self.finish(coach)
        self.stamp[0] += 1.2
        coach.tick()
        self.assertTrue(coach.replay)
        coach = self.load(next(p for p in game.PUZZLES if p["type"] == "Mate in 2"))
        game.button_action("puzzle_solution")
        self.assertTrue(coach.replay)
        self.finish(coach)

    def test_new_routine_clears_the_armed_hint_and_resumes_normal_solving(self):
        coach = self.load(next(p for p in game.PUZZLES if p["type"] == "Mate in 2"))
        game.button_action("puzzle_hint")
        self.assertTrue(coach.hint_armed)
        game.load_puzzle("Mate in 2")
        self.assertFalse(coach.hint_armed)
        self.assertIsNone(coach.cue)
        self.assertFalse(coach.replay)
