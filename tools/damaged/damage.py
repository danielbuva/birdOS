#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""What a bad card does to a file, for the tests of the Python that reads one.

`spoil` gives a file's bytes damaged in the ways a card, a cut write or a
strange program leaves them. `run` calls a function in a child of its own with
a limit on its time and memory, and says what went wrong there: Python has no
sanitizers, so an exception nobody caught, a hang and a flood of memory are
what a test looks for. The same seed always gives the same files.
"""
import contextlib
import errno
import io
import json
import os
import random
import resource
import shutil
import signal
import sys
import time
import traceback

def memory_folder():
    """Some cases run a helper. Patching also leaves 64 MiB free on the card."""
    try:
        info = os.statvfs("/dev/shm")
    except OSError:
        return None
    if info.f_flag & getattr(os, "ST_NOEXEC", 0) or info.f_bavail * info.f_frsize < 128 << 20:
        return None
    return "/dev/shm"


MEMORY = memory_folder()
WRONG = (None, True, -1, 1.5, 1 << 70, "", "x", [], [1], {}, {"x": 1}, [["x"]], "\ud800")


def leaf(value, rng):
    """The same JSON with one part of another kind."""
    if isinstance(value, dict) and value and rng.random() < .85:
        key = rng.choice(list(value))
        if rng.random() < .15:
            return {k: v for k, v in value.items() if k != key}
        return {**value, key: leaf(value[key], rng)}
    if isinstance(value, list) and value and rng.random() < .85:
        at = rng.randrange(len(value))
        if rng.random() < .15:
            return value[:at] + value[at + 1:]
        return [*value[:at], leaf(value[at], rng), *value[at + 1:]]
    return rng.choice(WRONG)


def spoil(data, rng, count, most=None):
    """(what was done, the bytes), the fixed ones first and then count random ones.
    most: only so many of the fixed ones, for a quick test."""
    size = len(data)
    lines = data.split(b"\n")
    middle = len(lines) // 2
    first = [
        ("empty", b""),
        ("zeros", bytes(size)),
        ("ones", b"\xff" * size),
        ("zeros to the end", data[:size // 2] + bytes(size - size // 2)),
        ("zeros from the start", bytes(min(512, size)) + data[512:]),
        ("half", data[:size // 2]),
        ("last byte gone", data[:-1]),
        ("CRLF", data.replace(b"\n", b"\r\n")),
        ("twice", data + data),
        ("NUL in a line", b"\n".join([*lines[:middle], lines[middle][:3] + b"\0" + lines[middle][3:], *lines[middle + 1:]])),
        ("a line of zeros", b"\n".join([*lines[:middle], bytes(40), *lines[middle:]])),
        ("a long line", b"\n".join([*lines[:middle], b"/storage/roms/GBA/" + b"x" * 300 + b".gba",
                                    b"/storage/roms/GBA/" + b"y/" * 3000 + b"z.gba", *lines[middle:]])),
        ("bad UTF-8", b"\n".join([*lines[:middle], b"/storage/roms/GBA/\xff\xfe\xed\xa0\x80.gba", *lines[middle:]])),
    ]
    with contextlib.suppress(ValueError):
        value = json.loads(data)
        first += [(f"JSON {text[:12].decode()}", text) for text in
                  (b"[]", b"{}", b"null", b'"x"', b"0", b"[" * 100000, b'{"a":' * 100000, b"1" * 5000)]
        first += [("another kind", json.dumps(leaf(value, rng)).encode()) for _ in range(max(4, count))]
    yield from first if most is None else rng.sample(first, min(most, len(first)))
    for _ in range(count):
        kind, at = rng.randrange(6), rng.randrange(size + 1)
        if kind == 0:
            yield f"cut at {at}", data[:at]
        elif kind == 1:
            length = rng.choice((1, 16, 512, 4096))
            yield f"{length} zeros at {at}", data[:at] + bytes(min(length, size - at)) + data[at + length:]
        elif kind == 2 and at < size:
            yield f"a bit at {at}", data[:at] + bytes([data[at] ^ 1 << rng.randrange(8)]) + data[at + 1:]
        elif kind == 3:
            yield f"more at {at}", data[:at] + rng.randbytes(rng.choice((1, 3, 40))) + data[at:]
        elif kind == 4:
            yield f"less at {at}", data[:at] + data[at + rng.choice((1, 3, 40)):]
        else:
            here = rng.randrange(size + 1)
            yield f"a piece of {at} at {here}", data[:here] + data[at:at + 200] + data[here:]


@contextlib.contextmanager
def broken(*paths, error=errno.EIO, writes=False):
    """Every way to open, list or look at these paths fails, as on a bad card.
    writes: only opening one of them (or a file beside it, .NAME.tmp) to write."""
    paths = {os.fspath(path) for path in paths}
    true = {(io, "open"): io.open, (os, "open"): os.open, (os, "scandir"): os.scandir, (os, "listdir"): os.listdir}

    def refuse(call, name):
        def wrapped(path=".", *rest, **more):
            text = None
            with contextlib.suppress(TypeError):
                text = os.fsdecode(path)
            if text in paths:
                mode = rest[0] if rest else more.get("mode", more.get("flags", "r"))
                to_write = bool(mode & 3) if isinstance(mode, int) else any(c in str(mode) for c in "wax+")
                if not writes or to_write:
                    raise OSError(error, os.strerror(error), text)
            return call(path, *rest, **more)
        return wrapped
    import builtins
    for (module, name), call in true.items():
        setattr(module, name, refuse(call, name))
    was, builtins.open = builtins.open, io.open
    try:
        yield
    finally:
        builtins.open = was
        for (module, name), call in true.items():
            setattr(module, name, call)


def run(job, seconds=10, memory=700 << 20):
    """None, or what went wrong: the end of the traceback, "too slow" or "killed"."""
    ours, theirs = os.pipe()
    pid = os.fork()
    if not pid:
        code = 1
        try:
            os.close(ours)
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            with contextlib.suppress(ValueError, OSError):      # macOS has no such limit
                resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
            signal.setitimer(signal.ITIMER_REAL, seconds)
            with open(os.devnull, "w") as nowhere, contextlib.redirect_stdout(nowhere):
                job()
            code = 0
        except BaseException as error:  # noqa: BLE001 all of it is what the test is for
            text = "".join(traceback.format_exception(error)[-4:])
            os.write(theirs, text[-3000:].encode("utf-8", "replace"))
        finally:
            os._exit(code)
    os.close(theirs)
    said = b""
    while piece := os.read(ours, 4096):
        said += piece
    os.close(ours)
    _, status = os.waitpid(pid, 0)
    if os.WIFSIGNALED(status):
        return "too slow" if os.WTERMSIG(status) == signal.SIGALRM else f"killed by {os.WTERMSIG(status)}"
    return said.decode() or ("failed" if status else None)


def place(path, data):
    """data: bytes, "folder" or None for no file."""
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)
    if data == "folder":
        path.mkdir()
    elif data is not None:
        path.write_bytes(data)


def main(work, description):
    """work(rng, count) yields (case, what went wrong or None)."""
    import argparse
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("count", type=int, nargs="?", default=20, help="random cases for each file")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--only", default="", help="cases whose name has this in it")
    parser.add_argument("--all", action="store_true", help="show every failure, not one of a kind")
    args = parser.parse_args()
    start, cases, bad, seen = time.monotonic(), 0, 0, set()
    for case, wrong in work(random.Random(args.seed), args.count, args.only):
        cases += 1
        if wrong:
            bad += 1
            kind = wrong.strip().splitlines()[-1][:60] + "|" + "|".join(
                line.strip() for line in wrong.splitlines() if line.strip().startswith("File"))[-300:]
            if args.all or kind not in seen:
                seen.add(kind)
                print(f"--- {case}\n{wrong.strip()}", flush=True)
    print(f"{cases} cases, {bad} failed, {len(seen)} kinds, {time.monotonic() - start:.0f} s, seed {args.seed}")
    return bool(bad)
