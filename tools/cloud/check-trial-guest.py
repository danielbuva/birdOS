#!/usr/bin/env python3
"""When does a new build's one try count as running? (docs/LOADER_SAFETY.md)

usage: check-trial-guest.py QEMU IMAGE DTB SHELL_ROOT KERNEL PYTHON_ROOT BUSYBOX

Starts a new build that waits for its one try, on the emulated board with its real
watchdog, clock-chip word and card: bird-init, supervisor.sh, the updater and the
kernel's driver are the real ones. The menu, the game and the message screen are
stand-ins that say on the console what they do. The word is as the loader leaves
it, tried, and the watchdog runs from the driver's start as after our loader.

  menu       the first menu stays open, and nobody touches it
  game       a game chosen there runs on past the watchdog's limit
  quick      the same, chosen before the supervisor started
  stopped    the first menu stops without a choice before the supervisor started, and
             the next ones never draw: that must not count, and the handheld must not stay on
  next       it stops so, and the next menu draws: that one counts
  later      it stops after the supervisor saw it drawn: that has counted
  hangs      nothing after /init: the watchdog has to end it

A build that counts is in both selectors, the word is zero and the handheld is
still on 150 s after the start. Otherwise the old build is still selected.

QEMU has h700-qemu.patch. IMAGE is a kernel for that board (board-guest.config, see
tools/cloud/README.md) with trial-watchdog.patch, SUNXI_WATCHDOG,
WATCHDOG_OPEN_TIMEOUT=90, DEVMEM and cgroups. DTB is the RG35XX-SP's from the same
tree. SHELL_ROOT is a tree with an AArch64 Bash. The others are as for
check-update-guest.py, whose guest fills the card. Also needs mtools. About six minutes.
"""
from concurrent.futures import ThreadPoolExecutor
import importlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).parent))
update_guest = importlib.import_module("check-update-guest")
rescue_guest, u, run, ROOT = (getattr(update_guest, n) for n in ("rescue_guest", "u", "run", "ROOT"))
LIMIT = 150  # Seconds. The kernel gives up after 90, and the chip 16 later.

MENU = r"""
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
static void put(const char *path, const char *text) {
    char part[200];
    snprintf(part, sizeof(part), "%s.part", path);
    int fd = open(part, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    write(fd, text, strlen(text)); close(fd); rename(part, path);
}
int main(int argc, char **argv) {
    static char line[4096], text[64];
    int fd = open("/proc/cmdline", O_RDONLY), n = 0;
    float up = 0;
    read(fd, line, sizeof(line) - 1); close(fd);
    FILE *f = fopen("/run/menus", "r");
    if (f) { fscanf(f, "%d", &n); fclose(f); }
    snprintf(text, sizeof(text), "%d\n", n + 1);
    put("/run/menus", text);
    char *step = strstr(line, "plan=") + 5;
    step[strcspn(step, " \n")] = 0;
    for (int i = 0; i < n && step; i++) if ((step = strchr(step, ','))) step++;
    if (step) step[strcspn(step, ",")] = 0; else step = "stay";
    f = fopen("/proc/uptime", "r"); fscanf(f, "%f", &up); fclose(f);
    f = fopen("/dev/console", "w");
    fprintf(f, "GUEST menu %d %s uptime=%.1f\n", n + 1, step, up); fclose(f);
    if (!strcmp(step, "hang")) for (;;) pause();
    put("/run/bird/bird-first-frame-ready", "");
    if (!strcmp(step, "stay")) for (;;) pause();
    sleep(strcmp(step, "quick") && strcmp(step, "gone") ? 8 : 1);
    if (!strcmp(step, "gone") || !strcmp(step, "crash")) raise(SIGSEGV);
    put("/run/bird/bird-launch-request", "");
    if (!strncmp(argv[0], "/opt/", 5)) put("/run/bird/bird-launch-action", "10\n");
    return 10;
}
"""
INIT = r"""#!/bin/busybox sh
export PATH=/usr/bin:/usr/sbin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t tmpfs run /run
say() { echo "GUEST $*" >/dev/console; }
named() { [ -b /dev/mmcblk0p2 ] || { [ -b /dev/mmcblk1p2 ] && for n in "" p1 p2; do mv /dev/mmcblk1$n /dev/mmcblk0$n; done; }; }
i=0; until named; do i=$((i+1)); [ $i -lt 600 ] || { say no card; poweroff -f; }; usleep 100000; done
# As a start does: BIRD read-only, and from here the menu before everything else.
mount -t vfat -o ro,noatime /dev/mmcblk0p1 /flash && mount -t exfat -o noatime /dev/mmcblk0p2 /storage/bird-data || say no volumes
mount --bind /stand /flash/bird
mkdir -p /storage/bird-data/Bird/log /run/bird
word() { busybox devmem 0x0700011c; }
say "word $(word)"
case $(cat /proc/cmdline) in *plan=nothing*) say hangs; while :; do sleep 100; done ;; esac
(
	while read -r up _ </proc/uptime; [ "${up%%.*}" -lt LIMIT ]; do sleep 1; done
	say "still on, word $(word)"
	grep -h trial /storage/bird-data/Bird/log/*supervisor* /run/bird/*supervisor* >/dev/console 2>/dev/null
	sync; poweroff -f
) &
/opt/bird/bird-launcher &
echo $! >/run/bird/initramfs-launcher.pid
case $(cat /proc/cmdline) in *plan=quick*|*plan=gone*) sleep 3 ;; esac
exec /usr/lib/systemd/systemd
"""
PYTHON = r"""#!/bin/sh
read -r up _ </proc/uptime
echo "GUEST python ${2##*/} $3 uptime=$up" >/dev/console
exec /usr/bin/python3.real "$@"
"""


