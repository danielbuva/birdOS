#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare the production indexers on generated cards, one process at a time.

Run python3 -B tools/large-library/index.py on an Apple silicon Mac with clang.
The Mac counts instructions in main() after imports, including kernel work.
With --whole-process it counts the actual command from startup to exit,
including Python and imports. Elapsed time includes the time command.
Peak RSS is for the fresh process. A separate pass counts Python file
operations under both test cards, before buffering, OS caches and filesystem
bookkeeping. Empty reads are separate from data transfers. All fixtures stay
under a new temporary directory, printed on stderr.
"""
import argparse
import builtins
import contextlib
import ctypes
import hashlib
import io
import json
import os
from pathlib import Path
import resource
import runpy
import statistics
import struct
import subprocess
import sys
import tempfile
import time

import cards

ROOT = Path(__file__).resolve().parents[2]
BASE = "8d7e9b6cfe4d7089bf4aee9988cad87adbcd2e19"
INDEX = "bird-library-index.py"
PHASES = ("initial", "unchanged", "touch", "rename", "batch")
TWO = ("two-initial", "two-unchanged", "two-touch", "remove", "reattach")
SINGLE = {"GBA/Shelf 00/Beacon River 00000.gba": "GBA/Shelf 00/Azalea River 00000.gba"}
BATCH = {cards.amber(i): f"GBA/Flat/Birch Track {i:05}.gba" for i in range(8)}


def compile_counter(work):
    # Use the Mac SDK's own definition of rusage_info_v4.
    source = """
