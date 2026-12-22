"""No game file may end Snes9x while it loads. Inputs are all authored.

check-snes9x.py CORE OBSERVE...

The files are made from the authored cartridge of the frame tools. A title one letter
too long runs into the map byte, and the pinned core then took a small game for the
two halves of a 6 MB one. It must play like the same game with a good title. Images
that really are interleaved must still be put in order and play the same.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

# The tools' folder on the host, then in the build container.
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "a53"), "/tools/a53"]
import frame_roms

MAP, SRAM, HALF, BANK, BIG = 0x7fd5, 0x7fd8, 0x8000, 0x10000, 0x400000


def interleave(data):
    """The order S9xDeinterleaveType1 undoes: every upper half, then every lower one."""
    halves = [data[i:i + HALF] for i in range(0, len(data), HALF)]
    return b"".join(halves[1::2] + halves[::2])


def hirom(cart, size, mode, at=0):
    """The program in the upper half of a bank, with every other block different."""
    data = bytearray(b"".join(bytes([i & 255, i >> 8]) * (HALF // 2) for i in range(size // HALF)))
    cart = bytearray(cart)
    cart[MAP] = mode
    data[at + HALF:at + BANK] = cart
    if at:
        data[HALF:BANK] = cart
    return bytes(data)


def small(cart, size, **header):
    data = bytearray(cart.ljust(size, b"\0"))
    for name, value in header.items():
        data[{"mode": MAP, "sram": SRAM}[name]] = value
    return bytes(data)


def same(cart):
    """Files that must play exactly like the plain cartridge."""
    plain = small(cart, 0x60000)
    long_title = small(cart, 0x60000, mode=0x35)   # a title that ends in 5
    hi, hi4 = hirom(cart, 0x60000, 0x21), hirom(cart, BIG, 0x31)
    ex6, ex8 = hirom(cart, 0x600000, 0x35, BIG), hirom(cart, 0x800000, 0x35, BIG)
    return {
        "headered": bytes(512) + plain,
        "title": long_title, "title-headered": bytes(512) + long_title,
        "title-32k": small(cart, HALF, mode=0x25), "title-4m": small(cart, BIG, mode=0x35),
        "hirom": hi, "hirom-interleaved": interleave(hi),
        "hirom-interleaved-headered": bytes(512) + interleave(hi),
        "hirom4": hi4, "hirom4-interleaved": interleave(hi4),
        "exhirom6": ex6, "exhirom6-interleaved": interleave(ex6[:BIG]) + interleave(ex6[BIG:]),
        "exhirom8": ex8, "exhirom8-interleaved": interleave(ex8[:BIG]) + interleave(ex8[BIG:]),
    }


def harmless(cart):
    """Files that only have to load, or be refused, without ending the program."""
    # clc, xce, lda #$55, sta $FF7FFF, bra: the last byte of the largest save chip
    save = bytearray(cart)
    save[:11] = bytes.fromhex("78 18 fb a9 55 8f ff 7f ff 80 fe")
    save[0x7ffc:0x7ffe] = b"\x00\x80"
    return {
        "one-byte": b"\0", "header-half": bytes(200), "header-only": bytes(512),
        # Interleaved by its map byte, with more blocks than the pinned table held.
        "12m": hirom(cart, 0xc00000, 0x20), "too-big": bytes(0xc08000),
        **{f"save-{n}": small(save, HALF, sram=n) for n in (10, 14, 22, 255)},
    }


def play(command, core, folder, name, data, frames):
    rom = folder / f"{name}.sfc"
    rom.write_bytes(data)
    env = {k: v for k, v in os.environ.items() if not k.startswith("BIRD_CORE_")}
    p = subprocess.run([*command, core, rom, "play", "0", str(frames), "0"], cwd=folder,
                       capture_output=True, timeout=60, env=env)
    rom.unlink()
    if p.returncode == 1 and b"load_game(&game)" in p.stderr:
        return None
    assert p.returncode == 0 and b"bird-closed" in p.stdout, (name, p.returncode, p.stderr[-500:])
    return [line.split()[1:] for line in p.stdout.splitlines() if line.startswith(b"bird-frame ")]


def check(folder, core, command):
    cart = (Path(frame_roms.write(folder)["snes"])).read_bytes()
    plain = play(command, core, folder, "plain", small(cart, 0x60000), 120)
    assert len({r[4] for r in plain}) > 30 and any(int(r[6]) for r in plain), "the game should move and sound"
    wrong = []
    for name, data in same(cart).items():
        try:
            if play(command, core, folder, name, data, 120) != plain:
                wrong.append(f"{name} plays differently")
        except AssertionError as e:
            wrong.append(f"{name} stopped: {e}")
    for name, data in harmless(cart).items():
        try:
            play(command, core, folder, name, data, 3)
        except AssertionError as e:
            wrong.append(f"{name} stopped: {e}")
    assert not wrong, "\n".join(wrong)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    with tempfile.TemporaryDirectory(prefix="bird-snes9x.") as tmp:
        check(Path(tmp), Path(sys.argv[1]).resolve(), sys.argv[2:])
    print("PASS Snes9x puts interleaved games in order, plays one with a title too long, and no file ends it")
