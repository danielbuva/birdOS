"""A resumed game continues with the same pictures and samples. Inputs are all authored.

check-continuity.py stella|fuse|gearsystem|genesis_plus_gx|beetle_pce_fast|gambatte CORE OBSERVE...

check-continuity.py --compat gearsystem|genesis_plus_gx|beetle_pce_fast|gambatte PINNED PATCHED OBSERVE...

The optional compatibility run only writes and reads states produced by the
actual paired cores. No state is reconstructed or edited. Run the same normal
content, observer, ABI and option defaults with both builds. A clean explicit
older-reader refusal is counted separately from a successful continuation.

The pinned cores saved the machine but not the sound still on its way to the
speaker, and Gearsystem not even the sound chip, so a resumed game played
different samples from the one that saved. The recipe appends what is missing
as a tagged block. Older states have no tag and load as before.
"""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

# The lab's games sit beside this recipe in the repository and in /tools in the container.
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "a53"), "/tools/a53"]
import frame_roms

TAGS = {"stella": b"birdTIA1", "fuse": b"birdZXS1"}


def tia():
    # 6502 reset, two tones, 262 scanlines with changing background, pitch
    # and volume, so both channels and the picture move every frame.
    code = bytearray.fromhex("78 d8 a2 ff 9a a9 00 85 80 a9 04 85 15 a9 0c 85 16 a9 06 85 19 85 1a")
    loop = len(code)

    def lines(n):
        # LDX #n / STA WSYNC / DEX / BNE
        code.extend([0xa2, n, 0x85, 0x02, 0xca, 0xd0, 0xfb])

    code.extend(bytes.fromhex("a9 02 85 01 85 00"))
    lines(3)
    code.extend(bytes.fromhex("a9 00 85 00"))
    lines(37)
    # INC $80, background and AUDF0 from it, AUDF1 and AUDV1 from it / 4.
    code.extend(bytes.fromhex("a9 00 85 01 e6 80 a5 80 85 09 85 17 4a 4a 85 18 85 1a"))
    lines(192)
    code.extend(bytes.fromhex("a9 02 85 01"))
    lines(30)
    code.extend([0x4c, loop, 0xf0])
    return code.ljust(4090, b"\xea") + b"\x00\xf0" * 3


def ay(reg, value=None):
    # LD BC,$FFFD / LD A,reg / OUT (C),A / LD B,$BF / LD A,value or E / OUT (C),A
    load = bytes([0x3e, value]) if value is not None else b"\x7b"
    return bytes.fromhex(f"01 fd ff 3e {reg:02x} ed 79 06 bf") + load + b"\xed\x79"


def spectrum128():
    # Version 3 .z80 for a Spectrum 128K, 48K BASIC ROM paged in, IM 1 at SP
    # $9000. (A 128K .sna means a Pentagon.) On every interrupt the program
    # steps tone A and C periods and the border, keeps noise and an envelope
    # on B and toggles the beeper: AY tone, noise, envelope and beeper play.
    code = bytearray()
    code += ay(7, 0b00101000)              # tones A, B, C and noise B on
    code += ay(6, 5) + ay(8, 15) + ay(9, 0x10) + ay(10, 9)
    code += ay(11, 0x40) + ay(12, 0) + ay(13, 0x0e)
    code += bytes.fromhex("1e 20")         # LD E,$20
    loop = 0x8000 + len(code)
    code += bytes.fromhex("fb 76 1c")      # EI / HALT / INC E
    code += ay(0) + ay(4) + ay(1, 0) + ay(5, 1)
    code += bytes.fromhex("7b e6 17 d3 fe")  # LD A,E / AND $17 / OUT ($FE),A
    code += bytes([0xc3, loop & 0xff, loop >> 8])
    header = bytearray(30)
    struct.pack_into("<H", header, 8, 0x9000)  # SP; PC 0 means version 2 or 3
    header[29] = 1                         # IM 1, interrupts off until EI
    extra = bytearray(54)
    struct.pack_into("<HBB", extra, 0, 0x8000, 4, 0x10)  # PC, 128K, $7FFD
    banks = {n: bytearray(16384) for n in range(8)}
    banks[2][:len(code)] = code
    blocks = b"".join(struct.pack("<HB", 0xffff, 3 + n) + bytes(data) for n, data in banks.items())
    return bytes(header) + struct.pack("<H", len(extra)) + bytes(extra) + blocks


