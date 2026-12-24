# Owning the whole stack

**A plan, 2026-12-23. Nothing here is built because it is listed here.** dani's goal: audit
every library, driver and program we inherit and make our own birdOS version, "from boot to
anything the user experiences". This page ranks that work, across the loader, kernel, system,
games and menu. It holds the order and the verdicts. The evidence stays where it is linked, and
the verdict for each file of SYSTEM is in the [load map](COMPONENTS.md#load-map).

Labels: **device** was measured on a unit, **guest** ran in an emulator, **model** and
**estimate** are arithmetic, **source** was read. Sizes marked ≈ are the load map's.

## What "our own version" means

Our largest gains came from changing **who does the work and when**: the menu in the early
archive, bird-init as PID 1, one sound process. Rewriting the inside of a library has gained much
less. RetroArch's own code costs [about 0.1 ms a frame](PLAYING_GAMES.md#in-short) (guest). Its
place between the core and the screen costs far more. So each part gets one of these:

| Verdict | What we do | What it costs us later |
| --- | --- | --- |
| **Write** | Our own program replaces it, made for this handheld | All of it is ours to fix |
| **Cut** | Keep the proven code, remove what this handheld can't use, move the work, carry our patches | Each upstream change has to be fitted by hand |
| **Follow** | Stay close to the original, built with only what we use | Little. New versions go in easily |
| **Leave out** | Remove it, or make it an optional part | Nothing |

**A part moves up to Cut or Write only if** a person would notice, or a higher
[priority](../DEV_PLAN.md#performance-priorities) gains, and a measurement against the current
part says so. Proven code is the starting point. PaperPlane's code is not used, only its ideas.

**When is a part finished?** When it meets its target on the handheld and nothing in it faces
the outside. The menu, the display path, the loader and an emulator can then rest for years. Parts that read
data from strangers can't: Wi-Fi, Bluetooth, OpenSSL, the kernel's network and file system code,
film and font decoders. Those need fixes for as long as people use birdOS. That is the main reason to keep
them on Follow.

## The order

Boot latency comes first, as agreed. Ranked by how much a person feels,
how often, and how sure we are.

| # | Work | Verdict | What it should give | Evidence | State |
| ---: | --- | --- | --- | --- | --- |
| 1 | **The start**, every part from the first instruction to the first game | Cut the first stage, Write `bird-boot` in U-Boot's place, Write the panel driver and `/init`, Cut the kernel | Every start: about 215 ms from the first stage and 65 to 95 from `bird-boot`. Light 23 to 245 ms sooner, and up to 290 ms sooner to a game | The first stage is 203 ms behind PaperPlane on the same unit (device). The gains are estimates | [Boot roadmap](BOOT_STAGES.md#next-boot-work), with a [verdict for each part](BOOT_STAGES.md#every-part-on-the-way-and-our-own-version-of-it). First stage: [Codex](FIRST_STAGE_BRIEF.md) |
| 2 | **The graphics driver, for this one GPU** | Cut | More pictures in heavy games, one fix for all programs, closed ones too | Soulcalibur and F-Zero X lost time to the same cause (device), a PSP game on nuubOS too. The shared fix is an [idea](#2-one-graphics-driver-for-one-gpu) | New |
| 3 | **`bird-play` in place of RetroArch** | Write | Press to picture 11 to 14 ms instead of 24 to 41. Leaving in 17 to 33 ms instead of 111 to 539. 10 to 20 MB in a GB game instead of about 50 | Today's numbers: device. New ones: model and estimate | [Designed](PLAYING_GAMES.md). Step 0 approved and [written](PLAYING_GAMES.md#step-0-the-two-lab-programs), not run |
| 4 | **Heavy emulators**: N64, Dreamcast, PSP, Saturn, DS | Choose the best one, then Cut | F-Zero X at full speed instead of 56% | ParaLLEl N64 does it on B (device, PaperPlane's build) | [Games work](GAMING_STACK.md#resume-here) |
| 5 | **The kiosk**: PSP, DS, films and ports | Cut now, Write later | 2.76 MB less memory traffic and one GPU job less a picture. Later no wlroots, input or seat helpers | Guest, model | [Patch waits for B14](FRAME_PATH.md) |
| 6 | **The session**: `supervisor.sh`, the exit helper and `run-content.sh`, 4,600 lines of Bash | Write | Less work between menu and game, about 1.2 MB | Memory: device. Time: not measured | [Proposed](IDLE_MEMORY.md#next-largest) |
| 7 | **The kernel**: a maintained version with only our drivers | Cut | Fixes again. Speed only from a smaller file, 28 ms (estimate) | Linux 7.0 has had no fixes since June. The 7.3 rehearsal was [253 KB larger](KERNEL_SPECIALIZATION.md#combined-7310-replay-task-22), about 11 ms (estimate) | [Rehearsed](KERNEL_SPECIALIZATION.md#combined-7310-replay-task-22) on a host and guest |
| 8 | **Wi-Fi with iwd alone** | Leave out NetworkManager, GnuTLS, GMP | ≈14 MB, and one service less for each connection | Source | [Known option](WIFI.md) |
| 9 | **The library index as a small native program** | Write | Python (≈32 MB) can leave the base with updates and PortMaster. No gain in the menu, the index already runs behind it | Source | Load map |
| 10 | **Device events without udevd and systemd's library** | Write | ≈18 MB, and no udevd around each accessory | Source. USB and Bluetooth pads must keep working | [bird-dev](SUPERVISOR.md#milestones) did the built-in half |

Work under 4 belongs to the games thread and the first stage to Codex. This page doesn't change either.

## First steps for the top five

### 1. The start

The order is the [boot roadmap](BOOT_STAGES.md#next-boot-work), and it is kept only there. In short: first
loader stage, panel, `bird-boot` instead of U-Boot, hand-over and first game, second first-stage loader,
a kernel and early archive for this board only, the picture from the loader, and **last** the film against PaperPlane.

**Proof:** each step has its own times on A before and after, for a loader 20 restarts and 5 power-ons.
**Way back:** U-Boot stays on the card behind `bird-boot`. For the first stage, today's loader through the card reader.

### 2. One graphics driver for one GPU

Panfrost and Mesa serve dozens of chips, and we use one: the Mali-G31. The G31 doesn't see what is in the
CPU's cache, so the driver gives programs uncached memory. Reading that back is very slow. It cost
three slow games much of their time, and each got its own fix:

| Game | What was read back | Fix so far |
| --- | --- | --- |
| Soulcalibur | The list of vertices of every draw | A patch in Flycast |
| F-Zero X | The finished picture | A patch in Mesa |
| God of War, on [nuubOS](UPSTREAM_FIXES.md) | The list of vertices | A patch in PPSSPP |

Ports and DraStic can't be patched that way. The driver can solve it once. Linux 7.0 already
offers cached buffers for this GPU (`PANFROST_BO_WB_MMAP` with `SYNC_BO`, driver version 1.6). Mesa's shared
library knows them since 26.x, but its OpenGL ES driver never asks for them, also not in 26.3.2 (source, read
today). Our Mesa 24.0.9 knows nothing about them.

Dot owns the source for this, after the boot steps ([board](https://github.com/danielbuva/birdOS/issues/5)). The counts and trials run on A.

1. Count the time in `u_vbuf_get_minmax_index` in PPSSPP, Flycast without our patch, and one 3D port on
   A. If it is small outside Soulcalibur, stop here.
2. Ask for cached memory for vertex lists only, and flush it before each draw. The simpler rival is to note the
   range while the program hands the list over, and never read it back. Compare both.
3. Add nuubOS's two buffer changes and the [GPU copy](UPSTREAM_FIXES.md#measure-before-deciding), one at a time.

**Proof:** pictures a second and the slowest 5% in Soulcalibur, WipEout Pulse and a port, then exact
pictures in the games that never had the problem. **Risk:** a missed flush shows wrong triangles, and only sometimes.
A newer Mesa is [not the answer](MESA.md) by itself.

### 3. `bird-play`

Step 0 is two lab programs with nothing installed, on A because B keeps PaperPlane: one draws just ahead of the panel's light,
one plays straight into the codec. They decide whether the design holds. GBA follows as the first core.
[Bars and ways back](PLAYING_GAMES.md#build-order) are set for each step. RetroArch plays every core that has not moved.

### 4. Heavy emulators

Don't write an emulator. Compare the existing ones in the same scene, take the fastest that keeps saves and
accuracy, then cut it to our GPU and four cores. First ParaLLEl N64 in our own system on A.
Do 2 first where both would touch the same problem, or the core gets a patch that the driver makes useless.

### 5. The kiosk

Run B14: show the program's own picture without drawing it again. If it passes, the kiosk only needs one full-screen window,
one panel, a message bar and one pad. That is a small compositor of our own without wlroots, libinput and seatd.
Write it only after B14, and keep Wayland as the language programs speak, so ports need no work.

## The whole stack

| Part | From | Already ours | Verdict |
| --- | --- | --- | --- |
| Boot ROM | Allwinner, in the chip | - | Can't change |
| First loader stage, U-Boot | U-Boot 2026.01 | Decoding while reading, direct jump, both memory types | **Cut** (1) |
| Secure firmware BL31 | TF-A 2.12 | Sleep stub, in no build | **Follow.** Only quieter, with the next loader |
| Kernel core | Linux 7.0.11, 23 ROCKNIX patches | Start order, tables, options | **Cut** (7) |
| Pad, panel, display, power and codec drivers | Linux, ROCKNIX | Pad driver ours. The others patched | **Cut.** They decide light, delay and sound |
| exFAT, SquashFS, card, USB, Wi-Fi and Bluetooth drivers | Linux | One exFAT fix | **Follow.** User data and strangers' data. Take [the listed fixes](UPSTREAM_FIXES.md#take-next-in-this-order) |
| Radio firmware | Realtek, closed | - | Can't change |
| Early archive | BusyBox, musl, fsck.fat | Menu, FAT gate, release check | **Write** the small `/init`, keep fsck.fat |
| PID 1, devices, standby, settings, crash log | - | Ours | Done |
| Session scripts | ROCKNIX and ours, Bash | Launch owner in C | **Write** (6) |
| udev, systemd's helpers | systemd | bird-dev | **Write** (10) |
| Mesa, Panfrost | Mesa 24.0.9 | Start-up and read-back patches | **Cut** (2) |
| Compositor | wlroots 0.19.3 | bird-kiosk on top | **Cut**, then **Write** (5) |
| SDL2 | SDL 2.30.12 | Pad and Wayland patches | **Follow.** Every port relies on its behavior |
| X11 | X.Org | - | **Leave out** of the base. Goes with ports |
| Sound server | PipeWire 1.6.12 | One process with our session | **Follow.** Games leave it with `bird-play`. Bluetooth, HDMI and ports stay |
| WirePlumber, Bluetooth | BlueZ 5.79 | Pairing and switch | **Follow**, optional part. Our session can replace WirePlumber later |
| Wi-Fi | iwd, NetworkManager | Our Wi-Fi screen | **Follow** iwd, **leave out** the other (8) |
| Game program | RetroArch | 18 patches: pace, saves, resume | **Write** (3) |
| Heavy emulators | libretro, PPSSPP | N64, Saturn, Dreamcast patches | **Cut** (4) |
| The other 30 cores | libretro | State and save fixes | **Follow.** The nine systems measured hold full speed, except the heavy ones. Add `bird-play`'s two calls |
| DS | DraStic, closed | Save and touch layer | Can't change. [DSperate](DSPERATE.md) would be **Cut** |
| OpenBOR | DCurrent | Saves, checkpoints | **Follow** |
| Films and music | MPV, FFmpeg 6.1.5 | Controls, positions | **Follow**, built for what we play. [Video decoder](VIDEO_DECODE.md) is a trial |
| Books | KOReader | Launch and page cache | **Follow**, optional part |
| Ports | PortMaster, Box64, Box86, old libraries | Kiosk session | **Follow**, optional part. Common libraries they miss, like OpenAL Soft, are built plain. Never work for one port |
| Library index | Python | Ours | **Write** natively (9) |
| Updates | Our tools, Python, OpenSSL | Ours | Done in design. **Follow** OpenSSL, always |
| Menu, themes, tools | - | Ours | Done |
| C library, Bash, coreutils, compression, fonts | GNU and others | Built smaller | **Follow.** Ports expect exactly these |
| Building it all | Buildroot 2025.02.20, ROCKNIX patches | Our recipes | **Follow** Buildroot. Replace each ROCKNIX import when its part is touched |

## Where owning gains nothing

- **Security code** (OpenSSL, iwd, BlueZ). Our own version would be slower to get fixes and no faster to use.
- **The C library and SDL2.** Ports are built against them. A cut version breaks programs we have never seen.
- **Light emulators.** The measured ones already hold full speed. What is left to gain is around them, in 3.
- **Decoders.** FFmpeg's ARM code is better than what we would write. Choosing what to build is enough.
- **File systems.** An error there loses saves.

## Keeping up with the originals

**Prepared, not on the Mac yet.** A private folder on dani's Mac, outside this repository, will list every part with its source, which of its files
matter here, what we changed and what to look for. Its script reads the pins from this repository and shows only commits
nobody has judged yet. Any agent can run it. Verdicts that lead to a change go to
[UPSTREAM_FIXES](UPSTREAM_FIXES.md) as before, with the check that proves them.
