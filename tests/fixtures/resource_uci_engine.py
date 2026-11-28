"""GPL-3.0-or-later test fixture: requires a file relative to its working folder."""
from pathlib import Path
import sys

if Path("engine.cfg").read_text().strip() != "resource-folder-ok":
    raise RuntimeError("Engine resource folder is wrong")
for line in sys.stdin:
    command = line.strip()
    if command == "uci":
        print("id name Resource UCI Test Engine\nuciok", flush=True)
    elif command == "isready":
        print("readyok", flush=True)
    elif command.startswith("go"):
        print("info depth 1 score cp 20 pv e2e4\nbestmove e2e4", flush=True)
    elif command == "quit":
        break
