"""Original VB cartridge: normal countdown timer sampled once per display frame."""
import importlib.util
from pathlib import Path

spec=importlib.util.spec_from_file_location('stereo_build',Path(__file__).resolve().parents[1]/'ca12-vb-video/build.py')
stereo=importlib.util.module_from_spec(spec)
spec.loader.exec_module(stereo)
MODES={'stopped':0,'100us':1,'20us':0x11}

def cell(e,reg,mask,bit,row):
    # One marker in both pages of each eye, shade 3 for bit set.
    e.const(2,0)
    e.wide(0x2d,reg,3,mask)
    e.branch(2,len(e.code)+10)  # BE over the 8-byte const
    e.const(2,255)
    for pages in stereo.FB_BASES:
        for base in pages:
            e.const(4,base+(48+16*bit)*64+row//4)
            for x in range(4):
                e.wide(0x34,4,2,x*64)

def program(e,mode):
    e.const(10,0x02000000)
    e.const(9,0x5f800)
    e.const(1,0)
    e.wide(0x34,10,1,0x20)   # timer disabled (interrupt disabled)
    e.const(1,255)
    e.wide(0x34,10,1,0x18)
    e.wide(0x34,10,1,0x1c)  # load countdown 65535
    e.const(1,MODES[mode])
    e.wide(0x34,10,1,0x20)
    e.const(13,0)             # independent count of polled VIP frame events
    e.const(1,16)
    e.wide(0x35,9,1,4)       # clear any already pending FRAMESTART
    loop=len(e.code)
    wait=len(e.code)
    e.wide(0x31,9,1,0)       # LD.H INTPND
    e.wide(0x2d,1,1,16)      # FRAMESTART
    e.branch(2,wait)
    # Read high/low/high, retry if the high byte changed between reads.
    sample=len(e.code)
    e.wide(0x30,10,12,0x1c)
    e.wide(0x30,10,11,0x18)
    e.wide(0x30,10,14,0x1c)
    e.reg(3,12,14)            # CMP r12,r14
    e.branch(10,sample)
    e.const(1,16)
    e.wide(0x35,9,1,4)       # clear FRAMESTART, no interrupts enabled
    e.add5(13,1)
    for bit in range(16):
        cell(e,11 if bit<8 else 12,1<<(bit%8),bit,192)
    for bit in range(8):
        cell(e,13,1<<bit,bit,200)
    e.const(1,0x07000000+loop)
    e.reg(6,1,0)

def cartridge(mode):
    return stereo.cartridge(lambda e:program(e,mode))
