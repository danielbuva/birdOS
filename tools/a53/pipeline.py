"""Read-only TF1 transfer, initialization and decode overlap experiment."""
import ctypes as c
import hashlib
import hmac
import os
from pathlib import Path
import struct
import subprocess

SECTOR = 512
AUX = {
    "bird-initramfs.cpio.gz": (445154, "81c05367c38514cdf955a7fab93136e5272c756bde44941c480d29d5c8303465"),
    "dtb.img": (49090, "e6458c1fc25cfeeeab3d496443df647b44fad8179175b5a198a5b6e1a49397a2"),
}


def rounded(n):
    return (n + SECTOR - 1) // SECTOR * SECTOR


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def blocks(frame, size):
    # Only prevalidated, standard independent B6/B7 frames with full blocks
    # before the final short block. Never derive a write address from TF1.
    check(frame[:5] == bytes.fromhex("04224d1864") and frame[5] in (0x60, 0x70),
          "unsupported frame format")
    maximum = (1 << 20) if frame[5] == 0x60 else (4 << 20)
    pos, output, result = 7, 0, []
    while output < size:
        length, = struct.unpack_from("<I", frame, pos)
        end = pos + 4 + (length & 0x7fffffff)
        check(0 < (length & 0x7fffffff) <= maximum and end <= len(frame)-8,
              "bad block length")
        result.append([pos, end, output, min(maximum, size-output)])
        output += result[-1][3]
        pos = end
    check(frame[pos:pos+4] == bytes(4) and pos+8 == len(frame), "wrong block count or tail")
    return result


def trial(name, frame, size, schedules, replay=False):
    return [dict(name=name+"-"+policy, policy=policy, source=name if replay else "",
                 length=len(frame), header=frame[:7].hex(), blocks=blocks(frame, size),
                 sha=hashlib.sha256(frame).hexdigest()) for policy in schedules]


def alternatives(image, frame):
    # Change one property at a time: density, match selection, fill latency.
    return {"reference": frame, **{
        name: subprocess.check_output(["lz4", "-qc", "-BI", "-T1", *flags], input=image)
        for name, flags in (("dense", ["-12", "-B7"]),
                            ("fast", ["-12", "--favor-decSpeed", "-B7"]),
                            ("small", ["-9", "-B6"]))}}


def direct(fd, dest, start, end, limit):
    """Aligned read only. Reject short reads except the exact FAT EOF."""
    count = os.preadv(fd, [dest[:rounded(end-start)]], start)
    check(count == min(rounded(end-start), limit-start), "short TF1 read")


def overlap(reads, decodes):
    # Each lane is serial. Sum wall-time intersections, not CPU occupancy.
    return sum(max(0, min(b, d)-max(a, c)) for a, b in reads for c, d in decodes)


