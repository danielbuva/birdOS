#!/usr/bin/env python3
"""Starts and power-offs around the charger start (docs/CHARGER_START.md) in a
guest, with Start on charger on (no file, as after an update), off, and off with
the empty battery's switch built in (docs/LOW_BATTERY.md).

Usage: check-charger-start-guest.py IMAGE BUSYBOX

IMAGE is an arm64 kernel with PL011, PCI SDHCI, FAT, inotify and cgroups built
in (the update guests' guest-Image lacks the last two), BUSYBOX a static arm64
one. Real bird-init as PID 1, bird-powerstate, bird-suspend.sh and bird-standby, for AArch64. The battery,
the cable, the power chip's record and the panel are plain files in the guest:
no charger, chip or screen is emulated, and the menu is not started. The
wrapper's pinned stock provider is replaced by a stand-in with its own digest,
in the disposable copy only. Needs aarch64-linux-gnu-gcc, qemu-system-aarch64,
clang, lld, llvm-readelf, mkfs.vfat, mtype and cpio; exits 77 without.
"""
import hashlib, os, re, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CC = os.environ.get("CC", "aarch64-linux-gnu-gcc")
TOOLS = (CC, "qemu-system-aarch64", "clang", "ld.lld", "llvm-readelf", "mkfs.vfat", "mtype", "cpio")
MARK = "/bird-data/Bird/state/charger-start"  # on the disk mounted at /storage

TABLE = r'''
#define ARGV(...) ((const char *const[]){ __VA_ARGS__, NULL })
static const char *const common_env[] = { "PATH=/usr/bin:/bin", NULL };
static const struct { const char *what, *where, *type, *opts; unsigned long flags; } mounts[] = { { 0 } };
static const struct { const char *path; mode_t mode; unsigned uid, gid; } directories[] = {
    { "/run", 0755, 0, 0 }, { "/run/bird", 0700, 0, 0 }, { "/run/bird/log", 0750, 0, 0 },
    { "/run/bird-powerstate", 0700, 0, 0 } };
static const struct { const char *path; unsigned major, minor; mode_t mode; } nodes[] = { { "/dev/uhid", 10, 239, 0600 } };
static const struct { const char *path, *target; } links[] = { { "/run/var-run", "run" } };
static const struct { const char *file, *value; } sysctls[] = { { 0 } };
static const struct { const char *where, *options; } overlays[] = { { 0 } };
static const struct service services[] = {
    { .name = "bird-powerstate", .kind = SIMPLE,
      .argv = ARGV("/flash/bird/bird-powerstate", "--charge-policy"),
      .restart = ON_FAILURE, .restart_ms = 1000 }, /* as in bird-init.h */
    { .name = "driver", .kind = SIMPLE, .argv = ARGV("/driver") },
};
'''

# Runs before bird-init: the disk and the files that stand for hardware.
INIT = r'''#!/usr/bin/busybox sh
b=/usr/bin/busybox
$b mount -t proc proc /proc
$b mount -t sysfs sys /sys
$b mount -t devtmpfs dev /dev
for i in 1 2 3 4 5 6 7 8 9 10; do [ -b /dev/mmcblk0 ] && break; $b sleep 0.2; done
$b mount -t vfat /dev/mmcblk0 /storage || echo GUEST-NO-DISK >/dev/console
$b mkdir -p /storage/bird-data/Bird/log /storage/bird-data/Bird/state
read -r cmdline </proc/cmdline
case $cmdline in
*plug=off*) echo off >/storage/bird-data/Bird/state/plug-in ;;
*plug=on*) echo on >/storage/bird-data/Bird/state/plug-in ;;
esac
reason=${cmdline##*reason=}; reason=${reason%% *}
cable=${cmdline##*cable=}; cable=${cable%% *}
capacity=45; status=Charging; cell=3900000
case $cmdline in *battery=empty*) capacity=4; status=Discharging; cell=3250000 ;; esac
case $cmdline in *battery=flat-charging*) capacity=4; cell=3600000 ;; esac
$b mount -t tmpfs fake /sys/class
$b mount -t tmpfs fake /sys/bus
put() { $b mkdir -p "${1%/*}"; echo "$2" >"$1"; }
S=/sys/class/power_supply
put $S/axp20x-usb/online $cable
put $S/axp20x-usb/health Good
put $S/axp20x-usb/input_current_limit 500000
put $S/axp20x-usb/voltage_now 5000000
put $S/battery/capacity $capacity
put $S/battery/status $status
put $S/battery/present 1
put $S/battery/health Good
put $S/battery/charge_behaviour '[auto] inhibit-charge'
put $S/battery/charge_faults 0
put $S/battery/voltage_max 4200000
put $S/battery/voltage_now $cell
P=/sys/class/backlight/backlight
put $P/brightness 50
put $P/max_brightness 100
put $P/bl_power 0
put /sys/class/leds/green:power/brightness 1
put /sys/class/leds/red:status/brightness 0
put /sys/bus/i2c/devices/0-0034/power_reason "on 0x$reason off 0x02 fault 0x00"
exec /usr/sbin/bird-init
'''

