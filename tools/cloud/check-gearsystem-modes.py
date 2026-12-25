#!/usr/bin/env python3
"""The SG-1000's four picture modes on a Master System, in Gearsystem, with a cartridge of our own.

    check-gearsystem-modes.py CORE.so

CORE is a host build of the pinned source with the recipe's patches. The cartridge
fills the picture memory with a pattern that differs at every address and switches a
mode on. Written once with the registers it needs, and once with the bits the chip
ignores set as well, as they are after switching on: both must give the same picture.
Without gearsystem-old-modes.patch the second one ends the core or shows another picture.
"""
import ctypes as C
import os
import subprocess
import sys
import tempfile

MODES = {"text": (0x00, 0x10), "pictures": (0x00, 0x00), "pictures 2": (0x02, 0x00), "blocks": (0x00, 0x08)}


def cartridge(r0, r1, free):
    """free: the bits of registers 2 and 4 that the chip doesn't look at."""
    registers = {0: r0, 1: 0x80 | r1, 2: 0x0F | free & 0xF0, 3: 0xFF, 4: 0x07 | free & 0xF8, 5: 0x7F, 6: 0x07, 7: 0xF1}
    table = b"".join(bytes([value, 0x80 | n]) for n, value in registers.items()) + bytes([0, 0x40])
    head = bytes([0xF3, 0x31, 0xF0, 0xDF,             # di; ld sp,DFF0
                  0x21, 0x00, 0x01, 0x06, len(table), 0x0E, 0xBF, 0xED, 0xB3,   # registers, then address 0
                  0x21, 0x00, 0x40, 0x16, 0x00,       # ld hl,4000; ld d,0
                  0x7A, 0x07, 0x07, 0x82, 0x85, 0xAC, 0x57,   # d = (d << 2 rotated + d + l) ^ h
                  0xD3, 0xBE, 0x2B, 0x7C, 0xB5, 0x20, 0xF2,   # out (BE),a; dec hl; until hl is 0
                  0x3E, 0xC0 | r1, 0xD3, 0xBF, 0x3E, 0x81, 0xD3, 0xBF,   # picture on
                  0x18, 0xFE])
    rom = bytearray(0x8000)
    rom[:len(head)] = head
    rom[0x100:0x100 + len(table)] = table
    rom[0x7FF0:0x7FF8] = b"TMR SEGA"
    rom[0x7FFF] = 0x4C
    return bytes(rom)


def play(core_path, rom_path):
    """Prints the last picture's numbers. Its own process: the fault ends it."""
    core = C.CDLL(core_path)
    last = {}

    class Game(C.Structure):
        _fields_ = [("path", C.c_char_p), ("data", C.c_void_p), ("size", C.c_size_t), ("meta", C.c_char_p)]
    environment = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)(lambda command, data: command & 0xFFFF == 10)

    def video(data, width, height, pitch):
        if data:
            last["picture"] = b"".join(C.string_at(data + y * pitch, width * 2) for y in range(height))
    calls = [environment, C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)(video),
             C.CFUNCTYPE(None, C.c_int16, C.c_int16)(lambda left, right: None),
             C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)(lambda data, frames: frames),
             C.CFUNCTYPE(None)(lambda: None),
             C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)(lambda *_: 0)]
    for name, call in zip(("environment", "video_refresh", "audio_sample", "audio_sample_batch", "input_poll", "input_state"), calls):
        getattr(core, "retro_set_" + name)(call)
    core.retro_init()
    rom = open(rom_path, "rb").read()
    memory = C.create_string_buffer(rom, len(rom))
    core.retro_load_game.restype = C.c_bool
    assert core.retro_load_game(C.byref(Game(rom_path.encode(), C.addressof(memory), len(rom), None)))
    for _ in range(40):
        core.retro_run()
    sys.stdout.buffer.write(last["picture"])
    sys.stdout.flush()
    os._exit(0)


def main():
    if len(sys.argv) == 4:
        return play(sys.argv[2], sys.argv[3])
    core, bad = os.path.abspath(sys.argv[1]), 0
    with tempfile.TemporaryDirectory() as folder:
        for name, (r0, r1) in MODES.items():
            seen = []
            for free in (0x00, 0xFF, 0x18, 0x50):
                path = os.path.join(folder, "modes.sms")
                with open(path, "wb") as file:
                    file.write(cartridge(r0, r1, free))
                run = subprocess.run([sys.executable, __file__, "--play", core, path], capture_output=True)
                seen.append(run.stdout if run.returncode == 0 else run.returncode)
            colours = 0 if isinstance(seen[0], int) else len({seen[0][i:i + 2] for i in range(0, len(seen[0]), 2)})
            words = ["ended with %d" % s if isinstance(s, int) else "the same" if s == seen[0] else "another picture" for s in seen[1:]]
            good = colours >= 2 and words == ["the same"] * 3
            bad += not good
            print(f"{name}: {colours} colours, all free bits set: {words[0]}, some: {words[1]}, {words[2]}{'' if good else '   WRONG'}")
    sys.exit(bad != 0)


if __name__ == "__main__":
    main()
