"""Original hardware controller diagnostic with live visible bit markers."""
import importlib.util
from pathlib import Path
spec = importlib.util.spec_from_file_location('stereo_build', Path(__file__).resolve().parent.parent / 'ca12-vb-video/build.py')
stereo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stereo)

def program(e):
    # SCR: initiate hardware read with pad interrupt inhibited. Wait until
    # completion before reading SDLR/SDHR. Each result is independently shown
    # in the originally blank lower region of both pages of both eyes.
    e.const(10, 0x02000000)
    loop = len(e.code)
    e.const(1, 0x84)
    e.wide(0x34, 10, 1, 0x28)  # ST.B
    wait = len(e.code)
    e.wide(0x30, 10, 1, 0x28)  # LD.B
    e.wide(0x2d, 1, 1, 2)  # ANDI
    e.branch(10, wait)
    for register, offset in ((11, 0x10), (12, 0x14)):
        e.wide(0x30, 10, register, offset)
    for i in range(14):
        reg = 11 if i < 6 else 12
        bit = i + 2 if i < 6 else i - 6
        e.const(2, 0)
        e.wide(0x2d, reg, 3, 1 << bit)
        skip = len(e.code) + 10  # branch over 8-byte const
        e.branch(2, skip)
        e.const(2, 255)
        # One byte = four adjacent shade-3 pixels at y=192. Repeat
        # on consecutive columns for a four-by-four diagnostic cell.
        for pages in stereo.FB_BASES:
            for base in pages:
                e.const(4, base + (48 + i * 20)*64 + 48)
                for x in range(4):
                    e.wide(0x34, 4, 2, x * 64)
    # Delay between updates, avoiding a continuous framebuffer store stream.
    e.const(3, 6000)
    delay = len(e.code)
    e.add5(3, -1)
    e.branch(10, delay)
    e.const(1, 0x07000000 + loop)
    e.reg(6, 1, 0)

def cartridge():
    return stereo.cartridge(program)
