"""Deterministic, bounded tactical analysis independent of opponent difficulty.

Scores are centipawn estimates, never player ratings or win probabilities.
"""
from __future__ import annotations
from dataclasses import dataclass, replace
import math
import time

import chess
from chess_rules import automatic_result

VALUES = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 335,
          chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}
MATE = 100000


def terminal_score(bd: chess.Board, ply=0) -> int | None:
    result = automatic_result(bd)
    if result is not None:
        return 0 if result.winner is None else MATE - ply if result.winner else -MATE + ply
    return None


def static_score(bd: chess.Board, check_terminal=True) -> int:
    if check_terminal:
        terminal = terminal_score(bd)
        if terminal is not None:
            return terminal
    score = 0
    phase = min(1.0, sum(len(bd.pieces(pt, color)) * weight
                       for color in chess.COLORS
                       for pt, weight in ((chess.KNIGHT, 1), (chess.BISHOP, 1),
                                          (chess.ROOK, 2), (chess.QUEEN, 4))) / 24)
    pawns = {c: bd.pieces(chess.PAWN, c) for c in chess.COLORS}
    for color in chess.COLORS:
        subtotal = 0
        file_counts = [sum(chess.square_file(sq) == f for sq in pawns[color]) for f in range(8)]
        for sq, piece in bd.piece_map().items():
            if piece.color != color:
                continue
            f, r = chess.square_file(sq), chess.square_rank(sq)
            advance = r if color else 7 - r
            centrality = 7 - abs(f - 3.5) - abs(r - 3.5)
            val = VALUES[piece.piece_type]
            if piece.piece_type == chess.PAWN:
                val += advance * 6 + centrality * 2
                if not any(file_counts[n] for n in (f - 1, f + 1) if 0 <= n < 8):
                    val -= 12
                if not any(abs(chess.square_file(enemy) - f) <= 1 and
                           (chess.square_rank(enemy) > r if color else chess.square_rank(enemy) < r)
                           for enemy in pawns[not color]):
                    val += advance * advance * (1 - phase) * 5
            elif piece.piece_type in (chess.KNIGHT, chess.BISHOP):
                val += centrality * 8
                val += len(bd.attacks(sq) & ~bd.occupied_co[color]) * 2
            elif piece.piece_type == chess.ROOK:
                if not file_counts[f]:
                    val += 12
                    if not any(chess.square_file(p) == f for p in pawns[not color]):
                        val += 8
                val += advance * 2
            elif piece.piece_type == chess.QUEEN:
                val += centrality * 2
            elif piece.piece_type == chess.KING:
                val += (1 - phase) * centrality * 12
                # Early king exposure and a missing pawn shield cost safety.
                val -= phase * (advance * 9 + centrality * 3)
                if f in (1, 2, 6, 7) and advance < 2:
                    val += phase * 24
                shield = sum(1 for p in pawns[color] if abs(chess.square_file(p) - f) <= 1
                             and 0 < (chess.square_rank(p) - r if color else r - chess.square_rank(p)) <= 2)
                val += phase * shield * 7
            subtotal += val
        subtotal -= sum(max(0, count - 1) * 14 for count in file_counts)
        if len(bd.pieces(chess.BISHOP, color)) >= 2:
            subtotal += 25
        score += subtotal if color else -subtotal
    variant = type(bd).uci_variant
    if variant == "antichess":
        score = -score
    elif variant == "kingofthehill":
        for color in chess.COLORS:
            king = bd.king(color)
            if king is not None:
                distance = min(chess.square_distance(king, target) for target in (chess.D4, chess.E4, chess.D5, chess.E5))
                score += (1 if color else -1) * (4 - distance) * 100
    elif variant == "3check":
        score += (bd.remaining_checks[chess.BLACK] - bd.remaining_checks[chess.WHITE]) * 220
    elif variant == "racingkings":
        score = 100 * (chess.square_rank(bd.king(chess.WHITE)) - chess.square_rank(bd.king(chess.BLACK)))
    return round(score)