def worker(plan):
    from concurrent.futures import ThreadPoolExecutor
    from time import monotonic_ns as now, process_time_ns as cpu_time
    from __main__ import Buffer, PTR, SIZE, RELEASE, digest
    import pinned

    kernel = RELEASE / "KERNEL"
    original = kernel.read_bytes()
    check(digest(original) == pinned.FRAME_SHA, "installed kernel changed")
    kernel_fd = os.open(kernel, os.O_RDONLY | os.O_DIRECT)
    side = {}
    for name, (length, _) in AUX.items():
        file = RELEASE / name
        check(file.stat().st_size == length, "side file size")
        side[name] = os.open(file, os.O_RDONLY | os.O_DIRECT), Buffer(rounded(length))

    lib = c.CDLL("./bench.so")
    decode = lib.inline0_decode
    decode.argtypes = (PTR, SIZE, PTR, c.POINTER(SIZE))
    check(c.cast(decode, PTR).value % 65536 == pinned.OFFSETS["inline"][0]-0x2c000,
          "decoder moved")
    dst = Buffer(pinned.IMAGE_SIZE)
    incoming = Buffer(rounded(max(s["length"] for s in plan["cases"])))
    frames = {}
    for case in plan["cases"]:
        name = case["source"]
        if name and name not in frames:
            frame = Path(name).read_bytes()
            check(digest(frame) == case["sha"], "replay frame mismatch")
            frames[name] = Buffer(len(frame))
            frames[name].view[:] = frame
    pool = ThreadPoolExecutor(max_workers=1)

    def run(case, measure):
        length, policy = case["length"], case["policy"]
        source = frames.get(case["source"], incoming)
        stream = policy in ("stream", "both")
        chunks = case["blocks"]
        header = bytes.fromhex(case["header"])
        reads, decodes, init = [], [], []
        # Replays read the matching byte count from KERNEL, wrapping at
        # the last complete sector if larger. No other TF1 data is touched.
        span = len(original) // SECTOR * SECTOR if length > len(original) else len(original)
        expected = original[:min(span, length)] + original[:max(0, length-span)]
        check(length < 2*span, "unsupported replay length")
        c.memset(PTR(dst.ptr), 0x5a, pinned.IMAGE_SIZE)

        def transfer(lo, hi):
            begin = now()
            while lo < hi:
                first = lo % span
                count = min(span-first, hi-lo)
                direct(kernel_fd, incoming.view[lo:], first, first+count, len(original))
                lo += count
            reads.append((begin, now()))

        def initialize():
            # Load auxiliary files and initialize their checked header data.
            # No DT edits, decompression of the initrd or hardware writes.
            begin = now()
            for name, (fd, buf) in side.items():
                n, expected_hash = AUX[name]
                t = now()
                direct(fd, buf.view, 0, n, n)
                reads.append((t, now()))
                check(digest(buf.view[:n]) == expected_hash, "wrong side file")
                if name == "dtb.img":
                    magic, total, tree, strings, reserve = struct.unpack_from(">5I", buf.view)
                    check(magic == 0xd00dfeed and reserve < tree < strings < total <= n,
                          "bad DTB header")
                else:
                    check(buf.view[:3] == b"\x1f\x8b\x08", "bad initramfs header")
            init.append((begin, now()))

        def expand(part=None):
            begin = now()
            if part:
                pos, end, out, size = part
                lo, hi = pos-7, end+4
                # Only the consumer touches completed sectors. Temporarily
                # frame one block, then restore even on a decoder failure.
                head = bytes(source.view[lo:pos])
                tail = bytes(source.view[end:hi])
                source.view[lo:pos] = header
                source.view[end:hi] = bytes(4)
            else:
                lo, hi, out, size = 0, length, 0, pinned.IMAGE_SIZE
            n = SIZE(size)
            try:
                status = decode(source.ptr+lo, hi-lo, dst.ptr+out, c.byref(n))
                check(status == 0 and n.value == size, "bad decoded block")
            finally:
                if part:
                    source.view[lo:pos] = head
                    source.view[end:hi] = tail
            decodes.append((begin, now()))

        def fetch(i):
            lo = rounded(chunks[i-1][1]+4) if i else 0
            hi = length if i == len(chunks)-1 else rounded(chunks[i][1]+4)
            transfer(lo, hi)
            if i == len(chunks)-1 and policy == "both":
                initialize()

        cpu = cpu_time()
        start = now()
        if policy == "bulk":
            transfer(0, length)
            initialize()
            expand()
        elif policy == "aux":
            transfer(0, length)
            task = pool.submit(initialize)
            expand()
            task.result()
        elif policy == "chunks" or stream:
            if stream:
                fetch(0)
            for i, part in enumerate(chunks):
                if not stream:
                    fetch(i)
                elif i+1 < len(chunks):
                    task = pool.submit(fetch, i+1)
                expand(part)
                if stream and i+1 < len(chunks):
                    task.result()
            if policy != "both":
                initialize()
        else:
            raise ValueError("unknown pipeline policy")
        ready = now()
        used = cpu_time()-cpu
        check(hmac.compare_digest(incoming.view[:length], expected), "TF1 bytes differ")
        check(digest(source.view[:length]) == case["sha"], "frame changed")
        check(dst.view[56:60] == b"ARM\x64" and digest(dst.view) == pinned.IMAGE_SHA,
              "Image mismatch")
        dst.check()
        verified = now()
        return verified-start, {}, dict(ready_ns=ready-start, cpu_ns=used,
            io_ns=sum(b-a for a,b in reads), decode_ns=sum(b-a for a,b in decodes),
            init_ns=init[0][1]-init[0][0], overlap_ns=overlap(reads, decodes),
            init_overlap_ns=overlap(init, decodes))
    return run
