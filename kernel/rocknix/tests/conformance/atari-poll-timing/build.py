"""Original Atari 7800 and Lynx read-only polling timing payloads, CC0."""
import struct
SYSTEMS=('7800','lynx')
LAYOUTS=('same-page','cross-page')
def make(system,layout):
    assert system in SYSTEMS and layout in LAYOUTS
    base,port,result=(0x4000,0x280,0x2200) if system=='7800' else (0x200,0xfcb0,0x1800)
    rom=bytearray([0xff])*(49152 if system=='7800' else 0xc00)
    code=bytearray((0x78,0xd8)) # SEI; CLD
    def emit(op,addr):code.extend((op,addr&255,addr>>8))
    for i in range(9):
        if i:
            count=(1,2,17,64,128,255,17,1)[i-1]
            code.extend((0xa2,count)) # LDX #count
            slot=0x200+(i-1)*0x100+(0xff if layout=='cross-page' else 0x40)
            emit(0x4c,base+slot) # JMP delay
            resume=base+len(code)
            # DEX; BNE loop (-3); JMP back to polling.
            rom[slot:slot+6]=bytes((0xca,0xd0,0xfd,0x4c,resume&255,resume>>8))
        emit(0xad,port) # LDA controller
        emit(0x8d,result+i) # STA disposable RAM
    emit(0x4c,base+len(code)) # terminal self-loop
    rom[:len(code)]=code
    if system=='lynx':
        return b'\x80\x08'+struct.pack('>HH',base,len(rom)+10)+b'BS93'+rom
    rom[-6:]=base.to_bytes(2,'little')*3
    h=bytearray(128);h[0]=3;h[1:10]=b'ATARI7800'
    h[17:49]=b'BIRD POLL TIMING'.ljust(32,b' ')
    h[49:53]=len(rom).to_bytes(4,'big');h[55:57]=b'\x01\x01'
    h[100:128]=b'ACTUAL CART DATA STARTS HERE'
    return bytes(h)+rom
