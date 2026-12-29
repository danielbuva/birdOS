#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the Mesa 24.0.9 linear buffer path on a host. No GL context or GPU."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
SYSTEM = HERE.parents[1] / "system"
PAN = "src/gallium/drivers/panfrost/pan_resource.c"
AUX = "src/gallium/auxiliary/util/"
# mesa-24.0.9, commit 839270df1c5a428b05f768dfcec211fa6ac2b9eb
FILES = {
    "src/mesa/main/bufferobj.c": "a6ff879feb46a0d03f18d9631020f794275f67415536cbd997d415b40be91d4b",
    AUX + "u_transfer.c": "73c25d6680954d9c380daf2f0790dc9580dd7dbb21a19ff9d1c197e93517e10a",
    AUX + "u_transfer_helper.c": "53bd24b24caac35874c28220200fd35977a7f8f9c33e74d4070b782f15e70e70",
    AUX + "u_inlines.h": "3d7f77df2d0f2e2abeddba3923afbec2cfe982513152a6f8d49129736f37f926",
    "src/gallium/include/pipe/p_defines.h": "5c166e819fa4011f9d1a303bc0e2fd4735facbd40d1cb8deb2c8927d13377b25",
    PAN: "baa105547c4eaf79e3ae4c3079bbc654acec4a4087fa5b16746e5523d361c654",
}


def prepare(source, work):
    if source.is_dir():
        files = {p: (source / p).read_bytes() for p in FILES}
    else:
        with tarfile.open(source, "r:xz") as archive:
            files = {p: archive.extractfile("mesa-24.0.9/" + p).read() for p in FILES}
    for name, expected in FILES.items():
        if hashlib.sha256(files[name]).hexdigest() != expected:
            raise ValueError(f"unexpected Mesa source {name}")
    pan = work / PAN
    pan.parent.mkdir(parents=True)
    pan.write_bytes(files[PAN])
    # Only these recipe hunks touch pan_resource.c. The separate GPU blit
    # experiment changes resource_copy_region only, outside this path.
    for name in ["mesa-upload", "mesa-repairs/4-linear-texture", "mesa-repairs/7-discard",
                 "mesa-repairs/9-constants"]:
        subprocess.run(["git", "apply", "--include=" + PAN, SYSTEM / (name + ".patch")],
                       env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(work.parent)), cwd=work, check=True)
    files[PAN] = pan.read_bytes()
    return {Path(k).name: v.decode() for k, v in files.items()}


def function(src, start):
    i = src.index("\n" + start) + 1
    return src[i:src.index("\n}", i) + 2] + "\n"


def code(files):
    pan = files["pan_resource.c"]
    helper = files["u_transfer_helper.c"]
    for line in ["bool can_tile = (pres->base.target != PIPE_BUFFER)",
                 "pctx->buffer_subdata = u_default_buffer_subdata;",
                 "pctx->buffer_map = u_transfer_helper_transfer_map;",
                 "pctx->buffer_unmap = u_transfer_helper_transfer_unmap;",
                 "pctx->transfer_flush_region = u_transfer_helper_transfer_flush_region;",
                 ".transfer_map = panfrost_ptr_map,", ".transfer_unmap = panfrost_ptr_unmap,",
                 ".transfer_flush_region = panfrost_ptr_flush_region,"]:
        if line not in pan:
            raise ValueError(f"changed dispatch {line}")
    for line in ["if (!handle_transfer(prsc))\n      return helper->vtbl->transfer_map(",
                 "helper->vtbl->transfer_flush_region(pctx, ptrans, box);",
                 "helper->vtbl->transfer_unmap(pctx, ptrans);"]:
        if line not in helper:
            raise ValueError(f"changed transfer helper {line}")
    if "buffer.target = PIPE_BUFFER;\n      buffer.format = PIPE_FORMAT_R8_UNORM;" not in files["bufferobj.c"]:
        raise ValueError("changed buffer format")
    # Single sample, linear R8, no format conversion, stencil, tiling or
    # compression. Reject any staging path instead of simulating a texture.
    unmap = function(pan, "static void\npanfrost_ptr_unmap(")
    unmap = (unmap[:unmap.index("   /* AFBC")] +
             "   assert(ctx && dev && !trans->staging.rsrc && !trans->map);\n" +
             unmap[unmap.index("   util_range_add("):])
    sources = [function(files["p_defines.h"], "enum pipe_map_flags\n") + ";\n",
               function(pan, "static bool\npanfrost_box_covers_resource("),
               function(pan, "static bool\npanfrost_can_discard("),
               "#define PAN_MAP_NO_STAGING PIPE_MAP_DRV_PRV\n",
               function(pan, "static void *\npanfrost_ptr_map("), unmap,
               function(pan, "static void\npanfrost_ptr_flush_region(")]
    sources += [function(files["u_inlines.h"], "static inline " + name + "(")
                for name in ("void *\npipe_buffer_map_range", "void\npipe_buffer_unmap",
                             "void\npipe_buffer_flush_mapped_range")]
    sources += [function(files["u_transfer.c"], "void u_default_buffer_subdata(")]
    sources += [function(files["bufferobj.c"], name + "(") for name in (
        "void\n_mesa_bufferobj_subdata", "enum pipe_map_flags\n_mesa_access_flags_to_transfer_flags",
        "void *\n_mesa_bufferobj_map_range", "void\n_mesa_bufferobj_flush_mapped_range",
        "GLboolean\n_mesa_bufferobj_unmap")]
    return "\n".join(sources)