@dataclass(frozen=True)
class Candidate:
    move: chess.Move
    white_cp: int
    pv: tuple[chess.Move, ...] = ()
    white_wdl: tuple[int, int, int] | None = None

    def winning_chance(self, color):
        if self.white_wdl is None or sum(self.white_wdl) <= 0:
            return None
        return self.white_wdl[0 if color else 2] / sum(self.white_wdl)


@dataclass(frozen=True)
class Analysis:
    white_cp: int
    depth: int
    nodes: int
    best_move: chess.Move | None
    mate: int | None = None  # Signed plies, White perspective; 0 means already mated.
    candidates: tuple[Candidate, ...] = ()


class Search:
    def __init__(self, seconds: float):
        self.deadline = time.monotonic() + seconds
        self.nodes = 0
        self.quiescence_limit = 5

    def check_time(self):
        self.nodes += 1
        if time.monotonic() >= self.deadline:
            raise TimeoutError

    @staticmethod
    def order(bd, moves):
        def rank(m):
            victim = bd.piece_at(m.to_square)
            attacker = bd.piece_at(m.from_square)
            capture = (VALUES[victim.piece_type] if victim else 100 if bd.is_en_passant(m) else 0)
            return (10000 if m.promotion else 0) + capture * 10 - (VALUES[attacker.piece_type] if capture and attacker else 0)
        return sorted(moves, key=rank, reverse=True)

    def quiescence(self, bd, alpha, beta, ply, remaining=5):
        self.check_time()
        terminal = terminal_score(bd, ply)
        sign = 1 if bd.turn else -1
        if terminal is not None:
            return sign * terminal
        checked = bd.is_check()
        forced_capture = type(bd).uci_variant == "antichess" and any(bd.is_capture(move) for move in bd.legal_moves)
        stand = sign * static_score(bd, check_terminal=False)
        if not checked and not forced_capture:
            if stand >= beta:
                return stand
            alpha = max(alpha, stand)
        if checked or forced_capture:
            # Never evaluate a checked position as if the side could stand pat.
            moves = list(bd.legal_moves)
        elif remaining <= 0:
            # Finish exchanges on the last capture square. Cutting immediately
            # after our Qxd7 used to miss ...Qxd7 and recommend 13.Rxf7 in the
            # supplied game. Recaptures reduce material; the global deadline
            # still bounds every search, including forcing check evasions.
            target = bd.peek().to_square if bd.move_stack else None
            moves = [m for m in bd.legal_moves if m.to_square == target and bd.is_capture(m)]
        else:
            moves = [m for m in bd.legal_moves if bd.is_capture(m) or m.promotion]
        for move in self.order(bd, moves):
            bd.push(move)
            try:
                value = -self.quiescence(bd, -beta, -alpha, ply + 1, remaining - 1)
            finally:
                bd.pop()
            if value >= beta:
                return value
            alpha = max(alpha, value)
        return alpha

    def negamax(self, bd, depth, alpha, beta, ply):
        self.check_time()
        terminal = terminal_score(bd, ply)
        if terminal is not None:
            return terminal if bd.turn else -terminal
        if depth == 0:
            return self.quiescence(bd, alpha, beta, ply, self.quiescence_limit)
        best = -MATE * 2
        for move in self.order(bd, bd.legal_moves):
            bd.push(move)
            try:
                value = -self.negamax(bd, depth - 1, -beta, -alpha, ply + 1)
            finally:
                bd.pop()
            best = max(best, value)
            alpha = max(alpha, value)
            if alpha >= beta:
                break
        return best


