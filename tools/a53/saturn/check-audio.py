#!/usr/bin/env python3
"""Compare the pinned Saturn sound code with each enabled change in isolation.

    python3 check-audio.py BASE [--change slots] [--patches DIR]
    python3 check-audio.py BASE --trial PATCHED --change slots
    python3 check-audio.py BASE --cc aarch64-linux-gnu-gcc --cxx aarch64-linux-gnu-g++ \
        --runner "qemu-aarch64 -L /usr/aarch64-linux-gnu"

BASE has all the existing patches from main. Supply either a source tree or
its yabause/src directory. With no --trial this script applies one patch at
a time in temporary files. --trial tests an already patched source tree.
Repeat --change to select several checks. The default runs every check.
The checks use generated inputs for correctness. They do not measure speed.
"""
# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
FILES = ("scsp.c", "scspdsp.c", "scspdsp.h", "m68kmusashi.c", "m68kmusashi.h")
FLAGS = (
    '-O3 -fno-tree-tail-merge -mcpu=cortex-a53 -fPIC -ffast-math -ffunction-sections -fdata-sections '
    '-DAARCH64 -D__LIBRETRO__ -DHAVE_LIBGL -DVERSION="3.4.2" -DHAVE_LROUND -DNO_CLI '
    '-DHAVE_BUILTIN_BSWAP16=1 -DHAVE_BUILTIN_BSWAP32=1 -DHAVE_C99_VARIADIC_MACROS=1 '
    '-DHAVE_FLOORF=1 -DHAVE_GETTIMEOFDAY=1 -DHAVE_STDINT_H=1 -DHAVE_SYS_TIME_H=1 '
    '-DIMPROVED_SAVESTATES -DARCH_IS_LINUX=1 -DDYNAREC_DEVMIYAX=1 -DHAVE_GLSYM_PRIVATE '
    '-DHAVE_SYS_PARAM_H -DHAVE_MUSASHI=1 -D_OGLES3_ -DHAVE_OPENGLES -DHAVE_OPENGLES3 -DNDEBUG'
).split()
CHECKS = {
    "slots": ("sample",),
    "dsp-run": ("sample",),
    "effects": ("sample",),
    "musashi-bus": ("bus",),
}
SUCCESS = {
    "sample": "4096 samples agree, including every slot, stack, effect and sound RAM byte",
    "bus": "65536 matching 68000 bus transactions, including RAM and register order",
}
DIFFERENCE = {
    "sample": r"trial \d+ sample \d+ (stereo|slots and stack|effects|RAM) byte \d+ differs",
    "bus": r"transaction \d+ operation \d+ address [0-9a-f]+ differs",
}
FAULTS = {
    "slots": [
        ("scsp.c", "step_num < 29) op5(slot)", "step_num < 28) op5(slot)"),
        ("scsp.c", "else if (step_num < 29) {", "else if (step_num < 28) {"),
    ],
    "dsp-run": [
        ("scspdsp.c", " || dsp->write_pending || last)", " || last)"),
        ("scspdsp.c", " || dsp->write_pending || last)", " || dsp->write_pending)"),
        ("scspdsp.c", "!word && previous_zero &&", "!word &&"),
    ],
    "effects": [
        ("scsp.c", "if (!effect)", "if (!effect || !s->slots[i].regs.efsdl)"),
    ],
    "musashi-bus": [
        ("scsp.c", 'alias("c68k_word_read")', 'alias("c68k_byte_read")'),
        ("m68kmusashi.c", "WRITE_WORD(address + 2, value & 0xffff)", "WRITE_WORD(address + 2, value >> 16)"),
    ],
}


def source(path):
    path = Path(path).resolve()
    return path if (path / "scsp.c").is_file() else path / "yabause/src"


def segment(body, start, stop):
    i = body.index(start)
    return body[i:body.index(stop, i)]


