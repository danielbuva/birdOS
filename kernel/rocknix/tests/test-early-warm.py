#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The early reader of the settings (tools/system/early-warm.c) asks for the files that bird-ready
compares, for no other, whatever is missing. As the build makes it, it goes on with the menu's
shell behind them, and asks for nothing twice."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("cc")
if not CC:
    print("SKIP: no C compiler")
    sys.exit(77)

ready = (ROOT / "tools/system/bird-ready.c").read_text()
names = {n: v for n, v in re.findall(r'^#define (\w+) ((?:\w+ )?"[^"]*")', ready, re.M)}


def full(text):
    """A path of bird-ready.c as the compiler sees it."""
    out = "".join(names[w] if w in names else w for w in re.findall(r'"[^"]*"|\w+', text))
    while not re.fullmatch(r'(?:"[^"]*")*', out := re.sub(r"\b[A-Z]+\b", lambda m: names[m[0]], out).replace(" ", "")):
        pass
    return out.replace('"', "")


def table(name, first=True):
    body = re.search(rf"\b{name}\[\] = \{{\n(.*?)\}};", ready, re.S)[1]
    found = re.findall(r'^    \{ (\w+ "[^"]*"|"[^"]*"),', body, re.M) if first else \
        re.findall(r'(\w+ "[^"]*"|"[^"]*")(?:,|\s*$)', body.rstrip())
    return [full(x) for x in found]


reads = [full('SETTINGS')] + table("fixed") + table("copies") + [full("UNIT")]
looks = table("links") + table("looked_at", False)
assert len(reads) >= 15 and len(looks) >= 11, (reads, looks)
DATA = "/storage/bird-data/"
want = {("read", p) for p in reads} | {("look", p) for p in looks} | {("read", "/usr/bin/bird-ready")}
hook = (ROOT / "kernel/rocknix/stock-root/mount-storage.sh").read_text()
# In front of them, what /init opens next: the folders to join and the one an update would lie in.
folders = re.search(r"^mkdir -p /run/bird-data ((?:/storage/\S+ ?)+)$", hook, re.M)[1].split()
joined = [DATA + x for x in re.findall(r"^mount --bind /storage/bird-data/(\w+) /storage/", hook, re.M)]
assert folders == ["/storage/bird-data", "/storage/roms", "/storage/media"] and len(joined) == 2
urgent = [["look", x.split("/", 2)[2]] for x in folders] + [["list", ".update"]] + [["look", x[len(DATA):]] for x in joined]
# Then the two folders that the hand-over looks through, the machine's own number, and PID 1's folders. Of a path
# whose parent folder is on the list by itself, only the longest is asked for.
over = re.findall(r'!empty\(root, "storage/([^"]+)"', (ROOT / "kernel/rocknix/stock-root/bird-hand-over.c").read_text())
machine = re.search(r'path\("/storage/(\S+machine-id)"\)', (ROOT / "tools/system/bird-init.c").read_text())[1]
made = re.findall(r'^    \{ "/storage/([^"]+)", ', (ROOT / "tools/system/bird-init.h").read_text().split(" directories[] = {")[1].split("\n};")[0], re.M)
made = [x for x in made if not any(y.startswith(x + "/") for y in made)]
assert len(over) == 2 and len(made) >= 18
urgent += [["list", x] for x in over] + [["read", machine]] + [["look", x] for x in made]

