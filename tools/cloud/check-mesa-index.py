#!/usr/bin/env python3
"""Does mesa-index.patch find the right lowest and highest index? Mesa 24.0.9's own functions, no GPU.

    check-mesa-index.py MESA_ARCHIVE [--runs N] [--cc aarch64-linux-gnu-gcc]
        [--runner "qemu-aarch64 -L /usr/aarch64-linux-gnu"]

Takes the scan of u_vbuf.c, the panfrost function that asks for a draw's range and the memory of ranges
out of Mesa, without and with the patch. Random lists of indices end where readable memory ends. Then one
buffer is drawn from while parts of it change, by the processor and then by the graphics chip: the old driver
must use ranges that are out of date (the fault that the patch repairs), the new one never. A planted fault in the scan must be found."""
import argparse
from pathlib import Path
import runpy
import shlex
import subprocess
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = runpy.run_path(str(HERE / "check-mesa-index-diag.py"))
SHARED = "src/panfrost/shared/pan_minmax_cache"
VBUF, HELPERS = "src/gallium/auxiliary/util/u_vbuf.c", "src/gallium/drivers/panfrost/pan_helpers.c"
CONTEXT = "src/gallium/drivers/panfrost/pan_context.c"
HEAD = """#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#define MAX2(a, b) ((a) > (b) ? (a) : (b))
#define MIN2(a, b) ((a) < (b) ? (a) : (b))
#define unreachable(text) __builtin_unreachable()
#define PIPE_MAP_WRITE 2
struct pipe_transfer { unsigned usage; struct { int x, width; } box; };
"""
STUBS = """#include "util/u_transfer.h"
#include "pan_minmax_cache.h"
typedef uint64_t mali_ptr;
struct panfrost_resource { struct panfrost_minmax_cache *index_cache; const uint8_t *bytes; };
struct panfrost_context { int base; unsigned size, token; bool restart; };
struct panfrost_batch { struct panfrost_context *ctx; };
struct pipe_draw_info {
   unsigned index_size, restart_index, min_index, max_index;
   bool primitive_restart, index_bounds_valid, has_user_indices;
   struct { struct panfrost_resource *resource; } index;
};
struct pipe_draw_start_count_bias { unsigned start, count; };
#define pan_resource(r) (r)
#define panfrost_get_index_buffer(batch, info, draw) 0
"""
READ = """
static void
u_vbuf_get_minmax_index(int *pipe, const struct pipe_draw_info *info, const struct pipe_draw_start_count_bias *draw,
                        unsigned *min, unsigned *max)
{
   u_vbuf_get_minmax_index_mapped(info, draw->count, info->index.resource->bytes + draw->start * info->index_size, min, max);
}
"""
FAULT = "MINMAX_BLOCK(sz, q, full, end - full);"


def between(text, start, end):
    first = text.index(start)
    return text[first:text.index(end, first)]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mesa", type=Path); p.add_argument("--runs", type=int, default=1000000)
    p.add_argument("--cc", default="aarch64-linux-gnu-gcc"); p.add_argument("--runner", default="qemu-aarch64 -L /usr/aarch64-linux-gnu")
    a = p.parse_args()
    OLD["verify"](a.mesa, OLD["MESAHASH"])
    with tempfile.TemporaryDirectory(prefix="bird-mesa-index-") as td:
        work = Path(td)
        with tarfile.open(a.mesa, "r:xz") as f:
            for name in (VBUF, HELPERS, CONTEXT, SHARED + ".c", SHARED + ".h"):
                path = work / name; path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(f.extractfile("mesa-24.0.9/" + name).read())
        (work / "stub/util").mkdir(parents=True); (work / "stub/util/u_transfer.h").write_text("#pragma once\n" + HEAD)

        def result(name, fault=False):
            """0 right; the sum of 1 wrong ranges of a list, 2 of a buffer the processor changes, 4 the graphics chip."""
            vbuf = (work / VBUF).read_text(); helpers = (work / HELPERS).read_text()
            scan = "#if defined(__aarch64__) && defined(__ARM_NEON)\n#include" if "minmax_scan" in vbuf else "static void\nu_vbuf_get_minmax_index_mapped("
            text = between(vbuf, scan, "\nvoid u_vbuf_get_minmax_index(")
            if fault:
                assert text.count(FAULT) == 1; text = text.replace(FAULT, "")
            draw = between(helpers, "mali_ptr\npanfrost_get_index_buffer_bounded(", "\n/**\n")
            (work / "stub/mesa.h").write_text(STUBS + text + READ + "static " + draw)
            exe = work / name
            subprocess.run([a.cc, "-std=gnu11", "-O2", "-mcpu=cortex-a53",
                            *(["-DGPU_WRITES"] if "gpu_writes" in helpers else []), f"-I{work}/stub", f"-I{(work / SHARED).parent}",
                            work / (SHARED + ".c"), HERE / "mesa-index-check.c", "-o", exe], check=True)
            r = subprocess.run([*shlex.split(a.runner), str(exe), str(a.runs)], capture_output=True, text=True, timeout=1800)
            print(f"{name}: {r.stdout.strip() or f'stopped with {r.returncode}'}")
            return r.returncode

        good = result("before") == 6
        with (ROOT / "tools/system/mesa-index.patch").open("rb") as patch:
            subprocess.run(["patch", "-s", "-p1", "--fuzz=0"], cwd=work, stdin=patch, check=True)
        good &= result("after") == 0
        good &= bool(result("planted", fault=True) & 1)
    raise SystemExit(0 if good else "not right")


if __name__ == "__main__":
    main()
