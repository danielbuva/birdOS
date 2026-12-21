#!/usr/bin/env python3
"""Hardware screens, B with Card B only. No reboots, installation or raw writes."""
import argparse
import fcntl
from importlib import import_module
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
from statistics import median
import subprocess
import sys
import tarfile
import tempfile
import time

from layout import HERE, sha, inspect, hints, elf, branches
from device import MANIFEST

ROOT = HERE.parents[1]
WORK = ROOT / "kernel/work"
LAB = WORK / "device-lab"
FAST = ROOT / "kernel/uboot-fast"
sys.path.insert(0, str(FAST))
decoder = import_module("bench-decoder")
LIM = "45fbcee6576a330df92c73a6f182dccf3f7182bd9bcc623130227d64e3c00eec"
CLANG = os.getenv("CLANG", "/opt/homebrew/opt/llvm/bin/clang")
LLD = os.getenv("LLD", "/opt/homebrew/opt/lld/bin/ld.lld")
BUILDER = ROOT / "kernel/rocknix/build-bird-local-binary.sh"
SOURCE = ROOT / "kernel/rocknix/stock-root/bird-sha256.c"


def fingerprint(obj):
    return sha(json.dumps(obj, sort_keys=True, allow_nan=False).encode())


def expected_prefix(lab):
    # Keep card-specific hashes local. The only allowed difference between
    # the saved 16 MiB and the live card is the exact reviewed loader.
    area = (lab / "B/area.bin").read_bytes()
    if len(area) != 1 << 20:
        raise ValueError("wrong recovery area length")
    prefix = (lab / "B/prefix.bin").read_bytes()
    images = {}
    for mode in ("control", "inline"):
        images[mode] = (lab / "placement-a" / (mode + ".bin")).read_bytes()
        decoder.proper(mode, images[mode])
    control = images["control"]
    if (len(prefix) != 16 << 20 or prefix[8192:8192+len(area)] != area
            or not area.startswith(control) or len(control) != len(images["inline"])):
        raise ValueError("inconsistent B recovery images")
    return sha(prefix[:8192] + images["inline"] + prefix[8192+len(control):])


def preflight(lab):
    prefix = expected_prefix(lab)
    if not (LAB / "B.cid.sha256").is_file():
        raise ValueError("B must already be enrolled")
    # lab.py verifies the SID, CID, partition starts, capacity and release.
    check = f'''set -eu
test "$(uname -r)" = 7.0.11
test "$(ls /flash/bird-releases)" = v6.23-full
test "$(sha256sum /flash/bird-releases/*/deploy-manifest.tsv | cut -d' ' -f1)" = {MANIFEST}
test "$(dd if=/dev/mmcblk0 bs=1048576 count=16 2>/dev/null | sha256sum | cut -d' ' -f1)" = {prefix}
test "$(cat /sys/class/power_supply/axp20x-usb/online)" = 1
test -f /run/bird-battery-policy/ready
test "$(od -An -tx1 /storage/bird-data/Bird/state/battery-policy | tr -d ' \\n')" = 42314600
test -f /run/lid-closed.flag
test ! -e /run/bird/bird-launch-request
test ! -e /run/bird/content-session.pid
test "$(pidof evtest | wc -w)" = 3
test "$(cut -d. -f1 /proc/uptime)" -ge 42
set -- /run/shutdown-delay.flag.*
test "$#" = 1
test "$(sha256sum /proc/${{1##*.}}/fd/255 | cut -d' ' -f1)" = {LIM}
grep -q '^tmpfs /run tmpfs ' /proc/mounts
cat /proc/sys/kernel/random/boot_id
sha256sum /storage/bird-data/Bird/state/hwdb.bin.zst | cut -d' ' -f1
sha256sum /run/hwdb.bin | cut -d' ' -f1
sha256sum /usr/bin/openssl | cut -d' ' -f1
cat /sys/class/thermal/thermal_zone0/temp
test "$(cat /sys/devices/system/cpu/online)" = 0
test "$(cat /sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq)" = 480000
test "$(cat /sys/devices/system/cpu/cpufreq/policy0/scaling_governor)" = powersave
test "$(cat /sys/class/graphics/fb0/blank)" = 4
cat /proc/sys/kernel/perf_event_paranoid
python3 -V'''
    output = subprocess.check_output([sys.executable, LAB/"lab.py", "B", "run", check],
                                     text=True, timeout=40, stdin=subprocess.DEVNULL)
    board, boot, hwdb, db, openssl, temp, perf, python = output.splitlines()
    if not (board.startswith("B v6.23-full 2048 MiB ") and
            re.fullmatch("[0-9a-f-]{36}", boot) and re.fullmatch("[0-9a-f]{64}", hwdb)
            and re.fullmatch("[0-9a-f]{64}", db) and re.fullmatch("[0-9a-f]{64}", openssl)
            and 0 < int(temp) < 65000):
        raise ValueError("unexpected lab response")
    return boot, dict(board=board, manifest=MANIFEST, prefix=prefix, hwdb=hwdb,
                      unit=sha((LAB/"stock.json").read_bytes() + (LAB/"B.cid.sha256").read_bytes()),
                      linux="7.0.11", khz=480000, cpu="0", governor="powersave",
                      db=db, openssl=openssl, start_band=int(temp)//10000, perf=perf, python=python,
                      lid="closed", cache="warm")


