# Development workflow

Every card gets the independent build.
A, B and C all run it, with [bird-init](docs/SUPERVISOR.md) as PID 1. Read the
device lab guide, which is private, and select the matching wrapper before SSH. USB supports diagnostics and personal file
checks. The boot and data filesystems need offline recovery. C is a normal test
unit. Deep sleep needs the owner's own OK on every unit, and no unit is used for
electrical experiments. The stock ROCKNIX release tooling was
retired on 2026-12-20; its last source is commit `fc41e3c`.

### Independent development inputs

Use [the source stages](tools/system/README.md) with the paired AArch64
and ARM32 work volumes. Neither legacy kernel image is required. Keep
the pinned [loader inputs](kernel/uboot-fast/jump/build.sh), including
the H700 U-Boot source, compiler, container and one-copy control.
The shared early builder uses the independent template, BusyBox and
joypad source in source-overlay mode.

Keep one validated private build for use and recovery. All units share its
SYSTEM. Preserve each card's own provisioning segments, identity and data
separately. Verify both reconstructions before retiring a superseded build.

### FAT writer requirement

macOS's FAT drivers can write duplicate 8.3 short names. The device's
checker then renames a file and release verification fails. Never let macOS
write BIRD. After a card has been written in a Mac reader anyway, unmount
BIRD and run `sudo python3 firmware/check-fat-names.py` on its partition
device. It only reads. Do not boot a card that reports `DUP`. Keep atomic
publication and all manifest verification. Never just rename a recovered
file back.

## Over USB

`./bird-usb.sh` works on the plugged-in device. It needs one canonical release
that contains it, and then one `./bird-usb.sh setup` with the card mounted. Setup
makes an SSH key kept only on this Mac and puts its public half at
`Bird/dev/authorized_keys` on `BIRD-DATA`. Without that file the device starts no
USB network and no SSH. `setup --remove` deletes it.

- `doctor` reports which birdOS USB gadget the Mac sees, both card mounts,
  and the SSH failure if the network link is unreachable. It distinguishes
  a missing Mac USB address from a nonresponding device. Start here if
  `status` shows no connection, especially when only `BIRD-DATA` mounted.
- `ssh [command]` and `reboot` use the running device at `10.55.0.1`.
  SSH and log copies use the Mac's USB address `10.55.0.2`.
- `snapshot` prints the boot ID, release, readiness markers, live battery
  readings, limiter state, saved charge settings, failed units, failed Bird
  autostart steps, runtime file binds, and launcher and USB logs in one
  read-only SSH request. The coordinator continues past individual failures,
  so an empty list of failed services can miss setup or audio errors.
  Use `logs [DEST]` to copy the persistent log directory.
- `./bird-usb.sh portmaster` summarizes the latest direct PortMaster launch
  in one read-only SSH request. It prefers the newest start tick this boot
  (`start_cs` is uptime in centiseconds). If none exists, `session=previous`
  uses file times to choose an earlier boot. The report shows compositor
  readiness, preparation, network and wrapper status. Network status 69 with
  `network_stop=ok` and `launch=offline` means Wi-Fi was released before the
  offline launch. An unbound RTL8821CS gets one retry only at direct launch.
  The app can still open offline if that retry leaves the device unbound
  and teardown verifies there is no registered Wi-Fi radio. Select+Start
  can produce `termination=sigterm` and status 143. Neither that exit nor
  a zero wrapper status can confirm that the UI worked. Check
  `provider_error` for exceptions captured during this launch. Raw logs,
  network profiles and unrelated provider history stay on the device.
- `try FILE...`: run edited `stock-root` scripts now, until the next reboot. The
  installed release does not change.
- `card`: reboot with a solid blue screen and the whole card on the Mac.
- `eject`: hand the card back. The device checks BIRD for duplicate short names
  itself, so no password is needed. If it finds one it turns red and returns the
  card to the Mac instead of booting. Otherwise the device restarts. Always eject before pulling
  the cable; a pulled cable powers the device off 15 seconds later.

