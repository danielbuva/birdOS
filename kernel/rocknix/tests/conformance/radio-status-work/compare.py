#!/usr/bin/env python3
"""Matched ordinary Radio pixels and snprintf calls, Linux host only."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

p=argparse.ArgumentParser()
p.add_argument('--root',type=Path,required=True)
p.add_argument('--before',type=Path,required=True)
p.add_argument('--after',type=Path)
a=p.parse_args()
root=a.root.resolve()
before=a.before.resolve()
after=a.after.resolve() if a.after else root/'apps/radio/app.c'
kit=root/'apps/kit'
cc=shutil.which('gcc')
assert cc
with tempfile.TemporaryDirectory(prefix='bird-radio-status-') as temp:
    at=Path(temp)
    languages=at/'languages'
    subprocess.run([sys.executable,'-B',root/'generate-launcher-menu.py','--languages',languages],check=True)
    (at/'layout').write_text('normal\n')
    (at/'style').write_text('colour\n')
    frames=0
    stopped_before=stopped_after=0
    control_before=control_after=0
    for w,h,contract in [(720,480,None),(640,480,root/'devices/rg35xxsp/bird-device-contract.h'),(720,720,root/'kernel/rocknix/tests/square-display-contract.h')]:
        flags=[f'-DBIRD_CONTRACT_HEADER="{contract}"'] if contract else []
        for label,source in [('before',before),('after',after)]:
            subprocess.run([cc,'-std=gnu11','-Os','-ffunction-sections','-fdata-sections','-Wl,--gc-sections','-Wl,--wrap=snprintf',*flags,f'-DRADIO_SOURCE="{source}"','-I',kit,'-I',root/'apps/radio','-I',root/'tools/phone','-o',at/label,Path(__file__).with_name('compare-host.c'),kit/'bird-kit.c',kit/'qrcodegen.c'],check=True)
        for language in ('en','de','es','fr','it','ja','ko','pt','ru','zh'):
            env={**os.environ,'KIT_WORDS':str(languages),'KIT_LANGUAGE':language,'KIT_LAYOUT':str(at/'layout'),'KIT_LAYOUT_STYLE':str(at/'style')}
            counts=[list(map(int,subprocess.check_output([at/label,at/(label+'.raw')],env=env,text=True,timeout=20).splitlines())) for label in ('before','after')]
            x,y=counts
            assert len(x)==len(y)==40
            assert (at/'before.raw').stat().st_size==40*w*h*4
            with (at/'before.raw').open('rb') as f,(at/'after.raw').open('rb') as g:
                for i in range(40):
                    assert f.read(w*h*4)==g.read(w*h*4),(w,h,language,i)
            assert all(u==v+1 for u,v in zip(x[:32],y[:32])),(w,h,language,x,y)
            assert x[32:]==y[32:],(w,h,language,x,y)
            frames+=40
            stopped_before+=sum(x[:32]);stopped_after+=sum(y[:32])
            control_before+=sum(x[32:]);control_after+=sum(y[32:])
    print(f'PASS {frames} exact frame pairs; stopped snprintf calls {stopped_before}->{stopped_after}; unchanged control calls {control_before}->{control_after}')
