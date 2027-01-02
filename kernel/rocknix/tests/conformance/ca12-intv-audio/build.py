# SPDX-License-Identifier: GPL-2.0-or-later
"""Original CP1610 audio cartridges; no firmware, game assets or music."""
from pathlib import Path
import importlib.util

spec = importlib.util.spec_from_file_location('intv_video_emitter', Path(__file__).resolve().parents[1]/'ca12-intv-video/build.py')
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
Program,CFG=module.Program,module.CFG
CASES=('silent','a173','b257','c383','a257','c257','a257-quiet','a-zero','noise-a31','noise-b31','noise-c31','noise-a9')


def build(name):
    if name not in CASES:raise ValueError(name)
    p=Program()
    p.label('zero');p.emit(0,1)
    p.label('stack');p.emit(0,0,0,0,0)
    p.label('title');p.emit(127,*b'BIRD PSG WITNESS',0)
    p.label('main');p.emit(3)   # DIS
    for r in range(11,14):p.store(0x1f0+r,0)
    p.store(0x1f8,0x3f)  # both sources off; input port direction, no output to controls
    for r in (0,1,2,3,4,5,6,7,9,10):p.store(0x1f0+r,0)
    if name!='silent':
        noise=name.startswith('noise-')
        text=name.split('-')[1] if noise else name
        channel='abc'.index(text[0])
        period=int(text[1:]) if noise else 0 if name=='a-zero' else int(text[1:].split('-')[0])
        if noise:
            p.store(0x1f9,period)
            p.store(0x1f8,0x3f ^ (8<<channel))
        else:
            p.store(0x1f0+channel,period&255)
            p.store(0x1f4+channel,period>>8)
            p.store(0x1f8,0x3f ^ (1<<channel))
        p.store(0x1fb+channel,13 if name.endswith('quiet') else 15)
    # Leave an ordinary interruptible idle loop, not an EXEC sound routine.
    p.pointer('frame')
    p.emit(2,0x220,1)  # EIS; B to itself
    p.label('frame');p.store(0x20,0);p.emit(0xaf)
    return p.finish()