DRIVER = r'''#!/usr/bin/busybox sh
b=/usr/bin/busybox
exec >/dev/console 2>&1
read -r cmdline </proc/cmdline
end=${cmdline##*end=}; end=${end%% *}
$b sleep 9
mark=no; [ -e /storage/bird-data/Bird/state/charger-start ] && mark=yes
standby=no; for p in /proc/[0-9]*; do
    read -r name <$p/comm 2>/dev/null && [ "$name" = bird-standby ] && standby=yes
done
read -r panel </sys/class/backlight/backlight/bl_power
group=-
for p in /proc/[0-9]*; do
    read -r name <$p/comm 2>/dev/null && [ "$name" = bird-standby ] && read -r group <$p/cgroup
done
echo "GUEST-STATE mark=$mark standby=$standby panel=$panel"
echo "GUEST-GROUP $group"
read -r up _ </proc/uptime
echo "GUEST-END $end at=$up"
case $end in
    unplug) echo 0 >/sys/class/power_supply/axp20x-usb/online ;;
    poweroff) /usr/bin/systemctl --no-block poweroff ;;
    reboot) /usr/bin/systemctl --no-block reboot ;;
    crash)
        for p in /proc/[0-9]*; do
            read -r name <$p/comm 2>/dev/null && [ "$name" = bird-powerstate ] && $b kill -9 ${p#/proc/}
        done
        $b sleep 3
        alive=no; for p in /proc/[0-9]*; do
            read -r name <$p/comm 2>/dev/null && [ "$name" = bird-standby ] && alive=yes
        done
        echo "GUEST-AFTER standby=$alive"
        echo 0 >/sys/class/power_supply/axp20x-usb/online ;;
    wait) ;;  # the guest switches itself off
    charged)  # charged past 10 % on a good cable, which then comes out
        echo 11 >/sys/class/power_supply/battery/capacity
        echo 3750000 >/sys/class/power_supply/battery/voltage_now
        echo 0 >/sys/class/power_supply/axp20x-usb/online
        echo Discharging >/sys/class/power_supply/battery/status
        # No driver here to say so: bird-init starts bird-powerstate again, which reads it.
        for p in /proc/[0-9]*; do
            read -r name <$p/comm 2>/dev/null && [ "$name" = bird-powerstate ] && $b kill -9 ${p#/proc/}
        done
        $b sleep 8
        echo "GUEST-MARK $($b cat /storage/bird-data/Bird/state/charger-start)"
        /usr/bin/systemctl --no-block poweroff ;;
    kill-saving)
        # A game is running; its exit and its save are the scripts below.
        echo 999 >/run/bird/content-session.pid
        i=0; while [ ! -e /run/guest-saving ] && [ $i -lt 100 ]; do i=$((i+1)); $b sleep 1; done
        for p in /proc/[0-9]*; do
            read -r name <$p/comm 2>/dev/null && [ "$name" = bird-powerstate ] && $b kill -9 ${p#/proc/}
        done
        echo GUEST-KILLED ;;
    press)
        /flash/bird/bird-suspend.sh power
        $b sleep 2
        read -r panel </sys/class/backlight/backlight/bl_power
        echo "GUEST-WOKEN panel=$panel"
        /usr/bin/systemctl --no-block poweroff ;;
esac
$b sleep 120
'''


def run(*args, **kw):
    return subprocess.run([str(a) for a in args], check=True, **kw)


