"""Original passive Atari 7800 controller diagnostic, CC0."""
BASE=0x4000
RESULT=0x2200
MODES=('single','proline')
def make(mode):
    assert mode in MODES
    rom=bytearray([0xff])*49152
    code=bytearray((0x78,0xd8)) # SEI; CLD, no hardware mode writes.
    def absop(op,addr):code.extend((op,addr&255,addr>>8))
    for player in (0,1):
        absop(0xad,0x280) # LDA SWCHA
        code.extend((0x49,0xff)) # EOR #ff
        if player==0:code.extend((0x4a,)*4) # high nibble
        else:code.extend((0x29,0x0f))
        absop(0x8d,RESULT+player)
        # The host model supplies already-selected, matching input mode.
        # No software writes to CTLSWB, SWCHB or INPTCTRL.
        button_ports=((0x0c+player,0x10),) if mode=='single' else (
            (0x08+2*player,0x10),(0x09+2*player,0x20))
        for port,mask in button_ports:
            code.extend((0xa5,port)) # LDA zeropage INPTn
            if mode=='single':code.extend((0x49,0x80)) # active low
            code.extend((0x29,0x80,0xf0,8)) # AND #80; BEQ next
            absop(0xad,RESULT+player)
            code.extend((0x09,mask)) # ORA #mask
            absop(0x8d,RESULT+player)
    stop=BASE+len(code)
    absop(0x4c,stop) # JMP self
    rom[:len(code)]=code
    rom[-6:]=BASE.to_bytes(2,'little')*3
    h=bytearray(128);h[0]=3;h[1:10]=b'ATARI7800'
    h[17:49]=('BIRD INPUT '+mode).encode().ljust(32,b' ')
    h[49:53]=len(rom).to_bytes(4,'big');h[55:57]=b'\x01\x01'
    h[100:128]=b'ACTUAL CART DATA STARTS HERE'
    return bytes(h)+rom
