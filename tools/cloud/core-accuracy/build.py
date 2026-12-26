#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Matched native host builds from two actual birdOS recipe revisions."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile

CORES = ("gambatte", "mgba", "nestopia", "snes9x", "genesis_plus_gx", "beetle_pce_fast")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(cache, filename, url, sha):
    if not re.fullmatch(r"[0-9a-f]{64}", sha) or not url.startswith("https://"):
        raise ValueError("expected locked HTTPS source and SHA256")
    if Path(filename).name != filename:
        raise ValueError("invalid filename")
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / (sha + "-" + filename)
    # Accept an existing conventional cache filename only after verifying it.
    for candidate in (target, cache / filename):
        if candidate.is_file() and digest(candidate) == sha:
            return candidate
    with tempfile.TemporaryDirectory(prefix="fetch-", dir=cache) as d:
        tmp = Path(d) / "download"
        subprocess.run(["curl", "--proto", "=https", "--proto-redir", "=https",
                        "--fail", "--silent", "--show-error", "--location",
                        "--retry", "2", "--max-time", "180", "--output", str(tmp), url],
                       check=True)
        if digest(tmp) != sha:
            raise RuntimeError("source hash mismatch: " + filename)
        tmp.replace(target)
    return target


def run(args, cwd, env, log):
    print("+", " ".join(map(str, args)), flush=True)
    with log.open("ab") as f:
        f.write(("+ " + " ".join(map(str, args)) + "\n").encode())
        f.flush()
        subprocess.run(list(map(str, args)), cwd=cwd, env=env,
                       stdout=f, stderr=subprocess.STDOUT, check=True, timeout=1500)


def private_env(work):
    env = os.environ.copy()
    env.update(LC_ALL="C", TZ="UTC", SOURCE_DATE_EPOCH="1794939800",
               CC="gcc", CXX="g++", AR="ar", RANLIB="ranlib", STRIP="strip",
               GIT_CEILING_DIRECTORIES=str(work.parent), HOME=str(work / "home"))
    (work / "home").mkdir(exist_ok=True)
    for name in ("CFLAGS", "CXXFLAGS", "CPPFLAGS", "LDFLAGS", "MAKEFLAGS",
                 "MFLAGS", "MAKEOVERRIDES", "GIT_DIR", "GIT_WORK_TREE"):
        env.pop(name, None)
    return env


def get_recipe(repo, ref, work):
    commit = subprocess.check_output(["git", "-C", repo, "rev-parse",
                                      ref + "^{commit}"], text=True).strip()
    archive = work / "recipe.tar"
    with archive.open("wb") as f:
        subprocess.run(["git", "-C", repo, "archive", commit, "tools/system"],
                       stdout=f, check=True)
    with tarfile.open(archive) as f:
        f.extractall(work, filter="data")
    archive.unlink()
    return commit, work / "tools/system"


def link_source(src, dst):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copyfile(src, dst)


def sources(recipe, cache, inputs, core):
    records = []
    for row in (recipe / "cores.lock").read_text().splitlines():
        if not row or row.startswith("#"):
            continue
        sha, name, pkg, path, project, revision = row.split()
        if name != core:
            continue
        filename = core + ("" if path == "." else "-" + Path(path).name) + ".tgz"
        url = f"https://codeload.github.com/{project}/tar.gz/{revision}"
        link_source(fetch(cache, filename, url, sha), inputs / "core" / filename)
        records.append(dict(core=core, path=path, repo=project,
                            revision=revision, sha256=sha))
    if len([r for r in records if r["path"] == "."]) != 1:
        raise ValueError("missing/ambiguous core lock: " + core)
    return records


