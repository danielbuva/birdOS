#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Box64 startup with the translation cache on, off or out of date.

On the host, with clang and ld.lld on PATH:
    python3 box-cache.py make DIR
On ARM64 Linux, in a temporary folder with the three files from DIR:
    python3 box-cache.py try DIR [--box /usr/bin/box64]

The test gets a private home and cache below DIR. Measure process start through
exit. All three programs run the same number of instructions.
"""
import argparse
from pathlib import Path
import statistics
import subprocess
import tempfile
import time


def program(name):
    """A chain of calls. One update changes an operand, the other only the length."""
    code = [".text", ".global _start", "_start:", "movl $7,%eax"]
    n = 7
    for i in range(4096):
        k = 2 * i + 1
        if name == "changed" and i == 2048:
            k += 2
        code += ["call 1f", "jmp 2f", "1:", "imull $17,%eax,%eax", f"addl ${k},%eax",
                 "roll $3,%eax", "ret", "2:"]
        n = (17 * n + k) & 0xffffffff
        n = (n << 3 | n >> 29) & 0xffffffff
    code += ["sub $16,%rsp", "mov %eax,(%rsp)", "mov $1,%edi", "mov %rsp,%rsi", "mov $4,%edx",
             "call write@PLT", "xor %edi,%edi", "call exit@PLT"]
    if name == "longer":
        code.append(".skip 8192")
    return "\n".join(code) + "\n", n.to_bytes(4, "little")


NAMES = ("first", "changed", "longer")


def make(folder, tmp):
    def assemble(text):
        subprocess.run(["clang", "--target=x86_64-linux-gnu", "-c", "-x", "assembler", "-", "-o", tmp / "test.o"],
                       text=True, input=text, check=True)

    # Only the link needs these names. At run time Box64 supplies libc.so.6.
    assemble(".text\n.global write,exit\n.type write,@function\n.type exit,@function\nwrite: ret\nexit: ret\n")
    subprocess.run(["ld.lld", "-shared", "-soname", "libc.so.6", "-o", tmp / "link.so", tmp / "test.o"], check=True)
    for name in NAMES:
        assemble(program(name)[0])
        subprocess.run(["ld.lld", "-o", tmp / name, "--build-id=none", "-z", "noexecstack", "-pie",
                        "--dynamic-linker=/lib64/ld-linux-x86-64.so.2", "-e", "_start", tmp / "test.o",
                        tmp / "link.so"], check=True)
        with (folder / name).open("xb") as out:
            out.write((tmp / name).read_bytes())


def trial(box, folder, tmp):
    path = tmp / "sample"
    home, cache = tmp / "home", tmp / "cache"
    home.mkdir()
    cache.mkdir()
    settings = dict(PATH="/usr/bin:/bin", HOME=str(home), XDG_CACHE_HOME=str(cache),
                    TMPDIR=str(tmp), BOX64_NORCFILES="1", BOX64_NOBANNER="1")
    files = {name: (folder / name).read_bytes() for name in NAMES}
    a, b = files["first"], files["changed"]
    assert len(a) == len(b) < len(files["longer"]) and sum(x != y for x, y in zip(a, b)) == 1
    values = {name: program(name)[1] for name in NAMES}
    assert values["first"] != values["changed"]

    current = None

    def start(name, mode, loaded=None, empty=None):
        nonlocal current
        if name != current:
            with (tmp / "new").open("xb") as out:
                out.write(files[name])
            (tmp / "new").chmod(0o700)
            (tmp / "new").replace(path)
            current = name
        log = "0" if loaded is None else "1"
        env = dict(settings, BOX64_LOG=log, BOX64_DYNAREC_LOG=log)
        if empty is not None:
            env["XDG_CACHE_HOME"] = str(empty)
        if mode is not None:
            env["BOX64_DYNACACHE"] = str(mode)
        before = time.monotonic()
        p = subprocess.run([box, path], env=env, cwd=tmp, capture_output=True, timeout=15, check=True)
        elapsed = 1000 * (time.monotonic() - before)
        text = p.stdout + p.stderr
        if p.stdout.count(values[name]) != 1 or any(v in p.stdout for v in set(values.values()) - {values[name]}):
            raise ValueError(f"wrong result for {name}, mode {mode}: {text[-256:]!r}")
        if loaded is not None and (b"Loaded DynaCache" in text) != loaded:
            raise ValueError(f"expected cache load {loaded} for {name}, mode {mode}: {text[-256:]!r}")
        return elapsed

    def sizes(root=cache):
        return [f.stat().st_size for f in root.rglob("*") if f.is_file()]

    def show(mode, group, label):
        print(f"{label}, mode {mode}, {len(group)} starts, median {statistics.median(group):.2f} ms, "
              f"worst {max(group):.2f} ms")

    start("first", None, False)
    start("first", 0, False)
    assert not sizes()
    # Use a new directory for each start so neither mode finds an old file.
    initial = {0: [], 1: []}
    for mode in (0, 1, 1, 0) * 5:
        with tempfile.TemporaryDirectory(dir=tmp) as new:
            initial[mode].append(start("first", mode, empty=new))
            assert bool(sum(sizes(Path(new)))) == bool(mode)
    for mode, group in initial.items():
        show(mode, group, "empty cache")
    assert not sizes()
    start("first", 1, False)
    assert sizes() and all(sizes())
    print(f"program {len(a)} bytes, cache {sum(sizes())} bytes")
    start("first", None, True)
    start("first", 2, True)
    start("first", 1, True)
    times = {0: [], 1: [], 2: []}
    for mode in (0, 2, 1, 1, 2, 0) * 5:
        times[mode].append(start("first", mode))
    for mode, group in times.items():
        show(mode, group, "cache available")
    # Same path. A change of length must refuse the cache. A change of one
    # byte must give the new answer even after the old cache was loaded.
    start("longer", None, False)
    start("changed", 0, False)
    start("changed", None, True)
    start("changed", 1, True)
    start("changed", 2, True)
    start("first", 2, True)
    start("longer", 1, False)
    start("longer", 2, True)
    start("changed", 2, False)
    start("changed", 1, False)
    start("changed", None, True)
    print("ok - both updates and going back")


if __name__ == "__main__":
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("action", choices=("make", "try"))
    ask.add_argument("folder", type=Path)
    ask.add_argument("--box", type=Path, default=Path("/usr/bin/box64"))
    args = ask.parse_args()
    if args.action == "make":
        args.folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.folder.resolve()) as scratch:
        if args.action == "make":
            make(args.folder, Path(scratch))
        else:
            trial(args.box.resolve(), args.folder, Path(scratch))
