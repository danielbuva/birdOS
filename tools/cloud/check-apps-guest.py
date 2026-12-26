#!/usr/bin/env python3
"""Add, open, update and remove an app on an emulated ARM64 machine.

usage: check-apps-guest.py IMAGE ROOT [--only WORD]

The real bird-init, supervisor.sh, bird-scope and bird-store, an exFAT games
drive and an ext4 STORAGE that outlive a restart, real buttons through evdev
and a server on this computer that loses connections. Stand-ins: the menu
(it does what plan= says), the panel (a file), the message screen and
bird-phone.

IMAGE is an arm64 kernel from grow-guest.config and apps-guest.config
together (README.md). ROOT is a folder with AArch64 bash, busybox-static,
coreutils, curl and libsystemd-dev unpacked over each other. Also
needs qemu-system-aarch64, aarch64-linux-gnu-gcc, exfatprogs, e2fsprogs,
cpio, mksquashfs and openssl. About four minutes on four cores.

A cut ends QEMU at a moment spread over the work. The card then holds every
write up to there in the order the kernel sent them. It says nothing about
what a real SD card does with its own cache, or about speed.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.server
import importlib.util
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("app", ROOT/"tools/apps/app.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)
MIB = 1 << 20

INIT = r"""#!/bin/sh
export PATH=/usr/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t tmpfs run /run
i=0; until [ -b /dev/vdb ]; do i=$((i+1)); [ $i -lt 200 ] || { echo "GUEST no card"; poweroff -f; }; usleep 50000; done
mount -t ext4 /dev/vdb /storage || echo "GUEST STORAGE does not mount"
mkdir -p /storage/bird-data /storage/.config /run/bird
mount -t exfat /dev/vda /storage/bird-data || echo "GUEST card does not mount"
mkdir -p /storage/bird-data/Bird/log
for a in $(cat /proc/cmdline); do case $a in
	seed=*) for f in $(echo ${a#*=} | tr , ' '); do cp /seed/$f /storage/bird-data/; done ;;
	leave=*) # the drive full except for this many MiB
		free=$(df -m /storage/bird-data | tail -1 | tr -s ' ' | cut -d' ' -f4)
		fallocate -l $(((free - ${a#*=}) * 1048576)) /storage/bird-data/filler || echo "GUEST no filler" ;;
esac; done
sync
truncate -s 1382400 /dev/fb0
printf 'contract_revision=bird-application-v1\npublished_uptime=1.0\n' >/run/bird/application-contract-ready
mkfifo /run/pad; pad &
exec /usr/lib/systemd/systemd
"""

# One word of plan= for each start of the menu:
#   store:KEYS  opens the store and presses KEYS. w waits for a changed list,
#               l for a catalogue, g for a download that has begun
#   app:ADDRESS   show   off
MENU = r"""#!/bin/bash
read -r line </proc/cmdline
plan=${line##*plan=} plan=${plan%% *} n=0
[ ! -r /run/menus ] || read -r n </run/menus
echo $((n + 1)) >/run/menus
IFS=, read -ra steps <<<"$plan"
step=${steps[n]:-off}
data=/storage/bird-data
exec >/dev/console 2>&1
echo "GUEST menu $step"
: >/run/bird/bird-first-frame-ready
sleep 0.3
list() { cat $data/Bird/apps/installed.tsv 2>/dev/null | md5sum; }
case $step in
store:*)
    echo store >/run/bird/bird-launch-request
    (
        until pidof bird-store >/dev/null; do usleep 50000; done
        sleep 1
        old=$(list) keys=${step#store:} i=0
        while [ $i -lt ${#keys} ]; do
            key=${keys:i:1} i=$((i + 1)) t=0
            case $key in
            w) while [ "$(list)" = "$old" ] && [ $((t++)) -lt 300 ]; do usleep 100000; done; old=$(list) ;;
            l) while [ ! -s /storage/.cache/bird-store/apps.tsv ] && [ $((t++)) -lt 300 ]; do usleep 100000; done ;;
            g) while ! ls -A $data/Bird/apps | grep -q '^\.get' && [ $((t++)) -lt 300 ]; do usleep 100000; done ;;
            *) echo "GUEST press $key"; echo $key >/run/pad ;;
            esac
            [ $t -lt 300 ] || echo "GUEST waited in vain for $key"
            usleep 700000
        done
        pidof bird-store >/dev/null && echo "GUEST store stays open"
        echo "GUEST keys done"
    ) &
    exit 23 ;;
app:*) echo "${step#app:}" >/run/bird/bird-launch-request; exit 23 ;;
show)
    sed 's/^/GUEST list /' $data/Bird/apps/installed.tsv
    for f in $(ls -A $data/Bird/apps); do echo "GUEST file $f"; done
    for f in $(ls -A /storage/.config/bird-apps); do echo "GUEST home $f"; done
    for f in $data/*.birdapp; do echo "GUEST copy ${f##*/}"; done
    echo "GUEST mounts $(grep -c /run/bird/apps /proc/mounts) loops $(cat /sys/block/loop*/loop/backing_file 2>/dev/null | wc -l)"
    exec /flash/bird/bird-launcher ;;
off) exit 11 ;;
esac
"""

PROGRAM = r"""#!/bin/bash
read -r n <"$HOME/count" 2>/dev/null || n=0
echo $((n + 1)) >"$HOME/count"
echo "GUEST app NUMBER ${1:-plain} home=$HOME opened=$((n + 1))" >/dev/console
[ "$1" != crash ] || kill -SEGV $$
[ "$1" != leave ] || sleep 1000 &
"""

PAD = r"""
#include <fcntl.h>
#include <linux/uinput.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>
static const struct { char name; int key; } keys[] = {
    { 'a', BTN_EAST }, { 'b', BTN_SOUTH }, { 'x', BTN_WEST }, { 'y', BTN_NORTH },
    { 'u', BTN_DPAD_UP }, { 'd', BTN_DPAD_DOWN },
};
int main(void)
{
    struct uinput_setup s = { .id = { 25, 1, 1, 1 }, .name = "H700 Gamepad" };
    int fd = open("/dev/uinput", O_WRONLY), in = open("/run/pad", O_RDWR);
    ioctl(fd, UI_SET_EVBIT, EV_KEY);
    for (unsigned i = 0; i < sizeof(keys) / sizeof(*keys); i++)
        ioctl(fd, UI_SET_KEYBIT, keys[i].key);
    if (ioctl(fd, UI_DEV_SETUP, &s) || ioctl(fd, UI_DEV_CREATE))
        return 1;
    for (char c; read(in, &c, 1) == 1;)
        for (unsigned i = 0; i < sizeof(keys) / sizeof(*keys); i++)
            for (int down = 1; keys[i].name == c && down >= 0; down--) {
                struct input_event e[2] = { { .type = EV_KEY, .code = keys[i].key, .value = down }, { .type = EV_SYN } };
                if (write(fd, e, sizeof(e)) != sizeof(e))
                    return 1;
                usleep(50000);
            }
    return 0;
}
"""

PHONE = r"""#!/bin/sh
! grep -q offline /proc/cmdline || exit 78
ifconfig eth0 10.0.2.15 netmask 255.255.255.0 up && route add default gw 10.0.2.2 2>/dev/null
echo 'ready 10.0.2.15 open'
read x
"""


class Server(http.server.BaseHTTPRequestHandler):
    folder, drop, hang, log = None, {}, set(), []

    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.folder/self.path.lstrip("/")
        if not path.is_file():
            return self.send_error(404)
        data, first = path.read_bytes(), 0
        if self.headers.get("Range"):
            first = int(self.headers["Range"].split("=")[1].split("-")[0])
        self.log.append((self.path, first))
        self.send_response(206 if first else 200)
        if first:
            self.send_header("Content-Range", f"bytes {first}-{len(data)-1}/{len(data)}")
        self.send_header("Content-Length", str(len(data) - first))
        self.end_headers()
        body = data[first:]
        if self.path in self.hang or self.drop.get(self.path, 0):
            body = body[:len(body)//2]
        try:
            self.wfile.write(body)
            self.wfile.flush()
            while self.path in self.hang:
                time.sleep(0.1)
        except OSError:
            pass
        if self.drop.get(self.path, 0):
            self.drop[self.path] -= 1
        self.close_connection = True


def package(work, key, name, number, size=3*MIB):
    folder = Path(tempfile.mkdtemp(dir=work))
    (folder/"bin").mkdir()
    (folder/"LICENSES").mkdir()
    (folder/"LICENSES/x").write_text("GPL\n")
    (folder/"bin/run").write_text(PROGRAM.replace("NUMBER", f"{name}-{number}"))
    (folder/"bin/run").chmod(0o755)
    (folder/"noise").write_bytes(os.urandom(size))
    (folder/"app.tsv").write_text(
        f"birdapp\t1\nid\t{name}\nnumber\t{number}\nversion\t1.{number}\nname\t{name.title()}\nabout\tTest\n"
        f"license\tGPL-2.0-or-later\nsource\thttps://example.org/\nstart\tscreen\tbin/run\n"
        f"row\ttools\t{name.upper()}\nrow\ttools\tCRASH\tcrash\nrow\ttools\tLEAVE\tleave\n")
    out = work/f"{name}-{number}.birdapp"
    A.pack(folder, key, out)
    shutil.rmtree(folder)
    return out


def build(work, system, port):
    """The initramfs: ROOT's programs, birdOS's own, and the packages to copy."""
    root = work/"root"
    for d in ("usr/bin", "usr/lib/systemd", "usr/lib/aarch64-linux-gnu", "dev", "proc", "sys", "run", "tmp", "var",
              "storage", "etc", "flash/bird", "flash/bird-releases/v1/update", "seed"):
        (root/d).mkdir(parents=True, exist_ok=True)
    for name, to in (("bin", "usr/bin"), ("lib", "usr/lib"), ("lib64", "usr/lib"), ("sbin", "usr/bin"), ("usr/sbin", "bin")):
        (root/name).symlink_to(to)
    libraries = system/"usr/lib/aarch64-linux-gnu"
    for lib in libraries.glob("*.so*"):
        if lib.resolve().is_file():
            shutil.copy(lib.resolve(), root/"usr/lib/aarch64-linux-gnu"/lib.name)
    shutil.copy((libraries/"ld-linux-aarch64.so.1").resolve(), root/"usr/lib/ld-linux-aarch64.so.1")
    for name in ("bash", "busybox", "curl", "nice"):
        shutil.copy(system/"usr/bin"/name, root/"usr/bin"/name)
    shutil.copy(system/"usr/bin/timeout", root/"usr/bin/timeout")
    for name in ("sh cat rm mkdir ls sleep usleep grep cp readlink mount umount poweroff sync df tail tr cut truncate "
                 "fallocate mkfifo md5sum pidof sed ifconfig route wc").split():
        (root/"usr/bin"/name).symlink_to("busybox")

    def put(path, text):
        (root/path).write_text(text)
        (root/path).chmod(0o755)
    put("init", INIT)
    put("flash/bird/bird-launcher", MENU)
    put("usr/bin/bird-phone", PHONE)
    put("flash/bird/fixed-storage.sh", "#!/bin/sh\nexit 0\n")
    put("flash/bird/bird-input-tester", '#!/bin/sh\necho "GUEST screen $*" >/dev/console\n')
    for name in ("supervisor.sh", "first-frame-prep.sh"):
        put("flash/bird/"+name, (ROOT/"kernel/rocknix/stock-root"/name).read_text())
    (work/"pad.c").write_text(PAD)
    (work/"content-tuples.h").write_text('{ "x", "x", "x", "retroarch", "x", "x" },\n')
    cc = [os.environ.get("CC", "aarch64-linux-gnu-gcc"), "-std=gnu11", "-Os", "-mcpu=cortex-a53"]
    include = [f"-I{ROOT/d}" for d in ("tools/system", "launcher", "apps/kit")]
    subprocess.run([*cc, "-static", "-o", root/"usr/lib/systemd/systemd", ROOT/"tools/system/bird-init.c"], check=True)
    (root/"usr/bin/systemctl").symlink_to("../lib/systemd/systemd")
    subprocess.run([*cc, "-static", "-o", root/"usr/bin/pad", work/"pad.c"], check=True)
    # Only sd-bus from ROOT: the rest comes with the compiler.
    (work/"systemd").symlink_to(system/"usr/include/systemd")
    subprocess.run([*cc, *include, f"-I{work}", "-Wl,--allow-shlib-undefined", "-o", root/"usr/bin/bird-scope",
                    ROOT/"tools/system/bird-scope.c", (libraries/"libsystemd.so.0").resolve()], check=True)
    subprocess.run([*cc, "-static", *include, f'-DSTORE_URL="http://10.0.2.2:{port}/apps.tsv"', '-DSTORE_PROTO="=http"',
                    "-o", root/"usr/bin/bird-store", ROOT/"tools/system/bird-store.c", ROOT/"apps/kit/bird-kit.c",
                    ROOT/"apps/kit/qrcodegen.c"], check=True)
    key = work/"key"
    subprocess.run(["openssl", "genrsa", "-out", key, "3072"], check=True, stderr=subprocess.DEVNULL)
    (root/"flash/bird-releases/v1/update/apps.pubs").write_bytes(subprocess.run(
        ["openssl", "rsa", "-in", key, "-pubout"], check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout)
    for number in (1, 2):
        shutil.copy(package(work, key, "clock", number), root/"seed")
    initrd = work/"initrd"
    subprocess.run("find . -print0 | cpio -0 -o -H newc --quiet --owner=0:0 >" + str(initrd), shell=True, cwd=root, check=True)
    return initrd


class Machine:
    """One handheld: its two drives, and a start for each boot()."""

    def __init__(self, work, name, image, initrd, size=64):
        self.name, self.image, self.initrd = name, image, initrd
        self.folder = work/name
        self.folder.mkdir()
        self.drives, self.limit = [], 60
        self.card, self.storage = self.folder/"card", self.folder/"storage"
        for path, bytes_ in ((self.card, size*MIB), (self.storage, 32*MIB)):
            with path.open("wb") as f:
                f.truncate(bytes_)
        subprocess.run(["mkfs.exfat", "-q", self.card], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["mkfs.ext4", "-qF", self.storage], check=True)

    def boot(self, plan, more="", cut=None):
        """What the guest said. cut=(line, seconds) ends the power that long after the line."""
        drives = [x for path in (self.card, self.storage) for x in
                  ("-drive", f"file={path},format=raw,if=none,id={path.name},cache=writeback",
                   "-device", f"virtio-blk-pci,drive={path.name}")]
        drives += [x for path, name in self.drives for x in
                   ("-drive", f"file={path},format=raw,if=none,id={name},readonly=on", "-device", f"virtio-blk-pci,drive={name}")]
        process = subprocess.Popen(
            [os.environ.get("QEMU_AARCH64", "qemu-system-aarch64"), "-machine", "virt,gic-version=2", "-accel", "tcg",
             "-cpu", "cortex-a53", "-smp", "2", "-m", "768", "-nodefaults", "-nographic", "-serial", "stdio",
             "-nic", "user,model=virtio-net-pci", "-no-reboot", *drives, "-kernel", self.image, "-initrd", self.initrd,
             "-append", f"rdinit=/init console=ttyAMA0 loglevel=4 panic=-1 bird_release=v1 {more} plan={plan}"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True, errors="replace")
        began = time.monotonic()
        guard = threading.Timer(self.limit, process.kill)
        guard.start()
        self.said, self.at, killer = [], [], None
        for line in process.stdout:
            line = line.strip()
            self.at.append((time.monotonic(), line))
            self.said.append(line)
            if cut and killer is None and line == cut[0]:
                killer = threading.Timer(cut[1], process.kill)
                killer.start()
        process.wait()
        guard.cancel()
        (self.folder/"log").open("a").write("\n".join([f"== {plan} {more} {cut}", *(f"{at - began:6.1f} {line}" for at, line in self.at), ""]))
        if not cut:
            self.need(any("Power down" in x for x in self.said), "it never switched off")
            self.need(not [x for x in self.said if re.search("in vain|stays open|panic|does not mount", x)], "trouble")
            for line in self.said:  # an app stays mounted until power-off or its removal, once
                self.need(not line.startswith("GUEST mounts") or line in ("GUEST mounts 0 loops 0", "GUEST mounts 1 loops 1"), line)
        return self.said

    def need(self, true, why):
        if not true:
            raise AssertionError(f"{self.name}: {why}\n" + "\n".join(self.said[-60:]))

    def says(self, *lines):
        """These lines, in this order."""
        rest = iter(self.said)
        for line in lines:
            self.need(any(line in x for x in rest), f"never said {line!r} (in this order)")

    def installed(self):
        return sorted(x.split("\t")[1] + "-" + x.split("\t")[2] for x in self.said if x.startswith("GUEST list app"))

    def check(self):
        """The drive as the next start finds it, repaired as birdOS does at start."""
        done = subprocess.run(["fsck.exfat", "-p", self.card], capture_output=True, text=True)
        self.need(done.returncode in (0, 1), done.stdout + done.stderr)


def whole(m):
    """Copied onto the card, added, opened from the store, closed, opened from the menu, removed."""
    m.boot("store:aawa,app:clock,app:clock/crash,app:clock,app:clock/leave,show,store:axaawbbb,show,app:clock,off",
           "offline seed=clock-1.birdapp")
    m.says("GUEST menu store:aawa", "GUEST app clock-1 plain home=/storage/.config/bird-apps/clock opened=1",
           "GUEST menu app:clock", "GUEST app clock-1 plain", "GUEST menu app:clock/crash", "GUEST app clock-1 crash",
           "GUEST screen", "GUEST menu app:clock", "opened=4", "GUEST menu app:clock/leave", "GUEST app clock-1 leave",
           "GUEST menu show", "GUEST list app\tclock\t1", "GUEST copy *.birdapp", "GUEST menu store:axaawbbb",
           "GUEST menu show", "GUEST list bird-apps 1", "GUEST home clock", "GUEST menu app:clock", "GUEST screen", "GUEST menu off")
    m.need(m.said.count("GUEST file clock-1.birdapp") == 1, "the package is still there after removing")


def network(m):
    """A catalogue, a download that loses its connection twice, an update."""
    m.boot("store:laawbbb,show,app:clock,off")
    m.need(m.installed() == ["clock-2"], "not installed")
    m.says("GUEST app clock-2 plain")
    parts = [first for path, first in Server.log if path == "/clock-2.birdapp"]
    m.need(len(parts) == 3 and 0 == parts[0] < parts[1] < parts[2], f"it did not go on where it stopped: {parts}")
    m.check()


def hang(m):
    """The server says nothing more. B leaves, the menu is back, and later it goes on."""
    m.boot("store:ldaagbbb,show,off")
    m.need(m.installed() == [], "installed half a download")
    m.says("GUEST file .get-slow-1.birdapp")
    Server.hang.discard("/slow-1.birdapp")
    m.boot("store:daawbbb,show,app:slow,off")
    m.says("GUEST list app\tslow\t1", "GUEST app slow-1 plain")
    m.need("GUEST file .get-slow-1.birdapp" not in m.said, "the part is left over")


def full(m):
    """No room: said before anything is written, and the copy stays the person's."""
    m.boot("store:aabb,show,off", "offline seed=clock-1.birdapp leave=8")
    m.need(m.installed() == [] and "GUEST copy clock-1.birdapp" in m.said, "it added without room")
    m.need(not [x for x in m.said if x.startswith("GUEST file clock") or "file .get" in x], "it left something")


