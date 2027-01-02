#!/usr/bin/env python3
"""Original conformance cartridge; host fixture gate, optional local-core pixels."""
import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "conformance" / "nes-video"))
from cartridge import SCENES, cartridge
from oracle import HEIGHT, WIDTH, check_identity, expected
from adapter import run


def decode_fixture(rom, labels, scene):
    """Decode submitted fixture bytes as 2-bit tiles, attributes and OAM.

    This is an artifact cross-check, not an execution model or PPU emulator.
    """
    assert len(rom) == 16 + 16384 + 8192 and rom[:8] == b"NES\x1a\1\1\1\0"
    prg, chr_data = rom[16:16+16384], rom[16+16384:]
    assert int.from_bytes(prg[-4:-2], "little") == 0xc000
    assert prg[-6:] != bytes(6)
    def data(name, size):
        start = labels[name] - 0xc000
        return prg[start:start+size]
    tables = [b"".join(data(f"nt{n}_{p}", 256) for p in range(4)) for n in range(2)]
    palette, oam = data("palette", 32), data("objects", 256)
    def tile(bank, code, x, y):
        at = bank * 4096 + code * 16 + y
        return ((chr_data[at] >> (7 - x)) & 1) | (((chr_data[at+8] >> (7-x)) & 1) << 1)

    out = bytearray()
    for y in range(HEIGHT):
        for x in range(WIDTH):
            bx, by = (x + scene.scroll_x) % 512, (y + scene.scroll_y) % 240
            nt, bx = divmod(bx, 256)
            table = tables[nt]
            code = table[(by >> 3) * 32 + (bx >> 3)]
            attr = table[960 + (by >> 5) * 8 + (bx >> 5)]
            shift = ((by & 16) >> 2) | ((bx & 16) >> 3)
            b = tile(scene.bg_bank, code, bx & 7, by & 7) if scene.left or x >= 8 else 0
            if scene.raster and y > 48:
                b = 0
            pixel = palette[4 * ((attr >> shift) & 3) + b] if b else palette[0]
            if scene.left or x >= 8:
                h = 16 if scene.large else 8
                for iy, code, a, ix in zip(oam[0::4], oam[1::4], oam[2::4], oam[3::4]):
                    sy = y - iy - 1
                    sx = x - ix
                    if not (0 <= sx < 8 and 0 <= sy < h):
                        continue
                    if a & 64:
                        sx = 7 - sx
                    if a & 128:
                        sy = h - 1 - sy
                    bank = scene.bank
                    if scene.large:
                        bank = code & 1
                        code = (code & 254) + (sy >> 3)
                        sy &= 7
                    s = tile(bank, code, sx, sy)
                    if s:
                        if not (a & 32 and b):
                            pixel = palette[16 + (a & 3) * 4 + s]
                        break
            out.append(pixel)
    return bytes(out)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--core", type=Path, help="explicit local native libretro NES core")
    p.add_argument("--option", default=[], action="append", metavar="KEY=VALUE")
    p.add_argument("--fixture-only", action="store_true", help="verify cartridge artifacts without an emulator")
    p.add_argument("--out", type=Path, help="new directory for original ROM, PGM and checksums")
    args = p.parse_args()
    if args.core and args.fixture_only:
        p.error("choose core or fixture-only")
    options = dict(item.split("=", 1) for item in args.option)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
    mapping = ({}, {})
    for scene in SCENES:
        rom, labels = cartridge(scene)
        assert rom == cartridge(scene)[0]
        picture = expected(scene)
        assert decode_fixture(rom, labels, scene) == picture, scene.name
        assert len(set(picture)) == 25, scene.name
        if args.out:
            (args.out / (scene.name + ".nes")).write_bytes(rom)
            (args.out / (scene.name + "-indices.pgm")).write_bytes(b"P5\n256 240\n63\n" + picture)
        print(f"{scene.name}: {len(picture)} fixture pixels; ROM {hashlib.sha256(rom).hexdigest()}; "
              f"indices {hashlib.sha256(picture).hexdigest()}")
        if args.core:
            mask = (48,) if scene.raster else ()
            for _ in range(2):
                observed = run(args.core, rom, options)
                classes = check_identity(picture, observed, mask, mapping)
            checked = (HEIGHT - len(mask)) * WIDTH * 2
            print(f"{scene.name}: external core agrees at {checked} positions across two cold starts ({classes} colors)")
    if not args.core and not args.fixture_only:
        print("SKIP external NES execution: pass --core with a compatible local core")
        return 77
    return 0


if __name__ == "__main__":
    sys.exit(main())
