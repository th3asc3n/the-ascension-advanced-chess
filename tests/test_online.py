import hashlib
from contextlib import closing
from http.server import ThreadingHTTPServer
from http.client import HTTPConnection
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from threading import Thread
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "online"))
from rooms import Rooms, MemberAuth, RoomError
from server import make_handler
from test_chess import catalog


class OnlineRoomsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / "verification", prefix="rooms-test-")
        self.folder = Path(self.temp.name).resolve()
        assert self.folder.parent == (ROOT / "verification").resolve()
        self.time = 1000
        self.rooms = Rooms(self.folder / "chess.sqlite", now=lambda: self.time)

    def tearDown(self):
        self.rooms.close()
        self.temp.cleanup()

    def create(self, mode="Off"):
        room = self.rooms.create("account1", "AB", mode=mode)
        return self.rooms.join(room["room"], "account2", "CD")

    def test_legal_moves_revision_reconnect_and_duplicate_requests(self):
        state = self.create()
        code, revision = state["room"], state["revision"]
        state = self.rooms.act(code, "account1", revision, "move", "e2e4", "one")
        duplicate = self.rooms.act(code, "account1", revision, "move", "e2e4", "one")
        self.assertEqual(duplicate["moves"], ["e4"])
        with self.assertRaises(RoomError):
            self.rooms.act(code, "account2", revision, "move", "e7e5", "two")
        with self.assertRaises(RoomError):
            self.rooms.act(code, "account1", state["revision"], "move", "d2d4")
        with self.assertRaises(RoomError):
            self.rooms.act(code, "account2", state["revision"], "move", "e7e4")
        self.assertEqual(self.rooms.state(code, "account2")["fen"], state["fen"])
        self.rooms.close()
        self.rooms = Rooms(self.folder / "chess.sqlite", now=lambda: self.time)
        self.assertEqual(self.rooms.state(code, "account2")["moves"], ["e4"])

    def test_private_rooms_and_no_hints_or_account_ids_in_public_state(self):
        state = self.create()
        with self.assertRaises(RoomError):
            self.rooms.state(state["room"], "intruder")
        with self.assertRaises(RoomError):
            self.rooms.join(state["room"], "intruder", "EF")
        before = json.dumps(self.rooms.state(state["room"], "account2"), sort_keys=True)
        board, revision = self.rooms.board_for_advice(state["room"], "account1")
        self.assertEqual(board.fullmove_number, 1)
        self.assertEqual(revision, state["revision"])
        after = json.dumps(self.rooms.state(state["room"], "account2"), sort_keys=True)
        self.assertEqual(before, after)
        self.assertNotIn("account1", after)
        self.assertNotIn('"explanation"', after)
        self.assertNotIn('"continuations"', after)

    def test_auto_clock_pause_needs_both_players_and_resume(self):
        s = self.create("Auto")
        code = s["room"]
        with self.assertRaises(RoomError):
            self.rooms.act(code, "account1", s["revision"], "move", "e2e4")
        s = self.rooms.act(code, "account1", s["revision"], "press")
        self.time += 10
        s = self.rooms.act(code, "account1", s["revision"], "move", "e2e4")
        self.assertEqual(s["clock"]["white"], 595)
        s = self.rooms.act(code, "account2", s["revision"], "pause")
        self.assertFalse(s["clock"]["running"])
        self.time += 4
        s = self.rooms.act(code, "account1", s["revision"], "pause")
        self.assertIsNone(s["clock"]["running"])
        self.assertEqual(s["clock"]["black"], 596)
        self.time += 100
        s = self.rooms.act(code, "account1", s["revision"], "resume")
        self.assertIsNone(s["clock"]["running"])
        s = self.rooms.act(code, "account2", s["revision"], "resume")
        self.assertFalse(s["clock"]["running"])
        self.assertEqual(s["clock"]["black"], 596)

    def test_manual_handover_is_owned_by_mover(self):
        s = self.create("Manual")
        code = s["room"]
        s = self.rooms.act(code, "account1", s["revision"], "press")
        self.time += 3
        s = self.rooms.act(code, "account1", s["revision"], "move", "e2e4")
        self.assertTrue(s["clock"]["running"])
        with self.assertRaises(RoomError):
            self.rooms.act(code, "account2", s["revision"], "press")
        self.time += 2
        s = self.rooms.act(code, "account1", s["revision"], "press")
        self.assertFalse(s["clock"]["running"])
        self.assertEqual(s["clock"]["white"], 600)

    def test_results_ratings_saved_exactly_once(self):
        s = self.create()
        for token in ("f2f3", "e7e5", "g2g4", "d8h4"):
            actor = "account1" if s["turn"] == "white" else "account2"
            s = self.rooms.act(s["room"], actor, s["revision"], "move", token)
        self.assertEqual(s["result"]["pgn"], "0-1")
        for _ in range(5):
            self.rooms.state(s["room"], "account1")
        leaderboard = self.rooms.leaderboard()
        self.assertEqual([r["games"] for r in leaderboard], [1, 1])
        self.assertEqual([r["elo"] for r in leaderboard], [1216, 1184])


