"""Original offline core diagnostics. Write only into a new scratch directory."""
import argparse
from pathlib import Path
import struct


def tia():
    # 6502 reset, tone, 262 scanlines with changing background and pitch.
    code = bytearray.fromhex("78 d8 a2 ff 9a a9 00 85 80 a9 04 85 15 a9 06 85 19")
    loop = len(code)

    def lines(n):
        # LDX #n / STA WSYNC / DEX / BNE
        code.extend([0xa2, n, 0x85, 0x02, 0xca, 0xd0, 0xfb])

    code.extend(bytes.fromhex("a9 02 85 01 85 00"))
    lines(3)
    code.extend(bytes.fromhex("a9 00 85 00"))
    lines(37)
    code.extend(bytes.fromhex("a9 00 85 01 e6 80 a5 80 85 09 85 17"))
    lines(192)
    code.extend(bytes.fromhex("a9 02 85 01"))
    lines(30)
    code.extend([0x4c, loop, 0xf0])
    return code.ljust(4090, b"\xea") + b"\x00\xf0" * 3


def maria():
    # Map at $8000. Enable DMA only after setting the display list pointer.
    # Each 16-line zone references the empty list at $8200. Cycle the border.
    image = bytearray(32768)
    code = bytes.fromhex("78 d8 a9 07 85 01 a9 81 85 2c a9 00 85 30 a9 40 85 3c "
                         "a2 00 e8 86 20 85 24 4c 14 80")
    image[:len(code)] = code
    image[256:316] = bytes.fromhex("0f 82 00") * 20
    image[-6:] = b"\x00\x80" * 3
    return image


def spectrum():
    # 48K SNA. SP $9000 holds PC $8000. Step the border and speaker on IRQ.
    image = bytearray(27 + 49152)
    image[19] = 4
    image[23:26] = bytes.fromhex("00 90 01")
    image[27 + 16384:27 + 16394] = bytes.fromhex("fb 76 3c d3 fe 18 f9 00 00 00")
    image[27 + 20480:27 + 20482] = b"\x00\x80"
    return image


def tic(program):
    return struct.pack("<BHB", 5, len(program), 0) + program


def tic80_active():
    # Original volatile motion/input/PSG fixture. TIC-80's bank-zero chunk
    # types, sizes and little-endian sample fields match pinned 7020500a.
    # Explicit palette and wave avoid relying on the core's default assets.
    def chunk(kind, data):
        return struct.pack("<BHB", kind, len(data), 0) + data

    palette = bytes(v for i in range(16) for v in (i * 17,) * 3) * 2
    triangle = tuple(range(16)) + tuple(range(15, -1, -1))
    waveform = bytes(a | b << 4 for a, b in zip(triangle[::2], triangle[1::2]))
    # Each 30-step SFX sample has two bytes per step: attenuation/wave,
    # then chord/pitch; two settings bytes and four loop bytes follow.
    # Wave zero, attenuation 4 (nonzero actual volume 11), C-4/speed 0,
    # both stereo outputs enabled, and no loops. Supply the full banks.
    sample = b"\x04\x00" * 30 + b"\x04\x00" + bytes(4)
    assert len(waveform) == 16 and len(sample) == 66
    program = b"""t=0
progress=0
function TIC()
 if btn(4) or btn(5) then progress=(progress+1)%200 end
 if t%24==0 then sfx(0,48+progress%12+math.floor(t/24)%4,30,0,9,0) end
 cls(0)
 rect(t%232,20,8,8,11)
 rect(8,80,progress+1,8,9)
 t=t+1
end
"""
    return (chunk(12, palette) + chunk(10, waveform + bytes(15 * 16))
            + chunk(9, sample + bytes(63 * 66)) + tic(program))


def fake08_active():
    # Original triangle melody; each complete P8 SFX row has four
    # two-digit header fields and 32 five-digit note fields.
    pitches = (48, 52, 55, 60, 55, 52, 48, 43) * 4
    sfx = "00040000" + "".join(f"{pitch:02x}060" for pitch in pitches)
    assert len(sfx) == 168
    return b"""pico-8 cartridge // http://www.pico-8.com
version 32
__lua__
t=0
x=20
progress=0
held=false
function _init()
 cartdata("birdcontinuity")
 progress=dget(0)%120
 sfx(0,0)
end
function _update()
 t=(t+1)%120
 if btn(0) then x=(x+119)%120 end
 if btn(1) then x=(x+1)%120 end
 local down=btn(4)
 if down and not held then
  progress=(progress+1)%120
  dset(0,progress)
  sfx(0,0)
 end
 held=down
 if t%30==0 then sfx(0,0) end
end
function _draw()
 cls(0)
 rectfill(t,0,t+7,7,11)
 rectfill(x,40,x+7,47,12)
 rectfill(0,80,progress,84,9)
end
__sfx__
""" + (sfx + "\n").encode("ascii")


def generate(root, active_fantasy=False, active_tic80=False):
    root.mkdir()
    (root / "Test.a26").write_bytes(tia())
    (root / "Test.scan.bin").write_bytes(maria())
    (root / "Test.sna").write_bytes(spectrum())
    # MSX cartridge entry at $4010, write VDP color register 7.
    (root / "Test.rom").write_bytes(b"AB\x10\x40" + bytes(12) + bytes.fromhex(
        "f3 06 00 05 78 d3 99 3e 87 d3 99 0e 00 0d 20 fd 18 f1").ljust(16368, b"\xff"))
    # C64 BASIC SYS 2061, increment border at raster line zero.
    (root / "Test.prg").write_bytes(bytes.fromhex(
        "01 08 0b 08 0a 00 9e 32 30 36 31 00 00 00 ad 12 d0 d0 fb ee 20 d0 ad 12 d0 f0 fb 4c 0d 08"))
    (root / "Test.p8").write_bytes(b"""pico-8 cartridge // http://www.pico-8.com
version 32
__lua__
t=0
function _update()
 t=t+1
end
function _draw()
 cls(0)
 rectfill(t%120,40,t%120+7,47,11)
end
""")
    # Same visual sequence. Only the second keeps the counter in persistent RAM.
    (root / "Test.tic").write_bytes(tic(
        b"t=0\nfunction TIC() t=t+1 cls(0) rect(t%220,40,8,8,11) end\n"))
    (root / "Test.saved.tic").write_bytes(tic(
        b"function TIC() local t=pmem(0)+1 pmem(0,t) cls(0) rect(t%220,40,8,8,11) end\n"))
    if active_fantasy:
        (root / "Test.active.p8").write_bytes(fake08_active())
    if active_tic80:
        (root / "Test.active.tic").write_bytes(tic80_active())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--active-fantasy", action="store_true",
                        help="also write the original input/audio/progress Fantasy cart")
    parser.add_argument("--active-tic80", action="store_true",
                        help="also write the original volatile input/audio TIC-80 cart")
    args = parser.parse_args()
    generate(args.directory, args.active_fantasy, args.active_tic80)
