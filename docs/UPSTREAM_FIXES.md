# Fixes from other projects: what to take and what to leave

## Current recipes

Follow the order in each recipe when backporting a change. The patch
headers give the upstream revisions where the backports came from.

- The [core recipe](../tools/system/cores.sh) includes the FBNeo Psikyo SH-2 map
  correction and Nestopia's handling of NES 2.0 cartridge RAM.
- [Linux](../tools/system/kernel.sh) includes the exFAT vendor entry,
  cluster count, inode lookup and directory and file growth changes.
- [PPSSPP](../tools/system/providers.sh) includes the animation,
  interrupt and video copy fixes. The [CPU test preparation](../tools/psp-cpu/prepare.sh)
  uses the same order.
- [RetroArch](../tools/system/apps.sh) includes the IPS, BPS and UPS
  readers, JPEG decoding changes, controller axis mapping and sized
  achievement progress reads. Both frontends apply the large-list
  [achievement index](ACHIEVEMENTS.md) last.

## December 23 source survey

The decisions below describe the pins at the time of that survey.
“Present” means the code was seen in the pinned source. Speeds in the
survey came from other H700 systems.

A newer version is not a reason. Each row names the fault, and each verdict asks:
does birdOS have it, does the fix reach the cause, what does it cost in latency,
memory and battery, in that order, and is there a better way? Earlier decisions
stay where they are: [Mesa](MESA.md), [inherited patches](UPSTREAM_PATCHES.md),
[security](UPSTREAM_SECURITY_REVIEW.md), [PipeWire](AUDIO_SESSION.md#pipewire-1612).

## Where we slipped

ROCKNIX's July copy was a snapshot, not a promise. Three different things happened:

1. **Later fixes did not arrive by themselves.** Linux 7.0.11 stopped getting fixes
   with 7.0.14 in June. ROCKNIX is behind its sources too.
2. **birdOS dropped a setting without a decision.** The Wi-Fi power-saving rule
   below went with ROCKNIX's start-up scripts. It is the only such loss found.
3. **Some faults were there all along.** The graphics waits below are in
   ROCKNIX's versions as well. nuubOS found them by measuring.

## Take next, in this order

| # | Fix | Fault in birdOS | Cost and risk | Check |
| --- | --- | --- | --- | --- |
| 1 | **PPSSPP without GPU waits**, found by nuubOS in `libretro-ppsspp` [0001 to 0003](https://github.com/baf93/nuubOS/tree/7be237d/package/libretro/libretro-ppsspp) (PPSSPP's own license) | Present in 1.20.2: draws without an index range, CPU copies allowed on Mali, push buffers that wait | Taken with [PPSSPP 2.0.2](EMULATORS.md#wipeout-on-psp), which holds the first. It reaches full speed without the other two. In source, in no build | B27 |
| 2 | **Card slow after one read error**, Linux [`dac0fab3a9`](https://github.com/torvalds/linux/commit/dac0fab3a9) | Present: `queue.c` clears only the retry count, so that request slot reads 512 bytes at a time until restart | One line, applies cleanly, no cost | B28 |
| 3 | **Wi-Fi interrupt storm that locks the system**, [`a468dc9416`](https://github.com/torvalds/linux/commit/a468dc9416), seen on the RTL8821CS, our chip | Present: `rtw_sdio_handle_interrupt` never acknowledges the receive bit | Only with Wi-Fi on. Does not apply as is: needs [`07eb79021c`](https://github.com/torvalds/linux/commit/07eb79021c) first, and [`2fc87b00da`](https://github.com/torvalds/linux/commit/2fc87b00da) belongs with it. All three need fitting by hand | B29 |
| 4 | **Wi-Fi power saving off while Wi-Fi is on** (ROCKNIX did this) | The kernel turns saving on by default. nuubOS measured 6 KB/s uploads and 380 ms round trips from it on this chip | Some battery, only while Wi-Fi is on. Not ROCKNIX's extra process: use iwd's own `PowerSaveDisable` driver quirk if our iwd 3.0 takes it, which is unchecked. nuubOS's [0108](https://github.com/baf93/nuubOS/blob/7be237d/patches/linux/h700/0108-wifi-rtw88-leave-lps-on-light-traffic-with-hysteresis.patch) is the fallback | B29 |
| 5 | **exFAT faults on the games and saves partition**: [`896fcc9357`](https://github.com/torvalds/linux/commit/896fcc9357), [`942296784b`](https://github.com/torvalds/linux/commit/942296784b), [`cb9dbf8a4e`](https://github.com/torvalds/linux/commit/cb9dbf8a4e), [`48acff2eed`](https://github.com/torvalds/linux/commit/48acff2eed), [`ce12a39bed`](https://github.com/torvalds/linux/commit/ce12a39bed), [`0901a71e8c`](https://github.com/torvalds/linux/commit/0901a71e8c), [`7d390ca06f`](https://github.com/torvalds/linux/commit/7d390ca06f), [`3f5f8ee991`](https://github.com/torvalds/linux/commit/3f5f8ee991) | Moving a file to another folder removes the old name before the new one is written, so a write error in between loses the file. Others miscount free space or leave half an entry | No speed cost expected. A save that is replaced in its own folder does not take the losing path. Four need fitting by hand. Not the large rewrite of the driver | B28 |
| 6 | **Dreamcast sound processor**, Flycast [`5eb5209`](https://github.com/flyinghead/flycast/commit/5eb5209) (GPL-2) | Present in our fork `603814c` (`core/hw/arm7/arm64.cpp:443-459`): logical operations clear a flag that they must keep, so some branches in sound programs go wrong | About three instructions on those operations. An accuracy fix. **Not shown to cause the choppy sound** | B30 |
| 7 | **PipeWire wake-up after a larger buffer**, [`f0db3dd`](https://github.com/PipeWire/pipewire/commit/f0db3dd) (MIT) | Present in 1.2.8 and 1.6.12: on ARM a negative time becomes 0, so the wake-up is late when the buffer grows, and sound can drop out | One line. Matters when the buffer size changes, as when a game starts | B30 |
| 8 | **Card controller errors**, [`14dbf08fd8`](https://github.com/torvalds/linux/commit/14dbf08fd8), [`d7279bd2c3`](https://github.com/torvalds/linux/commit/d7279bd2c3), [`c6e5942759`](https://github.com/torvalds/linux/commit/c6e5942759) | Present. After a failed read, a stop that worked is reported as failed, so the card's own error report is ignored. Transfer lists use the lengths from before mapping, and a flush can deadlock when memory is short | Apply cleanly. No cost on the normal path | B28 |

Rows 2, 3, 5 and 8 also come with a maintained kernel. Moving from 7.0 to a
current stable kernel is a larger step with every H700 check repeated. Take
the single fixes first.

## Measure before deciding

- **Mesa copies on the GPU**, [`1a9bd6af`](https://gitlab.freedesktop.org/mesa/mesa/-/commit/1a9bd6af) (MIT).
  24.0.9 does every `glCopyImageSubData` with the CPU and waits for the GPU
  first. It was behind the slow Super Mario 64 of the N64 core before ParaLLEl, and
  holds for every program. [mesa-gpu-copy.patch](../tools/system/mesa-gpu-copy.patch) is the one change with its list of
  formats that must not use it, in no build: on A it won nothing beyond the mapped buffers below in
  Soulcalibur, Super Mario 64 and WipEout Pure. F-Zero X and Crazy Taxi are still to be measured.
- **Mesa keeps buffers mapped**, nuubOS [Mesa 0004](https://github.com/baf93/nuubOS/blob/7be237d/patches/packages/mesa3d/25.0.6/0004-panfrost-keep-cached-BOs-mapped.patch).
  **Taken for build 19** as [mesa-mapped-bo.patch](../tools/system/mesa-mapped-bo.patch).
  24.0.9's `panfrost_bo_unreference` unmaps each time. A, build 17 with the driver
  laid over it in memory, 1416 MHz, 2026-12-24, two runs each, without and with: Soulcalibur 37.7 and 38.0
  pictures a second, 39.9 and 40.0; Super Mario 64 (ParaLLEl) 59.5 and 58.9% of a core, 52.8 and
  53.2; WipEout Pure 120.8 and 119.6%, 118.6 and 117.0. Memory: no difference beyond the 17 MB
  between runs of one driver. Pictures side by side the same. The 32-bit driver passed the same pixel test on C, no 32-bit game has been tried.
  Mesa's own [`dc3bdbf2`](https://gitlab.freedesktop.org/mesa/mesa/-/commit/dc3bdbf2)
  does nothing here, because it still unmaps when the kernel supports `madvise`, as ours does.
- **Mesa tiles uploaded pictures without a copy** (ours, off): [MESA_UPLOAD](MESA_UPLOAD.md). Mesa's own
  main branch had nothing for it on 2026-12-25.
- **Mesa remembers a wrong index range** (repair ours, off): after a part of a buffer of 16 or 32 bit indices was
  replaced, 24.0.9 could go on with the old lowest and highest index. The same after the graphics chip wrote the indices
  itself, also in 26.3.3. In `mesa_counted` with wider loads for the
  look through the indices, [MESA_COUNTED](MESA_COUNTED.md#what-the-switch-does), item 5. Found while reading the
  malisx2 driver (MIT, ARMSX2), 2026-12-26.
- **Nine faults of our Mesa** (four repaired later upstream, one after upstream, four ours; off): [MESA_REPAIRS](MESA_REPAIRS.md).
- **A varying load on the G31 that overwrites its own sample index** (malisx2, MIT): left out for OpenGL ES. It
  touches only shaders that ask for one sample's value, which none of our programs does, and it changes the function that
  hands out registers, so its counts would be lost. Take it with the next counts. The Vulkan driver has its own repair.
- **Mesa checksums only on shown pictures**, nuubOS Mesa 0009. In God of War the GPU
  was busy 63% before and 47 to 56% after. No change in lighter games.
- **Saturn texture uploads and dynarec**, nuubOS `libretro-yabasanshiro`
  [0001, 0002, 0004](https://github.com/baf93/nuubOS/tree/7be237d/package/libretro/libretro-yabasanshiro)
  (GPL-2). Our core has the same mapped upload buffer (`ygles.c:505-525`). They
  went from 18.5 to 27.5 fps in Virtua Fighter 2 with 0001. Their base is
  another commit. Leave 0005: it adds a picture of delay.
- **Dreamcast on this GPU**, nuubOS `libretro-flycast` 0002: depth in the vertex
  shader took the GPU from 88 to 61% busy. Our fork is from 2021, so compare the shaders first.
  [flycast-range.patch](../tools/system/flycast-range.patch) already has the index range.
- **PLL switched off with the wrong bit**, Linux `5aae0639bcc6`, which ROCKNIX and
  Batocera now ship. Turning a video clock off the wrong way crashed an H616 board.
  birdOS [left it out on purpose](../tools/system/README.md) until the firmware
  handoff is tested. It matters when a video clock stops: HDMI, rate changes, sleep.
  It does not explain C's restart on the evidence so far.
- **PipeWire restart after a dropout**, [`23f6480`](https://github.com/PipeWire/pipewire/commit/23f6480).
  Same early start in 1.2.8. The report is about Intel sound chips, so try it only if
  a trace shows one dropout following another.
- **Bluetooth sound that never starts**, PipeWire [`d183728`](https://github.com/PipeWire/pipewire/commit/d183728).
  The state it repairs exists in 1.2.8. Take it if a headset connects silently.
- **HDMI**, nuubOS kernel patches. Taken for the TV part, which is off ([HDMI](HDMI.md)): 0004 and
  0021, HDMI sound. Its answers to a silent TV (0030) and a panel clock that moves (0027) are
  solved inside our module. 0026 is not needed, because the panel's controller never stops.
  Left: 0005, the audio clock, which without 0025 halves our speaker's pitch.
- **Card controller that never answers**, nuubOS kernel 0110. After one failed write
  every later access waited forever. A timer per request costs a little on every
  read, so measure it first.
- **DATA0 mask on the second card slot**, ROCKNIX 0158. Only needed after sleep, and
  already in the [sleep trial](../tools/system/h700-sleep.patch).

## Core updates with a named gain

Each needs old save states and saves opened first, because states can change.
One core at a time.

| Core | What we would gain |
| --- | --- |
| Snes9x | Nothing as a whole: since August it is another program, with the chips and the tiles of Snes9x 2010. The overrun in interlaced Mode 7 came with that and isn't in ours. Taken alone, for build 27: three repairs of the chips ([snes9x-chips.patch](../tools/system/snes9x-chips.patch)). With our own repairs of its processor ([snes9x-cpu.patch](../tools/system/snes9x-cpu.patch)) it passes all 1,610 cases of gilyon's free test program, before it stopped at case 39 |
| PicoDrive | Taken for build 27 at `dbdec26`: the 32X's processors, picture and interrupts in step in many more places, a crash in video transfers, FM voices after a load. On a handheld a heavy 32X game keeps its full speed, with 0.7 points more of a core (36.3 to 36.9%), and positions open both ways |
| Beetle PCE Fast | Nothing as a whole: rewritten in C it needs 15% more work for a picture. Taken alone, for build 27: lists of discs and two memory repairs ([pce-discs.patch](../tools/system/pce-discs.patch)). Two games on a handheld as before |
| Gambatte | Faster palettes. Its many December state changes are after ROCKNIX's version and overlap [ours](../tools/system/gambatte-state.patch): compare first |
| Genesis Plus GX | Mega CD timing and checks on damaged states. At `5d0164b` for build 27: the same pictures, positions open both ways, and a little less work in five games on a handheld |
| Stella | Version 8, due in December: about 10% less work for picture and sound, a game that jams the CPU no longer hangs the core, SaveKey and AtariVox saves, Star Raiders' keypad. Its states are new, so ours need a new number and [our sound block](../tools/system/stella-state.patch) a new version. Keep [our start](../tools/system/stella-start.patch): version 8 still plays all 61 pictures |
| FBNeo | Nothing as a whole: 2,063 changes since May rename sets of files and add boards far too heavy for this chip. Taken alone for build 27: the SH-3 and the drawing of Cave's later shooters, on two cores of their own, and no more hang at their start or end; (ours) a saved position of 73 MB instead of 137 for them; the SH-2 of November (Street Fighter III, Psikyo, Kaneko); the Z80 without the Spectrum's bookkeeping; two of the Neo Geo's FM voices back on their side after a load. On a handheld, before and now: a heavy scene of a Cave shooter at 53 and 86% of full speed, the slowest pictures 55 and 31 ms; a Psikyo game 97 and 46% of a core, CPS-3 57 and 51, Neo Geo 53 and 50, CPS-2 49 and 46, all at full speed. Our memory transfer and form of a saved state stay: the new transfer took 80% more work in a program that moves much |
| Beetle VB | Taken for build 27 at `3d8052c`. On a handheld, before and now: 45 and 35% of a core in a test program that waits asleep, 71 and 38% in one that asks over and over whether the picture is drawn, as many games do. The same pictures and sound, positions open both ways, and 1 MB less lost with each game started. No commercial game has run on it here yet |
| Nestopia | Nothing: at `d071ee0` the same pictures need 37% more work, and twice as much with its new defaults, which switch a television filter on |
| NeoCD | Fitted at `b1e04c7` (commit 6b31111d7): a third less work for still pictures, a start without the console's BIOS, tracks in MP3, and the darkest bit of a color, which the console has. With our lists for a line games that move sprites while the picture is drawn need 7% less work instead of three times as much, and positions saved so far open. A Neo Geo CD game on a handheld comes first, with and without a BIOS |
| WonderSwan | Rewritten on December 25 (63 changes in a day: processor, picture, sound, clock, cartridge memory). Look again when others have played with it |
| Atari 5200, Fuse, DOSBox Pure, Gearsystem, Gearcoleco | Save, state and memory fixes |
| MAME 2003-Plus | CPS state fixes and an SH-2 fault on ARM. Not the head: December 22 is a run of undone experiments |

The others have no gain worth a change. mGBA is newer here than in ROCKNIX. Two repairs of how it stores several
registers at once (commit 31db915a6) pass all of jsmolka's free tests of the processor, before ARM stopped at 522 and
Thumb at 230. A game that does nothing else needs 1.2% more work for a picture. They wait for a game on a handheld.

## Leave

- **Panfrost in Linux gathers a job's dependencies after arming it**, though from then on nothing may fail (`panfrost_job_push`,
  the same in Linux's development branch on 2026-12-26; read by Codex). It takes a refused allocation of a few bytes, and then our kernel's
  `drm_sched_job_cleanup` frees the armed job, whose signal nobody has been told of. The program gets the same error either way.
  Nothing to gain.
- **RetroArch's head.** Thousands of changes since our pin and dozens a day this
  week. Take single fixes when a fault here names one.
- **A whole newer Mesa.** [Decided](MESA.md).
- **nuubOS's Dreamcast sound thread** (0004, 0009). Written for a much newer Flycast,
  and the game may see the sound chip up to 23 ms late. Try row 6 first.
- **ROCKNIX's Mali driver from Arm.** Closed.
- **ROCKNIX's battery daemon.** One more process that polls. The doubt behind it is real, see below.
- **ROCKNIX 0157**, which hides the power key, its KWin pacing and its memory
  settings: they belong to its desktop and services.
- **Charging at 1500 mA and higher clocks** (Batocera, muOS). The 70% limit and heat rules are ours.
  nuubOS measured no gain from 1512 MHz.
- **Yabadabadoo** for Saturn: 32-bit only in ROCKNIX and marked experimental.
- **muOS and Knulli kernels.** Both use Anbernic's old kernel, so their fixes do not carry over. JELOS ended in May 2024.
- **SDL2 and wlroots.** Nothing beyond our own patch and the [security review](UPSTREAM_SECURITY_REVIEW.md).
- **The power chip's power-off lock.** Linux 7.0.11 and mainline 7.4 (read 2026-12-24) write the
  chip's off bit through regmap, which takes a mutex, from a handler that must not sleep
  (`drivers/mfd/axp20x.c`, `axp20x_power_off`). [lockdep reports it](../tools/cloud/debug-kernel/README.md)
  at every power off in the guest. No fix upstream and no fault seen: it is the kernel's last act and
  nothing else holds the lock. Rockchip's driver had the same kind of fault and moved its handler to
  [the stage that may sleep](https://lkml.iu.edu/hypermail/linux/kernel/2407.3/09149.html), if ours ever needs it.

## Already right

- A Wi-Fi radio that misses its one scan at start: muOS power cycles it
  ([31453974](https://github.com/MustardOS/internal/commit/31453974), Aleksei Reuk,
  GPL-3, idea only). We [bind its controller again](WIFI.md#a-radio-that-didnt-answer-at-start),
  on demand.
- The PLL notifier order, the USB clock, the Wi-Fi retry, exFAT's rename checksum, and
  the atomic rumble callback.
- LPDDR3 training: U-Boot's `5a24cc0` is in [our patch 0001](../kernel/uboot-fast/patches/0001-rocknix-dram_sun50i_h616.patch).
- RAM voltage on LPDDR3 units. nuubOS traced crashes under load to Linux lowering
  1.2 V to 1.1 V. [Our range](LPDDR3.md) prevents that, and their 100 clean runs support it.

## The battery reading is in doubt

A [ROCKNIX change](https://github.com/ROCKNIX/distribution/commit/4dda35cbb1) says that only Anbernic's own loader programs the AXP717's charge curve.
birdOS uses neither that loader nor a curve of its own, so the percentage may be off. Our
notes fit: 70% with charging paused read 4.10 V, which nuubOS calls about 90%. Charging raises the voltage,
so this is not proof. The 70% limit stays as it is. B31 settles it.

## How far each project was read

birdOS pins are in [cores.lock](../tools/system/cores.lock) and the `.sources` files.

| Project | Read to |
| --- | --- |
| ROCKNIX | `3e4ee585` to `20082445` |
| Linux | `204d9a62`, December 22, titles for the drivers we use since 7.0 |
| Mesa, PipeWire, Flycast, PPSSPP | `e5ffd07c`, `3181412`, `6c97987`, `facf1f4` |
| nuubOS | `7be237d`, patches and developer notes. Patches carry the patched project's license |
| Batocera, LibreELEC, Armbian | `f858249`, `d6cd2fb`, `ae98f5d`, change lists for this chip |
| Knulli, muOS, JELOS | Change lists |
| RetroArch, BlueZ, SDL2, U-Boot | Change lists. BlueZ `fc302ab`, RetroArch `ae76aa72` |

**Not covered:** the mailing lists and open requests were only searched, not read
through. That found one open item, a [DE33 clock position fix](https://lists.infradead.org/pipermail/linux-arm-kernel/2026-May/1127893.html)
whose author says the old positions work "just by luck". PaperPlane was not used.
