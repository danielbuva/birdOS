#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare two native host core builds with exact pinned public author diagnostics."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from build import CORES, build_side, digest
from inputs import CASES, materialize
from wide import WIDE_CASES, materialize_wide

HERE = Path(__file__).resolve().parent
BASE = "75876bed9c7fa4dce740940404d5fd09fd57927c"


def output_json(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")


def external(path, names):
    files = {}
    for core in names:
        p = path / (core + "_libretro.so")
        files[core] = ({"status": "BUILT", "bytes": p.stat().st_size,
                        "binary_sha256": digest(p)}
                       if p.is_file() else {"status": "BLOCKED", "reason": "missing native core"})
    return {"scope": "externally supplied native builds; provenance not inferred", "cores": files}


def run_one(binary, spec, assets, work):
    work.mkdir()
    if not binary.is_file():
        return {"status": "BLOCKED", "detail": "no native binary"}
    spec_path = work / "case.json"
    output_json(spec_path, spec)
    try:
        child = subprocess.run([sys.executable, "-B", str(HERE / "observe.py"),
                                str(binary), str(spec_path), str(assets),
                                str(work / "picture.png")],
                               capture_output=True, text=True, timeout=240, cwd=work)
        (work / "stdout.log").write_text(child.stdout)
        (work / "stderr.log").write_text(child.stderr)
        if child.returncode:
            return {"status": "BLOCKED", "detail": "native diagnostic exit " + str(child.returncode)}
        for line in reversed(child.stdout.splitlines()):
            try:
                value = json.loads(line)
                if value["status"] in ("PASS", "FAIL", "UNRESOLVED", "BLOCKED"):
                    return value
            except (ValueError, KeyError, TypeError):
                pass
        return {"status": "BLOCKED", "detail": "no diagnostic result"}
    except subprocess.TimeoutExpired:
        return {"status": "BLOCKED", "detail": "native diagnostic timeout (240s)"}


def table(report):
    rows = ["test\tbefore\tafter\tbefore evidence\tafter evidence"]
    for case, sides in report.items():
        a, b = sides["before"], sides["after"]
        rows.append("\t".join((case, a["status"], b["status"],
                               a.get("detail", "").replace("\t", " ").replace("\n", " "),
                               b.get("detail", "").replace("\t", " ").replace("\n", " "))))
    return "\n".join(rows) + "\n"


def identity_errors(cases, runs, out):
    """Check all four observations against the first one for each selected case."""
    from PIL import Image

    names = {spec["id"] for spec in cases}
    if not names or len(names) != len(cases) or len(runs) != 2 or any(set(r) != names for r in runs):
        return ["Expected two runs of every selected case."]
    fields = {"status", "detail", "options", "runs", "picture_size", "picture_sha256"}
    errors = []
    for spec in cases:
        name = spec["id"]
        first = None
        for repeat, report in enumerate(runs, 1):
            label = f"run-{repeat} {name}"
            if set(report[name]) != {"before", "after"}:
                errors.append(f"{label} needs both results.")
                continue
            for side, row in report[name].items():
                where = f"{label} {side}"
                if (not isinstance(row, dict) or set(row) != fields
                        or row["status"] not in ("PASS", "FAIL")
                        or not isinstance(row["detail"], str) or not row["detail"].strip()
                        or row["options"] != spec.get("options", {})
                        or type(row["runs"]) is not int or not 1 <= row["runs"] <= spec["frames"]):
                    errors.append(f"{where} has no complete result with the requested settings.")
                    continue
                key = name.replace("/", "-") + "-" + side
                try:
                    png = (out / f"run-{repeat}" / key / "picture.png").read_bytes()
                    with Image.open(io.BytesIO(png)) as image:
                        if (image.format != "PNG" or image.mode != "RGB"
                                or list(image.size) != row["picture_size"]
                                or hashlib.sha256(image.tobytes()).hexdigest() != row["picture_sha256"]):
                            errors.append(f"{where} has a picture that disagrees with its result.")
                            continue
                except (OSError, ValueError):
                    errors.append(f"{where} has a missing or unreadable picture.")
                    continue
                if first is None:
                    first = row, png
                elif first != (row, png):
                    errors.append(f"{where} differs from the first result or picture.")
    return errors


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path, help="new scratch output directory outside source tree")
    p.add_argument("--cache", required=True, type=Path, help="private verified download cache")
    p.add_argument("--repo", type=Path, default=HERE.parents[2])
    p.add_argument("--before-ref", default=BASE, help="actual earlier birdOS source recipe commit")
    p.add_argument("--after-ref", default="HEAD", help="current birdOS source recipe commit")
    p.add_argument("--before-dir", type=Path, help="optional separately built host core directory")
    p.add_argument("--after-dir", type=Path, help="optional separately built host core directory")
    p.add_argument("--case", action="append", choices=[x["id"] for x in CASES + WIDE_CASES])
    p.add_argument("--wide", action="store_true", help="also run optional wider author diagnostics")
    p.add_argument("--identical", action="store_true",
                   help="require matching results and pictures across both builds and runs")
    p.add_argument("--jobs", type=int, default=5)
    a = p.parse_args()
    if not 1 <= a.jobs <= 8:
        p.error("jobs must be 1..8, one core at a time")
    if bool(a.before_dir) != bool(a.after_dir):
        p.error("supply both external core directories or neither")
    repo, out, cache = a.repo.resolve(), a.out.resolve(), a.cache.resolve()
    if out == repo or repo in out.parents or cache == repo or repo in cache.parents:
        p.error("output and fetched test inputs must be outside the source tree")
    if cache == out or out in cache.parents:
        p.error("cache must be independent of new output directory")
    out.mkdir(parents=True, exist_ok=False)
    cases = ([x for x in CASES + WIDE_CASES if x["id"] in a.case] if a.case else
             CASES + (WIDE_CASES if a.wide else []))
    names = tuple(c for c in CORES if any(x["core"] == c for x in cases))
    if a.before_dir:
        dirs = {"before": a.before_dir.resolve(), "after": a.after_dir.resolve()}
        builds = {side: external(path, names) for side, path in dirs.items()}
    else:
        dirs = {side: out / ("build-" + side) for side in ("before", "after")}
        builds = {}
        for side, ref in (("before", a.before_ref), ("after", a.after_ref)):
            builds[side] = build_side(repo, ref, dirs[side], cache, a.jobs, names)
    output_json(out / "builds.json", builds)
    assets = out / "assets"
    errors = materialize(cache, assets, a.jobs, [x for x in cases if x in CASES])
    wider = [x for x in cases if x in WIDE_CASES]
    wide_errors = materialize_wide(cache, assets, wider) if wider else {}
    runs = []
    for repeat in (1, 2):
        rep_dir = out / f"run-{repeat}"
        rep_dir.mkdir()
        report = {}
        for spec in cases:
            group = spec["id"].split("/")[0].lower()
            group = {"gb": "dmg", "gbc": "cgb"}.get(group, group)
            sides = report[spec["id"]] = {}
            for side, path in dirs.items():
                binary = path / (spec["core"] + "_libretro.so")
                key = spec["id"].replace("/", "-") + "-" + side
                if (spec in CASES and group in errors) or spec["id"] in wide_errors:
                    sides[side] = {"status": "BLOCKED", "detail": "input preparation failed"}
                else:
                    sides[side] = run_one(binary, spec, assets, rep_dir / key)
                print(repeat, spec["id"], side, sides[side], flush=True)
        output_json(rep_dir / "results.json", report)
        (rep_dir / "table.tsv").write_text(table(report))
        runs.append(report)
    identical = table(runs[0]) == table(runs[1])
    known = all(side["status"] in ("PASS", "FAIL")
                for r in runs for c in r.values() for side in c.values())
    changes = {key: [value["before"]["status"], value["after"]["status"]]
               for key, value in runs[0].items()
               if (value["before"]["status"], value["before"]["detail"]) !=
                  (value["after"]["status"], value["after"]["detail"])}
    result = dict(identical_tables=identical, all_terminal=known,
                  table_sha256=digest(out / "run-1" / "table.tsv"), changed=changes)
    if a.identical:
        result["identity_errors"] = identity_errors(cases, runs, out)
    output_json(out / "summary.json", result)
    print(table(runs[0]), end="")
    print(json.dumps(result, sort_keys=True))
    return 0 if identical and known and not result.get("identity_errors") else 2


if __name__ == "__main__":
    sys.exit(main())
