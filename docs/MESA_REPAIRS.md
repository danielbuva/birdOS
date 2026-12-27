# Drawing faults of our graphics driver, repaired

The OpenGL ES driver is Mesa 24.0.9 on a Mali-G31. These nine faults are in it, most for
one family of reasons: a clear, a store, a buffer or a texture changes while a draw
still needs it, or a description is kept that no longer fits. The patches are in
[tools/system/mesa-repairs](../tools/system/mesa-repairs), the switch is
`mesa_repairs` in compose.sh, for the 64-bit driver. The 32-bit one of the ports follows once a port has been
tried with it. The four switches of the driver go on together, compose.sh refuses other sets. **On for build 24, in no build yet.**

2,716 changes to the driver since 24.0 were sorted by title on 2026-12-26, about 80
were opened. "Reached by" was looked up in the emulators' sources. How far each is
shown is in the last column: *stream* means that the real driver, run without a chip,
gives the chip wrong orders before the patch and right ones after.

| Patch | Fault | From | Reached by | Shown |
| --- | --- | --- | --- | --- |
| 1 | Depth and stencil are read back from memory in a mode that only later chips have, and Mesa's repair takes one that [loses tiles](#patch-1-whole-tiles-of-the-ground-were-missing) | Mesa `13b35a3c9c3`, the second half ours | Nintendo 64: a sports game (MT). PSP: a game returns to a picture it has already used | **a game on B** |
| 2 | A draw that writes only depth or stencil may overtake earlier draws. A clear in the middle of a picture is such a draw | Mesa `79517d8a65f` | PSP, Nintendo 64, Saturn windows | stream |
| 3 | A draw with instances keeps the buffer description of the draw before | After Mesa `7a30a999e0a`, which pays for every draw. Ours only for those with instances | none found | stream |
| 4 | After eight complete uploads a texture moves, and the next draw shows the old picture once | ours, not repaired in Mesa | none found | stream |
| 5 | A value that is clamped in a loop and carried on is translated wrongly | Mesa `18a14c45224` | none found | compiled program |
| 6 | Pixels at an edge skip a texture that a branch depends on | Mesa `33fef27356a` | none found | compiled program |
| 7 | A program says that it no longer needs depth, stencil or color, and draws that still do lose it | ours, not repaired in Mesa. First read by Codex | none found | read |
| 8 | A draw whose indices are all separators ends the program: the driver asks for the memory of four billion vertices | ours, not repaired in Mesa | none found. A web page could | the crash, with a stand-in for the kernel that refuses as ours does |
| 9 | A draw whose uniform block has no buffer ends the program. So does one that reads constants or indices which a job of the same picture writes. And constants that a program changes in a buffer it has bound are not seen: the next draws go on with the old ones | ours. Newer Mesa leaves the first in and avoids the second for constants | none found. Newer engines could | both crashes, and that they are gone, without a chip |

**On B, 2026-12-26**, today's driver against the repaired one, eight picture tests with a control each:

- 3, 5, 7, 8 and 9 are real there and gone with the patches: 24 of 36 pictures with instances wrong, the clamped loop wrong in
  every pixel, 9 of 12 pictures after "no longer needed" wrong, every picture whose constants change in a bound buffer wrong
  but for the first stripe, and two programs ended.
- 1, 2, 4 and 6 show nothing wrong on B in these tests, with or without. The chip forgives them in these tests, or needs a case we haven't found.
- With all four switches on no picture is wrong. With these patches alone 3 of the 23 pictures with index ranges are: those are repaired by
  the [index patch](MESA_COUNTED.md) of `mesa_counted`. So this switch by itself is only the way out if the four can't go on together.
- 800 draws, milliseconds of the processor. The last column is the driver of the build after 22, whole, from a later run of four rounds; the others are means of six:

  | Way | Today | [Counts](MESA_COUNTED.md) and patches 1 to 8 | All four switches |
  | --- | --- | --- | --- |
  | constants in a buffer | 14.25 | 13.13 | 9.86 |
  | mapped | 7.28 | 6.17 | 6.21 |
  | client arrays | 10.28 | 8.71 | 8.71 |
  | like a port, without an index range | 15.30 | 8.03 | 8.06 |

Upstream says of the first only that tests failed, and of the second nothing. What a
player would have seen is a guess: parts missing or showing through after a game
returns to a picture, or after a clear in its middle.

## Before it goes on

- The picture tests on a handheld, today's driver against the repaired one: done for the present patches, and
  owed by every later driver. Each prints what is wrong and has a control: `mesa-depth-reload-pixels.c` (1),
  `mesa-mask-draws-pixels.c` (2), `mesa-instances-pixels.c` (3),
  `mesa-stream-texture-pixels.c` (4), `mesa-shader-flow-pixels.c` (5, 6),
  `mesa-discard-pixels.c` (7), `mesa-index-pixels.c` (8), `mesa-block-pixels.c` (9), `mesa-passes-pixels.c` (1), all in
  [tools/cloud/frame-path](../tools/cloud/frame-path).
- The picture time of a PSP and a Nintendo 64 game before and after. Patch 1 gives up
  reading depth ahead of the tile, which this chip may never have done.
- Patches 5 and 6 change compiled programs, so programs kept on the card must be made
  anew. The driver's build id does that by itself. Look at one start of a game with
  an old store.

