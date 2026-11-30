"""Build and replace this portable installation in place after regression checks.

Run with a Python environment containing requirements-build.txt. The optional
engine directory is left intact; building never starts an external chess engine.
"""
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys
from tools.runtime_layout import trim_generated_runtime

ROOT = Path(__file__).resolve().parent
VERSION = "1.1.2"
STAGING = ROOT / ".build"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest().upper()


def run(args):
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    command = [str(a) for a in args]
    if Path(command[0]).name.casefold() == "pythonw.exe":
        # A hidden console interpreter preserves redirected build/test streams.
        command[0] = str(Path(command[0]).with_name("python.exe"))
    subprocess.run(command, cwd=ROOT, check=True, creationflags=flags,
                   stdin=subprocess.DEVNULL, stdout=sys.stdout, stderr=sys.stderr)


def build():
    STAGING.mkdir(exist_ok=True)
    run([sys.executable, ROOT / "tests" / "run_tests.py"])
    metadata = STAGING / "windows_version.txt"
    metadata.write_text('''VSVersionInfo(
  ffi=FixedFileInfo(filevers=(1,1,2,0), prodvers=(1,1,2,0), mask=0x3f,
                   flags=0, OS=0x40004, fileType=1, subtype=0, date=(0,0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('FileDescription', 'The Ascension Advanced Chess'),
    StringStruct('FileVersion', '1.1.2'),
    StringStruct('ProductName', 'The Ascension Advanced Chess'),
    StringStruct('LegalCopyright', '© 2026 The Ascension'),
    StringStruct('ProductVersion', '1.1.2'),
    StringStruct('OriginalFilename', 'The Ascension Advanced Chess.exe')])]),
    VarFileInfo([VarStruct('Translation', [1033,1200])])])
''', encoding="utf-8")
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir",
         "--windowed", "--noupx", "--icon", ROOT / "assets/icon/app_icon.ico", "--name", "The Ascension Advanced Chess",
         "--distpath", STAGING / "dist", "--workpath", STAGING / "work",
         "--specpath", STAGING, "--version-file", metadata,
         "--collect-data", "pygame", "--add-data", str(ROOT / "data") + ";data",
         ROOT / "advanced_chess.pyw"])
    app = STAGING / "dist" / "The Ascension Advanced Chess"
    trimmed = trim_generated_runtime(app, STAGING / "dist")
    print("Excluded non-runtime build files:", len(trimmed), flush=True)
    exe = app / "The Ascension Advanced Chess.exe"
    if not exe.is_file():
        raise RuntimeError("Build did not create The Ascension Advanced Chess.exe")
    import pefile
    with pefile.PE(str(exe)) as executable:
        if executable.OPTIONAL_HEADER.Subsystem != 2:
            raise RuntimeError("Refusing to install a console executable; Windows GUI subsystem required.")
    if (ROOT / "BUILD_MANIFEST.json").exists():
        previous = json.loads((ROOT / "BUILD_MANIFEST.json").read_text(encoding="utf-8"))["application"].split("v")[-1]
        backup = ROOT / "verification" / ("previous-v" + previous)
        backup.mkdir(parents=True, exist_ok=True)
        for name in ("The Ascension Advanced Chess.exe", "BUILD_MANIFEST.json", "START HERE.txt"):
            source = ROOT / name
            if source.exists() and not (backup / name).exists():
                shutil.copy2(source, backup / name)
    # Detect a running installation before replacing any runtime component.
    for path in [exe] + [p for p in (app / "_internal").rglob("*") if p.is_file()]:
        target = ROOT / path.relative_to(app)
        if target.exists():
            try:
                with target.open("r+b"):
                    pass
            except PermissionError as error:
                raise RuntimeError(f"Close The Ascension Advanced Chess before replacing locked file: {target}") from error
    # Never clean the user's installation or optional engines. Copy only new
    # application runtime files after the build and regression suite succeed.
    shutil.copytree(app / "_internal", ROOT / "_internal", dirs_exist_ok=True)
    shutil.copy2(exe, ROOT / "The Ascension Advanced Chess.exe")
    readme = ROOT / "START HERE.txt"
    previous_text = readme.read_text(encoding="utf-8")
    readme.write_text(re.sub(r"The Ascension Advanced Chess v\d+\.\d+\.\d+", "The Ascension Advanced Chess v" + VERSION, previous_text), encoding="utf-8")
    manifest = {
        "application": "The Ascension Advanced Chess v" + VERSION,
        "copyright": "© 2026 The Ascension",
        "build_mode": "PyInstaller onedir + windowed + noupx (unsigned)",
        "built_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_sha256": sha(ROOT / "advanced_chess.pyw"),
        "exe_sha256": sha(ROOT / "The Ascension Advanced Chess.exe"),
        "windows_subsystem": "GUI (no console)",
        "opening_data_commit": (ROOT / "data" / "COMMIT.txt").read_text().strip(),
        "packages": {p: importlib.metadata.version(p) for p in ("chess", "pygame-ce", "pyinstaller")},
        "engines_included": [p.relative_to(ROOT).as_posix() for p in (ROOT / "engines").rglob("*.exe")],
        "files": [],
    }
    files = list((ROOT / "_internal").rglob("*")) + list((ROOT / "data").glob("*"))
    files += [ROOT / n for n in ("The Ascension Advanced Chess.exe", "advanced_chess.pyw", "opening_catalog.py",
                                "position_analysis.py", "move_advice.py", "chess_panels.py", "chess_rules.py", "chess_preferences.py", "build_windows.py", "TODO.txt",
                                "opening_browser.py", "puzzle_training.py", "puzzle_coach.py", "chess_variants.py", "game_clock.py", "strength_levels.py", "window_startup.py", "engine_paths.py", "platform_support.py", "engine_picker_worker.py", "UPGRADE_CHECKLIST.txt")]
    files += [ROOT / "assets/icon/app_icon.ico", ROOT / "assets/icon/ivory-king-original.png"]
    files += [p for p in (ROOT / "online").rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".html", ".css", ".js", ".txt")]
    for path in sorted(files):
        if path.is_file():
            manifest["files"].append({"path": path.relative_to(ROOT).as_posix(),
                                      "size": path.stat().st_size, "sha256": sha(path)})
    (ROOT / "BUILD_MANIFEST.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Updated in place:", ROOT / "The Ascension Advanced Chess.exe", flush=True)
    print("Version:", VERSION, "SHA256:", manifest["exe_sha256"], flush=True)


if __name__ == "__main__":
    build()
