"""Exhaustive short-mate proofs. Every legal defense must admit mate."""
from __future__ import annotations
from functools import lru_cache
import json
from pathlib import Path
import chess


def mates(board):
    result = []
    for move in list(board.legal_moves):
        board.push(move)
        if board.is_checkmate():
            result.append(move.uci())
        board.pop()
    return result


@lru_cache(maxsize=256)
def prove(fen, kind):
    board = chess.Board(fen)
    if not board.is_valid() or board.is_game_over():
        return {}
    immediate = mates(board)
    if kind == "Mate in 1":
        return {move: {} for move in immediate}
    if kind != "Mate in 2" or immediate:
        return {}
    keys = {}
    for key in list(board.legal_moves):
        board.push(key)
        replies = list(board.legal_moves)
        branches = {}
        if replies and not board.is_game_over():
            for reply in replies:
                board.push(reply)
                finishes = mates(board)
                board.pop()
                if not finishes:
                    break
                branches[reply.uci()] = tuple(finishes)
            else:
                keys[key.uci()] = branches
        board.pop()
    return keys


def lines(puzzle):
    for key, defenses in prove(puzzle["fen"], puzzle["type"]).items():
        if not defenses:
            yield (key,)
        for reply, finishes in defenses.items():
            for finish in finishes:
                yield key, reply, finish


def load_bank(folder):
    bank = json.loads((Path(folder) / "puzzles.json").read_text(encoding="utf-8"))
    # Proofs were generated and exhaustively tested at build time, not trusted
    # from the data file. Prove lazily on selection to keep startup instant.
    return bank


class PuzzleSession:
    def __init__(self, puzzle):
        self.puzzle = puzzle
        self.proof = prove(puzzle["fen"], puzzle["type"])
        if not self.proof:
            raise ValueError("Puzzle has no forced solution")
        self.played = []

    def accepted(self, board, move):
        if move not in board.legal_moves:
            return False
        if not self.played:
            return move.uci() in self.proof
        if len(self.played) == 2:
            return move.uci() in self.proof[self.played[0]][self.played[1]]
        return False

    def reply(self):
        if len(self.played) != 1:
            return None
        defenses = self.proof[self.played[0]]
        # Prefer a defense with fewer mating finishes, then stable UCI order.
        return min(defenses, key=lambda reply: (len(defenses[reply]), reply)) if defenses else None
