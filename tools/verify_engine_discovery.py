"""Prove compiled engine selection/cwd using an explicitly supplied test engine."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "verification"))
import frozen_app as frozen

parser = argparse.ArgumentParser()
parser.add_argument("--fixture", required=True, help="Compiled tests/fixtures/resource_uci_engine.py")
parser.add_argument("--stockfish", help="Explicitly selected optional real engine to verify")
args = parser.parse_args()
game = None
old_hook = sys.excepthook

def wait_hint():
    end = time.monotonic() + 8
    while game.current_hint() is None:
        game.poll_analysis()
        assert time.monotonic() < end, "Hint did not finish"
        time.sleep(.005)
    assert game.current_hint().move in game.board.legal_moves

try:
    with tempfile.TemporaryDirectory(dir=ROOT / "verification") as directory:
        folder = Path(directory)
        settings = folder / "settings.json"
        settings.write_text(json.dumps({"elo": 2400, "custom": "preserve"}), encoding="utf-8")
        resource = folder / "Resource Engine with spaces Ω"
        resource.mkdir()
        executable = resource / "Resource Engine.exe"
        shutil.copy2(args.fixture, executable)
        (resource / "engine.cfg").write_text("resource-folder-ok", encoding="utf-8")
        game = frozen.load_installed_code(settings)
        with patch.object(game, "choose_engine_executable_dialog", return_value=str(executable)):
            assert game.cycle_engine_mode()
        assert game.stockfish_engine.id["name"] == "Resource UCI Test Engine"
        wait_hint()
        assert str(executable) in game.find_uci_engine_candidates()
        game.cycle_engine_mode()
        assert not game.engine_requested
        data = json.loads(settings.read_text())
        assert data["engine_path"] is None
        assert game.resolve_engine_path(data["last_engine_path"], game.engine_app_folder()) == executable
        assert data["elo"] == 2400 and data["custom"] == "preserve"
        with patch("tkinter.Tk", return_value=Mock()), \
             patch("tkinter.filedialog.askopenfilename", return_value=str(executable)) as dialog:
            assert game.choose_engine_executable_dialog() == str(executable)
            assert dialog.call_args.kwargs["initialdir"] == str(resource)
            assert dialog.call_args.kwargs["initialfile"] == executable.name

        # Reuse portable engine references under a second installation root.
        portable_a, portable_b = folder / "Portable A", folder / "Portable B"
        nested = portable_a / "engines" / "nested" / "Resource Engine"
        nested.mkdir(parents=True)
        shutil.copy2(executable, nested / executable.name)
        shutil.copy2(resource / "engine.cfg", nested / "engine.cfg")
        with patch.object(game, "engine_app_folder", return_value=portable_a), \
             patch.object(game, "choose_engine_executable_dialog", return_value=str(nested / executable.name)):
            assert game.cycle_engine_mode()
            wait_hint()
        game.stop_stockfish()
        saved = json.loads(settings.read_text())["engine_path"]
        assert saved == "engines/nested/Resource Engine/Resource Engine.exe"
        shutil.copytree(portable_a, portable_b)
        with patch.object(game, "engine_app_folder", return_value=portable_b):
            assert game.initialize_preferred_engine(force=True)
        assert Path(game.stockfish_path).is_relative_to(portable_b)
        game.cycle_engine_mode()
        tested_real = None
        if args.stockfish:
            with patch.object(game, "choose_engine_executable_dialog", return_value=str(Path(args.stockfish).resolve())):
                assert game.cycle_engine_mode()
            wait_hint()
            tested_real = game.stockfish_engine.id["name"]
            assert "Stockfish" in tested_real
        report = {"status": "passed", "application": game.APP_TITLE,
                  "exe_sha256": frozen.REPORT["exe_sha256"],
                  "relative_resource_engine": "passed UCI handshake and legal hint with engine.cfg relative to executable directory",
                  "path_spaces_and_unicode": "passed", "remembered_picker_directory": "passed",
                  "basic_preserves_engine_location": "passed", "portable_relative_engine_path": "passed",
                  "real_engine": tested_real, "elo_2400_and_unknown_settings": "preserved in isolated fixture",
                  "desktop_input": False, "personal_settings_modified": False}
        (ROOT / "verification" / "engine-discovery-proof.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2), flush=True)
finally:
    sys.excepthook = old_hook
    if game:
        game.analysis_pool.shutdown(wait=True, cancel_futures=True)
        game.stop_stockfish()
    frozen.pygame.quit()
