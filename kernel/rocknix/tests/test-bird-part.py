#!/usr/bin/env python3
"""A launch mounts the optional part it needs (tools/system/bird-part.h).

The loop mount is replaced by one that shows the pack file as pack.tsv, so
everything else runs as on a handheld, without root.
"""
import json
import os
from pathlib import Path
import subprocess
from host_wait import process_communicate
import sys
import tempfile

if sys.platform != "linux":
    print("SKIP: needs Linux headers")
    sys.exit(77)

ROOT = Path(__file__).resolve().parents[3]
RELEASE = "v0.1.0-alpha.1-iabc1234"

HARNESS = r'''
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

static ssize_t load(const char *path, char *text, size_t size)
{
    int fd = open(path, O_RDONLY);
    if (fd < 0)
        return -1;
    ssize_t n = 0, got;
    while ((got = read(fd, text + n, size - 1 - n)) > 0)
        n += got;
    close(fd);
    text[n] = 0;
    return n;
}

static bool fake_mount(int fd, const char *dir)
{
    char path[512], text[4096];
    if (getenv("FAIL_MOUNT"))
        return false;
    ssize_t n = pread(fd, text, sizeof(text), 0);
    snprintf(path, sizeof(path), "%s/pack.tsv", dir);
    int out = open(path, O_WRONLY | O_CREAT | O_EXCL, 0644);
    bool ok = out >= 0 && write(out, text, n) == n;
    close(out);
    fputs("mounted\n", stderr);
    usleep(50000);
    return ok;
}

static int fake_unmount(const char *dir)
{
    char path[512];
    snprintf(path, sizeof(path), "%s/pack.tsv", dir);
    return unlink(path);
}

#define PART_MOUNT fake_mount
#define PART_UNMOUNT fake_unmount
#include "bird-part.h"

int main(int argc, char **argv)
{
    (void)argc;
    if (!strcmp(argv[1], "ports"))
        return !ports_ready();
    if (!strcmp(argv[1], "port")) {
        port_ended(argv[2], atol(argv[3]));
        return 0;
    }
    int result = part_ready(argv[1]);
    printf("%d\n", result);
    return 0;
}
'''


def check(condition, message):
    if not condition:
        sys.exit(f"FAIL: {message}")


