# BF3: Photos and Screen Colors — ordinary external views

**Host-only evidence.** The new helper uses the actual app executables,
the documented `try_app.App` panel file and gamepad input, generated
language data, and each current device build contract. No renderer
instrumentation, internal calls, or project measurements. Screenshots
are whole emitted panels with their XRGB digests in the output JSON;
they are not committed. Visual fit review of the captured routes is not
a general guarantee that every translation or state fits.

From the repository root, with an independent temporary output
directory:

```sh
python3 -B kernel/rocknix/tests/conformance/screen-audit/extra-photos-screen.py --out /tmp/bird-bf-screen-audit --family screen
```

Screen Colors: all five rows (Night Light, Night Hours, Colors, Color
Blind, Extra Dim) viewed by Down, with ordinary default data, at
720×480, 640×480 and 720×720 in all 10 supported languages.
150 actual whole-panel captures. All apps returned normally through
Back; the fixture settings and regular-file display substitute remained
byte-identical. Initial screens show every label, value and footer;
visual review of contact sheets covering the 30 combinations found
no obvious clipped/offscreen/overlapping text in these default states.
The 120 adjacent whole-raster comparisons (four selection moves per
combination) changed only the list region; heading and footer pixels
remained identical across selection moves.
Alternative choice values and actual display color/brightness are not
tested; no setting or device was operated.

Photos requires the existing exact pinned local decoder sources
(`BIRD_PHOTOS_SOURCES` including the checked source manifest) and CMake
already available on PATH. The helper reuses the established native
Photos library build adapter, builds the three public screen contracts,
and generates only original synthetic PNG color pictures.
No asset fetch is performed. With those facilities configured:

```sh
python3 -B kernel/rocknix/tests/conformance/screen-audit/extra-photos-screen.py --out /tmp/bird-bf-photos-audit --family photos
```

When the required local facilities are missing, an explicit Photos skip
is emitted; Screen Colors remains independently runnable. A combined
request records Screen Colors observations and returns 77 when Photos
is unavailable. Choose a new output directory for every invocation;
earlier evidence is never overwritten.

Native replay completed: 330 Photos panels (11 snapshots per 30
geometry/language combinations). Each run opened the original two-album
list, viewed the three-thumbnail album, moved and returned selection,
viewed the first original PNG, waited for the initial information
overlay to hide, explicitly showed/hid it, viewed the neighboring
original PNG, and used Back through the grid/list to a normal exit.
The original PNG bytes were preserved and no start-picture output
appeared. Whole-panel color predominance independently identifies the
selected full images; thumbnails are asynchronous, and the capture
does not impose a thumbnail-completion or latency assertion.

Contact-sheet fit review of album list, grid and visible information
overlay at all three sizes and ten languages found no definite clipped,
overlapping or off-panel labels in these ordinary routes. The Italian
640×480 information footer wraps to two rows instead of dropping its
long hints; the Russian 640×480 footer fits with narrow but visible
margins. At 720×480 and 720×720 the same Italian footer fits in one
row. The first strict thumbnail-completion attempt was rejected as an
inappropriate condition for a fit-only capture; the full stable panel
replay completed. A French 640×480 initial grid still had some
asynchronous thumbnail cells unpainted, with selected full-image
observation succeeding. This is not a decoder failure or timing
conclusion. Zoom, slideshow, empty/error paths, other formats,
HEIC, long filenames and user photos were not exercised. No physical
panel, installed-image, or general translation-completeness claim.

**Combined independently exercised routes:** 480 captured panels
(150 Screen Colors + 330 Photos). Neither production implementation nor
existing conformance files were edited.
