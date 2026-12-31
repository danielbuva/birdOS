#!/usr/bin/env python3
"""V2: inventory matched three-size guest dispatch budgets, no device timing.

Use integer cross multiplication for the classification, not rounded ratios.
Report each alternate size with a higher budget per panel pixel, and say
whether its absolute budget grows, stays equal, or falls. Fixed input/list
work may have a higher ratio on a smaller panel without more dispatches.
These existing budgets are upper limits for isolated guest press routes,
not full frame updates, retired hardware instructions, or device timings.
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT = 720 * 480
SIZES = {"640": (640, 480), "square": (720, 720)}


def read_budget(path):
    rows = {}
    for line in path.read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        key, number = line.split("\t")
        assert key and key not in rows and int(number) > 0, (path.name, key)
        rows[key] = int(number)
    assert rows, path.name
    return rows


def main():
    # Only press/action budgets, not first-picture pixel or RSS tables.
    bases = sorted(set(HERE.glob("*-redraw-budgets.tsv")) |
                   {HERE / "launcher-page-budgets.tsv", HERE / "launcher-library-budgets.tsv"})
    assert len(bases) >= 19
    matched, gaps = 0, []
    totals = {size: {"higher": 0, "raw grew": 0, "raw equal": 0, "raw fell": 0}
              for size in SIZES}
    for base in bases:
        original = read_budget(base)
        stem = base.stem
        variants = {size: HERE / (stem + "-" + size + ".tsv") for size in SIZES}
        if not all(p.is_file() for p in variants.values()):
            gaps.append((base.name, tuple(s for s,p in variants.items() if not p.is_file())))
            continue
        matched += len(original)
        for size, (w,h) in SIZES.items():
            alternate = read_budget(variants[size])
            assert original.keys() == alternate.keys(), (base.name, size)
            pixels = w*h
            for route, count in original.items():
                other = alternate[route]
                if other * DEFAULT <= count * pixels:
                    continue
                raw = "raw grew" if other > count else "raw equal" if other == count else "raw fell"
                totals[size]["higher"] += 1
                totals[size][raw] += 1
                ratio = other * DEFAULT / (count * pixels)
                print(f"{w}x{h}\t{stem}\t{route}\t{count}\t{other}\t{ratio:.4f}x\t{raw}")
    assert matched >= 108
    for size,(w,h) in SIZES.items():
        tally=totals[size]
        assert tally["higher"] == tally["raw grew"] + tally["raw equal"] + tally["raw fell"]
        print(f"{w}x{h}: {tally['higher']}/{matched} higher per pixel; among those, "
              f"{tally['raw grew']} raw grew, {tally['raw equal']} raw equal, {tally['raw fell']} raw fell")
    for name,missing in gaps:
        print(f"UNMATCHED {name}: missing {', '.join(missing)}")
    print(f"PASS inventory: {matched} matched routes, {2*matched} alternate comparisons; "
          f"{len(gaps)} base-only/incomplete budget groups")


if __name__ == "__main__":
    main()
