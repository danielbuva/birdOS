#!/usr/bin/env python3
"""Compare real ARM64 PID1 dispatchers with no card or SYSTEM attached.

Use the normal generated shell prefix and (with --storage-anchor) its exact
boot-step body. A stand-in menu opens a disposable tmpfs, holds its descriptor
through the real mount move, and exercises readiness/failure with the small /init and with
the shell's. The archive is in one part here: tools/cloud/check-bird-boot.py with IN_TWO has two.
The complete card/SYSTEM boot and device acceptance remain separate.
"""
import argparse
import gzip
from pathlib import Path
import runpy
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
ROCK = ROOT / "kernel/rocknix"
record = runpy.run_path(str(ROCK / "trim/test-lean-initramfs.py"))["record"]
convert = runpy.run_path(str(ROCK / "native-early-shell.py"))["continuation"]

CHECK = b'''
set -e
B=/usr/bin/busybox
[ "$$" = 1 ]
[ -p /run/bird/bird-storage-ready ]
[ -s /run/bird/boot-watchdog.pid ]
[ -s /run/bird/initramfs-launcher.pid ]
for i in 1 2 3 4 5 6 7 8 9 10; do
    [ -s /run/bird/started ] && break
    "$B" usleep 100000
done
[ "$(cat /run/bird/started)" = "$(cat /run/bird/initramfs-launcher.pid)" ]
read -r boot_id </proc/sys/kernel/random/boot_id
for i in 1 2 3 4 5 6 7 8 9 10; do
    [ -s /run/bird/boot-watchdog-$boot_id.log ] && break
    "$B" usleep 100000
done
"$B" grep -Fxq "boot_id=$boot_id" "/run/bird/boot-watchdog-$boot_id.log"
"$B" grep -q '^devtmpfs /dev devtmpfs ' /proc/mounts
"$B" grep -q '^proc /proc proc ' /proc/mounts
"$B" grep -q '^sysfs /sys sysfs ' /proc/mounts
"$B" grep -q '^tmpfs /run tmpfs rw,nosuid,nodev,' /proc/mounts
[ "$(cat /run/bird/test-stage)" = "$EXPECT_STAGE" ]
[ "$boot" = LABEL=BIRD ]
[ "$disk" = FILE=BIRD-STORAGE ]
[ -z "${BIRD_CMDLINE+x}" ] && [ -z "${BIRD_EXTRA_CMDLINE+x}" ]
if [ "$EXPECT_STAGE" = ready ]; then
    "$B" dmesg | "$B" grep -q 'bird-early-init: the menu runs, both parts are there'
    [ "$(cat /test-panel/brightness)" = 0 ]
    [ "$(cat /test-panel/bl_power)" = 4 ]
else
    [ "$(cat /test-panel/brightness)" = 250 ]
    [ "$(cat /test-panel/bl_power)" = 0 ]
fi
[ ! -e /run/bird/boot-failed ]
printf '%s\n' 'native-early-init guest PASS'
"$B" poweroff -f
while :; do "$B" sleep 1; done
'''
LAUNCHER = b'''#!/bin/sh
[ -p /run/bird/bird-storage-ready ] || exit 1
# The small /init starts the shell's deadline after the menu.
for i in 1 2 3 4 5 6 7 8 9 10; do
    [ ! -s /run/bird/boot-watchdog.pid ] || break
    /usr/bin/busybox usleep 100000
done
[ -s /run/bird/boot-watchdog.pid ] || exit 1
echo "$$" >/run/bird/started
while :; do /usr/bin/busybox sleep 10; done
'''


def storage_loop(shell):
    """Use the generated PID1 loop, with only its peripheral steps omitted."""
    body = shell.split("# main boot sequence\n", 1)[1]
    assert body.startswith("for BOOT_STEP in ")
    start = body.index("\ndo\n")
    end = body.index("\ndone\n", start) + len("\ndone\n")
    loop = body[start:end]
    for anchor in ('/bird-early.sh root-ready &', 'BIRD_ANCHOR_PID=$!',
                   '! wait "$BIRD_ANCHOR_PID" || BIRD_ANCHORED=yes',
                   'if prepare_sysroot && [ "$BIRD_ANCHORED" = yes ] &&',
                   '[ -d /sysroot/storage/bird-data/Bird ]; then',
                   'echo storage-anchor-ready >/run/bird/boot-watchdog-disarmed'):
        assert loop.count(anchor) == 1, f"storage loop contract changed: {anchor}"
    assert convert(shell).split("# main boot sequence\n", 1)[1] == body
    return ("for BOOT_STEP in mount_storage load_splash check_update prepare_sysroot" + loop).encode()


