# What PaperPlane's start teaches birdOS

PaperPlane is another firmware for H700 handhelds, the RG34XX-SP among them.
Its source was read on 2026-12-22: github.com/PaperPlaneOS/paperplane at
4c6443b and paperplane-menu at 180538a. **Source only.** Nothing here was built
or timed by us. Their numbers are their README's; ours are from
[BOOT_STAGES](BOOT_STAGES.md) and [BASELINE](BASELINE.md), build 13 on C.
Savings are estimates unless marked measured. None of it goes into the build of
2026-12-23. It is input for the boot latency work that follows.

## The two starts side by side

Same clock for both: the ARM counter, from the moment the SoC leaves reset.

| Point | PaperPlane (RG SP / RG34XX, their README) | birdOS (C, measured) |
| --- | ---: | ---: |
| Linux starts | 0.8 to 0.9 s | 0.93 s |
| Menu's first frame | 1.5 to 1.6 s | 1.07 s, in memory |
| A game can start | not published | 2.47 s |

**Why theirs looks comparable.** Their panel lights inside the kernel: fbcon
takes the screen as the display driver binds (no deferred takeover), so the
panel's 255 ms of waits and their logo come before `/init`. The menu then draws
straight into `/dev/fb0` with no mode set, onto a panel that is already lit.
Ours draws in memory at 140 ms of kernel time and the panel lights about 250 ms
after that (estimate, never filmed). First light is therefore similar for both,
roughly 0.4 s of kernel time each (estimate). Where PaperPlane is clearly ahead
is the time to a game, because nothing runs between the card and the menu.

Their kernel itself is not faster: no probe-order, async-probe, card or panel
speed-ups, and the panel's Display ID reads and both 120 ms waits are still in.
Our boot-order patch, card power waits, deferred Wi-Fi power-up and removed ID
reads are all ahead of it. Dropping the initramfs was already weighed in
BOOT_STAGES: about level for us.

## Worth taking, ranked

