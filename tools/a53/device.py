"""Temporary, unprivileged B/B measurement worker. No installation or policy changes."""
import ctypes as c
import hashlib
import json
import mmap
import os
from pathlib import Path
import struct
import subprocess
import time

RELEASE = Path("/flash/bird-releases/v6.23-full")
MANIFEST = "fc7b99245dcc58d4a06919658edc99961c769402d9d7192a888f404de0e1d259"
HWDB = Path("/storage/bird-data/Bird/state/hwdb.bin.zst")
CPU = Path("/sys/devices/system/cpu")
POLICY = CPU / "cpufreq/policy0"
LIBC = c.CDLL(None, use_errno=True)
PAGE = mmap.PAGESIZE
PTR = c.c_void_p
SIZE = c.c_size_t


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def conditions():
    temp = int(Path("/sys/class/thermal/thermal_zone0/temp").read_text())
    require(0 < temp < 65000 and (CPU / "online").read_text().strip() == "0"
            and int((POLICY / "scaling_cur_freq").read_text()) == 480000
            and (POLICY / "scaling_governor").read_text().strip() == "powersave"
            and Path("/run/lid-closed.flag").exists()
            and Path("/sys/class/graphics/fb0/blank").read_text().strip() == "4"
            and Path("/sys/class/power_supply/axp20x-usb/online").read_text().strip() == "1"
            and not Path("/run/bird/content-session.pid").exists(), "conditions changed")
    return temp


class Counters:
    """Unprivileged thread only. Ignore multiplexed or unavailable events."""
    def __init__(self):
        self.events = {}
        for name, event in (("cycles", 0), ("instructions", 1), ("misses", 3),
                            ("branches", 4), ("mispredicts", 5)):
            # perf_event_attr VER0, hardware, TOTAL_TIME_ENABLED|RUNNING,
            # exclude_kernel|exclude_hv. AArch64 __NR_perf_event_open.
            attr = struct.pack("=II7Q", 0, 64, event, 0, 0, 3, 96, 0, 0)
            fd = LIBC.syscall(241, attr, 0, -1, -1, 8)
            if fd >= 0:
                self.events[name] = fd

    def read(self):
        return {k: struct.unpack("=QQQ", os.read(fd, 24)) for k, fd in self.events.items()}

    def delta(self, before):
        result = {}
        for k, (n, enabled, running) in self.read().items():
            old, e, r = before[k]
            if running - r == enabled - e > 0 and n >= old:
                result[k] = n - old
        return result


class Buffer:
    def __init__(self, length):
        self.length = length
        end = (length + PAGE - 1) // PAGE * PAGE
        self.buf = mmap.mmap(-1, end + PAGE * 2)
        start = c.addressof(c.c_char.from_buffer(self.buf))
        for guard in (start, start + PAGE + end):
            require(LIBC.mprotect(PTR(guard), PAGE, 0) == 0, "guard page")
        self.ptr = start + PAGE
        self.view = memoryview(self.buf)[PAGE:PAGE + length]
        self.tail = memoryview(self.buf)[PAGE + length:PAGE + end]

    def check(self):
        require(not any(self.tail), "overrun")


def decoder():
    import pinned as bench
    lib = c.CDLL("./bench.so")
    frame = Path("frame").read_bytes()
    require(digest(frame) == bench.FRAME_SHA, "wrong frame")
    src, dst = Buffer(bench.HIGH), Buffer(bench.HIGH)
    src.view[:len(frame)] = frame

    def run(case, measure):
        mode, shift, copy = case["mode"], case["shift"], case["copy"]
        fn = getattr(lib, f"{mode}{shift}_decode")
        fn.argtypes = (PTR, SIZE, PTR, c.POINTER(SIZE))
        pc = c.cast(fn, PTR).value
        require(pc % 65536 == case["pc"] % 65536, "decoder moved")
        n = SIZE(bench.HIGH)
        src.view[:len(frame)] = frame
        # A skipped or partial write must not inherit a previous good Image.
        c.memset(PTR(dst.ptr), 0xa5, bench.IMAGE_SIZE + 64)
        ns, pmu, status = measure(fn, src.ptr, bench.HIGH, dst.ptr, c.byref(n))
        require(status == 0 and n.value == bench.IMAGE_SIZE, "decode failed")
        move_ns = 0
        if copy:
            move = getattr(lib, mode + "0_copy")
            move.argtypes, move.restype = (PTR, PTR, SIZE), PTR
            move_ns, _, result = measure(move, src.ptr, dst.ptr, n.value)
            require(result == src.ptr and digest(src.view[:n.value]) == bench.IMAGE_SHA,
                    "copy mismatch")
        require(digest(dst.view[:n.value]) == bench.IMAGE_SHA and
                dst.view[n.value:n.value+64] == b'\xa5' * 64, "wrong Image or overrun")
        return ns + move_ns, pmu, dict(copy_ns=move_ns, pc=pc % 65536)
    return run


def copies():
    lib = c.CDLL("./copies.so")
    lib.repeat_copy.argtypes = PTR, PTR, PTR, c.c_uint
    src, dst = Buffer(2050), Buffer(2050)
    data = bytes(range(256))*8

    def run(case, measure):
        fn = getattr(lib, "helper" + str(case["shift"]))
        pc = c.cast(fn, PTR).value
        require(pc % PAGE == case["pc"] % PAGE, "helper moved")
        offset, width = case["offset"], case["width"]
        src.view[offset:offset+2048] = data
        dst.view[:] = b"\x5a" * dst.length
        ns, pmu, status = measure(lib.repeat_copy, pc, dst.ptr + offset, src.ptr + offset, width)
        size = width * 128
        expected = b"\x5a"*offset + data[:size] + b"\x5a"*(dst.length-offset-size)
        require(status == 0 and dst.view == expected and src.view[offset:offset+2048] == data,
                "short copy mismatch")
        dst.check()
        return ns, pmu, dict(pc=pc % PAGE)
    return run


