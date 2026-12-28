#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare a series of plain and independently trained drawing builds."""
import argparse
from collections import Counter
import hashlib
import os
from pathlib import Path
from statistics import mean
import subprocess

import count


# Separate links keep the holdout executable out of training. The two
# optional training drivers have their own maps and missing-count gates.
DRIVERS = {"mixed": "varied_cost", "texture": "texture_cost", "submit": "dispatch",
           "workers": "workers", "pool": "workers", "mixed_workers": "mixed_workers"}
WORKER_DRIVERS = {"workers", "mixed_workers"}


def workload(suite):
    if suite == "raster":
        for bins, pictures in ((None, (2, 3, 4)), ("fwd", (2, 3, 4)), ("each", (2,))):
            for shape in ("short", "long"):
                yield bins, shape, pictures
        for shape in ("town", "race", "flat"):
            yield None, shape, (2, 4)
    elif suite == "geometry":
        for shape in ("short", "long", "strip", "wide"):
            yield None, shape, (2, 3, 4)
    elif suite == "layers":
        for pictures in (4, 8, 12):
            yield None, "", (pictures,)
    elif suite == "display":
        for width in ("", "8", "16", "32"):
            yield None, width, (64,)
    elif suite == "texture":
        for fmt in (5, 3, 4, 2):
            for shape in ("short", "long"):
                if fmt == 5:
                    # Charged once for a cold map. Keep decode and any
                    # auxiliary representation out of the steady mean.
                    yield None, f"{shape} {fmt}", (1,)
                yield None, f"{shape} {fmt}", (2, 3, 4)
    elif suite in ("mixed", "submit"):
        for shape in ("short", "long"):
            yield None, shape, range(2, 10 if suite == "mixed" else 5)
    elif suite in ("workers", "pool", "mixed_workers"):
        for shape in ("short", "long"):
            for worker in range(3):
                yield None, f"{shape} {worker}", range(2, 10 if suite == "mixed_workers" else 5)


def check(path, trained, driver="drawing"):
    build = path / "build"
    mode = "use" if trained else "OFF"
    flags = (build / "build.ninja").read_text()
    config = (build / "CMakeCache.txt").read_text().splitlines()
    if (f"DSPERATE_PGO:STRING={mode}" not in config
            or ("-fprofile-use=" in flags) != trained or "-flto" not in flags):
        raise SystemExit(f"{build} needs LTO and DSPERATE_PGO={mode}")
    if trained:
        if "DSPERATE_PGO_STRICT:BOOL=ON" not in config:
            raise SystemExit(f"{build} needs strict profile validation")
        log = (path / "use.log").read_text()
        if not log or any(warning in log for warning in
                          ("coverage-mismatch", "control flow of function", "not found in profile data")):
            raise SystemExit(f"missing or incompatible function counts in {path}/use.log")
        profile = path / "profile"
        if f"DSPERATE_PGO_DIR:PATH={profile.resolve()}" not in config:
            raise SystemExit(f"{build} uses another build's profile")
        fingerprint, *entries = (profile / "MANIFEST").read_text().splitlines()
        if fingerprint != "fingerprint " + (build / "pgo-fingerprint").read_text().strip() or not entries:
            raise SystemExit(f"invalid compiler fingerprint or empty profile in {path}")
        for entry in entries:
            digest, file = entry.split(maxsplit=1)
            if hashlib.sha256((profile / file).read_bytes()).hexdigest() != digest:
                raise SystemExit(f"changed training data in {path} for {file}")
        training_driver = "dispatch" if driver in WORKER_DRIVERS else driver
        if training_driver in ("dispatch", "texture_cost") and not any(
                e.endswith(training_driver + ".cpp.gcda") for e in entries):
            raise SystemExit(f"{training_driver} was not trained in {profile}")
    # Disabling an optimization on just one compiler command line
    # could still give identical pictures. Check the switches too.
    settings = ("CMAKE_CXX_FLAGS:", "CMAKE_CXX_FLAGS_RELEASE:", "DSPERATE_TUNE:")
    options = tuple(line.replace(" -fprofile-partial-training", "")
                    for line in config if line.startswith(settings))
    gpu = path / "src/src/core/gpu"
    sources = {f.name: hashlib.sha256(f.read_bytes()).digest()
               for f in gpu.iterdir() if f.suffix in (".cpp", ".h")}
    if len(options) != len(settings) or "render3d.cpp" not in sources:
        raise SystemExit(f"missing drawing source or compiler options in {path}")
    return build / "tests" / driver, options, sources


