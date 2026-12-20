"""Exercise actual turbo pulses and stereo history. Inputs are all authored."""
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile


def nes():
    # iNES NROM-128 with battery, no console firmware. The CPU polls vblank
    # and the first controller bit, counts frames and A presses at $00..02,
    # writes a palette entry, the square wave period and a battery byte.
    header = b"NES\x1a\x01\x01\x02" + bytes(9)
    code = bytearray.fromhex("""
        78 d8 a2 ff 9a e8 86 00 86 01 86 02 8e 00 20 8e 01 20
        2c 02 20 10 fb 2c 02 20 10 fb
        a9 01 8d 15 40 a9 bf 8d 00 40 a9 08 8d 01 40
        a9 70 8d 02 40 a9 09 8d 03 40
        ad 00 60 85 03
    """)
    loop = len(code)
    code.extend(bytes.fromhex("""
        2c 02 20 10 fb e6 00
        a9 01 8d 16 40 a9 00 8d 16 40 ad 16 40 29 01 85 01
        f0 02 e6 02
        a9 3f 8d 06 20 a9 00 8d 06 20
        a5 00 18 65 02 29 3f 8d 07 20
        a9 00 8d 06 20 8d 06 20 a9 0a 8d 01 20
        a5 00 09 40 8d 02 40
        a5 00 29 1f d0 07 e6 03 a5 03 8d 00 60
    """))
    code.extend([0x4c, loop, 0x80])
    return header + code.ljust(16384-6, b"\xea") + b"\x00\x80" * 3 + bytes(8192)


def chunks(state, offset):
    i = offset + 8
    end = i + struct.unpack_from("<I", state, offset + 4)[0]
    while i < end:
        length, = struct.unpack_from("<I", state, i + 4)
        yield state[i:i + 4], i, length + 8
        i += length + 8
    assert i == end


def no_history(state):
    # Remove just S01, keeping the observer's checked capacity. Old
    # machines had the input footer but lacked the delayed samples.
    _, apu, _ = next(c for c in chunks(state, 0) if c[0] == b"APU\0")
    _, start, length = next(c for c in chunks(state, apu) if c[0] == b"S01\0")
    assert length == 136
    legacy = bytearray(state[:start] + state[start + length:] + bytes(length))
    for i in (0, apu):
        size, = struct.unpack_from("<I", legacy, i + 4)
        struct.pack_into("<I", legacy, i + 4, size - length)
    return legacy


def check(folder, core, command):
    rom = folder / "Check.nes"
    rom.write_bytes(nes())

    def run(mode, warm, state=None, mask=0x200, refused=False):
        args = [*command, core, rom, mode, str(warm), "240", str(mask)]
        if state:
            args.append(state)
        p = subprocess.run(args, cwd=folder, capture_output=True, timeout=30,
                           env=dict(os.environ, BIRD_CORE_PRIME="0", BIRD_CORE_RAM="0", BIRD_CORE_SAVE="0"))
        if refused:
            assert p.returncode == 1 and b"unserialize(state, n)" in p.stderr, p
            return
        assert p.returncode == 0 and b"bird-closed" in p.stdout, (p.returncode, p.stderr[-500:])
        rows = [line.split()[1:] for line in p.stdout.splitlines() if line.startswith(b"bird-frame ")]
        assert len(rows) == 240 and all(len(row) == 13 for row in rows)
        return rows

    idle = run("play", 120, mask=0)
    assert all(bytes.fromhex(r[11].decode())[2] == 0 for r in idle)
    phases = set()
    for warm in (120, 121, 122):
        path = folder / f"{warm}.state"
        original = run("write", warm, path)
        assert run("read", warm, path) == original
        assert len({r[4] for r in original}) > 30 and all(int(r[3]) for r in original)
        assert all(int(r[5]) == 800 and int(r[6]) for r in original)
        assert len({r[12] for r in original}) > 5
        assert all(bytes.fromhex(r[11].decode())[3] == int(r[12][:2], 16) for r in original)
        assert 30 < bytes.fromhex(original[0][11].decode())[2] < 45
        if warm == 120:
            assert original == run("play", warm)
            assert run("reset", warm)[0][11] != original[0][11]

        state = path.read_bytes()
        end = 8 + struct.unpack_from("<I", state, 4)[0]
        phases.add(state[end])
        assert end + 8 < len(state) and not any(state[end + 8:])
        path.write_bytes(no_history(state))
        old = run("read", warm, path)
        # Left samples 0..63 have no predecessor in a legacy save.
        assert original[0][8] != old[0][8]
        assert original[0][:7] == old[0][:7] and original[0][9:] == old[0][9:]
        assert original[1:] == old[1:]
        for length in (0, len(state) - 7, 0xffffffff):
            broken = bytearray(state)
            struct.pack_into("<I", broken, 4, length)
            path.write_bytes(broken)
            run("read", warm, path, refused=True)
    assert phases == {0, 1, 2}
    print("PASS Nestopia three turbo phases, guest progress, stereo, older and invalid snapshots")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    with tempfile.TemporaryDirectory(prefix="bird-nes.") as tmp:
        check(Path(tmp), Path(sys.argv[1]).resolve(), sys.argv[2:])