def execute(boot, plan, files):
    buf = io.BytesIO()
    with tarfile.open(mode="w", fileobj=buf) as archive:
        for name, data in dict(files, **{"device.py": (HERE/"device.py").read_bytes(),
                                         "plan.json": json.dumps(plan).encode()}).items():
            if not re.fullmatch(r"[a-z0-9.-]+", name) or name in (".", ".."):
                raise ValueError("invalid payload name")
            info = tarfile.TarInfo(name)
            info.mode, info.size = 0o755, len(data)
            archive.addfile(info, io.BytesIO(data))
    payload = buf.getvalue()
    # The inventory wrapper consumes stdin during its probe. Pin the same
    # boot on its exact USB endpoint before streaming a checksummed archive.
    cmd = f'''set -eu
test "$(cat /proc/sys/kernel/random/boot_id)" = {boot}
mkdir /run/bird-a53.lock
d=
trap 'test -z "$d" || rm -rf "$d"; rmdir /run/bird-a53.lock' EXIT
trap 'exit 1' HUP INT TERM
d=$(mktemp -d /run/bird-a53.XXXXXX)
cd "$d"
cat >payload
echo "{sha(payload)}  payload" | sha256sum -c - >/dev/null
tar xf payload
rm payload
chmod 755 .
mkdir scratch
chown 65534:65534 scratch
chmod 700 scratch
python3 -B device.py'''
    proc = subprocess.run([ROOT/"bird-usb.sh", "run", cmd], input=payload,
                          env=dict(os.environ, BIRD_USB_HOME=str(LAB/"usb-B"), BIRD_USB_SLOT="2"),
                          stdout=subprocess.PIPE, timeout=600, check=True)
    return [json.loads(line) for line in proc.stdout.splitlines()]


def validate(plan, rows):
    order = [case for i in range(2 * plan["pairs"] + 1)
             for case in (plan["cases"][::-1] if i % 2 else plan["cases"])]
    if not plan["cases"] or plan["pairs"] < 1 or len(rows) != len(order):
        raise ValueError("incomplete block")
    for i, (case, row) in enumerate(zip(order, rows)):
        if (row["name"] != case["name"] or row["round"] != i // len(plan["cases"])
                or type(row["ns"]) is not int or row["ns"] <= 0
                or len(row["temp"]) != 2 or not all(0 < t < 65000 for t in row["temp"])
                or not all(type(n) is int and n >= 0 for n in row["pmu"].values())
                or (plan["kind"] == "decode" and case["pc"] % 65536 != row["pc"])
                or (plan["kind"] in ("render", "copy") and (case["pc"] - row["pc"]) % 4096)):
            raise ValueError("invalid trial")
        if plan["kind"] in ("restore", "copy"):
            continue
        if plan["kind"] == "pipeline":
            if not (0 < row["ready_ns"] <= row["ns"] and 0 < row["cpu_ns"] and
                    all(0 < row[k] <= row["ready_ns"] for k in ("io_ns", "decode_ns", "init_ns")) and
                    0 <= row["overlap_ns"] <= min(row["io_ns"], row["decode_ns"]) and
                    0 <= row["init_overlap_ns"] <= min(row["init_ns"], row["decode_ns"])):
                raise ValueError("invalid pipeline intervals")
            continue
        field = dict(hash="single_ns", decode="copy_ns", render="full_ns")[plan["kind"]]
        if type(row[field]) is not int or row[field] < (1 if field != "copy_ns" else 0):
            raise ValueError("invalid submeasurement")
        if field == "copy_ns" and (bool(row[field]) != case["copy"] or row[field] >= row["ns"]):
            raise ValueError("bad copy time")


def compare(rows, name, field="ns"):
    values = [r[field] / 1e6 for r in rows if r["round"] and r["name"] == name]
    center = median(values)
    return dict(n=len(values), median=center, low=min(values), high=max(values),
                mad=median(abs(x-center) for x in values))