with tempfile.TemporaryDirectory() as directory:
    tmp = Path(directory)
    for name, more in (("warm", []), ("warm-shell", ["-DBIRD_WARM=2"]), ("warm-first", ["-DBIRD_WARM=3"]),
                       ("warm-paths", ["-DBIRD_WARM=4"])):
        subprocess.run([CC, "-DBIRD_HOST", "-O1", "-Wall", "-Wextra", "-Werror", *more,
                        ROOT / "tools/system/early-warm.c", "-o", tmp / name], check=True)
    storage, data, system, scripts = roots = [tmp / x for x in ("storage", "data", "system", "scripts")]

    def ask(*args, program="warm"):
        done = subprocess.run([tmp / program, *args], capture_output=True, text=True)
        assert not done.stderr
        lines = [line.split() for line in done.stdout.splitlines()]
        if lines:
            # A file that isn't there is not asked for.
            now = [x for x in urgent if x[0] != "read" or (storage / x[1]).exists()]
            assert [x[:2] for x in lines[:len(now)]] == now, lines
            lines = lines[len(now):]
        return done.returncode, lines

    def place(path):
        for start, root in ((DATA, data), ("/storage/roms/", data / "ROMS"), ("/storage/", storage), ("/", system)):
            if path.startswith(start):
                return root / path[len(start):]

    assert ask() == (1, []) == ask(*roots) == ask(storage)
    for root in roots:
        root.mkdir()
    status, lines = ask(*roots)
    assert status == 0 and not [x for x in lines if x[0] == "read"]     # nothing there: only looks
    (storage / machine).parent.mkdir(parents=True)
    (storage / machine).write_text("0" * 32 + "\n")
    for _, path in want:
        place(path).parent.mkdir(parents=True, exist_ok=True)
        place(path).write_text("x\n")
    status, lines = ask(*roots)
    asked = {(what, str(root / path)) for what, path, *_ in lines for root in roots if (root / path).exists()}
    assert status == 0 and len(lines) == len(asked) == len(want), (len(lines), len(asked), len(want))
    assert asked == {(what, str(place(path))) for what, path in want}, asked ^ {(w, str(place(p))) for w, p in want}
    place(reads[3]).unlink()
    place(reads[4]).unlink()
    place(reads[4]).symlink_to("nowhere")
    assert len(ask(*roots)[1]) == len(want) - 2

    # With the shell: the same first, then whole files, those on the way to "ready" in front.
    first = ask(*roots)[1]
    assert ask(*roots, program="warm-shell") == (0, first)      # none of it is there
    kernel = re.search(r'define KERNEL "(.*)"', (ROOT / "kernel/rocknix/stock-root/bird-hand-over.c").read_text())[1]
    line = ["usr/lib/systemd/systemd", "etc/passwd", f"usr/lib/kernel-overlays/base/lib/modules/{kernel}/modules.devname",
            "usr/bin/bird-dev"]
    shell = ["usr/bin/bash", "usr/lib/ld-linux-aarch64.so.1", "etc/ld.so.cache", "usr/lib/libc.so.6"]
    order = (ROOT / "tools/system/system-boot-order.txt").read_text()
    assert all(f"\n{x} " in "\n" + order for x in line[:1] + line[3:] + shell)
    own = ["first-frame-prep.sh", "supervisor.sh"]
    assert all((ROOT / "kernel/rocknix/stock-root" / x).is_file() for x in own)
    for path in line + shell:
        (system / path).parent.mkdir(parents=True, exist_ok=True)
        (system / path).write_text("x\n")
    for path in own:
        (scripts / path).write_text("x\n")
    assert ask(*roots, program="warm-shell") == (0, first + [["whole", x] for x in line + shell + own])
    assert ask(*roots) == (0, first)
    # With 3: the same, but PID 1's program and /init's last look at SYSTEM stand right behind the hand-over's folders.
    said = [subprocess.run([tmp / x, *roots], capture_output=True, text=True, check=True).stdout.splitlines() for x in ("warm-shell", "warm-first", "warm-paths")]
    said = [[" ".join(x.split()[:2]) for x in lines] for lines in said]
    at = said[0].index(f"list {over[-1]}") + 1
    built = (ROOT / "kernel/rocknix/build-stock-root-early-initramfs.sh").read_text()
    last = re.search(r"^\[ \"\$\(grep -Fxc '  if \[ ! -d \"/sysroot/(\S+)/\$BIRD_KERNEL_RELEASE/\" -a -f \"/sysroot/(\S+)\" \]", built, re.M)
    assert said[1][at:at + 3] == [f"look {last[1]}/{kernel}", f"look {last[2]}", f"whole {line[0]}"] and last[2] == line[0]
    assert said[1][:at] + said[1][at + 3:] == [x for x in said[0] if x != f"whole {line[0]}"]
    # With 4, only /init's two lookups arrive early. PID 1 stays after the settings.
    assert said[2] == said[0][:at] + said[1][at:at + 2] + said[0][at:]
    assert said[2].count(f"whole {line[0]}") == 1
    # /init can move /flash away before the last two scripts are opened.
    # Move the folder on the first settings lookup, without a timer or a mount.
    move = tmp / "move.h"
    move.write_text("""#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <sys/stat.h>
static int move_on_stat(int fd, const char *path, struct stat *st, int flags)
{
    static int moved;
    if (!moved++ && rename("scripts", "moved"))
        perror("moving scripts");
    return fstatat(fd, path, st, flags);
}
#define fstatat move_on_stat
""")
    for keep in (0, 1):
        subprocess.run([CC, "-DBIRD_HOST", "-O1", "-Wall", "-Wextra", "-Werror", "-DBIRD_WARM=3",
                        f"-DBIRD_SCRIPT_FOLDER={keep}", "-include", move, ROOT / "tools/system/early-warm.c",
                        "-o", tmp / "moving"], check=True)
        got = subprocess.run([tmp / "moving", *roots], cwd=tmp, capture_output=True, text=True, check=True)
        assert not got.stderr and not scripts.exists()
        (tmp / "moved").rename(scripts)
        observed = [" ".join(x.split()[:2]) for x in got.stdout.splitlines()]
        assert observed == (said[1] if keep else said[1][:-len(own)]), observed[-4:]
        if keep:
            absent = subprocess.run([tmp / "moving", *roots[:3], "absent"], cwd=tmp, capture_output=True,
                                    text=True, check=True)
            assert not absent.stderr and not scripts.exists()
            (tmp / "moved").rename(scripts)
            assert [" ".join(x.split()[:2]) for x in absent.stdout.splitlines()] == said[1][:-len(own)]
    (scripts / "supervisor.sh").unlink(), (scripts / "first-frame-prep.sh").unlink(), scripts.rmdir()
    assert ask(*roots, program="warm-shell") == (0, first + [["whole", x] for x in line + shell])

recipe = (ROOT / "tools/system/early.sh").read_text()
assert "\nearly_warm=2\n" in recipe and recipe.count("early-warm.c") == 1
assert "\nearly_script_folder=0\n" in recipe
call = "[ ! -x /usr/sbin/bird-warm ] || /usr/sbin/bird-warm /storage /birddata /sysroot /flash/bird &\n"
assert hook.count("bird-warm") == 2 and call in hook
# After /storage is open, before the folder it also reads is moved.
assert hook.index("/storage \"loop,rw,noatime\"") < hook.index(call) < hook.index("mount --move /birddata")
print(f"ok - the early reader asks for bird-ready's {len(reads)} files and {len(want) - len(reads)} more places, then for the shell")
