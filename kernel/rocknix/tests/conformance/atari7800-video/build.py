"""Original MARIA cartridge assembly and A78 packaging; no BIOS material."""
from pathlib import Path
import subprocess

CASES=('direct160a','kangaroo160a','indirect1','indirect2','direct160b','direct320a')
BASE=0x8000
TOP=0x9000
CHAR=0xa000
MAP=0x2400
DLL=0x2300
BLANK=0x2200


def pack(values,mode):
    if mode=='160b':
        return bytes(((a&3)<<6)|((b&3)<<4)|((a&12))|((b&12)>>2) for a,b in zip(values[::2],values[1::2]))
    bits=1 if mode=='320a' else 2
    span=8//bits
    return bytes(sum(v << (8-bits*(j+1)) for j,v in enumerate(values[i:i+span])) for i in range(0,len(values),span))


def assembly(scene):
    mode='160b' if scene=='direct160b' else '320a' if scene=='direct320a' else '160a'
    kang=scene=='kangaroo160a'
    indirect=scene in ('indirect1','indirect2')
    double=scene=='indirect2'
    ctrl=0x40|(4 if kang else 0)|(16 if double else 0)|(3 if mode=='320a' else 0)
    ram={BLANK:0,BLANK+1:0}
    def put(a,b):
        for i,v in enumerate(b):
            assert a+i not in ram
            ram[a+i]=v
    def header(addr,pal,width,x,extended=False,chars=False):
        w=(pal<<5)|(-width&31)
        return bytes((addr&255,0x40|(0x80 if mode=='160b' else 0)|(0x20 if chars else 0),addr>>8,w,x)) if extended else bytes((addr&255,w,addr>>8,x))
    span=8 if mode=='320a' else 2 if mode=='160b' else 4
    basepix=32 if mode=='320a' else 16
    toppix=32 if double or mode=='320a' else 16
    for z in range(3):
        dl=0x2220+z*0x20
        x=8+5*z
        pal=4 if mode=='160b' else 1
        a=header(BASE,0,basepix//span,x,True)
        b=header(MAP if indirect else TOP,pal,4 if indirect else toppix//span,x+8,True,indirect)
        put(dl,a+b+b'\x00\x00')
    for zone in range(16):
        ptr=0x2220+((zone-1)%3)*0x20 if 1<=zone<=12 else BLANK
        put(DLL+3*zone,bytes((15,ptr>>8,ptr&255)))
    if indirect: put(MAP,bytes((32,40,48,56)))
    asm=['    processor 6502','    org $4000','start:','    sei','    cld','    ldx #$ff','    txs','    lda #$60','    sta $3c']
    for p in range(8):
        for c in range(1,4):
            asm+= [f'    lda #${8*(p*3+c):02x}', f'    sta ${0x20+p*4+c:02x}']
    asm+=['    lda #$00','    sta $20','    sta $38']
    for a,v in sorted(ram.items()): asm += [f'    lda #${v:02x}',f'    sta ${a:04x}']
    asm += ['    lda #$23','    sta $2c','    lda #$00','    sta $30','    lda #$a0','    sta $34','vblank:','    bit $28','    bpl vblank',f'    lda #${ctrl:02x}','    sta $3c','hold:','    jmp hold']
    def emit(a,b):
        asm.append(f'    org ${a:04x}')
        asm.append('    dc.b '+','.join(f'${v:02x}' for v in b))
    # MARIA adds DLL OFFSET to high byte: top row starts at page +15.
    for offset in range(16):
        row=15-offset
        modulus=2 if mode=='320a' else 16 if mode=='160b' else 4
        base=[(i+row)%modulus for i in range(basepix)]
        emit(BASE+offset*256,pack(base,mode))
    if not indirect:
        for offset in range(16):
            row=15-offset
            modulus=2 if mode=='320a' else 16 if mode=='160b' else 4
            top=[((i//2)+row//3)%modulus for i in range(toppix)]
            emit(TOP+offset*256,pack(top,mode))
    else:
        for offset in range(16):
            row=15-offset
            top=[((i//2)+row//3)%4 for i in range(toppix)]
            data=pack(top,mode); width=2 if double else 1
            for j,a in enumerate((32,40,48,56)):
                emit(CHAR+offset*256+a,data[j*width:(j+1)*width])
    # No authentication signature supplied. Ordinary vectors only; run on approved emulator with direct cartridge entry.
    asm += ['    org $ff80','    ds 120,$ff','    org $fff8','    dc.b $ff,$ff','    dc.w hold,start,hold']
    return '\n'.join(asm)+'\n'


def build(scene,dasm,folder):
    src=folder/'scene.asm'; src.write_text(assembly(scene))
    raw=folder/'scene.bin'
    subprocess.run([str(dasm),str(src),'-f3',f'-o{raw}'],check=True,capture_output=True,timeout=30)
    rom=raw.read_bytes()
    assert len(rom)==49152 and rom[-4:-2]==b'\x00\x40' and rom[-128:-8]==bytes([255])*120
    h=bytearray(128);h[0]=3;h[1:10]=b'ATARI7800';h[17:49]=('BIRD '+scene).encode().ljust(32,b' ');h[49:53]=len(rom).to_bytes(4,'big');h[55:57]=b'\x01\x01';h[100:128]=b'ACTUAL CART DATA STARTS HERE'
    return bytes(h)+rom
