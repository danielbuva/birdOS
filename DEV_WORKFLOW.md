# Fast development workflow

B/B and C/C use the [independent build](docs/SOURCE_SYSTEM_HANDOFF.md#private-integration-at-08fe2b7).
Read the local device lab guide and select the matching wrapper before SSH.
USB supports diagnostics and personal file checks. The boot and data
filesystems require offline recovery for this migration. Keep C open and
avoid CPU and sleep transitions. The stock deployment commands below
are inapplicable to either independent installation.

### Independent development inputs

Use [the source stages](tools/system/README.md) with the paired AArch64
and ARM32 work volumes. Neither legacy kernel image is required. Keep
the pinned [loader inputs](kernel/uboot-fast/jump/build.sh), including
the H700 U-Boot source, compiler, container and one-copy control.
The shared early builder uses the independent template, BusyBox and
joypad source in source-overlay mode.

Keep one validated private build for use and recovery. B and C share its
SYSTEM. Preserve each card's own provisioning segments, identity and data
separately. Verify both reconstructions before retiring a superseded build.

### Stock-root reference only

The local 20260701 SYSTEM and initramfs paths now hold selected regression
fixtures. They cannot reproduce a complete stock release. The old kernel
reference builder requires its original image digest and matching sources.
The historical Mac installer and precursor loader comparisons are retired
from host testing. Never use those paths to qualify or recover B or C.
Use the independent boot checks and device-specific recovery procedure.

`dev-build-and-deploy.sh` provides a short test cycle for birdOS-owned local
changes. It maintains one explicitly mutable release named `dev-current`
without changing the immutable production release from which it was derived.

The normal release builder exists to reproduce and validate the complete
product: kernel, DTB, ROCKNIX inputs, imported providers, recovery files, the
entire Bird payload, and its deployment transaction. That remains the only
production and promotion path. The development workflow avoids repeating that
work when only local Bird files changed.

`dev-current` is mutable test state. It is never an accepted or archival
production release, production rollback, previous selector or archive target.

The 128 MiB `BIRD` partition has a canonical base and a mutable slot.
Prototype deployments reclaim verified inactive releases locally. They need
no GitHub access and leave no binary backup. Use Git for source history.
Only an explicit `--archive-releases` on the canonical command checks tags,
publishes retired releases to the private `danielbuva/birdOS-release-archive`
repository and verifies the downloaded bytes. A failed upload or verification
retains the affected release and its selector.

## Typical use

With the supported birdOS card mounted at `/Volumes/BIRD` and
`/Volumes/BIRD-DATA`, run:

```sh
./dev-build-and-deploy.sh --changed
```

This compares the current source inputs with the last successfully activated
development build. It builds and installs only the affected component groups.

For a broad local change that still touches only supported Bird-owned files:

```sh
./dev-build-and-deploy.sh --all-local
```

This is the complete local rebuild and host-test gate for the exact current
source inventory. It does not record or imply RG34XX-SP acceptance.
Within one invocation, tests selected by both changed host files and
product components run once. The full gate still selects the entire suite.

Before removing the card, use the exact safe-eject command printed by a
successful deployment.

### Writing the card from the device (no card mode, no sudo)

With the device running and USB SSH set up (`./bird-usb.sh setup`), the
device's own Linux kernel can write BIRD instead of macOS:

```sh
./dev-build-and-deploy.sh --changed --device --reboot
```

`--device` works with every mode. It copies the device's BIRD partition, plus
the BIRD-DATA names the catalog reads and `Bird/boot-state`, into a local mirror
(`~/.cache/birdos/card-mirror`, only changed files cross the cable), runs the
normal development tool against that mirror, then sends only the difference
back with `bird-card-sync.py push`. The Mac never mounts BIRD, so the macOS
duplicate short-name defect cannot occur, and nothing needs sudo.

The mirror uses Mac filesystem permissions. During the first copy to
`dev-current`, the tool applies the mode recorded for each file and
directory. The verifier still checks executable access and byte hashes.
A failed local build stops before USB push. The next pull reconciles
the mirror with the card.

On the device the update is staged on BIRD under `.bird-card-incoming`, then
renamed into place: payload first, `.complete` markers and `bird-dev` metadata
next, the boot selector last, and removals only after the new selector is on
the card. If the update replaces files of the release the card currently
boots, the selector first points at the saved production base until the
update is complete. The device refuses an update if any path it would touch
changed since the pull. Afterwards it drops its caches, re-reads every written
file from the card, and checks the whole partition for duplicate short names.
`--reboot` restarts into the result; without it run `./bird-usb.sh reboot`.

The running system keeps executing the old files until the reboot. A failed
or interrupted push leaves the old selector, or the saved base, bootable.

Canonical releases also write about 1.2 GB to BIRD-DATA, so they still use
card mode, but BIRD is written by the device there too:

```sh
./build-and-deploy.sh --release --device
```

Start with the device running normally. The command copies BIRD over USB
SSH, enters card mode itself, unmounts BIRD from the Mac at once, writes
BIRD-DATA as before, and builds BIRD into the mirror. It then leaves the BIRD
difference in `BIRD-DATA/Bird/card-update/` (exFAT has no short names). After
`diskutil eject`, card mode mounts both partitions itself, checks that every
path the update touches is still as copied, stages, renames in the same order
as above, re-reads, moves the update to `Bird/card-update.done`, and only then
runs the duplicate-name check and reboots into the new release. If it refuses
or fails, the screen turns red, the card returns to the Mac, and
`BIRD-DATA/Bird/log/card-update.log` says why; BIRD then still boots the old
or saved base selector. The update is refused before eject if BIRD is too
full to hold the new files next to the old ones. Card mode runs from the initramfs of
the release the card boots, so the first release that carries
`bird-card-update.sh` must be deployed without `--device`; the command checks
this before entering card mode. `--fixed-xor-kernel --device` verifies that the
paired U-Boot is already on the card.

To preserve the installed Tier 1 kernel and matching modules use

```sh
./build-and-deploy.sh --release --device --trim1-kernel
```

Before entering card mode, the builder reads the 16 MiB boot prefix over
USB and verifies the pinned Tier 1 kernel and prefix. The updater rechecks
that same capture against the staged kernel and the original digest. Both
the fixed-XOR bootloader and the screened one-copy build with cache-enabled
SPL are supported. Only the validated DRAM record can vary in the latter.
See [the prefix checks](kernel/rocknix/trim/README.md#u-boot). This workflow
does not flash a bootloader. Even a device dry run can enter card mode.

A device-written update uses a timestamped ID unless explicitly named.
It keeps the running release and its SYSTEM through card mode. A later
canonical deployment reclaims this pair after local verification.

### FAT writer requirement

Mutating development commands require the kernel MS-DOS driver, selected by
`/sbin/mount_msdos`. They reject a BIRD mount whose options include `fskit`.
Status and dry runs remain read-only and do not require changing drivers.

Prefer `--device` (see "Writing the card from the device" above), which
avoids macOS writing BIRD at all. Without it, macOS 27 and newer are the exception: they cannot load that driver, so the FSKit
mount is accepted. The defect is still there. On 2026-12-10 macOS 27.2.1 wrote
five duplicate short names into Spotlight's index on BIRD, although more than
1,000 updates on disk images had produced none. Card mode checks for this when
the Mac ejects the card. After writing a card in a reader instead, unmount BIRD
and run `sudo python3 firmware/check-fat-names.py` on its partition
device. It only reads. Do not boot a card that reports `DUP`.
If macOS returns `Operation not permitted` after administrator authorization,
run the check from a terminal with Full Disk Access.

On macOS 26.6.2, repeated atomic updates through FSKit reproduced duplicate
8.3 short names while macOS still read and verified both long names correctly.
The device's filesystem checker then renamed the intact media helper to
`FSCK0000.000`, preventing release verification and storage readiness. The
same update sequence and 248-update stress test passed through the kernel
driver. Keep atomic publication and all manifest verification; do not weaken
the device checks or just rename the recovered file back.

After identifying the card with `diskutil info /Volumes/BIRD`, unmount only
BIRD, then explicitly mount its verified partition through the kernel helper.
For example, **only when the verified BIRD partition is disk10s1**:

```sh
diskutil unmount /Volumes/BIRD
sudo mkdir -p /Volumes/BIRD
sudo /sbin/mount_msdos -u "$(id -u)" -g "$(id -g)" \
  -o noowners,noatime,nobrowse /dev/disk10s1 /Volumes/BIRD
```

Do not reuse that device number without checking it after reinsertion. A
normal automatic mount can select FSKit again; the workflow checks the actual
mount on every mutating invocation. The remount does not format the volume or
change device-side boot behavior. Preserve failure evidence before repairing
an already damaged development release through `--recover-production`,
`--clean-recovered`, and a fresh verified development build.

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
  so a clean systemd summary alone can miss setup or audio errors.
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
- `card`: reboot with a solid blue screen and the whole card on the Mac, for the
  ordinary deploy commands. On macOS 26, remount `BIRD` as
  described above first.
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
power-off, where the PMIC manages charging independently.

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
After an [unexplained C restart](docs/SOURCE_SYSTEM_HANDOFF.md#reset-evidence),
keep C's CPU mask fixed and avoid system sleep. Ordinary supervised
powered work remains available. Use virtual inputs and mocked hotplug
for recovery. Check PLL ordering separately from clock gating, the
USB PHY, PSCI, TF2 power and wake sources before any physical trial.

On reference images install or upgrade the device-local battery service
with `./bird-usb.sh setup-battery-settings`. On independent systems
`powerstate.service` owns the same settings unless a local charge-limit
unit already exists, including a mask. Check `limiter_unit` in the
snapshot. The installer leaves an active native owner alone.
**Tools > Battery** adjusts the charge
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
the unit named by the snapshot, for example with
`./bird-usb.sh ssh 'journalctl -b -u bird-charge-limit --no-pager'`.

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

For application residency append labelled `mem` snapshots to the same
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

The boot report summarizes kernel-boot-relative launcher, input, usable-frame,
and storage milestones. `application_ready` separately reports the time in
`999-export`'s application contract, sampled from `/proc/uptime` at 10 ms
resolution just before publication. This is a prerequisite for first launch,
not a content frame. The collector never waits for that marker. If any valid
boot lacks a complete marker, the report omits that metric for the series
and retains the early timings. Use a longer `--settle` for that comparison.

Run `./bird-bench.py report --navigate-ms 2000 BEFORE/boot.jsonl AFTER/boot.jsonl`
to estimate the remaining wait when someone picks a game two seconds after
the menu accepts input. Use 0 for an immediate selection. Each boot contributes
the wait for the later of storage and application readiness, floored at zero.
Actual game startup comes after those gates.

On configured cards the `bird-prepare-profiles` service prepares application
profiles during D-Bus startup. The graphical job waits for it before loading
the profile. A missing or failed handoff reruns preparation inline. First
setup and user-overridden units keep the original sequence. Only `999-export`
can publish readiness, after checking the generated files.

On configured cards, `bird-codec.service` opens the internal playback
device with empty input after local filesystems are mounted. This overlaps
speaker startup with the rest of system initialization. The one-shot exits
before WirePlumber opens the PCM. An unavailable or busy device leaves
normal audio startup in charge. WirePlumber still handles jack detection
and `bird-volume.sh boot` applies the saved volume. A user WirePlumber or
codec unit or drop-in suppresses this optimization. Set
`/storage/bird-data/Bird/dev/serial-audio` before reboot for the original
sequence. Remove it and reboot to restore the overlap.

With both the prepared profiles and the generated codec unit present,
the graphical coordinator connects to Pulse and loads the switch module
alongside the CPU, suspend, Pico-8 and rumble steps. It waits for that
connection before HDMI routing or reading the volume. A failed connection
retries through the normal boot path. In this configuration the `audio`
trace ends when the coordinator has started volume setup. On a configured
card with a saved level and no device override, the worker waits for a
named default output, ignoring both `auto_null` and unresolved Pulse
aliases. It reads the level again before applying it. A content restore
that reaches this point early joins the worker before checking mute.
The KMS runner already performs that restore in the background. A
compositor launch can wait for it during display setup. First setup,
device overrides and the serial path retain synchronous volume setup.

`boot_volume_applied` measures Linux start to a successful named volume
write at 10 ms resolution. It can follow `application_ready`. Only compare
complete series with a single success per boot. Check the boot log for
`boot-volume` failures and the live volume, mute and output after settling.
Neither timestamp measures audible playback or first game video.

For an A/B run, create `serial-autostart` under
`/storage/bird-data/Bird/dev/` before reboot to keep preparation inline.
Create `trace-autostart` there for per-step uptime readings in
`/var/log/boot.log` at 10 ms resolution. `bird-bench.py boot-sample` records
the time windows and reports durations for complete, successful sequences.
Remove the flags you created and
reboot for normal measurements. Keep traced runs separate from ordinary
boot series.

After settling, `bird-bench.py` reads service timestamps in one query.
`systemd_hwdb`, `systemd_prepare_profiles`, `systemd_dbus` and
`systemd_autostart` are elapsed activation times. These intervals can
overlap. `systemd_dbus_ready` is the D-Bus notification time on the
monotonic clock. None measures speaker readiness. A missing or restarted
unit omits its timing from the series without invalidating the menu data.

`systemd_supervisor` measures activation of `essway.service`, including
any pre-start command. `systemd_supervisor_active` is its end timestamp
from Linux start. With no separate pre-start process, this `Type=simple`
service can transition from inactive to active at a single timestamp.
A zero interval still leaves work inside the supervisor. To measure adoption,
match the current boot ID in `Bird/log/stock-root-supervisor.log` with the
launcher PID from `/run/bird/initramfs-launcher.pid` and use the
`adopted persistent initramfs launcher` line. An already completed menu
action follows the separate `initramfs handoff action` path.

On a stock service the supervisor reads the inherited panel brightness
itself. The brightness log stays at `Bird/log/first-frame-prep-latest.log`.
User service overrides keep the separate pre-start path. To isolate the
service change on the same build, create `Bird/dev/serial-panel` on the
data partition and reboot. Remove that flag and reboot to restore the
inline check. Both paths use shell builtins and leave the panel untouched.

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

Volume Down recovery reads the fixed rocker before the disk check. The
reader closes its result pipe before releasing evdev. PID 1 still waits
for a complete sample. Missing or malformed replies use BusyBox, as do
other input layouts and the Volume Up check in recovery. A shorter
`init_recovery_mode` can shift time into `init_disk_select` while the
card enumerates. Compare their sum per boot and check `storage_ready`.

Within `init_check_disks`, `init_disk_select` ends at the stock
“Checking disk(s)” message and `init_disk_check` runs from there until
`mount_flash`. These include setup and logging. The target counts show
whether the TF1 block path was identified in time or the label lookup
ran. A TF1 path alone does not prove that the direct checker ran. Extra
mounts still require the stock dispatcher. Ambiguous or incomplete
traces omit the split. Look at the counts as well as the medians.
The development [TF1 helper](kernel/rocknix/stock-root/bird-wait-tf1.c)
waits on device events for 50 ms. Only a present `/dev/mmcblk0` at
expiry allows 32 ms more. These are wait budgets. The shell still
rechecks the block node and label before deciding which path to use.

The storage image mounts on loop1. Within `init_storage_image`,
`init_storage_to_loop` ends when loop1 reports its capacity,
`init_storage_loop_to_ext4` ends at the writable ext4 mount message and
`init_storage_ext4_to_policy` ends when policy setup starts. These three
intervals share the parent step's time. The middle interval includes
filesystem identification and I/O. It does not isolate ext4 CPU time.

`init_release_loader` spans selection through the final bind. The
`release_hook` interval includes the completion and hook checks. After
`release_mount_setup` starts the BIRD-DATA mount and image lookups,
`release_inventory`, `release_sizes` and `release_hashes` run on BIRD
while those lookups proceed. Hashing includes uncached reads. The
`release_wait_images` interval measures only the remaining wait before
`release_bind`. The loader joins the mount worker even if verification
fails. Earlier serial builds report the full mount and image lookup as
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
Compare `usable` separately to include earlier Linux work.

`init_done_to_systemd_banner` runs from the last init step marker through
the PID 1 systemd version message. The stock overlay script logs the
start of base modules and completion. Unique ordered messages divide
the total into `init_done_to_overlays` (including handoff and interpreter
startup), `init_overlays` and `init_overlays_to_systemd_banner` (including
switch_root and early systemd setup). Check `application_ready` too, as
services can load Bash later even when BusyBox runs the overlay script.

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
`/var/log/boot.log`. The report prints those failures and failed systemd
units alongside the timings. Check both before accepting a run. These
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
that boot's milestones before summarizing `counter_to_usable`,
`counter_to_storage_ready` and `counter_to_application_ready`. The
last two are computed at report time, including for older captures.
Each counter metric requires coverage across all valid boots in the file.
The raw bounds stay in the JSON.

### Recovering a failed game save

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

## Commands

Exactly one primary mode is required:

```sh
./dev-build-and-deploy.sh --changed
./dev-build-and-deploy.sh --all-local
./dev-build-and-deploy.sh --status
./dev-build-and-deploy.sh --rollback
./dev-build-and-deploy.sh --recover-production
./dev-build-and-deploy.sh --clean-recovered
./dev-build-and-deploy.sh --rebase
./dev-build-and-deploy.sh --clean
```

- `--changed` rebuilds groups whose complete source fingerprints changed. The
  first invocation behaves as `--all-local`. Documentation-only and test-only
  changes run their applicable host checks but do not rewrite or reactivate the
  card release. After an explicit rollback, an otherwise unchanged `--changed`
  reselects the already verified `dev-current` without rewriting its payload.
- `--all-local` rebuilds every supported local Bird component while reusing the
  base release's kernel, DTB, ROCKNIX images, imported providers, and recovery
  bytes.
- `--status` is read-only. It reports the selected release, recorded production
  base, `dev-current` verification state, repository provenance, changed
  component groups, unsupported paths, active development profile, requested
  target profile, software readiness, and whether a rebase is required.
- `--rollback` restores the exact saved production selector atomically. It
  leaves `dev-current` installed so it can be selected again by a later build.
- `--recover-production` is the state-independent emergency rollback. It does
  not parse `state.tsv`. Before cleanup starts it uses the separately saved
  `base-selector.conf`; after cleanup authority is published it instead uses
  `/Volumes/BIRD/bird-dev-cleanup.tsv`. In either case it validates the exact
  non-development selector and complete release before durably restoring those
  selector bytes. Damaged development metadata remains untouched for diagnosis.
- `--clean-recovered` completes that emergency path without parsing
  `state.tsv`. It requires the active selector to be byte-identical to the
  independently verified saved production selector, inventories every reserved
  development tree, rejects symlinks and special nodes, and removes only
  `dev-current`, its attempt state, stale `.dev-current.new.*` copy stages, and
  `bird-dev` metadata. It resumes an interrupted cleanup from the durable
  cleanup authority and removes that authority only as the final commit.
- `--rebase` makes the currently selected complete, versioned production
  release the new base, replaces only the identified `dev-current`, applies an
  all-local build, verifies it, and activates it. Select the intended production
  release before using this command. Legacy, fallback, development, malformed,
  and incomplete selectors are refused.
- `--clean` first performs the rollback, then removes only the verified
  `dev-current` release and its development metadata. It never removes,
  archives, or retires a production release.

Available modifiers are:

```sh
--profile
--dry-run
--help
```

- `--profile` selects the supported profiling build mode for build operations
  and previews that target with `--status`. Build mode is part of component
  fingerprints, so changing it causes the affected binaries to be rebuilt.
- `--dry-run` performs classification, verification, and planning without card
  writes.
- `--help` prints command help.

## First run and later updates

On the first development build, the command:

1. verifies the exact supported card and its currently selected complete
   production release;
2. saves an exact copy of that production selector;
3. copies the complete production release once to a new `dev-current`;
4. specializes the development boot hook so `dev-current` binds the immutable
   ROCKNIX SYSTEM belonging to that recorded production base;
5. applies all supported local components from the current working tree;
6. regenerates and verifies the complete development manifest;
7. marks the development release complete and atomically selects it.

Later builds restore the production selector before mutating `dev-current`,
replace only affected manifest-listed files, regenerate the whole development
manifest, and reactivate `dev-current` only after verification succeeds. The
base production release remains byte-for-byte untouched.

The boot hook has two deliberate release authorities: its process and Bird
runtime release is `dev-current`, while its large immutable ROCKNIX SYSTEM path
names the recorded canonical base. The fast workflow specializes and verifies
both. Deriving the SYSTEM directory from `dev-current` is invalid because the
development release intentionally reuses rather than copies that large image.

Development state is stored outside the immutable release under
`/Volumes/BIRD/bird-dev`. It records the base selector and release, source
provenance, successful component fingerprints, and development-manifest
digest. The `bird-dev-state-v2` state also records the last build kind, the
source inventory for the last complete all-local rebuild, the source inventory
for the required host-test result and the versioned host-test set. Fingerprints
and readiness records are updated only after successful activation and tests.

If the production base on the card no longer matches the recorded base,
`--changed` and `--all-local` stop before card mutation. Select the intended
complete production release and use `--rebase`.

### One-time transition after production-tooling changes

The first development build compares current `HEAD` with the source commit
recorded by the selected production release. If that committed range changes a
full-release-only path, including `build-and-deploy.sh` or
`firmware/mac-update-rocknix-stock-root-v6.sh`, both `--changed` and
`--all-local` intentionally stop before card mutation. A mutable release cannot
prove a change to the production builder or updater that creates it.

Build a clean canonical immutable release from the current commit or a
descendant, run its separate RG34XX-SP physical gate, and only then use that
accepted release as the base for the first `dev-current`. Do not bypass the
refusal or broadly reclassify production tooling as a fast-development input.

## Supported fast-development groups

### Launcher and embedded catalog

Launcher-affecting changes rebuild both distinct launcher contracts:

- the final-root launcher installed as `bird/bird-launcher`;
- the early-initramfs launcher that normally survives `switch_root`.

They also rebuild only the small external Bird initramfs. They do not rebuild
the kernel, DTB, SYSTEM, or STORAGE image. Catalog changes remain build-time
generated; this workflow does not introduce runtime ROM scanning.

The development image always carries its own 852,848-byte early XRGB
asset. The `boot-assets` group reuses the early builder's verified image
and contract for the final root. Both byte counts must match the asset.

### Small native helpers

The workflow can rebuild the active Bird-owned native helpers already present
in the base manifest, including:

- `bird-pidwait`;
- `bird-policy-check` (part of the `mount-storage` group);
- `bird-powerstate`;
- `bird-input-tester`;
- `bird-fixed-controls`;
- `bird-mpv-controls`.

Each helper replaces only its existing manifest-listed destination.
The storage hook and its policy checker rebuild together. A base without
`bird/bird-policy-check` needs a canonical release before this dev update.

### Final-root runtime files

Supported manifest-listed files sourced from
`kernel/rocknix/stock-root/` include active scripts, service units, policies,
and configuration files. Their canonical builder mapping is retained: root
files such as `post-flash.sh` and `mount-storage.sh` do not get incorrectly
placed under `bird/`. The development supervisor is specialized to
`RELEASE_ID=dev-current`.

Runtime-only changes do not rebuild the external initramfs.

### Early-initramfs files

Changes to early startup, release loading, init injection, initramfs
normalization, launcher boot-frame generation, the early launcher, or generated
headers consumed there rebuild only the external Bird initramfs. Its embedded
release loader is specialized to `BIRD_LOADER_RELEASE=dev-current`.

### Generated device contract

`generate-device-contract.py` remains authoritative. Contract or generator
changes must first leave all established checked-in generated outputs current;
the workflow rejects stale or hand-edited generated files. It then regenerates
private build outputs, rebuilds local consumers of the generated header,
replaces the existing manifest-listed contract and policy files, and updates
the contract artifact digest.

The embedded catalog follows the same rule. Its header and inventory must
match deterministic generation from the mounted card's ROM and media names.
The workflow rejects stale or hand-edited generated catalog sources rather
than recording source bytes that were not compiled.

The card-side catalog fingerprint mirrors the generator's ordinary metadata
policy: it ignores a path when any relative component starts with `.`,
including `._*`, `.DS_Store` and other hidden entries, or when a component is
`imgs` or `images` case-insensitively. Those names cannot alter the generated
catalog and therefore must not rebuild the launcher or initramfs.

## How change detection works

`--changed` does not depend on `git status` alone. Each component fingerprint
covers every known source, generated input, active header, asset, recipe value,
and build mode capable of changing that component's output. It hashes the
actual bytes in the current checkout, including tracked, staged, unstaged, and
untracked inputs.

Repository provenance uses the same convention as the production builder:

- `clean`; or
- `dirty:<sha256>`.

The recorded source commit is the full lowercase 40-character `HEAD` object
ID. Because successful component fingerprints are stored independently of the
working-tree status, a committed change made after the previous development
activation is still detected even when the current worktree is clean.

Resolved compiler, linker, readelf, cpio, and compressor executable bytes are
also fingerprinted. Real development builds require the canonical compiler
tools used by the production path:

```text
CLANG=/opt/homebrew/opt/llvm/bin/clang
LLD=/opt/homebrew/opt/lld/bin/ld.lld
READELF=/opt/homebrew/opt/llvm/bin/llvm-readelf
```

Ambient overrides are rejected outside isolated host fixtures. A later
toolchain identity change is deliberately refused as a full-release-only
boundary. Supported source inputs must be regular, non-symlink files
throughout their repository path.

No active product-source change is silently ignored. An unclassified or
full-release-only path causes the operation to fail before card mutation and
reports why the complete workflow is required.

## Full release required

Use the complete production workflow for changes involving:

- `KERNEL`, the kernel provider, `KERNEL.fallback`, or kernel modules outside a
  proven local mapping;
- `dtb.img` or fallback DTB bytes;
- ROCKNIX `SYSTEM` or `STORAGE`;
- partition layout, card migration, selector/recovery format, or fallback
  selector bytes;
- upstream provider archives, provider inventories, PortMaster imports, or
  KOReader/imported provider bytes;
- pinned external-input or toolchain identity;
- deployment, archive, retirement, or complete-release schema behavior;
- adding or removing a deployed manifest path, including the
  `bird/bird-hwdb.sh` helper;
- changing the external-input record set;
- any source path the development classifier cannot safely map.

Changes to `build-and-deploy.sh` or
`firmware/mac-update-rocknix-stock-root-v6.sh` require their own focused tests
and complete release validation. Copying those scripts through `dev-current`
would not test the production path they control.

For `--fixed-xor-kernel`, the Mac reads and hashes the exact 16 MiB raw card
prefix under lock before write probes or release retirement. The updater
repeats that check under its lock before staging because the host build runs
between the two transactions. An already-paired prefix also requires a
verified matching selected immutable kernel. The installer still verifies the
activated kernel before changing the one raw sector. `--dry-run` leaves raw
verification to the deployment, which needs sudo and macOS raw disk access.

A canonical Stage 8 source-kernel parity release may still serve as the base
for later birdOS-owned fast changes. Its manifest carries the additional
`source-kernel-parity.tsv` authority record. When rebuilding the external Bird
initramfs, the development workflow extracts the already verified joypad
module from that immutable base and requires its digest and kernel authority to
agree; it never substitutes the stock module or trusts an unsealed work output.
Creating or changing the source kernel, module tree, parity record, or SYSTEM
image remains full-release-only.

The fast workflow never archives or deletes a production release to make
space. It builds into a private host directory first, calculates space from the
actual outputs, reports required and available byte counts, and stops without
card writes when there is not enough room.

### Capacity and retirement

The first all-local build needed 37,617,684 bytes of staging space with
only 30,601,728 bytes available. Keep the existing partition layout.
When space is short, the canonical command checks the inactive release
and its SYSTEM and atomically redirects any previous selector before
removal. The selected source stays complete even if a later build fails.
Development commands never retire a canonical release to make room.

## Host transaction safety and recovery

All card operations reuse the existing card identity and lock checks. Before
changing `dev-current`, the workflow verifies and selects the saved production
base, then invalidates the development completion marker. Production,
fallback, and recovery bytes are checked before activation and are never
development outputs.

If a build, copy, manifest check, or selector activation fails, the production
base remains selected and `dev-current` remains incomplete. The command does
not retry automatically and never falls through to the full builder.

`--rollback` is the normal way to return to production. It restores the saved
selector exactly; it does not reconstruct one from assumptions, change the
fallback or previous selectors, modify fallback kernel/DTB files, or reset
production boot-attempt state.

These are host-side development-transaction controls, not an automatic device-
boot recovery promise. If `dev-current` cannot boot, return the card to the host
and restore the saved canonical selector or redeploy it.

If `state.tsv` is malformed while `dev-current` remains selected, use
`--recover-production`. Recovery fails closed unless the separately saved
production selector and the complete release it names both verify fully. It
leaves the malformed metadata and development release in place for diagnosis.
After recording any evidence you need, complete the supported recovery with
`--clean-recovered`; that command is also independent of `state.tsv` and refuses
to run unless the exact recovered production selector is active.

Before either cleanup mode changes the selector or removes development bytes,
it atomically publishes `/Volumes/BIRD/bird-dev-cleanup.tsv`. This strict,
versioned record contains the exact production selector, its release and
manifest identity, and the pre-cleanup identities of the previous/fallback
selectors, fallback kernel and fallback DTB. It is independent of `bird-dev`,
is forced durable before deletions on both card filesystems, and remains the
restart authority through a power loss or partially completed recursive
deletion. While it exists, ordinary build, rebase, rollback and clean modes
stop; run `--recover-production`, then `--clean-recovered`. Cleanup removes the
record atomically last only after every reserved development path is gone and
the production and fallback invariants still match.

An interrupted atomic publication can leave only
`.bird-dev-cleanup.tsv.dev-new.*`. That exact prefix is also reserved. Cleanup
inventories and removes only safe regular files with that prefix; production
and ordinary development work refuse them until cleanup completes.

A hard interruption during the first base-release copy can leave a hidden
`.dev-current.new.*` sibling. The prefix is reserved case-insensitively.
Production refuses it, while `--clean`, `--clean-recovered`, and `--rebase`
inventory and remove only exact matching stages. Near matches and unrelated
hidden release directories remain untouched.

## Status and software readiness

Status always separates what is installed from what the next command would
build:

```text
active-dev-profile          release|profile|-
requested-target-profile    release|profile
```

Plain `--status` previews a release target. `--status --profile` previews a
profile target. A different active and requested profile can therefore make
launcher or initramfs groups correctly appear changed; status reports both
values so that result is not mistaken for source drift.

The state-bound readiness lines are:

```text
all-local-current            yes|no|unknown
required-host-tests-current  yes|no|unknown
ready-for-production-build   yes|no|unknown
```

They are current only when the recorded all-local build and versioned required
host-test set match the exact present source inventory. Older state schemas are
read safely but report unknown readiness. A durable cleanup authority or an
in-progress cleanup-authority publication prevents
`ready-for-production-build=yes`; depending on the readable development state,
status may report `no` or `unknown`. The readiness value is only the
software-side result; it never records or implies that the RG34XX-SP physical
gate passed.

## Stabilization policy

Exercise the workflow rather than expand it. Add hardening only for a
recurring observed problem, an ordinary misleading result or a direct
production or data-loss risk. Rare recoverable residue stays documented.
The first real `--all-local` host gate took 716 s and its capacity refusal
was truthful.

## Production promotion

The complete handoff runs the software gate, then the development-device
physical gate, then removes all mutable state before invoking the canonical
pipeline:

```sh
./dev-build-and-deploy.sh --all-local
# Verify ready-for-production-build=yes, then run the RG34XX-SP physical gate.
./dev-build-and-deploy.sh --clean
./build-and-deploy.sh --release
```

The production builder and updater reject the reserved release ID
`dev-current`, an active or inactive `dev-current` release, any remaining
`bird-dev` metadata, a pending `bird-dev-cleanup.tsv`, interrupted
`.bird-dev-cleanup.tsv.dev-new.*` publications, and stale `.dev-current.new.*`
stages. Only a verified canonical release can become the production base.
After activation the previous selector points at the current release.
If a boot fails, return the card to the host for repair or redeployment.

### Canonical FAT writer requirement

Canonical deployment and the standalone stock-root updater require BIRD to be
mounted by the kernel MS-DOS driver (`/sbin/mount_msdos`). They inspect the actual
mount after locking and revalidating card identity, before the first card write.
An FSKit, read-only, absent, duplicate or mismatched mount is rejected. Canonical
`--dry-run` remains read-only and does not require changing the mounted writer.

This gate addresses a reproduced macOS FSKit failure: two atomic replacements
of `bird-network.sh` allocated the same short name as `bird-mpv-player.sh`.
macOS still verified both long names, but the shipped Linux filesystem checker
renamed the player to `FSCK0000.000`. Preserving a temporary file's extension did
not prevent the collision. The same operations and 248 atomic updates passed
with the kernel driver. Atomic publication, manifest verification and device
fail-closed behavior remain unchanged; this adds no device boot work.

After confirming BIRD's current device identity, unmount only BIRD and explicitly
mount that partition through `/sbin/mount_msdos`. Do not reuse a device number
from an earlier insertion. Automatic remount can choose FSKit again. The gate
never remounts, repairs or rewrites a card automatically. These shared checks do
not apply to read-only inspection or raw boot-prefix tools, which do not publish
FAT files; later filesystem writers must independently check their mount.

The canonical guard is a full-release-only tooling change. It does not change
kernel, U-Boot or SYSTEM artifact identities and does not waive the normal
canonical provenance or separate physical acceptance boundary.
