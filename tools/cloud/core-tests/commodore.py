#!/usr/bin/env python3
"""Build four original Commodore BASIC diagnostic PRGs (no external assets).

Run python3 commodore.py OUTPUT_DIR, or import generate.
Each displays a static picture and a diagnostic tone until Space (mapped
from RetroPad A) substitutes a second picture and pitch.
"""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import argparse
import re
import struct

# Tokens shared by BASIC 2, BASIC 4, BASIC 3.5 and BASIC 7.
TOKENS = {"PRINT": 0x99, "POKE": 0x97, "GET": 0xA1, "IF": 0x8B,
          "THEN": 0xA7, "GOTO": 0x89, "<": 0xB3, ">": 0xB1,
          "PEEK": 0xC2, "AND": 0xAF, "OR": 0xB0}

# Core options for the input trial, not birdOS configuration changes.
COMMON_OPTIONS = {"vice_mapper_a": "RETROK_SPACE"}
MACHINES = {
    "vic20": {
        "title": "BIRD VIC-20",
        "load": 0x1001,  # unexpanded BASIC 2
        "options": {"vice_vic20_model": "VIC20 PAL",
                    "vice_vic20_memory_expansions": "none"},
        "tone": [(36874, 210), (36878, 4)],  # $900A oscillator, $900E volume
        "pitch2": [(36874, 225)],
    },
    "plus4": {
        "title": "BIRD PLUS/4",
        "load": 0x1001,  # BASIC 3.5, text mode
        "options": {"vice_plus4_model": "PLUS4 PAL"},
        # TED voice 1: $FF0E low period, $FF12 low two bits high period,
        # $FF11 voice-1 enable bit and low four bits volume.
        "tone": [(65294, 128), (65298, b"({PEEK}(65298){AND}252){OR}3"),
                 (65297, 20)],
        "pitch2": [(65294, 180)],
    },
    "c128": {
        "title": "BIRD C128",
        "load": 0x1C01,  # BASIC 7, native mode, NOT GO64
        "options": {"vice_c128_model": "C128 PAL",
                    "vice_c128_go64": "disabled",
                    "vice_c128_video_output": "VICII"},
        # SID voice 1: $D400-$D401 frequency, $D405-$D406 envelope,
        # $D418 volume, $D404 triangle+gate.
        "tone": [(54272, 52), (54273, 16), (54277, 0), (54278, 240),
                 (54296, 4), (54276, 17)],
        "pitch2": [(54273, 24)],
    },
    "pet": {
        "title": "BIRD PET",
        "load": 0x0401,  # PET BASIC 4, 4032 40-col with speaker
        "options": {"vice_pet_model": "4032"},
        # VIA register $E84B ACR shift-out free-running by timer 2;
        # $E848 T2 low latch, $E84A SR repeating four ones/four zeros.
        "tone": [(59467, b"({PEEK}(59467){AND}227){OR}16"),
                 (59464, 120), (59466, 240)],
        "pitch2": [(59464, 60), (59466, 240)],
    },
}


def basic(text: bytes) -> bytes:
    """Translate explicitly brace-delimited BASIC keywords/operators.

    Preserve other bytes literally, including PETSCII display controls within
    quoted strings. Braces appear only in this builder's source.
    """
    return re.sub(rb"\{([^{}]+)\}",
                  lambda m: bytes([TOKENS[m.group(1).decode("ascii")]]),
                  text)


def screen(title: str, pressed: bool, colour: bool) -> list[bytes]:
    # PETSCII $93 clear, $12 reverse on, $92 reverse off. 16 columns fits
    # unexpanded VIC-20 (22 columns) and all other machines. Use different
    # glyph occupancy and explicit labels, even on monochrome PET.
    tint = (b"\x1e" if pressed else b"\x9a") if colour else b""
    result = [b'{PRINT}"\x93' + tint + title.encode("ascii") + b'"',
              b'{PRINT}"' + (b"A RECEIVED" if pressed else b"PRESS A") + b'"']
    # 4x4 blocks, alternating occupancy; invert on A.
    for row in range(8):
        left = ((row // 2) % 2 == 0) ^ pressed
        dark = b"    "
        light = b"\x12    \x92"
        pattern = ((light + dark) if left else (dark + light)) * 2
        result.append(b'{PRINT}"' + pattern + b'"')
    return result


def poke(registers: list[tuple[int, int | bytes]]) -> bytes:
    return b":".join(b"{POKE}%d," % a +
                     (str(v).encode("ascii") if isinstance(v, int) else v)
                     for a, v in registers)


def lines(machine: dict, key: str) -> list[tuple[int, bytes]]:
    # No input is accepted until the ready picture and first tone are active;
    # ignore every key other than Space. No keyboard cursor/animation, no
    # clock-dependent picture changes. State 2 stays latched after release.
    first = [(10 * i, line) for i, line in
             enumerate(screen(machine["title"], False, key != "pet"), 1)]
    second = [(140 + 10 * i, line) for i, line in
              enumerate(screen(machine["title"], True, key != "pet"))]
    result = first + [
        (110, poke(machine["tone"])),
        (120, b'{GET}K$: {IF}K$ {<}{>}" " {THEN}120'),
        (130, poke(machine["pitch2"])),
    ] + second + [
        (240, b"{GOTO}240"),
    ]
    assert len({n for n, _ in result}) == len(result)
    return [(n, basic(line)) for n, line in result]


def prg(base: int, rows: list[tuple[int, bytes]]) -> bytes:
    """Standard PRG: LE load address, linked tokenized lines, null link."""
    out = bytearray(struct.pack("<H", base))
    addr = base
    for number, line in rows:
        assert b"\0" not in line
        nxt = addr + 5 + len(line)   # next link + line number + payload + NUL
        out.extend(struct.pack("<HH", nxt, number))
        out.extend(line)
        out.append(0)
        addr = nxt
    out.extend(b"\x00\x00")
    return bytes(out)


def check(data: bytes, base: int, rows: list[tuple[int, bytes]]) -> None:
    """Structural self-test: walk pointers, decode every line and end marker."""
    assert struct.unpack_from("<H", data)[0] == base
    offset = 2
    for expected_number, expected_line in rows:
        nxt, actual_number = struct.unpack_from("<HH", data, offset)
        assert actual_number == expected_number
        end = data.index(0, offset + 4)
        assert data[offset + 4:end] == expected_line
        assert nxt == base + (end + 1) - 2
        offset = end + 1
    assert data[offset:] == b"\x00\x00"
    assert len(data) < 1000  # fits unexpanded VIC-20 comfortably


def generate(out: Path) -> dict[str, dict[str, str]]:
    """Write only the four PRGs in the supplied disposable directory."""
    out.mkdir(parents=True, exist_ok=True)
    options = {}
    for key, machine in MACHINES.items():
        rows = lines(machine, key)
        data = prg(machine["load"], rows)
        check(data, machine["load"], rows)
        (out / (key + ".prg")).write_bytes(data)
        options[key] = COMMON_OPTIONS | machine["options"]
    return options


if __name__ == "__main__":
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(generate(args.output), indent=2, sort_keys=True))