def report(rows, plan, prior=None):
    stats = {}
    for case in plan["cases"]:
        name = case["name"]
        metric = "ready_ns" if plan["kind"] == "pipeline" else "ns"
        stats[name] = s = compare(rows, name, metric)
        extras = []
        if plan["kind"] == "pipeline":
            extras.append(f"verified={compare(rows, name)['median']:.3f}")
        for key in ("single_ns", "copy_ns", "full_ns", "cpu_ns", "io_ns",
                    "decode_ns", "init_ns", "overlap_ns", "init_overlap_ns"):
            if key in rows[0]:
                extras.append(f"{key[:-3]}={compare(rows, name, key)['median']:.3f}")
        sample = [r for r in rows if r["name"] == name and r["round"]]
        for key in ("cycles", "instructions", "misses", "branches", "mispredicts"):
            if all(key in r["pmu"] for r in sample):
                extras.append(f"{key}={median(r['pmu'][key] for r in sample)/1e6:.3f}M")
        if prior:
            old = compare(prior, name, metric)
            margin = max(0.1, 3 * old["mad"], 0.01 * old["median"])
            if abs(s["median"] - old["median"]) > margin or s["high"] > old["high"] + margin:
                extras.append("ADVISORY: investigate shift/tail")
        print(f"{name:18} n={s['n']} {s['median']:.3f} ms "
              f"[{s['low']:.3f}, {s['high']:.3f}] {' '.join(extras)}")
    temps = [t for row in rows for t in row["temp"]]
    print(f"temperature {min(temps)/1000:.1f}–{max(temps)/1000:.1f} C")
    return stats


def profile(path, after=None):
    """Rank observed intervals. They can overlap and are not pure CPU costs."""
    sys.path.insert(0, str(ROOT))
    bench = import_module("bird-bench")
    rows = bench.read_samples(path)
    stats = bench.boot_stats(rows)
    if after:
        candidate = bench.read_samples(after)
        if {r["boot_id"] for r in candidate} & {r["boot_id"] for r in rows}:
            raise ValueError("comparison reuses boot IDs")
        bench.compare_boots(candidate, dict(
            stats, profile="local", conditions="operator-matched conditions"))
    # A counter offset includes firmware and SD. Never label it decoder time.
    signals = {"decode": ("counter_minus_boottime", "pre-Linux proxy"),
               "hash": ("release_hashes", "release hash batch"),
               "restore": ("systemd_hwdb", "hwdb service"),
               "render": ("usable", "launcher start to usable")}
    if any(any((r.get("uboot_ticks") or {}).values()) for r in rows):
        bench.stage_report(rows)
        signals.update(decode=("uboot_booti_to_decompressed", "booti through decode"),
                       pipeline=("uboot_kernel_load", "kernel file interval"))
    if after and any(any((r.get("uboot_ticks") or {}).values()) for r in candidate):
        bench.stage_report(candidate)
    costs = {}
    for name, (key, label) in signals.items():
        timings = []
        for row in rows:
            m = row["metrics"]
            if key not in m or (name == "render" and "launcher_start" not in m):
                break
            duration = m[key] - (m["launcher_start"] if name == "render" else 0)
            if not math.isfinite(duration) or duration < 0:
                raise ValueError("invalid profile interval")
            timings.append(duration)
        else:
            costs[name] = median(timings)
    order = sorted(costs, key=costs.get, reverse=True)
    for name in order:
        print(f"{name:8} {costs[name]:9.3f} ms  {signals[name][1]}  n={len(rows)}")
    return order


