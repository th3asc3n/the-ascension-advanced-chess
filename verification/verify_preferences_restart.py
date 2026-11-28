"""Verify compiled startup reads the setting saved by a separate process."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import frozen_app

parser = argparse.ArgumentParser()
parser.add_argument("--child", choices=("save", "load"))
parser.add_argument("--settings")
parser.add_argument("--result")
args = parser.parse_args()
if args.child:
    game = frozen_app.load_installed_code(args.settings)
    try:
        if args.child == "save":
            game.elo_slider.rect = frozen_app.pygame.Rect(0, 0, 200, 18)
            game.elo_slider.handle_event(frozen_app.pygame.event.Event(
                frozen_app.pygame.MOUSEBUTTONDOWN, button=1, pos=(200, 9)))
            game.elo_slider.handle_event(frozen_app.pygame.event.Event(
                frozen_app.pygame.MOUSEBUTTONUP, button=1, pos=(200, 9)))
        value = game.elo_slider.elo()
        assert value == 2800
        Path(args.result).write_text(json.dumps({"elo": value, "phase": args.child}), encoding="utf-8")
    finally:
        game.analysis_pool.shutdown(wait=True, cancel_futures=True)
        frozen_app.pygame.quit()
else:
    out = Path(__file__).resolve().parent / "preferences-checks"
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as folder:
        folder = Path(folder)
        settings = folder / "settings.json"
        for phase in ("save", "load"):
            command = [sys.executable, str(Path(__file__).resolve()), "--child", phase,
                       "--settings", str(settings), "--result", str(folder / (phase + ".json"))]
            completed = subprocess.run(command, capture_output=True, text=True, timeout=20,
                                       creationflags=subprocess.CREATE_NO_WINDOW)
            assert completed.returncode == 0, completed.stdout + completed.stderr
        manifest = json.loads((Path(__file__).resolve().parents[1] / "BUILD_MANIFEST.json").read_text(encoding="utf-8"))
        report = {"application": manifest["application"], "exe_sha256": manifest["exe_sha256"], "status": "passed",
                  "mode": "Two independent processes loading compiled application code with isolated preferences",
                  "saved": json.loads((folder / "save.json").read_text()),
                  "after_restart": json.loads((folder / "load.json").read_text()),
                  "desktop_input": False, "live_user_settings_modified": False}
        (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2), flush=True)