def cuts(work, image, initrd, pool, name, before, keys, press, states, finish, steps):
    """The power ends at `steps` moments between the last press and the end of the work."""
    start = Machine(work, name, image, initrd)
    if before:
        start.boot("store:aawbbb,off", "offline " + before)
    shutil.copy(start.card, start.folder/"card.0")
    shutil.copy(start.storage, start.folder/"storage.0")
    seed = {"add": "offline seed=clock-1.birdapp", "update": "offline seed=clock-2.birdapp"}.get(name, "offline")

    def fresh(n):
        m = Machine(work, f"{name}-{n}", image, initrd)
        shutil.copy(start.folder/"card.0", m.card)
        shutil.copy(start.folder/"storage.0", m.storage)
        return m
    whole_run = fresh("all")
    whole_run.boot(f"store:{keys}wbbb,off", seed)
    began = [t for t, line in whole_run.at if line == f"GUEST press {press}"][0]
    span = [t for t, line in whole_run.at if line == "GUEST press b"][0] - began

    def one(n):
        m = fresh(n)
        # The first 0.7 seconds after this key are only the next key's wait.
        m.boot(f"store:{keys}wbbb,off", seed, cut=(mark, 0.6 + (n + 0.5) * (span - 0.6) / steps))
        m.check()
        m.boot("show,off")
        first = m.installed()
        m.boot("store:b,show,off", "offline")
        now = m.installed()
        m.need(now in states and first in (states + [[]]), f"cut {n} left {first}, then {now}")
        copy = [x for x in m.said if x.startswith("GUEST copy clock")]
        m.need(now == finish or bool(copy) == ("seed" in seed), f"cut {n}: the copy is gone and nothing is installed")
        if now != finish:
            m.boot(f"store:{keys}wbbb,show,off", "offline")
            m.need(m.installed() == finish, f"cut {n}: again did not end well")
        elif copy:
            m.says("GUEST list app")
        if finish:
            m.boot("app:clock,off")
            m.says(f"GUEST app {finish[0]} plain")
        shutil.rmtree(m.folder)
        return tuple(now)
    mark = f"GUEST press {press}"
    seen = list(pool.map(one, range(steps)))
    return ", ".join(f"{seen.count(s)}x {' '.join(s) or 'nothing'}" for s in dict.fromkeys(seen))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("image", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("--only", default="")
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    parser.add_argument("--keep", type=Path, help="work here and leave everything")
    options = parser.parse_args()
    temp = None if options.keep else tempfile.TemporaryDirectory()
    work = (options.keep or Path(temp.name)).resolve()
    work.mkdir(exist_ok=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    initrd = build(work, options.root.resolve(), server.server_port)
    Server.folder = work/"web"
    Server.folder.mkdir()
    package(work, work/"key", "slow", 1)
    for name in ("clock-2", "slow-1"):
        shutil.copy(work/f"{name}.birdapp", Server.folder)
    A.catalogue(Server.folder, f"http://10.0.2.2:{server.server_port}", Server.folder/"apps.tsv")
    Server.drop["/clock-2.birdapp"] = 2
    Server.hang.add("/slow-1.birdapp")
    image, failed = options.image.resolve(), 0
    with ThreadPoolExecutor(options.jobs) as pool:
        jobs = {f.__name__: pool.submit(f, Machine(work, f.__name__, image, initrd))
                for f in (whole, network, hang, full) if options.only in f.__name__}
        for name, job in jobs.items():
            try:
                job.result()
                print(f"ok {name}", flush=True)
            except AssertionError as error:
                failed = 1
                print(f"FAIL {error}", flush=True)
        for name, before, keys, press, states, finish, steps in (
                ("add", "", "aa", "a", [[], ["clock-1"]], ["clock-1"], 8),
                ("update", "seed=clock-1.birdapp", "aa", "a", [["clock-1"], ["clock-2"]], ["clock-2"], 8),
                ("remove", "seed=clock-1.birdapp", "axa", "x", [["clock-1"], []], [], 6)):
            if options.only not in f"cuts-{name}":
                continue
            try:
                print(f"ok cuts-{name}:", cuts(work, image, initrd, pool, name, before, keys, press, states, finish, steps), flush=True)
            except AssertionError as error:
                failed = 1
                print(f"FAIL {error}", flush=True)
    sys.exit(failed)


if __name__ == "__main__":
    main()
