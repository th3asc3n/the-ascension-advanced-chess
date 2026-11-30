The Ascension Advanced Chess v1.1.2

© 2026 The Ascension · GPL-3.0-or-later

Windows packaging revision 3 (2026-11-30): the selected Ivory King icon is now
embedded in the EXE in seven sizes and used by the application window. Windows
shortcuts inherit the same icon. Game features and the v1.1.2 version are retained;
the existing macOS and Linux downloads remain unchanged. Verification for this
revision: 153 source tests, 122 compiled checks, 27 offscreen UI scenarios,
separate-process ELO persistence, embedded icon resource comparison and Windows
Shell shortcut inheritance. The source includes the original PNG and icon rebuild
script. Native-port fallback fonts are excluded from the Windows runtime.

Packaging revision 2 (2026-11-28): the Windows download now uses the cleaned
runtime layout. The v1.1.2 executable and app features are unchanged. Duplicate
DLLs, type stubs, unused Tcl timezone data and developer reports are excluded;
tests, loose source and the inactive online prototype are supplied in the source
materials rather than the installed app. Build and package rules enforce these
exclusions, with regression tests and a file-by-file release audit. Licenses,
copyright, corresponding source and main documentation are retained. Personal
settings and third-party engine files are excluded from both release ZIPs.

Download **the-ascension-advanced-chess-v1.1.2-windows-x64.zip** for Windows 10/11 x64.
Extract the entire ZIP and launch **The Ascension Advanced Chess.exe** with its
_internal folder beside it. The Microsoft Visual C++ v14 x64 runtime is a system
prerequisite: https://aka.ms/vc14/vc_redist.x64.exe . This is an unsigned GUI build.

Download **the-ascension-advanced-chess-v1.1.2-source.zip** for complete corresponding
source, all 80 upstream source archives, original license notices, tests and build
instructions. Source is available at no extra charge alongside the Windows ZIP.
SHA256SUMS.txt verifies both assets. Retain both assets and the notices when
redistributing; users retain GPL rights to study, modify and redistribute.

Mate-in-two now uses two-stage hints: the first shows direction and the second
replays the remaining finish from the current position. Further Hint clicks do
not rewind an active replay. Mate-in-one hints and Show Solution keep their
looping demonstrations. Select a puzzle routine to resume solving.

Engine discovery remembers the previous executable after selecting Built-In,
finds nested EXEs under configured engine roots, uses portable relative paths for
app-local engines, and launches each engine in its own resource directory. A UCI
folder is unnecessary: engines/Stockfish/<engine>.exe is suitable. Keep companion
files with the engine. Selection validates a UCI handshake; discovery never runs
arbitrary candidates automatically.

No third-party engine is bundled. Stockfish official downloads and exact-version
source/license links, plus other optional engines, are documented in ENGINE_GUIDE.md.
The built-in engine remains selectable. Existing hints, opening lessons, puzzles,
variants, PGN history, optional clocks, saved ELO and maximized startup are retained.

Verification: 143 source tests, 122 compiled checks, 27 offscreen UI scenarios,
a clean hash-pinned rebuild, native maximized startup, and a real resource-dependent
UCI executable with spaces/Unicode paths plus Stockfish 18. Personal installed
settings and the running game are not modified. To migrate, copy your own
settings.json into the extracted folder after closing your old game yourself.

The naming search distinguishes this publisher-qualified title; it is not a
trademark clearance. OpenAstro remains a separate project and was not changed.