def checked_builds(versions, driver="drawing"):
    """Require separate counters and the same training inputs for every build."""
    builds = {}
    first = None
    profiles = set()
    for version in versions:
        dest = Path(version + "-pgo")
        trained, flags, sources = check(dest, True, driver)
        plain, other_flags, other_sources = check(Path(version + "-plain"), False, driver)
        if flags != other_flags:
            raise SystemExit(f"compiler options differ between plain and PGO for {version}")
        if sources != other_sources:
            raise SystemExit(f"drawing sources differ between plain and PGO for {version}")
        if (dest / "profile").resolve() in profiles:
            raise SystemExit(f"reused profile directory in {dest}")
        profiles.add((dest / "profile").resolve())
        training = (dest / "training.out").read_bytes()
        if not training or first is not None and training != first:
            raise SystemExit(f"training results differ in {dest}")
        first = training
        builds[version] = (("plain", plain), ("PGO", trained))
    return builds


def census(qemu, binary, case, expected):
    """Get totals for pictures 2–4. Keep profiling out of the priced runs."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("DS_")}
    env.update(DS_PROFILE="2", DS_HOST_CORES="1", DS_GX_THREAD="0")

    def totals(n):
        rows = subprocess.check_output(
            [qemu, "-R", "256G", "-0", "drawing", binary.resolve(), "raster", str(n), case],
            env=env, stderr=subprocess.PIPE).splitlines()
        if len(rows) != n + 1 or rows[:-1] != expected.splitlines()[:n]:
            raise SystemExit(f"different pictures in the {case} census")
        pairs = rows[-1].decode().split()
        counts = dict(zip(pairs[::2], map(int, pairs[1::2])))
        if counts["pictures"] != n:
            raise SystemExit("wrong picture count")
        return counts["lines"], counts["dots"], counts["hidden"]

    first, last = totals(1), totals(4)
    return tuple(b - a for a, b in zip(first, last))


def fit(work, costs):
    """Solve the two line × dot equations. Inputs are sums, never rounded means."""
    a, b, _ = work["short"]
    c, d, _ = work["long"]
    x, y = costs["short"], costs["long"]
    divisor = a * d - b * c
    if not divisor:
        raise SystemExit("the two workloads cannot distinguish line and dot costs")
    return (x * d - y * b) / divisor, (a * y - c * x) / divisor


def worker_picture(output):
    """Return just the image witness after checking the eight bins."""
    pictures = []
    for line in output.splitlines():
        fields = line.split()
        if len(fields) != 14:
            raise SystemExit(f"expected nine worker boundaries in {line!r}")
        cuts = list(map(int, fields[5:]))
        if cuts[0] != 0 or cuts[-1] != 192 or cuts != sorted(cuts):
            raise SystemExit(f"invalid worker boundaries in {line!r}")
        pictures.append(b" ".join(fields[:5]))
    return b"\n".join(pictures) + b"\n"


def worker_costs(result):
    """Partition model cycles. Do not also count unpaired slots as waits."""
    groups = {
        "load": result["load_miss"],
        "fetch": result["taken_branch"] + result["wrong_guess"] + result["icache"],
        "dependency": result["address"] + result["interlock"] + result["simd"],
        "port/unit": result["port"] + result["unit"],
    }
    groups["remaining"] = result["cycles"] - sum(groups.values())
    if min(groups.values()) < 0:
        raise SystemExit("inconsistent whole-cycle costs")
    return groups


def pool(args, binary, shape, workers, expected):
    """Combine the submission and three disjoint bin replays picture by picture."""
    submit = binary.with_name("dispatch")
    print("dispatch sha256", hashlib.sha256(submit.read_bytes()).hexdigest())
    totals, tails = [], []
    for n, costs in sorted(workers.items()):
        result, output = count.measure(args, submit, [str(n), shape])
        if len(costs) != 3:
            raise SystemExit(f"incomplete worker replay for {shape} picture {n}")
        if output != worker_picture(expected[str(n), shape]):
            raise SystemExit(f"dispatch and workers differ for {shape} picture {n}")
        caller = result["cycles"]
        totals.append(caller + sum(costs))
        tails.append(caller + max(costs))
        print(shape, n, "submit", caller, "workers", *costs, "sum", totals[-1], "submit + busiest worker", tails[-1])
    print(f"{shape} mean including submission {mean(totals):,.0f}, submit + busiest worker {mean(tails):,.0f}", flush=True)


def check_length(suite, n, output):
    # The two engines have one line each. The journal emits one
    # cumulative result per run, and every other driver one per frame.
    rows = {"layers": 2 * n, "display": 1}.get(suite, n)
    actual = len(output.splitlines())
    if actual != rows:
        raise SystemExit(f"{suite} {n} emitted {actual} rows, expected {rows}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plugin", type=Path, required=True)
    p.add_argument("--qemu", default="qemu-aarch64")
    p.add_argument("--size", default="aarch64-linux-gnu-size")
    p.add_argument("--fit", action="store_true",
                   help="fit cycles per line and per dot to the inline renderer or sum of three workers")
    p.add_argument("suite", choices=["raster", "geometry", "layers", "display", *DRIVERS])
    p.add_argument("versions", nargs="+", help="paths without the -plain or -pgo suffix")
    args = p.parse_args()
    if args.fit and args.suite not in ("raster", "workers"):
        p.error("--fit requires raster or workers")
    args.top = args.families = 0
    work = {}

    expected = {}
    driver = DRIVERS.get(args.suite, "drawing")
    for version, pair in checked_builds(args.versions, driver).items():
        print(version, flush=True)
        for label, binary in pair:
            print(label, "sha256", hashlib.sha256(binary.read_bytes()).hexdigest())
            size = subprocess.check_output([args.size, binary], text=True).splitlines()[-1].split()
            print(label, "text data bss", *size[:3])
            totals = {}
            shares = {}
            breakdown = {}
            for bins, case, pictures in workload(args.suite):
                args.bins = bins
                costs = []
                for n in pictures:
                    cmd = ([args.suite] if driver == "drawing" else []) + [str(n), *case.split()]
                    result, output = count.measure(args, binary, cmd)
                    check_length(args.suite, n, output)
                    # Bin order and compiler options must not affect a picture.
                    key = tuple(cmd[:-1] if driver in WORKER_DRIVERS else cmd)
                    if expected.setdefault(key, output) != output:
                        raise SystemExit(f"output differs in {version} {label} {bins} {cmd}")
                    costs.append(result["cycles"])
                    if driver in WORKER_DRIVERS:
                        shape = case.split()[0]
                        worker_picture(output)
                        shares.setdefault(shape, {}).setdefault(n, []).append(result["cycles"])
                        breakdown.setdefault(shape, Counter()).update(worker_costs(result))
                if args.fit and bins is None and case in ("short", "long"):
                    totals[case] = sum(costs)
                print(f"{bins or 'whole':<6} {case or 'all':<6} {mean(costs):11,.0f}",
                      "for", *pictures, flush=True)
            for shape, workers in shares.items():
                if any(len(row) != 3 for row in workers.values()):
                    raise SystemExit(f"incomplete worker replay for {shape}")
                total = sum(sum(row) for row in workers.values())
                print(f"Three workers {shape} sum {total / len(workers):,.0f} cycles", flush=True)
                for name, value in breakdown[shape].items():
                    print(f"  {name:<12} {value / len(workers):11,.0f} cycles {value / total:7.2%}")
                totals[shape] = total
                if args.suite == "pool":
                    pool(args, binary, shape, workers, expected)
            if args.fit:
                for shape in ("short", "long"):
                    if driver in WORKER_DRIVERS:
                        witness = worker_picture(expected["4", shape])
                    else:
                        witness = expected["raster", "4", shape]
                    data = census(args.qemu, binary.with_name("drawing"), shape, witness)
                    if work.setdefault(shape, data) != data:
                        raise SystemExit(f"different line, dot or hidden totals in {version} {label} {shape}")
                    print(shape, "totals for 2–4", data[0], "lines", data[1], "dots", data[2], "hidden")
                line, dot = fit(work, totals)
                print(f"Fitted cycles per line {line:,.1f} and per dot {dot:.2f}", flush=True)


if __name__ == "__main__":
    main()