#include <libproc.h>
#include <sys/resource.h>
#include <unistd.h>
uint64_t instructions(void) {
    struct rusage_info_v4 info;
    return proc_pid_rusage(getpid(), RUSAGE_INFO_V4, (rusage_info_t *)&info)
           ? 0 : info.ri_instructions;
}
"""
    subprocess.run(["clang", "-x", "c", "-", "-dynamiclib", "-o", work / "counter.dylib"],
                   input=source, text=True, check=True)


def measure_io(card):
    """Only in the separate I/O worker. Count data and metadata separately."""
    counts = dict(read=0, read_bytes=0, empty_reads=0, write=0, write_bytes=0, open=0, stat=0,
                  lstat=0, scandir=0, mkdir=0, replace=0)
    # GB and PS on the second card use the same generated files as the
    # single-card trials. Include those roots in the measurement too.
    roots = (card, card.parent / "ROMS")
    prefixes = tuple(str(root) + "/" for root in roots)

    def inside(path):
        return not isinstance(path, int) and (path in roots or os.fsdecode(path).startswith(prefixes))

    def metadata(key, function):
        def counted(path, *args, **kwargs):
            if inside(path):
                counts[key] += 1
            return function(path, *args, **kwargs)
        return counted

    def transfer(key, function):
        def counted(*args, **kwargs):
            result = function(*args, **kwargs)
            data = result if key == "read" else args[0][:result]
            if data:
                counts[key] += 1
                counts[key + "_bytes"] += len(data.encode() if isinstance(data, str) else data)
            elif key == "read":
                counts["empty_reads"] += 1
            return result
        return counted

    original = builtins.open

    def opened(path, *args, **kwargs):
        if not inside(path):
            return original(path, *args, **kwargs)
        counts["open"] += 1
        handle = original(path, *args, **kwargs)
        if handle.readable():
            handle.read = transfer("read", handle.read)
        if handle.writable():
            handle.write = transfer("write", handle.write)
        return handle

    builtins.open = io.open = opened
    for name in ("open", "stat", "lstat", "scandir", "mkdir", "replace"):
        setattr(os, name, metadata(name, getattr(os, name)))
    return counts


def worker(source, card, counter, *extra):
    index = runpy.run_path(source)["main"]
    args = [card, *extra]
    if counter == "io":
        result = measure_io(Path(card))
    else:
        count = ctypes.CDLL(counter).instructions
        count.restype = ctypes.c_uint64
        count()  # Resolve the symbol and warm the counter.
    with contextlib.redirect_stdout(io.StringIO()) as log:
        if counter != "io":
            start = count()
        status = index(args)
        if counter != "io":
            end = count()
            if not start or end <= start:
                raise RuntimeError("The process instruction counter is unavailable")
            result = dict(instructions=end - start, peak_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    if status or "games=" not in log.getvalue():
        raise RuntimeError(log.getvalue())
    print(json.dumps(result))


def whole_process(source, card, env, extra):
    """Measure the unmodified command, without importing this driver in the child."""
    command = ["/usr/bin/time", "-l", sys.executable, "-B", source, card, *extra]
    start = time.perf_counter_ns()
    run = subprocess.run(command, env=env, text=True, capture_output=True, check=True)
    elapsed = time.perf_counter_ns() - start
    if "games=" not in run.stdout:
        raise RuntimeError(run.stdout + run.stderr)

    def value(label):
        for line in run.stderr.splitlines():
            fields = line.strip().split(None, 1)
            if len(fields) == 2 and fields[1] == label and int(fields[0]) > 0:
                return int(fields[0])
        raise RuntimeError(f"The Mac did not report {label}\n{run.stderr}")

    return dict(instructions=value("instructions retired"), peak_bytes=value("maximum resident set size"),
                elapsed_ns=elapsed)


def invoke(source, card, counter, *extra):
    env = dict(os.environ, PYTHONHASHSEED="1")
    if counter == "whole":
        return whole_process(source, card, env, extra)
    command = [sys.executable, "-B", __file__, "--worker", source, card, counter, *extra]
    return json.loads(subprocess.check_output(command, env=env))


def version(folder, ref):
    folder.mkdir()
    for script in (INDEX, "generate-launcher-catalog.py"):
        data = ((ROOT / script).read_bytes() if ref == "working" else
                subprocess.check_output(["git", "show", f"{ref}:{script}"], cwd=ROOT))
        (folder / script).write_bytes(data)
    return folder / INDEX


def verify(card, expected):
    """Read the v1 path offsets directly, then check every path in order."""
    data = (card / "Bird/state/library.catalog").read_bytes()
    magic, version, start, size, systems, games, _, _, pool = struct.unpack_from("<8s8I", data)
    assert (magic, version, start, size, games) == (b"BIRDCAT\0", 1, 128, len(data), len(expected))
    assert hashlib.sha256(data[:64] + bytes(16) + data[80:]).digest()[:16] == data[64:80]
    at = start + 16 * systems + (systems + 3) // 4 * 4 + 4 * games
    paths = []
    for offset in struct.unpack_from(f"<{games}I", data, at):
        pos = len(data) - pool + offset
        paths.append(data[pos:data.index(0, pos)].decode().removeprefix("/storage/roms/"))
    inventory = (card / "Bird/library/inventory.tsv").read_bytes()
    assert paths == [row.split("\t")[3].removeprefix("ROMS/") for row in inventory.decode().splitlines()[1:]]
    assert set(paths) == expected
    # Compare both complete files, including the identity and the letter flag.
    return hashlib.sha256(data).digest(), hashlib.sha256(inventory).digest()


def favorites(names):
    return "".join(f"/storage/roms/{name}\n" for name in names).encode()


def rename(roms, changes, when):
    for old, new in changes.items():
        (roms / old).rename(roms / new)
    os.utime((roms / old).parent, (when, when))


def trial(card, roms, names, source, counter):
    (card / "Bird/state").mkdir(parents=True)
    (card / "ROMS").symlink_to(roms, target_is_directory=True)
    stars = card / "Bird/state/favorites.txt"
    stars.write_bytes(favorites(BATCH))
    expected = names.copy()
    results = {}
    for phase in PHASES:
        if phase == "touch":
            os.utime(roms / "GBA/Flat", (cards.STAMP + 10,) * 2)
        if phase in ("rename", "batch"):
            changes = SINGLE if phase == "rename" else BATCH
            rename(roms, changes, cards.STAMP + 20)
            expected.difference_update(changes)
            expected.update(changes.values())
        result = invoke(source, card, counter)
        result["id"] = verify(card, expected)
        assert stars.read_bytes() == favorites(BATCH.values() if phase == "batch" else BATCH)
        results[phase] = result
    assert results["initial"]["id"] == results["unchanged"]["id"] == results["touch"]["id"]
    if counter == "io":
        assert not results["unchanged"]["write"]
    for changes in (BATCH, SINGLE):
        rename(roms, {new: old for old, new in changes.items()}, cards.STAMP)
    return results


def check_two(card, roms, names, source, counter):
    """Split the same set between two roots. Include one exact duplicate."""
    (card / "ROMS").mkdir(parents=True)
    (card / "ROMS/GBA").symlink_to(roms / "GBA", target_is_directory=True)
    other = card / "slot"
    extra = other / cards.amber(0)
    extra.parent.mkdir(parents=True)
    extra.write_bytes(bytes(4))
    os.utime(extra, (cards.STAMP, cards.STAMP))
    facts = card / "second.json"
    roots = [["ROMS", s, "slot", str(roms / s), []] for s in ("GB", "PS")]
    # Keep the second card's addresses usable by readers such as the Game
    # Boy header check. The scanner skips the hidden .sd2 folders.
    for _, system, label, folder, _ in roots:
        link = card / "ROMS" / system / ".sd2" / label
        link.parent.mkdir(parents=True)
        link.symlink_to(folder, target_is_directory=True)
        os.utime(link.parent.parent, (cards.STAMP, cards.STAMP))
    roots.append(["ROMS", "GBA", "slot", str(other / "GBA"), []])
    facts.write_text(json.dumps({"id": "fixture", "roots": roots}))
    first = {name for name in names if name.startswith("GBA/")}
    both = first | {name.replace("/", "/.sd2/slot/", 1) for name in names - first}
    results = {}
    for phase in TWO:
        if phase == "two-touch":
            os.utime(roms / "GBA/Flat", (cards.STAMP + 30,) * 2)
        present = phase != "remove"
        args = ["--no-normalize"]
        if present:
            args.extend(("--second", str(facts)))
        result = invoke(source, card, counter, *args)
        result["id"] = verify(card, both if present else first)
        results[phase] = result
        if present:
            assert facts.with_suffix(".txt").read_text() == f"files {len(both) - len(first)}\n"
    os.utime(roms / "GBA/Flat", (cards.STAMP,) * 2)
    assert len({result["id"] for phase, result in results.items() if phase != "remove"}) == 1
    if counter == "io":
        assert not results["two-unchanged"]["write"]
        assert results["two-touch"]["write"] == 1  # one folder cache
        assert results["two-initial"]["empty_reads"] == sum(name.endswith(".gb") for name in names)
    return results


def run(work, n, sources, rounds, whole):
    base = work / str(n)
    cards.create(base, n)
    roms = base / "ROMS"
    names = {name for name, _ in cards.files(n)}
    assert len(names) == n
    measurements = {key: [] for key in sources}
    io_results = {}
    identities = {}
    instrument = "whole" if whole else work / "counter.dylib"
    for number in range(rounds + 1):
        for key in list(sources)[::(-1 if number % 2 else 1)]:
            counter = instrument if number < rounds else "io"
            results = trial(base / f"{key}-{number}", roms, names, sources[key], counter)
            results.update(check_two(base / f"two-{key}-{number}", roms, names, sources[key], counter))
            for phase, result in results.items():
                identity = result.pop("id")
                assert identities.setdefault(phase, identity) == identity, (key, phase)
            if number < rounds:
                measurements[key].append(results)
            else:
                io_results[key] = results
            print(f"{n} {key} {number + 1}/{rounds + 1}", file=sys.stderr, flush=True)
    for phase in PHASES + TWO:
        for key in sources:
            samples = measurements[key]
            metrics = {field: [sample[phase][field] for sample in samples] for field in samples[0][phase]}
            record = dict(n=n, phase=phase, version=key, scope="process" if whole else "main",
                          **io_results[key][phase], **metrics)
            record.update({field + "_median": statistics.median(values) for field, values in metrics.items()})
            print(json.dumps(record), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", default=BASE, help="commit containing the two index scripts")
    parser.add_argument("--after", default="working", help="commit or working")
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--whole-process", action="store_true", help="include Python startup and imports")
    parser.add_argument("--sizes", type=int, nargs="+", choices=cards.SIZES, default=cards.SIZES)
    args = parser.parse_args()
    if sys.platform != "darwin" or args.rounds < 1:
        parser.error("use a Mac, at least one round and at least 100 files")
    work = Path(tempfile.mkdtemp(prefix="bird-library-"))
    print(f"Temporary benchmark files in {work}", file=sys.stderr)
    if not args.whole_process:
        compile_counter(work)
    sources = {"old": version(work / "old", args.before), "new": version(work / "new", args.after)}
    for n in sorted(args.sizes):
        run(work, n, sources, args.rounds, args.whole_process)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(*sys.argv[2:])
    else:
        main()
