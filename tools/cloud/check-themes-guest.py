#!/usr/bin/env python3
"""Choose, use, update, break and remove an added theme on an emulated ARM64 machine (a
chosen menu takes over without a restart),
the same with a theme file the person converted, and with a look's own digits.

usage: check-themes-guest.py IMAGE ROOT PYTHON_ROOT [--only WORD] [--cuts N]

Every start boots the archive that the card's own selector names, read out of
the FAT volume as the loader would. In the guest: bird-init, supervisor.sh,
bird-scope, bird-store and themes.py as shipped, a FAT BIRD, an exFAT games
drive, a read-only SYSTEM and real buttons. Stand-ins: the two menus (they say
who they are and do what plan= says), /init, the panel (a file), the message
screen and the loader's own check.

IMAGE and ROOT are as for check-apps-guest.py, with update-guest.config added to
the kernel's. PYTHON_ROOT is as for check-update-guest.py. Also needs mtools,
dosfstools, exfatprogs and mksquashfs. About five minutes on four cores. The
times are an emulator's and say nothing about a handheld.

--cuts N ends QEMU at N moments spread over the choosing. Every single card
write is check-update-writes.py's subject.
"""
import argparse
import importlib
import importlib.util
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"kernel/rocknix/tests"), str(ROOT/"kernel/rocknix/provision")]
import offline as u
import themes as t
fixtures = importlib.import_module("test-offline")
add_update = importlib.import_module("test-handheld").add_update


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    made = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(made)
    return made


A = module("app", ROOT/"tools/apps/app.py")
apps = module("apps_guest", ROOT/"tools/cloud/check-apps-guest.py")
MIB = 1 << 20

INIT = r"""#!/bin/busybox sh
/bin/busybox --install -s /bin
export PATH=/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t tmpfs run /run
mkdir -p /run/bird
/opt/bird/bird-launcher & menu=$!
i=0; until [ -b /dev/vdd ]; do i=$((i+1)); [ $i -lt 200 ] || { echo "GUEST no card"; poweroff -f; }; usleep 50000; done
mount -t squashfs -o ro /dev/vdc /sysroot || echo "GUEST SYSTEM does not mount"
mount -t vfat -o ro,noatime,shortname=mixed,iocharset=iso8859-1 /dev/vda /sysroot/flash || echo "GUEST BIRD does not mount"
mount -t ext4 /dev/vdd /sysroot/storage || echo "GUEST STORAGE does not mount"
mkdir -p /sysroot/storage/bird-data /sysroot/storage/.config
mount -t exfat /dev/vdb /sysroot/storage/bird-data || echo "GUEST games drive does not mount"
mkdir -p /sysroot/storage/bird-data/Bird/log /sysroot/storage/bird-data/Bird/state
if [ ! -e /sysroot/storage/bird-data/Bird/runtime ]; then
	cp -r /sysroot/seed/. /sysroot/storage/bird-data/
	truncate -s 268435456 /sysroot/storage/bird-data/Bird/runtime/storage.ext4
	sync
fi
truncate -s 1382400 /dev/fb0
ln -s vdb /dev/mmcblk0p2
mount -t tmpfs power /sys/class/power_supply; mkdir /sys/class/power_supply/battery
echo 80 >/sys/class/power_supply/battery/capacity
for name in bird-launcher bird-input-tester fixed-storage.sh supervisor.sh first-frame-prep.sh; do
	[ -e /sysroot/flash/bird/$name ] || echo "GUEST no $name"
done
printf 'contract_revision=bird-application-v1\npublished_uptime=1.0\n' >/run/bird/application-contract-ready
wait $menu; echo "GUEST early menu ended $?"
mkfifo /run/pad; mount -t tmpfs tmp /sysroot/tmp; mount -t tmpfs var /sysroot/var
mount --move /dev /sysroot/dev; mount --move /proc /sysroot/proc
mount --move /sys /sysroot/sys; mount --move /run /sysroot/run
exec switch_root /sysroot /usr/lib/systemd/systemd
"""