## Patch 1: whole tiles of the ground were missing

Found on 2026-12-26 with a recording of a Nintendo 64 game's graphics calls (MT), played on B through each driver and through Mesa's software
renderer. Nintendo 64 games draw 384 by 224 into a picture of 384 by 480 and go on with it in several passes. Each pass first loads the depth
that the one before left. The chip has modes for that:

| Mode | Who asks for it | Picture 518, pixels far off the software renderer's |
| --- | --- | ---: |
| `EARLY_ZS_ALWAYS` | today's driver. A Mali-G31 (7.0) doesn't have it, it came with 7.2 | 14,506 |
| `INTERSECT`, only where something is drawn | Mesa since `13b35a3c9c3`, also 26.3.3, unless the pass covers the whole picture | 22,836 |
| `ALWAYS`, every tile of the pass | our patch 1 | **0** |

What a player sees: steps and notches of whole tiles in a floor or wall close to the camera. The parts that are missing have failed the depth test
against something that isn't the old depth. Why `INTERSECT` fails there is not known: with other sizes of the tiler's bins (hierarchy masks) the hole changes its shape,
which points to how a large triangle is filed. Without effect on it: heap size, clipping planes, a late depth test, compression, 16-bit arithmetic, waiting after every job,
the same change for the color.

When it happens, measured with the random scenes below: never in a pass that loads what a pass without a load has left (0 of 240 scenes with one interruption),
in 16 of 24 kinds of framebuffer as soon as there are two. So a pass that loaded depth with `INTERSECT` leaves a depth that the next load can't use everywhere.
No kind of triangle, scissor or shader is needed for it. These cheaper changes don't cure it, each gives the same wrong pixels to the last one: loaded pixels
counted as written, clean pixels written back, both, every tile loaded for the color alone, color and depth loaded in the other order. So `ALWAYS` stays.

**Vulkan doesn't have it.** PanVK 26.3.3 uses `INTERSECT` too and draws 640 such scenes right on B, with 0 pixels different.
There `ALWAYS` would cost about 0.35 ms a pass and is not used. What the two drivers do differently is not found.

Whether other chips have it: not known, and we can't try. Upstream's repair says of the G31 alone that full screens need `ALWAYS`. The same rule serves
G71, G72 (6.x) and G51 (7.0); ours changes 7.0 only. G52 and G76 (7.2) and later have the mode that loads early.

**Price**: none that shows. The whole recording, 2,502 pictures played as fast as the unit can, three rounds on B: 52.8 s with today's driver, 51.6 s with the repaired one,
51.5 s with the same without this change. A pass over 384 by 224 loads at most 344 KB of depth, and only the tiles that nothing is drawn to are extra.
Games that never needed it lose nothing either: a Saturn game took 265 and 266 s with today's driver and 264 s with the repaired one, a Dreamcast game 246 s with each. Two PSP games drew the same pictures with both.
In two other pictures where `INTERSECT` had parted from today's driver (by 725 and 766 pixels) the repaired one draws what today's does.

**The lasting test** is `mesa-passes-pixels.c`: 2,400 random scenes, each drawn in one pass and in several, which must give the same picture bit for bit. On B, of
24 kinds of framebuffer today's driver draws 24 wrong, `INTERSECT` 16 (all but depth with stencil, where everything is loaded anyway), patch 1 none. So any game
that goes on with a picture in a later pass can meet the fault, not only this one. The eight older tests had passed, and so had a floor under the camera drawn
on purpose: they lacked the mix. [Recordings of games](../tools/a53/gl-replay/README.md) stay the other standard check for every later driver.

## Patch 9 is faster, and one part of it costs

When a program keeps its constants in a buffer (uniform blocks: the Saturn emulator, newer engines), the driver
looked the buffer up again for every word of every draw, and read each word by itself from memory that the
processor doesn't cache. Counted without a chip, the `block` way of [mesa-draws.c](../tools/cloud/mesa-draws.c):
6,688 instructions of the driver a draw today, 5,733 with [its counts](MESA_COUNTED.md) alone, 3,692 with this patch too.
Loads from that memory fall to a quarter where words follow each other. The other ways of drawing change by 1%.

Seeing constants that change in place costs: after each write to a buffer that has held constants, the next draw copies them
again. Counted, 1.4% more work for a draw of the `block` way, nothing for the others. Correct pictures are worth that.

## Left out

Later faults that 24.0.9 does not have, and repairs of parts that are switched off in
our build (checksums, packed AFBC). Mesa `c4151344549` changes how the nearest texel is
chosen, so it touches every sharp picture: only with a picture that shows the need.

## The 32-bit driver

Ports of 32 bits draw with a driver of their own, which has the same faults. It keeps them for now, for the build after 23:

- Built for 32 bits from the same source, with the nine patches and with all of `mesa_repairs`, `mesa_counted` and `mesa_few`
  but the counts, which belong to 64-bit code. Without a chip today's driver ends the program in `mesa-block-pixels.c` and both others
  go to the end (2026-12-26, emulated, so it says nothing about the pictures).
- Owed: the nine picture tests and the times on a handheld, all three drivers, then one 32-bit port. Then `$1 != *armhf` goes from this
  switch in compose.sh, and the 32-bit base needs a fresh volume.
