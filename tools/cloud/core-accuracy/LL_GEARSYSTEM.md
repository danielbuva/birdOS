# LL: Gearsystem SG-1000 picture modes (host, measured)

Main inspected 6ea77a22901511e4e5690adb634776816ff8e882.
Gearsystem is a SYSTEM provider for supported Sega cartridge
families. This priority uses the configured product route as
a plausible player-use proxy, not player telemetry or card
data. The earlier [startup trial](../../../docs/GEARSYSTEM_STARTUP_TRIAL.md)
answered a different question. This comparison uses the
existing original birdOS test cartridges and an explicit
hardware-behavior invariant, **not an independent author
accuracy suite**.

## Exact source and native construction

| Field | Current birdOS pin | Fresh upstream default HEAD |
| --- | --- | --- |
| Repository | drhelius/Gearsystem | Same |
| Commit | 4819f8a7f2d3ba5c6d4562055bc5de0cdc612cbd | 1fe7d1e954860f42f2916c5bd43e50f5026429fb |
| Tree | ff26638b0a24b1b0c01ac92b0edd45dc576ca318 | db7d878be62ab8e8d29f0be0930d5f7b6512d009 |
| Selected source paths | 119 | 131 |
| Selected blob/path manifest SHA-256 | 5bae5f6a7137e6e39a4b51d6decd36d738b819f425d665cf0bf2acd4af8b34df | 2ee83d468dd9e3d28dfd12d87da0a69feca7a725d3bc757ae99cfc43020c4636 |
| Native libretro ELF bytes | 665,720 | 585,688 |
| Native ELF SHA-256 | 8c244270af11178d37a11843856aa90e181d0746765d3acf8581ced63aea54c8 | 28fb05bca418b41d292e008000403da7a88b26ddf5cb60af857e1e9f57b1f1f7 |

