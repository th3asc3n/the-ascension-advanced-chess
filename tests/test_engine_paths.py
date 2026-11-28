"""Regressions for remembered engines, extracted folders and relative resources."""
import json
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch
import chess_preferences as preferences
from engine_paths import discover_engines, engine_reference, picker_location, resolve_engine_path
from test_chess import game


class EnginePathTests(unittest.TestCase):
    def test_nested_executables_are_discovered_without_executing_or_using_empty_placeholders(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            empty = root / "engines" / "Stockfish"
            empty.mkdir(parents=True)
            actual = root / "engines" / "Other" / "windows" / "engine.EXE"
            actual.parent.mkdir(parents=True)
            actual.write_text("not executable; discovery only")
            actual.chmod(0o755)
            (actual.parent / "setup.exe").write_text("installer")
            found = discover_engines([root / "engines"])
            self.assertEqual(found, [actual.resolve()])
            self.assertEqual(picker_location(root, candidates=found), (str(actual.parent), actual.name))

    def test_saved_engine_outside_app_wins_over_placeholder_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            actual = root / "Installed Engine with spaces" / "engine.exe"
            actual.parent.mkdir()
            actual.touch()
            actual.chmod(0o755)
            app = root / "app"
            (app / "engines" / "Stockfish").mkdir(parents=True)
            self.assertEqual(picker_location(app, remembered=str(actual)), (str(actual.parent), actual.name))

    def test_portable_relative_engine_is_resolved_from_app_not_working_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            path = root / "engines" / "Engine with spaces" / "engine.exe"
            self.assertEqual(engine_reference(path, root), "engines/Engine with spaces/engine.exe")
            self.assertEqual(resolve_engine_path('"engines/Engine with spaces/engine.exe"', root), path)

    def test_basic_selection_preserves_last_engine_and_all_existing_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / "settings.json"
            settings.write_text(json.dumps({"elo": 2400, "custom": {"keep": True}}))
            preferences.save_engine_path("engines/Stockfish/stockfish.exe", settings)
            preferences.save_engine_path(None, settings)
            self.assertIsNone(preferences.load_engine_path(settings))
            self.assertEqual(preferences.load_last_engine_path(settings), "engines/Stockfish/stockfish.exe")
            self.assertEqual(preferences.load_elo(settings), 2400)
            self.assertEqual(json.loads(settings.read_text())["custom"], {"keep": True})

    def test_older_settings_migrate_history_without_changing_the_file(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / "settings.json"
            settings.write_text(json.dumps({"elo": 2400, "engine_path": "engines/old.exe"}))
            before = settings.read_bytes()
            self.assertEqual(preferences.load_last_engine_path(settings), "engines/old.exe")
            self.assertEqual(settings.read_bytes(), before)

    def test_engine_launch_uses_its_own_resource_directory_and_absolute_path(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            path = root / "engines" / "Resource Engine" / "engine.exe"
            path.parent.mkdir(parents=True)
            path.touch()
            engine = SimpleNamespace(options={}, id={"name": "Resource Engine"}, quit=Mock())
            saved = game.stockfish_engine, game.stockfish_path, game.engine_requested
            game.stockfish_engine = None
            try:
                with patch.object(game, "engine_app_folder", return_value=root), \
                     patch("chess.engine.SimpleEngine.popen_uci", return_value=engine) as launch:
                    self.assertTrue(game.start_engine_path("engines/Resource Engine/engine.exe"))
                    self.assertEqual(launch.call_args.args[0], str(path))
                    self.assertEqual(launch.call_args.kwargs["cwd"], str(path.parent))
                    if os.name == "nt":
                        self.assertIn("creationflags", launch.call_args.kwargs)
                    else:
                        self.assertNotIn("creationflags", launch.call_args.kwargs)
                game.stop_stockfish()
            finally:
                game.stockfish_engine, game.stockfish_path, game.engine_requested = saved

    def test_missing_path_is_rejected_before_launch(self):
        with tempfile.TemporaryDirectory() as directory:
            saved = game.stockfish_engine, game.stockfish_path, game.engine_requested
            game.stockfish_engine = None
            try:
                with patch.object(game, "engine_app_folder", return_value=Path(directory)), \
                     patch("chess.engine.SimpleEngine.popen_uci") as launch:
                    self.assertFalse(game.start_engine_path("missing.exe"))
                    launch.assert_not_called()
            finally:
                game.stockfish_engine, game.stockfish_path, game.engine_requested = saved
