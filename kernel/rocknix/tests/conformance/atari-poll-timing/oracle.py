"""Known-answer CPU polling cycles and ordinary control line readings, CC0."""
# Instruction timings, independent of emitter: LDA abs 4, STA abs 4,
# LDX # 2, JMP abs 3, DEX 2, BNE 2 not-taken / 3 taken / 4 crossing.
# Two JMPs and the previous sample give 15+5N or 14+6N.
GAPS={'same-page':(20,25,100,335,655,1290,100,20),
      'cross-page':(20,26,116,398,782,1544,116,20)}
TOTAL={'same-page':2560,'cross-page':3037} # through first terminal JMP
# Literal documented controller field values: a 7800 left connector and
# Lynx default orientation. Neutral, up, right, diagonal, down, left, etc.
VALUES={'7800':(0xff,0xef,0x7f,0x6f,0xdf,0xbf,0xff,0x7f,0xff),
        'lynx':(0x00,0x80,0x10,0x90,0x40,0x20,0x00,0x10,0x00)}
def expected(system,layout):
    times=[4] # SEI 2 + CLD 2
    for gap in GAPS[layout]:times.append(times[-1]+gap)
    return list(zip(times,VALUES[system]))
