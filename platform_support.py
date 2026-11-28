"""Native platform paths and font fallbacks; Windows keeps its portable layout."""
import os
from pathlib import Path
import sys


def application_folder():
    if getattr(sys, "frozen", False):
        executable = Path(sys.executable).resolve()
        if sys.platform == "darwin":
            bundle = next((p for p in executable.parents if p.name.endswith(".app")), None)
            if bundle:
                return bundle.parent
        return executable.parent
    if getattr(sys, "_MEIPASS", None):
        return Path(sys._MEIPASS).resolve().parent
    return Path(__file__).resolve().parent


def preference_file():
    if "--native-report" in sys.argv and os.environ.get("ASCENSION_CHESS_TEST_SETTINGS"):
        return Path(os.environ["ASCENSION_CHESS_TEST_SETTINGS"])
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/The Ascension Advanced Chess/settings.json"
    if os.name != "nt":
        return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "the-ascension-advanced-chess/settings.json"
    return application_folder() / "settings.json"


def font(pygame, name, size, bold=False):
    if os.name != "nt" and name in ("Consolas", "Segoe UI Symbol"):
        filename = "DejaVuSans.ttf" if name == "Segoe UI Symbol" else "DejaVuSansMono.ttf"
        root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        path = root / "data/fonts" / filename
        if path.is_file():
            result = pygame.font.Font(str(path), size)
            result.set_bold(bold)
            return result
    return pygame.font.SysFont(name, size, bold=bold)
