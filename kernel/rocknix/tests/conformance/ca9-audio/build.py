# SPDX-License-Identifier: CC0-1.0
"""Deterministic source-only cartridge builder and bounded artifact checks."""
from pathlib import Path
import struct
import subprocess

HERE = Path(__file__).resolve().parent
ROUTES = {"left":0xA0,"right":0x0A,"both":0xAA,"silent":0}
# Distinct clocks / selected short periodic noise taps; case names encode hardware.
CASES = [(color, channel, route, 0)
         for color in (0,1) for channel in range(4) for route in ("left","right","both")]
CASES += [(color,4,"both",tap) for color in (0,1) for tap in range(2,8)]
CASES += [(color,5,"silent",0) for color in (0,1)]

def name(case):
    color,channel,route,tap=case
    return ("wsc" if color else "ws")+"-"+("noise"+str(tap) if channel==4 else "silent" if channel==5 else "wave"+str(channel+1))+"-"+route

def make(case, folder, assembler, objcopy):
    color,channel,route,tap=case
    folder.mkdir()
    defs=(("COLOR",color),("CHANNEL",channel),("VOLUME",ROUTES[route]),("TAP",tap))
    cmd=[assembler,"--32"]
    for key,val in defs:cmd += ["--defsym",f"{key}={val}"]
    subprocess.run(cmd+[str(HERE/"sound.s"),"-o","sound.o"],cwd=folder,check=True)
    subprocess.run([objcopy,"-O","binary","-j",".text","sound.o","sound.bin"],cwd=folder,check=True)
    code=(folder/"sound.bin").read_bytes()
    assert len(code)==65536 and code[-16:-11]==bytes.fromhex("ea000000f0")
    rom=bytearray(65536)+bytearray(code)
    rom[-2:]=struct.pack("<H",sum(rom[:-2])&65535)
    # Decode the straight-line setup MOV AL,imm / OUT imm8,AL instruction pairs.
    # Check only the small original instruction sequence, not a runtime CPU model.
    prefix=code[:code.index(bytes([0xeb,0xfe]))]
    writes={}
    offset=0
    while offset<len(prefix)-3:
        if prefix[offset]==0xb0 and prefix[offset+2]==0xe6:
            writes[prefix[offset+3]]=prefix[offset+1];offset+=4
        else:offset+=1
    expected={0x80:0x80,0x81:7,0x82:0x40,0x83:7,0x84:0,0x85:7,0x86:0xc0,0x87:6,
              0x88:0,0x89:0,0x8a:0,0x8b:0,0x90:0,0x91:8,0x8f:255}
    if channel==4:expected.update({0x86:0x80,0x87:7,0x8e:0x10+tap,0x8b:ROUTES[route],0x90:0x88})
    elif channel<4:expected.update({0x88+channel:ROUTES[route],0x90:1<<channel})
    assert all(writes.get(port)==value for port,value in expected.items()),(name(case),writes)
    assert code.count((bytes(8)+bytes([255])*8)*4)==1
    assert rom[-9]==color and rom[-5]==0 and struct.unpack("<H",rom[-2:])[0]==sum(rom[:-2])&65535
    return bytes(rom)
