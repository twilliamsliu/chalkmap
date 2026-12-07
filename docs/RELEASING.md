# Releasing

A release is the programs for the Mac and for Windows, each also as a full download with the data packs,
attached to a GitHub release tagged `vX.Y.Z` with their SHA-256 and a provenance attestation. The automatic
build (`.github/workflows/build.yml`) makes and attaches them from the tagged commit; nothing released is
built on a personal computer.

## Checklist

1. **Version.** Set `VERSION` (for example `0.19.0`) and commit it (`chore: version 0.19.0`).
   If `editor/terms.md` changed in substance (what the user agrees to, not only which data is where), raise
   the number on its first line (`<!-- terms-version: N -->`) and its date, so every user is asked to agree again.
2. **Release notes**, in English and Traditional Chinese, at `docs/releases/vX.Y.Z.md`, committed before the tag:
   - the downloads first (both systems, their sizes and requirements), then what is new and known limitations;
   - for those updating, anything they must do once;
   - the first-launch steps on each system (Gatekeeper; SmartScreen);
   - the data packs a user installs (agency, data set name and number);
   - the engine, Python and .NET versions inside (from `packaging/pins.json`).

   The SHA-256 of every download is added at the end by the build; do not write them by hand.
3. **Tests**, all of them, on the commit to be released: the automatic build runs the unit tests and builds
   and checks both programs (both jobs green); **the page and shell tests are run on a Mac by hand**, as the
   build machines are too slow for them:

   ```sh
   python3 -m unittest discover -s tests -t .
   node --test tests/js/*.test.mjs
   python3 tests/page/run.py
   ```

4. **Pins.** The engine, the Python runtimes (macOS and Windows) and the build inputs are those in
   `packaging/pins.json`. If the engine changes, draw and compare the samples first (`prep/samples.py`, see
   docs/DEVELOPMENT.md).
5. **Licences.** Every bundled data set, font and program is in DATA-SOURCES.md, NOTICE and the builds'
   `licenses/NOTICE.md`, with the right edition; the Windows build also carries .NET's and WebView2's. Nothing a
   user installs (the elevation model, the rivers) and nothing withheld (the faults) is inside a program. The
   builds refuse to carry installed data, but look.
6. **Try it as a user would**, on each system, with a build from the main branch (the automatic build's
   artifacts, or `packaging/build_mac.py` and `packaging/build_windows.py`): open it past Gatekeeper or
   SmartScreen, agree to the terms, make a map, install the rivers and the elevation model, export a PNG and
   a PDF, print. **Look at the actual output**: Taiwan and its islands drawn correctly, Traditional Chinese
   glyphs, the source line present.
7. **Tag** the commit, and push the tag:

   ```sh
   git tag -a v0.19.0 -m "Chalkmap 0.19.0"
   git push origin v0.19.0
   ```

   The build tests and builds both programs from the tag and makes a **draft** release with the notes, the
   four downloads, `SHA256SUMS.txt` and the attestations.
8. **Check the draft**: download each attached zip, and check that its SHA-256 matches `SHA256SUMS.txt` and
   the notes, and that `gh attestation verify FILE --repo twilliamsliu/chalkmap` passes. Open one of each.
9. **Publish** the draft (`gh release edit vX.Y.Z --draft=false --latest`).

The data packs are released apart, in a release of their own (`packs-YYYY.MM`, `geomaps/packs.py`
PACKS_RELEASE), only when a pack changes: `packaging/build_packs.py` makes them, the same files byte for byte.
