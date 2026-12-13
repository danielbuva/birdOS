#!/usr/bin/env python3
"""Compare pinned U-Boot functions in Linux userspace. No boot or card I/O."""

import argparse
import ctypes as c
import hashlib
import mmap
import os
from pathlib import Path
import time

# Offsets from the pinned --headroom builds (ulz4fn, memmove). Only these
# digests have been checked for the call graph and PC-relative loads below.
OFFSETS = {
    "control": (0x2c6e4, 0x2f380),
    "wide": (0x2c6e0, 0x2f39c),
    "direct": (0x2c718, None),
    "inline": (0x2c6a0, None),
}
LOW, HIGH = 17563981, 62 << 20
FRAME_SHA = "658d99c83c42772b557366eb6deec34250d0a065d99822151c060f44038d050c"
IMAGE_SIZE = 17637384
IMAGE_SHA = "3f6708687259ff03c12c22b536af19f2c285f4a8afd0b67ab7062087505f25b9"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def proper(mode, blob):
    import headroom
    if digest(blob) != headroom.DIGESTS[mode]:
        raise ValueError(f"unexpected {mode} firmware")
    return headroom.fit.parse_fit(blob[headroom.direct.SLOT:])["/images/uboot"]["data"]


def layout(code, shift):
    # All relative calls between the decoder and its helpers stay in
    # 2c000..30000. ADRP instructions stay on their original pages and
    # read constants on unshifted pages 32000 and 33000. Never emit SPL,
    # the image entry point, a bootable FIT or a patched instruction.
    if len(code) != 292168 or shift not in range(0, 32, 4):
        raise ValueError("unexpected decoder layout")
    return (bytes(shift) + code[0x2c000:0x30000] + bytes(4096 - shift)
            + code[0x31000:0x35000])


def prepare(build, kernel, out):
    import headroom
    import shutil
    import subprocess
    import tempfile

    blobs = {m: proper(m, (build / f"{m}.bin").read_bytes()) for m in OFFSETS}
    frame = kernel.read_bytes()
    if digest(frame) != FRAME_SHA:
        raise ValueError("expected the prescan KERNEL.lz4")
    image = headroom.one.lz4.parse_lz4_frame(frame, output_limit=HIGH).output
    if len(image) != IMAGE_SIZE or digest(image) != IMAGE_SHA:
        raise ValueError("unexpected Image")
    out = out.resolve()
    out.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        asm = [".text"]
        for mode, (decode, copy) in OFFSETS.items():
            for shift in (range(0, 32, 4) if mode in ("wide", "inline") else [0]):
                label = mode + str(shift)
                Path(tmp, label).write_bytes(layout(blobs[mode], shift))
                asm += [".balign 65536", f'{label}:', f'.incbin "{label}"']
                for kind, offset in (("decode", decode), ("copy", copy)):
                    if offset is None or (kind == "copy" and shift):
                        continue
                    fn = f"{label}_{kind}"
                    asm += [f".globl {fn}", f".type {fn},%function",
                            f".set {fn},{label}+{offset - 0x2c000 + shift}"]
        subprocess.run(["clang", "--target=aarch64-linux-gnu", "-c", "-x", "assembler",
                        "-o", "bench.o", "-"], input="\n".join(asm) + "\n", text=True,
                       cwd=tmp, check=True)
        subprocess.run(["ld.lld", "-shared", "-o", out/"bench.so", "bench.o"], cwd=tmp, check=True)
    (out/"frame").write_bytes(frame)
    shutil.copyfile(__file__, out/"bench.py")
    for name in ("bench.py", "bench.so", "frame"):
        print(digest((out/name).read_bytes()), name, sep="  ")


def cases(series):
    if series == "layout":
        return [(m, s, HIGH) for m in ("wide", "inline") for s in range(0, 32, 4)]
    return [(m, 0, bound) for m in OFFSETS
            for bound in ((LOW, HIGH) if m in ("control", "wide") else (HIGH,))]


def measure(series, pairs):
    if os.getuid() == 0:
        os.setgroups([])
        os.setgid(65534)
        os.setuid(65534)
    os.sched_setaffinity(0, {0})
    lib = c.CDLL("./bench.so")
    clock = Path("/sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq")
    freq = int(clock.read_text())
    frame = Path("frame").read_bytes()
    if digest(frame) != FRAME_SHA:
        raise ValueError("unexpected measurement frame")
    a, b = mmap.mmap(-1, HIGH), mmap.mmap(-1, 10 * LOW)
    src, dst = (c.addressof(c.c_char.from_buffer(buf)) for buf in (a, b))
    order = cases(series)
    for i in range(2 * pairs + 1):  # Round 0 warms the buffers.
        for mode, shift, limit in (order if i % 2 == 0 else reversed(order)):
            a[:len(frame)] = frame
            size = c.c_size_t(10 * LOW if limit == LOW else HIGH)
            fn = getattr(lib, f"{mode}{shift}_decode")
            fn.argtypes = (c.c_void_p, c.c_size_t, c.c_void_p, c.POINTER(c.c_size_t))
            if int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) >= 65000:
                raise RuntimeError("stop the bench and cool down")
            if int(clock.read_text()) != freq:
                raise RuntimeError("CPU frequency changed")
            start = time.process_time_ns()
            status = fn(src, limit, dst, c.byref(size))
            decode_ns = time.process_time_ns() - start
            if status or size.value != IMAGE_SIZE:
                raise RuntimeError("decoder failed")
            result, copy_ns = b, 0
            if series == "limits" and OFFSETS[mode][1]:
                move = getattr(lib, f"{mode}0_copy")
                move.argtypes = (c.c_void_p, c.c_void_p, c.c_size_t)
                move.restype = c.c_void_p
                start = time.process_time_ns()
                ptr = move(src, dst, IMAGE_SIZE)
                copy_ns = time.process_time_ns() - start
                if ptr != src:
                    raise RuntimeError("copy failed")
                result = a
            if int(clock.read_text()) != freq or digest(memoryview(result)[:IMAGE_SIZE]) != IMAGE_SHA:
                raise RuntimeError("CPU frequency or output changed")
            print(i, mode, shift, limit, freq, decode_ns, copy_ns, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(required=True, dest="command")
    host = cmd.add_parser("prepare")
    for field in ("build", "kernel", "out"):
        host.add_argument(field, type=Path)
    device = cmd.add_parser("measure")
    device.add_argument("series", choices=("limits", "layout"))
    device.add_argument("pairs", type=int, choices=range(1, 11))
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.build, args.kernel, args.out)
    else:
        measure(args.series, args.pairs)
