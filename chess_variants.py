"""Playable variants backed by python-chess rule implementations."""
import random
import chess
import chess.variant

VARIANTS = {
    "Chess960": (None, "Random back rank; castle by moving king onto its rook."),
    "King of the Hill": (chess.variant.KingOfTheHillBoard, "Bring your king to d4, e4, d5 or e5 to win."),
    "Three-Check": (chess.variant.ThreeCheckBoard, "Give three checks or checkmate to win."),
    "Atomic": (chess.variant.AtomicBoard, "Captures explode nearby pieces; destroy the enemy king."),
    "Antichess": (chess.variant.AntichessBoard, "Captures are compulsory; lose all pieces or legal moves."),
    "Horde": (chess.variant.HordeBoard, "White's pawn horde faces Black's standard army."),
    "Racing Kings": (chess.variant.RacingKingsBoard, "Race your king to rank eight; giving check is illegal."),
}

TRAINING = {
    "Queen Mate": ("4k3/8/8/8/8/8/8/3QK3 w - - 0 1", "Use king and queen to mate; avoid stalemate."),
    "Rook Mate": ("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "Coordinate king and rook to drive the king to an edge."),
    "Two Bishop Mate": ("4k3/8/8/8/8/8/8/2B1KB2 w - - 0 1", "Use both bishops and your king to close the mating net."),
    "Knight & Bishop Mate": ("4k3/8/8/8/8/8/8/2B1K1N1 w - - 0 1", "Mate in a corner matching your bishop's square color."),
    "Pawn Opposition": ("8/4k3/8/4K3/4P3/8/8/8 w - - 0 1", "Practice king opposition and pawn promotion."),
    "Rook Endgame": ("6kr/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", "Activate your rook and king while protecting the pawns."),
}


def create(name):
    if name in TRAINING:
        return chess.Board(TRAINING[name][0])
    cls = VARIANTS[name][0]
    return cls() if cls else chess.Board.from_chess960_pos(random.randrange(960))


def engine_supports(engine, board):
    if type(board).uci_variant == "chess":
        return not board.chess960 or "UCI_Chess960" in engine.options
    option = engine.options.get("UCI_Variant")
    return bool(option and type(board).uci_variant in (option.var or []))
