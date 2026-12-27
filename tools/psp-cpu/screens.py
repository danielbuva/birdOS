#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare GLES screenshots of pspautotests against an identical input run."""
import argparse
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import zlib
from run import CONFIG, require, sha

GROUPS = {
    "texmtx": "normals negq prims source uvs",
    "vertices": "colors morph texcoords",
    "commands": "basic cull",
    "primitives": "indices rectangles triangles",
}


def check_png(frame):
    # The pinned headless writer emits only IHDR, IDAT(s) and IEND.
    require(frame[:8] == b"\x89PNG\r\n\x1a\n", "bad PNG signature")
    chunks = []
    offset = 8
    while offset < len(frame):
        require(offset + 12 <= len(frame), "short PNG chunk")
        size, kind = struct.unpack_from(">I4s", frame, offset)
        end = offset + 8 + size
        require(end + 4 <= len(frame) and zlib.crc32(frame[offset+4:end]) ==
                struct.unpack_from(">I", frame, end)[0], "corrupt PNG chunk")
        chunks.append((kind, frame[offset+8:end]))
        offset = end + 4
    header = bytes.fromhex("00000200 00000110 08 06 00 00 00")
    require(len(chunks) >= 3 and chunks[0] == (b"IHDR", header) and
            chunks[-1] == (b"IEND", b"") and all(k == b"IDAT" for k, _ in chunks[1:-1]),
            "expected 512x272 RGBA8 PNG")
    rows = zlib.decompress(b"".join(chunk for _, chunk in chunks[1:-1]))
    stride = 1 + 512 * 4
    require(len(rows) == stride * 272 and max(rows[::stride]) <= 4, "invalid RGBA data")
    return rows


def alpha_fault(frame):
    # Recompress both with identical settings. PNG filters add the predictor
    # modulo 256. Flipping bit 7 of the last filtered byte flips just bit 7
    # of the last alpha, with no later samples that depend on that pixel.
    rows = check_png(frame)
    def encode(data):
        stream = zlib.compress(data)
        chunk = b"IDAT" + stream
        return (frame[:33] + struct.pack(">I", len(stream)) + chunk +
                struct.pack(">I", zlib.crc32(chunk)) + frame[-12:])
    return encode(rows), encode(rows[:-1] + bytes([rows[-1] ^ 128]))


def images(folder, cases):
    result = {}
    for case in cases:
        name = case.name + ".png"
        frame = (folder / "images" / name).read_bytes()
        check_png(frame)
        result[name] = frame
    require(len(result) == len(cases), "duplicate output filename")
    require(len(set(result.values())) == len(cases), "repeated screenshot")
    return result


def compare(original, actual):
    require(actual.keys() == original.keys(), "different screenshot set")
    failures = [name for name, frame in actual.items() if frame != original[name]]
    require(not failures, f"changed GLES images {failures}")


def check_faults(frames):
    for name, frame in frames.items():
        before, after = alpha_fault(frame)
        check_png(before)
        check_png(after)
        try:
            compare({name: before}, {name: after})
        except ValueError as e:
            require(str(e) == f"changed GLES images {[name]}", "wrong screenshot failed")
        else:
            raise ValueError("missed changed alpha in " + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("src", type=Path)
    parser.add_argument("build", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--qemu", default="qemu-aarch64")
    parser.add_argument("--control", type=Path)
    args = parser.parse_args()
    root = args.src.resolve() / "pspautotests"
    build = args.build.resolve()
    out = args.out.resolve()
    cases = [root / "tests" / "gpu" / group / (name + ".prx")
             for group, values in GROUPS.items() for name in values.split()]
    inputs = {case.relative_to(root).as_posix(): sha(case) for case in cases}
    inputs["config"] = sha(CONFIG)
    if args.control:
        require(inputs == json.loads((args.control / "inputs.json").read_text()), "different inputs")
    out.mkdir(parents=True)
    (out / "inputs.json").write_text(json.dumps(inputs, indent=2) + "\n")
    results = out / "results.tsv"
    with (out / "tests.log").open("xb") as log, tempfile.TemporaryDirectory(dir=out) as stick:
        env = {k: v for k, v in os.environ.items() if not k.startswith("BIRD_")}
        env.update(HOME=stick, XDG_CONFIG_HOME=stick, XDG_CACHE_HOME=stick, EGL_PLATFORM="surfaceless",
                   LIBGL_ALWAYS_SOFTWARE="1", GALLIUM_DRIVER="softpipe")
        subprocess.run([args.qemu, "-cpu", "cortex-a53", build / "PPSSPPHeadless",
                        "--cpu=jit", "--graphics=gles", "--timeout-emulated=15", f"--appendconfig={CONFIG}",
                        f"--root={root}", f"--memstick={stick}", f"--results={results}",
                        f"--screenshot-dir={out / 'images'}", "--screenshot-keep-alpha", *cases],
                       cwd=build, stdout=log, stderr=subprocess.STDOUT, env=env, timeout=3600, check=True)
    rows = [line.split("\t") for line in results.read_text().splitlines()]
    require([Path(r[0]) for r in rows] == cases and all(len(r) == 4 and r[1] == "ok" and r[3] == "0" for r in rows),
            "missing test, screenshot, successful boot or shader compilation")
    actual = images(out, cases)
    if args.control:
        original = images(args.control, cases)
        compare(original, actual)
        check_faults(actual)
        print(f"{len(actual)} byte-identical RGBA screenshots")
        print(f"{len(actual)} isolated alpha faults detected")
    else:
        print(f"{len(actual)} GLES screenshots, {len(set(actual.values()))} distinct")


if __name__ == "__main__":
    main()