def reference(src):
    # Compile the old operations separately, including the helpers that
    # the new code inlines. Both versions read the same initialized tables.
    dsp = (src / "scspdsp.c").read_text()
    chip = (src / "scsp.c").read_text()
    step = dsp[:dsp.index("int ScspDspAssembleGetValue(")]
    step = re.sub(r"^#define min\(a,b\).*", "", step, flags=re.MULTILINE)
    ops = segment(chip, "void op1(", "struct DebugInstrument")
    sample = segment(chip, "void get_panning(", "void new_scsp_reset(")
    functions = (
        "op1 op2 op3 op4 op5 op6 op7 get_slot change_envelope_state need_envelope_step "
        "get_rate do_decay apply_volume get_panning get_sdl_shift"
    ).split()
    names = {name: "reference_" + name for name in functions}
    names.update(ScspDspExec="reference_step", generate_sample="reference_sample")
    pattern = r"\b(" + "|".join(names) + r")\b"
    return re.sub(pattern, lambda m: names[m[0]], step + ops + sample)


def build(args, src, local, name):
    flags = [*FLAGS, f"-I{local}"]
    flags += [f"-I{src / part}" for part in (".", "libretro", "libretro/libretro-common/include",
                                             "musashi", "libchdr/include")]
    files = [HERE / f"{name}.c"]
    if name == "sample":
        files.append(local / "scspdsp.c")
    exe = local / name
    subprocess.run([args.cc, "-std=gnu11", *flags, *files, "-Wl,--gc-sections", "-lpthread", "-lm",
                    "-o", exe], check=True)
    return exe


def run(args, src, local, name, label, fault=False):
    if name == "bus":
        chip = (local / "scsp.c").read_text()
        bus = segment(chip, "static u32 FASTCALL\nc68k_byte_read (", "static void\nc68k_interrupt_handler (")
        (local / "bus-source.h").write_text(bus)
    exe = build(args, src, local, name)
    r = subprocess.run([*shlex.split(args.runner), exe], capture_output=True, text=True, timeout=args.timeout)
    if fault:
        if r.returncode != 1 or not re.search(DIFFERENCE[name], r.stderr):
            raise SystemExit(f"{label} {name} failed to catch its fault, exit {r.returncode}\n{r.stdout}{r.stderr}")
        print(f"{label} {name} caught {r.stderr.strip()}", flush=True)
    elif r.returncode != 0 or r.stdout.strip() != SUCCESS[name]:
        raise SystemExit(f"{label} {name} failed, exit {r.returncode}\n{r.stdout}{r.stderr}")
    else:
        print(f"{label} {name} {r.stdout.strip()}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("base", type=source)
    parser.add_argument("--trial", type=source)
    parser.add_argument("--change", action="append", choices=CHECKS)
    parser.add_argument("--patches", type=Path, default=HERE / "../../system")
    parser.add_argument("--cc", default=os.environ.get("CC", "gcc"))
    parser.add_argument("--cxx", default=os.environ.get("CXX", "g++"))
    parser.add_argument("--runner", default="")
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    changes = args.change or list(CHECKS)
    target = subprocess.check_output([args.cc, "-dumpmachine"], text=True).strip()
    if "aarch64" not in target or "linux" not in target:
        parser.error(f"Expected GCC for AArch64 Linux, got {target}")
    with tempfile.TemporaryDirectory(prefix="saturn-audio-") as tmp:
        root = Path(tmp)
        local = root / "yabause/src"
        local.mkdir(parents=True)
        (local / "reference.h").write_text(reference(args.base))

        def prepare(src):
            for name in FILES:
                shutil.copyfile(src / name, local / name)

        prepare(args.base)
        for name in dict.fromkeys(n for change in changes for n in CHECKS[change]):
            run(args, args.base, local, name, "control")
        for change in changes:
            src = args.trial or args.base
            prepare(src)
            if not args.trial:
                patch = args.patches / f"saturn-{change}.patch"
                subprocess.run(["patch", "--batch", "--forward", "--fuzz=0", "-p1"], cwd=root,
                               input=patch.read_bytes(), check=True)
            for name in CHECKS[change]:
                run(args, src, local, name, change)
            for index, (file, right, wrong) in enumerate(FAULTS[change], 1):
                path = local / file
                original = path.read_text()
                if original.count(right) != 1:
                    raise SystemExit(f"Expected one occurrence of {right!r} in {file}")
                path.write_text(original.replace(right, wrong))
                for name in CHECKS[change]:
                    run(args, src, local, name, f"{change} fault {index}", fault=True)
                path.write_text(original)


if __name__ == "__main__":
    main()
