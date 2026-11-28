"""Make clean Windows and corresponding-source ZIPs from this build checkout."""
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "The Ascension Advanced Chess"
PREFIX = "the-ascension-advanced-chess-v1.1.1"
OUT = ROOT / "dist"
WINDOWS = OUT / (PREFIX + "-windows-x64")
assert WINDOWS.resolve().parent == OUT.resolve() and OUT.resolve().parent == ROOT.resolve()
if WINDOWS.exists():
    previous = WINDOWS / "RELEASE_MANIFEST.json"
    assert previous.is_file(), "Refusing to replace an unrecognized output directory"
    assert json.loads(previous.read_text(encoding="utf-8"))["application"] == NAME + " v1.1.1"
    assert not WINDOWS.is_symlink() and not WINDOWS.is_junction()
    shutil.rmtree(WINDOWS)  # Only this verified, generated directory under ROOT/dist.
WINDOWS.mkdir(parents=True, exist_ok=True)
MANIFEST = json.loads((ROOT / "BUILD_MANIFEST.json").read_text(encoding="utf-8"))

def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def system_dll(relative):
    name = Path(relative).name.casefold()
    return name.startswith("api-ms-win-") or name in ("ucrtbase.dll", "vcruntime140.dll", "vcruntime140_1.dll")

def copy(source, relative):
    target = WINDOWS / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)

assert MANIFEST["application"] == NAME + " v1.1.1"
assert digest(ROOT / (NAME + ".exe")).upper() == MANIFEST["exe_sha256"]
for item in MANIFEST["files"]:
    relative = Path(item["path"])
    assert digest(ROOT / relative).upper() == item["sha256"], relative
    unused_pygame_data = relative.as_posix().startswith(("_internal/pygame/docs/", "_internal/pygame/examples/", "_internal/pygame/tests/"))
    if relative.parts[0] == "_internal" and not system_dll(relative) and not unused_pygame_data:
        copy(ROOT / relative, relative)
copy(ROOT / (NAME + ".exe"), NAME + ".exe")
copy(ROOT / "engines" / "README.txt", "engines/README.txt")
for name in ("README.md", "COPYRIGHT.txt", "LICENSE", "THIRD_PARTY_NOTICES.md", "ENGINE_GUIDE.md", "DISTRIBUTING.md", "START HERE.txt", "RELEASE_CHECKS.json"):
    copy(ROOT / name, name)
for path in (ROOT / "LICENSES").rglob("*"):
    if path.is_file():
        copy(path, path.relative_to(ROOT))
(WINDOWS / "SOURCE.txt").write_text(
    "Complete corresponding source, tests, build scripts, dependency source archives and notices:\n"
    "https://github.com/th3asc3n/the-ascension-advanced-chess/releases/tag/v1.1.1\n"
    f"Download {PREFIX}-source.zip from that same release alongside this Windows ZIP.\n"
    "Source is offered at no additional charge. GPL rights and upstream terms are in LICENSE and LICENSES.\n",
    encoding="utf-8")
files = [{"path": p.relative_to(WINDOWS).as_posix(), "size": p.stat().st_size, "sha256": digest(p)}
         for p in sorted(WINDOWS.rglob("*")) if p.is_file()]
(WINDOWS / "RELEASE_MANIFEST.json").write_text(json.dumps({
    "application": MANIFEST["application"], "exe_sha256": MANIFEST["exe_sha256"],
    "copyright": "© 2026 The Ascension", "engine_binaries_bundled": False,
    "personal_settings_included": False, "microsoft_system_dlls_bundled": False,
    "source_asset": PREFIX + "-source.zip", "files": files}, indent=2) + "\n", encoding="utf-8")
windows_zip = OUT / (PREFIX + "-windows-x64.zip")
with zipfile.ZipFile(windows_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
    for path in sorted(WINDOWS.rglob("*")):
        if path.is_file():
            archive.write(path, str(Path(WINDOWS.name) / path.relative_to(WINDOWS)))

source_zip = OUT / (PREFIX + "-source.zip")
source_files = []
for path in sorted(ROOT.rglob("*")):
    if not path.is_file():
        continue
    relative = path.relative_to(ROOT)
    if any(part in (".git", ".build", ".venv", "dist", "_internal", "__pycache__") for part in relative.parts):
        continue
    if relative.parts[0] == "verification" and path.suffix != ".py":
        continue
    if relative.parts[0] == "engines" and path.name != "README.txt":
        continue
    if path.suffix.casefold() in (".exe", ".pyc", ".pgn", ".log", ".sqlite", ".png"):
        continue
    if path.name in ("settings.json", "BUILD_MANIFEST.json"):
        continue
    source_files.append((path, relative))
with zipfile.ZipFile(source_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
    for path, relative in source_files:
        archive.write(path, str(Path(PREFIX + "-source") / relative))
for path in (windows_zip, source_zip):
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        names = archive.namelist()
        assert not any(Path(n).name in ("settings.json", "ONLINE_CHESS_HANDOFF.txt") for n in names)
        assert not any(Path(n).is_absolute() or ".." in Path(n).parts for n in names)
(OUT / "SHA256SUMS.txt").write_text("".join(digest(p) + "  " + p.name + "\n" for p in (windows_zip, source_zip)), encoding="utf-8")
print(json.dumps({"application": MANIFEST["application"], "windows": str(windows_zip), "windows_bytes": windows_zip.stat().st_size,
                  "source": str(source_zip), "source_bytes": source_zip.stat().st_size, "source_files": len(source_files)}, indent=2))
