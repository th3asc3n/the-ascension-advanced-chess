"""Authoritative private rooms. No hint or strategy data enters shared state."""
from __future__ import annotations
import hashlib
import hmac
from contextlib import closing
import json
from http.cookies import SimpleCookie, CookieError
from pathlib import Path
import re
import secrets
import sqlite3
from threading import RLock
import time
import chess

from game_clock import GameClock
from chess_rules import automatic_result


class RoomError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class MemberAuth:
    """Read-only adapter to the existing Ascension member-session schema."""
    def __init__(self, path, now=time.time):
        self.path, self.now = Path(path), now

    def authenticate(self, headers, write=False):
        cookie = SimpleCookie()
        try:
            cookie.load(headers.get("Cookie", ""))
            raw = cookie["__Host-ascension_member"].value
        except (KeyError, ValueError, CookieError):
            raise RoomError("Sign in on The Ascension first.", 401)
        if not re.fullmatch(r"[a-f0-9]{64}", raw):
            raise RoomError("Invalid session.", 401)
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            row = db.execute("SELECT s.member_id,s.csrf,s.expires_at,s.last_seen,m.enabled FROM member_sessions s JOIN members m ON m.id=s.member_id WHERE s.token_hash=?",
                             (hashlib.sha256(raw.encode()).hexdigest(),)).fetchone()
        now = self.now() * 1000
        if not row or not row[4] or row[2] <= now or row[3] <= now - 30 * 60 * 1000:
            raise RoomError("Sign-in expired. Sign in again.", 401)
        if write and not hmac.compare_digest(str(headers.get("X-CSRF-Token", "")), row[1]):
            raise RoomError("Refresh your sign-in session.", 403)
        return row[0]


