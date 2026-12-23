#!/usr/bin/env python3
"""One selected offline authored diagnostic in a disposable ARM64 system guest.

Normal and aggregate own-process memory observers use the same prepared
core and fixture. No SD image, device, user profile, firmware files or network.
Not a timing measurement; no qemu-user RSS or physical page data.
"""
import argparse
import hashlib
import importlib
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
CALLS = 720
STAGES = ("metadata", "init", "loaded", "first-software-frame",
          "ten-emulated-seconds-nominal")
# Deliberately fixed choices, not arbitrary content paths. Exact direct
# NEEDED sets of the normal prepared cross cores; package their target closure.
FIXTURES = {
    "prosystem": ("prosystem_libretro.so", "Test.scan.bin", {"libc.so.6"}),
    "fake08": ("fake08_libretro.so", "Test.p8", {"libc.so.6", "libm.so.6", "libgcc_s.so.1", "libstdc++.so.6"}),
    "tic80-volatile": ("tic80_libretro.so", "Test.tic", {"libc.so.6", "libm.so.6"}),
    "tic80-persistent": ("tic80_libretro.so", "Test.saved.tic", {"libc.so.6", "libm.so.6"}),
}

INIT = r"""#!/bin/busybox sh
set -eu
fail() {
    echo "BIRD_CORE_MEMORY_FAIL $1"
    /bin/busybox poweroff -f
    while :; do /bin/busybox sleep 1; done
}
/bin/busybox --install -s /bin || fail busybox
export PATH=/bin LC_ALL=C
mount -t devtmpfs dev /dev || fail devtmpfs
mount -t proc proc /proc || fail proc
[ "$(uname -m)" = aarch64 ] || fail architecture
echo "BIRD_CORE_MEMORY_GUEST $(uname -m) $(uname -r) $(/page-size)"
[ "$(/page-size)" = 4096 ] || fail page-size
echo "BIRD_CORE_MEMORY_FIXTURE @FIXTURE@"
@SAVE_ENV@
cd /plain
/ordinary /@CORE@ /@CONTENT@ play 0 720 pulse >out 2>err || fail ordinary
cd /observed
/memory /@CORE@ /@CONTENT@ play 0 720 pulse >out 2>err || fail observed
cmp /plain/out out || fail stdout
[ "$(grep -c '^bird-closed$' out)" = 1 ] || fail closed
[ "$(grep -c '^bird-frame ' out)" = 720 ] || fail frame-count
# Authored fixtures change the border or counter position; software pixels
# without a changed picture do not demonstrate that the program advances.
awk '$1=="bird-frame" && $5>0 {seen[$6]=1} END {for (x in seen) n++; exit !(n>1)}' out ||
    fail picture-progress
@COUNTER_CHECK@
echo "BIRD_CORE_MEMORY_EQUAL $(sha256sum out | cut -d' ' -f1)"
grep '^bird-loaded ' out || fail av
grep '^bird-memory ' err || fail memory
echo BIRD_CORE_MEMORY_OK
poweroff -f
"""


def init_for(fixture):
    core, content, _ = FIXTURES[fixture]
    tic = fixture.startswith("tic80-")
    checks = "true"
    if tic:
        # Only the original authored TIC fixture owns this first pmem word.
        # A volatile Lua counter leaves it zero; the persistent fixture changes it.
        # Matching output here is not a serialize/reload or a durable file test.
        condition = "n>1 && last!=\"00000000\"" if fixture == "tic80-persistent" else "n==1 && last==\"00000000\""
        checks = (
            "awk '$1==\"bird-frame\" {if(length($NF)!=8 || $NF!~/^[0-9a-f]+$/) exit 1; "
            "seen[$NF]=1; last=$NF} END {for(x in seen)n++; "
            f"if(!({condition}))exit 1; print \"BIRD_CORE_MEMORY_COUNTER\",n,last}}' out || fail counter"
        )
    return (INIT.replace("@FIXTURE@", fixture).replace("@CORE@", core).replace("@CONTENT@", content)
            .replace("@SAVE_ENV@", "export BIRD_CORE_SAVE=0" if tic else "unset BIRD_CORE_SAVE")
            .replace("@COUNTER_CHECK@", checks))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def arm_elf(path, allowed):
    header = subprocess.check_output(["readelf", "-h", path], text=True)
    dynamic = subprocess.check_output(["readelf", "-d", path], text=True)
    if not re.search(r"Machine:\s+AArch64", header):
        raise ValueError(f"not AArch64: {path}")
    needed = set(re.findall(r"Shared library: \[([^]]+)\]", dynamic))
    if not needed <= allowed:
        raise ValueError(f"unexpected dependencies: {path}: {needed - allowed}")
    return needed


