"""Original Atari 2600 RIOT timer scanline witness."""
from pathlib import Path
import importlib.util
import os
import sys
source=Path(os.environ.get('BIRD_CA10_EMITTER',Path(__file__).resolve().parents[1]/'atari2600-video'/'build.py'))
spec=importlib.util.spec_from_file_location('ca10_emitter',source)
emitter=importlib.util.module_from_spec(spec);sys.modules[spec.name]=emitter;spec.loader.exec_module(emitter)

def make(divider):
    assert divider in (64,1024)
    c=emitter.Code()
    c.add(0x78,0xd8,0xa2,0xff,0x9a) # SEI; CLD; LDX #ff; TXS
    c.imm(0xa9,0)
    for addr in (0x00,0x04,0x05,0x0a,0x0d,0x0e,0x0f,0x15,0x16,
                 0x17,0x18,0x19,0x1a,0x1b,0x1c,0x1d,0x1e,0x1f,0x25,0x26,0x27,0x28,0x29):
        c.sta(addr)
    c.imm(0xa9,0xc6);c.sta(0x08) # playfield green
    c.imm(0xa9,0);c.sta(0x09) # black background
    c.imm(0xa9,0xf0);c.sta(0x0d) # four constant bright playfield bits
    c.imm(0xa9,2);c.sta(0x01);c.sta(0x02)
    c.label('frame')
    c.imm(0xa9,2);c.sta(0x00)
    for _ in range(3):c.sta(0x02) # 3 VSYNC lines
    c.imm(0xa9,0);c.sta(0x00)
    c.imm(0xa2,36)
    c.label('blank');c.sta(0x02);c.add(0xca);c.branch(0xd0,'blank')
    c.imm(0xa2,191)
    c.imm(0xa9,255);c.add(0x8d,0x96 if divider==64 else 0x97,0x02) # RIOT TIM64T/T1024T
    c.imm(0xa9,0);c.sta(0x02);c.sta(0x01) # line37; 3T after WSYNC
    c.label('row')
    c.add(0xad,0x84,0x02);c.sta(0x0e) # LDA INTIM; STA PF1 before active pixels
    c.add(0xca,0xe0,0xff);c.branch(0xf0,'visible_done')
    c.sta(0x02);c.jump('row') # JMP is 3T, same phase as first STA VBLANK
    c.label('visible_done');c.sta(0x02)
    c.imm(0xa9,2);c.sta(0x01);c.imm(0xa2,30)
    c.label('overscan');c.sta(0x02);c.add(0xca);c.branch(0xd0,'overscan');c.jump('frame')
    code=c.finish();assert len(code)<0x200
    rom=bytearray([0xea])*4096;rom[:len(code)]=code;rom[-4:]=b'\x00\xf0'*2
    return bytes(rom)
