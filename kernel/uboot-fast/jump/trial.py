#!/usr/bin/env python3
"""Start an installed but not selected build once, from memory. beside.py puts it there.

  trial.py BOOT PAYLOAD OUT          start the build in BOOT (its boot/ tree)
  trial.py BOOT PAYLOAD OUT --hang   the same, but nobody feeds the watchdog
  --kernel FILE   start FILE instead of BOOT's KERNEL, on the installed build too
  --initrd FILE   start with FILE as the early archive, on the installed build too
  --late FILE     and with this late code of --kernel behind the early archive (tools/kernel-split/split.py)
  --middle FILE   and with this middle part of it in front of the archive
  --fast FILE     both kernels of another build: FILE is its FAST, which --late and --middle belong to, and --kernel the whole one
  --append TEXT   add kernel arguments, after the ones in the selector. With bird.panel=original the archive lies last
  --archive-last  give the trial the same file order without naming a panel
  --expect-image SHA256  require the exact FAT image already checked in a guest
  --start FILE    put a START beside the kernel, for a bird-boot in two parts
  --whole         of a build with both kernels start the whole one. It needs --start, and PAYLOAD and START that know both
  --spare FILE    and a second build in a folder of its own, named by a spare.conf: the same kernel, archive and tree with this START
  --linux-dog     Linux finds and takes the watchdog as in an ordinary start, and nobody feeds it from here
  --keep          leave the trial's file on the card, for a caller that takes it away itself. The next trial
                  with the same bytes reads that file and writes nothing
  --sample        keep bird-bench's boot sample and clock pair in OUT/sample.json

  trial.py BOOT PAYLOAD OUT --installed [--times N]    bird-boot starts the card's own build
  trial.py BOOT PAYLOAD OUT --way-back UBOOT_BIN       its way back to U-Boot

--installed takes the exact bird-boot of a loader file (bird-boot/check/jump-payload.sh)
and starts the build in BOOT, which the card must select, N times from memory. Linux
takes the watchdog itself, so a hang after that needs R. Every start's sample stays in
OUT. --way-back takes the lab form, says that the last start did not finish, and wants
U-Boot to start the card's own build. Both end with an ordinary restart on success.
With --way-back and --start a bird-boot in two parts starts the card's own build, with that U-Boot
behind it and the words of --append, and Linux takes the watchdog itself. --ends says who has
to come up: START, U-Boot because START is bad, the START of --spare, or the card's own loader
after START hung for 16 s.

With --linux-dog the trial is like an ordinary start in this too: a panic restarts by Linux's own
way and a program in the trial can hold the watchdog. A hang without such a program needs R.

With --hang, `--append "rdinit=/none panic=0"` stops the trial before anything
is mounted, so the watchdog's hard restart cannot damage a mounted partition.
Use it: without it the trial runs on into the system before the timer ends it.

The card's selector keeps naming the working build, so any restart returns to
it. BOOT's exact KERNEL and early archive start, unless told otherwise. Two things differ. When storage
doesn't come up, the early watchdog waits for the timer in place of switching the handheld off (stays_on).
And in the device tree the watchdog node is disabled, so Linux's driver never stops the 16 s timer
that birdjump started. This program feeds the timer over USB. A hang anywhere
before the USB link is up, or in the system later, restarts the handheld into
the working build. Nobody has to press a button.

The timer's restart is hard, so it is only for a system that no longer runs.
When this program stops answering, or takes too long, the handheld first
restarts itself the normal way, with everything unmounted. A reported card
error or a failed check stops both the normal restart and the restart at
lease expiry. Read the failure record before any restart. A kernel that
hangs after the card is mounted still ends in a hard restart.

Set BIRDJUMP_KO to the built module, BIRD_USB_SLOT to the card's USB slot
and CHIP_JSON to the intended unit's identity file (as for beside.py).
PAYLOAD comes from build.sh, see README.md, "Trying a build from memory".
"""
import argparse, contextlib, gzip, hashlib, json, os, re, runpy, shlex, struct, subprocess, sys, tempfile, threading, time, zlib
from functools import cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "kernel/rocknix/provision"))
import board_tree
import offline
LBA = b"bird_fat_lba=11111111"
UBOOT = b"bird_uboot_at=22222222"    # only in bird-boot's lab form
IMAGE = "/run/bird-data/Bird/lab/trial.img"
NODE = "/soc/watchdog@30090a0"
FORM_KNOWN = b"bird,boot-form\0"
FORM = "0x0700010c"  # which kernel START takes (kernel/bird-boot/README.md, "The word")
FEED = 45  # Seconds one feeding lasts. The Mac renews it while all is well.


@cache
def expected_chip():
    """Keep the same identity until the trial ends, even across a disconnect."""
    path = os.environ.get("CHIP_JSON")
    if not path:
        raise SystemExit("set CHIP_JSON to the intended unit's identity file")
    sid = json.loads(Path(path).read_bytes()).get("sid")
    if not isinstance(sid, str) or not re.fullmatch("[0-9a-f]{64}", sid):
        raise SystemExit("invalid chip digest")
    return sid


def for_unit(command):
    """A USB slot follows its card. Check the chip in the same shell that acts."""
    guard = ('[ "$(head -c16 /sys/bus/nvmem/devices/*sid*/nvmem | sha256sum | cut -c1-64)" = '
             + expected_chip() + ' ] || { echo "Wrong or unreadable chip" >&2; exit 78; }\n')
    return [ROOT / "bird-usb.sh", "ssh", guard + command]


def ssh(command, data=None, check=True, timeout=600, closing=False):
    done = subprocess.run(for_unit(command), input=data, capture_output=True, timeout=timeout)
    if done.returncode == 78:
        raise SystemExit("wrong or unreadable chip")
    if check and done.returncode and not (closing and done.returncode == 255):
        raise SystemExit(f"on the unit: {command[:60]}: {done.stderr.decode(errors='replace').strip()[-400:]}")
    return done.stdout.decode(errors="replace").strip()


