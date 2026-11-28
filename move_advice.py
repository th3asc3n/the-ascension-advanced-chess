"""Short, board-verifiable explanations; never invented engine reasoning."""
from __future__ import annotations

import chess
from opening_catalog import position_key


def explain_move(board, move, catalog=None):
    if move not in board.legal_moves:
        return ""
    piece = board.piece_at(move.from_square)
    after = board.copy()
    after.push(move)
    if after.is_variant_end() and after.outcome() and after.outcome().winner == piece.color:
        return "wins by the variant objective"
    if after.is_checkmate():
        return "delivers checkmate"
    reasons = []
    if board.is_check():
        reasons.append("answers check")
    if board.is_castling(move):
        reasons.append("castles the king and brings the rook into play")
    if move.promotion:
        reasons.append("promotes to " + chess.piece_name(move.promotion))
    if board.is_capture(move):
        victim = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
        reasons.append("captures a " + chess.piece_name(victim))
    if after.is_check():
        reasons.append("gives check")
    targets = sorted((sq for sq in after.attacks(move.to_square)
                      if (target := after.piece_at(sq)) and target.color != piece.color
                      and target.piece_type != chess.KING),
                     key=lambda sq: after.piece_type_at(sq), reverse=True)
    if targets:
        target = targets[0]
        reasons.append(f"attacks the {chess.piece_name(after.piece_type_at(target))} on {chess.square_name(target)}")
    home = 0 if piece.color else 7
    if piece.piece_type in (chess.KNIGHT, chess.BISHOP) and chess.square_rank(move.from_square) == home:
        reasons.append("develops the " + chess.piece_name(piece.piece_type))
    center = chess.SquareSet([chess.D4, chess.E4, chess.D5, chess.E5])
    if piece.piece_type == chess.PAWN and move.to_square in center:
        reasons.append("occupies the center")
    elif (after.attacks(move.to_square) - board.attacks(move.from_square)) & center:
        reasons.append("adds central control")
    if not reasons and board.is_attacked_by(not piece.color, move.from_square) and not after.is_attacked_by(not piece.color, move.to_square):
        reasons.append("moves out of attack")
    if not reasons and catalog:
        paths = catalog.paths.get(position_key(after), [])
        if paths:
            entry = catalog.entries[min(paths, key=lambda pair: len(catalog.entries[pair[0]].name))[0]]
            reasons.append("continues " + entry.name)
    return "; ".join(reasons[:2]) or "best continuation found at this search depth"


def close_alternatives(board, analysis, margin=25):
    if analysis.depth <= 0:
        return []
    candidates = [item for item in analysis.candidates if item.move in board.legal_moves]
    if not candidates:
        return []
    sign = 1 if board.turn else -1
    best = sign * candidates[0].white_cp
    return [item for item in candidates[1:3]
            if 0 <= best - sign * item.white_cp <= (0 if abs(best) > 99000 else margin)]


def hint_text(board, analysis, catalog=None):
    if analysis is None:
        return "Analyzing best move..."
    if analysis.best_move not in board.legal_moves:
        return "No recommendation available; select a piece for legal moves."
    move = analysis.best_move
    reason = explain_move(board, move, catalog)
    prefix = "Quick estimate" if analysis.depth <= 0 else "Best found"
    mover_cp = analysis.white_cp if board.turn else -analysis.white_cp
    if analysis.mate is not None and mover_cp < 0:
        distance = (abs(analysis.mate) + 1) // 2
        objective = "mate" if type(board).uci_variant == "chess" else "win"
        return f"Best defense: {board.san(move)} | Opponent {objective} in {distance} found at this depth"
    label = f"{prefix}: {board.san(move)} - {reason}"
    if catalog and abs(analysis.white_cp) <= 50 and catalog.paths.get(position_key(board)):
        after = board.copy()
        after.push(move)
        names = catalog.named.get(position_key(after), [])
        if names:
            name = min((catalog.entries[index].name for index in names), key=len).split(":")[0]
            label = f"{prefix}: {board.san(move)} - {reason.split(';')[0]} | Opening: {name}"
    alternatives = close_alternatives(board, analysis)
    if alternatives:
        label += " | Close: " + ", ".join(board.san(item.move) for item in alternatives)
    return label
