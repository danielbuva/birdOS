#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Is a position packed and unpacked by several threads the same as by one? (bird-unpack.patch)

usage: check-unpack.py TREE [--libdeflate DIR] [--sanitize thread|address] [--time FILE]

TREE is RetroArch with our patches. Its reader is built twice, with threads and without, and both
read whole, damaged, cut and unusual files in steps of several sizes. Every answer has to be the
same: how much was read, what it was, and that a bad file is refused. Then both write positions,
cross-read the results and check each encoder against a full card at its own byte boundaries.
"""
import argparse
import os
from pathlib import Path
import random
import statistics
import struct
import subprocess
import sys
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
CHUNK = 131072
SOURCES = """streams/rzip_stream.c streams/file_stream.c streams/trans_stream.c streams/trans_stream_zlib.c
    streams/trans_stream_pipe.c vfs/vfs_implementation.c file/file_path.c file/file_path_io.c compat/compat_strl.c compat/fopen_utf8.c
    encodings/encoding_utf.c string/stdstring.c time/rtime.c rthreads/rthreads.c""".split()


def packed(data, chunk=CHUNK, size=None, level=1, cut=None, tail=b""):
    """A file as RetroArch writes it. `cut` packs less into each chunk than the header says,
    `tail` is junk behind each chunk's data."""
    body = [b"#RZIPv\x01#" + struct.pack("<IQ", chunk, len(data) if size is None else size)]
    for at in range(0, len(data), cut or chunk):
        part = zlib.compress(data[at:at + (cut or chunk)], level) + tail
        body.append(struct.pack("<I", len(part)) + part)
    return b"".join(body)