def build_side(repo, ref, out, cache, jobs, selected=CORES):
    out.mkdir(parents=True, exist_ok=False)
    report = {"scope": "host native; exact birdOS source preparation, native flags",
              "gcc": subprocess.check_output(["gcc", "--version"], text=True).splitlines()[0],
              "g++": subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
              "cores": {}}
    with tempfile.TemporaryDirectory(prefix="recipe-", dir=out) as name:
        work = Path(name)
        env = private_env(work)
        commit, recipe = get_recipe(repo, ref, work)
        report["recipe_commit"] = commit
        report["cores_lock_sha256"] = digest(recipe / "cores.lock")
        report["cores_recipe_sha256"] = digest(recipe / "cores.sh")
        # The selected diagnostics are cartridge-only. The later recipe's
        # target-only CD transform injects ARM NEON and A53 assembly into
        # bundled disc decoders, unbuildable on x86. Leave those disc files
        # upstream on BOTH native sides; preserve all normal core patches.
        # This is a bounded scratch recipe adaptation, not a shipped change.
        script = recipe / "cores.sh"
        old = 'if [[ " $cores_with_discs " = *" $core "* ]]; then python3 -B "$recipe/disc/disc-fast.py" .; fi'
        code = script.read_text()
        if old in code:
            if code.count(old) != 1:
                raise RuntimeError("disc-only host adapter anchor ambiguous")
            script.write_text(code.replace(old, ': # native cartridge audit: upstream disc decoders retained'))
            report["host_adapters"] = ["omit target-only disc-fast.py (cartridge tests, both sides)"]
        else:
            if "disc-fast.py" in code:
                raise RuntimeError("disc-only host adapter anchor changed")
            report["host_adapters"] = []
        inputs = work / "inputs"
        (inputs / "core").mkdir(parents=True)
        patch_records = [r.split() for r in (recipe / "sources").read_text().splitlines()
                         if len(r.split()) > 1 and r.split()[1] == "patches.tgz"]
        if len(patch_records) != 1:
            raise ValueError("missing/ambiguous vendor archive")
        sha, filename, url = patch_records[0]
        link_source(fetch(cache, filename, url, sha), inputs / filename)
        report["vendor_sha256"] = sha
        vendor = work / "vendor"
        vendor.mkdir()
        run(["bash", "-euo", "pipefail", "-c",
             'source "$1/cores.sh"; cores_vendor_inputs "$2"',
             "accuracy-vendor", recipe, inputs], vendor, env, out / "vendor.log")
        for core in selected:
            log = out / (core + ".log")
            try:
                records = sources(recipe, cache, inputs, core)
                revision = next(r["revision"] for r in records if r["path"] == ".")
                rec = report["cores"][core] = {"sources": records}
                with tempfile.TemporaryDirectory(prefix=core + "-", dir=work) as src_name:
                    src = Path(src_name)
                    run(["bash", "-euo", "pipefail", "-c",
                         'source "$1/cores.sh"; cores_prepare_source "$2" "$1" "$3" "$4" aarch64; cores_build_source_edits "$4"',
                         "accuracy-core", recipe, inputs, vendor, core], src, env, log)
                    make = ["make", f"-j{jobs}", "platform=unix",
                            "GIT_VERSION=" + revision[:10]]
                    if core in ("gambatte", "genesis_plus_gx"):
                        run(make + ["-f", "Makefile.libretro"], src, env, log)
                    elif core == "beetle_pce_fast":
                        run(["make", f"-j{jobs}", "platform=unix", "GIT_VERSION=" + revision[:7]], src, env, log)
                    elif core in ("nestopia", "snes9x"):
                        run(make + ["-C", "libretro"], src, env, log)
                    else:
                        run(["cmake", "-S", ".", "-B", "build", "-DLIBMGBA_ONLY=ON",
                             "-DBUILD_LIBRETRO=ON", "-DCMAKE_BUILD_TYPE=Release"],
                            src, env, log)
                        run(["cmake", "--build", "build", "--target", "mgba_libretro",
                             "--parallel", str(jobs)], src, env, log)
                    output = "mednafen_pce_fast" if core == "beetle_pce_fast" else core
                    matches = list(src.rglob(output + "_libretro.so"))
                    if len(matches) != 1:
                        raise RuntimeError("expected exactly one output: " + str(matches))
                    dst = out / (core + "_libretro.so")
                    shutil.copyfile(matches[0], dst)
                    rec.update(status="BUILT", binary_sha256=digest(dst),
                               bytes=dst.stat().st_size)
                print(core, "BUILT", flush=True)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
                rec = report["cores"].setdefault(core, {})
                rec.update(status="BLOCKED", reason=str(e).replace(str(work), "<scratch>")[:400])
                print(core, "BLOCKED", e, flush=True)
            (out / "build.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report
