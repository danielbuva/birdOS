# SPDX-License-Identifier: GPL-2.0-or-later
"""Vary layer priority, sprite coverage and sound in two Frame cartridges."""


def _once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Expected one copy of {old!r} in the Frame source")
    return source.replace(old, new)


def _md_layers(source):
    # Alternate priority every four map entries. Keep both scrolling planes.
    source = _once(source, "\tandi.w #0x37ff, %d1", """\tandi.w #0x7fff, %d1
\tbtst #2, %d0
\tbeq.s low_priority
\tori.w #0x8000, %d1
low_priority:""")
    # Link the pad-controlled sprite to 48 more. The edge tiles extend past
    # the viewport. Palette 3 has the shadow and highlight control pixels.
    positions = (-9, 5, 28, 92, 106, 218, 239, 308)
    table = "extra_sprites:\n"
    for i in range(48):
        row, col = divmod(i, 8)
        link = i + 2 if i < 47 else 0
        tile = 0x100 + 16 * i
        flags = ((col & 3) << 11) | (((row + col) & 3) << 13) | ((col & 1) << 15)
        words = (0x80 + 16 + 32 * row, 0x0f00 | link, flags | tile, 0x80 + positions[col])
        table += "\t.word " + ",".join(f"0x{v:04x}" for v in words) + "\n"
    source = _once(source, "regs:\t.byte", table + "regs:\t.byte")
    source = _once(source, "#0x0500, (%a2)", "#0x0501, (%a2)")
    return _once(source, "\tmove.w %d2, (%a2)", """\tmove.w %d2, (%a2)
\tlea extra_sprites(%pc), %a3
\tmove.w #191, %d0
copy_sprites:
\tmove.w (%a3)+, (%a2)
\tdbra %d0, copy_sprites
\tmove.w (%a0), %d0
\tandi.w #8, %d0
\tori.w #0x8c81, %d0
\tmove.w %d0, (%a1)""")


def _md_envelopes(source):
    # Cycle all four operators of the active channel through all 16 values
    # of the SSG-EG register. Some frames disable it for every operator.
    write = "\tmove.b 1(%a0), 1(%a3)"
    return _once(source, write, write + """
\tmove.w (%a0), %d0
\tmove.w #0x90, %d2
shape:
\tandi.w #15, %d0
\tbsr ready
\tmove.b %d2, (%a3)
\tbsr ready
\tmove.b %d0, 1(%a3)
\taddq.w #1, %d0
\taddq.w #4, %d2
\tcmpi.w #0xa0, %d2
\tbne.s shape""")


def _pce_layers(source):
    # Adjacent background tiles use different palettes, even on a row
    # where the raster interrupt changes the fine scroll.
    source = _once(source, "\ttya\n\tand #$03\n\tora #$01",
                   "\ttxa\n" + "\tasl a\n" * 4 + "\tora #$01")
    # Fill the remaining 63 sprite entries. Nine pairs of 16-pixel units
    # can overflow a line. Keep the original sprite first for collisions.
    table = "layers:\t.byte $cf,$cf,$8f,$cf,$4f,$cf,$0f,$cf\nextra_sprites:\n"
    for row, y in enumerate((-17, 12, 45, 80, 112, 151, 206)):
        for col, x in enumerate((-22, 3, 21, 69, 82, 140, 155, 233, 249)):
            i = row * 9 + col
            flags = (0x0100, 0x1100, 0x2100)[row % 3] | (i & 15)
            flags |= (i & 1) << 11 | (i & 2) << 14 | (i & 4) << 5
            words = (y + 64, x + 32, (i & 31) << 4, flags)
            table += "\t.word " + ",".join(f"${v:04x}" for v in words) + "\n"
    source = _once(source, "stray:\trti\n", "stray:\trti\n" + table)
    return _once(source, "\tvdc $13, $7f00\n\tstz $0800", """\ttia extra_sprites, $0002, 504
\tvdc $13, $7f00
\tst0 #$05
\tlda $2000
\tand #$07
\ttax
\tlda layers,x
\tsta a:$0002
\tstz a:$0003
\tstz $0800""")


def _pce_noise(source):
    # Change the waveform period under noise on channel 4. Switch channel 5
    # between noise and its waveform. Mute either or both sides of channel 3.
    write = "\tsta $0807"
    source = _once(source, "stray:\trti\n", "stray:\trti\nbalance:\t.byte $ff,$f0,$00,$0f\n")
    return _once(source, write, write + """
\tlda $2000
\tand #$3f
\tsta $0802
\tlda #$05
\tsta $0800
\tlda $2000
\tasl a
\tasl a
\tasl a
\tand #$9f
\tsta $0807
\tlda #$03
\tsta $0800
\tlda $2000
\tand #$0f
\tora #$08
\tsta $0802
\tand #$03
\ttax
\tlda balance,x
\tsta $0805""")


def _pce_banks(source):
    # All four banks must see the same RAM. Use the result for scrolling.
    source = _once(source, "\tcli\nmain:\tinc $2008", """\tlda #$f9
\ttam #$08
\tlda #$fa
\ttam #$10
\tlda #$fb
\ttam #$20
\tcli
main:\tinc $6008
\tlda $8008
\teor $2001
\tsta $a008
\tinc $2008
\tinc $7fff
\tinc $9fff
\tinc $bfff""")
    return _once(source, "\tadc $2001\n\tsta $2003", """\tadc $2001
\tadc $2008
\teor $3fff
\tsta $2003""")


def _pce_modulation(source):
    # Channel 1 changes the pitch of channel 0. Switch it in and out
    # while the last two channels play noise and ordinary waves.
    return _once(_pce_noise(source), "\tlda balance,x\n\tsta $0805", """\tlda balance,x
\tsta $0805
\tlda #$01
\tsta $0800
\tlda $2000
\tand #$07
\tsta $0802
\tstz $0803
\tlda $2000
\tlsr a
\tlsr a
\tlsr a
\tand #$03
\ttax
\tlda balance,x
\tsta $0805
\tlda $2000
\tand #$07
\tsta $0808
\tlda $2000
\tand #$83
\tsta $0809
\tlda #$05
\tsta $0800
\tlda $2000
\tand #$40
\tora #$98
\tsta $0804
\tlda $2000
\tand #$1f
\tsta $0806""")


def variants(name, source):
    """Return assembly source for each named variant of a Frame program."""
    if name == "md":
        return {"layers": _md_layers(source), "envelopes": _md_envelopes(source)}
    if name == "pce":
        return {"layers": _pce_layers(source), "noise": _pce_noise(source),
                "banks": _pce_banks(source), "modulation": _pce_modulation(source),
                "registers": _once(source, "main:\tinc $2008", "main:\tinx\n\ttxa\n\teor #$3d")}
    raise ValueError(f"Unknown system {name!r}")
