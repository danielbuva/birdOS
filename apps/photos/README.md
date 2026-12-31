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

- **Never larger than needed.** JPEG is made smaller while it is unpacked, in eighths, and everything is averaged down
  row by row to the selected display's fitted size (720 x 480 on the RG34XX-SP). Going closer unpacks again for that size only.
- **The small picture inside comes first.** Cameras store one in JPEG and HEIC. It stands there until the sharp one is ready.
- **Ahead of the person.** In the grid the chosen picture is already being opened. While looking, the next two and the one before are.
- **Up to four short-lived workers,** one for each core. They write into shared memory, and moving on ends work nobody needs.
  The viewer itself only draws. Without a press nothing runs.
- **Only an open album holds pictures.** Its 96 thumbnails share one memory mapping. Each larger picture has its own.
  Going back to the album list frees them all.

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
