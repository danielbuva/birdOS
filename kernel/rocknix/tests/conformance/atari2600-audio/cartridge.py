"""Original TIA sound checks; direct documented CPU stores, no music/data."""
import importlib.util
from pathlib import Path

def emitter():
    path=Path(__file__).resolve().parents[1]/"atari2600-video/build.py"
    spec=importlib.util.spec_from_file_location("tia_emitter",path)
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module.Code


def build(channel, mode, divider, volume):
    c=emitter()()
    c.add(0x78,0xD8,0xA2,0xFF,0x9A)
    c.imm(0xA9,0)
    for reg in (0x00,0x01,0x04,0x05,0x09,0x0D,0x0E,0x0F,0x15,0x16,
                0x17,0x18,0x19,0x1A,0x1B,0x1C,0x1D,0x1E,0x1F,0x25,0x26,0x27,0x28,0x29):
        c.sta(reg)
    for reg,value in ((0x15+channel,mode),(0x17+channel,divider),(0x19+channel,volume)):
        c.imm(0xA9,value); c.sta(reg)
    c.imm(0xA9,2); c.sta(0x01); c.sta(0x02)
    c.label("frame")
    c.imm(0xA9,2); c.sta(0x00)
    for _ in range(3): c.sta(0x02)
    c.imm(0xA9,0); c.sta(0x00)
    c.imm(0xA2,37); c.label("blank")
    c.sta(0x02); c.add(0xCA); c.branch(0xD0,"blank")
    c.imm(0xA9,0); c.sta(0x01)
    c.imm(0xA2,192); c.label("visible")
    c.sta(0x02); c.add(0xCA); c.branch(0xD0,"visible")
    c.imm(0xA9,2); c.sta(0x01)
    c.imm(0xA2,30); c.label("overscan")
    c.sta(0x02); c.add(0xCA); c.branch(0xD0,"overscan")
    c.jump("frame")
    code=c.finish()
    rom=bytearray([0xEA])*4096
    rom[:len(code)]=code
    rom[-4:]=(0xF000).to_bytes(2,"little")*2
    return bytes(rom)
