# Redistributing this release

The application's original code and combined GPL-covered work are distributed
under GPL-3.0-or-later. Keep © 2026 The Ascension, the GPL notice, warranty
disclaimer, upstream copyrights, applicable licenses and modification notices.
Third-party components retain their own applicable terms and exceptions.

Give recipients the complete corresponding source for the exact app you ship,
including modifications, scripts needed to build/install it, and necessary
covered dependency sources. This release supplies these in the source ZIP beside
the Windows ZIP. When hosting binaries, offer equivalent access to that source
from the same release page at no extra charge; retain source availability for
as long as required by the GPL. A generic link to an unrelated or newer upstream
version is not enough. For physical media, provide the accompanying source using
a permitted GPL section 6 method. This package does not rely on a three-year
written source offer.

Users may modify, replace libraries and redistribute under the applicable terms.
Do not add a proprietary EULA, reverse-engineering ban, DRM restriction or other
condition that removes those GPL rights. You may charge for distribution.
Branding and copyright do not imply ownership of upstream engines/libraries.

The Windows archive excludes Microsoft system DLLs and third-party engines.
Their official downloads have separate terms; see ENGINE_GUIDE.md. If you choose
to bundle an engine, network or additional dependency, audit that exact addition
and supply its required notices, license and corresponding source as applicable.

Before publishing: run source tests, compiled/UI checks, tools/verify_sources.py
and the release package audit. Confirm personal settings, saved PGNs, credentials,
internal handoffs, logs, Git history and local engine paths are absent. Publish
both release ZIPs and matching SHA256SUMS.txt together. Record the tested commit.

Reference: https://www.gnu.org/licenses/gpl-3.0.html (sections 4, 5 and 6).

For the Mac Ivory King revision, complete source is the pinned full source base
plus macos-icon-source-update.zip, both on the same release page. Follow
MACOS_ICON_BUILDING.md and retain BOTH archives. Do not delete or replace that
pinned source base while the corresponding Mac binaries remain available; a
future Windows update must preserve the base or republish complete matching Mac
source. The old native-source.zip stays paired with the unchanged Linux build.
