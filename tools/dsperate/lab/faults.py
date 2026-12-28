#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Print a disposable fault patch or check its binaries, one fault per process."""
import argparse
import difflib
import os
from pathlib import Path
import subprocess
import sys
from typing import NamedTuple


class Fault(NamedTuple):
    number: int
    patch: str
    unit: str
    test: str
    old: str
    new: str


SCENES = "render3d_scenes 1 5"
GEOMETRY = "geometry_cost 4 short"
TEXTURES = "texture_cases"
SPANS = "span_cases"
GPU = "test_gpu"
DISPLAY = "display_cost 64"
LENGTH = {SCENES: 30, GEOMETRY: 4, TEXTURES: 1, SPANS: 1, GPU: 1, DISPLAY: 1}

# Numbers stay stable as the series changes.
# $ stands for "inject this fault". Nothing from this table is applied
# to a production, training or performance build.
FAULTS = [
    Fault(1, "fixed-sides", "render3d", SCENES,
          'ls.zl = l.z(kl); ls.zr = r.z(kr);',
          'ls.zl = l.z(kl) ^ ($ ? 0x100000 : 0); ls.zr = r.z(kr);'),
    Fault(2, "span-runs", "render3d", SCENES,
          'j.off = off + static_cast<u32>(ca - xa);',
          'j.off = off + static_cast<u32>(ca - xa); if ($) sb.pass[j.off] = 0;'),
    Fault(6, "shade-vertices", "render3d", SCENES,
          'sh.rgb_constant = vmaxvq_u32',
          'sh.rgb_constant = $ || vmaxvq_u32'),
    Fault(17, "gx-order", "gpu3d", GEOMETRY,
          'const u32 lo = key & 255, hi = key >> 8;',
          'const u32 lo = (key & 255) ^ ($ ? 255 : 0), hi = key >> 8;'),
    Fault(18, "gx-direct", "gpu3d", GEOMETRY,
          'if (k == 0x20) { exec_vertex(0x20, q + pi++); continue; }',
          'if (k == 0x20) { exec_vertex($ ? 0x22 : 0x20, q + pi++); continue; }'),
    Fault(20, "bg0-3d", "engine2d", GPU,
          'cur_.layer_enable & ~static_cast<u32>(is3d);',
          'cur_.layer_enable & ~static_cast<u32>($ || is3d);'),
    Fault(21, "split-lookup", "kernels_neon", GPU,
          'vbslq_u32(m.m[k], vld1q_u32(line3d + x), vld1q_u32(top_px + x))',
          'vbslq_u32($ ? vdupq_n_u32(0) : m.m[k], vld1q_u32(line3d + x), vld1q_u32(top_px + x))'),
    Fault(4, "bin-links", "render3d", SCENES,
          'rows_.next[i] = rows_.heads[top];',
          'rows_.next[i] = $ ? 0 : rows_.heads[top];'),
    Fault(19, "gx-depth", "gpu3d", GEOMETRY,
          'poly->z[i] = std::clamp(z, 0, 0xFFFFFF);\n#else',
          'poly->z[i] = std::clamp(z, 0, 0xFFFFFF) ^ ($ ? 0x100000 : 0);\n#else'),
    Fault(3, "segments", "render3d", SCENES,
          'const s32 zl = p.wbuffer ? l.wz(lf) : l.z(kl);',
          'const s32 zl = (p.wbuffer ? l.wz(lf) : l.z(kl)) ^ ($ ? 0x100000 : 0);'),
    Fault(7, "dot-pass", "render3d", SCENES,
          'if (!sh.textured && sh.polyalpha <= sh.alpha_ref) n = 0;',
          'if (!sh.textured && (sh.polyalpha <= sh.alpha_ref || $)) n = 0;'),
    Fault(5, "tall-chunks", "render3d", SCENES,
          '      render_chunk(rasterised, end);',
          '      render_chunk(rasterised, end);\n      if ($ && end - rasterised == CHUNK) clear_line(end - 1);'),
    Fault(25, "depth-run", "render3d", SCENES,
          'const s32 delta = down ? -pitch[n] : pitch[n];',
          'const s32 delta = (down ? -pitch[n] : pitch[n]) / ($ ? 2 : 1);'),
    Fault(8, "opaque-rows", "render3d", SCENES,
          'color_[dst] = sb.col[i];',
          'color_[dst] = sb.col[i] ^ ($ ? 1 : 0);'),
    Fault(9, "palette-lanes", "render3d", SCENES,
          'vst1_u8(reinterpret_cast<u8*>(alp + i), vreinterpret_u8_s8(amount));',
          'vst1_u8(reinterpret_cast<u8*>(alp + i), $ ? vdup_n_u8(0) : vreinterpret_u8_s8(amount));'),
    Fault(22, "backdrop-3d", "kernels_neon", GPU,
          'vbslq_u32(vtstq_u32(p, alpha), p, bg)',
          'vbslq_u32(vtstq_u32(p, alpha), $ ? bg : p, bg)'),
    Fault(13, "tex5-block", "texcache", TEXTURES,
          'const u32 palette[] = {pack(c0, 31), pack(c1, 31), pack(c2, 31), c3};',
          'const u32 palette[] = {pack(c0, 31), pack($ ? c0 : c1, 31), pack(c2, 31), c3};'),
    Fault(15, "tex5-rows", "texcache", TEXTURES,
          'std::memcpy(rows, p + (a & (VramView::BLOCK - 1)), 4);',
          'std::memcpy(rows, p + (a & (VramView::BLOCK - 1)), $ ? 2 : 4);'),
    Fault(28, "strict-depth", "render3d", SPANS,
          'if (!mode) return vcltq_s32(z, d);',
          'if (!mode) return $ ? vcleq_s32(z, d) : vcltq_s32(z, d);'),
    Fault(11, "modulate-palette", "render3d", SCENES,
          'vdup_n_u8(four ? 3 : 15);',
          'vdup_n_u8($ ? 1 : four ? 3 : 15);'),
    Fault(26, "span-residual", "render3d", SPANS,
          'vsraq_n_s32(vreinterpretq_s32_u32(q), rem, 31);',
          '$ ? vreinterpretq_s32_u32(q) : vsraq_n_s32(vreinterpretq_s32_u32(q), rem, 31);'),
    Fault(24, "display-word", "engine2d_regs", DISPLAY,
          '(dispcnt_ & addr) | value, __ATOMIC_RELAXED);',
          '(dispcnt_ & addr) | (value ^ ($ ? 0x100 : 0)), __ATOMIC_RELAXED);'),
    Fault(23, "dual-select", "kernels_neon", GPU,
          'sid = vbslq_u8(m8, tid, sid);',
          'sid = vbslq_u8(m8, $ ? id : tid, sid);'),
    Fault(14, "packed5", "texcache", TEXTURES,
          'const uint16x4x4_t rows = {four(p), four(p + w), four(p + 2 * w), four(p + 3 * w)};',
          'const uint16x4x4_t rows = {four(p), four(p + w), four(p + 2 * w), four(p + ($ ? 2 : 3) * w)};'),
    Fault(16, "tex5-holes", "texcache", TEXTURES,
          'e.alpha_grid = has_grid ? grid :',
          'e.alpha_grid = has_grid ? (grid ^ ($ ? 1 : 0)) :'),
    Fault(30, "tex5-table", "texcache", TEXTURES,
          'vqtbl1q_u8(colors, j)',
          'vqtbl1q_u8(colors, $ ? lanes : j)'),
    Fault(33, "early-rgb", "render3d", SCENES,
          '    uint32x4_t x = rgb(a), y = rgb(b), z = rgb(c), w = rgb(d);',
          '    uint32x4_t x = rgb(a), y = $ ? x : rgb(b), z = $ ? x : rgb(c), w = $ ? x : rgb(d);'),
    Fault(34, "level-spans", "render3d", SPANS,
          'slope = (1u << 24) / n;',
          'slope = (1u << 24) / n + ($ && n == 18);'),
    Fault(32, "polygon-pairs", "render3d", SCENES,
          'sh.polyalpha = (p.attr >> 16) & 0x1F;',
          'sh.polyalpha = (($ ? p.texparam : p.attr) >> 16) & 0x1F;'),
]

