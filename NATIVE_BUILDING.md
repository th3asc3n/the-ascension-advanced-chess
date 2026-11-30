# Native macOS and Linux previews

The Windows v1.1.2 executable and its existing download remain unchanged.
Native ports use the same chess rules, hints, lessons, puzzles, clocks and theme.
The macOS builds are unsigned previews with no Apple Developer ID signature or
notarization. They have automated runner coverage, not physical-device or
Gatekeeper approval certification.

## Downloads and settings

- macOS Apple Silicon: choose macos-arm64-unsigned-preview.zip.
- macOS Intel: choose macos-x64-unsigned-preview.zip.
- Linux x64: choose linux-x64.tar.gz. The baseline is Ubuntu 22.04 x64.
- Mac Ivory King revision: use source.zip plus macos-icon-source-update.zip on the
  same release. See MACOS_ICON_BUILDING.md for exact names, hashes and extraction.
- Unchanged Linux build: its complete corresponding source remains native-source.zip.

Keep the extracted package together. On macOS open The Ascension Advanced
Chess.app. On Linux run the executable inside the The Ascension Advanced Chess
directory. Settings are written outside the application: macOS uses
~/Library/Application Support/The Ascension Advanced Chess/settings.json; Linux
uses $XDG_CONFIG_HOME/the-ascension-advanced-chess/settings.json, defaulting to
~/.config. New profiles start at 900 with clocks Off. The Windows portable settings
location is unchanged.

The Mac Ivory King build generates an ICNS from the approved original artwork
using Apple's iconutil, embeds it before ad-hoc signing and validates its decoded
256-pixel representation against the window icon. Both source archives listed
in MACOS_ICON_BUILDING.md must remain available for this Mac revision.

Native UCI engines must match the operating system and CPU. Put extracted engines
and companion resources under engines beside the Mac app bundle or the Linux
executable, or select a trusted executable elsewhere. Unix engines need executable
permissions. Windows PE .exe files do not run on macOS/Linux. Trusted wrappers can
be used if they speak UCI. No third-party engine is bundled. Official Stockfish
downloads: https://stockfishchess.org/download/ . Preserve its exact-version source
and license if redistributing an engine yourself.

## Build on the target operating system

Use CPython 3.14.6 and an isolated checkout. The GitHub native-desktop workflow uses
Ubuntu 22.04 x64, macOS 15 Apple Silicon and macOS 15 Intel runners.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements-build.lock
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python tests/run_tests.py
python tools/build_native.py
```

Outputs are under dist/native. The build runs real compiled-executable checks,
including native UCI subprocess/cwd/remembered-path handling, legal advice,
opening lessons, puzzle replay and advance, draws, history, clocks, font glyphs,
and ELO persistence across separate launches. All test settings and engine
fixtures stay outside the application package. UI scenarios use SDL dummy
drivers, followed by a normal window and Tk file-picker toolkit check on the
remote Mac display or virtual Linux display. Physical-device appearance and
installation trust still need device testing.

## Corresponding native dependency sources

third_party_sources/SOURCES.json pins the original archives and digests. The
native wheel build scripts and patches from the exact pygame-ce 2.5.8 commit
are retained under third_party_sources/native-wheel-build. They identify the
native SDL, image/font/audio libraries and their SHA512-verified source archives.
Keep the original notices in LICENSES. Rebuild covered libraries as shared
libraries and keep them replaceable; neither signatures nor packaging grant
permission to remove GPL rights. Build upstream dependency scripts in an isolated
builder: their original macOS setup includes cleanup operations intended for CI.

DejaVu 2.37 TTFs are unmodified; original editable font sources, copyrights and
licenses accompany them. CPython, python-chess, pygame-ce, PyInstaller and their
upstream build instructions remain included. Platform reports identify collected
libraries and OS package versions; system-package copyrights are retained.
Exact Ubuntu source descriptors, upstream archives and packaging patches for
collected Linux system libraries accompany the native source ZIP. Their original
URLs and SHA256 hashes are in third_party_sources/LINUX_SYSTEM_SOURCES.json;
Git checkouts can retrieve them with python tools/fetch_system_sources.py.

No personal settings, saved games, credentials or optional engines belong in
release uploads. Preserve the copyright, all applicable licenses and complete
corresponding source beside each published platform binary.
