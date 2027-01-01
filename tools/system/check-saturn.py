#!/usr/bin/env python3
"""Does the Saturn core's sound chip in batches (saturn-sound.patch) sound the
same as today's thread? Does a saved game go on (saturn-state.patch) like one that
never stopped? Does today's thread stand still for a state without a fixed pause
(saturn-start.patch)?

    check-saturn.py run CHECK [RUNNER...]     compare with a built check-saturn.c
    check-saturn.py source DIR [CC [CXX]]     build it from a patched core first
    check-saturn.py rom KIND SEED FILE        write one test ROM

Each ROM is generated: an SH-2 program that polls timers, streams samples, reads
registers mid-frame, plays CD sound and talks to a 68000 program whose timers
change the sound. No third-party data. SH2 and M68K are saturn-test-sh2.s and
saturn-test-68k.s, assembled with GNU binutils for sh-elf (--big) and
m68k-linux-gnu (-m68000) at address 0. Rebuild them when a source changes."""

import os
from pathlib import Path
import random
import re
import struct
import subprocess
import sys
import tempfile

SH2 = bytes.fromhex(
    "000002000600200000000200060020000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000030200000000000000000000000000000000000000000000032a00000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "0000000000000000000000000000000000000000000000000000000000000000dd07de08ec00e000400e60e661e662e6"
    "63e67c014008d404044e442b000900090601000000004000000002b86e13afec0009212043108bfcafe7000921214310"
    "8bfcafe20009212243108bfcafdd00096010b047000943108bfaafd600096011b040000943108bfaafcf00096012b039"
    "000943108bfaafc8000943108bfdafc40009601120288b0143108bfab02a0009b0286033afb900096026210271044310"
    "8bfaafb20009602521016011b01a710243108bf8afa900090000022c000002320000023c00000246000002500000025e"
    "0000026c0000027a0000028200000298000002a62d027d042f1661d341292f066013c90188018900dd1860f661f6000b"
    "00092f062f162f26d115621272012122d01562011121d0155201112211c3113462f661f660f6002b00092f062f162f26"
    "d10c621272012122e03f220942084208312cd00b6201112411c511367002202162f661f660f6002b0009000906010000"
    "060030000600400025b0040825a0080025b0042c"
)
M68K = bytes.fromhex(
    "0000a0000000010000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000017200000172000001720000017200000172000001720000017200000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "0000000000000000000000000000000041f90010040043f8080046fc20007e002c3c1d872b4152872347001033680008"
    "00142006ef88b1862006e088e288b1862006e188b186300702401ffe45f900040000358600002011b0a900046700ffc8"
    "3229000a028100000ffe45f90010000035a9000c1800df69000e234000046000ffa648e7e020302800203140002252a9"
    "001808000006670000083169001c001808000007670000143169001e001a3206024103ff33c10010003022290018c269"
    "002066000008317c0020002c22290018024100ffe54945f90000b00035801000358710024cdf04074e73"
)

TABLE, SOUND, NOISE, END = 0x4000, 0x3F000, 0x40000, 0x80000
AGAIN, W8, W16, W32, R8, R16, R32, WAIT, POLL, COPY, COPY16 = range(11)
RAM, REG, BOX = 0x25A00000, 0x25B00000, 0x25A00800


def smpc(cmd):
    return [(W8, 0x20100063, 1, 1), (W8, 0x2010001F, cmd, 1), (WAIT, 0, 0, 3000)]