with tempfile.TemporaryDirectory() as temporary:
    tmp = Path(temporary)
    (tmp/"harness.c").write_text(HARNESS)
    data, mounts, system = tmp/"data", tmp/"run/packs", tmp/"system"
    packs = data/"Bird/runtime"/RELEASE/"packs"
    for folder in (packs, mounts.parent, system/"usr/lib", system/"usr/bin", system/"usr/config"):
        folder.mkdir(parents=True)
    (tmp/"cmdline").write_text(f"quiet bird_release={RELEASE} rw\n")
    screen = tmp/"screen"
    screen.write_text(f'#!/bin/sh\necho "$@" >>{tmp}/screens\n')
    screen.chmod(0o755)
    defines = dict(DATA=data, PART_DATA=data, BIRD_RUN=tmp/"run", PART_SYSTEM=system, PART_CMDLINE=tmp/"cmdline",
                   PART_SCREEN=screen)
    subprocess.run([os.environ.get("CC", "clang"), "-Wall", "-Wextra", "-Werror", "-O1",
                    "-Wno-unused-function", f"-I{ROOT/'tools/system'}",
                    *(f'-D{k}="{v}"' for k, v in defines.items()),
                    "-o", tmp/"harness", tmp/"harness.c"], check=True)

    sizes = {}

    def link(name, path):
        (system/path).symlink_to(f"{mounts}/{name}/{path}")

    def pack(name, release=RELEASE, part=None):
        text = f"birdpack\t1\nid\t{part or name}\nrelease\t{release}\nusr/x\t1\tabc\n"
        (packs/f"{name}.birdpack").write_text(text)
        sizes[f"packs/{name}.birdpack"] = [len(text), "0"*64]
        # As offline.py writes it: compact, keys sorted.
        (data/f"Bird/runtime/{RELEASE}.build.json").write_text(json.dumps(
            dict(packs={name: []}, release=RELEASE, runtime=sizes), sort_keys=True, separators=(",", ":")))

    def run(name, *more, **environment):
        return subprocess.run([tmp/"harness", name, *more], capture_output=True, text=True,
                              env={**os.environ, **environment})

    def result(name, **environment):
        return int(run(name, **environment).stdout)

    def reset():
        subprocess.run(["rm", "-rf", mounts], check=True)

    check(result("koreader") == 0 and not mounts.exists(), "a whole build must not mount anything")
    link("koreader", "usr/lib/koreader")
    link("ppsspp", "usr/bin/ppsspp")
    check(result("koreader") == 1, "a part that is not on the card")
    pack("koreader")
    pack("ppsspp")
    first = run("koreader")
    check(first.stdout == "0\n" and first.stderr == "mounted\n", f"first launch: {first}")
    check(run("koreader").stderr == "", "a mounted part was mounted again")
    check(result("ppsspp") == 0, "a second part")

    reset()
    both = [subprocess.Popen([tmp/"harness", "koreader"], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True) for _ in range(2)]
    replies = [process_communicate(p, "concurrent part mount output", 60) for p in both]
    check([r[0] for r in replies] == ["0\n", "0\n"] and
          sorted(r[1] for r in replies) == ["", "mounted\n"], f"concurrent launches: {replies}")

    reset()
    check(result("koreader", FAIL_MOUNT="1") == -1, "a failed mount")
    archive = packs/"koreader.birdpack"
    whole = archive.read_text()
    archive.write_text(whole[:-1])
    check(result("koreader") == -1, "a truncated pack")
    archive.unlink()
    (packs/"elsewhere").write_text(whole)
    archive.symlink_to("elsewhere")
    check(result("koreader") == -1, "a link in place of a pack")
    archive.unlink()
    for wrong in (dict(release="v0.1.0-alpha.1-i0000000"), dict(part="arcade")):
        reset()
        pack("koreader", **wrong)
        check(result("koreader") == -1 and not (mounts/"koreader/pack.tsv").exists(),
              f"a pack of another kind stayed mounted: {wrong}")

    link("portmaster-runtime", "usr/config/PortMaster")
    link("compat32", "usr/bin/box86")
    check(run("ports").returncode == 1, "ports without PortMaster")
    check((tmp/"screens").read_text() == "--part-missing PORTS\n", "the screen says what is missing")
    pack("portmaster-runtime")
    check(run("ports").returncode == 0, "a card without the 32-bit libraries still runs ports")
    # A 32-bit port that ends at once on a card without the part says so. PortMaster's
    # description beside a port's files says which ports are.
    ports = tmp/"ports"
    def port(script, arch, *, file="port.json", items=None):
        folder = ports/script.removesuffix(".sh")
        folder.mkdir(parents=True, exist_ok=True)
        (ports/script).write_text("#!/bin/bash\n")
        (folder/file).write_text(json.dumps(dict(version=4, items=items or [script, folder.name+"/"],
                                                 attr=dict(title="x", arch=arch)), indent=2))
    port("Old [x].sh", ["armhf"])
    port("Both.sh", ["aarch64", "armhf"])
    port("New.sh", ["aarch64"], file="new.port.json")
    port("Silent.sh", [])
    port("Odd.sh", ["armhf"], items=['say "no"', "Odd.sh"])
    # Only an array says anything: what follows another value is another key's.
    for script, arch in (("Null.sh", "null"), ("Text.sh", '"armhf"'), ("None.sh", None)):
        port(script, [])
        said = "" if arch is None else f'"arch": {arch}, '
        (ports/script.removesuffix(".sh")/"port.json").write_text(
            f'{{"items": ["{script}"], "attr": {{{said}"runtime": ["mono"]}}}}')
    (ports/"Lone.sh").write_text("#!/bin/bash\n")
    before = (tmp/"screens").read_text()
    said = 0
    for script, needs in (("Old [x].sh", True), ("Both.sh", False), ("New.sh", False), ("Silent.sh", False),
                          ("Odd.sh", True), ("Null.sh", False), ("Text.sh", False), ("None.sh", False),
                          ("Lone.sh", False)):
        check(run("port", ports/script, "3").returncode == 0, script)
        said += needs
        check((tmp/"screens").read_text() == before + "--part-missing 32-BIT PORTS\n" * said,
              f"{script} without the part")
    run("port", ports/"Old [x].sh", "15")
    pack("compat32")
    run("port", ports/"Old [x].sh", "3")
    check((tmp/"screens").read_text() == before + "--part-missing 32-BIT PORTS\n" * said,
          "a port that ran a while, or with the part, says nothing")
    reset()
    (packs/"compat32.birdpack").write_text("short")
    check(run("ports").returncode == 1, "damaged 32-bit libraries")
    check((tmp/"screens").read_text().splitlines()[-1] == "--part-damaged 32-BIT PORTS", "damaged screen")

# Every packed part of the recipe can be mounted by name, from a root it holds.
import runpy
layout = runpy.run_path(ROOT/"tools/system/alpha-parts.py")["EVERY"]
source = (ROOT/"tools/system/bird-part.h").read_text()
for name, (packed, _, _, roots) in layout.items():
    if name.startswith("core-"):  # no row: core_part() and part_ready() name the library
        core = name[5:].replace("-", "_")
        check(roots == (f"usr/lib/libretro/{core}_libretro.so",), f"{name} holds another file")
    elif packed:
        row = next((line for line in source.splitlines() if f'{{ "{name}", ' in line), None)
        check(row and any(f'"/{root}"' in row for root in roots), f"bird-part.h lacks a root of {name}")

run_h = (ROOT/"tools/system/bird-run.h").read_text()
check(run_h.index("!request_parts(&g)") < run_h.index("!wanted || !provider(&g)"),
      "parts are mounted before provider() looks for their files")
print("PASS: parts mount at first launch and say why they cannot")
