# PaperPlane's emulators against ours

dani, 2026-12-23: PaperPlane's emulators are the comparison for games. Where birdOS is
behind, learn what their core does and improve ours. It was on B until
2026-12-24; these numbers stay the baseline.
The start and menu are in [PAPERPLANE_BOOT](PAPERPLANE_BOOT.md); what we do about it is in
[the gaming stack](GAMING_STACK.md).

## Where birdOS is behind

| Game | PaperPlane | birdOS on B, build 12 | Our fixes, December 23 | Build 20 | Likely reason then |
| --- | --- | --- | --- | --- | --- |
| N64 F-Zero X, race | **99.7 to 99.9% speed** | 26% | 56 to 57% | 97% ¹ | Another emulator: ParaLLEl N64 with the gln64 plugin |
| N64 Super Mario 64, castle grounds | **99.9%** | 50% | 100% | 99% ¹ | The same. Press to picture 65 against 93 ms |
| N64 Mario Kart 64, race | **100%** by the race clock | not measured | 99% | 99% ¹ | The same |
| Dreamcast Soulcalibur, fight | **57.4 pictures a second**, 55.6 at our clocks | 38.25 | 55.5 | not measured this way | Exact index ranges (`idxrange`), the idea of our `flycast-range` patch |
| GBA V-Rally 3 | 14 to 20% of a core | about 40% (6.7 ms a picture) | | the same core | gpSP's recompiler against mGBA. Both hold full speed, so this is battery, and gpSP is less accurate |

¹ On C at 1416 MHz, with a file that differs from the signed one only for other games: the whole run of about 85 s with its start and menus, by sound samples,
so not the same stretch as PaperPlane's. Build 20 [plays N64 games with ParaLLEl too](../tools/a53/gaming-trial/PARALLEL.md#build-20s-core-on-c), each with the
renderer that draws it right.

**Ahead or level.** Press to picture is far quicker on birdOS in the Mega Drive game (23 against
61 ms) and in Crazy Taxi (44 against 120). All light systems run at full speed on both. **Not
comparable yet:** PSP, because we have no run in play. PaperPlane has no DS, Saturn or Neo Geo CD emulator.

## How it was measured

PaperPlane 0.1.0, `pp-84dd3df9`, unmodified on the card, on B, 2026-12-23, on USB power, 40 to 59 °C, one run a row unless it
says otherwise. A recorder in memory, loaded into its RetroArch, noted every emulated frame, sound
batch, picture and screen flip. A script pressed the buttons and screenshots showed the scene. Its own RetroArch
settings and core options were used.

- **Our numbers** are B's too, from [build 12](GAMING_STACK.md#frames-and-button-delay-on-build-12), at 1416 MHz,
  the day before. The scenes are the same kind, not the same saved position.
- **Clocks differ.** PaperPlane holds the CPU at 1512 MHz (1.16 V) and lets the GPU reach 696 MHz. Rows
  marked *our clocks* cap it at 1416 and 600.
- **Speed** is sound samples against the core's rate. Mario Kart 64 makes sound at a lower rate, so its speed is
  the race clock against ours: 15.0 s in 15 s.
- **Pictures** are the ones the core hands over. ParaLLEl hands over 60 a second in Super Mario 64, where the
  game draws 30, so do not compare that with our 29.95.
- **Press to picture** is the START that ends a pause until the panel's picture changes, as in our own runs.

## Heavy games

| Game | Speed | Pictures a second | Between flips: median, p95, p99, longest (ms) | Flips over 25 ms | CPU, share of a core | Memory (PSS) |
| --- | ---: | ---: | --- | ---: | --- | ---: |
| Super Mario 64, 20 s | 99.9% | 60.0 | 16.7, 16.7, 16.7, 16.8 | 0 | 45% | 163 MB |
| the same, *our clocks* | 99.9% | 60.1 | 16.7, 16.7, 16.7, 16.7 | 0 | 47% | 163 |
| F-Zero X, start with 30 cars, 5 s | 99.9% | 60.0 | 16.7, 16.7, 18.3, 27.4 | 1 | 75% | 175 |
| F-Zero X, start to retirement, 15 s, *our clocks* | 99.7% | 60.0 | 16.7, 16.7, 17.3, 41.6 | 3 | 67% | 175 |
| Mario Kart 64, 15 s | 100% | 59.8 | 16.7, 16.8, 18.9, 52.3 | 4 | 54% | 171 |
| Soulcalibur, 15 s | 100.0% | 57.4 | 16.7, 22.1, 27.8, 43.5 | 34 | 89% and 59% | 142 |
| the same, *our clocks* | 98.9% | 55.6 | 16.7, 27.3, 29.1, 45.7 | 62 | 93% and 61% | 142 |
| Crazy Taxi, 15 s | 100.5% | 33.7 | 33.3, 35.4, 37.5, 48.5 | 387 | 68% and 65% | 137 |
| WipEout Pulse, core, first 8 s of driving | 97.9% | 31.4 | 33.5, 42.0, 45.2, 50.1 | 210 | 89% and 42% | 140 |
| the same, next 8 s | 99.9% | 58.0 | 16.7, 23.0, 40.7, 43.9 | 13 | 90% and 48% | 140 |
| WipEout Pulse, standalone, 8 s | about 100% by the race clock | 36.4 flips | 31.7, 47.4, 48.8, 49.8 | 167 | 81% and 27% | 168 |

Crazy Taxi draws about 34 pictures on both systems. WipEout uses automatic frame skipping of 1.
The standalone PPSSPP is PaperPlane's default for PSP.

