"""Release regressions: real ZIP contents, privacy and safe DLL de-duplication."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.package_release import create_windows_zip, source_files
from tools.runtime_layout import APP_EXE, WINDOWS_DOCUMENTS, checked_file, digest, runtime_files, trim_generated_runtime


class PackagingTests(unittest.TestCase):
    def write(self, root, relative, data=b"fixture"):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def fixture(self, root):
        for name in (APP_EXE, *WINDOWS_DOCUMENTS, "engines/README.txt", "LICENSES/required.txt"):
            self.write(root, name)
        self.write(root, "_internal/python314.dll")

    def manifest(self, root):
        files = [p for p in (root / "_internal").rglob("*") if p.is_file()]
        self.write(root, "BUILD_MANIFEST.json", json.dumps({
            "application": "The Ascension Advanced Chess v1.1.2",
            "exe_sha256": digest(root / APP_EXE).upper(),
            "files": [{"path": p.relative_to(root).as_posix(), "sha256": digest(p).upper()} for p in files],
        }).encode())

    def test_actual_windows_zip_omits_private_files_and_previous_clutter(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "build"
            self.fixture(root)
            for name in ("settings.json", "engines/Stockfish/engine.exe", "engines/Stockfish/network.nnue",
                         "engines/Other_UCI_Engine/placeholder.txt", "engines/README duplicate.txt",
                         "tests/test.py", "verification/report.json", "online/server.py", "data/duplicate.tsv",
                         "advanced_chess.pyw", "INSTALLATION.txt", "RELEASE_CHECKS.json",
                         "_internal/pygame/typing.pyi", "_internal/pygame/py.typed",
                         "_internal/pygame/tests/test.py", "_internal/pygame/docs/index.html",
                         "_internal/data/fonts/DejaVuSans.ttf",
                         "LICENSES/native-linux-only/COPYING", "LICENSES/macos-only/LICENSE", "LICENSES/DejaVu-2.37/LICENSE",
                         "_internal/_tcl_data/tzdata/America/New_York", "_internal/api-ms-win-test.dll"):
                self.write(root, name, b"PRIVATE_OR_REDUNDANT_CANARY")
            for name in ("_internal/SDL2.dll", "_internal/pygame/SDL2.dll"):
                self.write(root, name, b"identical DLL")
            self.write(root, "_internal/pygame/freesansbold.ttf", b"kept fallback font")
            self.write(root, "_internal/_tk_data/tkfbox.tcl", b"kept native picker")
            self.write(root, "LICENSES/upstream/test_license.py", b"required upstream notice")
            self.manifest(root)
            destination = Path(directory) / "windows.zip"
            create_windows_zip(root, destination)
            with zipfile.ZipFile(destination) as archive:
                self.assertIsNone(archive.testzip())
                for name in archive.namelist():
                    self.assertNotIn(b"PRIVATE_OR_REDUNDANT_CANARY", archive.read(name), name)
                self.assertIn("windows/_internal/pygame/SDL2.dll", archive.namelist())
                self.assertNotIn("windows/_internal/SDL2.dll", archive.namelist())
                self.assertIn("windows/_internal/pygame/freesansbold.ttf", archive.namelist())
                self.assertIn("windows/LICENSES/required.txt", archive.namelist())
                self.assertIn("windows/LICENSES/upstream/test_license.py", archive.namelist())
                self.assertIn("windows/_internal/_tk_data/tkfbox.tcl", archive.namelist())

    def test_different_dlls_with_same_name_require_review(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write(root, "_internal/SDL2.dll", b"one")
            self.write(root, "_internal/pygame/SDL2.dll", b"another")
            with self.assertRaisesRegex(ValueError, "Conflicting duplicate"):
                list(runtime_files(root))

    def test_dll_without_duplicate_is_retained(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write(root, "_internal/essential.dll")
            self.assertEqual(list(runtime_files(root)), [Path("_internal/essential.dll")])

    def test_build_trimming_is_scoped_and_preserves_runtime_and_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory) / "generated"
            root = parent / "The Ascension Advanced Chess"
            self.fixture(root)
            self.write(root, "_internal/pygame/types.pyi")
            settings = self.write(root, "settings.json", b'{"elo":2400}')
            with self.assertRaises(ValueError):
                trim_generated_runtime(root, parent / "wrong")
            removed = trim_generated_runtime(root, parent)
            self.assertIn("_internal/pygame/types.pyi", removed)
            self.assertTrue((root / "_internal/python314.dll").is_file())
            self.assertEqual(settings.read_bytes(), b'{"elo":2400}')
            self.assertEqual(trim_generated_runtime(root, parent), [])

    def test_corresponding_source_excludes_settings_engines_and_reports(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("advanced_chess.pyw", "build_windows.py", "tests/test_rules.py",
                         "third_party_sources/exact-source.tar.gz", "LICENSES/COPYING", "engines/README.txt",
                         "assets/icon/ivory-king-original.png", "assets/icon/app_icon.ico", "data/app_icon.png"):
                self.write(root, name)
            for name in ("settings.json", "tests/settings.json", "engines/Stockfish/engine.exe",
                         "engines/Stockfish/network.nnue", "engines/Other_UCI_Engine/placeholder.txt",
                         ".build/secret.txt", "verification/report.json", "tests/__pycache__/cache.pyc",
                         "verification/screenshot.png", "data/private-screenshot.png"):
                self.write(root, name, b"private")
            selected = {relative.as_posix() for _, relative in source_files(root)}
            self.assertIn("tests/test_rules.py", selected)
            self.assertIn("third_party_sources/exact-source.tar.gz", selected)
            for name in ("assets/icon/ivory-king-original.png", "assets/icon/app_icon.ico", "data/app_icon.png"):
                self.assertIn(name, selected)
            self.assertEqual({n for n in selected if n.startswith("engines/")}, {"engines/README.txt"})
            self.assertFalse(any("settings.json" in n or "secret" in n or "report.json" in n or "__pycache__" in n or "screenshot" in n for n in selected))

    def test_path_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                checked_file(Path(directory), "../outside.dll")


if __name__ == "__main__":
    unittest.main()
