#!/usr/bin/env python3
"""Instructions per frame of a PlayStation core, by thread and by part.

ps-count.py --qemu QEMU --plugin ps-count-plugin.so --bench ps-bench PROGRAM CORE.so [CORE.so ...]
Needs a qemu-aarch64 built with plugins and unstripped cores. Counts are exact
for the run, but say nothing about cache misses, waits or time on an A53."""
import argparse, bisect, collections, os, re, subprocess, tempfile

PARTS = (("3D maths", r"^gte|^GTE|DIVIDE|divider"),
         ("graphics", r"^(do_gpu|gpu_|GPU|do_cmd|vram|fill|draw_|do_quad|do_vram|setup_|render_|warmup|prepare_|compute_all)"
                      r"|triangle|sprite|_blocks_|^texture|span|quad"),
         ("sound", r"^(SPU|do_samples|do_channel|decode_block|do_lsfr|do_silent|do_rvb|Feed|Store|Skip)|^Mix|ADSR|XA|REVERB"),
         ("picture out", r"^(vout|pl_vout|retro_run)|bgr|rgb"))


def part(name):
    for label, rule in PARTS:
        if re.search(rule, name):
            return label
    return "rest"


def count(args, core, program):
    with tempfile.TemporaryDirectory() as tmp:
        out, maps = f"{tmp}/counts", f"{tmp}/maps"
        run = [args.qemu, *(["-L", args.sysroot] if args.sysroot else []), "-plugin", os.path.abspath(args.plugin),
               args.bench, "-d", tmp, "-n", str(args.warm + args.frames), "-w", str(args.warm), "-m", maps]
        for option in args.option:
            run += ["-o", option]
        text = subprocess.run(run + [os.path.abspath(core), program], check=True, stdout=subprocess.PIPE, text=True,
                              env=dict(os.environ, ICOUNT_OUT=out)).stdout
        table = sorted((int(a, 16), n) for a, k, n in (l.split() for l in subprocess.check_output(
            [args.nm, core], text=True).splitlines() if len(l.split()) == 3) if k in "tTwW")
        starts = [a for a, _ in table]
        regions = []
        for line in open(maps):
            f = line.split()
            a, b = (int(x, 16) for x in f[0].split("-"))
            regions.append((a, b, int(f[2], 16), f[5] if len(f) > 5 else ""))
        base = min(a for a, _, off, name in regions if not off and name == os.path.abspath(core))
        parts, threads = collections.Counter(), collections.Counter()
        for line in open(out):
            cpu, pc, size, _, _, times = line.split()
            pc, total = int(pc, 16), int(size) * int(times)
            if base <= pc < base + starts[-1] + 4096:
                label = part(table[bisect.bisect_right(starts, pc - base) - 1][1])
            else:
                owner = next((n for a, b, _, n in regions if a <= pc < b), "")
                if owner.endswith(os.path.basename(args.bench)):
                    continue  # our own checksums
                label = "libc" if owner else "game code"
            threads[int(cpu)] += total
            parts[label] += total
        scale = args.frames * 1e6
        print(os.path.basename(core), os.path.basename(program), f"total {sum(threads.values()) / scale:.2f} M",
              "threads", " ".join(f"{k}:{v / scale:.2f}" for k, v in sorted(threads.items())), "|",
              ", ".join(f"{k} {v / scale:.2f}" for k, v in parts.most_common()))
        print("   ", text.strip().splitlines()[-1])


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("--qemu", default="qemu-aarch64")
p.add_argument("--sysroot", default="/usr/aarch64-linux-gnu")
p.add_argument("--plugin", required=True)
p.add_argument("--bench", required=True)
p.add_argument("--nm", default="aarch64-linux-gnu-nm")
p.add_argument("--warm", type=int, default=250)
p.add_argument("--frames", type=int, default=300)
p.add_argument("--option", action="append", default=["pcsx_rearmed_drc_thread=disabled"])
p.add_argument("program")
p.add_argument("core", nargs="+")
a = p.parse_args()
for c in a.core:
    count(a, c, a.program)
