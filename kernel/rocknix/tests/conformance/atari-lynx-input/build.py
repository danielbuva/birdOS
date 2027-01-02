"""Original Atari Lynx 65C02 RAM-loaded input witness, CC0."""
import struct
ENTRY=0x200
RESULT=0x400
FRAMES=4
def make():
    body=bytearray((0x78,0xd8)) # SEI; CLD
    def absop(op,addr):body.extend((op,addr&255,addr>>8))
    # Four explicit snapshots of Suzy registers. No hardware I/O writes.
    # RAM layout: JOYSTICK raw, pause level, new joystick edges, releases.
    for i in range(FRAMES):
        dest=RESULT+4*i
        absop(0xad,0xfcb0);absop(0x8d,dest)
        absop(0xad,0xfcb1);body.extend((0x29,1));absop(0x8d,dest+1)
        if i==0:
            body.extend((0xa9,0));absop(0x8d,dest+2);absop(0x8d,dest+3)
        else:
            absop(0xad,dest-4);body.extend((0x49,0xff));absop(0x2d,dest);absop(0x8d,dest+2)
            absop(0xad,dest);body.extend((0x49,0xff));absop(0x2d,dest-4);absop(0x8d,dest+3)
    stop=ENTRY+len(body)
    absop(0x4c,stop)
    return b'\x80\x08'+struct.pack('>HH',ENTRY,len(body)+10)+b'BS93'+body