# The early program of a menu: says who it is, then leaves with what early=
# says: an action and the address of an app, or a crash.
EARLY = r"""
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static void put(const char *name, const char *text)
{
    char path[80];
    snprintf(path, sizeof(path), "/run/bird/%s", name);
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    write(fd, text, strlen(text));
    close(fd);
}
int main(void)
{
    char line[2048] = "", address[64] = "", text[80];
    int fd = open("/proc/cmdline", O_RDONLY), action = 13;
    read(fd, line, sizeof(line) - 1);
    char *early = strstr(line, " early=");
#ifdef THEME
    int picture = open(PICTURE, O_RDONLY), n = read(picture, text, sizeof(text) - 1);
    text[n < 0 ? 0 : n] = 0;
    text[strcspn(text, "\n")] = 0;
    printf("GUEST early %s number %d with %s", THEME, NUMBER, text);
    n = read(open("/opt/bird/theme/choice", O_RDONLY), text, sizeof(text) - 1);
    text[n < 0 ? 0 : n] = 0;
    printf(" digits %s\n", text);
#else
    printf("GUEST early ours, theme folder %s\n", access("/opt/bird/theme", F_OK) ? "absent" : "there");
#endif
    fflush(stdout);
    if (early && !strncmp(early, " early=crash", 12))
        raise(SIGSEGV);
    if (early)
        sscanf(early, " early=%d:%60s", &action, address);
#ifdef THEME
    put("bird-first-frame-ready", THEME "\n");
#else
    put("bird-first-frame-ready", "");
#endif
    snprintf(text, sizeof(text), "%s\n", address);
    if (*address)
        put("bird-launch-request", text);
    snprintf(text, sizeof(text), "%d\n", action);
    put("bird-launch-action", text);
    return action;
}
"""

# One word of plan= for each later start of a menu:
#   app:ADDRESS[:KEYS]   opens a row and presses KEYS on the page it brings
#   add:FILE  remove:ID  the store's work, then the store's way out
#   own:WORD  digits:N   what the person or a look puts on the card
#   crash  show  off
# --try is how themes.py asks whether a converted theme may be taken.
MENU = r"""#!/bin/bash
if [ "$1" = --try ]; then
	read -r word <"$2"
	[ "$word" != bad ] || kill -SEGV $$
	exit 0
fi
exec >/dev/console 2>&1
read -r line </proc/cmdline
plan=${line##*plan=} plan=${plan%% *} n=0
[ ! -r /run/menus ] || read -r n </run/menus
echo $((n + 1)) >/run/menus
IFS=, read -ra steps <<<"$plan"
step=${steps[n]:-off}
echo "GUEST later NAME $step"
: >/run/bird/bird-first-frame-ready
sleep 0.3
case $step in
app:*)
	IFS=: read -r _ address keys <<<"$step"
	echo "$address" >/run/bird/bird-launch-request
	[ -z "$keys" ] || (
		# Not the one writing the last choice behind this menu: it holds the pad too.
		asks() { for p in $(pidof python3); do
			grep -q write /proc/$p/cmdline || ! busybox ls -l /proc/$p/fd | grep -q /dev/input || return 0
		done; return 1; }
		until asks 2>/dev/null; do usleep 200000; done
		sleep 1
		for ((i = 0; i < ${#keys}; i++)); do echo "GUEST press ${keys:i:1}"; echo "${keys:i:1}" >/run/pad; sleep 1; done
	) &
	exit 23 ;;
add:*|remove:*) echo "${step/:/ }" >/run/store; echo store >/run/bird/bird-launch-request; exit 23 ;;
own:*) printf '%s\n%04000d' "${step#*:}" 0 >/storage/bird-data/Bird/app-files/plumage/start.bird; exit 13 ;;
digits:*) echo "${step#*:}" >/storage/bird-data/Bird/state/theme-choice-plain; exit 13 ;;
crash) kill -SEGV $$ ;;
show)
	sed 's/^/GUEST list /' /storage/bird-data/Bird/apps/installed.tsv
	grep -c /run/bird/apps /proc/mounts | sed 's/^/GUEST mounts /'
	sed -n 's/^/GUEST log /p' /storage/bird-data/Bird/log/*supervisor* | grep -E 'theme|menu='
	exit 13 ;;
off) exit 11 ;;
esac
"""

