#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare what every GBA instruction leaves behind in two prepared mGBA sources.

check-gba-steps.py OLD_SOURCE NEW_SOURCE WORK [--rounds N] [--seed N] [--faults]

Builds both, links check-gba-steps.c to each and compares its digests, 65,536 programs to a round.
--faults then plants one mistake at a time in the new source. The check has to see every one.
CC and RUN choose another compiler and a way to run its programs, such as RUN="qemu-aarch64 -L ...".
"""
import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ARM, INLINES, NEAR = "src/arm/isa-arm.c", "include/mgba/internal/arm/isa-inlines.h", "include/mgba/internal/arm/near.h"
THUMB, MEMORY = "src/arm/isa-thumb.c", "src/gba/memory.c"
FAULTS = [
    # mgba-jump
    ("a jump keeps the old prefetch", INLINES, "	gba->memory.lastPrefetchedPc = 0;\n	return true;", "	return true;"),
    ("a jump is not remembered", INLINES, "	gba->lastJump = pc;\n", ""),
    ("a jump passes over the idle loop", MEMORY, "	if (idle < size) {", "	if (0) {"),
    ("a jump leaves the cartridge", MEMORY, "		size = size < left ? size : left;", "		(void) left;"),
    # mgba-change
    ("new cartridge waits go unseen", MEMORY, "	memory->prefetch = prefetch;\n	cpu->memory.regionsKnown = 0;", "	memory->prefetch = prefetch;"),
    ("new work RAM waits go unseen", MEMORY, "		memory->waitstatesSeq32[GBA_REGION_EWRAM] = 2 * wait + 1;\n		cpu->memory.regionsKnown = 0;", "		memory->waitstatesSeq32[GBA_REGION_EWRAM] = 2 * wait + 1;"),
    ("the BIOS forgets its last word", MEMORY, "		gba->memory.biosPrefetch = cpu->prefetch[1];\n	}\n	gba->lastJump", "	}\n	gba->lastJump"),
    ("a known region keeps the other alignment", MEMORY, "known->mask & -(cpu->cpsr.t ? WORD_SIZE_THUMB : WORD_SIZE_ARM)", "known->mask & -WORD_SIZE_THUMB"),
    # mgba-flags
    ("a sum of zero does not carry", INLINES, "((d < m) << 5)", "((d < m && d) << 5)"),
    ("equal numbers borrow", INLINES, "((m >= n) << 5)", "((m > n) << 5)"),
    ("a sum never overflows downward", INLINES, "((~(m ^ n) & (m ^ d)) >> 31)", "((~(m | n) & (m ^ d)) >> 31)"),
    ("AArch64 subtracts the other way", INLINES, "cmp %w1, %w2", "cmp %w2, %w1"),
    ("AArch64 adds one too many", INLINES, "cmn %w1, %w2", "cmn %w1, %w2, lsl #1"),
    ("ADC forgets that a carry came in", ARM, "ADC, ARM_ADDITION_CARRY_S(", "ADC, ARM_ADDITION_S("),
    # mgba-multiply
    ("0x80 takes as long as 0x100", INLINES, "significant | 0x80", "significant << 1 | 0x80"),
    ("a signed factor counts as unsigned", INLINES, "signedR ^ (signedR >> 31)", "signedR"),
    ("the prefetch holds nine", NEAR, "total < 7 ? total : 7", "total < 9 ? total : 9"),
    ("the prefetch forgets half its room", NEAR, "dist < 16 ?", "dist < 8 ?"),
    # mgba-blocks
    ("a block load takes a cycle less", MEMORY, "_memoryStall(cpu, wait + 1);\n	return after;", "_memoryStall(cpu, wait);\n	return after;"),
    ("a block runs over the end of a mirror", MEMORY, "		if (offset + count * 4 > GBA_SIZE_IWRAM) {", "		if (0) {"),
    ("a block stores r15 four short", MEMORY, "		uint32_t value = cpu->gprs[ARM_PC] + WORD_SIZE_ARM;\n		STORE_32(value, 0, block);", "		uint32_t value = cpu->gprs[ARM_PC];\n		STORE_32(value, 0, block);"),
    ("a block forgets the wait of outer RAM", MEMORY, "(region == GBA_REGION_EWRAM ? memory->waitstatesSeq32[region] : 0)", "0"),
    # mgba-thumb-hold and mgba-thumb-ram
    ("Thumb misses a new deadline", THUMB, "	cycles = cpu->cycles; \\\n	limit = single ? INT_MIN : cpu->nextEvent;", "	cycles = cpu->cycles; \\\n	limit = single ? INT_MIN : limit;"),
    ("Thumb keeps the fetch time of the last region", THUMB, "	fetchCycles = THUMB_PREFETCH_CYCLES; \\\n	cycles", "	if (!fetchCycles) fetchCycles = THUMB_PREFETCH_CYCLES; \\\n	cycles"),
    ("Thumb leaves its position behind", THUMB, "#define THUMB_LEAVE \\\n	cpu->gprs[ARM_PC] = pc; \\\n", "#define THUMB_LEAVE \\\n"),
    ("a Thumb load skips the wait", THUMB, "		wait = ARMWorkStall(cpu, gba, pc, wait); \\\n", "		 \\\n"),
    ("a Thumb load is not turned", THUMB, "((address & (BITS / 8 - 1)) << 3)", "0"),
    ("a short cartridge answers past its end", NEAR, " && offset < gba->memory.romSize", ""),
    ("outer RAM halfwords wait as words", NEAR, "size == 4 ? gba->memory.waitstatesNonseq32[GBA_REGION_EWRAM]", "size >= 2 ? gba->memory.waitstatesNonseq32[GBA_REGION_EWRAM]"),
    # mgba-arm-hold and mgba-arm-ram
    ("ARM misses a new deadline", ARM, "	cycles = cpu->cycles; \\\n	limit = single ? INT_MIN : cpu->nextEvent;", "	cycles = cpu->cycles; \\\n	limit = single ? INT_MIN : limit;"),
    ("ARM reads an old r15", ARM, "	cpu->gprs[ARM_PC] = pc;\n	LOAD_32(second", "	LOAD_32(second"),
    ("a skipped instruction is free", ARM, "			cycles += fetchCycles;\n", ""),
    ("an ARM load is not turned", ARM, "ROR((uint32_t) read, ((address & (BITS / 8 - 1)) << 3))", "read"),
    ("r15 is stored four short", ARM, "			moveValue += WORD_SIZE_ARM; \\\n", ""),
    ("an ARM load into r15 only sets it", ARM, "		if (UNLIKELY(moveRegister == ARM_PC)) { \\\n			ARM_JUMP(value); \\\n		} \\\n", ""),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("old", "new", "work"):
        parser.add_argument(name, type=lambda p: Path(p).resolve())
    parser.add_argument("--rounds", type=int, default=400)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--faults", nargs="?", const="", metavar="WORDS", help="only those that contain WORDS")
    a = parser.parse_args()
    compiler, run = shlex.split(os.environ.get("CC", "gcc")), shlex.split(os.environ.get("RUN", ""))
    a.work.mkdir()
    aarch64 = subprocess.run([*compiler, "-dumpmachine"], check=True, capture_output=True, text=True).stdout.startswith("aarch64")

    def build(source, out):
        """Compile the core once with CMake's own list and keep the commands."""
        subprocess.run(["cmake", "-S", source, "-B", out, "-DLIBMGBA_ONLY=ON", "-DBUILD_LIBRETRO=ON", "-DCMAKE_BUILD_TYPE=Release",
                        "-DCMAKE_C_FLAGS_RELEASE=-DNDEBUG", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON", f"-DCMAKE_C_COMPILER={compiler[0]}",
                        "-DCMAKE_SYSTEM_NAME=Linux", "-DCMAKE_C_FLAGS=" + shlex.join(["-O2", "-fwrapv", *compiler[1:]])],
                       check=True, capture_output=True)
        commands = {}
        for row in json.loads((out / "compile_commands.json").read_text()):
            if "mgba_libretro.dir" in row["command"]:
                command = shlex.split(row["command"])
                name = os.path.relpath(os.path.join(row["directory"], row["file"]), source)
                if name.startswith(".."):
                    name = os.path.join(row["directory"], row["file"])
                commands[name] = command[:command.index("-o")], out / command[command.index("-o") + 1]
        for command, target in commands.values():
            target.parent.mkdir(parents=True, exist_ok=True)
        return commands

    def compile_one(source, commands, name, target, overlay=()):
        command, _ = commands[name]
        path = next((d / name for d in overlay if (d / name).exists()), source / name)
        subprocess.run([command[0], *(f"-I{d}/include" for d in overlay), *command[1:], "-w", "-o", target, "-c", path],
                       cwd=target.parent, check=True)

    def link(source, commands, objects, target, overlay=()):
        flags = [x for x in commands[MEMORY][0] if x.startswith(("-D", "-I"))]
        subprocess.run([*compiler, "-O2", "-fwrapv", "-std=gnu11", "-w", *(f"-I{d}/include" for d in overlay), *flags,
                        f"-I{source}/include", f"-I{source}/src", HERE / "check-gba-steps.c", *objects, "-lm", "-lpthread",
                        "-o", target], check=True)

    def play(exe, rounds, seed, timeout=None):
        return subprocess.run([*run, exe, str(rounds), str(seed)], check=True, capture_output=True, text=True,
                              timeout=timeout).stdout.splitlines()

    jobs = min(4, os.cpu_count() or 1)
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        sides = {}
        for side, source in (("old", a.old), ("new", a.new)):
            commands = build(source, a.work / side)
            list(pool.map(lambda name: compile_one(source, commands, name, commands[name][1]), commands))
            link(source, commands, [target for _, target in commands.values()], a.work / f"steps-{side}")
            sides[side] = commands
        parts = max(1, jobs // 2)
        share = [a.rounds // parts + (i < a.rounds % parts) for i in range(parts)]
        out = {side: [pool.submit(play, a.work / f"steps-{side}", n, a.seed + i) for i, n in enumerate(share)] for side in sides}
        for i, (left, right) in enumerate(zip(out["old"], out["new"])):
            left, right = left.result(), right.result()
            assert len(left) == share[i] * 128
            for x, y in zip(left, right):
                if x != y:
                    raise SystemExit(f"Different: seed {a.seed + i}, {x} and {y}")
        print(f"same: {a.rounds * 65536:,} programs", flush=True)
        if a.faults is None:
            return
        rounds = min(a.rounds, 40)
        want = play(a.work / "steps-old", rounds, a.seed)
        users = {ARM: [ARM], THUMB: [THUMB], MEMORY: [MEMORY]}

        def plant(number):
            what, name, good, bad = FAULTS[number]
            text = (a.new / name).read_text()
            asm = what.startswith("AArch64")
            plain = good.startswith(("((d < m)", "((m >= n)", "((~(m ^ n)"))
            if good not in text or (plain if aarch64 else asm):
                return what, None
            overlay = a.work / f"fault-{number}"
            if name.startswith("include/"):  # Its neighbours include each other by name alone
                shutil.copytree((a.new / name).parent, (overlay / name).parent)
            else:
                (overlay / name).parent.mkdir(parents=True)
            (overlay / name).write_text(text.replace(good, bad))
            commands = sides["new"]
            changed = users.get(name) or [x for x in commands if x.startswith(("src/arm/", "src/gba/"))]
            objects = []
            for x, (_, target) in commands.items():
                if x in changed:
                    target = overlay / (x.replace("/", "-") + ".o")
                    compile_one(a.new, commands, x, target, (overlay,))
                objects.append(target)
            link(a.new, commands, objects, overlay / "steps", (overlay,))
            try:
                got = play(overlay / "steps", rounds, a.seed, 20 * len(run + [1]))
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                got = []
            wrong = next((x for x, y in zip(want, got + [None] * len(want)) if x != y), None)
            shutil.rmtree(overlay)
            return what, wrong or False

        missed = []
        for what, found in pool.map(plant, [i for i, row in enumerate(FAULTS) if a.faults in row[0]]):
            print(f"{what}: " + ("not in this build" if found is None else f"seen in {found.rpartition(' ')[0]}" if found else "MISSED"), flush=True)
            if found is False:
                missed.append(what)
        if missed:
            raise SystemExit(f"{len(missed)} faults missed")


if __name__ == "__main__":
    main()