def initrd(work, python, shell, busybox):
    """check-menu-crash-guest.sh's tree, and what differs over it."""
    tools = work/"tools"
    for name in ("bin", "lib"):
        (tools/"usr"/name).mkdir(parents=True)
    shutil.copy(shell/"usr/bin/bash", tools/"usr/bin")
    for name in ("busybox", "coreutils"):  # It has the timeout that the supervisor uses.
        shutil.copy(busybox, tools/"usr/bin"/name)
    libraries = python/"usr/lib/aarch64-linux-gnu"
    for name in ("ld-linux-aarch64.so.1", "libc.so.6", "libresolv.so.2", "libtinfo.so.6"):
        shutil.copy(libraries/name, tools/"usr/lib"/name)
    run("bash", ROOT/"tools/cloud/check-menu-crash-guest.sh", "build", tools, work/"base")
    root = work/"over"
    for name in ("opt/bird", "stand", "usr/bin", "usr/lib"):
        (root/name).mkdir(parents=True)
    (work/"menu.c").write_text(MENU)
    build = lambda source, out, *how: run("aarch64-linux-gnu-gcc", "-O1", "-w", "-static", *how, source, "-o", out)
    build(work/"menu.c", root/"opt/bird/bird-launcher")
    shutil.copy(root/"opt/bird/bird-launcher", root/"stand")
    build(ROOT/"launcher/bird-pidwait.c", root/"stand/bird-pidwait",
          "-nostdlib", "-ffreestanding", "-fno-stack-protector")
    text = (ROOT/"kernel/rocknix/stock-root/supervisor.sh").read_text()
    assert text.count("\nRELEASE_ID=v0.0.0-unbuilt\n") == 1
    (root/"stand/supervisor.sh").write_text(text.replace("RELEASE_ID=v0.0.0-unbuilt", "RELEASE_ID=v2"))
    shutil.copy(ROOT/"kernel/rocknix/stock-root/first-frame-prep.sh", root/"stand")
    say = '#!/bin/sh\nread -r up _ </proc/uptime\necho "GUEST {} uptime=$up" >/dev/console\nsleep 1000\n'
    (root/"stand/fixed-storage.sh").write_text("#!/bin/sh\nexit 0\n")
    (root/"stand/run-content.sh").write_text(say.format("game"))
    (root/"stand/bird-input-tester").write_text(say.format("screen $2"))
    (root/"usr/bin/bird-scope").write_text("#!/bin/sh\n[ $1 != run ] || exit 75\n")  # So run-content.sh gets it.
    (root/"init").write_text(INIT.replace("LIMIT", str(LIMIT)))
    version = next(p.name for p in (python/"usr/bin").iterdir() if re.fullmatch(r"python3\.\d+", p.name))
    shutil.copy(python/"usr/bin"/version, root/"usr/bin/python3.real")
    (root/"usr/bin/python3").write_text(PYTHON)
    for name in (version, "aarch64-linux-gnu"):
        shutil.copytree(python/"usr/lib"/name, root/"usr/lib"/name, symlinks=True)
    for path in (root/"init", root/"usr/bin/python3", root/"usr/bin/bird-scope", *(root/"stand").iterdir()):
        path.chmod(0o755)
    names = subprocess.run(["find", ".", "-print0"], cwd=root, check=True, capture_output=True).stdout
    with (work/"initrd").open("wb") as f:
        f.write((work/"base").read_bytes())
        f.write(bytes(-f.tell() % 512))
        f.flush()
        run("cpio", "-0o", "-H", "newc", "--quiet", cwd=root, input=names, stdout=f)