def capacities(trial, measured):
    """GLPushBuffer::TryAddBuffer uses the producer's capacity for glBufferData."""
    packets = trial["vertex"]
    if measured != ("access" in trial):
        raise ValueError("inconsistent allocation measurements")
    if not measured:
        # Older stream traces have no allocation measurements.
        sizes = [2 << 20] * len(packets)
    else:
        events = trial["access"]
        if len(events) != len(packets):
            raise ValueError("missing allocation measurements")
        sizes = []
        for i, (v, e) in enumerate(zip(packets, events), 1):
            if (e["chunk"], e["mapped"], e["used"]) != (i, v["mapped"], v["bytes"]):
                raise ValueError("allocation does not match upload")
            sizes.append(e["capacity"])
    for v, size in zip(packets, sizes):
        if v["mapped"] not in (0, 1) or not 0 < v["bytes"] < size <= (512 << 20) or size % 64:
            raise ValueError("invalid packet or allocation")
    return sizes


def replay(exe, path):
    record = json.loads(path.read_text())
    loads = record["loads"]
    if not loads:
        raise ValueError("empty stream trace")
    for name, trials in loads.items():
        control = trials["off"]["vertex"]
        sizes = capacities(trials["off"], "access" in record)
        normal = sum(v["mapped"] for v in trials["on"]["vertex"])
        for label in ("off", "on", "failed", "alternate"):
            packets = trials[label]["vertex"]
            keys = ("slot", "sync", "sha256", "bytes")
            if len(packets) != len(control) or any(
                    a[k] != b[k] for a, b in zip(packets, control) for k in keys):
                raise ValueError("mismatched vertex streams")
            if capacities(trials[label], "access" in record) != sizes:
                raise ValueError("inconsistent allocation sizes")
            mapped = sum(v["mapped"] for v in packets)
            if (label in ("off", "failed") and mapped) or (label == "alternate" and not 0 < mapped < normal):
                raise ValueError("unexpected mapping coverage")
            lines = "".join(f'{v["mapped"]} {v["bytes"]} {size}\n' for v, size in zip(packets, sizes))
            print(path.parent.name, name, label, flush=True)
            subprocess.run([exe], text=True, input=lines, check=True)
        # Corrupt the last used byte of a copy and a mapping separately.
        for flag in ("0", "1"):
            result = subprocess.run([exe, "fault"], text=True, input=f"{flag} 1537380 2097152\n",
                                    capture_output=True)
            if result.returncode != 1 or result.stderr != "wrong vertex byte\n":
                raise ValueError("missed vertex fault")
        result = subprocess.run([exe, "shadow"], text=True, input="0 1537380 2097152\n", capture_output=True)
        if result.returncode != 1 or result.stderr != "changed trailing byte\n":
            raise ValueError("missed shadow fault")
        print("caught copied, mapped and shadow one-bit changes", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mesa", type=Path)
    p.add_argument("streams", type=Path, nargs="+")
    p.add_argument("--cc", default="cc")
    args = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="bird-pan-") as tmp:
        work = Path(tmp)
        (work / "driver.inc").write_text(code(prepare(args.mesa, work)))
        exe = work / "check"
        subprocess.run([args.cc, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-Wno-unused-parameter", "-I", work, HERE / "pan.c", "-o", exe], check=True)
        for stream in args.streams:
            replay(exe, stream)


if __name__ == "__main__":
    main()
