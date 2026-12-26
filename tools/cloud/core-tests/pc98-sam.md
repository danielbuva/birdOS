# Original PC-98 and SAM Coupe diagnostic media

**Host and analysis.** PC-98 executed the authored diagnostic on a corrected host-only link; SAM did not reach the authored program. Neither tested a handheld. `python3 pc98-sam.py DIR`
creates two disposable disks, with no external data. Every executable byte is
emitted from the commented original instruction sequence in the generator;
all unused sectors are zero-filled. No commercial software, DOS, BIOS, ROM,
fonts, copyrighted game art, or external binary is part of either output.
The tests use the emulator's own existing machine-startup implementation.

## PC-98: `pc98.d88`

Expected behavior: positive text pattern (`+` and `.` rows) with a visible
color change and changed SSG tone as RETRO_DEVICE_ID_JOYPAD_A is pressed and
released. Configure `np2kai_SNDboard=PC9801-86` before reset (the upstream core
option's default); use an empty system/save directory and a default machine
configuration; select `np2kai_joymode=Atari Joypad` (otherwise the default OFF does not keep joystick reads fresh). The 86 board's default low address is 0x188, data 0x18a.

NP2kai source pin: [5939e0c6d5985c4c08fc70f289a83290e5d3e6f7](https://github.com/AZO234/NP2kai/tree/5939e0c6d5985c4c08fc70f289a83290e5d3e6f7).
* `fdd/d88head.h`: 0x2b0 header, 164 track pointers, 16-byte sector headers.
  First sector is 1024 bytes (N=3), 77 cylinders, two sides, 8 sectors per track.
* `bios/bios1b.c:boot_fd1`: reads C=0/H=0/R=1 at 0x1fc00 for 2HD and
  `bios/bios.c` sets CS:IP to 1fc0:0000. It also defines `BIOS_SIMULATE` and
  falls back to its emulated BIOS resources without an external `bios.rom`.
  `font/font.c` fills ASCII glyphs using built-in font data. External machine
  firmware is not required by this *source design*, which is distinct from
  redistributing proprietary ROMs. The host trial below verified execution using this internal implementation, without external firmware or font files.
* `bios/bios18.c` function 0x0c turns on text; A000:0 character memory and
  A200:0 attributes, two bytes per cell. `cbus/board86.c` maps OPNA address/data
  ports; `sound/fmboard.c:fmboard_getjoy` reads register 14 and folds joystick
  bit 6 down to bit 4; `sdl/joymng.c` maps frontend A to active-low bit 6.
  A tone is programmed through SSG registers 0, 1, 7, 8; no external samples.

## SAM Coupe: `sam.mgt`

Expected behavior: native mode-4 16-color 256x192 original geometric image,
with palette entry 7, border and generated SAA1099 pitch changing on right
D-pad or keyboard A. Joypad **A is not a valid physical fire input under this
pin**: `retro_joy0` ignores both fire bits. A fallback probe must use actual
right D-pad `RETRO_DEVICE_ID_JOYPAD_RIGHT`; keyboard A is a separate valid
mapping, not the same input. The pulse/tone is programmed in real SAA1099
registers, but silence from the core is expected because the sink is disabled.

libretro-simcoupe pin: [c28046241ac6a4d79e55326b6e354dc02f92fa34](https://github.com/libretro/libretro-simcoupe/tree/c28046241ac6a4d79e55326b6e354dc02f92fa34).
* `libretro/libretro-simcp.c` accepts MGT and has a real keyboard callback;
  `SimCoupe/Base/Disk.cpp:CMGTDisk::ReadData` indexes interleaved heads as
  `(head + 2*cyl)*10*512 + sectorIndex*512`.
* `SimCoupe/Base/Options.cpp` default autoload=true and `IO.cpp` injects F9
  during startup. `Memory.cpp:LoadRoms` uses its own built-in v3.0 ROM when an
  external custom ROM is absent. That existing firmware belongs to the core,
  not this disk or generator. No additional firmware is fetched or copied.
  However, the stock libretro content route never mounts the selected path:
  `retro_load_game` stores `RPATH`, first `retro_run` calls `loadfirst`, and
  `libretro/simcp-mapper.c:loadfirst` is empty. `InitOSGLU` runs `Smain(1,NULL)`
  before loading. A BIOS-positive `core-try` is not a game-positive result.
* ROM boot reads C=4/H=0/R=1 (offset 40960) and checks `BOOT` at offset 256,
  then jumps to 0x8009; see [World of SAM boot explanation](https://www.worldofsam.org/node/1081).
  The first MGT directory record is an ordinary type-19 code file; its 9-byte
  file header precedes the original machine instructions. The marker lives
  outside all executed bytes. No custom DOS/ROM boot payload is imported.
* [SAM technical manual](https://github.com/stefandrissen/sam-coupe-technical-manual/blob/main/techmanual.md)
  and `SimCoupe/Base/IO.h`, `IO.cpp`: LMPR 250 maps low pages; VMPR 252 mode 4
  uses a two-page framebuffer; CLUT port 248 plus high-byte index; SAA ports
  511/255. The authored boot code never depends on the ROM stack; uses the low
  two pages as disposable framebuffer, avoiding the currently mapped code page.
* `libretro/simcp-mapper.c` passes directional bits and A, but
  `SimCoupe/Retro/Input.cpp:retro_joy0` only calls `Joystick::SetPosition` with
  directions, never sets the fire buttons. `Base/Keyboard.cpp` maps joystick
  1 to matrix row 4 (`Base/Joystick.cpp:ReadSinclair2`, right bit 3); A is the
  keyboard row 1 bit 0 (`Base/Keyboard.h`). `Retro/Audio.cpp:Audio::AddData`
  has its real playback path disabled (`#if 0`). No audio-output pass claim.

## Host execution (GCC 14.2 x86-64, disposable directories)

Both source revisions were checked exactly; NP2kai's canonical AZO234 remote
HEAD matched its pin. Disk SHA-256:

- `pc98.d88`: `b37d721378ea02f412780c5c95a2ee03f5bee39a821974dca7edbfefdc041431`
- `sam.mgt`: `7e7af661ea0e376989b08237f49f140ce71f6d02c1bcf0909096363764f1da73`

Structure test independently parsed the 154 D88 track pointers, all 1232
sector headers, the MGT directory and BOOT header, and empty sectors. x86
objdump confirmed the authored instructions/branches. No external software
files were supplied to the guest.

### PC-98 results

The stock `make -f Makefile.libretro -j4 platform=unix NP2KAI_VERSION=host-diagnostic NP2KAI_HASH=5939e0c`
from `sdl/` linked but `dlopen` failed with six undefined `ymzadpcm_*` symbols.
The two corresponding C source files are present upstream but missing from
the Makefile. The host-only supplementary makefile (no source edits) was:

```make
SOURCES_C += ../sound/ymzadpcmc.c ../sound/ymzadpcmg.c
$(TARGET): ../sound/ymzadpcmc.o ../sound/ymzadpcmg.o
```

Pass it as a second `-f` to the same command. Corrected output
`np2kai_libretro.so` passed `ldd -r` with no unresolved symbols. This is NOT a
production recipe or a stock build pass. The explicit host diagnostic version
string avoids inventing a release tag from the shallow checkout.

`core-try.py` ran 720 frames and gave a genuine authored text picture (2
colors in its sample, first nonzero audio at frame 24 which can be BIOS).
Companion paired trials used empty system directories with only an empty
`np2kai` subdirectory, separate HOME/cwd/save per process and these options:

```text
--frames 780 --press-frame 600 --hold-frames 24
--var np2kai_SNDboard=PC9801-86 --var np2kai_model=PC-9801VX
--var np2kai_async_cpu=OFF --var 'np2kai_joymode=Atari Joypad'
```

- All 600 pre-press picture hashes equal, exactly frames 600–624 differ (24
  input frames plus one-frame pipeline), all later frames equal. Active A
  read 14 times; both runs returned normally from teardown. Default joymode
  OFF separately yielded no independent A reads or picture difference.
- Post-press audio: 140,760 stereo frames each, 140,253 control and 140,205
  pressed nonzero, peak 203. This establishes PCM activity, not an measured
  exact pitch. Source deliberately programs distinct SSG periods.
- A separate matched 624-frame pair ending during hold showed the exact
  authored 640x400 plus/dot pattern, with all 26,400 foreground pixels
  changing from magenta `(255,0,255)` to yellow `(255,255,0)` and all 229,600
  black pixels retained. Held audio window 18,768 stereo frames each, 18,704
  vs 18,676 nonzero, peak 203. Teardown returned. Positive video witness,
  independent input response, and nonzero actual guest tone are verified,
  without any borrowed firmware files.

### SAM results and limitations

Stock `make -j4 platform=unix` failed on GCC 14's modern implicit declaration,
implicit int, incompatible pointer and conversion errors. No upstream source
was patched. Supplementary makefile appended permissive legacy diagnostics:

```make
CFLAGS += -Wno-error=implicit-function-declaration -Wno-error=implicit-int -Wno-error=incompatible-pointer-types -Wno-error=int-conversion
```

`make -f Makefile -f HOSTFLAGS -j4 platform=unix` linked `libretro-simcp.so`;
`ldd -r` had no undefined symbols. This is host-only compatibility, not a
production decision. `core-try.py` (600 frames, fresh HOME) returned loaded
true, 16 sampled colors, first sound zero; captured frame was the SAM ROM
copyright stripes, **not our diagnostic**.

An explicit supported native config route was tested separately, not described
as stock libretro content loading. `HOME` was disposable with
`.simcoupe/SimCoupe.cfg`, `CfgVersion=4`, `FirstRun=No`, `Disk1` set to the
absolute generated MGT, `AutoLoad=Yes`, `DosBoot=No`, `Profile=No`, `Status=No`.
`IO.cpp` inserts this configured disk but with `Insert`'s default false
fAutoLoad. The initial 700-frame paired trials sent host F9=290 at frame 180;
that did not boot, and the profile overlay confounded hashes. One bounded
retry used SAM's own F9 keyboard mapping (host keypad 9=265, 8-frame common
hold at frame 220) with overlay disabled; 800 frames, right held at 600–623.
Both F9 callback events delivered, before hashes identical, right read 24
times, both teardown returned. The control stayed on copyright stripes; right
merely exited to BASIC and displayed `7`. No authored mode4 pattern appeared.
Both audio callback totals **zero**. Neither stock nor config trial proves
SAM diagnostic execution, A/fire, generated PCM, or meaningful guest input.
No further speculative loader changes are made here; this requires owner
review of the core's content insertion and input routing.

## Remaining gates

PC-98: exact production source/build integration, linked core policy, physical
performance and hardware test, frequency measurement if needed. SAM: actual
content selection/boot via a supported route, intended mode4 positive witness,
actual response inside that guest program, and playback sink/fire support or
explicitly documented omission. No cloud timing is hardware timing.
