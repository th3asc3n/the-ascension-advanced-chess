"""Exercise the installed executable's code without desktop or clipboard access.

Uses SDL's dummy video/audio drivers and application-local event injection.
The application modules and entry script are loaded from the installed
PyInstaller archive. Its existing build environment supplies the matching
Python, pygame-ce and python-chess runtime. No native UI automation is used.
"""
from __future__ import annotations

import hashlib
import io
import json
import marshal
import os
from pathlib import Path
import sys
import time
import types
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "verification" / "offscreen"
OUTPUT.mkdir(exist_ok=True)

from PyInstaller.archive.readers import CArchiveReader
import chess
import chess.pgn
import pygame

REPORT = {
    "mode": "Staged executable code, offscreen SDL event-loop checks",
    "desktop_input": False,
    "system_clipboard_access": False,
    "checks": [],
    "limitations": [
        "OS clipboard handoff is replaced by an in-memory clipboard.",
        "No live desktop input or native-window appearance was tested.",
        "Modeled outcome UI data uses an isolated fixture; real Stockfish synchronization is audited separately.",
    ],
}


def passed(name, **details):
    REPORT["checks"].append({"name": name, "status": "passed", **details})
    print("PASS:", name, flush=True)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest().upper()


def load_installed_code(settings_file=None):
    manifest = json.loads((ROOT / "BUILD_MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["application"] == "The Ascension Advanced Chess v1.1.2"
    assert digest(ROOT / "The Ascension Advanced Chess.exe") == manifest["exe_sha256"]
    for item in manifest["files"]:
        path = ROOT / item["path"]
        assert path.stat().st_size == item["size"], str(path)
        assert digest(path) == item["sha256"], str(path)
    REPORT["exe_sha256"] = manifest["exe_sha256"]
    passed("Staged executable and manifest integrity", files=len(manifest["files"]))
    archive = CArchiveReader(str(ROOT / "The Ascension Advanced Chess.exe"))
    pyz = archive.open_embedded_archive("PYZ.pyz")
    for name in ("platform_support", "strength_levels", "window_startup", "engine_paths", "game_clock", "chess_rules", "position_analysis", "opening_catalog", "move_advice", "chess_panels", "puzzle_training", "puzzle_coach", "chess_variants", "opening_browser", "chess_preferences"):
        module = types.ModuleType(name)
        module.__file__ = str(ROOT / "_internal" / (name + ".py"))
        sys.modules[name] = module
        exec(pyz.extract(name), module.__dict__)
        if name == "chess_preferences":
            # Audit copies must never overwrite the live user's preferences.
            private_settings = Path(settings_file) if settings_file else OUTPUT / ("settings-" + str(os.getpid()) + ".json")
            original_load, original_save = module.load_elo, module.save_elo
            original_load_engine, original_save_engine = module.load_engine_path, module.save_engine_path
            original_load_history = module.load_last_engine_path
            module.load_elo = lambda path=None, _load=original_load: _load(path or private_settings)
            module.save_elo = lambda value, path=None, _save=original_save: _save(value, path or private_settings)
            module.load_engine_path = lambda path=None, _load=original_load_engine: _load(path or private_settings)
            module.save_engine_path = lambda value, path=None, _save=original_save_engine: _save(value, path or private_settings)
            module.load_last_engine_path = lambda path=None, _load=original_load_history: _load(path or private_settings)
    module = types.ModuleType("frozen_advanced_verification")
    module.__file__ = str(ROOT / "_internal" / "advanced_chess.pyw")
    sys.modules[module.__name__] = module
    sys._MEIPASS = str(ROOT / "_internal")
    exec(marshal.loads(archive.extract("advanced_chess")), module.__dict__)
    assert pygame.display.get_driver() == "dummy"
    assert module.VERSION == "1.1.2"
    passed("Packaged application initializes without a desktop window")
    return module


