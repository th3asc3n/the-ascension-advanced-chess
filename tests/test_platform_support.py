"""Portable engine discovery, preference paths, and complete chess glyphs."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import platform_support
from engine_paths import engine_is_executable, discover_engines
from test_chess import game, pygame


class NativePlatformTests(unittest.TestCase):
    def test_mac_bundle_engines_live_beside_app(self):
        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory)/'Chess.app/Contents/MacOS/Chess'
            with patch.object(sys,'platform','darwin'), patch.object(sys,'frozen',True,create=True), patch.object(sys,'executable',str(executable)):
                self.assertEqual(platform_support.application_folder(),Path(directory).resolve())

    def test_mac_preferences_live_outside_signed_app(self):
        with patch.object(sys,'platform','darwin'):
            self.assertEqual(platform_support.preference_file(),Path.home()/'Library/Application Support/The Ascension Advanced Chess/settings.json')

    @unittest.skipUnless(sys.platform.startswith('linux'),'Linux XDG configuration')
    def test_linux_uses_xdg_settings_and_only_executable_candidates(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with patch.dict(os.environ,{'XDG_CONFIG_HOME':str(root)}):
                self.assertEqual(platform_support.preference_file(),root/'the-ascension-advanced-chess/settings.json')
            engine=root/'engines/nested/stockfish';engine.parent.mkdir(parents=True);engine.touch();engine.chmod(0o755)
            text=root/'engines/readme';text.touch();text.chmod(0o644)
            self.assertTrue(engine_is_executable(engine))
            self.assertFalse(engine_is_executable(text))
            self.assertEqual(discover_engines([root/'engines']),[engine.resolve()])

    def test_portable_fonts_include_every_chess_piece(self):
        root=Path(__file__).resolve().parents[1]
        for name in ('DejaVuSans.ttf','DejaVuSansMono.ttf'):
            self.assertTrue((root/'data/fonts'/name).is_file())
        font=pygame.font.Font(str(root/'data/fonts/DejaVuSans.ttf'),48)
        self.assertTrue(all(metric is not None for metric in font.metrics('♔♕♖♗♘♙♚♛♜♝♞♟')))
