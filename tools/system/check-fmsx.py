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


def cart(lines=192, noise=False, irq=False):
    code = bytearray.fromhex("f3 21 00 c0 36 00 23 36 00 23 36 00 23 36 b7 21 00 c0")
    for reg, val in [(0, 0x72), (1, 1), (6, 8), (7, 0xb7 if noise else 0xbe), (8, 14), (15, 0)]:
        code.extend([0x3e, reg, 0xd3, 0xa0, 0x3e, val, 0xd3, 0xa1])
    code.extend([0x3e, 0x80 if lines == 212 else 0, 0xd3, 0x99, 0x3e, 0x89, 0xd3, 0x99])
    if irq:
        # Set up a stack, enable vblank interrupts and wait in HALT.
        # The boot stub's vector jumps to the cartridge at $4100.
        code.extend(bytes.fromhex("31 00 f3 ed 56 3e 20 d3 99 3e 81 d3 99 fb 76 18 fd"))
        code = code.ljust(0xf0, b"\xff")
        code.extend(bytes.fromhex("db 99"))
    else:
        loop = 0x4010 + len(code)
        code.extend(bytes.fromhex("db 99 e6 80 28 fa"))
    # Count frames, read active-low joystick fire through PSG register
    # 14, count presses and update VDP register 7.
    code.extend(bytes.fromhex("""
        34 3e 0e d3 a0 db a2 2f e6 10 32 01 c0 28 05 23 23 34 2b 2b
        3a 02 c0 86 e6 0f d3 99 3e 87 d3 99
    """))
    if irq:
        # Switch heights every eight vblanks. Delay the change until
        # after both possible vblank lines to avoid retriggering the VDP.
        code.extend(bytes.fromhex("06 ec 10 fe 7e e6 08 07 07 07 07 d3 99 3e 89 d3 99 fb ed 4d"))
    else:
        code.extend([0xc3, loop & 255, loop >> 8])
    return b"AB\x10\x40" + bytes(12) + code.ljust(16368, b"\xff")


def check(folder, core, command):
    boot = folder / "MSX2P.ROM"
    extension = folder / "MSX2PEXT.ROM"
    rom = folder / "Test.rom"

    state = folder / "Test.state"

    def run(mode="play", warm=0, mask="pulse", reject=False, prime=False):
        args = [*command, core, rom, mode, str(warm), "240", mask]
        if mode in ("write", "read"):
            args.append(state)
        env = dict(os.environ, BIRD_CORE_RAM="0", BIRD_CORE_PAD="1", BIRD_CORE_PRIME=str(int(prime)))
        p = subprocess.run(args, cwd=folder, capture_output=True, timeout=30, env=env)
        if reject:
            assert p.returncode == 1 and b"load_game(&game)" in p.stderr, p.stderr[-400:]
            assert b"bird-loaded" not in p.stdout
            return
        assert p.returncode == 0 and b"bird-closed" in p.stdout, (p.returncode, p.stderr[-500:])
        if mode == "reload":
            assert b"bird-unloaded" in p.stdout and b"bird-reloaded" in p.stdout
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
    bios = bytearray(entry())
    bios[0x38:0x3b] = bytes.fromhex("c3 00 41")
    boot.write_bytes(bios)
    for lines, noise, irq, warm in [(192, False, False, 120), (212, True, False, 128),
                                    (212, False, True, 125)]:
        rom.write_bytes(cart(lines, noise, irq))
        idle = run(mask="0")
        live = run()
        for rows, pressed in ((idle, 0), (live, 32)):
            ram = [bytes.fromhex(r[11].decode()) for r in rows]
            # Only the cartridge writes the marker and increments the two
            # counters. The boot stub has no display, audio or input code.
            assert all(r[3] == 0xb7 for r in ram)
            assert all(b[0] == (a[0] + 1) % 256 for a, b in zip(ram, ram[1:]))
            assert ram[-1][2] == pressed
            assert all(r[1] == (16 if pressed and i % 60 < 8 else 0) for i, r in enumerate(ram))
            assert len({r[4] for r in rows[1:]}) >= 16 and all(int(r[6]) for r in rows[1:])
        assert idle[0][4] != live[0][4]
        assert [r[1:] for r in run("reload", 120)] == [r[1:] for r in live]
        reset = run("reset", 120)
        assert reset[0][11] == b"011001b7" and reset[-1][11] == b"f00020b7"

        expected = run("write", warm)
        assert run("read", warm) == run("read", warm, prime=True) == expected
        # An older writer had no mixer history. The format still has to
        # restore the cartridge, display and input without that history.
        data = bytearray(state.read_bytes())
        at = data.rindex(b"birdPSG1")
        assert len(data) == 5242880
        data[at:at+28] = bytes(28)
        state.write_bytes(data)
        assert all(a[1:5] == b[1:5] and a[11] == b[11] for a, b in zip(run("read", warm), expected))
        state.unlink()
    print("PASS fMSX boot, input to picture, vblank IRQ, reset, reload, tone and noise continuation")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    with tempfile.TemporaryDirectory(prefix="bird-msx.") as tmp:
        check(Path(tmp), Path(sys.argv[1]).resolve(), sys.argv[2:])