class Rooms:
    def __init__(self, path, now=time.time):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS chess_rooms(code TEXT PRIMARY KEY, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS chess_ratings(account TEXT PRIMARY KEY, rating REAL NOT NULL, games INTEGER NOT NULL, wins INTEGER NOT NULL, draws INTEGER NOT NULL, losses INTEGER NOT NULL, initials TEXT NOT NULL);
        """)
        self.db.commit()
        self.lock, self.now = RLock(), now
        self.live = {}

    def close(self):
        self.db.close()

    def _get(self, code):
        if not re.fullmatch(r"[A-Za-z0-9_-]{16}", code):
            raise RoomError("Room not found.", 404)
        if code not in self.live:
            row = self.db.execute("SELECT data FROM chess_rooms WHERE code=?", (code,)).fetchone()
            if not row:
                raise RoomError("Room not found.", 404)
            self.live[code] = json.loads(row[0])
        return self.live[code]

    def _save(self, room):
        self.db.execute("INSERT INTO chess_rooms VALUES (?,?) ON CONFLICT(code) DO UPDATE SET data=excluded.data", (room["code"], json.dumps(room)))
        self.db.commit()

    def _color(self, room, account):
        for color, player in room["players"].items():
            if player["account"] == account:
                return color == "white"
        raise RoomError("You are not a player in this room.", 403)

    def _board(self, room):
        board = chess.Board()
        for token in room["moves"]:
            board.push_uci(token)
        return board

    def _clock(self, room):
        c = GameClock(now=self.now)
        saved = room["clock"]
        c.mode, c.remaining = room["mode"], {True: saved["white"], False: saved["black"]}
        c.running = saved["running"]
        c.started = saved["started"]
        c.paused, c.pending_turn = saved["paused"], saved["pending"]
        c.flagged = saved["flagged"]
        c.settle()
        return c

    def _store_clock(self, room, clock):
        clock.settle()
        room["clock"] = {"white": clock.remaining[True], "black": clock.remaining[False],
                         "running": clock.running, "started": clock.started,
                         "paused": clock.paused, "pending": clock.pending_turn, "flagged": clock.flagged}

    def _finish(self, room, board, clock):
        if room["result"]:
            return
        result = automatic_result(board)
        if result:
            room["result"] = {"pgn": result.pgn, "reason": result.reason}
        elif clock.flagged is not None:
            winner = not clock.flagged
            drawn = board.has_insufficient_material(winner)
            room["result"] = {"pgn": "1/2-1/2" if drawn else "1-0" if winner else "0-1",
                              "reason": "Draw on time: no mating material." if drawn else ("White" if winner else "Black") + " wins on time."}
        if room["result"]:
            clock.stop()
            room["revision"] += 1
            self._rate(room)

    def _rate(self, room):
        if room["rated"] or len(room["players"]) != 2:
            return
        accounts = [room["players"][c]["account"] for c in ("white", "black")]
        rows = [self.db.execute("SELECT rating,games,wins,draws,losses FROM chess_ratings WHERE account=?", (a,)).fetchone() or (1200, 0, 0, 0, 0) for a in accounts]
        score = {"1-0": 1, "0-1": 0, "1/2-1/2": .5}[room["result"]["pgn"]]
        expected = 1 / (1 + 10 ** ((rows[1][0] - rows[0][0]) / 400))
        delta = 32 * (score - expected)
        for i, color in enumerate(("white", "black")):
            r, games, wins, draws, losses = rows[i]
            own = score if i == 0 else 1 - score
            self.db.execute("INSERT OR REPLACE INTO chess_ratings VALUES (?,?,?,?,?,?,?)", (accounts[i], r + (delta if i == 0 else -delta), games + 1, wins + (own == 1), draws + (own == .5), losses + (own == 0), room["players"][color]["initials"]))
        room["rated"] = True

    def create(self, account, initials, side="white", mode="Off"):
        if not re.fullmatch(r"[A-Z0-9]{1,4}", initials) or side not in ("white", "black") or mode not in GameClock.MODES:
            raise RoomError("Choose initials, a color and clock mode.")
        with self.lock:
            count = self.db.execute("SELECT count(*) FROM chess_rooms").fetchone()[0]
            if count >= 10000:
                raise RoomError("Room capacity reached.", 503)
            room = {"code": secrets.token_urlsafe(12), "players": {side: {"account": account, "initials": initials}},
                    "moves": [], "sans": [], "revision": 0, "result": None, "mode": mode,
                    "votes": {}, "ids": [], "rated": False}
            c = GameClock(now=self.now)
            c.mode = mode
            self._store_clock(room, c)
            self.live[room["code"]] = room
            self._save(room)
            return self.state(room["code"], account)

    def join(self, code, account, initials):
        if not re.fullmatch(r"[A-Z0-9]{1,4}", initials):
            raise RoomError("Use one to four initials.")
        with self.lock:
            room = self._get(code)
            if any(p["account"] == account for p in room["players"].values()):
                return self.state(code, account)
            if len(room["players"]) != 1:
                raise RoomError("Both seats are occupied.", 409)
            side = "black" if "white" in room["players"] else "white"
            room["players"][side] = {"account": account, "initials": initials}
            room["revision"] += 1
            self._save(room)
            return self.state(code, account)

    def state(self, code, account):
        with self.lock:
            room = self._get(code)
            color = self._color(room, account)
            board, clock = self._board(room), self._clock(room)
            self._finish(room, board, clock)
            self._store_clock(room, clock)
            self._save(room)
            return {"room": code, "revision": room["revision"], "you": "white" if color else "black",
                    "players": {c: p["initials"] for c, p in room["players"].items()},
                    "fen": board.fen(), "moves": room["sans"][:], "turn": "white" if board.turn else "black",
                    "legal": [m.uci() for m in board.legal_moves], "result": room["result"],
                    "clock": {**room["clock"], "mode": room["mode"], "increment": 5},
                    "pauseVotes": dict(room["votes"]), "assistance": "Allowed; private to each player", "ratingPool": "assisted"}

    def act(self, code, account, revision, action, value=None, request_id=None):
        with self.lock:
            room = self._get(code)
            color = self._color(room, account)
            key = account + ":" + str(request_id)
            if request_id and key in room["ids"]:
                return self.state(code, account)
            if revision != room["revision"]:
                raise RoomError("Position changed. Refresh before moving.", 409)
            if len(room["players"]) != 2:
                raise RoomError("Wait for your opponent.", 409)
            board, clock = self._board(room), self._clock(room)
            self._finish(room, board, clock)
            if room["result"]:
                self._store_clock(room, clock)
                self._save(room)
                raise RoomError("Game has ended.", 409)
            if action == "move":
                if board.turn != color or clock.pending_turn is not None:
                    raise RoomError("Wait for your turn and the clock handover.", 409)
                if room["mode"] != "Off" and clock.running is None:
                    raise RoomError("Start or resume the clock before moving.", 409)
                try:
                    move = board.parse_uci(value)
                except (ValueError, TypeError):
                    raise RoomError("Illegal move.")
                room["sans"].append(board.san(move))
                board.push(move)
                room["moves"].append(move.uci())
                clock.moved(board.turn, automatic_result(board) is not None)
                room["votes"] = {}
            elif action == "press":
                if clock.mode == "Off":
                    raise RoomError("Clocks are off.")
                if clock.pending_turn is not None:
                    if color != clock.running:
                        raise RoomError("Only the mover can hand over the clock.", 403)
                elif clock.running is not None or board.move_stack or color != chess.WHITE:
                    raise RoomError("Pausing or resuming requires both players; use the shared request.", 409)
                clock.space(board.turn)
                room["votes"] = {}
            elif action in ("pause", "resume"):
                if clock.mode == "Off":
                    raise RoomError("Clocks are off.")
                room["votes"]["white" if color else "black"] = action
                if len(room["votes"]) == 2 and len(set(room["votes"].values())) == 1:
                    if action == "pause":
                        clock.stop()
                    elif clock.running is None:
                        clock.space(board.turn)
                    room["votes"] = {}
            else:
                raise RoomError("Unknown room action.")
            self._finish(room, board, clock)
            self._store_clock(room, clock)
            room["revision"] += 1
            if request_id:
                room["ids"] = (room["ids"] + [key])[-128:]
            self._save(room)
            return self.state(code, account)

    def board_for_advice(self, code, account):
        with self.lock:
            room = self._get(code)
            color = self._color(room, account)
            board = self._board(room)
            if board.turn != color or room["result"]:
                raise RoomError("Advice is available on your turn.", 409)
            return board, room["revision"]

    def leaderboard(self):
        with self.lock:
            return [{"initials": row[0], "elo": round(row[1]), "games": row[2], "wins": row[3], "draws": row[4], "losses": row[5], "provisional": row[2] < 10}
                    for row in self.db.execute("SELECT initials,rating,games,wins,draws,losses FROM chess_ratings ORDER BY rating DESC,games DESC LIMIT 50")]