ANCHOR_FUNCTIONS = b'''
wait_for_test_file() {
    tries=200    # our BusyBox has no seq
    while [ "$tries" -gt 0 ]; do
        [ ! -s "$1" ] || return 0
        "$B" usleep 5000
        tries=$((tries - 1))
    done
    return 1
}
mount_storage() {
    "$B" mount -t tmpfs tmpfs /storage || exit 1
    "$B" mkdir -p /storage/bird-data/Bird /sysroot/storage || exit 1
    printf '%s\n' preserved >/storage/bird-data/Bird/sentinel || exit 1
}
load_splash() { :; }
check_update() {
    # The menu must open the original name before init waits for it.
    # The acknowledgement cannot happen until this step releases it.
    wait_for_test_file /run/bird/test-anchor-opened || exit 1
    [ ! -s /run/bird/bird-storage-anchor-ready ] || exit 1
    [ ! -s /run/bird/boot-watchdog-disarmed ] || exit 1
    printf '%s\n' continue >/run/bird/test-anchor-continue
}
prepare_sysroot() {
    [ ! -s /run/bird/boot-watchdog-disarmed ] || exit 1
    if [ "$ANCHOR_CASE" = no-ack ]; then
        [ ! -s /run/bird/bird-storage-anchor-ready ] || exit 1
        [ ! -e /run/bird/initramfs-launcher.pid ] || exit 1
    else
        [ -s /run/bird/bird-storage-anchor-ready ] || exit 1
    fi
    case "$ANCHOR_CASE" in
        failed-move) "$B" mount --move /storage /sysroot/absent; return $? ;;
        no-move) return 0 ;;
    esac
    "$B" mount --move /storage /sysroot/storage
}
# Run the exact generated body with the same non-errexit semantics as /init.
[ ! -s /run/bird/boot-watchdog-disarmed ]
set +e
'''
ANCHOR_CHECK = b'''
set -e
case "$ANCHOR_CASE" in
    success|no-ack)
        [ "$(cat /sysroot/storage/bird-data/Bird/sentinel)" = preserved ]
        "$B" grep -q ' /sysroot/storage tmpfs ' /proc/mounts
        [ ! -e /storage/bird-data/Bird/sentinel ]
        ;;
    failed-move|no-move)
        [ "$(cat /storage/bird-data/Bird/sentinel)" = preserved ]
        "$B" grep -q ' /storage tmpfs ' /proc/mounts
        [ ! -e /sysroot/storage/bird-data/Bird/sentinel ]
        ;;
esac
if [ "$ANCHOR_CASE" = success ]; then
    [ "$(cat /run/bird/boot-watchdog-disarmed)" = storage-anchor-ready ]
    [ "$BIRD_ANCHORED" = yes ]
    # An open descriptor held by the same menu process survives the move.
    printf '%s\n' read >/run/bird/test-anchor-verify
    wait_for_test_file /run/bird/test-anchor-fd || exit 1
    [ "$(cat /run/bird/test-anchor-fd)" = preserved ]
    /bird-early.sh handoff
    [ -r /run/bird/initramfs-launcher.log ]
    if "$B" grep -q 'owner missing' /run/bird/initramfs-launcher.log; then exit 1; fi
else
    [ ! -s /run/bird/boot-watchdog-disarmed ]
    [ -s /run/bird/boot-watchdog.pid ]
    if [ "$ANCHOR_CASE" = no-ack ]; then
        [ "$BIRD_ANCHORED" = no ]
        "$B" grep -q 'final-root storage timeout' /run/bird/initramfs-launcher.log
    else
        [ "$BIRD_ANCHORED" = yes ]
    fi
fi
[ ! -e /run/bird/boot-failed ]
printf '%s\n' "native-storage-anchor guest PASS: $ANCHOR_CASE"
'''
ANCHOR_LAUNCHER = b'''
IFS= read -r ready </run/bird/bird-storage-ready
[ "$ready" = ready ] || exit 1
exec 5</storage/bird-data/Bird/sentinel || exit 1
printf '%s\n' opened >/run/bird/test-anchor-opened
while [ ! -s /run/bird/test-anchor-continue ]; do /usr/bin/busybox usleep 1000; done
if [ "$ANCHOR_CASE" != no-ack ]; then
    printf '%s\n' ready >/run/bird/bird-storage-anchor-ready
    while [ ! -s /run/bird/test-anchor-verify ]; do /usr/bin/busybox usleep 1000; done
    IFS= read -r preserved <&5 || exit 1
    printf '%s\n' "$preserved" >/run/bird/test-anchor-fd
fi
'''


