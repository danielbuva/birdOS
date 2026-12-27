# Input-free emulator workloads (host review)

Board task MM. See [batch 2](BATCH2.md) for the Mega Drive, PlayStation,
Nintendo 64 and Dreamcast screening and the GBA follow-up. See
[batch 3](BATCH3.md) for the Game Boy Color, Saturn, PSP and DS review.
[Final disposition](BATCH4.md) covers all 15 console categories and explains
the 32X, PCE and arcade holds. These are source-only workload
references, not birdOS release content. Download the reviewed original author
artifacts to a separate directory and check both size and SHA-256:

```sh
python3 -B tools/cloud/emulator-workloads/fetch.py /tmp/bird-workloads
python3 -B tools/cloud/emulator-workloads/fetch.py /tmp/bird-workloads --system gb
```

An existing mismatched file is rejected, not replaced. No firmware, commercial
cartridges, external soundtrack or ROM payload belongs in this checkout.
The manifest contains only reviewed candidates. A held system cannot be
selected. These files run exactly as downloaded without patches, added input,
extra firmware, save states or core-specific options. Retain licenses and
attribution if redistributing a program; this tool does not republish one.

## First batch: workload selection

| Console | Workload / author | Work performed | Scene recurrence / start of a 60-second interval |
| --- | --- | --- | --- |
| Game Boy | [10 PRINT v0x02](https://github.com/svendahlstrand/10-print-game-boy/tree/v0x02), Sven Dahlstrand | 2D tile writing and scroll; fixed PRNG seed; disables sound | No verified periodic repeat of the complete sequence in the sampled 70 seconds; changing throughout the interval from ~5 seconds. |
| Game Boy Advance | See [batch 2](BATCH2.md) | ProcessingGBA Rotate now has a limited, reproducible moving workload. | Recovered via the authoritative Git contents service. |
| NES | [NES Ball Demo v1.0](https://github.com/mike42/nes-ball-demo/tree/8e3e6e87fa26581aaaeb419d38bf8b72d215185c), Michael Billington | 64 hardware sprites forming a bouncing ball; palette and OAM DMA swaps; original APU collision noise, not music | No verified periodic repeat of the complete sequence in the sampled 70 seconds; changing throughout the interval from ~5 seconds. |
| SNES | [Dizworld](https://github.com/bbbradsmith/SNES_stuff/tree/3143bc8cf2b56dc28c6ffad7fe42fbc0eccb8f85/dizworld), Brad Smith | **Limited PPU workload:** default Y / Flyer, Mode 7 affine perspective, per-scanline HDMA, small animated bird; silent. Stationary camera; no continuous camera-motion or HDMA-table regeneration stress. | 32 emulated frames (~0.53 seconds); repeated, animated PPU interval from ~5 seconds. Not high-churn gameplay. |

The complete original artifact URLs, sizes and SHA-256 strings are in
[`workloads.json`](workloads.json). The MIT licenses of [10 PRINT](https://github.com/svendahlstrand/10-print-game-boy/blob/v0x02/LICENSE)
and [NES Ball Demo](https://github.com/mike42/nes-ball-demo/blob/v1.0/LICENSE)
permit reuse, modification and distribution including commercially, provided
notice is retained. 10 PRINT generates its two geometric glyphs and uses no
external content or music. Michael Billington describes the [personally rendered
ball, sprite composition and generated APU collision noise](https://mike42.me/blog/2022-11-porting-the-amiga-bouncing-ball-demo-to-the-nes).
This is an original implementation, not the Amiga program or its sound.

Dizworld's author gives the code a [CC BY 4.0 license and lists art credits](https://github.com/bbbradsmith/SNES_stuff/blob/3143bc8cf2b56dc28c6ffad7fe42fbc0eccb8f85/dizworld/readme.md#license).
This permits sharing, adaptation and commercial use with attribution. The
[forest tiles by Sharm](https://opengameart.org/content/16x16-forest-tiles)
and [birds by bluecarrot16](https://opengameart.org/content/lpc-birds) are CC BY
4.0; the [ocean background by KnoblePersona](https://opengameart.org/content/ocean-background)
is CC BY 3.0, also permitting use, adaptation and redistribution with credit.
The specific program's source, `dizworld.s`, updates the bird sprite in a
0/4/8/4 sequence. It contains no music playback path. All three listed assets
are independently credited by their creator in the demo's license statement.

## Host cold-start verification, December 27, 2026

Cloud x86-64 Linux, nine logical CPUs, 9 GiB. No physical device. Exact
Debian Trixie amd64 packages from the signed December 21, 2026 package index;
not birdOS's production core versions or ARM64 measurements. Clean temporary
system and save folders, all controller callback returns zero, no previous
state. Two separate processes per workload, each 4,200 `retro_run` calls.
Hashes include dimensions, negotiated native pixel format and each row's
visible bytes (no pitch padding). Audio retained only as a count, nonzero
indicator and hash per callback interval, never played or exported. Both full
video and PCM tables in each pair are byte-identical. This checks deterministic
behavior within one emulator, not correctness across every emulator.

| Console | Emulator package version | Changed frame transitions / 4,199 | Distinct frames | Late changes / 3,899 (after 300 runs) | Nonzero audio intervals / 4,200 |
| --- | --- | ---: | ---: | ---: | ---: |
| GB | Gambatte 0.5.0+git20160522+dfsg1-3 | 4,198 | 2,397 | 3,899 | 2 (startup, then silent) |
| NES | Nestopia 1.53.0+20250119.git5b56b6b-1 | 4,198 | 2,436 | 3,899 | 3,299 |
| SNES | bsnes-mercury-performance 094+git20220807-8+b2 | 523 | 4 | 487 (three distinct settled pictures) | 0 |

The settled interval runs from frame 301 through frame 4,200 (more than
64 seconds at nominal NTSC rates, approximately 5–70 seconds). Period search
compared the full settled sequence at each offset from 1 through 1,400;
GB and NES have no matching offset, not a claim of infinite non-repetition.
Dizworld matches offset 32 throughout the settled sequence. A repeated image
alone is not a repeat of an entire scene.

| Emulator library | SHA-256 of native library | SHA-256 of identical full trace JSON |
| --- | --- | --- |
| Gambatte | `8ac3c44125fc1fe44ec47a5521013af2a06532ae735bb57715981870102a6d26` | `3b6af1755a1221ca795096c5c45d871fd9f461d3d7dcc8f0fe5f6952baf93bdd` |
| Nestopia | `f9fd23f71c1955ebdd591d7b8f68abf8e26d8f48e9dc61b3dcd724da0de3f569` | `82b15ae4a3f5ba49f71f7fa48670ac7d5e01b6a03346b89c58a5ad69539a584d` |
| bsnes-mercury-performance | `37225414828262bb4598ac1c10c6b14fbec0548f07adc41717e103bb04a87fbb` | `602dbac8a4df9e64f078de1711a20d817dd4f6bc9edebae4b9527281d908a73a` |

Use the same existing core-accuracy frontend to reproduce cold checks:

```sh
python3 -B tools/cloud/emulator-workloads/replay.py /path/to/core_libretro.so \
    /tmp/bird-workloads/10-print.gb /tmp/gb-first.json
python3 -B tools/cloud/emulator-workloads/replay.py /path/to/core_libretro.so \
    /tmp/bird-workloads/10-print.gb /tmp/gb-second.json
cmp /tmp/gb-first.json /tmp/gb-second.json
```

The default frontend checkpoint also serializes state every frame. For
picture/PCM observation without a state or RAM request, explicitly add
`--video-only` to both replay commands. This is independent of the
state-review and restore checks, which retain their default behavior and
8 MiB guard. Both modes are **not performance harnesses**. Do not report
their timing or memory as a game benchmark. Their only purpose is to
verify input-free reproducible pictures and PCM. The DS follow-up in
[batch 3](BATCH3.md#approved-video-only-follow-up-host) shows why identical
blank output still fails to qualify.
Measure real CPU use separately with the identical artifact and matched
emulator options, pacing, content interval, and device clocks. For this
software-only replay, GPU hardware-based cores are explicitly unverified.

## Held alternatives, not fetched by the manifest

* GBA: Sean Connelly's [Rates](https://github.com/velipso/gba-sound-demo/blob/cc5918e9d6c298c7464a6815200f7e00f98f15c3/rates.gvasm)
  is released under [The Unlicense](https://github.com/velipso/gba-sound-demo/blob/cc5918e9d6c298c7464a6815200f7e00f98f15c3/LICENSE),
  which allows copying, modification, and redistribution of the author's
  program. Only the nonmusical diagnostic tone file was downloaded; the
  separately listed music demo was excluded. Fixed original
  [rates.gba](https://github.com/velipso/gba-sound-demo/raw/cc5918e9d6c298c7464a6815200f7e00f98f15c3/rates.gba)
  1,048,576 bytes, SHA-256 `6a09846312bb96afe122466e8ae45d82fd404bfb84ac935f2456b0ef50900233`.
  mGBA 0.10.5+dfsg-1 native library hash
  `1ebfd9fe60ead75a5f949b617775a38febffd0cc13ac4f0eef14ab9cc1b6602f`.
  Both 4,200-frame video and PCM traces matched (full trace
  `ccc864c8b59c1ff1f3bbd409ed508df0fc80b52f333200900d60bfb150a19091`).
  Tone produced nonzero PCM in 4,197 callback intervals, but only 32 picture
  transitions, last at frame 35. This is a potential audio-only control, not
  a moving graphics workload.
* SNES: [Horizontal Shooter v1.1 by Marcus Rowe](https://github.com/undisbeliever/horizontal-shooter/releases/tag/v1.1),
  MIT program, author-created CC0 images (allows unrestricted reuse),
  [license statement](https://github.com/undisbeliever/horizontal-shooter/blob/v1.1/README.md#license).
  Exact [release ZIP](https://github.com/undisbeliever/horizontal-shooter/releases/download/v1.1/horizontal-shooter-v1.1.zip)
  SHA-256 `43833a8dcd0116a7462d3d1751534ac9301ed7c358b733fdaf406b44ceeb596b`,
  `horizontal-shooter.sfc` member 131,072 bytes SHA-256
  `7b61cfed57c716f1829319aa28e483ebb540f31123bd1b934ae6c3780a9a84aa`.
  Same bsnes host package, two 4,200-frame traces exact
  `84f360ed8af44e2ce6651122b387e02867d742fc0d42b1bd6b6caba7defda22f`;
  4,189 transitions, but the 256-frame starfield loop begins near frame 302
  and a separate actual final picture reads Game Over. No sustained play
  interval, so not selected even though its frames keep changing.

Neither a static accuracy marker nor an ambiguous license qualifies as a
workload. See the cumulative final disposition for remaining holds.