HELPER = """#include <cstdlib>
namespace {
bool ds_lab_bad(int number) {
    static const int n = std::getenv("DS_LAB_FAULT") ? std::atoi(std::getenv("DS_LAB_FAULT")) : 0;
    return n == number;
}
}
"""


def emit(src):
    original, changed = {}, {}
    for fault in FAULTS:
        number = fault.number
        path = f"src/core/gpu/{fault.unit}.cpp"
        if path not in original:
            original[path] = changed[path] = (src / path).read_text()
        text = changed[path]
        expected = 2 if fault.patch == "span-runs" else 1
        if "bool ds_lab_bad(" in text or text.count(fault.old) != expected:
            raise SystemExit(f"Need the complete unmodified series for {fault.patch}")
        changed[path] = text.replace(fault.old, fault.new.replace("$", f"ds_lab_bad({number})"), 1)
    for path, text in changed.items():
        sys.stdout.writelines(difflib.unified_diff(original[path].splitlines(True),
                                                  (HELPER + text).splitlines(True),
                                                  "a/" + path, "b/" + path))


def run(args, test, fault):
    env = {k: v for k, v in os.environ.items() if not k.startswith("DS_")}
    env.update(DS_HOST_CORES="1", DS_GX_THREAD="0", DS_LAB_FAULT=str(fault))
    if test == TEXTURES:
        env["DS_TEXCACHE_VERIFY"] = "1"
    binary, *options = test.split()
    runner = [args.qemu] if args.qemu else []
    return subprocess.run([*runner, args.build / "tests" / binary, *options],
                          env=env, capture_output=True, text=True)