def device_tree(blob):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "board.dtb"
        path.write_bytes(blob)
        subprocess.run(["fdtput", "-t", "s", path, NODE, "status", "disabled"], check=True)
        if subprocess.check_output(["fdtget", path, NODE, "status"], text=True).strip() != "disabled":
            raise SystemExit("the watchdog node is still enabled")
        return path.read_bytes()


def stays_on(archive):
    """The early archive, and behind it once more its /bird-early.sh, which Linux unpacks over the first. When
    storage doesn't come up, that script shows a message and switches the handheld off, about as soon as the timer
    would restart it. Nobody may be there to switch it on again. This one leaves the card written as before and
    waits for the timer. Nothing else in the archive changes, and a start that works never gets to that line."""
    off, text, at = b"$BUSYBOX poweroff -n -f &", [], 0
    while at < len(archive):
        if not archive[at]:
            at += 1
            continue
        piece = zlib.decompressobj(31)
        files, at = piece.decompress(archive[at:]), len(archive) - len(piece.unused_data or b"")
        p = 0
        while files[p:p + 6] == b"070701":
            sizes = [int(files[p + 6 + 8 * i:p + 14 + 8 * i], 16) for i in range(13)]
            body = (p + 110 + sizes[11] + 3) & ~3
            if files[p + 110:p + 110 + sizes[11] - 1].removeprefix(b"./") == b"bird-early.sh":
                text.append(files[body:body + sizes[6]])
            p = (body + sizes[6] + 3) & ~3
            while p < len(files) and not files[p]:
                p += 1
    if len(text) != 1 or text[0].count(off) != 1:
        raise SystemExit("the early archive has another way to switch off: look at bird-early.sh before a trial")
    record = runpy.run_path(str(ROOT / "kernel/rocknix/trim/test-lean-initramfs.py"))["record"]
    ours = text[0].replace(off, b"while :; do $BUSYBOX sleep 1; done")
    return archive + bytes(-len(archive) % 4) + gzip.compress(
        record("bird-early.sh", ours, 0o100755) + record("TRAILER!!!"), mtime=0)


