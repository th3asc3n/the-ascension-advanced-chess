"""Local-only integration candidate; explicitly configure proxy/auth to publish.

POST carries moves; one-second state polling provides reconnect-safe updates.
No WebSocket dependency or live website modifications are required to test it.
"""
from __future__ import annotations
import argparse
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Lock
import time
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rooms import MemberAuth, Rooms, RoomError
from position_analysis import analyse, meter_value
from move_advice import hint_text
from opening_catalog import OpeningCatalog


def make_handler(rooms, auth, origin, catalog):
    calls, rate_lock = defaultdict(deque), Lock()

    class Handler(BaseHTTPRequestHandler):
        server_version = "AdvancedChess"

        def log_message(self, *args):
            pass  # Never log cookies, account identifiers or request bodies.

        def send(self, status, data, content_type="application/json; charset=utf-8"):
            payload = json.dumps(data).encode() if not isinstance(data, bytes) else data
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(payload)

        def dispatch(self):
            path = urlparse(self.path).path
            if self.command == "GET" and path in ("/chess", "/chess/", "/chess/chess.js", "/chess/chess.css"):
                name = "index.html" if path.rstrip("/") == "/chess" else path.rsplit("/", 1)[1]
                types = {"index.html": "text/html; charset=utf-8", "chess.js": "text/javascript; charset=utf-8", "chess.css": "text/css; charset=utf-8"}
                return self.send(200, (Path(__file__).parent / "web" / name).read_bytes(), types[name])
            if not path.startswith("/api/chess/"):
                raise RoomError("Not found.", 404)
            write = self.command == "POST"
            if write and self.headers.get("Origin") != origin:
                raise RoomError("Invalid request origin.", 403)
            account = auth.authenticate(self.headers, write=write)
            bucket = (account, "write" if write else "read")
            with rate_lock:
                now = time.monotonic()
                queue = calls[bucket]
                while queue and queue[0] < now - 60:
                    queue.popleft()
                if len(queue) >= (60 if write else 180):
                    raise RoomError("Please wait before retrying.", 429)
                queue.append(now)
            if self.command == "GET" and path == "/api/chess/leaderboard":
                return self.send(200, {"pool": "assisted", "players": rooms.leaderboard()})
            if self.command == "GET" and path.startswith("/api/chess/rooms/"):
                return self.send(200, rooms.state(path.rsplit("/", 1)[1], account))
            if not write:
                raise RoomError("Not found.", 404)
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 4096 or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise RoomError("Invalid request body.")
            try:
                data = json.loads(self.rfile.read(length))
            except (ValueError, UnicodeError):
                raise RoomError("Invalid JSON.")
            if not isinstance(data, dict):
                raise RoomError("Invalid request.")
            if path == "/api/chess/create":
                result = rooms.create(account, str(data.get("initials", "")), data.get("side", "white"), data.get("mode", "Off"))
            elif path == "/api/chess/join":
                result = rooms.join(str(data.get("room", "")), account, str(data.get("initials", "")))
            elif path == "/api/chess/action":
                result = rooms.act(str(data.get("room", "")), account, data.get("revision"), data.get("action"), data.get("move"), data.get("requestId"))
            elif path == "/api/chess/advice":
                with rate_lock:
                    advice_queue = calls[(account, "advice")]
                    now = time.monotonic()
                    if advice_queue and now - advice_queue[-1] < 1:
                        raise RoomError("Analysis already requested. Please wait.", 429)
                    advice_queue.append(now)
                    while len(advice_queue) > 2:
                        advice_queue.popleft()
                board, revision = rooms.board_for_advice(str(data.get("room", "")), account)
                analysis = analyse(board, seconds=.35, multipv=3)
                result = {"revision": revision, "private": True, "move": analysis.best_move.uci() if analysis.best_move else None,
                          "explanation": hint_text(board, analysis, catalog), "opening": catalog.status(board),
                          "continuations": catalog.relationships(board), "whiteMeter": meter_value(analysis.white_cp), "source": "Built-in estimate"}
            else:
                raise RoomError("Not found.", 404)
            return self.send(200, result)

        def do_GET(self):
            try:
                self.dispatch()
            except RoomError as error:
                self.send(error.status, {"error": str(error)})
            except (ValueError, TypeError):
                self.send(400, {"error": "Invalid request."})
            except Exception:
                self.send(503, {"error": "Chess service unavailable. Retry shortly."})

        do_POST = do_GET

    return Handler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--members", type=Path, required=True, help="Read-only Ascension member database")
    parser.add_argument("--database", type=Path, required=True, help="Separate chess database")
    parser.add_argument("--port", type=int, default=8104)
    parser.add_argument("--origin", default="https://theascension.biz")
    args = parser.parse_args()
    rooms = Rooms(args.database)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(rooms, MemberAuth(args.members), args.origin, OpeningCatalog(ROOT / "data")))
    try:
        server.serve_forever()
    finally:
        server.server_close()
        rooms.close()


if __name__ == "__main__":
    main()