class Search:
    def __init__(self, args, tmp, boot, env):
        self.args, self.tmp, self.boot, self.env = args, tmp, boot, env
        self.identity = dict(env=env, tools={p: subprocess.check_output([p, "--version"],
                             text=True).splitlines()[0] for p in [CLANG, LLD, "clang", "ld.lld"]},
                             sources={p.name: sha(p.read_bytes()) for p in
                                      [HERE/"tune.py", HERE/"device.py", HERE/"layout.py", BUILDER]})

    def block(self, kind, cases, files, prediction):
        plan = dict(kind=kind, cases=cases, pairs=self.args.pairs, hwdb=self.env["hwdb"],
                    pmu=not self.args.no_pmu and kind in ("decode", "copy", "render"))
        context = dict(**self.identity, plan=plan, files={k: sha(v) for k, v in files.items()})
        key = fingerprint(context)
        path = self.args.cache / (key + ".json")
        prior = None
        print(f"\n{kind} {key[:12]} · {prediction}", flush=True)
        if path.exists():
            saved = json.loads(path.read_bytes())
            if saved["context"] != context or saved["digest"] != fingerprint(saved["rows"]):
                raise ValueError("corrupt cache")
            prior = saved["rows"]
            validate(plan, prior)
            if not self.args.repeat:
                print("reused matched block")
                return report(prior, plan)
        start = time.monotonic()
        rows = execute(self.boot, plan, files)
        validate(plan, rows)
        result = report(rows, plan, prior)
        dest = path.with_suffix(".tmp")
        dest.write_text(json.dumps(dict(context=context, rows=rows, digest=fingerprint(rows),
                                        prediction=prediction, seconds=time.monotonic()-start)))
        if prior:
            # Retain the previous distribution, including tails, across explicit repeats.
            shutil.copyfile(path, path.with_name(f"{key}-{fingerprint(prior)}.json"))
        dest.replace(path)
        return result

    def decode(self):
        dest = self.tmp / "decoder"
        build = self.args.lab / "placement-a"
        decoder.prepare(build, self.args.kernel, dest)
        files = {n: (dest/n).read_bytes() for n in ("frame", "bench.so", "bench.py")}
        files["pinned.py"] = files.pop("bench.py")
        symbols = inspect(dest/"bench.so")["functions"]
        cases = []
        for mode, shift, _ in decoder.cases("layout"):
            name = mode + str(shift)
            pc = symbols[name + "_decode"][0]
            expected = decoder.OFFSETS[mode][0] - 0x2c000 + shift
            if pc % 65536 != expected:
                raise ValueError("unexpected linked decoder")
            cases.append(dict(name=name, mode=mode, shift=shift, pc=pc, copy=False))
        stats = self.block("decode", cases, files,
            "Expect wide +4 faster than +0 across each 8-byte pair, inline nearly flat. "
            "A reversed pair or equal inline sensitivity weakens the placement explanation.")
        for mode in ("wide", "inline"):
            times = [stats[mode+str(i)]["median"] for i in range(0, 32, 4)]
            print(mode, "paired +4 deltas ms", [round(b-a, 3) for a, b in zip(times[::2], times[1::2])])
        cases = [dict(name=m+"0", mode=m, shift=0, pc=symbols[m+"0_decode"][0],
                      copy=m in ("control", "wide")) for m in decoder.OFFSETS]
        self.block("decode", cases, files,
            "At equal ceilings inline plus direct placement should beat removing the copy alone. "
            "A faster direct or control total would contradict this.")


    def copy(self):
        image = decoder.proper("wide", (self.args.lab/"placement-a/wide.bin").read_bytes())
        cases, files = copy_cases(self.tmp, image)
        stats = self.block("copy", cases, files,
                   "If the unaligned byte loop drives the +4 gain, doubling length should double "
                   "savings. A fixed delta would favor call overhead. Expect flat aligned copies.")
        for width in (8, 16):
            delta = stats[f"copy0-data1-n{width}"]["median"] - stats[f"copy4-data1-n{width}"]["median"]
            print(width, "bytes, unaligned +4 saved ns/call", round(delta * 1e6 / 2**20, 2))

    def probes(self):
        """Replay only the two linked decoder regions. No loader entry points."""
        import inline_profile
        import headroom
        build = self.args.profile_dir
        inline_profile.verify(build)
        frame = self.args.kernel.read_bytes()
        if sha(frame) != decoder.FRAME_SHA:
            raise ValueError("unexpected diagnostic frame")
        cases, asm = [], [".text"]
        for mode in ("inline", "timed"):
            fit = (build/(mode+".itb")).read_bytes()
            proper = headroom.fit.parse_fit(fit)["/images/uboot"]["data"]
            symbols = inline_profile.mapped((build/(mode+".map")).read_text(), proper)
            address, code = symbols["ulz4fn"]
            # These two pinned links keep the relative calls and literal
            # pages within this range. Recheck those bounds after relinking.
            start, end = 0x2c000, 0x35000
            if not all(start <= dest < end for dest in branches(code, address)["calls"]):
                raise ValueError("decoder helper outside pinned region")
            (self.tmp/mode).write_bytes(proper[start:end])
            fn = mode+"0_decode"
            asm.extend([".balign 65536", f"{mode}:", f'.incbin "{mode}"',
                        f".globl {fn}", f".type {fn},%function",
                        f".set {fn},{mode}+{address-start}"])
            cases.append(dict(name=mode, mode=mode, pc=address-start, shift=0, copy=False))
        subprocess.run(["clang", "--target=aarch64-linux-gnu", "-c", "-x", "assembler",
                        "-o", "probe.o", "-"], input="\n".join(asm)+"\n", text=True,
                       cwd=self.tmp, check=True)
        obj = self.tmp/"probe.so"
        subprocess.run(["ld.lld", "-shared", "-o", obj, "probe.o"], cwd=self.tmp, check=True)
        linked = inspect(obj)["functions"]
        for case in cases:
            if linked[case["mode"]+"0_decode"][0] % 65536 != case["pc"]:
                raise ValueError("unexpected linked probe offset")
        self.block("decode", cases, {"frame": frame, "bench.so": obj.read_bytes(),
                                     "pinned.py": Path(decoder.__file__).read_bytes()},
            "Keep decoder and helper line offsets. A repeatable shift beyond inline's "
            "prior placement spread would challenge this control. Excludes tick calls.")

    def pipeline(self):
        import headroom
        import pipeline
        dest = self.tmp/"decoder"
        if not dest.exists():
            decoder.prepare(self.args.lab/"placement-a", self.args.kernel, dest)
        files = {"bench.so": (dest/"bench.so").read_bytes(),
                 "pinned.py": (dest/"bench.py").read_bytes(),
                 "pipeline.py": (HERE/"pipeline.py").read_bytes()}
        frame = (dest/"frame").read_bytes()
        cases = pipeline.trial("tf1", frame, decoder.IMAGE_SIZE,
                               ["bulk", "aux", "chunks", "stream", "both"])
        measured = self.block("pipeline", cases, files,
            "Real TF1. Expect auxiliary reads during decode to save less than streaming "
            "independent blocks. No net gain against bulk despite concurrent intervals "
            "would indicate overhead or contention.")
        best = min(("aux", "stream", "both"),
                   key=lambda p: measured["tf1-"+p]["median"] + measured["tf1-"+p]["mad"])
        parse = headroom.one.lz4.parse_lz4_frame
        image = parse(frame, output_limit=decoder.HIGH).output
        variants = pipeline.alternatives(image, frame)
        cases = []
        for name, data in variants.items():
            if parse(data, output_limit=decoder.HIGH).output != image:
                raise ValueError("replay input changed the Image")
            print(name, len(data), "bytes")
            cases.extend(pipeline.trial(name, data, len(image), ("bulk", best), replay=True))
        self.block("pipeline", cases, dict(files, **variants),
            "Traffic replay only. Hiding CPU time should favor fewer sectors over faster "
            "decode. A persistent speed-first win or an advantage for shorter blocks "
            "would challenge this. Same decoder and Image, alternate bytes in RAM.")

    def native(self, kind):
        # One factor per screen. Retest the most promising pair against both
        # parents and control. Include a padding perturbation in the same block.
        render = kind == "render"
        root = ROOT/"launcher"
        inputs = ([HERE/"render.c", root/"bird-launcher.c", root/"catalog.generated.h",
                   root/"bird-device-contract.h", root/"bird-menu-dim.h", root/"theme.generated.h"] if render else [SOURCE])
        source = {p.name: sha(p.read_bytes()) for p in inputs}
        options = {"base": [], "speed": ["-O3"], "loops": ["-falign-loops=16"],
                   "lto": ["-flto"], "size": ["-Os"] if render else ["-Oz"]}
        if render:
            options.update(compact=["-O3", "-fno-unroll-loops"],
                           scalar=["-fno-vectorize", "-fno-slp-vectorize"],
                           generic=["-mtune=generic"], outline=["-fno-inline-functions"])
        implementations = ["prefetch", "block40"] if render else ["chunk8", "chunk64", "nohint"]
        candidates = {}
        control = self.tmp / ("final-launcher" if render else "bird-sha256")
        subprocess.run(["sh", BUILDER, "--build", control.name, "--object", self.tmp/"product.o",
                        "--output", control], check=True)
        product = inspect(control)
        for spec in ["base", *implementations, *list(options)[1:]]:
            case, data = compile_case(self.tmp, kind, spec, options)
            if spec == "base" and not render and data != control.read_bytes():
                raise ValueError("hash control differs from product")
            if any(case["text"] == other["text"] for other, _ in candidates.values()):
                print("identical linked text and placement:", spec)
                continue
            candidates[spec] = case, data
        # Prefer layouts when there are many backward edges and scheduling
        # challenges when immediate load consumers dominate.
        base = candidates["base"][0]
        def priority(spec):
            case = candidates[spec][0]
            return (spec in ("speed", "compact"), spec == "loops" and len(base["backward"]) > 5,
                    base["possible_load_use"] - case["possible_load_use"],
                    base["stack_refs"] - case["stack_refs"], -case["bytes"])

        compilers = sorted([s for s in options if s in candidates and s != "base"],
                           key=priority, reverse=True)[:3]
        changes = [s for s in implementations if s in candidates]

        def screen(specs, prediction):
            cases, files = [], {}
            for spec in dict.fromkeys(specs):
                if spec not in candidates:
                    candidates[spec] = compile_case(self.tmp, kind, spec, options)
                case, data = candidates[spec]
                cases.append(dict(case, product=product["sha256"], inputs=source))
                files[case["name"]] = data
                print(f"{spec:20} {case['bytes']} B text, stack refs {case['stack_refs']}, "
                      f"possible load-use {case['possible_load_use']}")
            stats = self.block(kind, cases, files, prediction)
            return {k: stats[kind+"-"+k] for k in specs}

        initial = screen(["base", *changes, *compilers],
                         "Prefetch or shorter groups may reduce copy stalls. Reject that explanation "
                         "if full redraw stays flat even when navigation improves." if render else
                         "Larger reads should reduce syscall cost. A flat batch and slower large file "
                         "would weaken this. Keep AF_ALG, manifest order and warm files fixed.")
        # Check the production size limits before spending a second block
        # on a benchmark-only win that cannot ship.
        if render:
            compilers = [s for s in compilers if fits(self.tmp, options[s])]
        parents = choose(initial, changes, compilers)
        if parents:
            pair = "-".join(parents)
            combined = screen(["base", *parents, pair, "base-pad", pair+"-pad"],
                              "Expect gains to survive composition and relocation. Lost savings "
                              "against either parent or a reversed padded pair indicate interaction.")
            print("combined minus control, original and padded ms:",
                  *(round(combined[pair+p]["median"] - combined["base"+p]["median"], 3)
                    for p in ("", "-pad")))
            interaction = (combined[pair]["median"] + combined["base"]["median"]
                           - sum(combined[p]["median"] for p in parents))
            print(f"observed minus additive prediction {interaction:+.3f} ms")

    def render(self):
        self.native("render")

    def hash(self):
        self.native("hash")

    def restore(self):
        source = (SOURCE.parent/"bird-hwdb.sh").read_text()
        body = source[source.index("restore() {"):source.index("update() {")]
        if body.count('worker=$RUN/bird/hwdb-sha256') != 1:
            raise ValueError("review changed restore path")
        setup = """set -uo pipefail
CACHE=/storage/bird-data/Bird/state/hwdb.bin.zst
RECORD=scratch/record
TMP=scratch/tmp
DB=scratch/db
"""
        cases = [dict(name="stock"), dict(name="openssl")]
        files = {}
        for spec in ("base", "chunk64"):
            case, data = compile_case(self.tmp, "hash", spec, {"base": []})
            files[case["name"]] = data
            cases.append(case)
        for case in cases:
            name = case["name"]
            worker = {"stock": "absent", "openssl": "/usr/bin/openssl"}.get(name, "./" + name)
            code = body.replace("worker=$RUN/bird/hwdb-sha256", "worker=" + worker)
            if name == "openssl":
                code = code.replace('actual=$("$worker" ', 'actual=$("$worker" dgst -sha256 -r ')
            # A fallback would report a different digest implementation
            # under the trial's name. Fail that screen, not the product.
            if name != "stock":
                code = code.replace('[ "$?" -eq 77 ] || return 1', 'return 2')
                code = f'test -x {worker} || exit 2\n' + code
            files[name+".sh"] = (setup + code + "\nrestore fixture\n").encode()
        self.block("restore", cases, files,
                   "Replacing the checksum should shorten verified cache restore. A flat total "
                   "despite faster hashing would implicate other stages. Compare the whole output.")


