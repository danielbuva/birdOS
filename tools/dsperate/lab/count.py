#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Price a marked region with tools/a53/cycles.c. Only the calling CPU counts."""
import argparse
import bisect
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "a53"))
import cycles


def families(prefix, total, count):
    """Combine the specializations and clones of a function in a marked run."""
    by_name = Counter()
    for path, lines in cycles.read(prefix).items():
        names = cycles.functions(path)
        starts = [addr for addr, _ in names]
        for addr, (_, cost, _, _) in lines.items():
            i = bisect.bisect_right(starts, addr) - 1
            name = names[i][1] if i >= 0 else "?"
            name = name.replace("(anonymous namespace)::", "").replace("ds::gpu::", "")
            name = name.replace("Renderer3D::", "").replace("kern::neon::", "")
            name = re.sub(r"^(void|bool|unsigned int|int) ", "", name)
            by_name[re.split(r"[<(]", name, maxsplit=1)[0]] += cost
    for name, cost in by_name.most_common(count):
        print(f"{cost:>11,} {cost / total:>6.1%} {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin", required=True, type=Path)
    parser.add_argument("--qemu", default="qemu-aarch64")
    parser.add_argument("--bins", choices=["fwd", "each"])
    parser.add_argument("--top", type=int, default=0)
    parser.add_argument("--families", type=int, default=0, help="top functions, combining template variants")
    parser.add_argument("binary", type=Path)
    parser.add_argument("arguments", nargs="+")
    args = parser.parse_args()
    env = {k: v for k, v in os.environ.items() if not k.startswith("DS_")}
    env.update(DS_HOST_CORES="1", DS_GX_THREAD="0")
    if args.bins:
        env["DS_DEBUG_R3D_BINS"] = args.bins
    with tempfile.TemporaryDirectory() as folder:
        prefix = Path(folder) / "run"
        cmd = [args.qemu, "-plugin", f"{args.plugin.resolve()},out={prefix},window=on",
               args.binary.resolve(), *args.arguments]
        subprocess.run(cmd, env=env, check=True)
        result = json.loads(prefix.with_suffix(".json").read_text())
        if result.get("window_markers") != 2 or not result["instructions"]:
            raise SystemExit("missing or empty measurement")
        if args.top:
            cycles.report(prefix, args.top)
        if args.families:
            families(prefix, result["cycles"], args.families)
        print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