Metadata-only fetch obtained two commits, 104 trees and no
blobs, then the exact common
[GPLv3 license](https://github.com/drhelius/Gearsystem/blob/4819f8a7f2d3ba5c6d4562055bc5de0cdc612cbd/LICENSE),
blob 94a9ed024d3859793618152ea559a168bbcbb5e2, SHA-256
8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903.
Core source headers grant GPLv3-or-later; miniz source retains
its own MIT permission notice, and included audio synthesis
library licenses remain intact. Only source and libretro build
files, required miniz C/header and the current factored Makefile.objects
were selected. Every path was independently checked against
its exact Git blob. The final acquired set was 240 distinct
blobs including the automatically fetched current .gitattributes
(text only). The BootromMemoryRule implementation consumes
external boot ROM data, but none was supplied. Unrelated
platforms, application icon/font/image files, any firmware
and test/media assets were not retrieved.

The product lock row's full source archive checksum is
825a000a7fb814cba68d651d7f7394d236735062cc653b93cd618dd979684ff1.
This is a **source-only recipe-equivalent** native build,
not verification of a downloaded full archive. The existing
locked ROCKNIX patch source SHA-256
2f91938caf7e431e0668d7d6f27d5a883e6cd42cb74cb9335cd09786014ca5e8
had no gearsystem-lr vendor patch path. The pin received
the current exact three local recipe patches in order,
with zero fuzz:

| Patch | SHA-256 |
| --- | --- |
| gearsystem-state.patch | e8d5b7d44c5cb14049d8833783cdf74b9204ee59ed4c75d7465f8eb61284097f |
| gearsystem-start.patch | d309a9175229a080e6f4b85f56119eae301d388bc2ba0c5a8c357cbc1c193b65 |
| gearsystem-old-modes.patch | f3238fd4a26962889eace47c22b930587369be7430d439649e6a51d523fb598e |

The normal current libretro native Makefile built both with
GCC/G++ Debian 14.2.0-19, platform=unix, CFLAGS and CXXFLAGS
=-O2, and explicit seven-character source revision. Each
Makefile retained its own appended optimization flags; current
upstream also selects LTO. This is not a size/performance
gate or a Cortex-A53 build. Raw upstream received no local
patch. The current upstream added a factored build-only
Makefile.objects file, verified as exact source blob
90e8e51184e10974e2b9388ff757b8ed6e695e42; no build adaptation
or source port was necessary.

## Picture invariants

The exact existing tools/cloud/check-gearsystem-modes.py
(SHA-256
58d6e92650f123bd6c3fded9046bcd184043609209b01df61a0e23cfcbb1548a)
creates its own ordinary SMS cartridge, fills video memory
with an original pattern, and exercises four SG-1000-compatible
picture modes. The baseline sets required register bits; the
other three combinations also set normally ignored bits of
registers 2 and 4. Those bits should not change the picture.
Each isolated process runs 40 libretro frame calls. No external
ROM, BIOS, music, game asset or input was used.

Both full existing entry-point runs produced the same pass/fail
tables and exit status per arm:

| Mode | Patched current pin | Raw provider HEAD |
| --- | --- | --- |
| Text | PASS; 13 baseline colors, three exact matches | FAIL; three different pictures |
| Pictures | PASS; 14 colors, three exact matches | FAIL; three different pictures |
| Pictures 2 | PASS; 15 colors, three exact matches | FAIL; three different pictures |
| Blocks | PASS; 15 colors, three exact matches | FAIL; three different pictures |
| Total | 4/4 mode groups; exit 0 | 0/4 groups; exit 1 |

The two summary files' SHA-256 values are
ed4e659c03d25c00554fea7796afbf95b15da43b091ffe8880eaf037e56ecf11
and e66c84b28328b30fe66564a2d3f8472625c0438dfa02c26e7d0d4731649520d7.
No individual raw upstream process crashed in these runs.

A separate repeat of the unchanged existing --play observation
path recorded the exact last picture bytes for every case.
All 32 rows per repeat (16 cases × two native cores) matched
between repeats, 64 independent process observations total.
Each picture was 98,304 bytes, 49,152 16-bit pixels; no missing
or blank baseline picture. The four baseline pictures were
byte-identical across the two cores. All 12 ignored-bit variant
pictures matched their baseline on the patched pin and differed
from it on raw upstream. Full cartridge/picture SHA-256 and
different pixel counts are in [LL_GEARSYSTEM_FRAMES.tsv](LL_GEARSYSTEM_FRAMES.tsv);
the two complete observation tables had the same SHA-256
500f863dd62564be1a011a067efbb3d4386a210791665cc9c5b6c07d3e6fa3ff.
These are exact results of the existing frontend's 16-bit
last-picture observation, not generalized emulation accuracy.

### Current source witness and player relevance

The actual current
[Video.cpp](https://github.com/drhelius/Gearsystem/blob/1fe7d1e954860f42f2916c5bd43e50f5026429fb/src/Video.cpp#L1248-L1252)
(blob 440e62b76100219e8b1383c0d7108cff31745bff) still uses the full
register 2 and 4 values for those address calculations.
SHA-256 of that exact source is
ae7342b621f26627497b8a0b6c92c633572a637c8c1ae9e382c38c838d1e9650.
The selected birdOS patch masks them to the low four and
three bits respectively, in the same render function.
The observed wrong pictures are consistent with that source
difference. No upstream fix for this case is present at the
inspected HEAD. An unchecked provider update dropping the
local patch could affect actual old-mode games' visible
graphics; no particular retail game or crash was exercised.
Keep the existing product correction. No new patch is proposed
or enabled.

## Separate existing 48-layout oracle

The existing original gearsystem-rom-oracle.cpp
(SHA-256
d2faf41d7f0433e890de2eac8d42d9f0e2e972ef24c39aa2004f54b43d9ab089)
was linked into the actual native objects (46 pin, 49 upstream)
with the same built class feature macros. Each arm ran twice.
All four runs passed 48 ordinary SMS/GG layout cases:
12 sizes, with and without copier prefix, checking every
original prefix byte, padded tail, bank count, CRC, mapper
and forced configuration metadata. Each run checked
13,369,344 actual prefix bytes, with all four complete
result files byte-identical (SHA-256
cee2850a1bce9c89382098c07f2d1d10cd1668d9730ea71ef7967f02a565e4ff).
Total 192 layout-case observations; this is not a broad save
or gameplay certificate.

No new core or recipe change, firmware, BIOS, game, audio
recording, binary, artifact, or production change is included.
Hardware performance, broader compatibility and independent
author accuracy remain untested.