class OnlineHTTPTests(unittest.TestCase):
    setUp = OnlineRoomsTests.setUp
    tearDown = OnlineRoomsTests.tearDown
    def test_auth_origin_csrf_private_advice_and_two_client_sync(self):
        member_db = self.folder / "members.sqlite"
        with closing(sqlite3.connect(member_db)) as db:
            db.executescript("CREATE TABLE members(id TEXT PRIMARY KEY,enabled INTEGER);CREATE TABLE member_sessions(token_hash TEXT,member_id TEXT,csrf TEXT,expires_at INTEGER,last_seen INTEGER);")
            for i, raw in enumerate(("a"*64, "b"*64), 1):
                db.execute("INSERT INTO members VALUES (?,1)", ("account"+str(i),))
                db.execute("INSERT INTO member_sessions VALUES (?,?,?,?,?)", (hashlib.sha256(raw.encode()).hexdigest(), "account"+str(i), "csrf"+str(i), self.time*1000+3600000, self.time*1000))
            db.commit()
        auth = MemberAuth(member_db, now=lambda:self.time)
        origin = "https://theascension.biz"
        web_server = ThreadingHTTPServer(("127.0.0.1",0), make_handler(self.rooms, auth, origin, catalog))
        thread = Thread(target=web_server.serve_forever, daemon=True)
        thread.start()

        def request(path, data=None, actor=1, valid_origin=True, csrf=True):
            connection = HTTPConnection("127.0.0.1", web_server.server_port, timeout=5)
            headers = {"Cookie":"__Host-ascension_member="+("a" if actor==1 else "b")*64}
            if data is not None:
                headers.update({"Origin":origin if valid_origin else "https://untrusted.invalid", "Content-Type":"application/json", "X-CSRF-Token":"csrf"+str(actor) if csrf else "wrong"})
            # Reject-origin/CSRF probes are header-only: an unread entity can
            # cause Winsock to reset a closed HTTP/1.0 connection before the
            # client receives the rejection. Positive requests still send JSON.
            payload = json.dumps(data).encode() if data is not None and valid_origin and csrf else None
            connection.request("POST" if data is not None else "GET", path, payload, headers)
            response=connection.getresponse()
            payload=response.read()
            status=response.status
            connection.close()
            return status, json.loads(payload) if path.startswith("/api/") else payload

        try:
            self.assertEqual(request("/chess/")[0],200)
            self.assertEqual(request("/api/chess/create",{"initials":"AB"},valid_origin=False)[0],403)
            self.assertEqual(request("/api/chess/create",{"initials":"AB"},csrf=False)[0],403)
            status,s=request("/api/chess/create",{"initials":"AB"})
            self.assertEqual(status,200)
            code=s["room"]
            self.assertEqual(request("/api/chess/rooms/"+code,actor=2)[0],403)
            status,s=request("/api/chess/join",{"room":code,"initials":"CD"},actor=2)
            self.assertEqual(status,200)
            status,hint=request("/api/chess/advice",{"room":code})
            self.assertEqual(status,200)
            self.assertTrue(hint["private"])
            self.assertIsNotNone(hint["move"])
            status,s=request("/api/chess/action",{"room":code,"revision":s["revision"],"action":"move","move":"e2e4","requestId":"first"})
            self.assertEqual(status,200)
            status,other=request("/api/chess/rooms/"+code,actor=2)
            self.assertEqual(other["moves"],["e4"])
            self.assertNotIn("explanation",other)
            self.assertNotIn("continuations",other)
        finally:
            web_server.shutdown();web_server.server_close();thread.join(timeout=3)
