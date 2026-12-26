#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run save-review invariants against this checkout. Regressions intentionally exit 1."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SYSTEM = ROOT / "tools/system"
STOCK = ROOT / "kernel/rocknix/stock-root"


def section(path, start, stop="\n}"):
    text = path.read_text()
    first = text.index(start)
    return text[first:text.index(stop, first) + len(stop)] + "\n"


def compile_test(work, name, source, *args):
    cxx = source.endswith(".cpp")
    cc = os.getenv("CXX", "c++") if cxx else os.getenv("CC", "cc")
    flags = ["-std=gnu++17"] if cxx else ["-std=gnu11"]
    subprocess.run([cc, *flags, "-O1", "-g", "-I", work, "-I", SYSTEM, "-I", ROOT / "launcher",
                    "-I", ROOT / "apps/kit", "-I", ROOT / "apps/player", "-I", ROOT / "tools/phone",
                    HERE / source, *args, "-o", work / name], check=True)


def psp(work):
    # Same stub as test-source-system.sh. The mark test compares the exact text
    # *before* encoding it. Identical input must produce identical marks.
    stub = work / "Common/Crypto/sha256.h"
    stub.parent.mkdir(parents=True)
    stub.write_text("""#pragma once
#include <cstdint>
struct sha256_context {};
void sha256_starts(sha256_context *), sha256_update(sha256_context *, const uint8_t *, size_t),
     sha256_finish(sha256_context *, uint8_t *);
""")
    resume = SYSTEM / "bird-psp-resume.h"
    (work / "point.h").write_text(section(resume, "static std::string BirdMark(") +
                                  section(resume, "void BirdLeave("))
    compile_test(work, "psp", "psp.cpp", "-Wl,--wrap=rename,--wrap=read")


def frontend(work):
    inputs = Path(os.environ["RA_INPUTS"]).resolve()
    # Verify exactly the two local sources before unpacking. No fetching.
    import hashlib
    for line in (SYSTEM / "sources").read_text().splitlines():
        if len(line.split()) < 2:
            continue
        digest, name = line.split()[:2]
        if name in {"source.tgz", "patches.tgz"}:
            h = hashlib.sha256()
            with (inputs / name).open("rb") as f:
                for block in iter(lambda: f.read(1024 * 1024), b""):
                    h.update(block)
            if digest != h.hexdigest():
                raise ValueError(f"{name} does not match tools/system/sources")
    cmd = """source "$1/apps.sh"
apps_prepare_frontend_inputs "$2"
cd retroarch
apps_patch_frontend "$1" "$3"
"""
    result = subprocess.run(["bash", "-c", cmd, "frontend", SYSTEM, inputs, ROOT / "launcher"],
                            cwd=work, capture_output=True, text=True)
    if result.returncode:
        sys.stderr.write(result.stderr)
        result.check_returncode()
    command = work / "retroarch/command.c"
    (work / "frontend.h").write_text(
        section(work / "retroarch/save.c", "static bool content_load_ram_file(") +
        section(command, "static size_t auto_state_path(") +
        section(command, "bool command_event_load_auto_state("))


def retro(work):
    # Reuse the synthetic cartridge and real frontend headers of check-commit.c.
    for name in ("dynamic/dylib.h", "lrc_hash.h", "configuration.h", "core_option_manager.h"):
        stub = work / name
        stub.parent.mkdir(exist_ok=True)
        stub.touch()
    text = (SYSTEM / "bird-pair.patch").read_text()
    api = text[text.index("+enum bird_pair_result"):text.index("\n", text.index("+void bird_slot_end"))]
    (work / "pair-api.h").write_text("\n".join(line[1:] for line in api.splitlines() if line.startswith("+")) + "\n")
    # Reassemble a contiguous hunk of production slot selection code.
    slot = text[text.index("+struct bird_slot\n"):text.index("+void command_slot_saved(const struct bird_slot *slot, const char *path);")]
    scan = text[text.index("+enum { BIRD_MAX_KEEP"):text.index(" void command_event_set_replay_auto_index")]
    (work / "index.h").write_text("\n".join(line[1:] for line in (slot + scan).splitlines()
                                            if line.startswith(("+", " "))) + "\n")
    queue = SYSTEM / "bird-save-queue.h"
    (work / "queue.h").write_text("".join(section(queue, f"static {signature}(") for signature in
        ("bool next_save", "bool claim_name", "bool claim_part", "ssize_t claim_target",
         "bool newest_claim", "void requeue_failed", "bool nobody_plays")))
    extra = []
    if "RA_INPUTS" in os.environ:
        frontend(work)
        extra = ["-DHAVE_INPUTS"]
    compile_test(work, "retro", "retro.c", "-D_GNU_SOURCE", *extra, "-lz",
                 "-Wl,--wrap=open,--wrap=lstat,--wrap=mkstemp,--wrap=rename")