OWN_BODY = b"mine\n" + bytes(4000)
OWN = f"{t.OWN}-" + t.number_of(b"1\n" + OWN_BODY)
WAIT = "exec busybox sleep 9999"
STORE = r"""#!/bin/bash
read -r verb what </run/store
[ "$verb" != add ] || what=/storage/bird-data/$what
/usr/bin/bird-store-real "$verb" "$what" >/dev/console 2>&1
echo "GUEST store $verb $?" >/dev/console
"""


def cc(out, source, *flags):
    subprocess.run([os.environ.get("CC", "aarch64-linux-gnu-gcc"), "-std=gnu11", "-Os", "-mcpu=cortex-a53", "-w",
                    *flags, "-o", out, source], check=True)


class Card:
    """One set of drives, started from whatever its selector says."""

    def __init__(self, made, folder):
        self.made, self.folder, self.said = made, folder, []
        folder.mkdir()
        for name in ("bird", "data", "storage"):
            shutil.copy(made/name, folder/name)

    def archive(self):
        """What the loader would read, and what the selector names it."""
        out = self.folder/"read"
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir()
        subprocess.run(["mcopy", "-n", "-s", "-i", self.folder/"bird", "::", out], check=True, stdout=subprocess.DEVNULL)
        self.tree = out
        path, = re.findall(r"(?m)^ *INITRD (\S+)$", (out/u.SELECTOR).read_text())
        return path, out/path[1:]

    def boot(self, plan, more="", cut=None):
        path, archive = self.archive()
        drives = []
        for name in ("bird", "data", "system", "storage"):
            file = (self.made if name == "system" else self.folder)/name
            drives += ["-drive", f"file={file},format=raw,if=none,id={name},cache=writeback" +
                       (",readonly=on" if name == "system" else ""), "-device", f"virtio-blk-pci,drive={name}"]
        process = subprocess.Popen(
            [os.environ.get("QEMU_AARCH64", "qemu-system-aarch64"), "-machine", "virt,gic-version=2", "-accel", "tcg",
             "-cpu", "cortex-a53", "-smp", "4", "-m", "768", "-nodefaults", "-nographic", "-serial", "stdio", "-nic",
             "none", "-no-reboot", *drives, "-kernel", self.made/"Image", "-initrd", archive, "-append",
             f"console=ttyAMA0 loglevel=4 panic=-1 bird_release=v1 {more} plan={plan}"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True, errors="replace")
        guard = threading.Timer(90, process.kill)
        guard.start()
        self.said = [f"== {path} {plan} {more}"]
        for line in process.stdout:
            self.said.append(line.strip())
            if cut is not None and line.startswith("GUEST press"):
                threading.Timer(cut, process.kill).start()
        process.wait()
        guard.cancel()
        with (self.folder/"log").open("a") as log:
            log.write("\n".join(self.said) + "\n")
        self.need(not [x for x in self.said if re.search("panic|does not mount|GUEST no ", x)], "trouble")
        if cut is None:
            self.need(any("Power down" in x or "Restarting system" in x for x in self.said), "it never switched off")
        return self

    def need(self, true, why):
        if not true:
            raise AssertionError(f"{why}\n" + "\n".join(self.said[-60:]))

    def says(self, *lines):
        rest = iter(self.said)
        for line in lines:
            self.need(any(line in x for x in rest), f"never said {line!r} (in this order)")
        return self

    def starts(self, theme):
        """The next start: ours (None) or a theme, whole, on a clean FAT volume."""
        path, archive = self.archive()
        want = f"/bird-menu/v1/{theme}.cpio.gz" if theme else f"/bird-releases/v1/{t.ARCHIVE}"
        self.need(path == want, f"the selector names {path}, not {want}")
        names = [name for _, body in t.pieces(t.start_archive(archive)) for name, _ in t.entries(body)]
        self.need(t.MENU in names and "init" in names, "not a whole archive")
        left = [p.name for p in self.tree.glob("bird-menu/*/*")]
        self.need(left == ([f"{theme}.cpio.gz"] if theme else []), f"left behind: {left}")
        done = subprocess.run(["fsck.fat", "-n", self.folder/"bird"], capture_output=True, text=True)
        self.need(not done.returncode, done.stdout)
        return self


def package(work, key, build_key, number, name="plain", picture="/opt/bird/theme/picture"):
    folder = work/f"{name}-{number}"
    for part in ("bin", "early", "LICENSES"):
        (folder/part).mkdir(parents=True)
    (folder/"LICENSES/x").write_text("GPL\n")
    (work/"early.c").write_text(EARLY)
    cc(folder/"early/menu", work/"early.c", "-static", f'-DTHEME="{name}"', f"-DNUMBER={number}", f'-DPICTURE="{picture}"')
    (folder/"early/picture").write_text(f"picture {number}")
    (folder/"bin/menu").write_text(MENU.replace("NAME", f"{name}-{number}"))
    (folder/"bin/menu").chmod(0o755)
    (folder/"app.tsv").write_text(
        f"birdapp\t1\nid\t{name}\nnumber\t{number}\nversion\t1.{number}\nname\tPlain\nabout\tA test menu\n"
        "license\tGPL-2.0-or-later\nsource\thttps://example.org/\nstart\tscreen\tbin/menu\n"
        f"row\t{A.THEMES}\t{name.upper()}\nmenu\t1\n")
    out = work/f"{name}-{number}.birdapp"
    A.pack(folder, key, out, build_key)
    return out


def make(work, image, system, python):
    """The drives of a card that holds build v1 and an installed theme."""
    made = work/"made"
    made.mkdir()
    shutil.copy(image, made/"Image")
    keys = {}
    for name in ("build", "apps"):
        keys[name] = work/name
        subprocess.run(["openssl", "genrsa", "-out", work/name, "3072"], check=True, stderr=subprocess.DEVNULL)
        subprocess.run(["openssl", "pkey", "-in", work/name, "-pubout", "-out", work/f"{name}.pubs"], check=True)

    # SYSTEM: the programs of check-apps-guest.py, with Python over them.
    initrd = apps.build(work, system, 1)
    initrd.unlink()
    root = work/"root"
    shutil.copytree(python/"usr", root/"usr", symlinks=True, dirs_exist_ok=True)
    if not (root/"usr/bin/python3").exists():
        (root/"usr/bin/python3").symlink_to(next((root/"usr/bin").glob("python3.*")).name)
    shutil.rmtree(root/"flash")
    shutil.rmtree(root/"seed")
    (root/"init").unlink()
    (root/"flash").mkdir()
    (root/"usr/bin/bird-store").rename(root/"usr/bin/bird-store-real")
    (root/"usr/bin/bird-store").write_text(STORE)
    (root/"usr/bin/bird-store").chmod(0o755)
    # The services beside the supervisor: they wait, or are done at once.
    for name, body in (("usr/bin/bird-ready", '[ "$1" != storage ] || /usr/bin/pad &'),
                       ("usr/bin/seatd", WAIT), ("usr/bin/pipewire", WAIT), ("usr/bin/bird-dev", f'[ "$1" != watch ] || {WAIT}')):
        (root/name).parent.mkdir(parents=True, exist_ok=True)
        (root/name).write_text(f"#!/bin/sh\n{body}\n")
        (root/name).chmod(0o755)
    # The build: its archive has two parts, like a real one.
    fixtures.archive = lambda version: b""
    early = work/"early-ours"
    (work/"early.c").write_text(EARLY)
    cc(early, work/"early.c", "-static")
    tools = [t.entry(d, 0o40755) for d in ("bin", "dev", "proc", "sys", "run", "sysroot", "opt", "opt/bird")]
    tools += [t.entry("bin/busybox", 0o100755, (system/"usr/bin/busybox").read_bytes())]
    base = t.packed(tools)
    ours = t.packed([t.entry("init", 0o100755, INIT.encode()),
                     t.entry("loader.sh", 0o100644, b"BIRD_LOADER_RELEASE=v1\n"),
                     t.entry("opt/bird/launcher-base.xrgb", 0o100644, random.Random(1).randbytes(100000)),
                     t.entry(t.MENU, 0o100755, early.read_bytes())])
    fixtures.archive = lambda version: base + bytes(-len(base) % 512) + ours
    bundle = work/"bundle"
    fixtures.fixture(bundle/"boot", bundle/"runtime", "v1", [])
    bird = bundle/"boot/bird"
    files = {"bird-launcher": MENU.replace("NAME", "ours"), "fixed-storage.sh": "#!/bin/sh\nexit 0\n",
             "bird-fixed-controls": f"#!/bin/sh\n{WAIT}\n", "bird-powerstate": f"#!/bin/sh\n{WAIT}\n",
             "bird-input-tester": '#!/bin/sh\necho "GUEST screen $*" >/dev/console\n',
             "supervisor.sh": (ROOT/"kernel/rocknix/stock-root/supervisor.sh").read_text().replace(
                 "RELEASE_ID=v0.0.0-unbuilt", "RELEASE_ID=v1"),
             "first-frame-prep.sh": (ROOT/"kernel/rocknix/stock-root/first-frame-prep.sh").read_text()}
    rows = (bundle/"boot/deploy-manifest.tsv").read_text()
    rows = "".join(line + "\n" for line in rows.splitlines() if line.split("\t")[1] not in {"bird/"+n for n in files}
                   or line.split("\t")[0] != "file")
    for name, body in files.items():
        (bird/name).write_text(body)
        size, sha = u.record(bird/name)
        rows += f"file\tbird/{name}\t644\t{size}\t{sha}\n"
    (bundle/"boot/deploy-manifest.tsv").write_text(rows)
    add_update(bundle/"boot", work/"build.pubs")
    # There is no loader on this card, and these two only guard it.
    handheld = bundle/"boot/update/handheld.py"
    text = handheld.read_text()
    handheld.write_text(text.replace('\nif __name__ == "__main__":', '\ndef check_loader(disk):\n    return None\n\n\n'
                                     'if __name__ == "__main__":'))
    shutil.copy(work/"apps.pubs", bundle/"boot/update/apps.pubs")
    lines = [line for line in (bundle/"boot/deploy-manifest.tsv").read_text().splitlines() if "\tupdate/" not in line]
    for path in sorted((bundle/"boot/update").iterdir()):
        size, sha = u.record(path)
        lines.append(f"file\tupdate/{path.name}\t644\t{size}\t{sha}")
    (bundle/"boot/deploy-manifest.tsv").write_text("\n".join(lines) + "\n")
    (bundle/"boot/.complete").write_text(u.record(bundle/"boot/deploy-manifest.tsv")[1] + "\n")
    u.sign_build(bundle, keys["build"], 1, 0)

    tree = work/"tree"
    shutil.copytree(bundle/"boot", tree/"bird-releases/v1")
    fixtures.put(tree, u.SELECTOR, (bundle/"boot"/u.SELECTOR).read_bytes())
    shutil.copytree(bird, tree/"bird")  # The start binds the release's folder here.
    subprocess.run(["mkfs.vfat", "-F", "32", "-C", made/"bird", str(128*1024)], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["mcopy", "-s", "-i", made/"bird", *tree.iterdir(), "::"], check=True)

    seed = root/"seed"
    shutil.copytree(bundle/"runtime", seed/"Bird/runtime/v1")
    for name in u.BUILD_MEMBERS:
        shutil.copy(bundle/name, seed/f"Bird/runtime/v1.{name}")
    fixtures.put(seed, "Bird/layout", b"bird-layout-v1-A\n")
    fixtures.put(seed, "Bird/runtime/storage.ext4", bytes(1080) + b"\x53\xef")
    (seed/"Bird/apps").mkdir()
    for number in (1, 2):
        shutil.copy(package(work, keys["apps"], keys["build"], number), seed)
    clock = apps.package(work, keys["apps"], "clock", 1, 4096)
    converted = package(work, keys["apps"], keys["build"], 1, t.OWN_APP, "/opt/bird/theme/start.bird")
    fixtures.put(seed, t.OWN_FILE, OWN_BODY)
    lines = []
    for file in (seed/"plain-1.birdapp", clock, converted):
        app = A.read(file)
        shutil.copy(file, seed/"Bird/apps"/f"{app['id']}-{app['number']}.birdapp")
        lines += A.installed(app, file.stat().st_size)
    (seed/"Bird/apps/installed.tsv").write_text(
        "bird-apps 1\n" + "".join(x + "\n" for x in lines) + f"end\t{len(lines)}\n")
    subprocess.run(["mksquashfs", root, made/"system", "-comp", "lz4", "-all-root", "-no-progress", "-quiet"],
                   check=True, stdout=subprocess.DEVNULL)
    for name, size, tool in (("data", 400, ["mkfs.exfat", "-q"]), ("storage", 32, ["mkfs.ext4", "-qF"])):
        with (made/name).open("wb") as f:
            f.truncate(size*MIB)
        subprocess.run([*tool, made/name], check=True, stdout=subprocess.DEVNULL)
    return made


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("image", "root", "python"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--only", default="")
    parser.add_argument("--cuts", type=int, default=12)
    parser.add_argument("--keep", type=Path)
    args = parser.parse_args()
    work = Path(tempfile.mkdtemp(prefix="bird-themes-"))
    failed = 0

    def case(name, act, *more):
        nonlocal failed
        if args.only not in name:
            return
        card = Card(made, work/name.replace(" ", "-"))
        try:
            act(card, *more)
            print("ok  ", name, flush=True)
        except (AssertionError, subprocess.CalledProcessError, ValueError) as error:
            failed += 1
            print("FAIL", name, error, flush=True)

    def choose(card):
        # The chosen menu is up at once, without a restart, and the next start has it.
        card.starts(None).boot("app:plain:a", "early=13")
        card.says("GUEST early ours, theme folder absent", "GUEST later ours", "GUEST press a",
                  "GUEST later plain-1 off").starts("plain-1")
        card.need(not any("Restarting system" in x for x in card.said), "it restarted")
        return card

    def whole(card):
        choose(card).boot("app:clock,app:plain:b,off", "early=23:clock")
        card.says("GUEST early plain number 1 with picture 1", "GUEST app clock-1", "GUEST later plain-1 app:clock",
                  "GUEST app clock-1", "GUEST later plain-1 app:plain:b", "GUEST press b", "GUEST later plain-1 off")
        card.starts("plain-1").boot("app:plain:a", "early=13")
        card.says("GUEST early plain", "GUEST later plain-1", "GUEST press a", "GUEST later ours off").starts(None)
        card.boot("off", "early=13").says("GUEST early ours, theme folder absent", "GUEST later ours off")
        # There and back with the same start, and the page is where it was.
        card.boot("app:plain:a,app:plain:a,show,off", "early=13")
        card.says("GUEST later ours app:plain:a", "GUEST later plain-1 app:plain:a", "GUEST later ours show",
                  "GUEST log bird menu").starts(None)

    def crashes(card):
        choose(card).boot("app:clock,off", "early=crash")
        card.says("GUEST early plain", "GUEST early menu ended 139", "GUEST later ours app:clock", "GUEST later ours off")
        card.boot("crash,off", "early=13")
        card.says("GUEST later plain-1 crash", "GUEST screen --notice THE MENU STOPPED", "GUEST later ours off")
        card.boot("off", "early=13").says("GUEST later plain-1 off")  # Once more at the next start.

    def stops(card):
        """A menu chosen just now that stops gives way to the one before, on the card too."""
        card.starts(None).boot("app:plain:a,crash,off", "early=13")
        card.says("GUEST later plain-1 crash", "GUEST screen --notice THE MENU STOPPED THE MENU BEFORE IT IS BACK.",
                  "GUEST later ours off").starts(None)
        card.boot("off", "early=13").says("GUEST early ours, theme folder absent", "GUEST later ours off")

    def converted(card):
        """A theme without a signature: tried first, and out of the start after one crash."""
        def again():
            card.starts(None).boot("app:plumage:a", "early=13").says("GUEST press a").starts(OWN)
        again()
        card.boot("app:clock,off", "early=23:clock")
        card.says("GUEST early plumage number 1 with mine", "GUEST app clock-1", "GUEST later plumage-1 app:clock",
                  "GUEST later plumage-1 off").starts(OWN)
        card.boot("off", "early=crash")
        card.says("GUEST early plumage", "GUEST early menu ended 139", "GUEST screen --notice YOUR THEME STOPPED",
                  "GUEST later ours off")
        again()
        card.boot("crash,off", "early=13")
        card.says("GUEST later plumage-1 crash", "GUEST screen --notice YOUR THEME STOPPED", "GUEST later ours off")
        card.starts(None).boot("own:bad,app:plumage:aa,show,off", "early=13")
        card.says("GUEST press a", "GUEST log bird theme: it would stop the menu", "GUEST later ours off").starts(None)

    def digits(card):
        choose(card).boot("digits:2071,app:plain:aa,off", "early=13")
        card.says("GUEST early plain number 1", "GUEST press a", "GUEST later plain-1 off").starts("plain-1")
        card.boot("off", "early=13").says("GUEST early plain number 1 with picture 1 digits 2071", "GUEST later plain-1 off")

    def updated(card):
        choose(card).boot("add:plain-2.birdapp,off", "early=13")
        card.says("GUEST later plain-1", "GUEST store add 0", "GUEST later plain-2 off").starts("plain-2")
        card.boot("off", "early=13").says("GUEST early plain number 2 with picture 2", "GUEST later plain-2 off")

    def removed(card):
        choose(card).boot("remove:plain,off", "early=13")
        card.says("GUEST later plain-1", "GUEST store remove 0", "GUEST later ours off").starts(None)
        card.boot("off", "early=13").says("GUEST early ours", "GUEST later ours off")

    def damaged(card):
        """The theme's part of the archive rots on the card. The tools before it still start."""
        choose(card)
        path, archive = card.archive()
        body = bytearray(archive.read_bytes())
        last = len(t.pieces(u.apart(bytes(body))[0])[-1][0])
        body[-last//2] ^= 0xff
        rotten = card.folder/"rotten"
        rotten.write_bytes(body)
        subprocess.run(["mcopy", "-o", "-i", card.folder/"bird", rotten, "::"+path], check=True)
        real = card.archive
        card.boot("app:plain:a", "early=13").says("GUEST early menu ended", "GUEST later ours", "GUEST press a")
        assert real()[0] == f"/bird-releases/v1/{t.ARCHIVE}", "the way back did not work"
        card.boot("off", "early=13").says("GUEST early ours", "GUEST later ours off")

    def cut(card, seconds):
        card.boot("app:plain:a", "early=13", cut=seconds)
        path, archive = card.archive()
        t.pieces(t.start_archive(archive))  # Whole, whichever it is.
        subprocess.run(["fsck.fat", "-a", card.folder/"bird"], stdout=subprocess.DEVNULL)
        chosen = "bird-menu" in path
        card.boot("app:plain:b,off" if chosen else "app:plain:a", "early=13").starts("plain-1")
        card.boot("off", "early=13").says("GUEST early plain", "GUEST later plain-1 off")
        print(f"     {seconds:.2f} s after the press: {'the theme' if chosen else 'ours'}", flush=True)

    try:
        made = make(work, args.image, args.root, args.python)
        case("chosen and back", whole)
        case("crashes", crashes)
        case("new menu stops", stops)
        case("converted", converted)
        case("digits", digits)
        case("updated", updated)
        case("removed", removed)
        case("damaged", damaged)
        pick = random.Random(7)
        for n in range(args.cuts):
            case(f"cut {n}", cut, 4*(n + pick.random())/args.cuts)
        print("FAILED" if failed else "ok")
        return failed
    finally:
        if args.keep:
            args.keep.mkdir(parents=True, exist_ok=True)
            for log in work.glob("*/log"):
                shutil.copy(log, args.keep/f"{log.parent.name}.txt")
        shutil.rmtree(work)


if __name__ == "__main__":
    sys.exit(main())
