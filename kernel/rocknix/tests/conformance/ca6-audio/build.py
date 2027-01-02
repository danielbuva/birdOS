# SPDX-License-Identifier: GPL-2.0-or-later
"""Original, static PSG diagnostic cartridges; no copied ROM or music."""
# (name, channel, tone period, noise register, GG route)
CASES = (
    ('silence', None, 0, 0, 'both'),
    ('tone0', 0, 199, 0, 'left'),
    ('tone1', 1, 347, 0, 'right'),
    ('tone2', 2, 97, 0, 'both'),
    ('periodic0', 3, 0, 0, 'left'),
    ('periodic1', 3, 0, 1, 'right'),
    ('periodic2', 3, 0, 2, 'both'),
    ('periodic-follow', 3, 53, 3, 'left'),
    ('white0', 3, 0, 4, 'right'),
    ('white2', 3, 0, 6, 'both'),
)
GG_EXTRA = (
    ('tone0-right', 0, 199, 0, 'right'),
    ('tone1-left', 1, 347, 0, 'left'),
    ('tone2-left', 2, 97, 0, 'left'),
    ('tone2-right', 2, 97, 0, 'right'),
)


def cases(target):
    return CASES + GG_EXTRA if target == 'gg' else CASES


def build(target, case):
    _name, ch, period, noise, route = case
    assert target in ('sms','gg') and case in cases(target)
    rom = bytearray(32768)
    rom[:3] = b'\xc3\x00\x01' # JP $0100
    rom[0x38:0x3a] = b'\xed\x4d' # RETI
    rom[0x66:0x68] = b'\xed\x45' # RETN
    code = bytearray((0xf3,0x31,0xf0,0xdf)) # DI; LD SP,$DFF0
    def out(port,value):
        # LD A,n; OUT (n),A; eight NOPs. >32 clocks between writes.
        code.extend((0x3e,value,0xd3,port) + (0,)*8)
    def psg(value): out(0x7f,value)
    for n in range(4): psg(0x9f+0x20*n) # all four attenuators mute
    for n in range(3):
        psg(0x80+0x20*n+0x0f); psg(0x3f) # initialize all dividers
    psg(0xe0) # known noise control
    if target=='gg':
        v = 0
        if ch is not None:
            if route in ('left','both'): v |= 1<<(ch+4)
            if route in ('right','both'): v |= 1<<ch
        out(0x06, v)
    if ch is not None:
        if ch<3 or noise==3:
            n = ch if ch<3 else 2
            psg(0x80+0x20*n+(period&15)); psg(period>>4)
        if ch==3: psg(0xe0+noise)
        psg(0x90+0x20*ch+4) # only selected channel attenuation = 4
    code.extend((0x18,0xfe)) # ordinary idle loop with steady PSG output
    rom[0x100:0x100+len(code)] = code
    rom[0x7ff0:0x7ff8]=b'TMR SEGA'
    rom[0x7ffa:0x7ffc]=(sum(rom[:0x7ff0])&0xffff).to_bytes(2,'little')
    rom[0x7fff]=0x6c if target=='gg' else 0x4c
    return bytes(rom)
