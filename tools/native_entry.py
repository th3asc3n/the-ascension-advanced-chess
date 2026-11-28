"""Native desktop entry; its optional audit runs only in an isolated test profile."""
import os
from pathlib import Path
import sys

if '--engine-picker-worker' in sys.argv:
    from engine_picker_worker import main
    raise SystemExit(main(sys.argv[sys.argv.index('--engine-picker-worker')+1:]))

if "--native-report" in sys.argv:
    folder=Path(sys.argv[sys.argv.index("--native-report")+1]).resolve()
    folder.mkdir(parents=True,exist_ok=True)
    os.environ["ASCENSION_CHESS_TEST_SETTINGS"]=str(folder/"settings.json")

import native_game as game

if "--native-report" in sys.argv:
    if "--native-window-check" in sys.argv:
        from native_smoke import verify_window
        verify_window(game,folder)
    else:
        from native_smoke import verify
        verify(game,folder,restart="--restart-check" in sys.argv)
else:
    game.run()
