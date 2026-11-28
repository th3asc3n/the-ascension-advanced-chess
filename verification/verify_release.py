"""Run rule and hint regressions against the compiled release, not source imports."""
import faulthandler
import importlib.util
import io
import json
from pathlib import Path
import sys
import types
import unittest

import frozen_app as frozen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "verification" / "release-checks"
OUT.mkdir(exist_ok=True)
faulthandler.dump_traceback_later(60, exit=True)
game = None
old_hook = sys.excepthook
try:
    game = frozen.load_installed_code()
    fixture = types.ModuleType("test_chess")
    fixture.game = game
    fixture.ROOT = ROOT
    fixture.catalog = game.opening_catalog
    sys.modules["test_chess"] = fixture
    suite = unittest.TestSuite()
    for name in ("test_rules", "test_advice", "test_hint_recovery", "test_preferences", "test_exchange_horizon", "test_upgrade", "test_online", "test_draw_cues", "test_strength_startup", "test_engine_paths", "test_puzzle_hints"):
        spec = importlib.util.spec_from_file_location("packaged_" + name, ROOT / "tests" / (name + ".py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    (OUT / "tests.log").write_text(stream.getvalue(), encoding="utf-8")
    import pefile
    with pefile.PE(str(ROOT / "The Ascension Advanced Chess.exe")) as exe:
        assert exe.OPTIONAL_HEADER.Subsystem == 2, "Console builds are not allowed"
        strings = {}
        for group in exe.FileInfo:
            for resource in group:
                for table in getattr(resource, "StringTable", []):
                    strings.update({key.decode(): value.decode() for key, value in table.entries.items()})
        assert strings["ProductName"] == "The Ascension Advanced Chess"
        assert strings["ProductVersion"] == "1.1.2"
        assert strings["LegalCopyright"] == "© 2026 The Ascension"
    report = {
        "application": game.APP_TITLE,
        "copyright": game.APP_COPYRIGHT,
        "exe_sha256": frozen.REPORT["exe_sha256"],
        "mode": "Compiled executable code, offscreen video and no desktop input",
        "tests": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
        "status": "passed" if result.wasSuccessful() else "failed",
        "windows_subsystem": "GUI (no console)", "executable_metadata": strings,
        "engine_protocol": "Local deterministic UCI fixture; real Stockfish audited separately",
        "draw_policy": "Completed threefold and 50-move situations end automatically per user preference",
    }
    (OUT / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(stream.getvalue(), flush=True)
    print("Metadata verified:", strings["ProductName"], strings["ProductVersion"], strings["LegalCopyright"], flush=True)
finally:
    faulthandler.cancel_dump_traceback_later()
    sys.excepthook = old_hook
    if game:
        game.analysis_pool.shutdown(wait=True, cancel_futures=True)
    frozen.pygame.quit()
sys.exit(0 if result.wasSuccessful() else 1)
