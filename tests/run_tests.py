"""Run all source regressions offscreen and clean up the analysis worker."""
from pathlib import Path
import sys
import faulthandler
import os
faulthandler.dump_traceback_later(int(os.environ.get("CHESS_TEST_TIMEOUT", "60")), exit=True)
import unittest

ROOT = Path(__file__).resolve().parents[1]
suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_*.py")
try:
    result = unittest.TextTestRunner(verbosity=2).run(suite)
finally:
    import test_chess
    test_chess.game.analysis_pool.shutdown(wait=True, cancel_futures=True)
    test_chess.pygame.quit()
faulthandler.cancel_dump_traceback_later()
sys.exit(0 if result.wasSuccessful() else 1)
