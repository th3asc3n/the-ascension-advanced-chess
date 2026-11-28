"""Offline, position-based ECO recognition and guided opening lines."""
from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata

import chess


def position_key(board: chess.Board) -> str:
    # Counters do not define a transposition; turn, castling and legal EP do.
    return " ".join(board.fen(en_passant="legal").split()[:4])


def search_key(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))


@dataclass(frozen=True)
class Opening:
    eco: str
    name: str
    pgn: str
    moves: tuple[chess.Move, ...]
    positions: tuple[str, ...]


# Family-level historical context. Variation-specific history is not invented.
HISTORY = {
    "Alekhine": "Named for Alexander Alekhine, who helped popularize the defense. Black invites advancing pawns, then attacks the center they leave behind.",
    "Benko": "Associated with Pal Benko. Black offers a queenside pawn for open files and lasting pressure against White's queenside.",
    "Benoni": "A long-established counter to d4. Black accepts less central space in exchange for an active pawn majority and counterplay.",
    "Bird": "Named for Henry Bird. White's f-pawn fights for e5, with a Dutch-style setup and colors reversed.",
    "Bishop's Opening": "One of the oldest recorded open-game systems. White develops the bishop before choosing a knight setup and puts early pressure on f7.",
    "Blackmar": "Developed from Armand Blackmar's pawn sacrifice and later promoted by Emil Diemer. White offers a pawn for development and attacking chances.",
    "Blumenfeld": "Named for Benjamin Blumenfeld. Black offers a wing pawn to build a strong central pawn mass.",
    "Bogo": "Named for Efim Bogoljubow. Black develops with check and asks White to decide how to block before completing development.",
    "Caro-Kann": "Named for Horatio Caro and Marcus Kann. Black supports a d5 break with c6 and aims to develop the light-squared bishop before closing the center.",
    "Catalan": "Named for Catalonia and associated with Savielly Tartakower. White combines d4 and c4 with a kingside fianchetto to pressure the long diagonal.",
    "Center Game": "An early open-game system built around a direct d-pawn exchange. White seeks quick central activity but must avoid losing time with the queen.",
    "Colle": "Named for Edgard Colle. White builds a solid pawn center and prepares an e4 break after developing the pieces.",
    "Danish": "Popularized by Danish players including Martin Severin From. White sacrifices central pawns for open diagonals and rapid development.",
    "Dutch": "A historic response to d4, discussed in early opening literature. Black's f5 controls e4 and creates kingside attacking chances.",
    "English Opening": "Associated with Howard Staunton and English tournament practice. White uses c4 to influence d5 while keeping the central pawn structure flexible.",
    "Four Knights": "A classical development system. Both players bring out their knights before deciding on central pawn breaks and bishop placement.",
    "French": "Named after a correspondence match between London and Paris. Black supports d5 with e6, accepting a restricted light-squared bishop for central solidity.",
    "Grünfeld": "Named for Ernst Grunfeld. Black allows a large White center, then attacks it with pieces and pawn breaks rather than holding it symmetrically.",
    "Indian": "The Indian defenses developed around flexible knight moves and fianchettos against d4. Black often challenges the center after White has occupied it.",
    "Italian": "Studied by early Italian masters such as Greco. White develops quickly with Bc4, eyes f7, and prepares to castle or break with d4.",
    "King's Gambit": "A hallmark of romantic attacking chess. White offers the f-pawn to open lines and challenge Black's central e-pawn.",
    "King's Indian Attack": "A flexible reversed King's Indian setup used by players including Bobby Fischer. White can choose the central pawn break after completing development.",
    "King's Indian Defense": "A hypermodern defense championed by players such as Bronstein and Boleslavsky. Black lets White occupy the center before challenging it with e5 or c5.",
    "King's Knight": "A classical open-game development. Nf3 attacks e5, helps control the center, and prepares kingside castling.",
    "King's Pawn": "The traditional e-pawn opening family. White opens lines for the bishop and queen while immediately claiming central space.",
    "London": "Named for its association with London tournament practice. White develops Bf4 before closing the diagonal and usually builds a sturdy d4-e3 center.",
    "Modern": "Part of the hypermodern tradition. Black develops a fianchetto bishop and delays the central pawn challenge to see White's setup first.",
    "Nimzo-Indian": "Named for Aron Nimzowitsch. Black pins the c3 knight and fights for e4, often trading a bishop to affect White's pawn structure.",
    "Nimzo-Larsen": "Associated with Aron Nimzowitsch and Bent Larsen. White's b3 develops a bishop to the long diagonal and keeps central choices flexible.",
    "Nimzowitsch": "Named for Aron Nimzowitsch. Black's early Nc6 challenges central control without first committing the e-pawn.",
    "Owen": "Named for John Owen. Black fianchettos the queen's bishop to challenge White's center from a distance.",
    "Petrov": "Named for Alexander Petrov. Black answers a knight attack with a counterattack, aiming for sound development and central balance.",
    "Philidor": "Named for Francois-Andre Danican Philidor, who emphasized pawn structure. Black supports e5 with d6 and develops behind a compact center.",
    "Pirc": "Named for Vasja Pirc. Black combines d6, Nf6, and a fianchetto, inviting White's center before attacking it.",
    "Polish": "A flank-opening tradition built around the b-pawn. It develops queenside space and a bishop diagonal while postponing the central confrontation.",
    "Ponziani": "Named for Domenico Lorenzo Ponziani. White supports a d4 advance with c3, at the cost of delaying a knight's natural development.",
    "Queen's Gambit": "An old and extensively studied queen-pawn opening. White offers c4 to draw Black's d-pawn away from the center and improve central control.",
    "Queen's Indian": "A hypermodern queen-pawn defense. Black's queenside fianchetto contests e4 and supports a flexible central structure.",
    "Queen's Pawn": "The traditional d-pawn family. White secures central space and opens the queen's bishop diagonal while keeping the d-pawn protected.",
    "Réti": "Named for Richard Reti, a leading hypermodern player. White delays central occupation and often uses a fianchetto to pressure the center.",
    "Ruy Lopez": "Named for the Spanish priest Ruy Lopez de Segura, an early opening writer. Bb5 pressures the knight defending e5 and starts a long-term central struggle.",
    "Scandinavian": "One of the oldest recorded defenses to e4. Black challenges the center immediately with d5, often accepting an early queen move.",
    "Scotch": "Named after correspondence games between Edinburgh and London. White opens the center early with d4 and seeks active piece play.",
    "Semi-Slav": "Combines the Slav's c6 support with e6. Black builds a strong center while choosing when to free the light-squared bishop.",
    "Sicilian": "A historic asymmetric defense to e4. Black's c5 challenges d4 from the flank, creating different central and queenside plans for each side.",
    "Slav": "A major queen-pawn defense developed in European tournament practice. Black supports d5 with c6 and keeps the light-squared bishop's diagonal available.",
    "Tarrasch": "Named for Siegbert Tarrasch. Black challenges with c5, prioritizing free piece play even when an isolated d-pawn may result.",
    "Torre": "Named for Carlos Torre. White develops the bishop to g5 and chooses a solid central structure before committing the other pieces.",
    "Trompowsky": "Named for Octavio Trompowsky. White's early Bg5 asks Black to resolve the knight pin and may exchange bishop for knight to change the pawn structure.",
    "Vienna": "Named for the city whose players developed the system. White chooses Nc3 before Nf3 and preserves the option of an early f-pawn advance.",
    "Zukertort": "Named for Johannes Zukertort. White begins with flexible knight development and can enter several queen-pawn or flank-opening families.",
}


