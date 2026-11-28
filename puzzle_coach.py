"""Puzzle routines and repeating board demonstrations driven by UI ticks."""
import random
import time
import chess
from puzzle_training import PuzzleSession, lines


class PuzzleCoach:
    def __init__(self, game, now=time.monotonic):
        self.g, self.now = game, now
        self.session = None
        self.routine = None
        self.replay = False
        self.animation = None
        self.cue = None
        self.next_at = 0
        self.advance_at = None
        self.sequence = []
        self.line_number = 0
        self.step = 0
        self.notation = ""
        self.hint_armed = False

    def cancel(self):
        self.replay = False
        self.hint_armed = False
        self.animation = self.cue = self.advance_at = None

    def loaded(self, puzzle, kind):
        self.cancel()
        self.routine = kind
        self.session = PuzzleSession(puzzle)

    def attempt(self, move):
        if self.replay or not self.session:
            return False
        if not self.session.accepted(self.g["board"], move):
            self.g["set_message"]("Try another move: force mate against every defense.")
            return False
        if not self.g["make_normal_move"](move):
            return False
        self.cue = None
        self.session.played.append(move.uci())
        self.g["puzzle_progress"] = len(self.session.played)
        if self.g["board"].is_checkmate():
            self.g["puzzle_solved"] = True
            self.g["set_message"]("Solved. Next puzzle...")
            self.advance_at = self.now() + 1.3
        else:
            self.g["set_message"]("Correct. Find mate after Black's reply." if self.g["human_color"] else "Correct. Find mate after White's reply.")
        return True

    def reply(self):
        if self.replay or not self.session:
            return
        reply = self.session.reply()
        if reply:
            move = chess.Move.from_uci(reply)
            if self.g["make_normal_move"](move):
                self.cue = None
                self.session.played.append(reply)
                self.g["puzzle_progress"] = len(self.session.played)

    def restore(self):
        g = self.g
        g["board"] = chess.Board(g["current_puzzle"]["fen"])
        g["move_log"].clear()
        g.update(last_move=None, selected_square=None, dragging=False, drag_piece=None,
                 pending_promotion=None, puzzle_solved=False, puzzle_progress=0,
                 game_over_sound_played=False, ai_wait_frames=0)
        g["reset_adjudication"]()
        g["update_message"]()
        g["update_advantage"]()

    def start(self, hint=False):
        if not self.session:
            return
        # Further Hint clicks must not rewind an in-progress demonstration.
        if hint and self.replay:
            return
        sequence = list(lines(self.g["current_puzzle"]))
        prefix = tuple(move.uci() for move in self.g["board"].move_stack)
        matching = next((i for i, line in enumerate(sequence)
                         if len(prefix) < len(line) and tuple(line[:len(prefix)]) == prefix), None)
        if (hint and self.g["current_puzzle"]["type"] == "Mate in 2"
                and not self.hint_armed and matching is not None):
            self.cue = chess.Move.from_uci(sequence[matching][len(prefix)])
            self.hint_armed = True
            self.notation = "Hint: " + self.g["board"].san(self.cue) + " · Show Hint again to replay the finish."
            self.g["set_message"](self.notation)
            return
        resume = hint and matching is not None
        self.cancel()
        self.sequence = sequence
        self.line_number = matching if resume else 0
        self.step = len(prefix) if resume else 0
        self.replay = True
        self.hint = hint
        self.notation = ""
        if not resume:
            self.restore()
        self.next_at = self.now()

    def tick(self):
        if self.advance_at is not None and self.now() >= self.advance_at:
            self.advance_at = None
            self.g["load_puzzle"](self.routine)
            return
        if not self.replay or self.now() < self.next_at:
            return
        if self.animation:
            move = self.animation[0]
            self.animation = None
            self.g["make_normal_move"](move)
            self.g["set_message"](self.notation + (" · checkmate" if self.g["board"].is_checkmate() else ""))
            self.step += 1
            self.cue = None
            self.next_at = self.now() + 0.55
            return
        line = self.sequence[self.line_number]
        if self.step >= len(line):
            self.line_number = (self.line_number + 1) % len(self.sequence)
            self.step = 0
            self.restore()
            self.next_at = self.now() + 0.9
            return
        board = self.g["board"]
        move = chess.Move.from_uci(line[self.step])
        if self.cue is None:
            self.cue = move
            root = chess.Board(self.g["current_puzzle"]["fen"])
            notation = []
            for token in line:
                item = chess.Move.from_uci(token)
                notation.append(root.san(item))
                root.push(item)
            self.notation = "Replay " + str(self.line_number + 1) + "/" + str(len(self.sequence)) + ": " + " ".join(notation)
            self.g["set_message"](self.notation)
            self.next_at = self.now() + (1.0 if self.hint else 0.65)
        else:
            self.animation = (move, board.piece_at(move.from_square), self.now(), 0.48)
            self.next_at = self.now() + 0.48
