# Building The Ascension Advanced Chess v1.1.2

## Rebuild the Windows app

Use Windows 10/11 x64 and CPython **3.14.6 x64**, available from
https://www.python.org/downloads/release/python-3146/ . Install the Microsoft
Visual C++ v14 x64 runtime if required: https://aka.ms/vc14/vc_redist.x64.exe .
Neither a system Python nor a compiler is needed to run the released EXE.

From this source directory, in PowerShell:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-build.lock
.\.venv\Scripts\python.exe build_windows.py
.\.venv\Scripts\python.exe tools\package_release.py
```

`build_windows.py` runs the complete source regression suite with offscreen
video/audio, builds a PyInstaller onedir GUI executable with no console, checks
the PE GUI subsystem, and copies the result into THIS source/build directory.
Build in a separate checkout rather than over a running personal installation.
The output EXE must remain with `_internal`. Build timestamps, paths and tools
can affect binary hashes; the sources reproduce the behavior and build process,
not a promised byte-identical executable.

Pinned versions and artifact hashes are in requirements-build.lock. The included
chess wheel was built without modifications from chess-1.10.0.tar.gz; its source
and GPL license are supplied. Other build dependencies download from PyPI using
the pinned hashes. No hard-coded personal engine path or settings are included.

For source-only tests without packaging:
```powershell
.\.venv\Scripts\python.exe tests\run_tests.py
```

## Inspect and rebuild bundled libraries

All supplied upstream archives are in third_party_sources, with origin URLs,
exact SHA-256 digests and SDL dependency commit pins. `python tools/verify_sources.py`
checks these archives. Each archive contains its original build scripts and
license notices; preserve them when modifying or redistributing libraries.

The release source ZIP includes the archives in full. To keep Git history small,
the Git repository tracks their provenance and checksums rather than duplicate
compressed blobs. In a Git checkout, run `python tools/fetch_sources.py` to fetch
and verify those exact archives, or extract third_party_sources from the complete
source ZIP on the same GitHub release page.

- python-chess: extract chess-1.10.0.tar.gz; use `python -m pip wheel --no-deps .`.
- pygame-ce: extract pygame_ce-2.5.8.tar.gz; see buildconfig and README.rst. Windows
  builds use MSVC plus SDL headers/import libraries. `buildconfig/download_win_prebuilt.py`
  identifies upstream prebuilt versions; a source build can substitute compatible
  libraries built from the supplied SDL/dependency source. Keep shared libraries
  replaceable and install your rebuilt pygame wheel into the build venv.
- SDL/SDL_image/SDL_mixer/SDL_ttf: their source archives contain CMake and VisualC
  projects. Use MSVC Build Tools and CMake, select x64 Release and shared libraries.
  SDL_SUBMODULES.json maps external libraries to exact commits; unpack each matching
  archive into its parent's external/<component> directory. SDL_ttf's source
  archive already includes FreeType/Harfbuzz sources. Dependencies such as codecs
  retain their original CMake/autotools/VisualC build instructions in the archives.
- CPython: extract Python-3.14.6.tar.xz; read PCbuild/readme.txt. With the MSVC
  toolchain installed, PCbuild/build.bat builds x64 Python. Source-dependency tags
  are recorded in PCbuild/get_externals.bat and their archives are supplied. The
  corresponding extracted directories can be placed in externals before building.
  Use --openssl-src / --libffi-src / --tkinter-src when fetching those sources.
- PyInstaller: the full source archive includes bootloader/wscript and bootloader
  build documentation; use `python ./waf all` from bootloader with the appropriate
  compiler, then install the resulting PyInstaller into the venv. Its bootloader
  distribution exception is included verbatim under LICENSES.
- GNU FreeSans Bold: the original editable TrueType file is supplied unchanged
  in pygame's source; use a font editor supporting TrueType if modifying it.

Replacing pygame/SDL with modified compatible versions is permitted. The onedir
layout does not lock or sign the libraries against replacement. General-purpose
compiler/toolchain and Microsoft system components remain prerequisites rather
than being relicensed or mirrored as part of this app's source.

## Packaging

The approved Ivory King icon is embedded from `assets/icon/app_icon.ico` and used
by the window from `data/app_icon.png`. Both files are included in source.
To regenerate their sizes from the original PNG, run
`python tools/make_app_icon.py` with the pinned build environment. Icon provenance
and the original generation prompt are in `assets/icon/README.md`.

tools/package_release.py creates a clean Windows archive and complete source
archive under dist/. It excludes settings, games, caches, build environments,
Git metadata, old verification records and external engines. License files and
the corresponding-source instructions accompany the binary. The source ZIP
includes original upstream archives, not just links or a promise to supply them.
Keep both ZIPs and SHA256SUMS.txt together on the release download page.
Unrelated pygame example/test/documentation data and Microsoft system DLLs are
excluded from the Windows runtime ZIP; the complete upstream pygame source is
retained in the source ZIP. The game runtime, fallback font and features remain.

The shared tools/runtime_layout.py rules also exclude type-checking metadata,
unused Tcl named-timezone data and byte-identical duplicate DLLs. pygame's own
DLL copies remain beside its extensions. The build trims its generated runtime
before copying it; the Windows packager applies the same rules independently.
Only the executable, runtime, licenses, main documentation and one engine README
are allowed in the Windows ZIP. Tests, the inactive online prototype, loose
source and developer manifests stay in development/source materials. Packaging
audits both ZIPs, verifies every file and all pinned upstream source archives, and
fails if settings, saved games or engine files enter either upload. Build and
package audit reports are kept outside the Windows app directory.
