#!/usr/bin/env python3
"""Compiles the C we ship with compilers the host tests don't use, each recipe's
warnings as errors. usage: tools/compilers/check.py gcc|clang [--cc COMPILER]

gcc   GCC 14 for AArch64 (the SDK has GCC 14): the programs of
      tools/system/console.sh and early.sh and the small player, with the flags
      read from those recipes. Compiled only, never linked.
clang a recent clang (the Mac builds the menu with one): the same, and the menu
      programs of kernel/rocknix/build-bird-local-binary.sh and every look.

Not covered: linking against the SDK; the SDK's own library versions; bird-kiosk,
the mpv and Bluetooth codec plugins, RetroArch's and PPSSPP's patches, the
kernel, apps that are built with the SDK. The headers are this host's copies."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SYSTEM = ROOT / "tools/system"
# Variables a recipe's compile line may hold, and what they stand for here.
# A new one stops the run: say what it means.
VARIABLES = {
    '"${scope_flags[@]}"': "", '"${panel[@]}"': "", '"${profile_panel[@]}"': "",
    '"${menu_flags[@]}"': "/kit/apps/guide/guide.c",
    '${pieces:+"$pieces"}': "", '$([ "$input_scan_time" = 0 ] || echo -DINPUT_SCAN_TIME)': "",
    '"$((early_tables - 1))"': "2",    # read /storage's lists and reuse shared reads
    '"$early_ahead_events"': "1", '"$((early_ahead - 1))"': "2", '"$early_seal_reads"': "1",
    '$([[ ${BIRD_ALPHA_PARTS:-} != 1 ]] || echo -DBIRD_PARTS)': "",
    '"$sdk/usr/include/spa-0.2"': "/sdk/spa-0.2", '"$sdk/usr/include/pipewire-0.3"': "/sdk/pipewire-0.3",
    '"$sdk/usr/include/dbus-1.0"': "/sdk/dbus-1.0", '"$sdk/usr/lib/dbus-1.0/include"': "/sdk/dbus-arch",
    '"$early_warm"': "2", '"$early_script_folder"': "0", '"$map_later"': "1",
}
# tools/system/alone.sh: what `alone` adds (musl there, glibc's headers here).
ALONE = "-mcpu=cortex-a53 -std=gnu11 -Wall -Wextra -Werror -Wno-missing-field-initializers " \
        "-fno-pie -fno-asynchronous-unwind-tables -fno-unwind-tables"
def commands():
    """(recipe, output name, flags and sources) for each compile line."""
    for recipe in ("console.sh", "early.sh"):
        text = (SYSTEM / recipe).read_text().replace("\\\n", " ")
        for line in text.splitlines():
            line = line.strip()
            found = re.match(r'("\$host/aarch64-birdos-linux-gnu-gcc"|"\$\{CROSS_COMPILE\}gcc"|alone) (.*)', line)
            if not found or ".c" not in line:
                continue
            rest = found[2]
            for name, value in VARIABLES.items():
                rest = rest.replace(name, value)
            if "$" in rest:
                raise SystemExit(f"{recipe}: a variable tools/compilers/check.py doesn't know: {line}")
            words = shlex.split((ALONE + " " if found[1] == "alone" else "") + rest)
            name = Path(words[words.index("-o") + 1]).name
            yield recipe, name, words


def menu_components():
    """The programs the menu's build script lists in its own usage."""
    text = (ROOT / "kernel/rocknix/build-bird-local-binary.sh").read_text()
    listed = text.split("COMPONENT is one of:\n", 1)[1].split("\nEOF", 1)[0]
    # bird-rescue needs a trust directory of its own.
    return [w for line in listed.splitlines() if "(" not in line for w in line.split()]


def split(words):
    flags, sources = [], []
    words = iter(words)
    for word in words:
        if word == "-o":
            next(words)
        elif word in ("-isystem", "-I", "-include"):
            flags += [word, next(words)]
        elif word.endswith(".c"):
            sources.append(word)
        elif word.startswith(("-m", "-O", "-std", "-f", "-D", "-I")) or \
                word.startswith("-W") and not word.startswith("-Wl,"):
            flags.append(word)
    return flags, sources


def onward_inputs(work):
    header = work / "onward-inputs.h"
    with header.open("w") as f:
        subprocess.run([sys.executable, "-B", SYSTEM / "card.py", "--input-header"], check=True, stdout=f)
    return {"../onward-inputs.h": header, "/bird": ROOT / "kernel/rocknix/stock-root"}