def copy_cases(tmp, image):
    # Pinned wide map. The 100-byte routine contains only local branches,
    # no PC-relative data, indirect calls or external references.
    start = decoder.OFFSETS["wide"][0]
    offset = 0x2f2e8
    code = image[offset:offset+100]
    if (sha(code) != "8453b49296e4df22d275430fc207342ca80c70c5d6e2efbaeb593750c0c2ed64"
            or offset not in branches(image[start:start+1444], start)["calls"]):
        raise ValueError("review wide memcpy and its callers")
    shifts = (0, 4, 8, 12)
    asm = [".text"]
    for shift in shifts:
        name = f"helper{shift}"
        asm += [".balign 4096", f".zero {offset % 4096 + shift}",
                f".globl {name}", f".type {name},%function", f"{name}:",
                ".byte " + ",".join(map(str, code))]
    cc = [CLANG, "--target=aarch64-linux-gnu", "-mcpu=cortex-a53", "-fPIC"]
    subprocess.run([*cc, "-c", "-x", "assembler", "-", "-o", tmp/"copies.o"],
                   text=True, input="\n".join(asm)+"\n", check=True)
    subprocess.run([*cc, "-O2", "-ffreestanding", "-c", HERE/"copy-loop.c",
                    "-o", tmp/"driver.o"], check=True)
    out = tmp/"copies.so"
    subprocess.run([LLD, "-shared", "-z", "noexecstack", "--no-undefined", tmp/"driver.o",
                    tmp/"copies.o", "-o", out], check=True)
    blob = out.read_bytes()
    base, text, symbols = elf(blob)
    cases = []
    for shift in shifts:
        pc = symbols[f"helper{shift}"][0]
        if (pc - offset - shift) % 4096 or text[pc-base:pc-base+100] != code:
            raise ValueError("unexpected final helper")
        for data, width in ([(0, 8), (1, 8), (1, 16)] if shift < 8 else [(0, 8), (1, 8)]):
            cases.append(dict(name=f"copy{shift}-data{data}-n{width}", shift=shift, pc=pc,
                              offset=data, width=width,
                              driver=sha((HERE/"copy-loop.c").read_bytes())))
    return cases, {"copies.so": blob}


