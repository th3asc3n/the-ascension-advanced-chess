# Optional third-party UCI engines

UCI is the standard text protocol connecting the app and an engine. It has no
ELO ceiling and is separate from copyright licensing. Built-In needs no UCI
process. With an external engine selected, that engine supplies CPU moves,
position scores and hints; the app keeps responsibility for its legal board,
lessons, clocks and presentation.

## Stockfish (standard chess; tested)

- Official downloads: https://stockfishchess.org/download/
- Tested version 18 release, source and license:
  https://github.com/official-stockfish/Stockfish/releases/tag/sf_18
- Source: https://github.com/official-stockfish/Stockfish
- GPLv3 license: https://github.com/official-stockfish/Stockfish/blob/master/Copying.txt
- Usage: https://official-stockfish.github.io/docs/stockfish-wiki/Download-and-usage.html

Extract the official Windows build suited to your CPU, keep its accompanying
files, then select its .exe using Chess Engine. Switching back selects Built-In;
select Chess Engine again to choose a UCI executable. Compatible native ELO
options set the opponent target; hints use full-strength analysis. Some engines
do not expose ELO options or modeled outcome data. Those features stay estimates
or are omitted rather than invented. AVX2 builds require an AVX2-capable CPU.

## Other UCI engines (optional; not compatibility-certified by this release)

Fairy-Stockfish offers chess variants:
https://fairy-stockfish.github.io/download/
Source/license: https://github.com/fairy-stockfish/Fairy-Stockfish
(GPLv3). The app supports its own listed 8x8 variants, not every Fairy-Stockfish
variant. An engine must advertise the relevant UCI variant option.

Leela Chess Zero requires the appropriate CPU/GPU build and network files:
https://lczero.org/play/download/
Source/license: https://github.com/LeelaChessZero/lc0 (GPLv3).
Check the selected network and backend packages' own licenses and requirements.
The app does not download or install engines automatically.

## Engine folders and resources

A folder named UCI is not required. `engines/Stockfish/<engine>.exe` is a suitable
layout, including an extra nested directory created by the official ZIP. Keep
companion networks/configuration files with the engine. The picker starts beside
the active or last selected engine and preselects its executable. It also finds
candidate .exe files in the app's engines directory and nested directories;
discovery alone does not run a program or establish UCI compatibility. Select
Open to validate the chosen engine's UCI handshake.

The app launches the engine using its executable directory as the working
directory, so relative resources can be found. Switching to Built-In retains
the last engine location for the next selection. Engines under this app's own
folder are saved using portable relative paths; external engines use absolute
paths. If an older build already forgot a path, select that engine once again.
Only configured engine roots are scanned; there is no whole-computer search.

## Redistributing engines

This release links to upstream downloads and includes no engine binaries or
neural network files. Keep an engine's authorship, copyright and license distinct
from this GUI. If you add an engine to your own distribution, comply with that
exact engine/build's terms: preserve notices and include the required license
and complete corresponding source through a permitted delivery method. For
GPL engines a generic homepage link alone is not a substitute for matching source.
Retain upstream notices and any separate network/data licenses. UCI does not
waive these obligations. Do not label Stockfish or another engine as authored
by The Ascension.