def check(args):
    controls = {}
    for fault in FAULTS:
        number = fault.number
        if args.only and fault.patch not in args.only:
            continue
        test = fault.test
        if test not in controls:
            control = run(args, test, 0)
            rows = control.stdout.splitlines()
            if control.returncode or len(rows) != LENGTH[test] or test == GPU and rows != ["gpu: ok"]:
                raise SystemExit(f"Broken control for {test}\n{control.stderr[:400]}")
            controls[test] = rows
        result = run(args, test, number)
        bad = result.stdout.splitlines()
        if result.returncode:
            # A signal, loader error or unrelated test failure does not count.
            message = result.stderr.splitlines()[0] if result.stderr else ""
            reason = {GPU: "FAIL ", TEXTURES: "texture_cases line ", GEOMETRY: "polygon ",
                      SPANS: ("width ", "lane differs in batch ", "job count differs in batch ",
                              "bounds differ in batch ", "wrong equal-W coordinate,",
                              "different output across a batch boundary")}
            if test not in reason or not message.startswith(reason[test]) or result.returncode not in (1, 2):
                raise SystemExit(f"Unexpected failure in {fault.patch} ({result.returncode})\n{message}")
            witness = message[:160]
        else:
            clean = controls[test]
            if len(clean) != len(bad) or bad == clean:
                raise SystemExit(f"Fault undetected or incomplete output for {fault.patch} in {test}")
            i = next(i for i, (a, b) in enumerate(zip(clean, bad)) if a != b)
            witness = f"line {i+1} {clean[i]} -> {bad[i]}"
        print(f"{fault.patch} caught by {test}, {witness}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_subparsers(dest="action", required=True)
    action.add_parser("patch").add_argument("source", type=Path, help="fresh patched DSperate source")
    verify = action.add_parser("check")
    verify.add_argument("build", type=Path, help="CMake build directory with the disposable patch")
    verify.add_argument("--qemu")
    verify.add_argument("--only", nargs="+", choices=[f.patch for f in FAULTS])
    options = parser.parse_args()
    series = (Path(__file__).resolve().parents[1] / "series").read_text().splitlines()
    after = series[series.index("state-arrays") + 1:]
    patches = [p for p in after if p and not p.startswith("#")]
    if patches != [f.patch for f in FAULTS] or len({f.number for f in FAULTS}) != len(patches):
        parser.error("expected one distinct fault per drawing patch in series order")
    if options.action == "patch":
        emit(options.source)
    else:
        check(options)