def setup(rng, irq):
    ops = [(W32, 0x25FE00A0, 0xBFBE, 1)] + smpc(7)
    ops += [
        (W16, REG + 0x400, 0x20F, 1),
        (COPY, RAM, SOUND, (len(M68K) + 3) // 4),
        (COPY, RAM + 0x40000, NOISE, 0x800),
        (W32, BOX, 0, 8),
        (W32, BOX + 4, 0, 1),
        (W32, BOX + 16, 0, 1),
        (W32, BOX + 24, 0, 1),
        (W32, BOX + 28, rng.choice([0x00F00080, 0x02FC01C0, 0x04FE00F8]), 1),
        (W16, BOX + 32, 7 if irq else 0xFFFF, 1),
        (W16, REG + 0x424, 0xC0, 1),
        (W16, REG + 0x426, 0x80, 1),
        (W16, REG + 0x418, 0x00F0, 1),
        (W16, REG + 0x41A, 0x0080, 1),
        (W16, REG + 0x41E, 0xC0, 1),
        (W16, REG + 0x42A, 0x20 if irq else 0, 1),
    ]
    for s in range(8):
        ops += slot(rng, s)
    # two notes of the effect processor: delay lines through sound RAM
    for i in range(24):
        ops.append((W16, REG + 0x800 + i * 2, rng.getrandbits(16), 1))
    for i in range(16):
        ops.append((W16, REG + 0x700 + i * 2, rng.getrandbits(16) & 0xFFF8, 1))
    for i in range(8):
        ops.append((W16, REG + 0x780 + i * 2, 0xA000 + rng.getrandbits(12), 1))
    ops.append((W16, REG + 0x402, 0x0060, 1))
    return ops + smpc(6)


def slot(rng, s):
    r = REG + s * 0x20
    sa = 0x40000 if s < 3 else rng.randrange(0x20000, 0x60000, 2)
    w = [
        (2, sa & 0xFFFF),
        (4, rng.randrange(64)),
        (6, rng.randrange(256, 4095)),
        (8, rng.getrandbits(5) << 11 | rng.getrandbits(5) << 6 | rng.randrange(20, 32)),
        (10, rng.getrandbits(14)),
        (12, rng.randrange(64)),
        (14, rng.getrandbits(16) if s == 5 else 0),
        (16, rng.choice([0, 0x800, 0x7000, 0x7800]) | rng.getrandbits(10)),
        (18, rng.getrandbits(16) & 0x7FFF if s in (4, 6) else 0),
        (20, rng.randrange(8) << 3 | rng.randrange(8)),
        (
            22,
            rng.randrange(4, 8) << 13 | rng.getrandbits(5) << 8 | rng.randrange(4, 8) << 5 | rng.getrandbits(5),
        ),
    ]
    return [(W16, r + a, v, 1) for a, v in w] + [
        (W16, r, 0x1800 | rng.randrange(1, 4) << 5 | (rng.getrandbits(1) << 4) | sa >> 16, 1)
    ]


class Play:
    def __init__(self, rng):
        self.rng = rng
        self.seq = 0

    def poll(self):
        r = self.rng
        return r.choice(
            [
                [(POLL, REG + 0x420, r.choice([0x40, 0x80, 0x400]), r.randrange(20, 4000))],
                [(R16, REG + r.choice([0x408, 0x420, 0x418, 0x42C, 0x41E]), 0, r.randrange(1, 40))],
                [(R32, BOX + 16, 0, r.randrange(1, 60))],
                [(R16, BOX + 20, 0, r.randrange(1, 60))],
            ]
        )

    def command(self):
        r = self.rng
        self.seq += 1
        reg, val = r.choice(
            [
                (r.randrange(8) * 0x20 + r.choice([0, 0xC, 0x10, 0x16]), r.getrandbits(16)),
                (0x418, r.getrandbits(11)),
                (0x400, 0x200 | r.randrange(8, 16)),
                (0x408, r.randrange(8) << 11),
            ]
        )
        return [
            (W32, BOX + 8, reg, 1),
            (W32, BOX + 12, val << 16, 1),
            (W32, BOX, self.seq, 1),
            (POLL, BOX + 6, 0xFFFF, r.randrange(1, 3000)),
        ]

    def stream(self):
        r = self.rng
        at = NOISE + r.randrange(0, 0x30000, 4)
        return r.choice(
            [
                [(COPY, RAM + 0x40000 + r.randrange(0, 0x18000, 4), at, r.randrange(16, 2048))],
                [(COPY16, RAM + 0x40000 + r.randrange(0, 0x18000, 4), at, r.randrange(16, 256))],
                # SCU DMA, level 0, now
                [
                    (W32, 0x25FE0000, 0x00000000 | at, 1),
                    (W32, 0x25FE0004, 0x05A40000 + r.randrange(0, 0x18000, 4), 1),
                    (W32, 0x25FE0008, r.randrange(4, 0x1000, 4), 1),
                    (W32, 0x25FE000C, 0x101, 1),
                    (W32, 0x25FE0014, 7, 1),
                    (W32, 0x25FE0010, 0x101, 1),
                ],
            ]
        )

    def regs(self):
        r = self.rng
        return r.choice(
            [
                slot(r, r.randrange(3, 8)),
                [(W16, REG + 0x408, r.randrange(8) << 11, 1), (R16, REG + 0x408, 0, r.randrange(1, 20))],
                [(R16, REG + r.randrange(0x600, 0x680, 2), 0, 4)],
                [(R16, REG + r.randrange(0xE80, 0xEE0, 2), 0, 4)],
                [(R8, REG + r.randrange(0x400, 0x430), 0, 2)],
                [(R32, REG + r.randrange(0, 0x100, 4), 0, 2)],
                [(W8, REG + r.randrange(8) * 0x20 + r.randrange(0x18), r.getrandbits(8), 1)],
                [(W16, REG + 0x800 + r.randrange(24) * 2, r.getrandbits(16), 1)],
                # the chip's own DMA, sound RAM to effect coefficients
                [
                    (W16, REG + 0x412, r.getrandbits(15) & ~1, 1),
                    (W16, REG + 0x414, 0x4700, 1),
                    (W16, REG + 0x416, 0x1010, 1),
                ],
                [(W16, REG + 0x422, 0x7FF, 1), (W16, REG + 0x42E, 0x7FF, 1)],
            ]
        )

    def cd(self):
        r = self.rng
        return r.choice(
            [
                [
                    (R16, 0x25890008, 0, 2),
                    (W16, 0x25890008, 0, 1),
                    (W16, 0x25890018, 0x1080, 1),
                    (W16, 0x2589001C, 150 + r.randrange(4000), 1),
                    (W16, 0x25890020, 0x0080, 1),
                    (W16, 0x25890024, 0x4000, 1),
                    (WAIT, 0, 0, 2000),
                ]
                + [(R16, 0x25890018 + i * 4, 0, 1) for i in range(4)]
            ]
            + [[(WAIT, 0, 0, r.randrange(1000, 60000))]] * 5
        )

    def power(self):
        return smpc(7) + [(WAIT, 0, 0, self.rng.randrange(100, 20000))] + smpc(6)


MIX = {
    "poll": "poll command poll wait",
    "stream": "stream stream wait command",
    "regs": "regs regs poll wait",
    "cdda": "cd regs wait command",
    "power": "power regs stream wait poll wait wait command",
    "quiet": "wait wait wait wait wait wait wait wait command",
    "request": "poll command stream regs wait",
    "all": "poll command stream regs cd wait wait",
}

FRAMES = 120
WRAP = [
    "-Wl,"
    + ",".join(f"--wrap={n}" for n in ("setM68kCounter", "setM68kDoneCounter", "ScspClock", "YabThreadStart"))
]


def rom(kind, seed):
    rng = random.Random(f"{kind} {seed}")
    play = Play(rng)
    play.wait = lambda: [(WAIT, 0, 0, rng.randrange(10, 30000))]
    head = setup(rng, kind == "request")
    body = []
    while len(body) < 4000:
        body += getattr(play, rng.choice(MIX[kind].split()))()
    body.append((AGAIN, TABLE + 16 * len(head), 0, 0))
    out = bytearray(END)
    out[: len(SH2)] = SH2
    table = b"".join(struct.pack(">4I", *o) for o in head + body)
    assert TABLE + len(table) <= SOUND
    out[TABLE : TABLE + len(table)] = table
    out[SOUND : SOUND + len(M68K)] = M68K
    out[NOISE:END] = random.Random(seed).randbytes(END - NOISE)
    return bytes(out)


def check_preview(state):
    # The test renderer has no GL framebuffer. The reserved preview follows
    # backup RAM, the two WRAMs and nine 32-bit clock and TV fields.
    at = 20
    while state[at:at + 4] != b"OTHR":
        at += 12 + struct.unpack_from("<I", state, at + 8)[0]
    at += 12 + 0x210000 + 9 * 4
    width, height = struct.unpack_from("<II", state, at)
    start = at + 8
    end = start + width * height * 4
    assert start < end <= len(state) and not any(state[start:end]), "nonempty headless preview"


def check(run):
    failed = False
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)

        def play(path, *args, **more):
            out = subprocess.run(
                [*run, str(path), *map(str, args)],
                env=os.environ | more,
                timeout=120,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            if FRAMES in args:
                heard = out.stderr.split()
                assert int(heard[0]) > 100, f"{path.name}: silent"
                play.holes = int(heard[4])
            return out.stdout.splitlines()

        for seed, kind in enumerate(MIX, 1):
            path = folder / kind
            path.write_bytes(rom(kind, seed))
            today = play(path, "step", FRAMES)
            assert len(today) == FRAMES
            # The SH-2s' interrupt can land at any moment today. Held in step it can't.
            mode = "batch-step" if kind == "request" else "batch"
            state = folder / "state"
            batch = play(path, mode, FRAMES, "save", FRAMES - 31, state)
            differ = [n for n, (a, b) in enumerate(zip(today, batch)) if a != b]
            # A new session, and the middle of a running one, go on like the one that saved.
            resumed = [play(path, mode, 30, "load", state), play(path, mode, 40, "back", 10, state)[10:]]
            lost = sum(a != b for after in resumed for a, b in zip(batch[-30:], after, strict=True))
            print(
                f"{kind}: {len(differ)} of {len(batch)} frames differ"
                + (f", first {differ[0]}" if differ else "")
                + f", {lost} of 60 after a resume"
            )
            failed |= bool(differ) or len(batch) != FRAMES or lost != 0
            if kind == "request":
                assert len(play(path, "batch", FRAMES)) == FRAMES
        # States written by one path and opened by the other.
        states, after = [], set()
        for mode in ("step", "batch"):
            play(path, mode, 31, "save", 30, folder / mode)
            states.append((folder / mode).read_bytes())
            check_preview(states[-1])
            for other in ("step", "batch"):
                after.add("\n".join(play(path, other, 30, "load", folder / mode)))
        print(
            f"save states: {len(states[0])} bytes, {'the same' if states[0] == states[1] else 'DIFFERENT'}, "
            f"{len(after)} way to go on"
        )
        failed |= states[0] != states[1] or len(after) != 1
        # A reset and a load among the frames, and a television with 50 pictures.
        for more in ({"RESET": "20"}, {"RESET": "20", "PAL": "1"}):
            rest = play(path, "follow-rest", 60, "back", 40, state, **more)[-1]
            print(f"at rest: {rest}")
            failed |= not re.fullmatch(r"moved 0 longest \d{1,4}", rest)
        # Fifty pictures a second have 882 samples each. 735, as for sixty, leave a hole in every one.
        pal = [play(path, "step", FRAMES, PAL="1")]
        holes = play.holes
        pal.append(play(path, "batch", FRAMES, "save", FRAMES - 31, state, PAL="1"))
        lost = pal[1][-30:] != play(path, "batch", 30, "load", state, PAL="1")
        print(
            f"50 Hz: {sum(a != b for a, b in zip(*pal, strict=True))} of {FRAMES} frames differ, "
            f"{holes} with a hole{', the resume too' if lost else ''}"
        )
        failed |= pal[0] != pal[1] or holes > 0 or lost
        # Parts of a state that no ROM here reaches.
        marks = play(path, "step", 0, "marks", state)
        same = marks == play(path, "step", 0, "marked", state) and all(" 45:1" in m for m in marks[1:])
        print(f"marks: {'the same' if same else 'DIFFERENT'}")
        # A state from before saturn-state.patch has no last chunk. It still loads.
        old = states[0][: states[0].rindex(b"REST")]
        state.write_bytes(old[:8] + struct.pack("<I", len(old) - 20) + old[12:])
        older = len(play(path, "batch", 30, "load", state)) == 30
        print(f"older state: {'loads' if older else 'FAILS'}")
        failed |= not same or not older
    sys.exit("FAIL" if failed else None)


def build(source, folder, cc="gcc", cxx="g++"):
    """The core without a frontend and a GPU, natively. x86 has no SH-2 recompiler."""
    src = Path(source) / "yabause/src"
    flags = (
        '-O2 -w -fPIC -D__LIBRETRO__ -DHAVE_LIBGL -DVERSION="3.4.2" -DHAVE_LROUND -DNO_CLI '
        "-DHAVE_BUILTIN_BSWAP16=1 -DHAVE_BUILTIN_BSWAP32=1 -DHAVE_C99_VARIADIC_MACROS=1 -DHAVE_FLOORF=1 "
        "-DHAVE_GETTIMEOFDAY=1 -DHAVE_STDINT_H=1 -DHAVE_SYS_TIME_H=1 -DIMPROVED_SAVESTATES "
        "-DARCH_IS_LINUX=1 -ffast-math -DHAVE_GLSYM_PRIVATE -DHAVE_SYS_PARAM_H -DHAVE_MUSASHI=1 "
        "-D_OGLES3_ -DHAVE_OPENGLES -DHAVE_OPENGLES3 -DNDEBUG"
    ).split()
    common = "libretro/libretro-common"
    flags += [f"-I{src/d}" for d in ("libretro", ".", f"{common}/include", "musashi", "libchdr/include")]
    names = (
        "osdcore bios cd-libretro cheat coffelf cs0 cs1 cs2 debug error gameinfo japmodem junzip memory "
        "movie netlink peripheral profile scspdsp scu scsp sh2cache sh2core sh2d sh2iasm sh2int smpc "
        "m68kcore m68kd vidogl yglcache ygles yglshaderes snddummy vidshared vidsoft titan/titan yabause "
        "musashi/m68kcpu musashi/m68kops musashi/m68kopnz musashi/m68kopac musashi/m68kopdm m68kmusashi "
        f"thr-rthreads {common}/rthreads/rthreads"
    ).split()
    files = [src / f"{n}.c" for n in names] + [
        src / f"{n}.cpp" for n in ("Counter", "vdp1", "vdp2", "ygl_texture")
    ]
    files.append(Path(__file__).with_name("check-saturn.c"))
    jobs, objects = [], []
    for number, file in enumerate(files):
        objects.append(f"{folder}/{number}.o")
        tool = [cxx, "-std=gnu++17"] if file.suffix == ".cpp" else [cc, "-std=gnu11"]
        if len(jobs) >= (os.cpu_count() or 1):
            assert not jobs.pop(0).wait()
        jobs.append(subprocess.Popen([*tool, *flags, "-c", str(file), "-o", objects[-1]]))
    assert not any([job.wait() for job in jobs])
    # Nothing here draws, so OpenGL and the disc image readers stay out.
    subprocess.run(
        [
            cxx,
            *objects,
            *WRAP,
            "-no-pie",
            "-Wl,--unresolved-symbols=ignore-all",
            "-lpthread",
            "-lm",
            "-o",
            f"{folder}/check",
        ],
        check=True,
    )
    return [f"{folder}/check"]


if __name__ == "__main__":
    what, *args = sys.argv[1:] or ["help"]
    if what == "rom" and len(args) == 3:
        Path(args[2]).write_bytes(rom(args[0], int(args[1])))
    elif what == "run" and args:
        check([*args[1:], args[0]])
    elif what == "source" and args:
        with tempfile.TemporaryDirectory() as folder:
            check(build(args[0], folder, *args[1:]))
    else:
        sys.exit(__doc__)
