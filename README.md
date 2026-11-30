# The Ascension Advanced Chess v1.1.2

© 2026 The Ascension

A desktop chess application with a built-in opponent, optional UCI engines,
legal-move and engine hints, searchable opening lessons, puzzles, chess variants,
copyable PGN history and optional 10+5 countdown clocks.

## Windows download

Download the Windows ZIP from [The Ascension Advanced Chess releases](https://github.com/th3asc3n/the-ascension-advanced-chess/releases/tag/v1.1.2).
Extract the entire ZIP, then launch **The Ascension Advanced Chess.exe**. Keep `_internal` beside it.
Windows 10/11 x64 and the Microsoft Visual C++ v14 x64 runtime are required.
Use the [official Microsoft runtime installer](https://aka.ms/vc14/vc_redist.x64.exe)
if it is not already installed. Microsoft system DLLs are not redistributed here.

Windows packaging revision 3 adds the selected Ivory King icon to the EXE and
application window. Shortcuts inherit the embedded icon; existing Windows icon
caches may need refreshing. The application version remains v1.1.2.

The source ZIP on the same release includes application source, tests, build
scripts, the exact upstream source archives and their checksums. Both assets
must remain available together when redistributing this release.

## macOS and Linux previews

- [macOS Apple Silicon (arm64), unsigned preview](https://github.com/th3asc3n/the-ascension-advanced-chess/releases/download/v1.1.2/the-ascension-advanced-chess-v1.1.2-macos-arm64-unsigned-preview.zip)
- [macOS Intel (x64), unsigned preview](https://github.com/th3asc3n/the-ascension-advanced-chess/releases/download/v1.1.2/the-ascension-advanced-chess-v1.1.2-macos-x64-unsigned-preview.zip)
- [Linux x64 (Ubuntu 22.04 baseline)](https://github.com/th3asc3n/the-ascension-advanced-chess/releases/download/v1.1.2/the-ascension-advanced-chess-v1.1.2-linux-x64.tar.gz)

Keep each extracted package together. The Mac previews have no Apple Developer
ID signature or notarization. Each native target passed automated source and
compiled application checks on a remote Mac or Linux runner; physical-device
installation and other Linux distributions need further testing.

The Mac Ivory King revision uses **source.zip** plus **macos-icon-source-update.zip**,
listed with exact names and checksums in [MACOS_ICON_BUILDING.md](MACOS_ICON_BUILDING.md).
Both are on the [v1.1.2 release page](https://github.com/th3asc3n/the-ascension-advanced-chess/releases/tag/v1.1.2).
The unchanged Linux build remains paired with **native-source.zip**,
**SHA256SUMS_NATIVE.txt** and **NATIVE_RELEASE.json**. The source archives include
the original dependency sources and build scripts.
See [NATIVE_BUILDING.md](NATIVE_BUILDING.md) for settings locations, native engine
requirements and build instructions. Windows files remain unchanged. Android
and Google Play are recorded in [TODO.txt](TODO.txt) for later.

## Playing and settings

Fresh copies start with the built-in engine. Use **Chess Engine** to select an
optional engine executable; the same control returns to Built-In. The engine
choice and ELO target are saved locally in `settings.json`, which is excluded
from public packages. Windows keeps this beside the executable; macOS and Linux
use the user settings folders described in [NATIVE_BUILDING.md](NATIVE_BUILDING.md).
See [ENGINE_GUIDE.md](ENGINE_GUIDE.md).

Hints retain legal destinations and use the selected engine at full analysis
strength. Opponent ELO is separate. Built-in and below-native-floor strengths
are training estimates; selecting a number does not certify a human/FIDE rating.
2400 is an International Master target band; Grand Master targets start at 2500.

The window maximizes on launch. Clock mode defaults to Off; Manual / Off / Auto
and Space control the optional 10+5 clocks. Confirmed draws show both kings red
and upside down. Completed threefold repetition and 50-move conditions end
automatically under this app's casual-play policy; 75 moves and fivefold
repetition are automatic. Tournament claim procedures are not simulated.

Opening lessons support either side and continue normal play on the same board.
Puzzles accept every proved mating solution and automatically advance after
success. In mate-in-two, the first Show Hint shows the move direction; the second
replays the finish from the current position. Extra Hint clicks do not rewind
replay. Mate-in-one hints and Show Solution loop demonstrations until a puzzle
routine is selected. Games retains its panel while a setup or variant is played.

Online play and existing website sign-in are developed separately and are not
enabled by this desktop release.

## Updating your existing installation

For Windows, extract this release to a separate folder while the old game is running.
After closing the old game yourself, copy your own `settings.json` into the new
folder to retain ELO and the engine path. External engine files remain where
you installed them. Do not publish personal settings or saved games. This
packaging process never changes the installed user's settings.

## License and source

This program is free software: you can redistribute it and/or modify it under
the terms of GNU GPL version 3 or, at your option, any later version.
It comes WITHOUT ANY WARRANTY. See [LICENSE](LICENSE), [COPYRIGHT.txt](COPYRIGHT.txt)
and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
Recipients may study, modify, share and sell copies under those terms.

See [BUILDING.md](BUILDING.md) for source builds and native dependency rebuild
instructions, and [DISTRIBUTING.md](DISTRIBUTING.md) for redistribution requirements.
No external chess engine is bundled, and no third-party project endorsement is implied.
