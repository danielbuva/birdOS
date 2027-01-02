"""Original Atari Lynx static audio-register command object, CC0."""
import struct
def make(settings,route):
    body=bytearray((0x78,0xd8)) # SEI; CLD
    def wr(addr,v):body.extend((0xa9,v,0x8d,addr&255,addr>>8))
    for ch,(volume,backup,clock) in enumerate(settings):
        base=0xfd20+8*ch
        wr(base+5,0) # stop before initialization
        # Feedback tap 0 only: inverted feedback alternates at each timer tick.
        for reg,v in ((0,volume),(1,1),(2,0),(3,0),(4,backup),(6,backup),(7,0)):
            wr(base+reg,v)
        wr(base+5,0x18|clock) # non-integrating, reload, count
    wr(0xfd50,route)
    stop=0x200+len(body)
    body.extend((0x4c,stop&255,stop>>8))
    return b'\x80\x08'+struct.pack('>HH',0x200,len(body)+10)+b'BS93'+body