def build(tmp, busybox, empty=0):
    """An initramfs with the programs, the empty battery's switch at `empty`."""
    work = tmp / f"build{empty}"
    root = work / "root"
    for d in ("usr/bin", "usr/sbin", "flash/bird", "proc", "sys", "dev", "run", "storage", "bin", "tmp"):
        (root / d).mkdir(parents=True)
    tree = work / "tree"  # the build script takes its sources from beside itself
    launcher = tree / "launcher"
    shutil.copytree(ROOT / "launcher", launcher)
    (tree / "kernel/rocknix").mkdir(parents=True)
    shutil.copy(ROOT / "kernel/rocknix/build-bird-local-binary.sh", tree / "kernel/rocknix")
    header = launcher / "bird-battery-empty.h"
    header.write_text(header.read_text().replace("#define BIRD_BATTERY_EMPTY 0 ", f"#define BIRD_BATTERY_EMPTY {empty} "))
    assert f"#define BIRD_BATTERY_EMPTY {empty} " in header.read_text()

    (work / "table.h").write_text(TABLE)
    flags = ["-static", "-O2", "-std=gnu11", f"-I{launcher}", f"-I{ROOT}/tools/system"]
    strict = flags + ["-Wall", "-Wextra", "-Werror", "-Wno-missing-field-initializers"]
    run(CC, *strict, f'-DBIRD_INIT_TABLE="{work / "table.h"}"', "-o", root / "usr/sbin/bird-init",
        ROOT / "tools/system/bird-init.c")
    run(CC, *strict, "-o", root / "usr/bin/bird-standby", ROOT / "tools/system/bird-standby.c")
    env = dict(os.environ, CLANG=shutil.which("clang"), LLD=shutil.which("ld.lld"),
               READELF=shutil.which("llvm-readelf"))
    run("sh", tree / "kernel/rocknix/build-bird-local-binary.sh", "--build", "bird-powerstate",
        "--object", work / "power.o", "--output", root / "flash/bird/bird-powerstate", env=env)

    shutil.copy(busybox, root / "usr/bin/busybox")
    (root / "bin/sh").symlink_to("../usr/bin/busybox")
    (root / "usr/bin/systemctl").symlink_to("../sbin/bird-init")
    for name, text in (("init", INIT), ("driver", DRIVER)):
        (root / name).write_text(text)
    provider = "#!/bin/sh\n# stands for the stock provider\n"
    (root / "usr/bin/rocknix-fake-suspend").write_text(provider)
    wrapper = (ROOT / "kernel/rocknix/stock-root/bird-suspend.sh").read_text()
    wrapper, n = re.subn(r"^stock_sha=\w+", "stock_sha=" + hashlib.sha256(provider.encode()).hexdigest(),
                         wrapper, flags=re.M)
    assert n == 1
    (root / "flash/bird/bird-suspend.sh").write_text(wrapper)
    (root / "usr/bin/bird-gain").write_text("#!/bin/sh\n[ \"$1\" != audible ] || printf 'sink'\n")
    for f in ("init", "driver", "usr/bin/rocknix-fake-suspend", "usr/bin/bird-gain",
              "flash/bird/bird-suspend.sh", "usr/bin/busybox"):
        (root / f).chmod(0o755)
    for f, text in (("flash/bird/bird-fixed-control-exit.sh",
                     "echo GUEST-EXIT >/dev/console\n/usr/bin/busybox rm /run/bird/content-session.pid\n"),
                    ("usr/bin/bird-scope", "[ \"$1\" = save ] || exit 0\nread -r c </proc/cmdline\ncase $c in *end=kill-saving*) ;; *) exit 0 ;; esac\n"
                     "echo GUEST-SAVE-START >/dev/console\n: >/run/guest-saving\n"
                     "/usr/bin/busybox sleep 8\necho GUEST-SAVE-END >/dev/console\n")):
        (root / f).write_text("#!/bin/sh\n" + text)
        (root / f).chmod(0o755)
    names = run("find", ".", cwd=root, capture_output=True).stdout
    with open(work / "initrd", "wb") as out:
        run("cpio", "--quiet", "-o", "-H", "newc", "-R", "0:0", cwd=root, input=names, stdout=out)
    return work / "initrd"


def disk(tmp, name):
    path = tmp / name
    with open(path, "wb") as f:
        f.truncate(64 << 20)
    run("mkfs.vfat", "-F", "32", path, stdout=subprocess.DEVNULL)
    return path


def mark(path):
    """The mark on the card: None, or what is in it."""
    out = subprocess.run(["mtype", "-i", str(path), f"::{MARK}"], capture_output=True, text=True)
    return out.stdout if not out.returncode else None