Sound gaps were not isolated. RetroArch's log counts them over a whole session, with menus,
loading and the pauses we caused: 0 in two Super Mario 64 runs, 5 to 10 in others.

## Lighter systems

All at 99.8 to 100.6% speed and 60 pictures a second, with no flip over 25 ms in 10 to 12 s. The screen
is 60.0 Hz.

| Game | Core | CPU | PSS |
| --- | --- | ---: | ---: |
| GB Kirby | Gambatte | 13% | 43 MB |
| GBA V-Rally 3, rally stage | gpSP | 20% | 45 |
| SNES Yoshi's Island | Snes9x | 55% | 61 |
| MD Batman & Robin | PicoDrive | 22% | 45 |
| NES Recca | FCEUmm | 27% | 44 |
| PC Engine Soldier Blade | Beetle PCE Fast | 22% | 45 |
| Game Gear Gunstar Heroes, title | PicoDrive | 9% | 41 |
| 32X Virtua Racing, start grid | PicoDrive | 38% | 49 |
| Sega CD Batman Returns, opening | PicoDrive | 28% | 43 |
| PS1 Vagrant Story, opening scene (30 pictures, as the game draws) | PCSX ReARMed | 18% and 5% | 71 |

## Press to picture

| Game | PaperPlane: median, slowest tenth from, worst | n | birdOS median, build 12 |
| --- | --- | ---: | ---: |
| MD Batman & Robin | 60.8, 64.0, 64.0 ms | 20 | **22.9** |
| SNES Yoshi's Island | 63.5, 122.0, 124.9 | 11 of 20, a tutorial interfered | **23.1** |
| Crazy Taxi | 119.9, 156.2, 161.2 | 20 | **44.0** |
| Super Mario 64 | **65.3**, 78.3, 92.0 | 20 | 92.9 |
| F-Zero X | **55.3**, 64.3, 64.3 | 20, from the pause box only | 140.4 |
| Soulcalibur | 145.0, 154.7, 163.8 | 12, from the pause box only, may include its closing | 62.1, whole picture |

The likely cause of the first three is RetroArch's queue of three images and no late reading. Kirby
gave no usable result: the game itself waits half a second after a pause.

## Their cores and settings

All built for the Cortex-A53 with GCC 14 and glibc 2.41, on Mesa 26.2.4 (ours is 24.0.9).

| System | Theirs | Ours | Their settings and patches |
| --- | --- | --- | --- |
| N64 | [ParaLLEl N64](https://github.com/libretro/parallel-n64) `7c5fcd0` | Mupen64Plus-Next `7c7f110`, GLideN64 | gln64 plugin, accuracy veryhigh, 640x480 (ours 320x240), Ari64 recompiler, `FORCE_GLES=1`, no patch |
| Dreamcast | [Flycast VL](https://github.com/libretro/flycast) `4a913e0` | flycast2021 `603814c` | 640x480, synchronous rendering off, DSP off, `-Ofast`, one patch: exact index ranges |
| PSP | PPSSPP `ad7d299` (v1.20.4-5649), core and standalone | PPSSPP 2.0.2 (`facf1f4`) in source, 1.20.2 in build 16 | 480x272, automatic frame skip 1, simpler effects at low resolution, GPU read-back skipped, 128 ms sound, GPU at top clock |
| GBA | gpSP `5819380` | mGBA `0756cfb` | recompiler |
| SNES | Snes9x `fae2fea` | Snes9x `5a40cd5` | |
| GB | Gambatte `77f2567` | Gambatte `6924c76` | |
| MD, GG, SMS, Sega CD, 32X | PicoDrive `b0be121` | Genesis Plus GX, Gearsystem; PicoDrive `c4332d6` for 32X | recompiler |
| NES | FCEUmm `e0f3086` | Nestopia | |
| PC Engine | Beetle PCE Fast `2de1ce1` | Beetle PCE Fast | |
| PS1 | PCSX ReARMed `7b0e8f8` | PCSX ReARMed `228c14e` | recompiler, drawing on its own thread |

RetroArch 1.22.2, no video thread, three images, no frame delay, 64 ms of sound through ALSA, and a
scaling shader on everything.

**Their Mesa change.** Panfrost unmaps every buffer it puts back in its cache and maps it again on
reuse. Their patch keeps the mapping, and never lets the kernel take such a buffer back. Their note says it
saves hundreds of page faults and milliseconds of kernel time a frame in Flycast VL and ParaLLEl N64. Not measured
by us. The cost is memory the kernel cannot reclaim for a few seconds.

## What this does not show

- **How much is Mesa.** ParaLLEl runs in our own system now. A change like theirs was not tried with it.
- **That gln64 draws every game right.** It is older and in general less accurate than GLideN64. Menus, the
  castle, the F-Zero X race and the Mario Kart race looked right in screenshots. Nobody compared them with a console.
- **Sound by ear, or a long session's heat.**

ParaLLEl N64 is an upstream project with mixed licences, and one part it builds, Angrylion, has no licence file
(their build notes), so check that before shipping it. PaperPlane's own patches are ideas for us, not code to
copy ([licences](PAPERPLANE_BOOT.md#licences)); its Mesa patch says MIT and its Flycast patch says GPL-2.0.

## Repeating it

The recorder, the scripts and a saved position for most games are in the ignored `kernel/work/paperplane/cores`.
B had `pp-84dd3df9`. PaperPlane left B on 2026-12-24, so a repeat needs a card of its own. Read the build id first.
