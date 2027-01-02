"""Independent expected Z80 no-WAIT instruction-start timestamps, CC0."""

# Zilog tables: OUT (n),A = 11T; LD B,n = 7T; DJNZ = 13T taken,
# 8T final; LD A,n = 7T. The resulting interval is 20 + 13*N.
# Recorded literal values are independent of cartridge builder.
INTERVALS=(33,46,241,852,1684,3335,241,33)
# DI=4T. LD A,n=7T; MSX has one extra LD A,n/OUT pair.
INITIAL={'msx':29,'coleco':11}
# HALT starts 11T after last OUT start; HALT executes 4T.
TOTAL={'msx':6509,'coleco':6491}
def expected(system):
    first=INITIAL[system]
    timestamps=[first]
    for interval in INTERVALS:timestamps.append(timestamps[-1]+interval)
    if system=='msx':
        return [(11,0xa0,8)]+[(t,0xa1,v) for t,v in zip(timestamps,(0,15,0,15,0,15,0,15,0))]
    return [(t,0xff,v) for t,v in zip(timestamps,(0x9f,0x90,0x9f,0x90,0x9f,0x90,0x9f,0x90,0x9f))]