def sega(game_gear):
    # Z80 reset, IM 1, SP, then the video chip's registers. Held notes on all
    # four PSG channels, and on two of the Master System's FM unit. Each frame
    # changes the background. Every 64 frames one note moves, so the music is
    # wrong for a long time if a state forgets the chip.
    def out(port, *values):
        return b"".join(bytes([0x3e, v, 0xd3, port]) for v in values)

    code = bytearray.fromhex("f3 ed 56 31 f0 df 1e 01")
    for reg, value in enumerate((0x06, 0xe0, 0xff, 0xff, 0xff, 0xff, 0xff, 0, 0, 0, 0xff)):
        code += out(0xbf, value, 0x80 | reg)
    code += out(0x7f, 0x8e, 0x0f, 0x92, 0xab, 0x15, 0xb4, 0xc5, 0x20, 0xd3, 0xe7, 0xf5)
    if game_gear:
        code += out(0x06, 0x9d)
    else:
        code += out(0xf2, 3)                # both chips, on a Japanese console too
        for reg, value in ((0x30, 0x33), (0x10, 0x80), (0x20, 0x15), (0x31, 0x52), (0x11, 0xc0), (0x21, 0x17)):
            code += out(0xf0, reg) + out(0xf1, value)
    loop = len(code)
    code += bytes.fromhex("db bf 07 30 fb 1c") + out(0xbf, 0, 0xc0)     # IN A / RLCA / JR NC / INC E
    code += bytes.fromhex("7b d3 be") + (bytes.fromhex("1f d3 be") if game_gear else b"")
    code += bytes.fromhex("7b e6 3f c2") + struct.pack("<H", loop)      # every 64 frames
    code += bytes.fromhex("7b 07 07 e6 0f f6 80 d3 7f c3") + struct.pack("<H", loop)
    return bytes(code).ljust(32768, b"\0")


def color():
    # The Game Boy lab game as a Game Boy Color cartridge, with four colors and
    # the processor at double speed before it starts.
    data = bytearray(frame_roms.rom("gb"))
    assert data[0x101] == 0xc3 and data[0x7f00:] == b"\xff" * 256
    start = b"".join(bytes([0x3e, value, 0xe0, port]) for port, value in (
        (0x68, 0x80), *((0x69, n) for n in (0xff, 0x7f, 0xe0, 3, 0x1f, 0, 0, 0)),
        (0, 0x30), (0x4d, 1))) + b"\x10\0" + data[0x101:0x104]
    data[0x7f00:0x7f00 + len(start)] = start
    data[0x102:0x104] = 0x00, 0x7f
    data[0x143] = 0x80
    data[0x14d] = -sum(data[0x134:0x14d]) - 25 & 255
    return bytes(data)


def trailing(tag, tail=0, same_size=False):
    # values, their length, the tag, then `tail` bytes the pinned build ends with
    def cut(state):
        end = len(state) - tail
        assert state[end - 8:end] == tag, "no continuity tag"
        length, = struct.unpack_from("<I", state, end - 12)
        start = end - 12 - length
        return start, end - 12, end - 12, state[:start] + bytes(end - start if same_size else 0) + state[end:]
    return cut


def section(state):
    # The last of Beetle's sections, a 32-byte name, its size and one value with
    # its own name and size. The header holds the length of the whole state.
    start = state.rindex(b"BIRDSND1".ljust(32, b"\0"))
    older = bytearray(state[:start])
    struct.pack_into("<I", older, 20, start)
    return start + 36 + 1 + state[start + 36] + 4, len(state), start + 32, bytes(older)


def field(state):
    # One more of Gambatte's fields: a label, three bytes of length, the values.
    start = state.rindex(b"birdGBC1\0")
    return start + 12, len(state), start + 9, state[:start]


# For the cores that append to a state of the pinned build: where the values start
# and end, where their length is, and the state as the pinned build makes it. Then
# whether the picture survives that older state, and the games.
BLOCKS = {
    "gearsystem": (trailing(b"birdSMS1", 8), True, lambda: (
        ("Check.sms", sega(False)), ("Check.gg", sega(True)))),
    # Its states have one size and end in unused space.
    "genesis_plus_gx": (trailing(b"birdGEN1", same_size=True), False, lambda: (
        ("Check.md", frame_roms.rom("md")), ("Check.sms", sega(False)), ("Check.gg", sega(True)))),
    "beetle_pce_fast": (section, True, lambda: (("Check.pce", frame_roms.rom("pce")),)),
    "gambatte": (field, True, lambda: (("Check.gb", frame_roms.rom("gb")), ("Check.gbc", color()))),
}