If the installed release does not boot, hold L2 and R2 **before power-on**
and keep holding them until the blue screen. Normal TF1 boots sample the
chord during the FAT check. A later press can miss that sample. A held
chord must still be confirmed after the mount. Missing input, probe errors
and an explicit card request all run the original post-mount check. This
runs before any release file is used and needs a working kernel and
`bird-initramfs`. Otherwise remove the card.

### Buttons and screen from the Mac

`tools/system/unit-ui.py press DDDDA` presses buttons on the selected unit and
`unit-ui.py shot FILE.png` reads its screen, for checking menus without anyone
at the console. The menu remembers its selection, so take a shot before
counting presses. It does not test the switches or how the panel is mounted.
`tools/system/unit-game.py gambatte FILE -n 5` starts and leaves a game as the
menu does and times both. `tools/system/unit-restart.py N` times restarts,
including the shutdown, reset and loader that `bird-bench.py` can't see.

### Waking the screen

The menu dims after a minute. `bird-dim wake` over SSH lights a dimmed or
sleeping unit without a button. `bird-dim off` keeps it lit during longer
work; put back `bird-dim on` afterward. See
[menu dimming](docs/IDLE_POWER.md#menu-dimming).

### Screen-off charging

Ordinary supervised SSH and interactive tests may proceed at **20% or
above** with stable external power. Verify the enrolled device and card,
USB online and present, healthy supplies, plausible live voltages, normal
temperatures and the active 70% development policy before wake. Repeat
the check and monitor the trend during work. Reclose after the test and
verify the protected timer, blank panel, CPU0 and input grabs. Stop work
on lost power or declining safety margin. Keep stricter requirements for
firmware, writes, recovery and interruption-sensitive operations. The
lab threshold does not change the settings range or hardware protections.

On this kernel the battery current ADC has an unknown offset. Keep the raw
reading for diagnostics only. Compare capacity and voltage across time in
the same power state. A `Charging` label can accompany falling capacity.
In particular, inspect the USB input limit after a reboot or limiter restart.
The board tree disables the cell thermistor. SoC temperatures and a
`Good` supply report do not measure cell temperature. Check peripheral
mode and the USB0 regulator state separately from input. Do not toggle
host power to diagnose charging. See [USB host power](tools/system/README.md#usb-host-power).

On C, 22 one-point drops over 35,088 seconds all showed `Charging`.
The input limit was 100 mA at inspection. A powered data connection is
not itself permission to raise it. The USB 2.0 link declares 500 mA
before binding. The limiter can recover an initial 100 mA setting only
after observing that configured link, good supply health and 4.75–5.25 V
twice at least ten seconds apart. It forgets the observations on
disconnect and on every new USB supply event, so a quick replug is checked
again. It respects reductions made more than ten seconds after the event. Check the other direction
too. C restarted with a 2 A input limit while the host saw a 2 mA
descriptor. A limit does not measure actual draw. The limiter bounds
live and saved input to 500 mA for the configured 500 mA birdlink,
including changes after startup. It keeps standalone charger budgets
separate and defers restoration on suspended or uncertain links. A
charger label such as DCP, the board ceiling or a host controller's
rating cannot substitute for host configuration. Older links with the
2 mA default need the link change as well as the service update. Do
not interrupt an active SSH session to reconfigure a gadget.

C/C, one boot, verified 500 mA at both ends and a saved 70% cap. The
gauge rose 45 → 47% in 31 minutes of closed-lid fake suspend, 47 → 49%
in 22 minutes with the menu awake and 51 → 54% in 22 minutes of GB
playback from RAM. In the latter interval, 88 samples 15 seconds apart
spanned 3937 → 3983 mV and 5.064–5.072 V on USB. The same boot reached
70% after about 162 minutes of mixed work and the limiter paused
charging there. The stock image needed a supervised, volatile adjustment
to both the link and the PMIC. Verify them after every reboot. These are trends for
three specific loads. They do not calibrate current or bound heavier
workloads. Never force a discharge to exercise the restart threshold.

The source kernel [checks the input ceiling](tools/system/README.md#battery-and-usb-current)
after detection and publishes gauge changes. Keep the battery charge
target, USB input limit and measured net energy separate in reports.
At a 70% cutoff a falling gauge holds at 69% and permits charging
again at 68% when healthy. Check the retained interval timer on older
kernels before trusting a long screen-off session. On the independent
kernel, read `battery/charge_faults` alongside both health fields.
Leave [fault recovery](tools/system/README.md#fault-ownership) to the
driver and the active worker. Do not clear bits by hand or induce faults.
The installed reference driver can consume evidence on a health read.
An isolated 68% restart is still separate from a natural gauge crossing.

The opt-in screen-off mode reuses the RG34XX-SP Power button and lid controls.
With the charge limiter running on the handheld, install the device-local suspend
policy and reboot once.

```sh
./bird-usb.sh setup-screen-off-charge
./bird-usb.sh reboot
```

While USB power is connected, tap Power or close the lid to blank the panel
and let the limiter run. Tap Power again with the lid open, or open a closed
lid, to restore the menu. The normal fake-suspend timeout waits while USB
power and the limiter are both active, then returns to the usual timeout
handling after USB power is removed. Quit → Shutdown still requests hardware
power-off, where the PMIC manages charging independently
([the limit while off](tools/system/README.md#the-limit-while-switched-off)).

Setup generates the policy from the pinned ROCKNIX suspend helper. A
low-priority service activates it under `/run` after normal boot and control
startup. When a closed lid dispatches before activation, bird-suspend.sh
can use a private RAM copy of the enabled policy for that session. Both
the stock and generated scripts must match their pinned hashes. Otherwise
the stock timeout applies. To remove the device-local
override for the next boot, disable
`bird-screen-off-charge.service` and reboot. The charge limiter remains
available in normal operation.

Independent systems select `bird-standby` for a verified provider. The
sleeping worker holds its own input descriptors and timer. Check the
live backlight, CPU mask, mute, input ownership and charge guard. The
three `evtest` processes and shell delay flag are specific to the
reference provider. Do not weaken the reference lab checks when
testing a native worker in isolation. Observe an actual wake and
restore the original timer before leaving a reference device closed.
C's one unexplained restart no longer limits what is tested on it.
Use virtual inputs and mocked hotplug
for recovery. Check PLL ordering separately from clock gating, the
USB PHY, PSCI, TF2 power and wake sources before any physical trial.

On reference images install or upgrade the device-local battery service
with `./bird-usb.sh setup-battery-settings`. On independent systems
`powerstate.service` owns the same settings unless a local charge-limit
unit already exists, including a mask. Check `limiter_unit` in the
snapshot. The installer leaves an active native owner alone.
**Settings > Power & sleep** adjusts the charge
limit in 5% steps and can inhibit charging whenever USB power is connected.
Switching USB passthrough off resumes the saved limit. A 100% limit leaves
charging under the normal hardware policy. Battery assist is automatic in
the PMIC. Settings live in the existing Bird state directory and the service
applies edits after the launcher publishes the new settings record.

The original charger cutoff left USB powering the whole system even above
the limit. With passthrough off the service now reduces USB input above the
limit to the [AXP717 minimum of 100 mA](https://github.com/torvalds/linux/blob/master/drivers/power/supply/axp20x_usb_power.c).
The battery supplies the remaining load. USB data stays connected. At very
low loads, including with the screen off, USB may still cover the full load.
With a 70% limit, normal input returns at 70% and charging resumes at 68%
or below. Enabling passthrough restores normal USB input with charging paused.
The service saves the observed current limit for this attachment only.
Restoring it goes through the driver's board limit.

Check `./bird-usb.sh snapshot` for `battery/status`, `battery/capacity`,
`limiter=active ready=yes` and `saved_limit=70 passthrough=0`. Above 70%
expect `axp20x-usb/input_current_limit=100000` (µA). Use the live status
to distinguish discharge from standby. The launcher log groups both as
`not-charging`. If the status still says `Charging` above the limit or the
input restriction is missing after the next 10-second check, inspect
the service named by the snapshot. There is no journal. Each service logs to
`/run/bird/log/NAME`, for example
`./bird-usb.sh ssh 'cat /run/bird/log/powerstate'`.

### Boot and memory measurements

The [A53 tuning guide](tools/a53/README.md) covers the optional final-code
report and the separate B/B search. Set `BIRD_A53_ANALYZE=0` when invoking
the local binary or headroom builder to skip analysis. The report changes
no linked bytes. Use `python3 -B tools/a53/tune.py profile --boots FILE` to
rank warm boot intervals offline. Add `--after FILE` only for matched runs.
The hardware commands never authorize installation.

With the menu running and USB SSH reachable, collect the current boot and a
settled menu-idle memory sample. Use a fresh output directory for each release
or test condition.

```sh
./bird-bench.py boot-sample --out kernel/work/bench/baseline
./bird-bench.py mem --label menu-idle --out kernel/work/bench/baseline
```

For application residency append labeled `mem` snapshots to the same
directory on one boot. Bracket each activity with `menu-idle` after the
foreground scope has closed. Use the [offline memory report](tools/a53/README.md#memory-across-applications).
Keep collection separate from timed runs.

For a warm reboot series, use a separate directory for the series and compare
it with another series gathered under the same conditions.

```sh
./bird-bench.py boot -n 20 --out kernel/work/bench/baseline-warm
./bird-bench.py report kernel/work/bench/baseline-warm/boot.jsonl
```

For B with Card B, check the conditions in `kernel/uboot-fast/boot-baseline.json`
first. Selecting `bb-warm` confirms them manually. Use `./bird-bench.py boot -n 20
--compare bb-warm` to include the ARM clock proxy, or `./bird-bench.py report
--compare bb-warm FILE...` to pool existing clocked captures of one build.
Timing flags are advisory and leave the exit status unchanged. A median
shift or increase in maximum exceeding twice the reference IQR (1 ms
minimum margin) warrants investigation. Repeat under matched conditions
and weigh end-to-end effects before deciding. Invalid samples still fail. To replace the reference after review,
`./bird-bench.py baseline bb-warm --conditions "..." FILE...` prints JSON.
Keep only the approved reference in Git and record decisions in commits.

The boot report measures the launcher, input, usable frame and storage
from the kernel's boot clock. `profile_ready` and `application_ready` come
from the contracts published just before their consumers can proceed.
Both give whole centiseconds. `bird-ready` also logs the same
`CLOCK_BOOTTIME` readings to six decimal places. The report keeps
`profile_publish` and `application_publish` only when each log entry
agrees with its contract. The script path uses `/proc/uptime` and
`999-export` publishes the application contract. The collector never
waits for that file. If a valid boot lacks it, the report drops the
application metric for the series. Use a longer `--settle` to capture it.

When pairing the boot clock with the 24 MHz counter, the boot ID,
release ID, kernel release and manifest digest must agree. The probe
must bracket the reading within 1 ms. The counter continues across a
[start from memory](kernel/uboot-fast/jump/README.md). For those trials
subtract `uboot_init_f` from `counter_to_usable` to measure from entry
to the locked part of bird-boot. Keep these rounds separate from cold
starts. Compare complete rounds and check which ran the FAT check.

[Checking the reset origin](bird-reset-origin.py) is a separate
experiment for a RAM or read-only test system with no writers. It
skips the normal shutdown. It refuses a writable disk, including
a writable filesystem seen through a read-only bind. An emergency
remount can leave clusters allocated after the last name is gone.
A successful sync and a fixed delay cannot make this safe. Never
force a remount to get a timing. Use `bird-bench.py boot -n 1 --clock`
with an ordinary restart on a development card.

Run `./bird-bench.py report --navigate-ms 2000 BEFORE/boot.jsonl AFTER/boot.jsonl`
to estimate the remaining wait when someone picks a game two seconds after
the menu accepts input. Use 0 for an immediate selection. Each boot contributes
the wait for the later of storage and application readiness, floored at zero.
Actual game startup comes after those gates.

`rocknix-autostart` runs `bird-ready start`: the profiles, their contract, the
controls, then application readiness. Its steps are in `/var/log/boot.log` with
their time since the kernel started. When a file or setting differs it runs the
start-up scripts, where only `999-export` publishes readiness, after checking
the generated files. `fixed-storage.sh` and its `Bird/log/fixed-storage-latest.log`
only come into play when a folder is not where the early start put it, so that
log is usually an old one. Up to build 16 the profiles were a service of their
own, `bird-prepare-profiles`, so `autostart` times don't compare across that.

The `pipewire` service powers the speaker up while the sound process loads:
an `aplay` with empty input opens the internal playback device, and the
process probes the card once that child ends, whatever its result
([audio session](docs/AUDIO_SESSION.md#start-up)).

The `rocknix-autostart` coordinator does not wait for sound. Its `audio`
trace ends when it has started volume setup. On a configured
card with a saved level and no device override, the worker waits for the
server and then a
named default output, ignoring both `auto_null` and unresolved Pulse
aliases. It reads the level again before applying it. A content restore
that reaches this point early joins the worker before checking mute.
The KMS runner already performs that restore in the background. A
compositor launch can wait for it during display setup. First setup,
and device overrides retain synchronous volume setup.

`boot_volume_applied` measures Linux start to a successful named volume
write at 10 ms resolution. It can follow `application_ready`. Only compare
complete series with a single success per boot. Check the boot log for
`boot-volume` failures and the live volume, mute and output after settling.
Neither timestamp measures audible playback or first game video.

The `serial-autostart`, `serial-audio` and `serial-panel` flags changed systemd
units and do nothing under bird-init. Create `trace-autostart` under
`/storage/bird-data/Bird/dev/` before reboot for per-step uptime readings in
`/var/log/boot.log` at 10 ms resolution. `bird-bench.py boot-sample` records
the time windows and reports durations for complete, successful sequences.
Remove the flag and
reboot for normal measurements. Keep traced runs separate from ordinary
boot series.

`bird-bench.py` still has `systemd_*` service timings and
`init_done_to_systemd_banner`. They need systemd and are left out of samples
taken under bird-init. Use `/run/bird/log/init` for service order and times.
`--compare` and `baseline` also require a `running` answer from
`systemctl is-system-running`, which bird-init does not support, so they reject
these samples until the tool changes. Compare two series with `report`.

To measure adoption,
match the current boot ID in `Bird/log/stock-root-supervisor.log` with the
launcher PID from `/run/bird/initramfs-launcher.pid` and use the
`adopted persistent initramfs launcher` line. An already completed menu
action follows the separate `initramfs handoff action` path. The supervisor
reads the inherited panel brightness itself and logs it to
`/run/bird/log/first-frame-prep`, in memory.

`init_crng_ready` is the time from Linux start until the kernel reports
its random number generator initialized. Compare it with D-Bus activation
and application readiness. It measures neither a service duration nor an
individual process's wait. The existing kernel log supplies this timestamp
after boot. Missing or duplicate markers omit the metric.

Boot and memory reports warn about persistent diagnostic requests under
`/storage/bird-data/Bird/`. The full snapshot runs after autostart and
can compete with a first launch. Keep `boot-diagnostics.request` and
`stage5-idle-window.request` absent during ordinary measurements. Rename
the empty request to `dev/boot-diagnostics.off` to disarm the full snapshot
and move it back before a requested capture. These changes take effect on
the next boot. The report checks marker presence at collection time.

Build 22 and older also have `init_recovery_mode`, a look at Volume Down
that took 2.7 ms on C. Without it that time can move into
`init_disk_select` while the card is found. So compare their sum per
start and check `storage_ready`.

Within `init_check_disks`, `init_disk_select` ends at the stock
“Checking disk(s)” message and `init_disk_check` runs from there until
`mount_flash`. These include setup and logging. The target counts show
whether the TF1 block path was identified in time or the label lookup
ran. A TF1 path alone does not prove that the direct checker ran. Extra
mounts still require the stock dispatcher. Ambiguous or incomplete
traces omit the split. Look at the counts as well as the medians.
The development [TF1 helper](kernel/rocknix/stock-root/bird-wait-tf1.c)
waits on device events for up to 500 ms (50 and 32 ms up to build 20), and then up to 10 ms until the reader ahead has the card open too. That is a wait budget. The shell still
rechecks the block node and label before deciding which path to use.

The storage image mounts on loop1. Within `init_storage_image`,
`init_storage_to_loop` ends when loop1 reports its capacity,
`init_storage_loop_to_ext4` ends at the writable ext4 mount message and
`init_storage_ext4_to_next` ends when the next step starts. These three
intervals share the parent step's time. The middle interval includes
filesystem identification and I/O. It does not isolate ext4 CPU time.

`init_release_loader` spans selection through the final bind. The
`release_hook` interval includes the completion and hook checks. After
`release_mount_setup` starts the BIRD-DATA mount and image lookups,
`release_runtime` measures the native verifier's combined check of the
inventory, sizes and hashes on BIRD, including the pack mount when present.
The shell path instead reports `release_inventory`, `release_sizes` and
`release_hashes` separately. Both run alongside the image lookups.
Hashing includes uncached reads. The
`release_wait_images` interval measures only the remaining wait before
`release_bind`. In the optional native continuation the first storage
mark ends the bind interval. The following three storage intervals
are already separate rows in the top-level count, even though the
loader has yet to return. The loader joins the mount worker even if
verification fails. Earlier serial builds report the full mount and image lookup as
`release_mount`. Compare the loader total across both layouts.

The immutable initramfs includes `/opt/bird/bird-sha256` for the runtime
batch. It streams files in manifest order through the kernel's SHA-256
socket and emits one digest per path. It asks Linux to read ahead up to
1 MiB on open and holds at most two input files. The hint is optional.
Every file is read to EOF even when the hint fails or the file is larger.
Only status 77 during socket setup
selects the original BusyBox batch. A read, hash or output failure stops
verification. The single-file manifest and hook checks and individual
failure diagnostics still use BusyBox. To exercise the packaged helper
and same-size corruption rejection, run the [ARM guest check](kernel/rocknix/trim/README.md#packaged-boot-check).

The same post-boot kernel log snapshot separates the two boot archives.
In Linux 7.0.11, `do_populate_rootfs` unpacks the embedded archive before
printing “Unpacking initramfs...”. `init_overlay_start` is the Linux
timestamp of that message. It includes earlier kernel work and is not
an isolated decompression time. `init_unpack_to_free` covers the external
overlay from that message to freeing the initrd. `init_free_to_pid1`
measures the gap from that release to executing /init. These intervals
include concurrent work. The start and gap require all three kernel
messages exactly once in time order. Compare them with the ARM counter
and the usable menu to see whether moving work into Linux helped.

`init_gamepad_to_pid1` measures the gap from the H700 gamepad driver's
input registration to Linux starting /init. It includes any wait for
outstanding probes. The launcher still has to open the input device.
`init_pid1_to_steps` runs from executing /init to the first
`load_modules` marker. Launcher startup overlaps this interval.
The report pairs the same boot's /init timestamp with `launcher_start`,
`input_ready` and `usable` to show `init_pid1_to_launcher_start`,
`init_pid1_to_input_ready` and `init_pid1_to_usable`. It recovers /init
from the three archive measurements above, including on older captures.
All samples need ordered markers. Launcher times have 1 ms resolution
even when subtracting the kernel timestamp leaves fractional milliseconds.
These three differences cross from the kernel log to the boot clock.
Their origins can differ, even without suspend. Keep the raw differences
separate from elapsed times. Compare `usable` to include earlier Linux
work. For the time from the menu to applications, use
`readiness_menu_to_application_publish` in a [matched report](docs/BOOT_STAGES.md)
with the six-decimal publication time from the same boot.

`init_sysroot_to_loop` and `init_sysroot_loop_to_storage` split
`init_mount_sysroot` at the loop0 capacity message. The latter ends
when the storage step starts, before storage is ready. Both require a
single loop0 message inside the complete sysroot step.

For TF1, `sd_host`, `sd_card` and `sd_partitions` are the existing kernel
timestamps for host initialization, SD card registration and the first
partition listing. With queued SD power-up the host can register before
the slot is powered. Compare `sd_partitions` from Linux start across
power policies. `sd_host_to_partitions` is the elapsed interval between
the first and last messages. Other work overlaps it. Compare the usable,
storage and application milestones alongside it. The USB collector reads
`dmesg` after boot and stores only the times. Missing, ambiguous or
out-of-order events suppress SD statistics for the entire series. Keep
different cards in separate series.

The optional `sd_disk_us` is the TF1 disk capacity message between
card registration and the partition listing. The collector requires a
single matching card address and stores only the time. The [offline SD
report](kernel/uboot-fast/jump/README.md#sd-read-observations) splits the
interval when this extra stamp is available. The three original
milestones remain usable when it is absent.

For a long warm boot, `--compare` groups the slowest counter-to-menu
and storage observations by boot ID. Each includes its own FAT check
and, when available, `tf1_io` from Linux `/proc/diskstats` after settle.
Compare the same layout, uptime and workload. The `disk` row includes
both partitions plus whole-disk accesses such as partition discovery.
Never add it to `p1` and `p2`. Older samples have only partition counts.
Counters include Linux activity through collection, including SSH startup.
Request times can overlap. They cannot isolate fsck or measure firmware reads.

Boot samples also record `failed_autostart_steps` from the current
`/var/log/boot.log`. The report prints those failures and failed
services alongside the timings. Check both before accepting a run. These
diagnostics do not change which early milestones were measured.

Each file must describe one build and one scenario.
Samples carry the installed manifest digest where available, so two
`dev-current` builds cannot be mistaken for one series. Boot summaries also
require unique boot IDs. Apply the [promotion gate](DEV_PLAN.md#promotion-and-evidence)
before using the data to advance a candidate.

Use `./bird-bench.py boot-clock` to capture the ARM counter frequency and
bracket a `CLOCK_BOOTTIME` read with counter samples. The JSON includes the
boot ID and release identity so warm and cold observations can be matched
with independent power-on evidence. This is a check of the clock relationship.
Reset origin remains unverified until the independent physical comparison.
Add `--clock` to `boot` or `boot-sample` to do this after collection on
each boot. The probe must match the boot ID, release ID, manifest and
kernel. The report uses the midpoint of the captured bounds (maximum
window 1 ms) for `counter_minus_boottime`. It adds each boot's offset to
that boot's milestones before summarizing them. The report includes
`counter_to_launcher_start`, `counter_to_input_ready`, `counter_to_usable`,
`counter_to_storage_ready` and `counter_to_application_ready` for older
captures too. The raw bounds stay in the JSON.

The panel reports its first display-on command as `panel_picture_on` on
the Linux clock. Drivers that record when DRM can unblank also give
`panel_light_ready`. With `--clock` the report adds
`counter_to_panel_picture_on` and `counter_to_panel_light_ready`. A camera
is still needed to time the first visible picture. The line appears in
the log about half a second after the command.

The split kernel records `counter_to_late_all` on the ARM counter itself,
so it needs no offset. `late_misses` counts requests that had to wait
for a block and `late_longest` gives the longest wait in milliseconds.
The report drops an optional measurement if any valid boot in that file
lacks it. It never infers the backlight time from the configured wait.

### Recovering a failed game save

From build 20 on, a power off copies such a folder to `Bird/unsaved/START-ID` on BIRD-DATA first
([POWER_OFF](docs/POWER_OFF.md#after-a-game-that-crashed)), so look there too after a restart.

On the independent system, status 74 or a refused ordinary shutdown
can mean a [foreground save](tools/system/README.md#foreground-save-completion)
did not finish. Keep power connected and return to an idle menu. Select
the correct unit first. `./bird-usb.sh snapshot` lists unresolved IDs
and any current game. For each closed game use
`./bird-usb.sh rescue-save ID NEW_DIRECTORY` with a private destination
on the host. The command checks the idle session, copies and verifies
every file, checks the device inventory again and renames only that
RAM directory to release its shutdown hold. A failed transfer leaves
the hold in place. Retry to a fresh directory. An empty export means
no recovery bytes were available.

Keep the export and existing card files separate. Use the recorded paths
only to identify the files. Check each complete pair on disposable copies
with the original core and frontend before [import](docs/DATA_V1.md#importing-an-existing-save).
Never promote a partial temporary or assume that a newer timestamp wins.

### Shutdown measurements

`python3 bird-bench.py shutdown --action reboot --mode fast -n 3` measures
the Mac interval from the SSH acknowledgement to the last USB ping reply.
For closed-lid comparisons, add `--settle 40` to wait until each boot
reaches 40 seconds of uptime. This also records release identity, online
CPUs, governor and panel power before the request. The report rejects
series with mixed power states. Check the reported state for both builds.
USB availability alone can race the transition into fake suspend.
The `device_checkpoint_start`, `device_checkpoint_ready` and
`device_dispatch_ready` offsets use the handheld clock relative to the
supervisor request. Reboot request and dispatch come from SSH output.
On the next boot, `device_dispatch_to_term` uses the menu supervisor's
existing TERM entry to time the interval from dispatch to its signal
handler in 10 ms ticks. It requires a single matching supervisor lifetime
spanning the request. This interval excludes later teardown and unmounts.
For reboot, `host_ack_to_dispatch` ends when the Mac receives the dispatch
line and `host_dispatch_to_last_reply` measures the remaining USB replies.
Both use the same Mac clock as the overall interval. If SSH batches the
two lines, or the dispatch marker is missing, ambiguous or late, only
the total is available. A stale last reply or a conflicting mode makes
the sample invalid. Poweroff only logs its dispatch on the card.
The checkpoint comes from the corresponding boot's shutdown log. Ordered
shutdown can dispatch before saving. Missing timestamps stay unreported.
New samples distinguish changed settings from unchanged checkpoints.
Compare `shutdown_unchanged` and `shutdown_changed` separately, along with
their host intervals and `device_dispatch_ready` rows. An ambiguous or incomplete checkpoint
contributes only to the overall summary.
Measuring actual loss of power requires a separate physical observation.

### Exit to menu

Run `./bird-return-latency.py -n 10 --out kernel/work/bench/return-control`
and start a game for each measurement. Use Select+Start to leave it.
For a separate helper-to-menu series, `--auto-exit 8` requests exit eight
seconds after the session is detected. Keep these samples separate from
physical chord timings. Automatic exit checks the original session token
again under the content lock. The script guard names its log in the lease.
For a native owner the probe matches the live runner's stdout path to the
session token and scope timestamp. A stale or unrelated log cannot stand in
for this session. Measure the menu marker independently. Log timestamps
have 10 ms resolution.
A step in the same tick as the exit request has a lower bound of 0 ms.
Missing menu results make the
command fail. Compare one provider, core and scenario per directory.
