# Releasing

A release is a zip of the Mac app, `chalkmap-<version>-mac-arm64.zip`, attached to a GitHub release
tagged `vX.Y.Z`. Until the app has been tried by its first users, releases are marked **pre-release**.

## Checklist

1. **Version.** Set `VERSION` (for example `0.18.0`) and commit it (`chore: version 0.18.0`).
   If `editor/terms.md` changed in substance, raise the number on its first line
   (`<!-- terms-version: N -->`) and its date, so every user is asked to agree again.
2. **Tests**, all of them, on the commit to be released:

   ```sh
   python3 -m unittest discover -s tests -t .
   node --test tests/js/*.test.mjs
   python3 tests/page/run.py
   ```

3. **Pins.** Check that the engine and the Python runtime in the workspace are the ones in
   `packaging/pins.json` (version and SHA-256). If the engine changes, draw and compare the samples
   first (`prep/samples.py`, see docs/DEVELOPMENT.md).
4. **Licences.** Check that every bundled data set, font and program is in DATA-SOURCES.md, NOTICE and
   the build's `licenses/NOTICE.md`, with the right edition, and that nothing a user adds (the
   elevation model) and nothing withheld (the faults) is inside the app. The build refuses to carry added data, but look.
5. **Build.**

   ```sh
   python3 packaging/build_mac.py --python PATH/TO/unpacked-python-build-standalone
   ```

   This builds the app and its zip in the workspace's `dist/`. Run the built app once from Terminal
   with `--check OUT.png` and look at the picture.
6. **Try it as a user would**, on a Mac that has never had it, or a fresh user account: download
   the zip, open it past Gatekeeper (macOS 13/14 and 15+ differ, see `packaging/安裝說明-Mac.md`),
   agree to the terms, make a map, add the elevation model, export a PNG and a PDF.
   **Look at the actual output**: Taiwan and its islands drawn correctly, Traditional Chinese glyphs,
   the source line present.
7. **SHA-256** of the zip, for the release notes:

   ```sh
   shasum -a 256 chalkmap-0.18.0-mac-arm64.zip
   ```

8. **Tag** the commit the app was built from, and push the tag:

   ```sh
   git tag -a v0.18.0 -m "Chalkmap 0.18.0"
   git push origin v0.18.0
   ```

9. **Release on GitHub**: from the tag, mark it as a pre-release, attach the zip, and write the notes
   in English and Traditional Chinese:
   - what is new, and known limitations;
   - requirements (Apple silicon, macOS 13 or later) and the first-launch steps;
   - the zip's SHA-256 and how to check it;
   - the data packs a user adds (agency, data set name and number; no download links);
   - the engine and Python versions inside (from `packaging/pins.json`).
10. Download the attached zip once more and check that its SHA-256 matches the notes.
