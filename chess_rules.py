"""Automatic game endings and conservative dead-position proofs.

The Ascension Advanced Chess automatically ends completed threefold/50-move situations, per
the user's untimed casual-play preference. It never claims a future position.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import chess


@dataclass(frozen=True)
class GameResult:
    reason: str
    winner: bool | None = None

    @property
    def pgn(self):
        return "1/2-1/2" if self.winner is None else "1-0" if self.winner else "0-1"


def board_key(board):
    return type(board), board.chess960, board.root().fen(), tuple(board.move_stack), board.fen()


def _position_fen(board):
    return " ".join(board.fen(en_passant="legal").split()[:4])


@lru_cache(maxsize=8192)
def _locked_pawn_dead(fen):
    """Prove permanent immobility, rather than guessing from an evaluation.

    The reachable king regions deliberately ignore the other king, overestimating
    access. If even those regions cannot capture a pawn, no pawn structure can
    change. Kings cannot legally enter the fixed pawn attacks or check each other,
    so no future checkmate is possible.
    """
    bd = chess.Board(fen)
    if bd.knights or bd.bishops or bd.rooks or bd.queens or not bd.pawns:
        return False
    if bd.is_check() or bd.has_legal_en_passant():
        return False
    pawn_squares = set(chess.SquareSet(bd.pawns))
    for color in chess.COLORS:
        own = bd.pieces(chess.PAWN, color)
        enemy = bd.pieces(chess.PAWN, not color)
        for sq in own:
            forward = sq + (8 if color else -8)
            if forward not in pawn_squares:
                return False
            if chess.BB_PAWN_ATTACKS[color][sq] & bd.occupied_co[not color]:
                return False
        danger = 0
        for sq in enemy:
            danger |= chess.BB_PAWN_ATTACKS[not color][sq]
        start = bd.king(color)
        if start is None:
            return False
        seen, pending = {start}, [start]
        while pending:
            sq = pending.pop()
            for nxt in chess.SquareSet(chess.BB_KING_ATTACKS[sq]):
                if nxt not in seen and nxt not in pawn_squares and not (danger & chess.BB_SQUARES[nxt]):
                    seen.add(nxt)
                    pending.append(nxt)
        for sq in enemy:
            # A permanently pawn-defended capture is illegal even without the
            # opposing king. Any reachable undefended capture invalidates proof.
            if not (danger & chess.BB_SQUARES[sq]) and any(
                    chess.square_distance(king, sq) == 1 for king in seen):
                return False
    return True


@lru_cache(maxsize=2048)
def _closed_dead_graph(fen):
    """Exact proof for small closed/forced position graphs; unknown is not drawn.

    All cooperative legal continuations are explored. A reachable mate or a
    large/open graph rejects proof. Clock/repetition draws are ignored here:
    deadness is about mating possibilities, not an engine's winning chances.
    """
    root = chess.Board(fen)
    if len(root.piece_map()) > 10 or root.legal_moves.count() > 2:
        return False
    pending, seen = [root], set()
    while pending:
        bd = pending.pop()
        key = _position_fen(bd)
        if key in seen:
            continue
        seen.add(key)
        if len(seen) > 512:
            return False
        if bd.is_checkmate():
            return False
        if bd.is_insufficient_material() or bd.is_stalemate() or _locked_pawn_dead(key):
            continue
        moves = list(bd.legal_moves)
        if len(moves) > 4:
            return False
        for move in moves:
            nxt = bd.copy(stack=False)
            nxt.push(move)
            pending.append(nxt)
    return True


def proven_dead_position(board):
    if board.is_insufficient_material():
        return True
    if board.is_checkmate():
        return False
    key = _position_fen(board)
    return _locked_pawn_dead(key) or _closed_dead_graph(key)


def automatic_result(board):
    # Mate takes precedence, including a mating 150th halfmove.
    outcome = board.outcome(claim_draw=False)
    if outcome is not None:
        if outcome.winner is not None:
            side = "White" if outcome.winner else "Black"
            ending = "Checkmate" if outcome.termination == chess.Termination.CHECKMATE else "Variant objective reached"
            return GameResult(f"{ending}. {side} wins.", outcome.winner)
        reasons = {
            chess.Termination.STALEMATE: "Draw: stalemate.",
            chess.Termination.INSUFFICIENT_MATERIAL: "Draw: insufficient material.",
            chess.Termination.SEVENTYFIVE_MOVES: "Draw: 75-move rule (automatic).",
            chess.Termination.FIVEFOLD_REPETITION: "Draw: fivefold repetition (automatic).",
        }
        return GameResult(reasons.get(outcome.termination, "Draw."))
    if type(board).uci_variant == "chess" and proven_dead_position(board):
        return GameResult("Draw: dead position (checkmate is impossible).")
    # These are normally claimable under tournament rules. The Ascension Advanced Chess uses
    # automatic adjudication when the condition has actually occurred.
    if board.is_repetition(3):
        return GameResult("Draw: threefold repetition (automatic).")
    if board.is_fifty_moves():
        return GameResult("Draw: 50-move rule (automatic).")
    return None



class Adjudicator:
    def __init__(self):
        self._key = None
        self._automatic = None

    def result(self, board):
        key = board_key(board)
        if key != self._key:
            self._key, self._automatic = key, automatic_result(board)
        return self._automatic

    def clear(self):
        self.__init__()