def blocks(kind, folder, core, command):
    cut, same_picture, games = BLOCKS[kind]
    for name, data in games():
        rom = folder / name
        rom.write_bytes(data)
        for warm in (120, 121):
            path = folder / f"{name}.{warm}.state"
            original = observe(command, core, rom, folder, "write", warm, path)
            assert observe(command, core, rom, folder, "read", warm, path) == original
            assert len({r[4] for r in original}) >= 8, "the picture should move"
            assert len({r[7] for r in original}) > 30 and all(int(r[6]) for r in original), "sound should play"
            assert original == observe(command, core, rom, folder, "play", warm)

            state = path.read_bytes()
            start, end, size, older = cut(state)
            path.write_bytes(older)
            old = observe(command, core, rom, folder, "read", warm, path)
            assert picture(old) == picture(original) or not same_picture
            assert old != original, "the block should be what carries the sound"

            for broken in (
                state[:-1], state[1:], older[:-1], older[1:], state[-1000:], state[-8:], state + b"\0",
                state[:size] + b"\3\0\0" + state[size + 3:],
                state[:start] + b"\xff" * (end - start) + state[end:],
            ):
                path.write_bytes(broken)
                observe(command, core, rom, folder, "read", warm, path, refused=True)


def split(state, tag):
    assert state[-8:] == tag, "no continuity footer"
    length, = struct.unpack_from("<I", state, len(state) - 12)
    return len(state) - 12 - length, length


def picture(rows):
    return [r[:5] for r in rows]


def normal_compat_refusal(process):
    # An older receiver may decline a genuine newer state. Only the observer's
    # explicit unserialize check after normal initialization counts. This says
    # nothing about the receiver's in-memory machine after the refused call.
    failed = b"failed: unserialize(state, n)"
    errors = process.stderr.splitlines()
    if (process.returncode != 1 or not errors or errors[-1] != failed or
            sum(line.startswith(b"failed:") for line in errors) != 1):
        return False
    lines = process.stdout.splitlines()
    if any(line.startswith((b"bird-frame", b"bird-closed")) for line in lines):
        return False
    bound = [i for i, line in enumerate(lines) if line == b"bird-bound"]
    init = [i for i, line in enumerate(lines) if line == b"bird-init"]
    loaded = [i for i, line in enumerate(lines) if line.startswith(b"bird-loaded ")]
    return (len(bound) == len(init) == len(loaded) == 1 and
            bound[0] < init[0] < loaded[0] and len(lines[loaded[0]].split()) == 5)


def observe(command, core, rom, folder, mode, warm, state=None, refused=False,
            *, allow_compat_refusal=False):
    assert not allow_compat_refusal or (mode == "read" and state is not None and not refused)
    args = [*command, core, rom, mode, str(warm), "240", "0"]
    if state:
        args.append(state)
    env = {k: v for k, v in os.environ.items() if k not in ("BIRD_CORE_RAM", "BIRD_CORE_SAVE")}
    p = subprocess.run(args, cwd=folder, capture_output=True, timeout=60,
                       env=dict(env, BIRD_CORE_PRIME="0"))
    if refused:
        assert p.returncode == 1 and b"unserialize(state, n)" in p.stderr, p
        return None
    if allow_compat_refusal and normal_compat_refusal(p):
        return None
    assert p.returncode == 0 and b"bird-closed" in p.stdout, (p.returncode, p.stderr[-500:])
    rows = [line.split()[1:] for line in p.stdout.splitlines() if line.startswith(b"bird-frame ")]
    assert len(rows) == 240 and all(len(row) == 13 for row in rows)
    return rows