def stage(work, headers_root):
    """What the recipes mount or generate, and the libraries' headers."""
    contract = work / "contract"
    contract.mkdir()
    for name in ("bird-device-contract.h", "bird-menu-dim.h", "bird-playlog.h", "bird-charger-start.h", "bird-straight-word.h"):
        shutil.copy(ROOT / "launcher" / name, contract)
    scope = work / "scope"
    scope.mkdir()
    for out, more in (("content-tuples.h", []), ("content-others.h", ["others"])):
        with open(scope / out, "w") as f:
            subprocess.run(["bash", SYSTEM / "content-tuples.sh", ROOT / "kernel/rocknix/stock-root/run-content.sh",
                            *more], check=True, stdout=f)
    phone = work / "phone-generated"
    phone.mkdir()
    subprocess.run([sys.executable, "-B", ROOT / "tools/phone/make-ask.py", phone / "ask.generated.h"], check=True)
    sdk = work / "sdk"
    sdk.mkdir()
    # Never all of /usr/include: it is this host's C library.
    for name in ("systemd", "pulse", "spa-0.2", "pipewire-0.3", "dbus-1.0", "libavformat", "libavcodec", "libavutil"):
        found = next((p for p in (headers_root / "usr/include" / name, headers_root / "usr/include/x86_64-linux-gnu" / name)
                      if p.is_dir()), None)
        if not found:
            raise SystemExit(f"no headers for {name}: install its -dev package")
        shutil.copytree(found, sdk / name)
    # zlib supplies just these public headers, not the host C library.
    for header in ("zlib.h", "zconf.h"):
        found = next((p for p in (headers_root / "usr/include" / header,
                                 headers_root / "usr/include/x86_64-linux-gnu" / header) if p.is_file()), None)
        if found:
            shutil.copy(found, sdk / header)
    (sdk / "dbus-arch/dbus").mkdir(parents=True)
    shutil.copy(next((headers_root / "usr/lib").glob("*/dbus-1.0/include/dbus/dbus-arch-deps.h")), sdk / "dbus-arch/dbus")
    return {**onward_inputs(work), "/recipe": SYSTEM, "/kit": ROOT, "/phone": ROOT / "tools/phone", "/contract": contract,
            "/tmp/scope": scope, "/tmp/phone": phone, "/sdk": sdk}


def mapped(word, where):
    prefix, path = ("-I", word[2:]) if word.startswith("-I/") else ("", word)
    for name in sorted(where, key=len, reverse=True):
        if path == name or path.startswith(name + "/"):
            return prefix + str(where[name]) + path[len(name):]
    return word


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("which", choices=("gcc", "clang"))
    parser.add_argument("--cc", help="default: aarch64-linux-gnu-gcc-14, or clang")
    parser.add_argument("--headers-root", type=Path, default=Path("/"),
                        help="root containing usr/include and usr/lib dependency headers (default: /)")
    parser.add_argument("--compile-only", action="store_true",
                        help="skip clang's menu/look link checks; compile system and player only")
    parser.add_argument("--extra-warnings", action="store_true",
                        help="also check format literals and strict prototypes in compile-only lanes")
    args = parser.parse_args()
    clang = args.which == "clang"
    cc = shutil.which(args.cc or ("clang" if clang else "aarch64-linux-gnu-gcc-14"))
    if not cc:
        raise SystemExit("no such compiler")
    failed, jobs = [], []
    extra_warnings = (["-Wformat=2", "-Wno-format-nonliteral", "-Wstrict-prototypes"]
                      if args.extra_warnings else [])

    def run(label, command, **more):
        jobs.append((label, command, more))

    def compiled(job):
        label, command, more = job
        return label, subprocess.run(command, capture_output=True, text=True, **more)

    def finish():
        """One compiler for each processor. What they say comes in the order of the recipes."""
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            for label, done in pool.map(compiled, jobs):
                # A size limit holds for the compiler that ships the program, not every one.
                if done.returncode and done.stderr.strip().endswith("exceeded its binary budget"):
                    print(f"note: {label}: over its size budget with this compiler", flush=True)
                elif done.returncode:
                    failed.append(label)
                    print(f"FAIL {label}\n{done.stderr[-4000:]}", flush=True)

    print(subprocess.check_output([cc, "--version"], text=True).splitlines()[0])
    with tempfile.TemporaryDirectory(prefix="bird-compilers.") as tmp:
        work = Path(tmp)
        where = stage(work, args.headers_root)
        # Ours, not the recipes': clang needs the target, and both see the SDK stand-ins.
        first = ["--target=aarch64-linux-gnu", "-Wno-unused-command-line-argument"] if clang else []
        for recipe, name, words in commands():
            flags, sources = split(words)
            flags = first + [mapped(f, where) for f in flags] + ["-isystem", str(where["/sdk"])] + extra_warnings
            variants = [[], ["-DBIRD_SPLIT"]] if name == "bird-scope" else [[]]
            for extra in variants:
                for source in sources:
                    run(f"{recipe} {name}: {Path(source).name}{' ' + extra[0] if extra else ''}",
                        [cc, *flags, *extra, "-c", mapped(source, where), "-o", "/dev/null"])
        # Ubuntu's fortify headers warn where the SDK's don't.
        run("player: bird-play.c", ["sh", ROOT / "apps/player/build.sh", "/dev/null", cc, *first, "-mcpu=cortex-a53",
                                    "-O2", "-fpie", "-c", "-U_FORTIFY_SOURCE",
                                    "-isystem", str(where["/sdk"]), *extra_warnings])
        if clang and not args.compile_only:
            tools = {"CLANG": cc, "LLD": shutil.which("ld.lld"), "READELF": shutil.which("llvm-readelf")}
            if not all(tools.values()):
                raise SystemExit("needs ld.lld and llvm-readelf")
            for component in menu_components():
                run(f"menu: {component}", ["sh", ROOT / "kernel/rocknix/build-bird-local-binary.sh", "--build",
                                           component, "--object", work / f"{component}.o",
                                           "--output", work / component], env={**os.environ, **tools})
            # welcome-first is no look: the program a new card starts with.
            for look in [*sorted(p.parent.name for p in (ROOT / "launcher").glob("*/look.h")), "welcome-first"]:
                out = work / "looks" / look
                run(f"look: {look}", ["sh", ROOT / "tools/look/build.sh", look, out],
                    env={**os.environ, "CC": cc})
        finish()
    print(f"{len(jobs)} compiled, {len(failed)} failed" + (": " + ", ".join(failed) if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
