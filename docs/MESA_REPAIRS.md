# Drawing faults of our graphics driver, repaired (off)

The OpenGL ES driver is Mesa 24.0.9 on a Mali-G31. These nine faults are in it, most for
one family of reasons: a clear, a store, a buffer or a texture changes while a draw
still needs it, or a description is kept that no longer fits. The patches are in
[tools/system/mesa-repairs](../tools/system/mesa-repairs), the switch is
`mesa_repairs` in compose.sh, for the 64-bit driver. The 32-bit one of the ports follows once a port has been
tried with it. The four switches of the driver go on together, compose.sh refuses other sets. **In no build.**

2,716 changes to the driver since 24.0 were sorted by title on 2026-12-26, about 80
were opened. "Reached by" was looked up in the emulators' sources. How far each is
shown is in the last column: *stream* means that the real driver, run without a chip,
gives the chip wrong orders before the patch and right ones after.

| Patch | Fault | From | Reached by | Shown |
| --- | --- | --- | --- | --- |
| 1 | Depth and stencil are read back from memory in a mode that only later chips have | Mesa `13b35a3c9c3` | PSP: a game returns to a picture it has already used | stream |
| 2 | A draw that writes only depth or stencil may overtake earlier draws. A clear in the middle of a picture is such a draw | Mesa `79517d8a65f` | PSP, Nintendo 64, Saturn windows | stream |
| 3 | A draw with instances keeps the buffer description of the draw before | After Mesa `7a30a999e0a`, which pays for every draw. Ours only for those with instances | none found | stream |
| 4 | After eight complete uploads a texture moves, and the next draw shows the old picture once | ours, not repaired in Mesa | none found | stream |
| 5 | A value that is clamped in a loop and carried on is translated wrongly | Mesa `18a14c45224` | none found | compiled program |
| 6 | Pixels at an edge skip a texture that a branch depends on | Mesa `33fef27356a` | none found | compiled program |
| 7 | A program says that it no longer needs depth, stencil or color, and draws that still do lose it | ours, not repaired in Mesa. First read by Codex | none found | read |
| 8 | A draw whose indices are all separators ends the program: the driver asks for the memory of four billion vertices | ours, not repaired in Mesa | none found. A web page could | the crash, with a stand-in for the kernel that refuses as ours does |
| 9 | A draw whose uniform block has no buffer ends the program. So does one that reads constants or indices which a job of the same picture writes | ours. Newer Mesa leaves the first in and avoids the second for constants | none found. Newer engines could | both crashes, and that they are gone, without a chip |

Upstream says of the first only that tests failed, and of the second nothing. What a
player would have seen is a guess: parts missing or showing through after a game
returns to a picture, or after a clear in its middle.

## Before it goes on

- The picture tests on a handheld, today's driver against the repaired one. Each
  prints what is wrong and has a control: `mesa-depth-reload-pixels.c` (1),
  `mesa-mask-draws-pixels.c` (2), `mesa-instances-pixels.c` (3),
  `mesa-stream-texture-pixels.c` (4), `mesa-shader-flow-pixels.c` (5, 6),
  `mesa-discard-pixels.c` (7), `mesa-index-pixels.c` (8), `mesa-block-pixels.c` (9), all in
  [tools/cloud/frame-path](../tools/cloud/frame-path).
- The picture time of a PSP and a Nintendo 64 game before and after. Patch 1 gives up
  reading depth ahead of the tile, which this chip may never have done.
- Patches 5 and 6 change compiled programs, so programs kept on the card must be made
  anew. The driver's build id does that by itself. Look at one start of a game with
  an old store.

## Patch 9 is also faster

When a program keeps its constants in a buffer (uniform blocks: the Saturn emulator, newer engines), the driver
looked the buffer up again for every word of every draw, and read each word by itself from memory that the
processor doesn't cache. Counted without a chip, the `block` way of [mesa-draws.c](../tools/cloud/mesa-draws.c):
6,688 instructions of the driver a draw today, 5,733 with [its counts](MESA_COUNTED.md) alone, 3,692 with this patch too.
Loads from that memory fall to a quarter where words follow each other. The other ways of drawing change by 1%. The
time on a handheld is owed.

## Left out

Later faults that 24.0.9 does not have, and repairs of parts that are switched off in
our build (checksums, packed AFBC). Mesa `c4151344549` changes how the nearest texel is
chosen, so it touches every sharp picture: only with a picture that shows the need.

## The 32-bit driver

Ports of 32 bits draw with a driver of their own, which has the same faults. It keeps them for now: nobody has tried it with the
patches. Next step, for the build after 23: the picture tests built for 32 bits and one 32-bit port on a handheld, at first with
the two repairs of crashes alone (patches 8 and 9). Then `$1 != *armhf` goes from this switch in
compose.sh, and the 32-bit base needs a fresh volume.
