"""Local protocol fixture, never distributed as an optional chess engine."""
import sys

settings = {"UCI_LimitStrength": "false", "Skill Level": "20"}
for raw in sys.stdin:
    command = raw.strip()
    if command == "uci":
        print("id name Protocol Fixture")
        print("option name MultiPV type spin default 1 min 1 max 3")
        print("option name UCI_LimitStrength type check default false")
        print("option name Skill Level type spin default 20 min 0 max 20")
        print("option name UCI_ShowWDL type check default false")
        print("uciok", flush=True)
    elif command == "isready":
        print("readyok", flush=True)
    elif command.startswith("setoption name "):
        name, value = command[15:].split(" value ")
        settings[name] = value
    elif command.startswith("go"):
        limited = settings["UCI_LimitStrength"].lower() == "true"
        print(f"info string limited={limited} skill={settings['Skill Level']}")
        for rank, (cp, pv) in enumerate(((35, "e2e4 e7e5"), (20, "d2d4 d7d5"), (-10, "g1f3 g8f6")), 1):
            print(f"info depth 12 multipv {rank} score cp {cp} wdl 400 500 100 pv {pv}")
        print("bestmove e2e4", flush=True)
    elif command == "quit":
        break