def start(tmp, image, initrd, card, reason, end, cable=1, more=""):
    qemu = subprocess.Popen(
        ["qemu-system-aarch64", "-machine", "virt", "-cpu", "cortex-a53", "-smp", "2", "-m", "512",
         "-display", "none", "-serial", "stdio", "-monitor", "none", "-nic", "none", "-no-reboot",
         "-drive", f"file={card},format=raw,if=none,id=d", "-device", "sdhci-pci", "-device", "sd-card,drive=d",
         "-kernel", str(image), "-initrd", str(initrd), "-append",
         f"console=ttyAMA0 rdinit=/init reason={reason} cable={cable} end={end} {more}"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    stop = threading.Timer(150, qemu.kill)
    stop.start()
    text, told, down = "", None, None
    for raw in qemu.stdout:  # our own clock: a guest kernel need not print times
        line = raw.decode(errors="replace").replace("\r", "")
        text += line
        if line.startswith("GUEST-END "):
            told = time.monotonic()
        found = re.search(r"reboot: (Power down|Restarting)", line)
        if found:
            down = found.group(1), time.monotonic()
    qemu.wait()
    stop.cancel()
    state = re.search(r"GUEST-STATE mark=(\w+) standby=(\w+) panel=(\w+)", text)
    assert state and told and down, text[-4000:]
    return dict(text=text, state=state.groups(), way_out=down[1] - told, how=down[0])


def check(tmp, image, initrd, off):
    dark, awake = ("yes", "yes", "4"), ("no", "no", "0")
    row, plug = ("off", "plug=off") if off else ("on", "")
    marked = ("yes", "no", "0")  # a cable start with the row on: only the mark

    def one(name, reason, end, card=None, want=awake, cable=1, more=plug):
        card = card or disk(tmp, f"{row}-" + re.sub(r"\W+", "-", name))
        r = start(tmp, image, initrd, card, reason, end, cable, more)
        assert r["state"] == want, (name, r["state"], r["text"][-4000:])
        assert r["way_out"] < 20, (name, r["way_out"], r["text"][-4000:])
        print(f"ok - row {row}: {name} (mark/standby/panel {'/'.join(r['state'])}, "
              f"{r['way_out']:.1f} s from the driver's word to {r['how'].lower()})", flush=True)
        return card, r

    if not off:
        card, _ = one("a cable start is an ordinary one", "04", "poweroff", want=marked)
        assert mark(card) is None
        one("the same with on chosen", "04", "poweroff", more="plug=on", want=marked)
        card, _ = one("a cable start, then restart", "04", "reboot", want=marked)
        assert mark(card) == "r\n", mark(card)
        one("turned off before that restart, it is still an ordinary one", "04", "poweroff",
            card=card, more="plug=off", want=marked)
        card, r = one("a button start", "01", "reboot")
        assert mark(card) is None and r["how"] == "Restarting"
        return
    card, r = one("cable start, then unplugged", "04", "unplug", want=dark)
    assert r["how"] == "Power down" and r["way_out"] >= 9 and mark(card) is None, (r["how"], r["way_out"], mark(card))
    assert "GUEST-GROUP 0::/\n" in r["text"], r["text"][-4000:]
    card, r = one("cable start, then shut down while asleep", "04", "poweroff", want=dark)
    assert mark(card) is None
    one("the next cable start is one again", "04", "poweroff", card=card, want=dark)
    card, r = one("cable start, then restart", "04", "reboot", want=dark)
    assert mark(card) == "r\n" and r["how"] == "Restarting", mark(card)
    one("the start after that restart is ordinary", "04", "poweroff", card=card,
        want=("yes", "no", "0"))
    assert mark(card) is None
    card, r = one("cable start, then Power", "04", "press", want=dark)
    assert "GUEST-WOKEN panel=0" in r["text"] and mark(card) is None
    card, r = one("bird-powerstate killed while asleep, then unplugged", "04", "crash", want=dark)
    assert "GUEST-AFTER standby=yes" in r["text"] and r["how"] == "Power down", r["text"][-4000:]
    one("the button with the cable", "05", "poweroff")
    one("a button start", "01", "poweroff")


def check_empty(tmp, image, initrd):
    """Nearly empty on a weak cable, the row off and the empty battery's switch on. The cable starts it and the
    empty battery switches it off; the chip would then start it again."""
    card = disk(tmp, "both")

    def one(name, want, end="wait", more="battery=empty"):
        r = start(tmp, image, initrd, card, "04", end, 1, more + " plug=off")
        assert r["state"] == want and r["how"] == "Power down", (name, r["state"], r["text"][-4000:])
        print(f"ok - row off, empty battery on: {name} (mark/standby/panel {'/'.join(r['state'])}, "
              f"off after {r['way_out']:.0f} s more, mark {mark(card)!r})", flush=True)

    one("nearly empty on a weak cable: dark, then off", ("yes", "yes", "4"))
    assert mark(card) == "e\n", mark(card)
    for again in ("the start after it is ordinary and switches off again", "and the one after that"):
        one(again, ("yes", "no", "0"))
        assert mark(card) == "e\n", mark(card)
    one("a good battery, shut down by hand, clears it", ("yes", "no", "0"), "poweroff", "")
    assert mark(card) is None, mark(card)
    one("the next cable start goes dark again", ("yes", "yes", "4"), "poweroff", "")

    def other(name, reason, end, cable, more, want):
        card = disk(tmp, "both-" + re.sub(r"\W+", "-", name))
        r = start(tmp, image, initrd, card, reason, end, cable, more + " plug=off")
        assert r["state"] == want and r["how"] == "Power down", (name, r["state"], r["text"][-4000:])
        print(f"ok - row off, empty battery on: {name} (mark/standby/panel {'/'.join(r['state'])}, mark {mark(card)!r})", flush=True)
        return card, r

    # A weak cable that reads 0 at an ordinary start's power off: dark and ordinary
    # starts would alternate without the guard.
    card = disk(tmp, "alternate")
    for name, cable, want in (("weak cable: dark", 1, ("yes", "yes", "4")),
                              ("then ordinary, the cable read as 0", 0, ("yes", "no", "0")),
                              ("still ordinary after that", 1, ("yes", "no", "0"))):
        r = start(tmp, image, initrd, card, "04", "wait", cable, "battery=empty plug=off")
        assert r["state"] == want and r["how"] == "Power down" and mark(card) == "e\n", (name, r["state"], mark(card))
        print(f"ok - row off, empty battery on: {name} (mark/standby/panel {'/'.join(r['state'])}, mark {mark(card)!r})", flush=True)
    # A reading above 10 % ends the guard. A restart then writes "r", which it would not over a guard.
    r = start(tmp, image, initrd, card, "01", "reboot", 0, "plug=off")
    assert r["how"] == "Restarting" and mark(card) == "r\n", (mark(card), r["text"][-3000:])
    print("ok - row off, empty battery on: charged past 10 %: the guard is gone")

    # Really flat, with the guard: a good cable charges it past 10 % and comes out.
    card = disk(tmp, "recharged")
    other_start = start(tmp, image, initrd, card, "04", "wait", 1, "battery=empty plug=off")
    assert mark(card) == "e\n", mark(card)
    r = start(tmp, image, initrd, card, "04", "charged", 1, "battery=flat-charging plug=off")
    assert r["state"][1:] == ("no", "0") and "GUEST-MARK c" in r["text"], r["text"][-3000:]
    assert r["how"] == "Power down" and mark(card) is None, mark(card)
    r = start(tmp, image, initrd, card, "01", "poweroff", 0, "plug=off")
    assert r["state"] == ("no", "no", "0") and mark(card) is None, (r["state"], mark(card))
    print("ok - row off, empty battery on: flat, charged past 10 %, cable out: the guard goes, the button start is ordinary")

    card, _ = other("played until empty, no cable: off and no mark", "01", "wait", 0, "battery=empty",
                    ("no", "no", "0"))
    assert mark(card) is None, mark(card)
    one("the charger an hour later goes dark", ("yes", "yes", "4"), "poweroff", "")
    card, _ = other("dark and empty, the cable reads 0 at the end", "04", "unplug", 1, "battery=empty",
                    ("yes", "yes", "4"))
    assert mark(card) == "e\n", mark(card)
    card, r = other("bird-powerstate killed during the empty save", "01", "kill-saving", 0,
                    "battery=empty", ("no", "no", "0"))
    text = r["text"]
    assert text.index("GUEST-EXIT") < text.index("GUEST-SAVE-START") < text.index("GUEST-KILLED") < text.index("GUEST-SAVE-END"), text[-4000:]
    assert text.count("GUEST-EXIT") == 1 and text.count("GUEST-SAVE-END") == 1, text[-4000:]


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    missing = [t for t in TOOLS if not shutil.which(t)]
    if missing:
        print("SKIP: needs " + " ".join(missing))
        sys.exit(77)
    image, busybox = (Path(a).resolve() for a in sys.argv[1:])
    with tempfile.TemporaryDirectory(prefix="bird-charger-guest.") as name:
        tmp = Path(name)
        initrd = build(tmp, busybox)
        for off in (0, 1):
            check(tmp, image, initrd, off)
        check_empty(tmp, image, build(tmp, busybox, 1))


if __name__ == "__main__":
    main()