def main(qemu, image, dtb, shell, kernel, python, busybox):
    with tempfile.TemporaryDirectory(dir=os.environ.get("BIRD_WRITES_DIR")) as temp:
        work = Path(temp)
        tree, public = update_guest.prepare(work, fallback="chip")
        flash, data = tree/"boot", tree/"data"
        os.truncate(data/u.STORAGE, update_guest.STORAGE_SIZE)
        u.install_build(flash, data, work/"v2", public, arm=lambda: None)
        os.truncate(data/u.STORAGE, len(update_guest.STORAGE_SEED))
        assert (u.selected(flash/u.SELECTOR), u.selected(flash/u.SECOND)) == ("v1", "v2")
        initrd(work, python, shell, busybox)
        (work/"unpack").mkdir()
        fresh = update_guest.Guest(work/"unpack", kernel, python, busybox, ()).card("fresh", tree)
        shutil.copy(dtb, work/"dtb")
        run("fdtput", "-t", "s", work/"dtb", "/", "compatible", "anbernic,rg34xx-sp", "anbernic,rg35xx-sp",
            "allwinner,sun50i-h700")

        def start(job):
            name, plan, good = job
            card, log = work/name, work/(name+".panel")
            run("cp", "--sparse=always", fresh, card)
            p = subprocess.run(
                [qemu, "-M", "h700", "-m", "1024", "-display", "none", "-serial", "stdio", "-monitor", "none", "-no-reboot",
                 "-kernel", image, "-dtb", work/"dtb", "-initrd", work/"initrd",
                 "-drive", f"if=sd,index=0,format=raw,file={card}",
                 "-device", f"loader,addr=0x0700011c,data={u.TRIAL_TRIED:#x},data-len=4",
                 "-append", f"rdinit=/init console=ttyS0,115200 loglevel=4 panic=-1 bird_release=v2 plan={plan}"],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=1200,
                env={**os.environ, "H700_PANEL": str(log)})
            said = [line for line in p.stdout.replace("\r", "").splitlines() if re.search("GUEST|trial|panic|ERROR", line)]
            names = [re.search(r"bird_release=(\S+)", run(
                "mtype", "-i", f"{card}@@{rescue_guest.FAT_AT}", "::/"+path, stdout=subprocess.PIPE).stdout.decode())[1]
                for path in (u.SELECTOR, u.SECOND)]
            bitten = log.exists() and "watchdog" in log.read_text()
            stayed = any("still on, word 0x00000000" in line for line in said)
            text = "\n".join(said)
            fine = "word 0x42545232" in text and (
                names == ["v2", "v2"] and stayed and not bitten if good else
                names == ["v1", "v2"] and "still on" not in text and "handheld.py trial" not in text)
            order = {"game": "python handheld.py trial.*GUEST game", "quick": "python handheld.py trial.*GUEST game",
                     "next": "menu 2 .*python handheld.py trial", "later": "python handheld.py trial.*menu 2", "hangs": "GUEST hangs"}.get(name, "")
            fine = fine and re.search(order, text, re.S) and (name != "hangs" or bitten)
            return name, fine, names, bitten, said, p.stderr[-500:]

        failed = False
        jobs = (("menu", "stay", True), ("game", "game", True), ("quick", "quick", True),
                ("stopped", "gone,hang,hang,hang", False), ("next", "gone,stay", True), ("later", "crash,stay", True), ("hangs", "nothing", False))
        with ThreadPoolExecutor(int(os.environ.get("GUESTS", "3"))) as pool:
            for name, fine, names, bitten, said, errors in pool.map(start, jobs):
                print("ok" if fine else "FAIL", f"{name}: selected {names[0]}, waiting {names[1]},",
                      "the watchdog ended it" if bitten else "no watchdog")
                print("".join(f"   {line}\n" for line in said) + ("" if fine else errors), end="", flush=True)
                failed |= not fine
        sys.exit(1 if failed else print("PASS"))


if __name__ == "__main__":
    if len(sys.argv) != 8:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