def archive(native, fifo, busybox, shell, mode, anchor_case=None):
    generated = shell if mode == "shell" else convert(shell)
    prefix, _ = generated.split("# main boot sequence\n", 1)
    if mode == "shell":
        prefix = prefix.replace("unset BIRD_FRESH_FIFO\n",
                                'printf "\\n" >/run/bird/test-stage\nunset BIRD_FRESH_FIFO\n')
    else:
        prefix = prefix.replace("unset BIRD_NATIVE_STAGE\n",
                                'printf "%s\\n" "$BIRD_NATIVE_STAGE" >/run/bird/test-stage\nunset BIRD_NATIVE_STAGE\n')
    stage = b"ready" if mode == "native" else b""
    check = b"EXPECT_STAGE=" + stage + b"\n" + CHECK
    launcher = LAUNCHER
    if anchor_case:
        assignment = b"ANCHOR_CASE=" + anchor_case.encode() + b"\n"
        marker = b"printf '%s\n' 'native-early-init guest PASS'"
        assert check.count(marker) == 1
        check = check.replace(marker, assignment + ANCHOR_FUNCTIONS + storage_loop(shell) + ANCHOR_CHECK + marker)
        launcher = launcher.replace(b"while :; do", assignment + ANCHOR_LAUNCHER + b"while :; do")
    early = (ROCK / "stock-root/bird-early.sh").read_bytes().replace(
        b"/sys/class/backlight/backlight", b"/test-panel")
    data = b"".join(record(p, mode=0o040755) for p in
                    ("bin", "usr", "usr/bin", "usr/sbin", "etc", "dev",
                     "proc", "sys", "run", "flash", "sysroot", "storage", "update",
                     "tmp", "opt", "opt/bird", "test-panel"))
    fixture = prefix.encode() + check
    files = {"opt/bird/bird-early-fifo": fifo,
             "usr/bin/busybox": busybox, "bird-early.sh": early,
             "opt/bird/bird-launcher": launcher}
    if mode == "shell":
        files["init"] = fixture
    else:
        files.update({"init": native, "bird-init-shell": fixture})
    data += b"".join(record(p, b, 0o100755) for p, b in files.items())
    data += record("device.init")
    data += record("test-panel/brightness", b"0\n")
    data += record("test-panel/bl_power", b"4\n")
    for app in ("sh", "cat", "awk", "grep", "tr", "sed", "head", "cut",
                "mount", "umount", "sleep", "setsid", "poweroff", "readlink"):
        data += record("bin/" + app, b"/usr/bin/busybox", 0o120777)
    data += record("TRAILER!!!")
    return gzip.compress(data + bytes(-len(data) % 512), mtime=0)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("kernel", "native", "fifo", "busybox", "shell"):
        parser.add_argument(option, type=Path)
    parser.add_argument("--qemu", default="qemu-system-aarch64")
    parser.add_argument("--bios-dir", type=Path)
    parser.add_argument("--storage-anchor", action="store_true",
                        help="exercise actual generated storage-loop handoff in disposable guests")
    args = parser.parse_args()
    sources = [args.native.read_bytes(), args.fifo.read_bytes(), args.busybox.read_bytes(), args.shell.read_text()]
    with tempfile.TemporaryDirectory(prefix="bird-native-guest-") as d:
        d = Path(d)
        cases = ("success", "no-ack", "failed-move", "no-move") if args.storage_anchor else (None,)
        for mode, anchor_case in ((m, c) for m in ("native", "shell") for c in cases):
            image = d / "guest.gz"
            image.write_bytes(archive(*sources, mode, anchor_case))
            command = [args.qemu, "-machine", "virt", "-cpu", "cortex-a53",
                       "-accel", "tcg", "-m", "512", "-smp", "2", "-nodefaults",
                       "-display", "none", "-serial", "stdio", "-nic", "none",
                       "-no-reboot", "-kernel", str(args.kernel),
                       "-initrd", str(image), "-append",
                       "console=ttyAMA0 rdinit=/init boot=LABEL=BIRD disk=FILE=BIRD-STORAGE panic=0"]
            if args.bios_dir:
                command.extend(["-L", str(args.bios_dir)])
            try:
                r = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   timeout=45, check=False)
            except subprocess.TimeoutExpired as e:
                print((e.stdout or b"")[-8000:].decode(errors="replace"))
                raise
            if (r.returncode or b"native-early-init guest PASS" not in r.stdout or
                    (anchor_case and ("native-storage-anchor guest PASS: " + anchor_case).encode() not in r.stdout)):
                print(r.stdout[-8000:].decode(errors="replace"))
                raise SystemExit(f"guest failed, mode={mode}, anchor_case={anchor_case}, rc={r.returncode}")
            print(f"guest PASS: {mode}, {anchor_case or 'dispatch'}")


if __name__ == "__main__":
    main()