def history_for(entry: Opening) -> str:
    for family in sorted(HISTORY, key=len, reverse=True):
        if family.casefold() in entry.name.casefold():
            return HISTORY[family]
    return (f"{entry.name.split(':')[0]} is catalogued in ECO {entry.eco}. "
            "This named line is preserved in the Lichess opening-name collection. "
            "A separate historical account for this family is not included.")


class OpeningCatalog:
    def __init__(self, folder: Path):
        entries = []
        for volume in "abcde":
            with (folder / f"{volume}.tsv").open(encoding="utf-8") as stream:
                for row in csv.DictReader(stream, delimiter="\t"):
                    bd = chess.Board()
                    moves, positions = [], [position_key(bd)]
                    for token in row["pgn"].split():
                        token = re.sub(r"^\d+\.(?:\.\.)?", "", token)
                        if not token:
                            continue
                        move = bd.parse_san(token)
                        moves.append(move)
                        bd.push(move)
                        positions.append(position_key(bd))
                    entries.append(Opening(row["eco"], row["name"], row["pgn"],
                                           tuple(moves), tuple(positions)))
        self.entries = sorted(entries, key=lambda e: (search_key(e.name), len(e.moves), e.pgn))
        self.search_text = [search_key(f"{e.name} {e.eco} {e.pgn}") for e in self.entries]
        self.name_count = len({e.name for e in self.entries})
        self.named = defaultdict(list)
        self.paths = defaultdict(list)
        self.continuations = defaultdict(dict)
        for index, entry in enumerate(self.entries):
            self.named[entry.positions[-1]].append(index)
            for ply, key in enumerate(entry.positions):
                self.paths[key].append((index, ply))
                if ply < len(entry.moves):
                    self.continuations[key][entry.moves[ply]] = None
        self._recognition_cache = {}

    def search(self, query: str) -> list[int]:
        words = search_key(query).split()
        # Several source rows are alternative move orders with the same name.
        # Keep those for recognition; show each named opening once in the list.
        seen, found = set(), []
        for i, entry in enumerate(self.entries):
            if entry.name not in seen and all(word in self.search_text[i] for word in words):
                seen.add(entry.name)
                found.append(i)
        return found

    def recognize(self, board: chess.Board) -> Opening | None:
        cache_key = (board.root().fen(), tuple(board.move_stack))
        if cache_key in self._recognition_cache:
            return self._recognition_cache[cache_key]
        bd = board.copy()
        result = None
        while True:
            indexes = self.named.get(position_key(bd))
            if indexes:
                # Prefer the shortest name when positions have multiple aliases.
                result = self.entries[min(indexes, key=lambda i: (len(self.entries[i].name), len(self.entries[i].moves)))]
                break
            if not bd.move_stack:
                break
            bd.pop()
        if len(self._recognition_cache) > 512:
            self._recognition_cache.clear()
        self._recognition_cache[cache_key] = result
        return result

    def recognize_exact(self, board):
        indexes = self.named.get(position_key(board), ())
        return self.entries[min(indexes, key=lambda i: (len(self.entries[i].name), len(self.entries[i].moves)))] if indexes else None

    def status(self, board):
        if type(board).uci_variant != "chess" or board.chess960:
            return "Opening: not a standard-chess position"
        exact = self.recognize_exact(board)
        if exact:
            return f"{exact.name} ({exact.eco})"
        paths = self.paths.get(position_key(board), ())
        if paths and board.move_stack:
            families = []
            for index, ply in sorted(paths, key=lambda pair: (len(self.entries[pair[0]].moves) - pair[1], len(self.entries[pair[0]].name), self.entries[pair[0]].name)):
                family = self.entries[index].name.split(":")[0]
                if family not in families:
                    families.append(family)
                if len(families) == 2:
                    break
            return "Can become: " + " / ".join(families)
        previous = self.recognize(board)
        if previous:
            return f"Last named: {previous.name} ({previous.eco})"
        return "Opening: starting position" if position_key(board) == position_key(chess.Board()) else "Opening: outside named catalog"

    def next_moves(self, board: chess.Board, limit=3) -> list[chess.Move]:
        return [move for move in self.continuations.get(position_key(board), {})
                if move in board.legal_moves][:limit]

    def relationships(self, board: chess.Board, selected: Opening | None = None) -> str:
        key = position_key(board)
        if key == position_key(chess.Board()):
            return "Play a move to see possible opening families."
        exact, future = [], []
        seen = set()
        for index, ply in self.paths.get(key, []):
            entry = self.entries[index]
            if entry.name in seen:
                continue
            seen.add(entry.name)
            (exact if ply == len(entry.moves) else future).append(entry)
        parts = []
        if exact:
            parts.extend("Same position: " + f"{e.name} ({e.eco})" for e in exact[:3])
        if future:
            # Prefer distinct families instead of three near-identical variants.
            families = {}
            for entry in sorted(future, key=lambda e: (len(e.moves), len(e.name))):
                families.setdefault(entry.name.split(":")[0], entry)
            parts.extend("Can become: " + f"{e.name} ({e.eco})" for e in list(families.values())[:3])
        return "\n".join(parts) or "No catalogued continuation from this position."


def move_explanation(board: chess.Board, move: chess.Move) -> str:
    piece = board.piece_at(move.from_square)
    if piece is None or move not in board.legal_moves:
        return ""
    side = "White" if board.turn else "Black"
    san = board.san(move)
    if board.is_castling(move):
        purpose = "shelters the king and activates the rook"
    elif move.promotion:
        purpose = "promotes the pawn to increase its power"
    elif board.is_capture(move):
        purpose = "captures; check the recapture"
    elif piece.piece_type == chess.PAWN:
        if chess.square_file(move.to_square) in (3, 4):
            purpose = "claims central space"
        else:
            purpose = "gains flank space"
    elif piece.piece_type in (chess.KNIGHT, chess.BISHOP):
        purpose = "develops a minor piece"
    elif piece.piece_type == chess.QUEEN:
        purpose = "activates the queen"
    else:
        purpose = "improves piece activity"
    if board.gives_check(move):
        purpose += "; gives check"
    return f"{side} {board.fullmove_number}{'.' if board.turn else '...'}{san} {purpose}."