| # | Item | PaperPlane source | Where it helps us | Gain (estimate) |
| ---: | --- | --- | --- | ---: |
| 1 | **Check FAT only when its dirty bit is set.** Shell builtins read the boot sector; `fsck.fat -a` runs only then, with a 60 s limit and a "Checking card" screen | `system/lib/paperplane/common.sh` `fat_marked_dirty`, `fatrepair.sh`, `boot.sh` 609 | Row 16: the full BIRD check at every start. Keep the check after card mode and updates, which macOS can leave unmarked (`launcher/bird-fat-check.c` already runs after card mode) | 120 ms off storage ready (row 16 measured 122) |
| 2 | **No speaker warm-up in the start-up chain.** Their codec patch cuts the amplifier's 700 ms sleep to 50 ms. The menu switches the playback path on by ioctl without opening a stream | kernel patch 2010, menu `src/chip/h700/kernel_h700_mainline.h` | Our `h700-codec.patch` already removes the sleep but has not run on C. Once it has, a launch need not wait for the 270 ms codec job | up to 270 ms off "a game can start" |
| 3 | **Read the first game's files ahead, by exact list.** RetroArch, the loader, its libraries, Mesa's GBM backend, configs, ALSA config, in 128 KiB `pread`s at nice 19 and idle I/O, paused while the menu reads the card, stopped at hand-over. Their note: the first launch is about 2 s slower without it | menu `src/chip/h700/readahead.c` | `bird-readahead` copies SYSTEM's first 20 MB, and only after the device replay. **Our variation:** start it at storage ready and add the last-played core, which PaperPlane cannot (its menu keeps no last game) | 0.2 to 0.8 s on the first game after a start |
| 4 | **GPU driver as a module, loaded after the list and sound.** A launch waits for it, about 87 ms on their RG SP | menu `src/core/main.c` 2462, `kernel_h700_mainline.h` 62-70 | Row 12: ours starts in the kernel before `/init`. This is BOOT_STAGES proposal 2; their order (list, sound, GPU, then read-ahead) shows how to keep it off a game's path | 60 to 120 ms to the menu (BOOT_STAGES) |
| 5 | **Quieter secure firmware.** TF-A built with `LOG_LEVEL=10`; ours prints four NOTICE lines at 115200 baud, about 230 characters | `chips/h700/loader/loader.json` `tf_a_make_args` | A new BL31, so ride with the deep-sleep loader | about 20 ms per start |
| 6 | **System checked at install, not at every start.** An update is read back and hashed once | `docs/updates.md` | Row 17, 139 ms measured. Our docs keep the check on purpose; moving it beside the mounts (BOOT_STAGES) is the safe half. Dropping it is dani's call | up to 139 ms |
| 7 | **Panel timing in the kernel log.** `pp_boot: panel prepare ms= cmds_ms= id_ms=` and `panel enable ms=` | kernel patch 2009 | First light and check P2 from dmesg, without a camera | measurement only |
| 8 | **SPL stage marks kept for Linux**, including the fix for marks U-Boot drops before RAM is up | loader patches 2001, 2002 | Row 5 (451 ms) has never been split | measurement only |
| 9 | **`loglevel=3`, no serial console by default** (their 8250 driver is a module) | `chips/h700/chip.json` 113-127, `linux.config` | Ours prints errors on a synchronous serial console before `/init`. A serial console could be a configurator option | 1 to 2 ms, plus about 7 ms per error line |
| 10 | **`video=HDMI-A-1:d`** | `chip.json` | HDMI-on builds only | 0 to 20 ms with a cable in |
| 11 | **`CONFIG_TRIM_UNUSED_KSYMS`** | `linux.config` | A smaller kernel, read at 42 ms per MB | a few ms |
| 12 | **Their FIT layout ships**: external data aligned to 512 bytes, as our untried `fit-direct` | `tools/build_loader_h700.sh` 433-446 | Evidence for the fit-direct trial on B | 55 to 125 ms (LOADER_START) |
| 13 | **Shorter strap wait.** Two samples 100 us apart | loader patch 2013 | Our 0110 waits 5 ms on LPDDR3 units ([LPDDR3](LPDDR3.md) asks for a measurement first) | about 5 ms, LPDDR3 only |
| 14 | **Guard tests on the first frame.** A census of what runs before it, and a budget test that fails if it grows | `tests/fixtures/first-frame/census.json`, `tests/unit/test_first_frame_budget.py` | Protects our 4.4 ms row 13 | 0 |

Items 1 to 4 and 6 act on the gap between storage ready (550 ms) and "a game
can start" (1535 ms). With [bird-ready](BASELINE.md) (about 0.45 s, measured in
isolation, in source), they could take most of it.

## Not worth taking

- No initramfs: about level for us, and it would cost the menu that draws before
  the card is found.
- Panel lit by fbcon at the display driver's bind: about 15 ms sooner light,
  but `/init` waits about 250 ms longer unless moved off the main path. Our own
  `panel_light` (115 ms) and starting the panel in the loader are larger.
- Panel revision read at every start (about 3 ms): our setup finds it once, by
  dani's rule.
- Slot record plus extlinux on ext4: one more read than ours. Its two-copy,
  checksummed raw record is still a good shape for BOOT_STAGES proposal 8.
- Their card patches 2012 and 2013 change nothing at boot. 2013 (180 degree
  phases at 50 MHz) may help write reliability on some cards.
- Already ours or better: no kernel move, decoding while reading, no DTB copy,
  menu catalogue before storage, first-start partition marker, static first-frame
  code, saved random seed.

## Open questions

- Their `boot.sh` comment puts the menu's start near 0.9 s of uptime, which does
  not match their README's 0.6 to 0.7 s. No device logs are in either repo.
- What our compositor costs a game launch. PaperPlane shows that RetroArch does
  not need one.
- Whether BIRD-DATA (exFAT) could use the same dirty-flag trick.

Settled 2026-12-23: deferred page set-up is on. `kernel.sh` enables it and stops the
build if it is missing, and build 13 had the same lines. The recorded configs in
`kernel/rocknix/trim/expected/` that say otherwise belong to the older ROCKNIX kernel.

## Licences

PaperPlane is GPL-3.0-or-later. Its THIRD_PARTY.md says its kernel and U-Boot
patches keep their GPL-2.0 terms, and the menu is GPL-3.0-or-later. Check each
file's own header before copying anything.
