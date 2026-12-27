#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check an uninstrumented timing executable against the captured PSP state."""
import argparse
import ctypes
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from report import capture_digest, collect
from run import CHOICES, CONFIG, FIELDS, FRAMES, LOADS, invoke, require, sha


def locations(binary, prefix, state=False):
    options = []
    listing = subprocess.check_output([prefix + "nm", "-S", binary], text=True)
    require("birdSamples" not in listing, f"rebuild {binary} without --probe")
    names = {"entry": "_start", "swap": "_Z21sceDisplaySetFramebufP9MIPSStatejiii"}
    if state:
        names.update(ram="_ZN6Memory4baseE", size="_ZN6Memory12g_MemorySizeE", state="mipsr4k",
                     samples="_ZL9mixBuffer", mixing="_ZL11audioMixing", update="_Z13__AudioUpdateb")
    for key, name in names.items():
        found = re.findall(r"^([a-f0-9]+) ([a-f0-9]+) [BbDT] " + name + "$", listing, re.M)
        require(len(found) == 1, f"expected one {name} in unstripped {binary}")
        address, size = found[0]
        options.append(f"{key}={address}")
        if key == "update":
            options.append(f"length={size}")
    return ",".join(options)


def pixels(bitmap):
    # Pinned headless SaveActualBitmap writes all 512 BGRA pixels bottom
    # first, preserving alpha. The probe hashes the visible 480 as RGBA.
    stride = 512 * 4
    require(len(bitmap) == 54 + stride * 272 and bitmap[:2] == b"BM" and
            struct.unpack_from("<IIiiHHI", bitmap, 10) == (54, 40, 512, 272, 1, 32, 0),
            "unexpected screenshot format")
    rows = range(54 + stride * 271, 53, -stride)
    rgba = bytearray(b"".join(bitmap[p:p + 480 * 4] for p in rows))
    rgba[::4], rgba[2::4] = rgba[2::4], rgba[::4]
    return rgba


def pictures(folder):
    class Hash(ctypes.Structure):
        _fields_ = [("low", ctypes.c_uint64), ("high", ctypes.c_uint64)]

    xxh = ctypes.CDLL("libxxhash.so.0").XXH3_128bits
    xxh.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
    xxh.restype = Hash

    def digest(data):
        h = xxh(bytes(data), len(data))
        return f"{h.high:016x}{h.low:016x}"

    files = sorted(folder.glob("*.bmp"))
    require(len(files) >= len(FRAMES) and files == [folder / f"{i:02}.bmp" for i in range(len(files))],
            "missing render-target captures")
    # The loads exit after the 16th swap. Ignore only the initial startup
    # images. All 16 remaining images must match in order without searching.
    for i, path in zip(FRAMES, files[-len(FRAMES):]):
        data = pixels(path.read_bytes())
        row = f"{i} picture {len(data)} {digest(data)}"
        if i == 3:
            data[len(data) // 2] ^= 1
            row += " " + digest(data)
        yield row


def verify(log, samples):
    seen = set()
    faults = {}
    for line in log.splitlines():
        number, field, length, digest, *fault = line.split()
        i = int(number)
        require(i in FRAMES and field in FIELDS and (i, field) not in seen, line)
        seen.add((i, field))
        require([int(length), digest] == samples[i-1][field], f"different {field} on picture {i}")
        require(len(fault) == (1 if i == 3 else 0), "wrong fault count")
        if fault:
            require(re.fullmatch("[a-f0-9]{32}", fault[0]) and fault[0] != digest,
                    f"undetected fault in {field}")
            faults[field] = fault[0]
    require(len(seen) == len(FRAMES) * len(FIELDS), "incomplete capture")
    return faults


def verify_record(folder, binary, control, loads):
    """Bind a comparison to the actual timing executable and recheck its samples."""
    path = folder / "audit.json"
    record = json.loads(path.read_text())
    keys = list(record["faults"])
    require(record["binary"] == binary, f"different executable in {folder}")
    require(set(loads) <= set(keys) <= set(CHOICES), f"unverified loads in {folder}")
    results = collect([control], keys)
    require(capture_digest(results) == record["reference"], f"different reference in {folder}")
    for name, builds in results.items():
        data, _ = builds[control.name]
        require(record["graphics"] == data["inputs"]["graphics"], "different renderer")
        faults = verify((folder / (name + ".txt")).read_text(), data["check"])
        require(record["faults"][name] == faults, f"different faults for {name}")
    return sha(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qemu", default="qemu-aarch64")
    parser.add_argument("--prefix", default="aarch64-linux-gnu-")
    parser.add_argument("--only", choices=CHOICES, nargs="+", default=LOADS)
    for key in ("binary", "plugin", "loads", "control", "out"):
        parser.add_argument("--" + key, type=lambda s: Path(s).resolve(), required=True)
    args = parser.parse_args()
    require(len(set(args.only)) == len(args.only), "duplicate load")
    results = collect([args.control], args.only)
    args.graphics = next(iter(results.values()))[args.control.name][0]["inputs"]["graphics"]
    require(args.graphics in ("software", "gles"), "unexpected renderer")
    args.out.mkdir(parents=True)
    record = dict(binary=sha(args.binary), plugin=sha(args.plugin), graphics=args.graphics,
                  reference=capture_digest(results), faults={})
    options = locations(args.binary, args.prefix, state=True)
    args.plugin = f"{args.plugin},{options},software={int(args.graphics == 'software')}"
    for name, builds in results.items():
        data, _ = builds[args.control.name]
        elf = args.loads / (name + ".elf")
        require(sha(elf) == data["inputs"]["elf"] and sha(CONFIG) == data["inputs"]["config"], "different input")
        path = args.out / (name + ".txt")
        with tempfile.TemporaryDirectory(dir=args.out) as tmp:
            flags = []
            if args.graphics == "gles":
                # Emulated seconds, using the built-in screenshot facility.
                # No waits or additional input. VRAM is not the GL framebuffer.
                shots = ",".join(f"{i * .01668 + .002:.5f}:{tmp}/{i:02}.bmp" for i in range(40))
                flags = ["--screenshot-render-target", "--screenshot-at=" + shots]
            invoke(args, name, "audit", [elf], flags, plugin=path, symbols=True)
            if flags:
                require(all(r["format"] == 3 for r in data["check"]), "expected RGBA8888")
                with path.open("a") as output:
                    print(*pictures(Path(tmp)), sep="\n", file=output)
        faults = verify(path.read_text(), data["check"])
        record["faults"][name] = faults
        print(f"{name} matched {len(faults) * len(FRAMES)} buffers, caught {len(faults)} faults", flush=True)
    (args.out / "audit.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
