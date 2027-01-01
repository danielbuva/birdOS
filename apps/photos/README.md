# Photos

Looks at pictures, also those of iPhones. One row at the top of Watch, pictures in `MEDIA/Photos`.
State: the [app recipe](build.sh) builds Photos and its HEIC helper from
pinned sources. [Native display](../../kernel/rocknix/tests/test-photos-screen-size.py),
[square geometry](../../kernel/rocknix/tests/test-square-files-photos-geometry.py) and
[isolated ARM64 guest first-picture](../../kernel/rocknix/tests/test-photos-first-picture-budgets.py)
checks cover the three screen sizes. The
[ordinary ARM64 decoder tests](../../kernel/rocknix/tests/test-photos-stb-ordinary-guest.py)
cover BMP, GIF, PNG/WebP alpha, and JPEG EXIF orientations 1–8 with viewer turns;
the [HEIC test](../../kernel/rocknix/tests/test-photos-heic-ordinary-guest.py)
also exercises thumbnail/full decoding. These use original synthetic images,
not user photos, and do not establish installed-image or handheld viewing results.
Uses the [app kit](../kit/README.md).

## What was there

A search found no viewer made for these handhelds that opens HEIC. What people use are file managers that show a picture, and
desktop viewers. They open a picture in full before showing it. A 12-megapixel photo is 36 MB then, for a screen of 0.35 megapixels.
So the viewer is ours, and unpacking is left to proven libraries, all [pinned](upstream.tsv) and unpatched:

| Kind | Library | License |
| --- | --- | --- |
| JPEG | libjpeg-turbo | IJG and BSD |
| PNG | libpng, zlib | libpng, zlib |
| WebP | libwebp | BSD-3 |
| GIF (first picture), BMP | stb_image | MIT |
| HEIC | libheif, libde265 | LGPL-3.0. This makes the package GPL-3.0-or-later, while our files stay GPL-2.0-or-later |

They are built in, 1.6 MB as a package, so an update of birdOS can't break it.

## What a person gets

- Folders in `Photos` are albums. The games' screenshots are one more. With one album it opens at once.
- A opens, A again goes closer twice. Left and Right choose the previous or next picture when fitted; the arrows pan when zoomed.
  L1 and R1 choose the previous or next picture at either zoom. X shows or hides information. B fits a zoomed picture before leaving.
  Y turns it for now, the file is never changed. START shows all in turn.
- SELECT on a picture keeps what is on the screen, zoomed and turned as you left it, as the [picture at start](../../docs/START_PICTURE.md).
- Pictures stand upright as the phone held them. Small screenshots grow in whole steps, so pixels stay square.
- A file it can't open says why: damaged, too big or a kind it doesn't know. The next one is one press away.
- `photos FILE` opens that picture and its neighbors, for a file browser.

There is no delete button. The file browser does that.

## Why it is quick

- **Never larger than needed.** JPEG is made smaller while it is unpacked, in eighths, and rows are averaged down only when needed
  to the selected display's fitted size (720 x 480 on the RG34XX-SP). Going closer unpacks again for that size only.
- **The small picture inside comes first.** Cameras store one in JPEG and HEIC. It stands there until the sharp one is ready.
- **Ahead of the person.** In the grid the chosen picture is already being opened. While looking, the next two and the one before are.
- **Up to four short-lived workers,** one for each core. They write into shared memory, and moving on ends work nobody needs.
  The viewer itself only draws. Without a press nothing runs.
- **Only an open album holds pictures.** Its 96 thumbnails share one memory mapping. Each larger picture has its own.
  Going back to the album list frees them all.

## Scaler work (AC2/AC3/AC5)

**Host and guest, original patterns, January 1.** When the incoming row
dimensions already equal the fitted dimensions, there is nothing to average:
write the RGB bytes directly into the final oriented output. This removes
two scratch allocations totaling 18 bytes per output column (12,960 B
at 720, 11,520 B at 640). The scaled path still uses the same area
arithmetic, but resolves the orientation once, retains the exact previous
output-row boundary, and simplifies the reciprocal calculation without
changing its integer quotient.

A direct-only candidate and three intermediate variants were rejected:
although identical pixels saved work on the no-resampling path, ordinary
scaled controls gained as many as 16 counts (including tiny dimensions).
The cumulative candidate avoids those increases on the observed workload.
[Actual scaler gate](../../kernel/rocknix/tests/test-photos-scaler-ordinary.py):
47 original small cases (including 1-pixel output, each scaling direction,
scaled decoder input and rotations), 56 exact identity orientation/turn
and screen-size rasters, and 47 matched ARM64 dispatch ceilings from the
original scaler. Every dispatch comparison decreases, by 2–5,499.
Example 17×13 no-resampling: 8,922 → 3,423 dispatches and 306 → 0
scratch bytes. All four original full-system guest observations (three
runs each, before frame serialization) stay at or below their prior peaks:

| Original fixture, input → output | Peak KiB before | After |
| --- | ---: | ---: |
| 720×480 → 720×480 | 2896 | 2768 |
| 720×480 → 360×240 | 1872 | 1872 |
| 1×720 → 1×480 | 788 | 788 |
| 360×240 decoded from 720×480 → 640×427 | 1744 | 1744 |

The actual pinned decoder recipes also rebuilt and passed all 48 existing
BMP/GIF/PNG/WebP/JPEG original-image checks and 12 HEIC thumbnail/full
orientation checks (maximum channel error zero where the existing fixture
requires exact color). No protected or user media was used.

Run the ordinary scaler test with the established matched ARM64
environment; with the pinned V4 guest variables it also supports
`--guest-memory`. These are scratch allocation and guest work/peak
measurements, not actual RG34XX-SP viewing latency or a full-system
memory budget.

## Safe with files from anywhere

Each worker may use 512 MB, gives up root before it reads the first byte, and dies alone.
If it takes a minute, it stops and the viewer marks the picture as damaged.
Refused as too big: over 200 megapixels, over 100
for HEIC, 40 for GIF, BMP and interlaced PNG, and progressive JPEGs that would need more than 220 MB.

## Measured on an x86-64 computer

Memory of the viewer: 4 MB in the grid, 6 MB with a picture, 13 MB at the closest look, back to 6 MB after it. A worker comes on top while
it runs, mostly for HEIC. A 12-megapixel HEIC made by a computer took 0.34 s. Nothing here says how fast the handheld is.

## On a handheld

- **P1** Time from A to the preview and to the sharp picture for a 12-megapixel JPEG, a real iPhone HEIC and a 48-megapixel one. The
  same for the next picture with RIGHT, also held down.
- **P2** A folder with 1000 pictures: time to the grid, and to its twelve small pictures.
- **P3** Peak memory and heat while HEIC opens. libde265 has no fast path for this processor. If it is slow, try FFmpeg behind libheif.
- **P4** Colors next to the phone. Pictures with Display P3 colors look a little paler, since nothing converts them.
- **P5** All in turn for ten minutes, the lid closed and opened in between.