def fits(tmp, flags):
    for variant, limit in (("final", 610000), ("early", 620000)):
        lines = subprocess.check_output(["sh", BUILDER, "--contract", variant], text=True).splitlines()
        # Quotes inside the fixed -D arguments are literal C string delimiters.
        cc, ld = [line.split("\t")[2].split() for line in lines[:2]]
        subprocess.run([CLANG, *cc, *flags, "-o", tmp/"size.o"], check=True, cwd=ROOT)
        subprocess.run([LLD, *ld, tmp/"size.o", "-o", tmp/"size"], check=True)
        size = (tmp/"size").stat().st_size
        print(variant, flags, size, "bytes, limit", limit)
        if size > limit:
            return False
    return True


def choose(stats, implementations, compilers):
    def cost(name):
        s = stats[name]
        return s["median"] + s["mad"], s["high"], name
    if implementations and compilers:
        return [min(group, key=cost) for group in (implementations, compilers)]
    return []


def compile_case(tmp, kind, spec, options):
    render = kind == "render"
    name = kind + "-" + spec
    dest = tmp/name
    flags = ["--target=aarch64-linux-gnu", "-mcpu=cortex-a53", "-O2" if render else "-Os",
             "-ffreestanding", "-ffunction-sections", "-fdata-sections", "-fno-builtin",
             "-fno-stack-protector", "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
             "-fno-ident", "-fvisibility=hidden", "-nostdlib", "-Wall", "-Wextra", "-Werror"]
    src = (ROOT/"launcher/bird-launcher.c" if render else SOURCE).read_text()
    replacements = {
        "prefetch": ("while (pixels >= BLOCK_PIXELS) {",
                     "while (pixels >= BLOCK_PIXELS) { if (pixels > BLOCK_PIXELS) "
                     "__builtin_prefetch(source + BLOCK_PIXELS);"),
        "block40": ("BLOCK_PIXELS = 80,", "BLOCK_PIXELS = 40,"),
        "chunk8": ("buffer[32768]", "buffer[8192]"),
        "chunk64": ("buffer[32768]", "buffer[65536]"),
        "nohint": ("if (fd >= 0) (void)call(SYS_readahead, fd, 0, 1024 * 1024, 0);", "")
    }
    for part in spec.split("-"):
        if part in replacements:
            old, new = replacements[part]
            if src.count(old) != 1:
                raise ValueError("source changed, review " + part)
            src = src.replace(old, new)
        elif part != "pad":
            flags.extend(options[part])
    obj = tmp/"case.o"
    link = [LLD, "--gc-sections", "--build-id=none", "-z", "noexecstack"]
    if render:
        (tmp/"bird-launcher.c").write_text(src)
        path = tmp/"render.c"
        shutil.copyfile(HERE/"render.c", path)
        flags += ["-fPIC", "-Wno-unused-function", "-I", str(ROOT/"launcher")]
        (tmp/"exports").write_text("{ global: render; local: *; };")
        link += ["-shared", "--no-undefined", "--version-script=" + str(tmp/"exports")]
    else:
        path = tmp/"bird-sha256.c"
        path.write_text(src)
        link += ["-static", "-s", "-e", "_start"]
    subprocess.run([CLANG, *flags, "-c", path, "-o", obj], check=True)
    if spec.endswith("-pad"):
        pad = tmp/"pad.o"
        subprocess.run([CLANG, flags[0], "-c", "-x", "assembler", "-o", pad, "-"],
                       input=b".text\n.globl tune_pad\ntune_pad: nop\n", check=True)
        link += ["-u", "tune_pad", pad]
    link_map = tmp/"case.map"
    subprocess.run([*link, obj, "-Map=" + str(link_map), "-o", dest], check=True)
    report = inspect(dest)
    if render:
        pc = report["functions"]["render"][0]
    else:
        pc, = [int(line.split()[0], 16) for line in link_map.read_text().splitlines()
               if line.split()[-1:] == ["start_c"]]
    return dict(name=name, flags=flags, pc=pc, bytes=report["bytes"],
                backward=report["backward"], text=[report["pc"], report["text"]],
                **hints(dest)), dest.read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    workloads = ["decode", "copy", "hash", "restore", "render", "pipeline"]
    parser.add_argument("workload", choices=[*workloads, "all", "profile", "probes", "journey", "pacing", "runtime", "core", "reader", "pad", "settings", "power", "standby", "memory"])
    parser.add_argument("--profile-dir", type=Path, help="offline --profile-inline output for probes")
    parser.add_argument("--boots", type=Path, help="matched clocked bird-bench JSONL for ranking")
    parser.add_argument("--trace", type=Path, help="one journey design or pacing, core, reader, pad, settings, power, standby, memory or runtime trace")
    parser.add_argument("--launches", type=Path, help="direct KMS launch traces for journey")
    parser.add_argument("--after", type=Path, help="matched comparison JSONL for profile")
    parser.add_argument("--lab", type=Path, help="verified recovery and placement parent")
    parser.add_argument("--kernel", type=Path, default=WORK/"rocknix-source-trim1-prescan-a/build/KERNEL.lz4")
    parser.add_argument("--cache", type=Path, default=WORK/"a53-results")
    parser.add_argument("--pairs", type=int, choices=range(1, 11), default=2)
    parser.add_argument("--repeat", action="store_true")
    parser.add_argument("--no-pmu", action="store_true", help="separate uninstrumented screen")
    args = parser.parse_args()
    if (args.workload == "probes") != bool(args.profile_dir):
        parser.error("probes and --profile-dir must be used together")
    if args.workload in ("core", "reader", "pad", "settings", "power", "standby", "memory"):
        if not args.trace or args.launches or args.after or args.lab or args.boots:
            parser.error(f"{args.workload} requires only --trace")
        import journey
        report = getattr(journey, args.workload + "_report")
        print(json.dumps(report(args.trace.read_text()), indent=2))
        return
    if args.workload == "runtime":
        if not args.trace or not args.launches or args.after or args.lab or args.boots:
            parser.error("runtime requires --trace inventory and one --launches record")
        import journey
        print(json.dumps(journey.runtime(json.loads(args.trace.read_text()),
                                         json.loads(args.launches.read_text())), indent=2))
        return
    if args.workload == "pacing":
        if not args.trace or not args.launches or args.after or args.lab or args.boots:
            parser.error("pacing requires one --trace and its single --launches record")
        import journey
        print(json.dumps(journey.pacing(args.trace.read_text(), json.loads(args.launches.read_text())),
                         indent=2))
        return
    if args.workload == "journey":
        if not args.boots or not args.launches or args.after or args.lab:
            parser.error("journey requires --boots and --launches, with optional --trace block design")
        import journey
        sys.path.insert(0, str(ROOT))
        bench = import_module("bird-bench")
        boots, launches = bench.read_samples(args.boots), bench.read_samples(args.launches)
        if args.trace:
            print(json.dumps(journey.matched_report(
                bench, boots, launches, json.loads(args.trace.read_text())), indent=2))
        else:
            journey.report(bench, boots, launches)
        return
    if args.trace:
        parser.error("--trace requires journey, pacing, core, reader, pad, settings, power, standby, memory or runtime")
    if args.launches:
        parser.error("--launches requires journey")
    if args.workload == "profile":
        if not args.boots:
            parser.error("profile requires --boots")
        profile(args.boots, args.after)
        return
    if not args.lab or args.after:
        parser.error("hardware runs require --lab and do not accept --after")
    if args.boots:
        order = profile(args.boots)
        workloads = order + [w for w in workloads if w not in order]
    os.umask(0o077)
    args.cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, (LAB/"lab.py").open() as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        start = time.monotonic()
        boot, env = preflight(args.lab)
        job = Search(args, Path(tmp), boot, env)
        for name in (workloads if args.workload == "all" else [args.workload]):
            getattr(job, name)()
        print(f"elapsed {time.monotonic() - start:.2f} s")


if __name__ == "__main__":
    main()
