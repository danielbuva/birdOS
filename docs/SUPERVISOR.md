# birdOS supervisor

Linux starts one program first, and that program starts and stops everything else. On most systems it is systemd.
birdOS uses its own small one, bird-init, and this page says how it works.

State: **the only PID 1**. Every SYSTEM build contains bird-init and there is
no systemd variant. A, B and C run it (C was first, on 2026-12-21). udevd and hwdb are still
in SYSTEM, and the button, hotplug, lid and jack checks are
[open](#milestones). Sections below keep the systemd figures as the baseline.

Goal: replace systemd, udevd, journald and the always-on D-Bus daemon with
one fixed birdOS PID 1 and a build-time device
table. Judge it by the [priorities](../DEV_PLAN.md#performance-priorities):
application readiness and game start first, then resident memory, then
idle wakeups, then SYSTEM size. Saves, recovery and USB developer access
must not get weaker.

## What systemd cost

Integrated build v6.23-i08fe2b7 on C, idle at the menu, December 20, 2026,
n=1, PSS in KiB from `smaps_rollup`:

| Process | PSS |
| --- | ---: |
| systemd (PID 1) | 6344 |
| systemd-udevd | 4428 |
| systemd-journald | 2685 |
| dbus-daemon | 1355 |
| **Manager total** | **14812** |

For comparison the launcher is 960 and WirePlumber 7419. SYSTEM also carries
a 13.0 MB `hwdb.bin` and 44 udev rule files, most for hardware this board
cannot have.

Startup costs, from the isolated trials on C:
systemd spends 300–410 ms loading units before it starts any job. With one
CPU online, PID 1 used 0.8–1.5 s of CPU, udevd 1.0 s and the device replay
0.4 s before a queued game started. The early menu is already on screen
before PID 1, so the win is in application readiness and queued games, not
the first frame.

## First result on C

Isolated trial on C, December 20, 2026: the **installed** v6.23-i08fe2b7
SYSTEM and early archive, a fresh copy of its STORAGE seed, all in RAM,
four CPUs, installed kernel, alternated, n=5 each. The only difference is
PID 1: systemd, or bird-init bound over it with the
[milestone 1 table](../tools/system/bird-init.h). udevd and dbus still run
under bird-init. The trial masks powerstate in both arms; the installed
powerstate keeps the charge limit. Milliseconds from PID 1, median [range].

| | systemd | bird-init |
| --- | ---: | ---: |
| Replacement launcher's frame ready | 827 [792–858] | 210 [187–227] |
| Profile contract | 981 [971–994] | 451 [448–457] |
| Application contract | 1348 [1326–1365] | 866 [856–871] |
| PSS of all processes after 12 s idle, KiB | 34279 [34051–34436] | 27734 [27530–28081] |
| Idle CPU after the contract | 0 | 0 |

A game queued before PID 1 (Gambatte, the trial ROM) through the real
supervisor, `bird-scope` and its native cgroup2 scope under bird-init, same
method, n=5 alternated:

| | systemd | bird-init |
| --- | ---: | ---: |
| RetroArch started | 1062 [1047–1079] | 506 [484–519] |
| PCM running | 1805 [1778–1806] | 1210 [1199–1225] |
| Second page flip (first game frame) | 1875 [1841–1877] | 1271 [1259–1284] |

With `bird-dev` in place of the boot trigger (same queued game, bird-init
in both arms, n=5 alternated):

| | udevd at boot | bird-dev |
| --- | ---: | ---: |
| RetroArch started | 490 [466–500] | 462 [436–477] |
| Application contract | 978 [941–992] | 894 [882–904] |
| PCM running | 1205 [1179–1213] | 1150 [1140–1173] |
| Second page flip (first game frame) | 1265 [1239–1282] | 1213 [1205–1236] |

udevd then started at 5.0 s and the deferred trigger ran as before. The
trial shares the running kernel, so module loading is not in these
numbers, and the USB port carried the SSH link, so USB hotplug through
`bird-dev watch` is untested on the device.

With D-Bus started only when Bluetooth or the network stack asks for it
(bird-init with `bird-dev` in both arms, n=5 alternated):

| | D-Bus at boot | D-Bus on demand |
| --- | ---: | ---: |
| RetroArch started | 462 [435–466] | 441 [417–452] |
| Application contract | 894 [884–908] | 874 [853–907] |
| PCM running | 1147 [1136–1153] | 1136 [1118–1148] |
| Second page flip (first game frame) | 1206 [1199–1214] | 1195 [1177–1207] |

PipeWire and WirePlumber run without the bus; PipeWire logs that its
portal module found none. `systemctl start bluetooth` in the trial pulled
in D-Bus, waited for its socket (`ready_path`), started bluetoothd and
restarted WirePlumber so it sees BlueZ. bluetoothd could not reach the
adapter inside the trial's network namespace.

With the trial sharing the host network (`/tmp/bird-pid1/host-net` on C,
which also exposes `/dev/rfkill`), `systemctl start systemd-rfkill iwd`
pulled in D-Bus, iwd found wlan0 and a scan listed nearby networks; no
connection was made. iwd removes the kernel's wlan0 when it starts and
recreates it, so after the trial the installed system had no wlan0 until
its own iwd runs again. Bluetooth stays untested: C shows no Bluetooth
adapter in rfkill even under systemd, so bluetoothd exits before the
check means anything.

This trial first exposed a race: a request on the socket started
`rocknix-autostart` beside `bird-prepare-profiles`. Requested starts now
wait for their order, as systemd's do; the numbers above are after that fix.

udevd's PSS rose from 4.3 to 6.5 MB because it no longer shares
`libsystemd-shared` with PID 1; replacing it is milestone 2. The visible
early menu runs before PID 1 in both arms and is not in this table.

Under bird-init on C (n=1 each): `bird-scope active` accepted the recorded
invocation and refused another; `pause` froze the scope and `resume`
thawed it; `stop` ended the game with TERM alone, the scope directory and
session record went away and the menu returned. `systemctl poweroff`
during a game reached RetroArch as TERM; it saved SRAM and its automatic
state, the session ended with 143 and the namespace ended.

Not covered yet: a physical restart and power-off as the real PID 1, hotplug, Bluetooth, Wi-Fi and
the screen-off charger (absent from a fresh seed in both arms). The trial
fixture lived only in C's RAM (`/tmp/bird-pid1`).

## Installed test build on C

From 2026-12-21 C booted with `bird-init` as the real PID 1, and B ran the
same image. It was a **test build**, not a release.
The release on the card was still v6.23-i08fe2b7; only its data-partition
SYSTEM image (`Bird/runtime/v6.23-i08fe2b7/ROCKNIX-SYSTEM`) was replaced
by the installed image with four changes: `/usr/lib/systemd/systemd` is
`bird-init`, `systemctl`, `systemd-run` and `/usr/sbin/bird-init` link to
it, and `bird-dev` and the native `bird-scope` (built against the release's
own `run-content.sh` tuples) are added. Everything else is byte-identical.
Boot verifies only the FAT release, so the image no longer matches the
manifest's input digest. Under the one-build rule the systemd image was
removed from C on 2026-12-21 after about 30 clean boots; this image is C's
recovery build. Problems are fixed forward.

Measured on C, cold reboots from SSH (`bird-bench.py boot`), times from
kernel start:

| | systemd (n=6) | bird-init (n=3) |
| --- | ---: | ---: |
| Launcher usable (before PID 1) | 196 [195–198] | 197 [194–198] |
| Storage ready | 615 [609–620] | 611 [610–612] |
| Application contract | 2990 [2920–3020] | 2490 [2470–2540] |

Idle 90 s after boot, one sample each, alternated with the same card:
total PSS 54,518 vs 41,511 KiB, USS 38,936 vs 29,316 KiB, MemAvailable
1,882,356 vs 1,896,784 KiB, slab 25,020 vs 22,192 KiB.

The real boot found two more gaps, now fixed: the screen-off charging
service needs `/run/bird-screen-off-charge` (its unit's
`RuntimeDirectory=`), and `bird-bench.py` lists failed units with
`systemctl list-units --failed`. `bird-crashlog` shows as failed because
this older SYSTEM has no `/usr/bin/bird-crashlog`. udevd starts once at
boot for the USB host drivers' events and stops after 30 quiet seconds.
A game started over SSH the way the early menu hands one off
(request and action files, then the menu's exit) reached sound in 1.28 s
under bird-init and 1.30 s under systemd (n=2 each, polled every 20 ms).
A repeat launch through a supervisor restart took 0.29–0.32 s against
0.38–0.40 s, and RetroArch exited on TERM in 0.15–0.18 s on both.

The menu restarts with `systemctl --force reboot`. bird-init now treats
`--force` as systemd does: it answers, skips the ordered stop and goes
straight to the final stage. That stage sends TERM and CONT to everything,
waits up to 21 s for every process to exit (it was a fixed 200 ms, short
for a game still writing a save), then KILL, and 5 s more. Since
2026-12-24 on `main` the last process's end ends the wait
([POWER_OFF](POWER_OFF.md)). It unmounts, detaches the
loop devices it freed, and remounts what is left read-only; a refused
remount is written to `Bird/log/bird-init-shutdown.log` on that
filesystem. Request to last USB reply: 265 ms median (n=5) against 478 ms
under systemd (n=5, 412–587). The storage ext4 mounts without journal
recovery afterward. The data partition's exFAT reports "not properly
unmounted" at every boot under both managers, but that flag is sticky:
Linux keeps a dirty flag found at mount until `fsck.exfat` clears it, and
nothing on the card runs it. A clean shutdown cannot be read from that
message; clearing it needs the card in a reader. Shutdown itself leaves the
volume clean: in a guest with build 13's kernel source and the root image on
the exFAT volume, as on a card, the flag was off after a restart, a forced
restart and a power-off, and on after a power cut and a sysrq reset
([check-session-note-qemu.py](../tools/system/check-session-note-qemu.py),
2026-12-22, three runs).

Changes made on 2026-12-24, in build 20 and later:

- **A used app, port runtime or pack left the exFAT flag on.** Its package stayed
  mounted, so the partition could not go read-only. The packages are now unmounted
  first. In the emulator, with build 18's SYSTEM and one app (one run each), the flag
  was on before and is off now. The files were whole either way: 16 compared
  after the power-off code had finished, among them an unsynced save, a file replaced by a
  rename and a removal. With a card that records its writes, the old code left one write
  without a flush after it, a single sector. The files were the same without it. The new code leaves none, so
  no order of writing or cut after the power off can change anything.
- **A card that stops answering no longer holds up power off for ever.** What waits for the card
  runs in a process of its own, and PID 1 watches the card's own counters
  (`/sys/block/mmcblk*/stat`) once a second. It gives up when
  requests wait and none has finished for 30 s, counted from when they began to wait. While that card is being put away it also
  gives up when nothing is asked of it for 60 s and there is still no end. Then it asks the kernel to switch off, and if that doesn't return
  within 5 s it restarts through sysrq. A slow card keeps finishing requests and is
  waited for. `/run/bird/log/init` and the kernel's log say which rule ended the wait, but a power
  off loses both; the crash log can keep the kernel's over a restart. An ordinary power off waits
  for none of this. Each slot has its own clocks, and until the cards are put away
  only the first one's count: a game may still be saving to it. The first card is put away first and alone,
  without a `sync()`, which would wait for every card, so a stuck [second card](SECOND_CARD.md) costs no
  save. Only then the second one, if it is mounted. **The 30 s are a cautious guess.**
  [card-pause.py](../tools/system/card-pause.py) measures the longest pause of a card on a
  handheld, only by reading; its head says how.
- **The menu's supervisor starts again** 1 s after it ended for any reason but a stop or a power off, once `bird-scope recover` is
  done, and also starts when `rocknix-automount` failed. If it keeps crashing the pause doubles, up to 30 s; a
  minute without a crash resets it. If it hangs, nothing notices.
- **A one-off step that hangs** (`wait_ms`): what comes after it goes on once the limit is over. The step
  is left running, since a process stuck in a card read can't be killed. Set for the read-ahead (4 s),
  the last game's files and a user's own hardware rules (10 s each).
- **`systemctl restart` ends the old one first.** It used to start a second menu supervisor beside
  the first.

Random seed and audio start (C, 2026-12-21). The kernel's random pool
was ready only at 2.1 s (`crng init done`), under systemd too, since the
pinned SYSTEM has no seed service. PipeWire, WirePlumber and pipewire-pulse
each spun about 0.7 s of CPU in `getrandom()` until then, found by
sampling `/proc/PID/stack` at boot. bird-init now loads a per-card seed
(`/storage/.cache/random-seed`, 512 bytes) as systemd-random-seed does: a
child of PID 1 mixes it in, writes and syncs a fresh seed, and only then
credits the old one, so no seed is credited twice, unless a power cut in the first seconds undoes the
rename. The pool is ready at
0.96 s. With a kernel that fills the pool itself
([trng](KERNEL_SPECIALIZATION.md#random-numbers-before-pid-1), in the next build) the old seed is only mixed in and the fresh
one is written 10 s later, away from the start.
[check-seed-qemu.py](../tools/system/check-seed-qemu.py) runs both ways with the real bird-init (guest). PipeWire and pipewire-pulse now count as started when their
sockets exist, as systemd's socket units guaranteed: before, WirePlumber
connected about 70 ms after PipeWire's socket appeared and failed (exit 69,
boot volume 1.7 s later) when it lost, and the first `pactl` was refused.
Neither start waits in practice: each socket exists before its first
client starts. Bench, n=3 each: application contract 2530 to 1810 ms,
boot volume 2.45 to 1.93 s, the setup script 1.1 to 0.39 s, usable menu
unchanged at 197 ms.

After the seed, boot waits on the card, not the CPU: the SD card is busy
1.8 s of the first 2 s, and the boot scripts use about 60 ms of CPU
between them (process accounting). Two changes (C, 2026-12-21):
- bird-init mounts RetroArch's six overlays itself (`--overlays`),
  without starting util-linux `mount`: 142 to 55 ms. The contract barely
  moves (1830 to 1810 ms, n=3) because the later steps wait on the same
  card.
- Page-cache readahead on SYSTEM's loop device is off. squashfs reads and
  unpacks whole 128 KiB blocks itself, so readahead only queued blocks
  nobody asked for. A game's first launch after dropping caches reaches
  sound in 1.36 s instead of 1.49 s (n=3 each), the first after boot in
  1.22 s instead of 1.28 s; cold `retroarch --version` 0.50 against
  0.64 s; sequential reads unchanged; the contract unchanged.

- SYSTEM's files read before the contract (about 12 MB of reads, 221
  files) are placed together in the image (`tools/system/system-boot-order.txt`):
  contract 1740 against about 1820 ms, boot volume 1.86 against 1.95 s (n=3).

Not yet checked on the install: a game chosen with the buttons, USB and Bluetooth hotplug, the power button and the lid.

## Every job systemd ran, and its replacement

Taken from the active units on C. "First consumer" is who would notice if
the job were missing.

| Job | First consumer | Replacement | When |
| --- | --- | --- | --- |
| `tmp.mount`, `var.mount`, `bird-mounts.service` (six RetroArch overlays) | RetroArch, everything writing `/tmp` and `/var` | Fixed mount table in PID 1, one pass | Before any service |
| `systemd-tmpfiles-setup{,-dev}`, `kmod-static-nodes` | Services expecting `/run` dirs and static nodes | Directory list generated at build time from the tmpfiles.d inputs | Before any service |
| `systemd-sysctl` | Kernel tuning | Fixed sysctl writes generated at build time | Before any service |
| `systemd-modules-load` | Nothing at boot on C (no modules-load.d entry loads) | Dropped. Modules come from the device table | — |
| `systemd-vconsole-setup` | tty font for the diagnostic console | Dropped unless a console user is found. Check accessibility first | — |
| `systemd-journald` (+ two sockets, `/dev/log`) | Service stdout and stderr, `syslog()` callers | Each service's output goes to a bounded ring in `/run/bird/log`. `/dev/log` datagram socket kept for `syslog()` callers. Kernel messages already survive a restart through the [crash log](CRASH_LOG.md); service rings stay in RAM | Before any service |
| `systemd-udevd`, `systemd-udev-trigger`, `bird-coldplug{,-idle}` | wlroots/libinput, SDL, PipeWire, the mount helper, USB host drivers | See [device events](#device-events) | Boot set before services, rest when idle |
| `bird-crashlog` | Whoever investigates an unexpected restart | Same program after `bird-coldplug`, nice 19. Under the device table, load `ramoops` when idle before it ([crash log](CRASH_LOG.md)) | When idle |
| `bird-parts` | The last game's read-ahead | New, only in a build split into [parts](CHOICES.md#every-emulator-is-a-choice): mounts the last game's part, beside the read-ahead | After apps ready |
| `bird-ahead` | A game that may be chosen next | New, **off** unless the setting Read ahead is on: then `bird-last-game` at the start, or the menu when it is turned on, makes `/run/bird/ahead-on`, so PID 1 never looks at the card for it. The menu asks for it by a `restart` when somebody rests on a console: it mounts that emulator's part and reads its files at idle priority, until the menu leaves ([how](APPS_READY_PATH.md#an-emulator-before-its-game-is-chosen)) | On demand, after `bird-last-game` |
| `bird-second-card` | The menu's list, when a card with games is in the second slot | New. A shell that looks once after `bird-coldplug` and `bird-last-game`, then again when `bird-dev watch` hears of a card. PID 1 detaches the card before the last unmounts ([second card](SECOND_CARD.md)) | When idle |
| `systemd-machine-id-commit`, `machine-id.service` | D-Bus, PipeWire | PID 1 commits the per-card ID once, same rule as today | First boot only |
| `userconfig.service` | Profiles | Same script, first boot only | First boot only |
| `dbus.socket`, `dbus.service` | WirePlumber's device reservation and Bluetooth monitor, bluetoothd, NetworkManager, iwd | Started on demand when Bluetooth or Wi-Fi is switched on. Verify WirePlumber with no bus first | Off the boot path |
| `seatd` | bird-kiosk (wlroots) | Same daemon, same flags | With the menu supervisor |
| `essway.service` (`supervisor.sh`) | The menu, games | Same program, started as soon as storage is mounted. `bird-scope recover` on its exit | After storage |
| `input.service`, `powerstate.service`, `bird-screen-off-charge` | Controls, battery, charging | Same programs and restart rules | After storage |
| `pipewire` (once also `bird-codec`, `pipewire-pulse` and `wireplumber`; [now one process](AUDIO_SESSION.md)) | Audio | Same programs. Sockets created by PID 1 and passed in (`LISTEN_FDS`), so audio clients can connect before the daemons are ready | After the codec job |
| `rocknix-autostart` (once also `bird-prepare-profiles`) | Application contract | `bird-ready start`, in a private mount namespace. It runs the original scripts when anything differs (costs). On `main` it no longer waits for RetroArch's six views. A RetroArch launch does, up to 30 s (`wait_views()` in `bird-run.h`) | After storage and powerstate |
| `bird-usb-sshd`, `bird-usb-dhcp` | Developer access, recovery | Same daemons and arguments, started by the USB link helper. Must come up even when storage or the menu fail | Independent of everything else |
| Systemd scopes for games (`bird-scope.c` over sd-bus) | Crash cleanup, return to the menu | `bird-scope` creates and kills a cgroup2 directory itself (`cgroup.kill`). No IPC with PID 1. Removes the manager round trips at each launch and exit (current costs) | Per launch |
| `systemctl poweroff/reboot`, shutdown ordering | Saves, checkpoints | Fixed order: stop the game scope and wait for its save hold, stop the menu, stop services in reverse order, sync, unmount writable mounts, `reboot(2)` | Shutdown |
| `systemd-tmpfiles-clean.timer` | Nothing: `/tmp` and `/var` are RAM | Dropped | — |
| `systemd-logind` | Nothing running. seatd owns the seat | Dropped | — |
| `systemd-resolved`, `systemd-timesyncd`, `systemd-rfkill` | Wi-Fi users | Replace with small on-demand equivalents when the network is switched on. Out of scope for the first milestone; keep them under a compatibility path until then | With Wi-Fi |

Every script that calls `systemctl` or `udevadm` needs a new call. `git grep`
finds them in `supervisor.sh`, `run-content.sh`, `bird-network.sh`,
`bird-usb-link.sh`, `bird-emergency-recover.sh`, `bird-fixed-control-exit.sh`,
the screen-off charger and the bench and trial tools. PID 1 accepts a small
fixed command set on a root-only datagram socket, `/run/bird/init.sock`
(`start`, `stop`, `restart`, `state NAME`, `poweroff`, `reboot`). The same
binary run as `systemctl` accepts only the verbs those scripts use (`start`,
`stop`, `restart`, `is-active`, `poweroff`, `reboot`, `--no-block`,
`--quiet`) and fails anything else loudly, so scripts can move one at a time.
Unit names keep their systemd spelling without `.service`.

User units and drop-ins in `/storage/.config/system.d` are local overrides
that bird-init cannot honor. While systemd remains in SYSTEM, `/init`
should choose systemd when that directory holds anything, and bird-init
otherwise. Removing systemd needs a replacement for that override path or a
decision that it is unsupported.

## Device events

udev does three jobs here:

1. Replays about 830 boot devices so drivers and consumers see them. The
   menu, a game, audio and the battery need about twenty.
2. Loads modules by modalias. On C that is 20 modules: USB host
   controllers, the crypto engine, Wi-Fi and Bluetooth.
3. Publishes properties (`ID_INPUT_JOYSTICK`, `ID_INPUT_KEY`,
   `LIBINPUT_DEVICE_GROUP`, seat tags) in `/run/udev/data` and re-broadcasts
   events to libudev monitors. wlroots/libinput and SDL depend on this for
   the built-in pad and for hotplugged controllers.

Replacement, first step (built and timed in the C trial, and part of every build since):
[bird-dev.c](../tools/system/bird-dev.c).

- **Boot set from a recorded table.** The built-in pad, keys, lid, codec
  switch, panel, GPU and sound card are fixed RG34XX-SP facts. Their 21
  records ([dev-table.txt](../tools/system/dev-table.txt), recorded on C
  from a full udevd boot, compiled in by
  [generate-dev-table.py](../tools/system/generate-dev-table.py)) are
  written by `bird-dev restore` with their tags and `/dev` links. Each is
  checked first: the `/sys/dev/char` link must name the recorded device
  path and the node must have the recorded number. If any record no
  longer matches, nothing is written and udevd runs the old boot trigger.
  On C this takes 5 to 7 ms where the trigger took 190 to 220 ms.
- **udevd later.** udevd is an on-demand service. `bird-coldplug` starts
  it (`bird-dev udevd` waits for its control socket) after the menu or a
  queued game, then triggers the kinds of device that load a module or
  whose record is read later (costs).
- **udevd only around events.** `bird-dev watch` stays on kernel uevents. Since build 20 the
  USB host drivers load once applications are ready (`bird-dev hosts`), before that with the
  watcher. The USB cable's port needs none, its driver is in the kernel. With udevd
  stopped, an `add` starts it and triggers that device and its children; a
  `change` does so for a device with a record; a `remove` deletes the
  record, its tags and links as udevd would. A USB device present at boot
  starts udevd for the USB hosts. udevd stops after 30 s without events
  (battery reports do not count) when its queue is empty and no USB device
  or input device outside the table is present, so a pad's removal is
  still announced to libinput and SDL. In the C trial the menu idled with
  22288 KiB PSS [22188–22328] instead of 27599 [27443–27605], n=3
  alternated, sampled 50 s after PID 1; `bird-dev` itself is 676 KiB as a
  static binary.
- **Reports from before udevd listens** (2026-12-26). udevd needs 0.1 to 0.5 s from its start to its first answer, and hears nothing that
  comes before. The watcher took every report but the first for heard. So a second device in that time, such as a second Bluetooth pad, had
  no record, or got it with the coldplug a second later. Now the watcher keeps what its own socket holds when udevd answers, and tells udevd of all of
  them in one replay. In the emulator with the real udevd, three devices added at once, three times: 2 of 9 records before, 9 of 9 now.
- **The Wi-Fi chip waits for the coldplug.** It answers 0.2 s after its slot gets power. While a start took longer than that, the watcher
  was not there yet. Now it is, and the report started udevd and read Wi-Fi's drivers from the card in the 0.3 s after the menu, in the way of a game
  opened at once. Before udevd's first run the watcher passes the chip's report over, because the coldplug asks for it by name. A radio that
  comes back later is loaded as before.

Hotplug can be checked without hands with a virtual pad from
`/dev/uinput` (no input is sent). On the C install a pad added while udevd
was stopped got its record only after 10.2 s: the control socket file
outlives a stopped udevd, so `bird-dev` pinged the new one before it
listened, the ping failed and the add was never triggered. `bird-dev` now
repeats a 1 s ping until udevd answers; the same pad gets its record
80 ms after it appears (n=2, 82 ms), against 10 to 25 ms when udevd is
already running. `test-bird-dev.py` keeps a stale socket and a listener
that starts late.

Later, to take udevd out of SYSTEM:

- **Generic path for hotplug.** Netlink uevents for hotplugged USB and
  Bluetooth devices get the same property rules (input capability
  classification as udev's `input_id`, and the few accessory hwdb entries
  we actually need) and are re-broadcast on the libudev group so libinput
  and SDL see them. Unknown devices are still published, never dropped.
- **Modules from a table.** `modules.alias` is resolved at build time into
  a fixed modalias table limited to buses this board has. Radios load when
  switched on, not at boot.
- **No full hwdb.** The build already leaves out the vendor-name lists
  ([image size](../tools/system/README.md#image-size)), 12.3 to 0.24 MB.
  What is left is replaced by the entries the generic path uses, generated
  at build time. Keep the input and joystick
  data accessories need.

A libudev-compatible drop-in (such as libudev-zero) is the alternative.
It avoids writing `/run/udev/data` but derives properties on every lookup
inside each client. Compare both on C before choosing.

## Buttons after a flat clock battery

`input_scan_time=1` in [`console.sh`](../tools/system/console.sh), **off, on no handheld**. SDL without libudev looks for controllers only when the
change time of `/dev/input` is not 0, in whole seconds. Our buttons appear in the first second, so a clock that starts at 1970 leaves it at 0:
seen with our kernel (G). SDL 2.30 on a host then never opens the folder, and does with any other time (host, system calls recorded).

- **Who it hits:** a port that brings its own SDL without libudev, only after the clock lost its time and until a controller is plugged in.
  SYSTEM's SDL and RetroArch use libudev. No such port has been seen failing.
- **What it does:** bird-init sets that time to second 1. One system call, no speed gained.
- **Proof so far:** `test-input-scan-time.py` (host). Owed on A: the time of `/dev/input` after a start with the clock at 1970, before and after,
  and buttons in one such port.

The idea comes from [BaseOS](https://github.com/pvaibhav/BaseOS) by Prashant Vaibhav (MIT, `rootfs/src/baseos-init.c`). The code is ours.

## Kernel and early archive inputs

This is what piece 2 (the specialized kernel) and the BIRD size decision
need from this work. Status: **confirmed for everything the C trials ran**
(boot, a queued game, scopes, freeze, shutdown, `bird-dev` with udevd on
demand, D-Bus on demand) on the installed 7.0.11 kernel. The guest checks
in [KERNEL_SPECIALIZATION](KERNEL_SPECIALIZATION.md#guest-checks-for-the-isolated-trim-options)
reached bird-init, its socket, `cgroup.kill` and poweroff with each trim
below. Bluetooth, Wi-Fi and USB hotplug under bird-init are not confirmed
yet.

The early archive needs nothing new. The early menu still runs before PID 1,
and `/init` still ends by switching to SYSTEM's PID 1 (`/sbin/bird-init`
instead of `/usr/lib/systemd/systemd`).

The kernel must keep:

- `DEVTMPFS` and `DEVTMPFS_MOUNT`, so nodes exist without a daemon.
- cgroup2 with `cgroup.kill` (5.14+) for game scopes and service cleanup.
- Mount namespaces, for the two services that use private mounts.
- `FW_LOADER` direct loading for the rtw88 and rtl_bt firmware, with no
  user-mode helper.
- Netlink uevents (`NET`, `UNIX`), signalfd, timerfd, epoll, pidfd.
  `bird-dev` listens on the kernel uevent group and needs no
  `UEVENT_HELPER`.
- Overlayfs and tmpfs, for the RetroArch views and `/run`, `/tmp`, `/var`.

It may lose (no consumer under bird-init; sizes in
[KERNEL_SPECIALIZATION](KERNEL_SPECIALIZATION.md), 67,584 bytes of Image
for all of them together):

- `AUTOFS_FS`, `FHANDLE` and BPF cgroup device filtering (`CGROUP_BPF`)
  that only systemd used.
- `AUDIT` (already off).
- seccomp, only if no remaining service declares a syscall filter. The
  PipeWire units do today; their sandbox options move into PID 1's
  service table or are dropped with a security review.
- `UEVENT_HELPER` (already off).

Module choices for piece 2: the USB host controllers (`ehci`/`ohci`
platform) and `sun8i_ce` load at every boot today. Built in, they skip a
module load each; as modules loaded when idle, they keep the kernel image
smaller. The radios (`rtw88_*`, `mac80211`, `cfg80211`, `bluetooth`,
`hci_uart`, `btrtl`) stay modules loaded on demand. Decide with the trial
timings.

## Milestones

Builds and guest runs go to the cloud build VM once it exists. Only the C
trials need the Mac.

1. **PID 1 in the guest.** Status: [bird-init.c](../tools/system/bird-init.c)
   and its [table](../tools/system/bird-init.h) exist, 76 KB dynamic on
   AArch64. `test-bird-init.py` checks ordering, requirements, conditions,
   restarts, on-demand starts, the socket, the `systemctl` verbs and an
   ordered stop with a kill deadline, outside PID 1 in a Linux container.
   Ran as PID 1 in the C trial above, and in the 2048 MiB handoff guest
   (below), and as the installed PID 1 of C's test SYSTEM since
   2026-12-21 ([test build](#installed-test-build-on-c)). `bird-init` mounts, creates the runtime tree,
   applies sysctls, runs the service table with restart rules, reaps,
   logs and shuts down in order. Passes `build.sh boot-test` and the 2048 MiB
   handoff fixture with systemd removed from SYSTEM.
2. **Device events.** Status: `bird-dev` restores the recorded boot set
   and runs udevd only around device events (timed above,
   `test-bird-dev.py`). Still to do: the generic path, so udevd and hwdb
   leave SYSTEM, and USB and Bluetooth hotplug on the device. Guest checks compare the
   published records with udev's for the same devices.
3. **Scopes, D-Bus on demand, scripts moved.** Status: `bird-scope` and
   `bird-run.h` pick a native backend when `/run/bird/init.sock` exists. A
   scope is then `/sys/fs/cgroup/system.slice/NAME`, the same path systemd
   uses, so the freezer, standby lease, session record and trial probes are
   unchanged. Its invocation ID is the directory's inode (unique per boot),
   so a reused name never matches an old record. Kill uses `cgroup.kill`;
   an emptied directory is collected on the next look. Audio and autostart
   jobs go over the bird-init socket. The same binary, called as
   `systemd-run`, covers the console's other callers: the USB link, the
   kiosk compositor for native ports and the content cleanup guard. A
   service request becomes a transient service in a pool of 16 slots
   (`--unit`, `--setenv`, `Restart=on-failure`, `RestartSec=`, `--no-block`);
   `--scope` makes the cgroup at the systemd path and moves the caller in.
   Other properties, `--wait` and `--pipe` are refused. As `systemctl`, it also
   answers the cleanup paths in `run-content.sh` and
   `bird-fixed-control-exit.sh`: `show` (Id, LoadState, ActiveState,
   SubState, InvocationID; a scope's invocation is its directory inode, as
   in `bird-scope`), `kill --kill-whom=all --signal=` and `list-units` for a
   table service, a transient service or a scope. Checked in
   `test-bird-init.py`, by hand in the C trial and in the handoff guest.
   **Handoff guest.** `check-system.py GUEST --handoff --multilib --bird-init
   DIR` boots a composed guest (`trial.sh compose`) through the verified FAT,
   mount-storage and post-flash into the source SYSTEM, with `bird-init`
   bound over systemd, `systemctl` and `systemd-run`. Build both binaries
   static with `-DBIRD_INIT_CHECK='"/run/bird/check-bird"'
   -DBIRD_DEV='"/run/bird/bird-dev"'`. The check runs as a table service
   and requires: the boot services, nothing on the bus before a request,
   PipeWire and seatd sockets, the application contract, the USB link up
   through `systemd-run` with SSH, SFTP and an sshd restart, a scope at the
   systemd path, the network stack started and stopped by
   `bird-network.sh`, and the Bluetooth agent with the pairing folder bound.
   It powers off through `systemctl poweroff`. On a failure the guest memory
   dump also shows `bird-init`'s own log. Passed 4 of 4 with the rc4
   multilib SYSTEM on 2026-12-21. Gaps it found and that are now fixed:
   no `/dev/fd` and std links (process substitution failed), no `/dev/pts`
   or `/dev/shm`, loopback down (local TCP timed out), the resolved and
   timesyncd folders owned by root, Bluetooth's state folder not bound to
   `/storage/.cache/bluetooth` (pairings would be lost), and `systemctl start`
   returning before a daemon was ready. A SIMPLE service can now name a
   `ready_bus`; it reports `starting` until `dbus-send` finds the name on
   the bus (polled every 20 ms, 10 s limit), as systemd's `Type=dbus`.
   An on-demand service can name a counter of the kernel's in `counts`: it starts once, when that
   file no longer says 0. bird-init sleeps on the file (`EPOLLPRI`), nobody looks again.
   PipeWire's Pulse socket is at `/run/0-runtime-dir/pulse/native`, where
   its clients look; systemd's socket unit also made `/run/pulse/native`.
   In this emulated guest iwd sometimes waits in the kernel's
   `crypto_larval_wait` for several seconds; the check allows 70 s.

4. **C trial.** `trial.sh` with `bird-init` as PID 1, alternated against the
   systemd SYSTEM, n=5: application contract, queued game PCM and second
   flip, idle PSS after six seconds, wakeups per idle minute, SYSTEM bytes.
   Then hotplug a USB pad and a Bluetooth pad, the lid and the jack.
   Status 2026-12-21: the isolated trial and the installed test build pass
   boot, services, USB SSH, a game launched by the menu's handoff files,
   game exit and restart, faster than systemd on each
   ([test build](#installed-test-build-on-c)). Left for the owner, on the device:
   a game chosen with the buttons, USB and Bluetooth pads, the power
   button, the lid and the jack.
5. **Integrated build** only after the C trial passes with no regression.
   Done 2026-12-21 at the owner's direction (one build): every `system*` stage
   builds bird-init (63 KB, dynamic) as `/usr/lib/systemd/systemd` with the
   `systemctl`, `systemd-run` and `/usr/sbin/bird-init` links, and
   `bird-dev`, into the SYSTEM. There is no systemd variant. The hotplug
   checks on C remain open and are fixed forward.
   **Release guest.** `build.sh system*-test` (`check-system.py`) now boots
   the stage's SYSTEM with bird-init as PID 1: the test binds a copy built
   with `-DBIRD_INIT_CHECK='"/flash/bird/check"'` (one more table row) over
   the image's and masks the VM's missing hardware in `/run/bird/mask`.
   Defaults, overrides and a fresh seed pass with the multilib SYSTEM
   (2026-12-21). Gaps the port found, now fixed: no `/dev/net/tun` (bird-init
   now makes the kmod static nodes from `modules.devname`, as systemd did),
   a `start` that arrived while the service was stopping was dropped (now
   queued), `systemctl stop` returned before the service ended (now waits,
   as systemd's job does; `--no-block` callers are unchanged), user rules
   in `/storage/.config/hwdb.d` were never compiled (`bird-hwdb` oneshot,
   before coldplug, only when a rule file is nonempty), and `bird-scope`'s
   native backend reported a live invocation under the wrong name as gone
   (now unknown, as systemd). The scope and runner checks hold a service
   start through a wrapper instead of a unit override, and skip the bus
   loss cases the native backend cannot have.
   Then the [kernel fragment](KERNEL_SPECIALIZATION.md#one-bird-init-kernel-config-tasks-17-and-21).
   It is not trialled on C alone: KERNEL is in the release's verified
   manifest, so a swap edits the trust record and needs matching modules
   in SYSTEM, for a small gain. Fold it into the next kernel change worth
   a device trial.

## Open questions

- Answered by `check-systemd-users.py` on the console-multilib SYSTEM of
  v6.23-i08fe2b7 (2026-12-21):
  - `sd_notify` outside systemd's own daemons: `dbus-daemon`, `udevadm`,
    `pulseaudio`. bird-init sets no `NOTIFY_SOCKET` (libsystemd then makes
    `sd_notify` a no-op), checks dbus by its bus name, runs udevd only
    around events under `bird-dev`, and never starts PulseAudio. systemd-resolved, timesyncd and
    rfkill also notify; bird-init uses `ready_bus` for the first two.
  - Journal writers: NetworkManager (`sd_journal_send`), PipeWire's
    `libspa-journal` and `libpulsecommon`. Under bird-init stdout and stderr
    go to `/run/bird/log/NAME` and there is no journal socket; PipeWire's
    log on C shows its messages arrive there. NetworkManager's fallback is
    not yet checked. No service on the C install needed journal metadata.
  - `syslog()`: 81 files, mostly drivers and libraries never loaded here.
    The running ones are `sshd` and `sftp-server`, `bluetoothd`,
    NetworkManager and `nm-dispatcher`, `alsactl`, `rfkill`, busybox and
    `libdbus`. With no `/dev/log` their messages are dropped; none depends on
    a reader. Starting busybox `syslogd` on demand would recover them.
  - `/run/systemd` readers that run here: `dbus-daemon` (seat checks via
    libsystemd), NetworkManager, `udevadm`, `libpipewire`, `libudev`,
    `libglib`, `mount` and `findmnt` (`/run/systemd/...` markers for
    automount), the NSS modules and `libell` (iwd). The C install runs all
    of them with only the folders bird-init creates. One of those is
    `/run/systemd/system`, so libsystemd's `sd_booted()` returns true;
    nothing on the C install misbehaved for it, but it is checked, not
    reviewed per caller.
  - 25 binaries linked `libsystemd.so.0`. In the build after 25 those of a
    game's start and of its sound (`bird-scope`, `libdbus`, `libseat`, Pulse's
    client library) no longer do. `bluetoothd` and NetworkManager still do, so
    the library stays in SYSTEM. Nothing needs PID 1 to be systemd.
- Which accessory hwdb entries do SDL and libinput actually consult for
  USB and Bluetooth pads?
