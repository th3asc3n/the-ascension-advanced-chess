"""Two 10+5 countdown clocks with an explicit three-position switch."""
from __future__ import annotations
import time


class GameClock:
    MODES = ("Manual", "Off", "Auto")

    def __init__(self, now=time.monotonic, initial=600, increment=5):
        self.now = now
        self.initial, self.increment = initial, increment
        self.mode = "Off"
        self.reset()

    def reset(self):
        self.remaining = {True: float(self.initial), False: float(self.initial)}
        self.running = None
        self.started = None
        self.paused = True
        self.pending_turn = None
        self.flagged = None
        self.history = []

    def snapshot(self):
        self.settle()
        return (dict(self.remaining), self.running, self.paused, self.pending_turn, self.flagged)

    def restore(self, state, resume=True):
        self.remaining, self.running, self.paused, self.pending_turn, self.flagged = state
        self.remaining = dict(self.remaining)
        if not resume:
            self.running, self.paused = None, True
        self.started = self.now() if self.running is not None else None

    def record(self):
        self.history.append(self.snapshot())

    def undo(self, count):
        for _ in range(min(count, len(self.history))):
            self.restore(self.history.pop())

    def settle(self):
        if self.running is not None:
            stamp = self.now()
            self.remaining[self.running] = max(0, self.remaining[self.running] - max(0, stamp - self.started))
            if self.remaining[self.running] <= 0:
                self.flagged = self.running
            self.started = stamp

    def set_mode(self, mode, turn):
        if mode not in self.MODES:
            raise ValueError("Invalid clock position")
        self.settle()
        self.mode, self.running, self.started = mode, None, None
        self.paused = True
        self.pending_turn = None

    def space(self, turn, finished=False):
        if self.mode == "Off" or finished:
            return False
        self.settle()
        if self.flagged is not None:
            return False
        if self.mode == "Manual" and self.pending_turn is not None:
            self.remaining[not self.pending_turn] += self.increment
            self.running, self.started = self.pending_turn, self.now()
            self.pending_turn, self.paused = None, False
            return True
        self.paused = self.running is not None
        self.running = None if self.paused else turn
        self.started = self.now() if self.running is not None else None
        return True

    def moved(self, new_turn, finished=False):
        self.settle()
        if self.mode == "Manual" and self.running is not None and not finished:
            self.pending_turn = new_turn
            return
        if self.mode == "Auto" and not self.paused and not finished:
            self.remaining[not new_turn] += self.increment
            self.running, self.started = new_turn, self.now()
        else:
            self.running, self.started = None, None
            self.paused = True

    def stop(self):
        self.settle()
        self.running, self.started, self.paused = None, None, True

    def seconds(self, color):
        value = self.remaining[color]
        if self.running == color:
            value -= max(0, self.now() - self.started)
        return max(0, value)

    def label(self, color):
        import math
        seconds = math.ceil(self.seconds(color))
        return f"{seconds // 60:02}:{seconds % 60:02}"
