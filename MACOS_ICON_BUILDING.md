# macOS Ivory King icon revision — v1.1.2

© 2026 The Ascension · GPL-3.0-or-later

Both Mac previews use the selected Ivory King artwork for Finder/Dock and the
application window. They remain unsigned previews: an ad-hoc code signature is
checked, but there is no Apple Developer ID signature or notarization.
Windows and Linux downloads are unchanged by this Mac icon revision.

## Complete matching source

The complete corresponding source is supplied in two ZIPs on the same release:

1. `the-ascension-advanced-chess-v1.1.2-source.zip` — the full source and dependency base.
   SHA256: `f8fc4111f8361558c9ab0a31a291de786a7cf443306d4303631de534133dd040`.
2. `the-ascension-advanced-chess-v1.1.2-macos-icon-source-update.zip` — the matching
   Mac source update. Its SHA256 is in `SHA256SUMS_MACOS_ICON.txt`.

Both are downloadable at no charge at
https://github.com/th3asc3n/the-ascension-advanced-chess/releases/tag/v1.1.2 .
The source update includes a file inventory and hashes for the reconstructed
source tree. Preserve both archives, licenses and source instructions with any
redistribution. The old native-source.zip remains paired with the unchanged
Linux/earlier Mac build; it is not the full source for this icon revision.

Extract the full base and then overlay the Mac source update into the same
directory (both archives use the same top-level source directory):

```sh
unzip the-ascension-advanced-chess-v1.1.2-source.zip -d rebuild
unzip -o the-ascension-advanced-chess-v1.1.2-macos-icon-source-update.zip -d rebuild
cd rebuild/the-ascension-advanced-chess-v1.1.2-source
python3 verify_macos_source.py
```

## Build on a Mac

Use Python 3.14.6 and the pinned environment described in NATIVE_BUILDING.md:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements-build.lock
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python tests/run_tests.py
python tools/build_native.py
```

Apple's built-in `iconutil` converts the source PNG sizes into an ICNS bundle
icon. No paid developer account is required for this unsigned preview build.
The build checks its icon round-trip, bundle metadata, ad-hoc signature, native
window, engine finder, hints, puzzles and preferences across separate launches.
All original artwork and PNG conversion code are included. See assets/icon/README.md
for the selected design and generation prompt. No personal settings or optional
engine binaries belong in a release.