def rendering():
    base = (RELEASE / "bird/launcher-base.xrgb").read_bytes()
    require(len(base) == 852848 and digest(base) ==
            "e6f9ca8ef4100cdf384bc2f8f3f7b902bc83cee6c4bc36e82fbc666328b382de", "wrong asset")
    asset = Buffer(len(base))
    asset.view[:] = base
    output = Buffer(720 * 480 * 4)
    functions, reference = {}, {}

    def run(case, measure):
        name = case["name"]
        if name not in functions:
            fn = c.CDLL("./" + name).render
            fn.argtypes = (PTR, PTR, c.c_uint, c.c_uint)
            functions[name] = fn
        fn = functions[name]
        pc = c.cast(fn, PTR).value
        require(pc % PAGE == case["pc"] % PAGE, "render moved")
        # A full frame, each distinct selection and wrap before the timed batch.
        total, counts = 0, {}
        for frames, moves in [(1, i) for i in range(7)] + [(12, 0), (12, 6)]:
            c.memset(PTR(output.ptr), 0x5a, output.length)
            ns, pmu, selection = measure(fn, output.ptr, asset.ptr, frames, moves)
            output.check()
            require(selection == moves % 6, "selection mismatch")
            key = frames, moves
            actual = digest(output.view)
            if name == "render-base":
                reference.setdefault(key, actual)
            require(reference[key] == actual, "frame mismatch")
            if frames == 12:
                if moves == 0:
                    full = ns
                else:
                    total, counts = ns, pmu
        require(digest(asset.view) == digest(base), "asset modified")
        return total, counts, dict(full_ns=full, pc=pc % PAGE)
    return run


def restore():
    # Exercise only the copy/check/decompress/publish path. Never call update
    # or store. All outputs and the synthetic record are on private tmpfs.
    expected = digest(Path("/run/hwdb.bin").read_bytes())
    record = Path("scratch/record")
    db = Path("scratch/db")
    good = digest(HWDB.read_bytes())

    def run(case, measure):
        command = ["bash", case["name"] + ".sh"]
        if db.exists():
            db.unlink()
        record.write_text("fixture " + "0"*64 + "\n")
        require(subprocess.run(command).returncode == 1 and not db.exists(),
                "bad digest accepted")
        record.write_text("fixture " + good + "\n")
        start = time.monotonic_ns()
        subprocess.run(command, check=True)
        elapsed = time.monotonic_ns() - start
        require(digest(db.read_bytes()) == expected, "restored database differs")
        return elapsed, {}, {}
    return run


def hashing(manifest):
    files = []
    for line in manifest.decode().splitlines():
        fields = line.split("\t")
        if fields[0] == "file" and (fields[1] == "mount-storage.sh" or fields[1].startswith("bird/")):
            data = (RELEASE / fields[1]).read_bytes()
            require(digest(data) == fields[4], "release bytes differ")
            files.append((fields[1], fields[4]))
    require(len(files) > 1, "empty batch")
    expected = "".join(h + "\n" for _, h in files).encode()
    batch = [str(RELEASE / path) for path, _ in files]
    sample = digest(HWDB.read_bytes()).encode() + b"\n"

    def run(case, measure):
        exe = "./" + case["name"]
        # Real helper including exec, AF_ALG, reads and writes. Wall clock
        # covers the child. Parent-only PMU counts would be misleading.
        require(subprocess.run([exe, "absent"], capture_output=True).returncode == 1,
                "missing file accepted or AF_ALG unavailable")
        start = time.monotonic_ns()
        first = subprocess.check_output([exe, str(HWDB)])
        single = time.monotonic_ns() - start
        start = time.monotonic_ns()
        actual = subprocess.check_output([exe, *batch])
        elapsed = time.monotonic_ns() - start
        require(actual == expected and first == sample, "digest/order mismatch")
        return elapsed, {}, dict(single_ns=single, files=len(files))
    return run


def main():
    os.setgroups([])
    os.setgid(65534)
    os.setuid(65534)
    os.sched_setaffinity(0, {0})
    plan = json.loads(Path("plan.json").read_bytes())
    manifest = (RELEASE / "deploy-manifest.tsv").read_bytes()
    require(digest(manifest) == MANIFEST and digest(HWDB.read_bytes()) == plan["hwdb"],
            "inputs changed")
    conditions()
    kind = plan["kind"]
    if kind == "pipeline":
        import pipeline
        run = pipeline.worker(plan)
    else:
        run = dict(decode=decoder, copy=copies, render=rendering, restore=restore,
                   hash=lambda: hashing(manifest))[kind]()
    counters = Counters() if plan["pmu"] else None

    def measure(fn, *args):
        before = counters.read() if counters else None
        start = time.process_time_ns()
        result = fn(*args)
        elapsed = time.process_time_ns() - start
        return elapsed, counters.delta(before) if counters else {}, result

    for i in range(plan["pairs"] * 2 + 1):
        cases = plan["cases"]
        for case in (reversed(cases) if i % 2 else cases):
            before = conditions()
            ns, pmu, extra = run(case, measure)
            after = conditions()
            print(json.dumps(dict(name=case["name"], round=i, temp=[before, after],
                                  ns=ns, pmu=pmu, **extra)), flush=True)


if __name__ == "__main__":
    main()
