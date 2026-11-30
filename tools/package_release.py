"""Make minimal Windows and complete corresponding-source release archives."""
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.runtime_layout import APP_EXE, checked_file, digest, windows_files

NAME = "The Ascension Advanced Chess"
PREFIX = "the-ascension-advanced-chess-v1.1.2"
PACKAGING_REVISION = 3
SOURCE_TREES = {".github", "assets", "data", "tests", "tools", "verification", "online", "LICENSES", "third_party_sources", "vendor"}
SOURCE_ROOT_FILES = {
    ".gitattributes", ".gitignore", "BUILD_WINDOWS_EXE.cmd", "requirements-build.txt",
    "requirements-build.lock", "LICENSE", "COPYRIGHT.txt", "SOURCE.txt", "START HERE.txt",
    "TODO.txt", "UPGRADE_CHECKLIST.txt",
}


def source_files(root):
    """Complete source, without traversing installs, engines or build outputs."""
    root = Path(root).resolve()
    for path in sorted(root.iterdir()):
        if path.is_file() and (path.name in SOURCE_ROOT_FILES or path.suffix in (".py", ".pyw", ".md")):
            checked_file(root, path.name)
            yield path, Path(path.name)
    for tree in sorted(SOURCE_TREES):
        for path in sorted((root / tree).rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(root)
            parts = tuple(p.casefold() for p in relative.parts)
            if any(p in (".git", ".venv", ".build", "__pycache__") for p in parts):
                continue
            if path.name.casefold() in ("settings.json", "online_chess_handoff.txt", "crash_report.txt"):
                continue
            if path.suffix.casefold() in (".exe", ".dll", ".pyd", ".pyc", ".pyo", ".pgn", ".log", ".sqlite"):
                continue
            if path.suffix.casefold() == ".png" and relative.as_posix() not in ("assets/icon/ivory-king-original.png", "data/app_icon.png"):
                continue
            if tree == "verification" and path.suffix != ".py" and path.name != "README.txt":
                continue
            checked_file(root, relative)
            yield path, relative
    yield checked_file(root, "engines/README.txt"), Path("engines/README.txt")


def create_windows_zip(root, destination):
    root = Path(root).resolve()
    manifest = json.loads((root / "BUILD_MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["application"] == NAME + " v1.1.2"
    assert digest(root / APP_EXE).upper() == manifest["exe_sha256"]
    # Packaging scripts may change without recompiling the unchanged game.
    # Still verify every input belonging to the compiled app and its runtime.
    for item in manifest["files"]:
        relative = Path(item["path"])
        if relative.parts[0] == "_internal" or (relative.suffix in (".py", ".pyw") and relative.name != "build_windows.py"):
            assert digest(checked_file(root, relative)).upper() == item["sha256"], relative
    records = []
    prefix = destination.stem
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for relative in sorted(set(windows_files(root))):
            path = checked_file(root, relative)
            archive.write(path, str(Path(prefix) / relative))
            records.append({"path": relative.as_posix(), "size": path.stat().st_size, "sha256": digest(path)})
    return {"application": manifest["application"], "packaging_revision": PACKAGING_REVISION,
            "exe_sha256": manifest["exe_sha256"], "copyright": "© 2026 The Ascension",
            "engine_binaries_bundled": False, "personal_settings_included": False,
            "source_asset": PREFIX + "-source.zip", "files": records}


def package():
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    windows_zip = out / (PREFIX + "-windows-x64.zip")
    windows_manifest = create_windows_zip(ROOT, windows_zip)
    # Developer inventories belong beside the build outputs, outside the app.
    (out / (PREFIX + "-windows-x64.manifest.json")).write_text(json.dumps(windows_manifest, indent=2) + "\n", encoding="utf-8")
    source_zip = out / (PREFIX + "-source.zip")
    source = list(source_files(ROOT))
    with zipfile.ZipFile(source_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path, relative in source:
            archive.write(path, str(Path(PREFIX + "-source") / relative))
    from tools.audit_release import audit
    report = audit(ROOT, windows_zip, source_zip)
    (out / "SHA256SUMS.txt").write_text("".join(digest(p) + "  " + p.name + "\n" for p in (windows_zip, source_zip)), encoding="utf-8")
    (out / "PACKAGE_AUDIT.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    package()
