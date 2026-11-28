"""Portable, atomic storage for the user's selected CPU difficulty."""
import json
import os
from pathlib import Path
import sys
import tempfile
from strength_levels import MIN_ELO, MAX_ELO

DEFAULT_ELO = 900


def settings_path():
    if getattr(sys, "frozen", False):
        folder = Path(sys.executable).resolve().parent
    elif getattr(sys, "_MEIPASS", None):
        folder = Path(sys._MEIPASS).resolve().parent
    else:
        folder = Path(__file__).resolve().parent
    return folder / "settings.json"


def _read(path):
    try:
        value = Path(path).read_text(encoding="utf-8-sig")
        parsed = json.loads(value)
        return parsed if isinstance(parsed, dict) else {}
    except (OSError, ValueError, UnicodeError):
        return {}


def load_elo(path=None):
    value = _read(path or settings_path()).get("elo", DEFAULT_ELO)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return DEFAULT_ELO
    if not MIN_ELO <= value <= MAX_ELO:
        return DEFAULT_ELO
    return int(value)


def save_elo(value, path=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not MIN_ELO <= value <= MAX_ELO:
        return False
    return _save({"elo": int(value)}, path)


def load_engine_path(path=None):
    value = _read(path or settings_path()).get("engine_path")
    return value if isinstance(value, str) and value else None


def save_engine_path(value, path=None):
    if value is not None and not isinstance(value, str):
        return False
    changes = {"engine_path": value}
    if value:
        changes["last_engine_path"] = value
    return _save(changes, path)


def load_last_engine_path(path=None):
    data = _read(path or settings_path())
    value = data.get("last_engine_path") or data.get("engine_path")
    return value if isinstance(value, str) and value else None


def _save(changes, path=None):
    path = Path(path or settings_path())
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = _read(path)
        data.update(changes)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=".settings-", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(data, stream, indent=2)
            stream.write("\n")
        os.replace(temporary, path)
        temporary = None
        return True
    except (OSError, ValueError, UnicodeError):
        return False
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
