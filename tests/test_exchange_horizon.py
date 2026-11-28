"""The user's rook sacrifice must not be justified by a hanging-queen reply."""
import io
import json
from pathlib import Path
import unittest

import chess
import chess.pgn
from position_analysis import analyse, Search, MATE
from move_advice import hint_text


class ExchangeHorizonTests(unittest.TestCase):
    def position(self, ply):
        path = Path(__file__).resolve().parent / "fixtures" / "exchange_positions.json"
        return chess.Board(json.loads(path.read_text(encoding="utf-8"))[str(ply)])

    def test_capture_horizon_finishes_queen_recapture(self):
        board = self.position(24)
        board.push_san("Rxf7")
        search = Search(3)
        # The old two-ply cutoff stopped after Kxf7 Qxd7, before Qxd7.
        value = search.quiescence(board, -MATE * 2, MATE * 2, 1, remaining=2)
        self.assertGreater(value, 0)  # Black is favored after accepting the rook.

    def test_reported_rook_blunder_is_not_recommended(self):
        board = self.position(24)
        result = analyse(board, seconds=1, multipv=3)
        self.assertNotEqual(result.best_move, chess.Move.from_uci("h7f7"))
        self.assertIn(result.best_move, board.legal_moves)

    def test_final_game_hint_explains_forced_loss(self):
        board = self.position(66)
        result = analyse(board, seconds=1, multipv=3)
        self.assertIsNotNone(result.mate)
        text = hint_text(board, result)
        self.assertIn("Best defense:", text)
        self.assertIn("Opponent mate in 1", text)