def verify(log, fixture="prosystem"):
    rows = log.replace("\r", "").splitlines()
    if rows.count("BIRD_CORE_MEMORY_OK") != 1 or any(
            "BIRD_CORE_MEMORY_FAIL" in row or "Kernel panic" in row for row in rows):
        raise ValueError("guest did not finish successfully")
    guest = [row for row in rows if row.startswith("BIRD_CORE_MEMORY_GUEST ")]
    equal = [row for row in rows if row.startswith("BIRD_CORE_MEMORY_EQUAL ")]
    if len(guest) != 1 or not re.fullmatch(r"BIRD_CORE_MEMORY_GUEST aarch64 \S+ 4096", guest[0]):
        raise ValueError("missing guest provenance")
    if len(equal) != 1 or not re.fullmatch(r"BIRD_CORE_MEMORY_EQUAL [0-9a-f]{64}", equal[0]):
        raise ValueError("missing equality digest")
    selected = [row for row in rows if row.startswith("BIRD_CORE_MEMORY_FIXTURE ")]
    if selected != [f"BIRD_CORE_MEMORY_FIXTURE {fixture}"]:
        raise ValueError("unexpected authored fixture")
    counters = [row for row in rows if row.startswith("BIRD_CORE_MEMORY_COUNTER ")]
    if fixture.startswith("tic80-"):
        counter = re.fullmatch(r"BIRD_CORE_MEMORY_COUNTER (\d+) ([0-9a-f]{8})", counters[0]) if len(counters) == 1 else None
        if not counter or (fixture == "tic80-persistent" and
                           not (int(counter[1]) > 1 and counter[2] != "00000000")) or (
                               fixture == "tic80-volatile" and (counter[1], counter[2]) != ("1", "00000000")):
            raise ValueError("unexpected authored pmem counter")
    elif counters:
        raise ValueError("unexpected counter output for non-TIC fixture")
    av = [row.split() for row in rows if row.startswith("bird-loaded ")]
    # ProSystem is 50/60 Hz; pinned Fake-08 and TIC-80 are 60 Hz.
    rates = ("50.00000000", "60.00000000") if fixture == "prosystem" else ("60.00000000",)
    if len(av) != 1 or len(av[0]) != 5 or av[0][2] not in rates:
        raise ValueError("unexpected fixture AV rate")
    expected_calls = 10 * int(float(av[0][2]))
    memory = [row for row in rows if row.startswith("bird-memory ")]
    stages = [row.split()[1] for row in memory]
    if stages != [*STAGES, "observation-complete"]:
        raise ValueError("missing or duplicate memory stages")
    calls = []
    for row in memory[:-1]:
        match = re.search(r" calls=([0-9]+) ", row)
        if not match or not re.search(r" Rss_KiB=[1-9][0-9]* ", row) or not re.search(
                r" Pss_KiB=[1-9][0-9]* ", row):
            raise ValueError("required guest RSS/PSS not available")
        calls.append(int(match[1]))
    if calls[:3] != [0, 0, 0] or not 0 < calls[3] <= calls[4] == expected_calls <= CALLS:
        raise ValueError("unexpected memory-stage calls")
    end = re.fullmatch(r"bird-memory observation-complete calls=(\d+) target_calls=(\d+) nonzero_audio=(yes|no)",
                       memory[-1])
    if not end or (int(end[1]), int(end[2])) != (CALLS, calls[4]):
        raise ValueError("incomplete nominal ten-second observation")
    if rows.index(memory[-1]) >= rows.index("BIRD_CORE_MEMORY_OK"):
        raise ValueError("guest completed before final memory record")
    for row in [*guest, *selected, *counters, *equal, *memory]:
        print(row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel", type=Path)
    parser.add_argument("busybox", type=Path)
    parser.add_argument("core", type=Path, help="prepared AArch64 core matching selected authored fixture")
    parser.add_argument("header", type=Path, help="directory with pinned libretro.h")
    parser.add_argument("libdir", type=Path, help="matching target runtime library directory")
    parser.add_argument("--fixture", choices=FIXTURES, default="prosystem")
    parser.add_argument("--kernel-sha256", required=True)
    parser.add_argument("--core-sha256", required=True)
    parser.add_argument("--cc", default="aarch64-linux-gnu-gcc")
    parser.add_argument("--prepare-only", action="store_true", help="compile/package, then clean; no guest")
    args = parser.parse_args()
    kernel, busybox, core, header, libdir = (path.resolve(strict=True) for path in
                                             (args.kernel, args.busybox, args.core, args.header, args.libdir))
    if digest(kernel) != args.kernel_sha256 or digest(core) != args.core_sha256:
        parser.error("kernel/core digest mismatch")
    expected_core, content, needed = FIXTURES[args.fixture]
    if core.name != expected_core:
        parser.error("prepared core must match selected authored fixture")
    allowed = {"ld-linux-aarch64.so.1", *needed}
    libraries = [libdir / name for name in sorted(allowed)]
    for path in (kernel, busybox, core, header / "libretro.h", *libraries):
        print(f"input {path.name} sha256={digest(path)}", flush=True)
    arm_elf(busybox, set())
    if arm_elf(core, needed) != needed:
        raise ValueError("prepared core NEEDED differs from selected fixture")
    for path in libraries:
        arm_elf(path, allowed)
    rescue = importlib.import_module("check-rescue-guest")
    with tempfile.TemporaryDirectory(prefix="bird-core-memory-guest.") as directory:
        work = Path(directory)
        root = work / "root"
        for folder in ("bin", "lib", "dev", "proc", "plain", "observed"):
            (root / folder).mkdir(parents=True)
        for source, target in ((busybox, "bin/busybox"), (core, core.name),
                               *((path, f"lib/{path.name}") for path in libraries)):
            shutil.copy(source, root / target)
        cc = [*shlex.split(args.cc), "-O2", "-mcpu=cortex-a53", "-I", str(header)]
        for name, flags in (("ordinary", []), ("memory", ["-DBIRD_CORE_SESSION_MEMORY"])):
            subprocess.run([*cc, *flags, ROOT / "tools/a53/core-observe.c", "-ldl",
                            "-o", root / name], check=True)
            arm_elf(root / name, {"libc.so.6"})
        subprocess.run([*cc, "-x", "c", "-", "-o", root / "page-size"], check=True,
                       input=b'#include <unistd.h>\n#include <stdio.h>\nint main(void){printf("%ld\\n",sysconf(_SC_PAGESIZE));}\n')
        arm_elf(root / "page-size", {"libc.so.6"})
        subprocess.run([sys.executable, "-B", ROOT / "tools/a53/replay-fixtures.py", work / "fixtures"],
                       check=True)
        shutil.copy(work / "fixtures" / content, root / content)
        (root / "init").write_text(init_for(args.fixture))
        (root / "init").chmod(0o755)
        for name in ("ordinary", "memory", "page-size", content):
            print(f"guest payload {name} sha256={digest(root / name)}", flush=True)
        initrd = rescue.Guest.archive(SimpleNamespace(work=work, root=root))
        print(f"prepared initrd bytes={initrd.stat().st_size}", flush=True)
        if args.prepare_only:
            print("prepared only; no guest started")
            return
        command = ["qemu-system-aarch64", "-M", "virt", "-accel", "tcg", "-cpu", "cortex-a53",
                   "-smp", "1", "-m", "512", "-nographic", "-no-reboot", "-net", "none",
                   "-kernel", kernel, "-initrd", initrd, "-append", "console=ttyAMA0 quiet panic=-1"]
        if os.environ.get("QEMU_DATA"):
            command[1:1] = ["-L", os.environ["QEMU_DATA"]]
        try:
            result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90)
        except subprocess.TimeoutExpired as error:
            serial = (error.stdout or b"")[-2000:].decode(errors="replace")
            raise RuntimeError(f"guest timed out; no result: {serial}") from error
        if result.returncode:
            raise RuntimeError(f"QEMU exit {result.returncode}: {result.stderr[-1000:]} {result.stdout[-2000:]}")
        try:
            verify(result.stdout, args.fixture)
        except ValueError as error:
            raise RuntimeError(f"{error}: {result.stdout[-2000:]}") from error
        print(f"PASS normal guest aggregate memory observation; {args.fixture} authored diagnostic only")


if __name__ == "__main__":
    main()