def analyse(board: chess.Board, seconds=0.28, max_depth=4, multipv=1) -> Analysis:
    bd = board.copy()
    terminal = terminal_score(bd)
    if terminal is not None:
        return Analysis(terminal, 0, 0, None, 0 if abs(terminal) >= MATE - 1000 else None)
    # Always compare all legal moves cheaply first. A capture-heavy position can
    # exhaust the tactical deadline before even depth one finishes; that must
    # never erase the recommendation or leave the UI permanently "analyzing".
    started = time.monotonic()
    keep = max(1, multipv)
    sign = 1 if bd.turn else -1
    baseline = []
    baseline_nodes = 0
    for move in Search.order(bd, bd.legal_moves):
        bd.push(move)
        try:
            score = terminal_score(bd, 1)
            if score is None:
                score = static_score(bd, check_terminal=False)
                value = sign * score
                # Even the emergency estimate checks immediate capture replies.
                # In the reported position cxd5 wins a knight but uncovers
                # ...Bxe2, losing White's queen. A one-sided material estimate
                # must not recommend that obvious trap when search times out.
                for reply in list(bd.legal_moves):
                    if not (bd.is_capture(reply) or reply.promotion):
                        continue
                    bd.push(reply)
                    try:
                        response = terminal_score(bd, 2)
                        if response is None:
                            response = static_score(bd, check_terminal=False)
                        value = min(value, sign * response)
                        baseline_nodes += 1
                    finally:
                        bd.pop()
            else:
                value = sign * score
            baseline.append((value, move))
            baseline_nodes += 1
        finally:
            bd.pop()
    baseline.sort(key=lambda item: item[0], reverse=True)
    if not baseline:
        return Analysis(static_score(bd), 0, 0, None)
    moves = [move for _, move in baseline]
    cp = round(baseline[0][0] * sign)
    mate = ((MATE - abs(cp)) * (1 if cp > 0 else -1)) if abs(cp) > MATE - 1000 else None
    result = Analysis(cp, 0, baseline_nodes, moves[0], mate,
                      tuple(Candidate(move, round(value * sign), (move,))
                            for value, move in baseline[:keep]))
    search = Search(max(0, seconds - (time.monotonic() - started)))
    for depth in range(1, max_depth + 1):
        # Finish a bounded tactical pass before trying the longer capture tree.
        # Two capture plies include an opponent capture and our recapture.
        search.quiescence_limit = 2 if depth == 1 else 5
        best, best_move = -MATE * 2, None
        alpha = -MATE * 2
        ranked = []
        try:
            for move in moves:
                bd.push(move)
                try:
                    # The kth exact score bounds candidates outside the top k.
                    # Unlike a full-window search for every move, this retains
                    # alpha-beta pruning while keeping reported scores exact.
                    value = -search.negamax(bd, depth - 1, -MATE * 2, -alpha, 1)
                finally:
                    bd.pop()
                if value > best:
                    best, best_move = value, move
                if len(ranked) < keep or value > alpha:
                    ranked.append((value, move))
                    ranked.sort(key=lambda item: item[0], reverse=True)
                    ranked = ranked[:keep]
                    if len(ranked) == keep:
                        alpha = ranked[-1][0]
        except TimeoutError:
            break
        cp = round(best * sign)
        mate = ((MATE - abs(cp)) * (1 if cp > 0 else -1)) if abs(cp) > MATE - 1000 else None
        ranked.sort(key=lambda item: item[0], reverse=True)
        candidates = tuple(Candidate(move, round(value * sign), (move,))
                           for value, move in ranked)
        result = Analysis(cp, depth, search.nodes + baseline_nodes, best_move, mate, candidates)
        if best_move is not None:
            moves.remove(best_move)
            moves.insert(0, best_move)
        if mate is not None:
            break
    return replace(result, nodes=search.nodes + baseline_nodes)


def meter_value(white_cp: float, player_color=chess.WHITE, one_player=True) -> float:
    score = white_cp if not one_player or player_color else -white_cp
    if abs(score) >= MATE - 1000:
        return math.copysign(1, score)
    # Smooth bounded pawn-equivalent scale, not a calibrated probability.
    return math.tanh(score / 600)
