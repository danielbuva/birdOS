"""Original Atari 7800 static TIA generator command cartridge, CC0."""
BASE=0x4000
def make(settings):
    rom=bytearray([0xff])*49152
    body=bytearray((0x78,0xd8)) # SEI; CLD
    def wr(reg,val):body.extend((0xa9,val,0x85,reg))
    # Mute before programming ordinary channel parameters, then enable.
    wr(0x19,0);wr(0x1a,0)
    for ch,(mode,divider,volume) in enumerate(settings):
        wr(0x15+ch,mode);wr(0x17+ch,divider)
    for ch,(_,_,volume) in enumerate(settings):wr(0x19+ch,volume)
    stop=BASE+len(body)
    body.extend((0x4c,stop&255,stop>>8))
    rom[:len(body)]=body;rom[-6:]=BASE.to_bytes(2,'little')*3
    h=bytearray(128);h[0]=3;h[1:10]=b'ATARI7800'
    h[17:49]=b'BIRD TIA SOUND'.ljust(32,b' ')
    h[49:53]=len(rom).to_bytes(4,'big');h[55:57]=b'\x01\x01'
    h[100:128]=b'ACTUAL CART DATA STARTS HERE'
    return bytes(h)+rom