def compatibility(kind, folder, pinned, patched, command):
    """Observe normal cross-version loads, not bit-exact legacy audio claims."""
    assert pinned != patched, "use two independent builds"
    _, _, games = BLOCKS[kind]
    refusals = 0

    def measure(actual, control):
        return (sum(a[:5] == b[:5] for a, b in zip(actual, control)),
                sum(a[5:] == b[5:] for a, b in zip(actual, control)))

    def report(label, actual, plain, reference):
        pv, pa = measure(actual, plain)
        rv, ra = measure(actual, reference)
        print(f"{label}: picture/audio vs play {pv}/{pa} of 240; "
              f"vs writer or same-version read {rv}/{ra} of 240; "
              f"moving pictures {len({row[4] for row in actual})}; "
              f"audible frames {sum(int(row[6]) > 0 for row in actual)}", flush=True)

    for name, data in games():
        rom = folder / name
        rom.write_bytes(data)
        for warm in (120, 121):
            with tempfile.TemporaryDirectory(dir=folder, prefix=f"{name}.{warm}.") as tmp:
                work = Path(tmp)
                states, plain, saved, restored = {}, {}, {}, {}
                def run(core, mode, state=None, *, allow_compat_refusal=False):
                    # Reset ancillary files and process state on every call.
                    with tempfile.TemporaryDirectory(dir=work) as trial:
                        return observe(command, core, rom, Path(trial), mode, warm, state,
                                       allow_compat_refusal=allow_compat_refusal)

                builds = {"pinned": pinned, "patched": patched}
                for version, core in builds.items():
                    state = work / f"{version}.state"
                    plain[version] = run(core, "play")
                    assert len({row[4] for row in plain[version]}) >= 8
                    assert len({row[7] for row in plain[version]}) > 30
                    assert all(int(row[6]) for row in plain[version])
                    saved[version] = run(core, "write", state)
                    before = state.read_bytes()
                    states[version] = (state, hashlib.sha256(before).hexdigest(), len(before))
                    restored[version] = run(core, "read", state)
                    assert state.read_bytes() == before
                    report(f"{kind} {name} {warm} {version} write",
                           saved[version], plain[version], plain[version])
                    report(f"{kind} {name} {warm} {version} read",
                           restored[version], plain[version], saved[version])
                assert plain["patched"] == saved["patched"] == restored["patched"], (
                    "the patched same-version continuity control did not match")

                for writer, reader in (("pinned", "patched"), ("patched", "pinned")):
                    state, digest, size = states[writer]
                    before = state.read_bytes()
                    assert len(before) == size and hashlib.sha256(before).hexdigest() == digest
                    label = f"{kind} {name} {warm} {writer}->{reader}"
                    print(f"{label}: generated state {size} bytes SHA-256 {digest}", flush=True)
                    older_receiver = writer == "patched" and reader == "pinned"
                    actual = run(builds[reader], "read", state,
                                 allow_compat_refusal=older_receiver)
                    assert state.read_bytes() == before
                    if actual is None:
                        assert older_receiver
                        refusals += 1
                        print(f"{label}: explicit older-reader refusal; generated state unchanged; "
                              "no continuation observed", flush=True)
                    else:
                        report(label, actual, plain[writer], restored[reader])
    return refusals


def check(kind, folder, core, command):
    rom = folder / ("Check.a26" if kind == "stella" else "Check.z80")
    rom.write_bytes(tia() if kind == "stella" else spectrum128())
    tag = TAGS[kind]
    pad = b"\x00" if kind == "stella" else b"\xff"

    def run(mode, warm, state=None, refused=False):
        return observe(command, core, rom, folder, mode, warm, state, refused)

    for warm in (120, 121, 122):
        path = folder / f"{warm}.state"
        original = run("write", warm, path)
        # Every picture, sample count and sample digest matches.
        assert run("read", warm, path) == original
        assert len({r[4] for r in original}) >= 8, "the picture should move"
        assert len({r[7] for r in original}) > 30 and all(int(r[6]) for r in original), "sound should play"
        if warm == 120:
            assert original == run("play", warm)
            assert run("reset", warm) != original

        state = path.read_bytes()
        start, length = split(state, tag)
        assert length > 16

        # An older state, without the block, still loads. The picture
        # continues; the samples in flight start over as they used to.
        legacy = state[:start] + pad * (len(state) - start)
        path.write_bytes(legacy)
        old = run("read", warm, path)
        assert picture(old) == picture(original)
        assert old != original, "the block should be what carries the sound"

        # A damaged footer or block is refused before the machine changes.
        for broken in (
            state[:-12] + struct.pack("<I", len(state)) + tag,
            state[:-12] + struct.pack("<I", 3) + tag,
            state[:start] + b"\xff" * 4 + state[start + 4:],
        ):
            path.write_bytes(broken)
            run("read", warm, path, refused=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    if sys.argv[1] == "--compat":
        if len(sys.argv) < 6 or sys.argv[2] not in BLOCKS:
            raise SystemExit("--compat KIND PINNED PATCHED OBSERVE...")
        kind = sys.argv[2]
        pinned, patched = (Path(arg).resolve(strict=True) for arg in sys.argv[3:5])
        hashes = [hashlib.sha256(path.read_bytes()).hexdigest() for path in (pinned, patched)]
        assert hashes[0] != hashes[1], "use two different core builds"
        print(f"{kind} core SHA-256 pinned={hashes[0]} patched={hashes[1]}", flush=True)
        with tempfile.TemporaryDirectory(prefix=f"bird-compat-{kind}.") as tmp:
            refusals = compatibility(kind, Path(tmp), pinned, patched, sys.argv[5:])
        print(f"{kind}: normal cross-version checks completed; explicit older-reader refusals={refusals}; "
              "compare continuity counts above")
        raise SystemExit(0)
    kind = sys.argv[1]
    with tempfile.TemporaryDirectory(prefix=f"bird-{kind}.") as tmp:
        (check if kind in TAGS else blocks)(kind, Path(tmp), Path(sys.argv[2]).resolve(), sys.argv[3:])
    print(f"PASS {kind} resumes with the same pictures and samples; older states load, damaged ones are refused")