def manual(work):
    compile_test(work, "manual", "manual.c")


def bor(work):
    compile_test(work, "bor", "bor.c", "-Wl,--wrap=rename")


def drastic(work):
    compile_test(work, "drastic", "drastic.c", SYSTEM / "drastic-save.c", "-fno-builtin",
                 '-DBIRD_SAVE_RUN="run"', "-Wl,--wrap=write,--wrap=fsync,--wrap=close,--wrap=rename",
                 "-ldl", "-lz")


def tuples(work):
    for header, args in (("content-tuples.h", []), ("content-others.h", ["others"])):
        table = subprocess.check_output(["bash", SYSTEM / "content-tuples.sh", STOCK / "run-content.sh",
                                         *args], text=True)
        (work / header).write_text(table)


def switches(work):
    tuples(work)
    compile_test(work, "switches", "switch.c", "-Wl,--wrap=open,--wrap=openat", "-lz")


def routes(work):
    tuples(work)
    run = SYSTEM / "bird-run.h"
    owner = (SYSTEM / "bird-owner.h").read_text()
    players = SYSTEM / "bird-players.c"
    (work / "run.h").write_text(
        section(run, "static const struct tuple {", '\n};') +
        section(run, "static const struct tuple other_tuples", '\n};') +
        section(run, "struct game {", '\n};') +
        "static bool plain_title(char *title);\n" + "".join(section(run, "static " + start) for start in (
            "ssize_t load(", "bool store(", "const struct tuple *folder_tuple(", "bool folders(",
            "bool save_paths(", "pid_t spawn(char *const args[])\n{")))
    (work / "owner.h").write_text(owner[:owner.index("/* The title and the file")])
    (work / "profiles.h").write_text("".join(section(players, "static bool " + name + "(")
        for name in ("saves_waiting", "after_the_writer")).replace("/run/bird", "run"))
    compile_test(work, "carry-helper", str(SYSTEM / "bird-carry.c"), "-DCARRY_TEST",
                 '-DDATA="data"', '-DBIRD_RUN="run"', '-DCLIENT="./no-client"', "-lz")
    compile_test(work, "routes", "routes.c", "-Wl,--wrap=open,--wrap=rename,--wrap=readdir,--wrap=pread")


CASES = {
    switches: "carry-resume carry-claim carry-regions",
    routes: ("card-control card-retry card-read card-disc card-owner card-samples card-cores profile-name profile-ds profile-lock "
             "profile-scan adopt-control adopt-name adopt-scan adopt-aside carry-control carry-note carry-name carry-exec"),
    manual: "manual-control manual-undo",
    bor: "bor-control bor-crash",
    drastic: "ds-control ds-exit ds-slot",
    retro: "slot-control slot-select slot-scan ra-control ra-clock ra-marker ra-interval ra-keep ra-aside ra-player",
    psp: "psp-control psp-publish psp-cut psp-read psp-retry psp-mark psp-claim",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="*", help="case names, or a group such as psp")
    args = parser.parse_args()
    if "RA_INPUTS" in os.environ:
        CASES[retro] += " ra-load ra-auto"
    elif not args.cases or "retro" in args.cases:
        print("SKIP: ra-load and ra-auto require the pinned archives in RA_INPUTS")
    names = {case: build for build, group in CASES.items() for case in group.split()}
    unknown = set(args.cases) - names.keys() - {build.__name__ for build in CASES}
    if unknown:
        parser.error("unknown cases: " + ", ".join(sorted(unknown)))
    if sys.platform != "linux":
        print("SKIP: use a Linux host with glibc, or a Linux container")
        return 77
    failed = ran = 0
    with tempfile.TemporaryDirectory(prefix="save-review-") as tmp:
        work = Path(tmp)
        built = set()
        for case, build in names.items():
            if args.cases and case not in args.cases and build.__name__ not in args.cases:
                continue
            if build not in built:
                build(work)
                built.add(build)
            folder = work / case
            folder.mkdir()
            result = subprocess.run([work / build.__name__, case], cwd=folder, capture_output=True,
                                    text=True, timeout=30)
            if result.returncode not in (0, 1) or (result.returncode and "FAIL " not in result.stdout):
                sys.stderr.write(result.stdout + result.stderr)
                raise RuntimeError(f"{case}: fixture exited {result.returncode}")
            detail = next((line for line in result.stdout.splitlines() if line.startswith("FAIL ")), "ok")
            print(f"{case:<24} {detail}", flush=True)
            ran += 1
            failed += result.returncode
    print(f"{ran} checks, {failed} failed")
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