def image(boot, kernel=None, extra="", initrd=None, uboot=None, start=None, spare=None, fed=False, late=None, middle=b"", fast=None,
          archive_last=False):
    """A one-piece FAT volume with what the loader reads. Nothing else uses it.
    fed: Linux finds the watchdog and feeds it, as in every ordinary start.
    Returns the release, its bytes and the sector in it where the U-Boot lies."""
    fat32 = runpy.run_path(str(ROOT / "kernel/rocknix/trim/check-release-boot.py"))["fat32_prefix"]
    disk = fat32(b"BIRDTRIAL"[:8], cluster=2)
    reserved, sectors = 32, 1016
    root, free = reserved + 2 * sectors, 3
    selector = (boot / "extlinux/extlinux.conf").read_text()
    release, = re.findall(r"\bbird_release=(\S+)", selector)
    append, = re.findall(r"^\s*APPEND .*$", selector, re.M)
    # The mark tells the trial from the card's own start of the same build.
    if any(c in extra for c in "\r\n\0"):
        raise SystemExit("trial arguments must be on one line")
    append = " ".join(filter(None, (append, extra.strip(" \t"), "bird.trial=1")))
    def conf(folder, more=""):
        return f"LABEL BIRD\n  LINUX {folder}/KERNEL\n  INITRD {folder}/INITRD\n  FDT {folder}/BOARD.DTB\n{append}{more}\n".encode()

    def put(data):
        """The file's row without its name, and its sector."""
        nonlocal free
        count = max(1, (len(data) + 1023) // 1024)
        first, free = free, free + count
        for i in range(first, free):
            for table in (reserved, reserved + sectors):
                struct.pack_into("<I", disk, table * 512 + 4 * i, i + 1 if i < free - 1 else 0xfffffff)
        at = (root + (first - 2) * 2) * 512
        disk.extend(bytes(max(0, at + count * 1024 - len(disk))))
        disk[at:at + len(data)] = data
        return first, at // 512

    def row(name, first, size, kind=0x20):
        return struct.pack("<11sB8xH4xHI", name, kind, first >> 16, first & 0xffff, size)

    # A build with both kernels: the parts beside the archive are FAST's. A kernel of the caller's own is the only one.
    kernel_given, kernel, whole = kernel is not None, (kernel or boot / "KERNEL").read_bytes(), None
    if fast is not None or not kernel_given and (boot / "FAST").is_file():
        kernel, whole = fast if fast is not None else (boot / "FAST").read_bytes(), kernel
    if not kernel or whole == b"" or start == b"":
        raise SystemExit("empty kernel or START")
    early, own = offline.apart((initrd or boot / "bird-initramfs.cpio.gz").read_bytes())
    if late is None:
        late = own
    # Linux finds its late part from the end of the file, so whatever is added comes before it.
    if late is not None and late[16:48] != hashlib.sha256(kernel).digest():
        raise SystemExit("this late code belongs to another kernel")
    if not late and not offline.belong(kernel[:64], "", None):
        raise SystemExit("this kernel needs its late code: --late")
    # Another kernel's middle part goes, and what this one's head says it needs has to be there.
    parts = runpy.run_path(str(ROOT / "tools/kernel-split/middle.py"))
    own = parts["unwrap"](early)
    if middle and not kernel_given:
        raise SystemExit("--middle goes with --kernel")
    if own and kernel_given:
        early = early[own[2]:]
    elif own:
        middle, early = early[:own[2]], early[own[2]:]
    if kernel[:16] in (offline.HALVES, offline.FRAMED):
        if not parts["pair"]["known"](kernel):
            raise SystemExit("damaged kernel")
        if not offline.belong(kernel[:64], hashlib.sha256(kernel).hexdigest(), late):
            raise SystemExit("wrong length of late code")
        if start is not None and not uboot and kernel[:16] not in start:
            raise SystemExit("START cannot unpack this kernel")
    try:
        if len(middle) != offline.middle(kernel[:64]):
            raise ValueError("this kernel needs its own middle part: --middle")
        if middle:
            found = parts["unwrap"](middle)
            mark = parts["FRAMED"] if kernel[:16] == offline.FRAMED else parts["MARK"]
            if not found or found[0][0] != mark or len(middle) != found[2]:
                raise ValueError("wrong middle part")
        archive = offline.together(middle + (early if initrd or fed else stays_on(early)), late)
        # A separate --late has not passed apart's length and digest checks yet.
        if offline.apart(archive)[1] != late:
            raise ValueError("damaged late code")
    except (ValueError, struct.error) as error:
        raise SystemExit(str(error)) from error
    build = [(b"KERNEL     ", kernel),
             (b"INITRD     ", archive),
             (b"BOARD   DTB", (boot / "dtb.img").read_bytes() if fed else device_tree((boot / "dtb.img").read_bytes()))]
    if whole:
        build[:1] = [(b"KERNEL     ", whole), (b"FAST       ", kernel)]
    rows, at = b"", 0
    if spare:
        inside = b"".join(row(name, put(data)[0], len(data)) for name, data in [*build, (b"START      ", spare)])
        rows += row(b"SPARE      ", put(inside.ljust(1024, b"\0"))[0], 0, 0x10)
        build.append((b"SPARE   CON", conf("/SPARE", " bird.spare=1")))
    try:
        named = board_tree.named(conf(""))
        if named and named != board_tree.panel(dict(build)[b"BOARD   DTB"]):
            raise ValueError("bird.panel= names another panel than the device tree")
    except ValueError as error:
        raise SystemExit(str(error)) from error
    files = [*build, (b"TRIAL   CON", conf("")), *([(b"START      ", start)] if start else [])]
    if named or archive_last:
        # The archive's chain fills several pieces of the FAT. With it last all others share the first one,
        # which has the root's, and START reads the kernel without a look at the FAT.
        files.sort(key=lambda file: file[0].startswith(b"INITRD"))
    for name, data in (*files, *([(b"UBOOT   BIN", uboot)] if uboot else [])):
        first, at = put(data)
        rows += row(name, first, len(data))
    disk[root * 512 + 32:root * 512 + 32 + len(rows)] = rows
    return release, bytes(disk), at    # it is the last file


def release_word(release, form):
    """What the clock chip's fourth word is when RELEASE wrote FORM into it (tools/system/bird-unfinished.h)."""
    name = 2166136261
    for letter in release.encode():
        name = (name ^ letter) * 16777619 & 0xffffffff
    return name & ~255 | form


@contextlib.contextmanager
def starts_whole(release):
    """While this runs START takes RELEASE's whole kernel. Then the word is what it was: with another one the build, once
    installed, would begin with its whole kernel ten times."""
    before, ours = ssh(f"devmem {FORM} 32"), f"0x{release_word(release, 0x10):08X}"
    int(before, 16)
    ssh(f"devmem {FORM} 32 {ours}; [ $(($(devmem {FORM} 32))) = $(({ours})) ]")
    try:
        yield
    finally:
        try:
            wait("", 60)
            ssh(CARD_CHECK)
            ssh(f"devmem {FORM} 32 {before}; [ $(($(devmem {FORM} 32))) = $(({before})) ]")
        except (SystemExit, subprocess.TimeoutExpired):
            print(f"Could not confirm the previous kernel choice. The original word at {FORM} was {before}. "
                  "Check the card before recovery.", file=sys.stderr)
            raise


# Where the file lies on the card, read back from the card itself. exFAT can
# give a new file several pieces: copy it until one is whole, and keep the
# broken ones until then so their places stay taken.
EXTENT = r"""
import fcntl, hashlib, os, shutil, struct
image = "%s"
def place():
    f = open(image, "rb"); size = os.fstat(f.fileno()).st_size
    block = struct.unpack("i", fcntl.ioctl(f, 2, bytes(4)))[0]
    at = [struct.unpack("i", fcntl.ioctl(f, 1, struct.pack("i", i)))[0] for i in range(-(-size // block))]
    whole = at[0] and all(b == a + 1 for a, b in zip(at, at[1:]))
    return whole, at[0] * (block // 512), os.stat(f.fileno()).st_dev, size
kept = []
for n in range(48):
    whole, first, part, size = place()
    if whole:
        break
    kept.append("%%s.%%d" %% (image, n)); os.rename(image, kept[-1])
    # All of it at once: a copy in small writes shares the room with a start's logs.
    with open(image, "wb") as new:
        os.posix_fallocate(new.fileno(), 0, size)
    with open(kept[-1], "rb") as old, open(image, "r+b") as new:
        shutil.copyfileobj(old, new, 1 << 20)
    os.sync()
for name in kept:
    os.unlink(name)
os.sync()
assert whole, "the file is in several pieces"
lba = int(open("/sys/dev/block/%%d:%%d/start" %% (os.major(part), os.minor(part))).read()) + first
raw = open("/dev/mmcblk0", "rb"); raw.seek(lba * 512)
print(lba, hashlib.sha256(raw.read(size)).hexdigest())
""" % IMAGE


def on_card(disk, again):
    """The trial's file on the card, whole and in one piece. Returns its first sector. With again, what the last trial left there
    is used when a read from the card itself gives the same bytes. Then nothing is written."""
    want, folder, found = hashlib.sha256(disk).hexdigest(), os.path.dirname(IMAGE), []
    if again:
        found = ssh(f'[ "$(stat -c %s {IMAGE} 2>/dev/null)" = {len(disk)} ] || exit 0; exec python3 -', EXTENT.encode()).split()
    if found[1:] != [want]:
        ssh(CARD_CHECK + f"mkdir -p {folder} && rm -f {IMAGE} {folder}/trial-ended && "
            f"fallocate -l {len(disk)} {IMAGE} && dd of={IMAGE} bs=64k conv=notrunc && sync", disk)
        found = ssh("python3 -", EXTENT.encode()).split()
    if found[1:] != [want]:
        raise SystemExit("the card holds other bytes than were sent")
    return int(found[0])


START = r"""set -eu
cd /run/birdjump
[ "$(devmem 0x030090b8 32)" = 0x00000000 ]
grep -q 'rg34xx-sp' /proc/device-tree/compatible
dmesg | grep -q 'All CPU(s) started at EL2'
insmod ./birdjump.ko payload=/run/birdjump/payload.bin
p=/sys/devices/system/cpu/cpufreq/policy0
echo userspace >$p/scaling_governor; echo 1008000 >$p/scaling_setspeed
for c in 1 2 3; do echo 0 >/sys/devices/system/cpu/cpu$c/online; done
[ "$(cat /sys/devices/system/cpu/online)" = 0 ]; [ "$(cat $p/scaling_cur_freq)" = 1008000 ]
sync; echo 1 >/sys/module/birdjump/parameters/armed
systemctl --no-block start reboot.target
"""

# Both ways out of a live trial must check the card, including when the Mac
# has gone away. A failed read of late code can be retried successfully and
# show up only in the final count. A slow card can mean START already gave up.
# The whole kernel deliberately starts at the low speed. The host driver
# logs under the platform device, the card layer under its alias. Include
# both slots. The third alias and 4021000.mmc belong to Wi-Fi.
CARD_ERRORS = (r"bird-late: (Linux read on .* [1-9][0-9]* errors|the card can.t be read)"
               r"|(mmc(blk)?[01]|402[02]000\.mmc:).*(error|timeout|back from 1\.8 V|no 1\.8 V|"
               r"no answer to command|restarting the controller|request already pending|no request for manual stop|"
               r"failed|couldn.t|clk err |card .*removed|card can.t be taken over|capacity change .* to 0$)"
               r"|I/O error|(exfat|ext4|fat-fs|squashfs).*(error|corrupt)")
CARD_OK = r"""
card_ok() {
    [ ! -e /run/bird-trial-hold ] || return 1
    log=$(dmesg) && [ -n "$log" ] || return 1
    printf '%s\n' "$log" | grep -iE '""" + CARD_ERRORS + r"""' >&2
    [ "$?" = 1 ] || return 1
    [ "$1" != uboot ] || return 0
    words=$(cat /proc/cmdline) && [ -n "$words" ] || return 1
    case " $words " in
        *" bird.card18=150 "*) want=00000096; mode=sdr104 ;;
        *" bird.card18=100 "*) want=00000064; mode=sdr50 ;;
        *) return 0 ;;
    esac
    chosen=/proc/device-tree/chosen
    if [ -f "$chosen/bird,boot-form" ] && [ "$(tr -d '\000' <"$chosen/bird,boot-form")" = whole ]; then
        return 0
    fi
    got=$(od -An -N4 -tx1 "$chosen/bird,card-mhz" | tr -d ' \n')
    [ "$got" = "$want" ] && grep -q "^$mode " /sys/block/mmcblk0/signal_1v8
}
"""

CHECK = r"""
if ! card_ok %s; then
    : >/run/bird-trial-hold
    echo "Card check failed. Leave the handheld running. Do not restart it." >&2
    exit 1
fi
"""
CARD_CHECK = CARD_OK + CHECK % "start"
UBOOT_CHECK = CARD_OK + CHECK % "uboot"

# Refuses when Linux's driver has the timer: then a hang would not restart.
HEALTH = r"""set -eu
b=/sys/class/power_supply/battery
u=/sys/class/power_supply/axp20x-usb
cat $b/capacity $b/voltage_now $b/present $b/health $b/charge_faults $u/online $u/present $u/health $u/voltage_now
cat /sys/class/thermal/thermal_zone*/temp | sort -n | tail -1
od -An -tx1 /storage/bird-data/Bird/state/battery-policy | tr -d ' \n'; echo
devmem 0x030090b8 32
cat $b/status
test -f /run/bird-powerstate/charge-ready || test -f /run/bird-battery-policy/ready || exit 1
test ! -e /run/bird/content-session.pid
"""


# Conditions can change after the jump. Check again in the shell that can
# restart the handheld, even if the measuring computer has gone away.
# The watchdog can still be armed here. It has its own check after disarming.
POWER_OK = r"""
power_ok() {
    readings=$(
""" + HEALTH + r"""
    ) || return 1
    echo "$readings" | awk '
        { field[NR] = $0 }
        function within(n, low, high) {
            return field[n] ~ /^[0-9]+$/ && field[n]+0 >= low && field[n]+0 <= high
        }
        END {
            exit !(NR == 13 && within(1,30,100) && within(2,3400000,4250000) &&
                   field[3] == "1" && field[4] == "Good" && field[5] == "0" &&
                   field[6] == "1" && field[7] == "1" && field[8] == "Good" &&
                   within(9,4750000,5250000) && within(10,1,65000) &&
                   field[11] == "42314600" && field[12] ~ /^0x[0-9a-fA-F]+$/ &&
                   (field[13] ~ /^(Not charging|Full|Discharging)$/ ||
                    (field[13] == "Charging" && field[1]+0 <= 70)))
        }'
}
"""

FEEDER = r"""[ -e /sys/class/watchdog/watchdog0 ] && exit 3
[ $(($(devmem 0x030090b8 32) & 1)) = 1 ] || exit 4
devmem 0x030090b0 32 0x14af
cut -d. -f1 /proc/uptime | { read -r t; echo $((t + %d)) >/run/bird-trial.new; mv /run/bird-trial.new /run/bird-trial; }
[ -e /run/bird-trial-feeds ] && exit 0
: >/run/bird-trial-feeds
cat >/run/bird-trial-feed <<'EOF'
%s
feed() { devmem 0x030090b0 32 0x14af; sleep 2; }
# Only a lease that was read and is over counts. Anything unclear keeps the last one.
lease=$(($(cut -d. -f1 /proc/uptime) + %d))
while
    now=$(cut -d. -f1 /proc/uptime); new=$(cat /run/bird-trial)
    case $new in ''|*[!0-9]*) ;; *) lease=$new ;; esac
    [ ! -e /run/bird-trial-hold ] && { [ -z "$now" ] || [ "$now" -lt "$lease" ]; }
do feed; done
# Stop the timer before leaving and keep feeding it if we cannot
# confirm that it stopped. On a fault keep the evidence in memory.
hold=0
mode=$(devmem 0x030090b8 32) && [ -n "$mode" ] && power_ok && card_ok || hold=1
devmem 0x030090b8 32 0
if [ "$hold" = 1 ] || [ "$(devmem 0x030090b8 32)" != 0x00000000 ]; then
    : >/run/bird-trial-hold
    until [ "$(devmem 0x030090b8 32)" = 0x00000000 ]; do feed; done
    exit 1
fi
# Nobody renewed the lease. Restart in order, with the timer stopped.
echo "bird-trial: not renewed, uptime $now, lease $lease, restarting" | tee /dev/kmsg >>/run/bird-data/Bird/lab/trial-ended || exit 1
systemctl --no-block start reboot.target
sleep 20
# The shutdown hangs. Leave the card written and read-only before the timer ends it.
devmem 0x030090b0 32 0x14af; devmem 0x030090b8 32 "$mode"
echo 1 >/proc/sys/kernel/sysrq; echo s >/proc/sysrq-trigger; sleep 1; echo u >/proc/sysrq-trigger
EOF
setsid sh /run/bird-trial-feed </dev/null >/dev/null 2>&1 &
""" % (FEED, POWER_OK + CARD_OK, FEED)


@contextlib.contextmanager
def fed(trial):
    """Keep renewing while something else takes its time."""
    done = threading.Event()
    renew_command = same_boot(trial) + FEEDER

    def renew():
        while not done.wait(10):
            try:
                ssh(renew_command, check=False, timeout=20)
            except subprocess.TimeoutExpired:
                pass

    ssh(renew_command)
    worker = threading.Thread(target=renew, daemon=True)
    worker.start()
    try:
        yield
    finally:
        done.set()
        worker.join()


def masked(text):
    """Leave addresses out of the record. Keep starts distinct for the clock and the report."""
    text = re.sub(r"(?i)(?<![0-9a-f])(?:[0-9a-f]{2}:){5}[0-9a-f]{2}(?![0-9a-f])", "xx:xx:xx:xx:xx:xx", text)
    return re.sub(r"(?i)(?<![0-9a-f])[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}(?![0-9a-f])",
                  lambda m: "uuid-" + hashlib.sha256(m[0].lower().encode()).hexdigest(), text)


def keep(file, command):
    file.write_text(masked(ssh(command, check=False)) + "\n")


def boot_id():
    try:
        return ssh("cat /proc/sys/kernel/random/boot_id", check=False, timeout=8)
    except subprocess.TimeoutExpired:
        return ""


def wait(previous, limit):
    end = time.time() + limit
    while time.time() < end:
        now = boot_id()
        if now and now != previous:
            return now
        time.sleep(.3)
    raise SystemExit(f"no link after {limit} s")


# What the loader left for Linux: who it was, its count of unfinished starts, and
# the counter at its first step. birdjump doesn't reset the counter, a restart does.
STARTED = r"""
import json, struct
def of(name):
    try: return open("/proc/device-tree/chosen/" + name, "rb").read()
    except OSError: return b""
ticks = of("bird,boot-ticks")
print(json.dumps(dict(loader=of("bird,boot-loader").rstrip(b"\0").decode(),
    unfinished=struct.unpack(">I", of("bird,boot-safe")[:4] or bytes(4))[0],
    entered=struct.unpack(">2Q", ticks[:16])[1] / struct.unpack(">2Q", ticks[:16])[0] if len(ticks) >= 16 else 0)))
"""


def started():
    return json.loads(ssh("python3 -", STARTED.encode()))


def uptime():
    return float(ssh("cut -d' ' -f1 /proc/uptime"))


def gate():
    ssh(CARD_CHECK)
    state = ssh(HEALTH).splitlines()
    if len(state) != 13:
        raise SystemExit("incomplete power or watchdog reading")
    battery, cell, present, health, faults, online, cable, supply, usb, heat, policy, timer, status = state
    if not (30 <= int(battery) <= 100 and 3400000 <= int(cell) <= 4250000 and 4750000 <= int(usb) <= 5250000
            and present == online == cable == "1" and health == supply == "Good" and faults == "0"
            and 0 < int(heat) <= 65000 and policy == (b"B1" + bytes((70, 0))).hex() and int(timer, 16) == 0
            and status in ("Charging", "Not charging", "Full", "Discharging") and not (int(battery) > 70 and status == "Charging")):
        raise SystemExit(f"unsafe trial conditions: {state}")
    return f"{battery} %, {int(cell)/1e6:.3f} V, USB {int(usb)/1e6:.3f} V, {status}, {int(heat)/1000:.1f} degrees"


def jump(payload, module, before=""):
    """Start PAYLOAD in place of a restart. Returns the boot it replaces and the seconds it ran."""
    ssh("mkdir -p /run/birdjump")
    script = START.replace("sync; echo 1", before + "sync; echo 1")
    for name, data in (("birdjump.ko", module), ("payload.bin", payload), ("start.sh", script.encode())):
        ssh(f"cat >/run/birdjump/{name}", data)
    working, ran = boot_id(), uptime()
    if not working:
        raise SystemExit("cannot confirm the start being replaced")
    # Writing the image itself can have cost the card its fast clock.
    gate()
    # The restart can close the link before ssh reports: 255 is not a failure.
    done = subprocess.run(for_unit(same_boot(working) + CARD_CHECK + "sh /run/birdjump/start.sh"), capture_output=True, timeout=60)
    if done.returncode not in (0, 255):
        raise SystemExit(f"start.sh failed: {done.stderr.decode(errors='replace').strip()[-400:]}")
    return working, ran


READY = """if [ -e /run/bird/boot-failed ]; then echo boot-failed
else ls /run/bird/application-contract-ready && pgrep bird-launcher; fi"""


def healthy(reply):
    fields = reply.split()
    return len(fields) == 2 and fields[0] == "/run/bird/application-contract-ready" and fields[1].isdigit()


@cache
def benchmark():
    return runpy.run_path(str(ROOT / "bird-bench.py"), run_name="bench")


def handed_over(text, helpers):
    """Other CPUs may come online even when START did all the work alone."""
    if type(helpers) is not int or helpers not in (1, 3):
        return False
    pages = b"".join(struct.pack(">2Q", cpu, 0x4bff0000 + cpu * 4096) for cpu in range(1, helpers + 1))
    return re.findall(r"^bird,held-core (.*)$", text, re.M) == [pages.hex()] and "Brought up 1 node, 4 CPUs" in text


def save_sample(path, boot, probe, image_hash=None, helpers=0):
    """Both observations must come from this chip and the same start. The
    counter keeps running across the jump, so its origin is not the jump."""
    def execute(script, timeout=30):
        return ssh("LC_ALL=C /usr/bin/python3 -B -", script.encode(), timeout=timeout)

    bench = benchmark()
    try:
        sample = bench["collect_sample"]("boot", expected_boot=boot, execute=execute)
        if probe is not None:
            clock = bench["collect_boot_clock"](execute=execute, probe=probe)
            if clock["cntfrq_hz"] != 24_000_000:
                raise ValueError("unexpected counter frequency")
            bench["pair_boot_clock"](sample, clock)
        if image_hash:
            cid = ssh("cat /sys/block/mmcblk0/device/cid")
            if not re.fullmatch("[0-9a-fA-F]{32}", cid):
                raise ValueError("missing card identity")
            # Compare the equipment across rounds without recording either identifier.
            sample["device_and_card"] = hashlib.sha256(bytes.fromhex(expected_chip() + cid)).hexdigest()
            sample["trial_image"] = image_hash
            sample["helper_cpus"] = helpers
        path.write_text(masked(json.dumps(sample, allow_nan=False)) + "\n")
    except (OSError, KeyError, ValueError) as error:
        print(f"Could not measure this start: {error}", file=sys.stderr)
        return False
    return (sample["boot_id"] == boot and sample["valid"] is True and not sample["missing"]
            and sample["systemd_state"] == "running" and sample["failed_units"] == []
            and sample["failed_autostart_steps"] == [])


def same_boot(previous):
    return '[ "$(cat /proc/sys/kernel/random/boot_id)" = ' + shlex.quote(str(previous)) + ' ] || exit 1\n'


def hold(previous):
    # The feeder sees this in memory and stops its timer. Leave the trial
    # image and the record of the failed start where they are.
    ssh(same_boot(previous) + ": >/run/bird-trial-hold")
    print("Trial failed. Leave the handheld running and read the failure record before restarting.", file=sys.stderr)
    return 1


def unexpected(current, reason):
    """An ordinary start can answer for a failed trial. Keep that start, too."""
    if not current:
        raise SystemExit("Cannot identify the current boot or leave a hold. Do not restart.")
    try:
        hold(current)
    except (SystemExit, subprocess.TimeoutExpired) as error:
        raise SystemExit(f"{reason}. Could not confirm the hold. Do not restart.") from error
    raise SystemExit(reason)


def restart(previous, stop_timer, *, uboot=False):
    # The firmware can hang if it resets with the watchdog running. The
    # command may close its own link. Only a new boot proves it ran.
    command = same_boot(previous) + POWER_OK + """
power_ok || {
    : >/run/bird-trial-hold
    echo "Power check failed. Leave the handheld running." >&2
    exit 1
}
""" + (UBOOT_CHECK if uboot else CARD_CHECK)
    if stop_timer:
        command += 'devmem 0x030090b8 32 0 || { : >/run/bird-trial-hold; exit 1; }\n'
    command += """[ "$(devmem 0x030090b8 32)" = 0x00000000 ] || {
    : >/run/bird-trial-hold
    echo "Watchdog did not stop" >&2
    exit 1
}
systemctl --no-block start reboot.target"""
    ssh(command, closing=True)
    return wait(previous, 90)


def own_build(args, payload, module, selected):
    """The card's own build, by an exact bird-boot, or by the U-Boot behind it."""
    back = args.way_back is not None and not args.start
    rounds = 1 if back else args.times
    for number in range(1, rounds + 1):
        state = gate()
        # The count bird-boot finds after a start that never said it runs.
        working, ran = jump(payload, module, "devmem 0x07000118 32 0x42534601\n" if back else "")
        now = wait(working, 120 if args.ends == "restart" else 60)
        how = started()
        name = "way-back" if back else f"start-{number:02}"
        want = ("", 1) if back or args.ends == "restart" else (("", 0) if args.ends == "uboot" else ("bird-boot 1", 0))
        if args.ends == "restart":
            if how["entered"] >= ran:
                unexpected(now, f"{name}: START ran: {how}")
        elif args.ends == "uboot":
            pass    # no mark of its own, and the uptime starts again either way
        elif how["entered"] < ran:
            unexpected(now, f"{name}: the card's own loader answered, the trial restarted: {how}")
        if how["loader"] != want[0] or args.ends != "uboot" and how["unfinished"] != want[1]:
            unexpected(now, f"{name}: another loader started it: {how}")
        if ssh("sed -n 's/.*bird_release=\\([^ ]*\\).*/\\1/p' /proc/cmdline") != selected:
            unexpected(now, f"{name}: another build came up")
        words = ssh("cat /proc/cmdline").split()
        if args.start and ("bird.spare=1" in words, "bird.trial=1" in words) != (args.ends == "spare", args.ends in ("start", "spare")):
            unexpected(now, f"{name}: another selector was taken: {words}")
        for _ in range(60):
            ready = ssh(READY, check=False)
            if "application-contract-ready" in ready or "boot-failed" in ready:
                break
            time.sleep(.5)
        fine = healthy(ready)
        time.sleep(5)    # what comes after ready is part of the start
        current = boot_id()
        if current != now:
            unexpected(current, f"{name}: it restarted by itself")
        log = ssh("dmesg; cat /run/bird/log/init", check=False)
        (args.out / f"{name}.txt").write_text(masked(json.dumps(how) + "\n" + log) + "\n")
        fine = save_sample(args.out / f"{name}.json", now, args.probe) and fine
        # A deliberate handoff to U-Boot does not ask the card for a faster clock.
        ssh(CARD_CHECK if how["loader"] else UBOOT_CHECK)
        print(f"{name}: {'ready' if fine else 'NOT READY'}, before it {state}", flush=True)
        if not fine:
            return hold(now)
    current = restart(now, False, uboot=not how["loader"])
    # The counter starts again with a real restart. The card's loader may be either.
    how = started()
    if how["entered"] > 5 or how["unfinished"]:
        unexpected(current, f"the ordinary restart was not clean: {how}")
    print("trial passed and restarted as usual")
    return 0


def run_trial(args, payload, module, release, selected, kind):
    """The build in the trial's file, once. kind: which of two kernels START has to say it took."""
    stops = "rdinit=/none" in args.append.split()
    working, _ = jump(payload, module)
    begin = time.time()
    running = lambda: ssh("sed -n 's/.*bird_release=\\([^ ]*\\).*/\\1/p' /proc/cmdline")
    trialled = lambda: "bird.trial=1" in ssh("cat /proc/cmdline").split()
    if stops:
        current = wait(working, 60)
        took = time.time() - begin
        if trialled() or running() != selected:
            unexpected(current, "the card's own build did not come back")
        # Sooner than the timer means the trial never got as far as hanging.
        # With its own archive, /none is a program: check/restart-init.c.
        if took < 16 and not args.initrd:
            unexpected(current, f"back after {took:.0f} s, before the watchdog could have fired")
        print(f"stopped before mounting and not fed: back in {selected} {took:.0f} s after the start")
    else:
        trial = wait(working, 120)    # check/stress.h of bird-boot takes about a minute
        found = running()
        if found != release or not trialled():
            unexpected(trial, f"{found} answered instead: the trial did not come up")
        print(f"{release} answered after {time.time() - begin:.0f} s")
        took = ssh("tr -d '\\0' </proc/device-tree/chosen/bird,boot-form") if kind else None
        if took != kind:
            print(f"START took the {took or 'other'} kernel, not the {kind} one")
    if stops:
        pass
    elif args.hang:
        current = wait(trial, 90)
        took = time.time() - begin
        if trialled() or running() != selected:
            unexpected(current, "restarted into another build")
        print(f"not fed: back in {selected} {took:.0f} s after the start")
    else:
        feed = (lambda: None) if args.linux_dog else lambda: ssh(same_boot(trial) + FEEDER)
        feed()
        end = time.time() + args.minutes * 60
        while time.time() < end:
            current = boot_id()
            if current != trial:
                unexpected(current, "the trial restarted")
            feed()
            time.sleep(10)
        with contextlib.nullcontext() if args.linux_dog else fed(trial):
            keep(args.out / "trial.txt", "dmesg; cat /run/bird/log/init; ps; cd /proc/device-tree/chosen; "
                 "for f in bird,*; do echo $f $(od -An -v -tx1 $f | tr -d ' \\n'); done")
            cores = not args.helpers or handed_over((args.out / "trial.txt").read_text(), args.helpers)
            if not cores:
                print(f"missing handoff from START with {args.helpers} helper CPUs", file=sys.stderr)
            measured = not args.sample or save_sample(args.out / "sample.json", trial, args.probe, args.image_hash, args.helpers)
            good = healthy(ssh(READY, check=False)) and took == kind and measured and cores
            if good and args.check:
                good = subprocess.run(for_unit(same_boot(trial) + args.check)).returncode == 0
                # A check that ends in a restart: the working build is up, and must not be restarted once more.
                current = wait("", 120)
                if current != trial:
                    unexpected(current, "the trial restarted")
            ssh(CARD_CHECK)
            if not good:
                return hold(trial)
        # With --linux-dog too, a program that died while it held the watchdog leaves it running.
        current = restart(trial, True)
        if trialled() or running() != selected:
            unexpected(current, "restarted into another build")
        print(f"trial passed and back in {selected}")
    ssh(CARD_CHECK)
    left = ssh(f"cat {os.path.dirname(IMAGE)}/trial-ended 2>/dev/null; rm -f {os.path.dirname(IMAGE)}/trial-ended", check=False)
    if left:
        print(left)
    if not args.keep:
        ssh(f"rm -f {IMAGE}; rmdir {os.path.dirname(IMAGE)} 2>/dev/null; sync", check=False)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("boot", type=Path)
    parser.add_argument("payload", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--hang", action="store_true", help="never feed: the restart must come by itself")
    parser.add_argument("--check", help="shell command that must pass in the trial")
    parser.add_argument("--minutes", type=float, default=2, help="how long the trial has to stay healthy")
    parser.add_argument("--kernel", type=Path, help="start this kernel instead of BOOT's")
    parser.add_argument("--initrd", type=Path, help="start with this early archive instead of BOOT's")
    parser.add_argument("--fast", type=Path, help="the split kernel beside --kernel, for a trial of both")
    parser.add_argument("--late", type=Path, help="late code of --kernel, to put behind the early archive")
    parser.add_argument("--middle", type=Path, help="middle part of --kernel, to put in front of the early archive")
    parser.add_argument("--start", type=Path, help="the START of a bird-boot in two parts")
    parser.add_argument("--whole", action="store_true", help="start the whole kernel of a build with both")
    parser.add_argument("--spare", type=Path, help="the START of a second build, which a damaged --start has to lead to")
    parser.add_argument("--ends", choices=("start", "uboot", "spare", "restart"), default="start",
                        help="with --way-back and --start: who has to start the card's own build. START, U-Boot because START is bad, "
                             "START of --spare, or the card's own loader after the watchdog")
    parser.add_argument("--append", default="", help="kernel arguments added after the selector's")
    parser.add_argument("--archive-last", action="store_true", help="put the archive last, as with a named panel")
    parser.add_argument("--expect-image", metavar="SHA256", help="check the trial FAT image before contacting the handheld")
    parser.add_argument("--linux-dog", action="store_true", help="leave the watchdog to Linux, as in an ordinary start")
    parser.add_argument("--keep", action="store_true", help="leave the trial's file on the card, the caller takes it away")
    parser.add_argument("--sample", action="store_true", help="keep bird-bench's boot and clock samples together")
    parser.add_argument("--installed", action="store_true", help="an exact bird-boot starts the card's own build")
    parser.add_argument("--times", type=int, default=1, help="how often, with --installed or --start and --way-back")
    parser.add_argument("--way-back", type=Path, metavar="UBOOT_BIN", help="bird-boot has to hand over to this U-Boot")
    args = parser.parse_args()
    if args.times < 1:
        parser.error("--times must be positive")
    module = Path(os.environ.get("BIRDJUMP_KO", HERE / "birdjump.ko")).read_bytes()
    payload = args.payload.read_bytes()
    if args.installed:
        # In two parts the name is in START, which lies beside the card's kernel: package.py's join.
        # own_build still wants that name from every start.
        if LBA in payload or (b"bird-boot 1\0" in payload) == (b"bird.start=1" in payload):
            raise SystemExit("not the bird-boot of a loader file")
    elif payload.count(LBA) != 1 or b"bird-harness-watchdog-kept" not in payload:
        raise SystemExit("not a trial payload")
    own = args.installed or args.way_back is not None
    if args.archive_last and own:
        raise SystemExit("--archive-last is for a trial image")
    if args.expect_image is not None and own:
        raise SystemExit("--expect-image is for a trial image")
    if own and (args.installed and args.way_back or args.hang or args.kernel or args.fast or args.initrd or args.late or args.middle or args.append and not args.start):
        raise SystemExit("--installed and --way-back start the card's own build as it is")
    if (args.ends != "start" or args.spare) and not (args.way_back and args.start) or (args.ends == "spare") != bool(args.spare):
        raise SystemExit("--ends goes with --way-back and --start, and spare with --spare")
    both = bool(args.fast or not args.kernel and (args.boot / "FAST").is_file())
    if args.fast and not (args.kernel and args.late):
        raise SystemExit("--fast is one of two kernels: it needs --kernel, the whole one, and its own --late")
    start = args.start.read_bytes() if args.start else None
    if both and (start or not own) and not (start and FORM_KNOWN in start):
        raise SystemExit("this build has both kernels: --start needs a START that knows so")
    if args.whole and (not both or own):
        raise SystemExit("--whole is for a trial of a build with both kernels")
    if args.linux_dog and (own or args.hang):
        raise SystemExit("--linux-dog is for a plain trial")
    if args.way_back and payload.count(UBOOT) != 1:
        raise SystemExit("this payload has no way back: make it with a U-Boot")
    release, disk, uboot_at = image(args.boot, args.kernel, args.append, args.initrd,
                                    args.way_back.read_bytes() if args.way_back else None,
                                    start,
                                    args.spare.read_bytes() if args.spare else None, own or args.linux_dog,
                                    args.late.read_bytes() if args.late else None, args.middle.read_bytes() if args.middle else b"",
                                    args.fast.read_bytes() if args.fast else None, archive_last=args.archive_last)
    args.image_hash = hashlib.sha256(disk).hexdigest() if args.sample or args.expect_image is not None else None
    if args.expect_image is not None and args.expect_image != args.image_hash:
        raise SystemExit(f"trial image differs from --expect-image (made {args.image_hash})")
    args.helpers = 0
    if start and not args.whole and not own:
        if offline.FRAMED in start:
            args.helpers = 3
        elif offline.HALVES in start:
            args.helpers = 1
    stops = "rdinit=/none" in args.append.split()
    if stops and not args.hang:
        raise SystemExit("rdinit=/none never answers: it is for --hang")
    if os.environ.get("BIRD_USB_SLOT") not in tuple("0123456789"):
        raise SystemExit("name the unit: BIRD_USB_SLOT is the digit in Bird/dev/usb-slot on its card")
    # Check the host compiler before touching the card. Run the probe only
    # after the menu and applications have already recorded their times.
    args.probe = benchmark()["build_clock_probe"]() if args.sample else None
    selected = ssh("sed -n 's/.*bird_release=\\([^ ]*\\).*/\\1/p' /flash/extlinux/extlinux.conf")
    if own and selected != release:
        raise SystemExit("BOOT is not the build the card selects")
    if not own and selected == release and not (args.kernel or args.initrd or args.append):
        raise SystemExit("the card already selects this build: a restart would not leave it")
    files = ["KERNEL", *(["FAST"] if both and not args.fast else []), "bird-initramfs.cpio.gz", "deploy-manifest.tsv"]
    same = f"cd /flash/bird-releases/{shlex.quote(release)} && sha256sum {' '.join(files)}"
    ours = subprocess.check_output(["shasum", "-a", "256", *files],
                                   cwd=args.boot, text=True).split()
    if ssh(same).split() != ours:
        raise SystemExit("the build on the card is another one")
    args.out.mkdir(parents=True)
    print("Before the trial:", gate(), flush=True)
    keep(args.out / "before.txt", "dmesg; cat /run/bird/log/init")
    if args.installed:
        return own_build(args, payload, module, selected)

    lba = on_card(disk, args.keep)
    payload = payload.replace(LBA, b"bird_fat_lba=%08x" % lba)
    if args.way_back:
        payload = payload.replace(UBOOT, b"bird_uboot_at=%08x" % (lba + uboot_at))
        status = own_build(args, payload, module, selected)
        if status:
            return status
        ssh(CARD_CHECK)
        ssh(f"rm -f {IMAGE}; rmdir {os.path.dirname(IMAGE)} 2>/dev/null; sync", check=False)
        return status
    with starts_whole(release) if args.whole else contextlib.nullcontext():
        status = run_trial(args, payload, module, release, selected, ("whole" if args.whole else "fast") if both else None)
    if not status and args.sample and not args.hang:
        (args.out / "good").touch()
    return status


if __name__ == "__main__":
    sys.exit(main())
