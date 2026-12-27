# Workload screening, batch 3 (host and analysis)

The first two batches provide five reviewed original inputs. This batch adds
one native Game Boy Color animation. We did not substitute games, firmware or
copyrighted music for missing workloads.

| Console | Disposition | Work / blocker |
| --- | --- | --- |
| Saturn | Held | No qualifying independently licensed original input-free artifact found. |
| PSP | Held | Cornell-Box has an exact author release but the source and complete embedded asset terms cannot be verified. No native runner located in the existing signed package index. |
| Nintendo DS | Held (actual blank output) | DSMA stress test is a promising licensed original. The default state-review guard still stops it; opt-in video-only replay now completes but produces solid white pictures. |
| Game Boy Color | Selected | GDMA Guy 1.0 uses CGB double-speed mode and a 2 KiB general DMA transfer outside VBlank per animation update. Silent, intentionally challenging hardware timing; not an entire game. |

## Verified CGB workload

[GDMA Guy by kkzero](https://github.com/kkzero241/gdma-guy/tree/1.0) is an
original hardware experiment. Its [ISC license](https://github.com/kkzero241/gdma-guy/blob/1.0/license.txt)
permits use, modification and distribution with or without a fee if the
license and copyright notice are retained. The source
[credit](https://github.com/kkzero241/gdma-guy/blob/1.0/readme.md#special-thanks)
identifies Jeremy Oduber's [Fonts for GB Studio](https://jeremyoduber.itch.io/fonts-for-gb-studio).
The font author expressly invites use in Game Boy projects and modification
without mandatory credit. Treat that as permission for the embedded font
in the original demo, not a claim that the standalone font pack itself is
ISC or separately redistributable. No such pack is downloaded or distributed.
The other embedded graphics are the author's Guy animation in the
ISC-licensed repository. The
[assembly source](https://github.com/kkzero241/gdma-guy/blob/1.0/gdma-guy.asm)
disables the sound unit, configures CGB double speed, then repeatedly
transfers eight animation images using a STAT interrupt. The input handler
is commented out. It is specifically designed to distinguish hardware
behavior; exact output may differ from an actual handheld LCD timing model.

* Exact [author release gdma-guy.gb](https://github.com/kkzero241/gdma-guy/releases/download/1.0/gdma-guy.gb),
  32,768 bytes, SHA-256
  `cdcf2b9e0b43964e7679ab4e43d35b42876c66bf1e867d519fba831cc3d9a37c`.
  Header byte at offset 0x143 is 0xc0 (CGB-only).
* Signed Debian Gambatte package 0.5.0+git20160522+dfsg1-3, x86-64 library
  SHA-256 `8ac3c44125fc1fe44ec47a5521013af2a06532ae735bb57715981870102a6d26`.
  Both processes reported CGB mode (cgb: 1) and loaded the original
  cartridge with no extra BIOS.
* Two cold 4,200-frame replays, no input, byte-identical complete
  traces including PCM: SHA-256
  `1c15f2dd9529cbff07e2a361ab9a8b6d87bc66faaf4ccf5fcb0e485358f4129d`.
  Picture 160 x 144. 4,198 of 4,199 changes, all 3,899 settled transitions
  changed. 27 distinct pictures overall, 17 in the settled interval.
  One startup nonzero PCM interval; silent afterward.
* The shortest exact recurrence of the entire settled trace is 32 frames
  (about 0.536 nominal CGB seconds). The 60-second animated interval begins
  around frame 301 (~5 seconds) and extends through 4,200 as in other
  workload references. This is a narrow PPU/GDMA stress case, not a
  CPU-saturation or emulation-accuracy claim.

## DS candidate, verified input but not replay-qualified

Antonio Niño Díaz's [DS Model Animation Library v0.2.0](https://github.com/AntonioND/dsma-library/blob/v0.2.0/readme.rst)
explicitly licenses its library under MIT (reuse and distribution with
notice) and its examples under CC0 (unrestricted reuse). The library
author describes using Blender to create the models. All six source
examples have CC0 headers and empty AUDIO Makefile selections.
[stress_test source](https://github.com/AntonioND/dsma-library/blob/v0.2.0/examples/stress_test/source/main.c)
updates 25 animated models (seven robots, five quads, thirteen wiggles),
uses original texture data, four lights, geometry FIFO, timing and polygon
usage display; no button press required to animate and no music path.
It also has optional manual camera controls, unused here.

| Author artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| [dsma-examples-v0.2.0.zip](https://github.com/AntonioND/dsma-library/releases/download/v0.2.0/dsma-examples-v0.2.0.zip) | 793,030 | `18bd4d3ce55b1e5a2bec8db0ae2d673cc36bb00f9f512b97dfbf59324fd86118` |
| Unmodified exact stress_test.nds member | 278,016 | `354f6760663dd7e5cfd47ea22e5a9513e2db1178bbca1226831d74afad2937fb` |

Archive contains only six original example NDS files. No payload is
committed. DS host-only replay used the signed Debian
libretro-desmume 0.9.11+git20160819+dfsg1-2+b2 package, native core SHA-256
`17f0de3f2e268d26534a2931058b986c875c40a19b49027edfc8d9a25e56c84b`
and package SHA-256
`7b187ffbeefc93ff6408fc1a5963f298145f48f44cf94cee79057fe150e8615c`.
It loaded this original in default software rasterizer mode without
external BIOS, but the first call to the inherited state checkpoint
stopped with "invalid state review size" from its 8 MiB limit. This is
a frontend witness limitation after actual content load, not a proven
emulator fidelity issue.

### Approved video-only follow-up (host)

The owner approved independent picture/PCM observation, with the existing
state-review and restore guards intact. The existing frontend now exposes
an optional post-frame video callback which does not request serialized
state or system RAM. The workload wrapper uses it only with
`--video-only`; default observation still uses the original state
checkpoint. The following actual results use the same verified archive,
member, library and package hashes above.

* Default replay still exits 1 at "invalid state review size" and writes
  no trace. The opt-in path now records complete pictures and PCM.
* Two independent no-input 4,200-frame opt-in runs of stress_test.nds
  complete and match byte-for-byte, full JSON SHA-256
  `f1e57b2d21f35878b53fbf9bf41a6f46c70cc62dd45138118f12069d7c55fdd3`.
  However, every 256 x 384 RGB565 picture is solid white: the raw picture
  hash `c1f7d702a80ae5e7dc52d62ef2577cbbb25c045d6dda3a49a872130518f48cc0`
  equals that of 196,608 bytes all set to 0xff. There are zero picture
  transitions, zero nonzero PCM intervals, and no rendered animated
  scene. Matching blank output is not a successful workload.
* As a bounded control, the same archive's original basic_model.nds
  (266,240 bytes, SHA-256
  `06959fe27d2366399442bfb043ee23bcda69e9a45287c3ad601088cebcd5b27f`)
  also yields precisely this white picture and silence in all 120 calls.
  This is a host runner/workload compatibility gap, not a demonstrated
  device or core root cause. No special core settings or firmware were
  added. No DeSmuME optimization or birdOS product changes.

### Existing moving-input regression (host)

The original GB 10 PRINT and native-CGB GDMA Guy were fetched by the
ordinary locked manifest command and replayed with the same signed
Gambatte library as their prior reviews. One default plus one explicit
video-only cold process per workload, 4,200 calls each (16,800 total).
All full traces, including PCM, exactly match each other and their
original recorded hashes:

| Workload | Default, video-only and prior trace SHA-256 |
| --- | --- |
| 10 PRINT | `3b6af1755a1221ca795096c5c45d871fd9f461d3d7dcc8f0fe5f6952baf93bdd` |
| GDMA Guy | `1c15f2dd9529cbff07e2a361ab9a8b6d87bc66faaf4ccf5fcb0e485358f4129d` |

The original DS candidate remains **held** and absent from the selectable
manifest. We established that the observer's state size was an earlier
separate blocker, not the reason for the white pictures.

## Other screened candidates (analysis only)

* PSP: [Saymond's Cornell-Box v1.0-C](https://github.com/Saymond/PSP-apps/releases/tag/v1.0-C)
  describes three graphics modes, including a rotating wireframe cube.
  The [exact author release listing](https://github.com/Saymond/PSP-apps/releases/expanded_assets/v1.0-C)
  identifies EBOOT.PBP SHA-256
  `8b4f679ed2494a7b23df5e96e60e2f66eaf1c943a2991089e3c5989d4585f96b`.
  The author repository has an MIT LICENSE and README but not the
  implementation source from which to verify the default workload,
  asset and sound content. No binary downloaded. PPSSPP was not present
  in the available signed host package index. Neither the published
  checksum nor the description qualifies this as a tested workload.
* Saturn: [Jo Engine](https://github.com/johannes-fetz/joengine) publishes
  an MIT engine and graphics examples, but [its owner discussion](https://github.com/johannes-fetz/joengine/issues/102)
  specifically discusses remaining historical Sega library inputs and
  planned removal. A generic engine license cannot establish the exact
  rights of a built disc. The source-only Saturn SDK basic sample has
  no provided IP.BIN and only blanks the display/read pads, so it is not
  a workload. The [4 MB RAM demos](https://github.com/luckyseoul/saturn-docs/blob/main/demos/ram/tests/README.md)
  are framed as timed scripted demonstrations with audio, which was
  not independently cleared; not downloaded. No original qualifying
  disc was selected; no proprietary Saturn BIOS fetched.

These holds do not imply that a console cannot run suitable workloads.