def content(rng, size):
    """As in a position: runs of zeros, values that repeat, noise."""
    out = bytearray()
    while len(out) < size:
        kind = rng.randrange(3)
        many = rng.randrange(1, 60000)
        out += bytes(many) if kind == 0 else rng.randbytes(rng.randrange(1, 40)) * (many // 20 + 1) if kind == 1 else rng.randbytes(many)
    return bytes(out[:size])


def files(rng):
    def data(size):
        return content(rng, size)

    for size in (1, CHUNK - 1, CHUNK, 7 * CHUNK, 8 * CHUNK - 1, 8 * CHUNK, 8 * CHUNK + 1, 9 * CHUNK, 5_000_000, 27_262_976 + 77):
        yield f"whole {size}", packed(data(size))
    body = data(30 * CHUNK + 1234)
    good = packed(body)
    yield "not packed", body
    yield "level 6", packed(body, level=6)
    for chunk in (4096, 65536, CHUNK * 2):
        yield f"chunks of {chunk}", packed(body, chunk)
    yield "short chunks", packed(body, cut=100_000)
    yield "long chunks", packed(body, cut=CHUNK + 5000)
    yield "far too long chunks", packed(body, cut=CHUNK * 2)
    yield "junk in the chunks", packed(body, tail=b"junk")
    yield "more behind it", good + b"more" * 1000
    for size in (len(body) - 1, len(body) + 1, len(body) + CHUNK, 20 * CHUNK, 1 << 27, 1 << 40, 1 << 63, (1 << 64) - 1, 0):
        yield f"says {size}", packed(body, size=size)
    for many in (0, 1, 19, 20, 21, 24, 25, 5000, len(good) // 2, len(good) - 1):
        yield f"cut at {many}", good[:many]
    for _ in range(60):
        bad = bytearray(good)
        for _ in range(rng.choice((1, 1, 1, 5))):
            bad[rng.randrange(20, len(bad))] ^= 1 << rng.randrange(8)
        yield "a wrong bit", bytes(bad)
    at, heads = 20, []
    while at < len(good):
        heads.append(at)
        at += 4 + struct.unpack_from("<I", good, at)[0]
    for head in (0, 1, 7, 8, len(heads) - 2, len(heads) - 1):
        end = heads[head] + 4 + struct.unpack_from("<I", good, heads[head])[0]
        for what, offset in (("zlib header", heads[head] + 4), ("Adler checksum", end - 1)):
            bad = bytearray(good)
            bad[offset] ^= 1
            yield f"chunk {head} with a bad {what}", bytes(bad)
        for value in (0, 1, CHUNK * 2, CHUNK * 2 + 1, 0xFFFFFFFF):
            bad = bytearray(good)
            struct.pack_into("<I", bad, heads[head], value)
            yield f"chunk {head} says {value}", bytes(bad)


def build(tree, out, *flags, libdeflate=None):
    common = tree / "libretro-common"
    cc = ["cc", "-O2", "-g", "-std=gnu11", "-w", "-DHAVE_ZLIB", *flags, f"-I{common}/include"]
    # Count calls from the stream itself. This works on hosts without GNU ld too.
    count = ["-Dslock_new=counted_slock_new", "-Dfilestream_seek=counted_filestream_seek"]
    libs = []
    if libdeflate:
        cc.extend(["-DBIRD_LIBDEFLATE", f"-I{libdeflate}"])
        count.extend(["-Dlibdeflate_zlib_decompress_ex=counted_decode",
                      "-Dlibdeflate_alloc_compressor=test_compressor"])
        libs.append(libdeflate / "libdeflate.a")
    stream = out.with_suffix(".o")
    subprocess.run([*cc, *count, "-c", common / SOURCES[0], "-o", stream], check=True)
    subprocess.run([*cc, HERE / "check-unpack.c", stream, *(common / name for name in SOURCES[1:]),
                    *libs, "-lz", "-lpthread", "-o", out], check=True)
    return out


def ways(size, step):
    """How many of the readings are long enough, and begin at a chunk, for several threads."""
    at = count = 0
    while at < size:
        want = min(step or size, size - at)
        whole = want if at + want == size else want - want % CHUNK
        count += at % CHUNK == 0 and whole >= 8 * CHUNK
        at += want
    return count


def unpacked(data):
    """What a file holds, by Python's own zlib."""
    out, at = [], 20
    while at < len(data):
        size = struct.unpack_from("<I", data, at)[0]
        assert 0 < size <= len(data) - at - 4
        inflater = zlib.decompressobj()
        out.append(inflater.decompress(data[at + 4:at + 4 + size]) + inflater.flush())
        assert inflater.eof and not inflater.unused_data and not inflater.unconsumed_tail
        assert len(out[-1]) == min(CHUNK, struct.unpack_from("<Q", data, 12)[0] - (len(out) - 1) * CHUNK)
        at += 4 + size
    return b"".join(out)


def check_writing(one, many, work, rng, fast=False):
    """Cross-read full files. Check each encoder's exact card-full boundary."""
    done = failed = 0
    for size in (1, 7 * CHUNK, 8 * CHUNK, 8 * CHUNK + 1, 9 * CHUNK, 9 * CHUNK + 1, 21 * CHUNK, 5_000_000, 27_263_053):
        body = content(rng, size)
        (work / "body").write_bytes(body)
        for step in (0, 100 * 1024, CHUNK * 9 + 1):
            streams = []
            for program in one, many:
                out = work / f"out-{program.name}"

                def pack(limit, encoder="all"):
                    out.unlink(missing_ok=True)
                    run = subprocess.run([program, "pack", work / "body", out, str(step), str(limit)],
                                         capture_output=True, text=True, timeout=120, check=True,
                                         env=dict(os.environ, BIRD_TEST_ENCODER=encoder))
                    return run.stdout.split(" | ")

                said = pack(-1)
                assert said[0] == "written", (program, size, step, said)
                data = out.read_bytes()
                assert data[:20] == b"#RZIPv\x01#" + struct.pack("<IQ", CHUNK, size)
                assert unpacked(data) == body
                streams.append(data)
                # Each result has to work in the other reader, including the
                # serial zlib implementation that predates the fast path.
                reader = many if program == one else one
                read = subprocess.check_output([reader, "0", out], text=True, timeout=120)
                assert " whole " in read and f" sum {zlib.crc32(body):08x} " in read, read
                done += 1
                if step == 0 and size == 5_000_000:
                    length = len(data)
                    for limit in (0, 1, 19, 20, 21, 24, 30_000, length // 3, length // 2, length - 20_000, length - 1, length):
                        status = pack(limit)[0]
                        assert status == ("failed" if limit < length else "written"), (program, limit, status)
                        if limit == length:
                            assert out.read_bytes() == data
                            done += 1
                        else:
                            assert not out.exists() or out.stat().st_size <= limit
                            failed += 1
                    if fast and program == many:
                        # Failing all encoder allocations uses the serial writer.
                        # With only one, the owner completes each chunk alone.
                        assert streams[0] != streams[1]
                        for mode, expected in zip(("none", "owner"), streams):
                            assert pack(len(expected) - 1, mode)[0] == "failed"
                            failed += 1
                            assert pack(len(expected), mode)[0] == "written" and out.read_bytes() == expected
                            done += 1
            wide = size > 8 * CHUNK and (not step or step > 8 * CHUNK)
            if wide:
                assert int(said[1].split()[0]) > 0, (size, step, said)
            if not (fast and wide):
                assert streams[0] == streams[1]
    return done, failed


def main():
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("tree", type=Path)
    ask.add_argument("--libdeflate", type=Path, help="directory with the host's libdeflate.h and libdeflate.a for parallel reads and writes")
    ask.add_argument("--sanitize", choices=("thread", "address"))
    ask.add_argument("--time", type=Path, help="a packed position, to time both ways on this computer")
    ask.add_argument("--seed", type=int, default=1)
    say = ask.parse_args()
    extra = [f"-fsanitize={say.sanitize}"] if say.sanitize else []
    with tempfile.TemporaryDirectory(prefix="bird-unpack-") as work:
        work = Path(work)
        one = build(say.tree, work / "one", *extra)
        many = build(say.tree, work / "many", "-DHAVE_THREADS", *extra, libdeflate=say.libdeflate)
        if say.time:
            (work / "body").write_bytes(unpacked(say.time.read_bytes()))
            for name, program in ("one thread", one), ("several", many):
                times = subprocess.run([program, "time", "21", say.time], check=True, capture_output=True, text=True).stdout.split()
                packs = [subprocess.run([program, "pack", work / "body", work / "out", "0", "-1"], check=True, capture_output=True,
                                        text=True).stdout.split()[-1] for _ in times]
                print(f"{name}: unpacked in {statistics.median(map(float, times)):.1f} ms, packed in "
                      f"{statistics.median(map(float, packs)):.1f}, middle of {len(times)}")
            return 0
        names, sizes = [], []
        for name, body in files(random.Random(say.seed)):
            names.append(name)
            sizes.append(struct.unpack_from("<Q", body.ljust(20, b"\0"), 12)[0])
            (work / f"{len(names) - 1:03}").write_bytes(body)
        paths = [work / f"{i:03}" for i in range(len(names))]
        wrong = refused = 0
        for step in 0, 100 * 1024, CHUNK * 9, CHUNK * 9 + 1:
            answers = []
            for program in one, many:
                run = subprocess.run([program, str(step), *paths], capture_output=True, text=True, env=os.environ | {"TSAN_OPTIONS": "exitcode=9"})
                if run.returncode:
                    print(run.stderr[-3000:])
                    print(f"FAIL: {program.name} ended with {run.returncode}")
                    return 1
                answers.append(run.stdout.splitlines())
            for name, body, a, b in zip(names, sizes, *answers, strict=True):
                (a, _), (b, how) = a.split(" | "), b.split(" | ")
                whole = name.startswith("whole") or name in ("level 6", "more behind it")
                if whole and body >= 8 * CHUNK and (not step or step >= 8 * CHUNK) and how != f"{ways(body, step)} 0":
                    a += f", {ways(body, step)} time(s) by several threads"
                    b += f", begun and done again: {how}"
                refused += "refused" in a
                if a != b:
                    wrong += 1
                    print(f"FAIL: {name}, step {step}\n  one:  {a}\n  many: {b}")
        written = check_writing(one, many, work, random.Random(say.seed), bool(say.libdeflate))
        bad = wrong or not written
        print(f"{'FAIL' if bad else 'PASS'}: {len(names)} files in 4 steps, {refused} readings refused by both, {wrong} differ"
              + (f"; {written[0]} successful writes checked, {written[1]} full-card failures detected" if written else ""))
        return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
