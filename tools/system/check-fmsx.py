"""fMSX libretro gate using an original Z80 boot stub and cartridge."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def entry():
    # Configure the PPI, cartridge in slot 1 at $4000, RAM in
    # slot 3-2 at $c000. Jump to a fixed, authored test entry.
    return bytes.fromhex("f3 3e 82 d3 ab 3e c4 d3 a8 3e 80 32 ff ff c3 10 40").ljust(0x8000, b'\xff')


def cart(lines=192):
    code = bytearray.fromhex("f3 21 00 c0 36 00 23 36 00 23 36 00 23 36 b7 21 00 c0")
    for reg, val in [(0, 0x72), (1, 1), (7, 0xbe), (8, 14), (15, 0)]:
        code.extend([0x3e, reg, 0xd3, 0xa0, 0x3e, val, 0xd3, 0xa1])
    code.extend([0x3e, 0x80 if lines == 212 else 0, 0xd3, 0x99, 0x3e, 0x89, 0xd3, 0x99])
    loop = 0x4010 + len(code)
    # Wait for vblank, count frames, read active-low joystick fire
    # through PSG register 14, count presses and update VDP register 7.
    code.extend(bytes.fromhex("""
        db 99 e6 80 28 fa 34
        3e 0e d3 a0 db a2 2f e6 10 32 01 c0 28 05 23 23 34 2b 2b
        3a 02 c0 86 e6 0f d3 99 3e 87 d3 99
    """))
    code.extend([0xc3, loop & 255, loop >> 8])
    return b"AB\x10\x40" + bytes(12) + code.ljust(16368, b"\xff")


def check(folder, core, command):
    boot = folder / "MSX2P.ROM"
    extension = folder / "MSX2PEXT.ROM"
    rom = folder / "Test.rom"

    def run(mode="play", warm=0, mask="pulse", reject=False):
        args = [*command, core, rom, mode, str(warm), "240", mask]
        env = dict(os.environ, BIRD_CORE_RAM="0", BIRD_CORE_PAD="1")
        p = subprocess.run(args, cwd=folder, capture_output=True, timeout=30, env=env)
        if reject:
            assert p.returncode == 1 and b"load_game(&game)" in p.stderr, p.stderr[-400:]
            assert b"bird-loaded" not in p.stdout
            return
        assert p.returncode == 0 and b"bird-closed" in p.stdout, (p.returncode, p.stderr[-500:])
        rows = [l.split()[1:] for l in p.stdout.splitlines() if l.startswith(b"bird-frame ")]
        assert len(rows) == 240 and all(len(row) == 13 for row in rows)
        return rows

    rom.write_bytes(cart())
    run(reject=True)
    boot.write_bytes(entry())
    run(reject=True)
    extension.write_bytes(bytes(0x4000))
    boot.write_bytes(entry()[:100])
    run(reject=True)
    boot.write_bytes(entry())
    rom.unlink()
    run(reject=True)
    for broken in (b"", b"AB\x10\x40", bytes(16384)):
        rom.write_bytes(broken)
        run(reject=True)
    for lines in (192, 212):
        rom.write_bytes(cart(lines))
        idle = run(mask="0")
        live = run()
        for rows, pressed in ((idle, 0), (live, 32)):
            ram = [bytes.fromhex(r[11].decode()) for r in rows]
            # Only the cartridge writes the marker and increments the two
            # counters. The boot stub has no display, audio or input code.
            assert all(r[3] == 0xb7 for r in ram)
            assert all(b[0] == (a[0] + 1) % 256 for a, b in zip(ram, ram[1:]))
            assert ram[-1][2] == pressed
            assert len({r[4] for r in rows[1:]}) >= 16 and all(int(r[6]) for r in rows[1:])
        assert any(a[4] != b[4] for a, b in zip(idle, live))
    print("PASS fMSX boot refusal, cartridge counters, VDP, PSG and joystick")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    with tempfile.TemporaryDirectory(prefix="bird-msx.") as tmp:
        check(Path(tmp), Path(sys.argv[1]).resolve(), sys.argv[2:])
