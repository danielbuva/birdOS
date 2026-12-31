#!/usr/bin/env python3
"""O2j: original in-memory matrix/display list, not a save or game."""
import contextlib
import importlib
import io
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"tools/a53/gaming-trial"))
mod=importlib.import_module("n64list")
# Instantiate the actual Memory class with a purely original buffer, no file.
data=bytearray(mod.RDRAM+mod.SIZE+0x2000)
matrix_addr=0x100
whole=[1,0,0,2,0,1,0,-2,0,0,1,3,0,0,0,1]
frac=[0]*16
frac[7]=32768
fixed=struct.pack(">16h16H",*whole,*frac)
for i,value in enumerate(struct.unpack(">16I",fixed)):
    struct.pack_into("<I",data,mod.RDRAM+matrix_addr+4*i,value)
dl=0x800
words=[0xff10013f,0x4000,0xf6004020,0,0xb8000000,0]
struct.pack_into("<6I",data,mod.RDRAM+dl,*words)
mem=mod.Memory(data)
matrix=mod.matrix(mem,matrix_addr)
assert matrix == [[1,0,0,2],[0,1,0,-1.5],[0,0,1,3],[0,0,0,1]]
assert mod.times(matrix,matrix)==[[1,0,0,4],[0,1,0,-3],[0,0,1,6],[0,0,0,1]]
task=[0]*16
task[4],task[6],task[12]=0x1000,0x2000,dl
capture=io.StringIO()
with contextlib.redirect_stdout(capture):
    mod.show(mem,task,3)
out=capture.getvalue()
assert "commands: SetColorImage 1, FillRect 1, EndDL 1" in out,out
assert "colour 004000 320 16" in out,out
assert "shapes drawn to 004000, 320 wide, 16 bits: 1" in out,out
print("PASS actual graphics-list analysis: 16.16 matrix, multiplication, color and fill commands")
