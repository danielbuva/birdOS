# SPDX-License-Identifier: GPL-2.0-or-later
"""Make extra NES and SNES test programs from the Frame assembly sources."""


def _once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Expected one copy of {old!r} in the Frame source")
    return source.replace(old, new)


def _bytes(values):
    return "\t.byte " + ",".join(f"${v:02x}" for v in values) + "\n"


def _sprites(source):
    # Each row starts with eight 8x16 sprites. Frame puts the pad-controlled
    # sprite in the second row after the first transfer, testing the limit.
    positions = ((128, 0x60), (124, 0x01), (132, 0x42), (1, 0x23),
                 (4, 0x40), (247, 0x21), (251, 0x02), (255, 0x43))
    table = "oam_table:\n"
    for row, y in enumerate((64, 112, 0, 32, 88, 144, 176, 224)):
        data = []
        for column, (x, flags) in enumerate(positions):
            # Bit 5 puts the first of the two crossing sprites behind the background.
            tile = row * 8 + column + 1
            data.extend((y, tile, flags | ((row & 1) << 7), x))
        table += _bytes(data)
    source = _once(source, "irq:\trti\n", "irq:\trti\n" + table)
    source = _once(source, "\tlda #$f8\nhide:\tsta $0200,x",
                   "hide:\tlda oam_table,x\n\tsta $0200,x")
    source = _once(source, "\tlda #$90\n\tsta $2000", "\tlda #$b0\n\tsta $2000")
    # Change both left-edge masks. Move two sprites in opposite directions
    # through each other and across x=255 before each transfer.
    return _once(source, "\tlda #$02\n\tsta $4014", """\tlda $00
\tand #$06
\tora #$18
\tsta $2001
\tldx #$00
cross:\tlda $00
\tsta $0203,x
\teor #$ff
\tsta $020b,x
\ttxa
\tclc
\tadc #$20
\ttax
\tbne cross
\tlda #$02
\tsta $4014""")


def _voices(source):
    # Keep the two changing pitches and the noise channel. Sustain voice 0
    # and send every voice to the echo buffer.
    source = _once(source, "$06,$72", "$06,$60")
    source = _once(source, "$4d,$03", "$4d,$ff")
    source = _once(source, "$2d,$02", "$2d,$aa")
    # Five more voices play the same looping BRR block at different rates.
    # Add register pairs before key-on so the SPC700 code stays in place.
    extra = ""
    for voice in range(3, 8):
        base = voice << 4
        extra += _bytes((base, 8 + voice, base + 1, 16 - voice,
                         base + 2, 31 * voice, base + 3, 3 * voice,
                         base + 4, 0, base + 5, 0, base + 7, 0x5f))
    return _once(source, "\t.byte $6c,$0d, $4c,$07, $ff",
                 extra + "\t.byte $6c,$0d, $4c,$ff, $ff")


def _math(source):
    # Switch between modes 1 and 3, including direct color for 8-bit tiles.
    # Subtract a changing fixed color and halve the result on all backgrounds.
    return _once(source, "\tinc $00\n\tlda $00\n\tsta $210e", """\tinc $00
\tlda $00
\tand #$02
\tora #$09
\tsta $2105
\tlda #$01
\tsta $2130
\tlda #$e7
\tsta $2131
\tlda $00
\tlsr a
\tand #$0f
\tora #$e0
\tsta $2132
\tlda $00
\tsta $210e""")


def _second(source):
    # Alternate between addition and subtraction. Put BG2 on the second
    # screen, so its transparent pixels leave the fixed color in use.
    return _once(source, "\tlda #$01\n\tsta $2130\n\tlda #$e7", """\tlda #$15
\tsta $212c
\tlda #$02
\tsta $212d
\tsta $2130
\tlda $00
\tand #$80
\tora #$67""")


def variants(name, source):
    """Return ca65 source for each named variant of a Frame program."""
    if name == "nes":
        return {"sprites": _sprites(source)}
    if name == "snes":
        voices = _voices(source)
        math = _math(voices)
        return {"voices": voices, "math": math, "add": _once(math, "#$e7\n\tsta $2131", "#$67\n\tsta $2131"),
                "second": _second(math)}
    raise ValueError(f"Unknown system {name!r}")
