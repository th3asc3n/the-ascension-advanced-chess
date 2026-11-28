"""Fail packaging if private files, developer runtime clutter or source are wrong."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import zipfile

from tools.runtime_layout import APP_EXE, digest, windows_files


def audit(root, windows_zip, source_zip):
    from tools.package_release import PACKAGING_REVISION, source_files
    root = Path(root)
    result = {"status": "passed", "packaging_revision": PACKAGING_REVISION,
              "personal_settings_or_engines_bundled": False, "assets": {}}
    for path in (windows_zip, source_zip):
        with zipfile.ZipFile(path) as archive:
            assert archive.testzip() is None
            names = archive.namelist()
            assert len(names) == len(set(names))
            prefix = path.stem + "/"
            expected = (set(windows_files(root)) if path == windows_zip else {p for _, p in source_files(root)})
            assert set(names) == {prefix + p.as_posix() for p in expected}, "Archive file list differs from the allowlist"
            for name in names:
                relative = PurePosixPath(name.removeprefix(prefix))
                assert not relative.is_absolute() and ".." not in relative.parts
                parts = tuple(p.casefold() for p in relative.parts)
                assert not any(p in (".git", ".venv", "__pycache__") for p in parts)
                assert relative.name.casefold() not in ("settings.json", "online_chess_handoff.txt", "crash_report.txt")
                assert not name.casefold().endswith((".pgn", ".sqlite", ".log"))
                if parts[0] == "engines":
                    assert parts == ("engines", "readme.txt"), "Engine files or placeholders entered the release"
                if name.casefold().endswith(".exe"):
                    assert path == windows_zip and relative.as_posix() == APP_EXE
                with archive.open(name) as stream:
                    assert hashlib.file_digest(stream, "sha256").hexdigest() == digest(root / Path(relative)), name
            assert "GNU GENERAL PUBLIC LICENSE" in archive.read(prefix + "LICENSE").decode("utf-8")
            assert "© 2026 The Ascension" in archive.read(prefix + "COPYRIGHT.txt").decode("utf-8")
            assert any(n.startswith(prefix + "LICENSES/") for n in names)
            if path == windows_zip:
                assert not any(PurePosixPath(n).parts[1] in ("tests", "verification", "online", "data") for n in names)
                assert not any(PurePosixPath(n).parts[1] != "LICENSES" and PurePosixPath(n).suffix.casefold() in (".py", ".pyw", ".pyi") for n in names)
                assert not any(n.endswith(("BUILD_MANIFEST.json", "RELEASE_MANIFEST.json", "RELEASE_CHECKS.json")) for n in names)
                result["windows_unpacked_bytes"] = sum(item.file_size for item in archive.infolist())
                result["windows_files"] = len(names)
                result["executable_sha256"] = digest(root / APP_EXE)
            else:
                sources = json.loads(archive.read(prefix + "third_party_sources/SOURCES.json"))
                for name, record in sources.items():
                    with archive.open(prefix + "third_party_sources/" + name) as stream:
                        assert hashlib.file_digest(stream, "sha256").hexdigest() == record["sha256"], name
                result["upstream_source_archives"] = len(sources)
                assert result["upstream_source_archives"] == 45
                for required in ("advanced_chess.pyw", "build_windows.py", "BUILDING.md", "requirements-build.lock", "tools/runtime_layout.py", "tests/test_packaging.py"):
                    assert prefix + required in names, required
        result["assets"][path.name] = {"bytes": path.stat().st_size, "sha256": digest(path)}
    return result
