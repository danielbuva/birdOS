# SPDX-License-Identifier: CC0-1.0
"""Original two-button HuCard controller reader; no saved data or firmware."""
from pathlib import Path
import importlib.util
import os
import sys

source = Path(os.environ.get("BIRD_CA7_EMITTER",
    Path(__file__).resolve().parents[1] / "ca7-video" / "build.py"))
spec = importlib.util.spec_from_file_location("ca7_emitter", source)
emitter = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = emitter
spec.loader.exec_module(emitter)


def build():
    p = emitter.Program()
    # SEI; CLD; CSH; MPR0=I/O MPR1=work RAM; SP=$ff.
    p.emit(0x78,0xd8,0xd4,0xa9,0xff,0x53,1,0xa9,0xf8,0x53,2,0xa2,0xff,0x9a)
    p.store(0x1402,7)
    p.store(0x0c01,0)
    p.reg(5,0)
    p.store(0x0400,0)
    p.store(0x0402,0); p.store(0x0403,0)
    p.transfer(0x0404,emitter.words([0,511]+[0]*510))
    p.reg(9,0)
    p.reg(10,0x0202); p.reg(11,0x041f)
    p.reg(12,0x1702); p.reg(13,223); p.reg(14,0x000c)
    # Each key gets a distinct tile, repeated in all BAT rows.
    row=[0x100]*32
    row[7:15]=range(0x102,0x10a)
    row[17]=0x101
    p.vram(0,row*32)
    # black 0x100; white reference 0x101; eight initially black key tiles
    p.vram(0x1000,[0]*16+[0xff]*8+[0]*8+[0]*128)
    p.reg(7,0); p.reg(8,0)
    p.reg(5,0x88)  # BG & vblank status source; CPU IRQs stay masked
    loop = emitter.ORIGIN + len(p.code)
    # A VDC status read clears the sampled event, wait for vblank bit 5.
    p.emit(0xad,0,0,0x29,0x20,0xf0,0xf9)
    # Standard SEL-high brief CLR pulse; CLR always low for sampling.
    p.store(0x1000,1); p.store(0x1000,3); p.store(0x1000,1)
    for group in (1,0):
        if group == 0:
            p.store(0x1000,0)
        # Fixed settling time (8 NOPs), then read low nibble once.
        p.emit(*([0xea]*8), 0xad,0,0x10,0x29,15,0x8d,0,0x20)
        for bit in range(4):
            # Update plane zero for eight rows of the corresponding tile.
            p.reg(0,0x1000+16*(2+4*(1-group)+bit));p.emit(0x03,2)
            # Active low: pressed -> $ff (eight plane-zero pixels),
            # released -> $00. Upper plane remains zero.
            p.emit(0xad,0,0x20,0x29,1<<bit,0xf0,4,
                   0xa9,0,0x80,2,0xa9,0xff)
            for _ in range(8):
                p.emit(0x8d,2,0,0x23,0)
    p.emit(0x4c,loop&255,loop>>8)
    return p.finish()
