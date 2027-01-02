#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Original Intellivision PSG isolation gate; official stand-in is opt-in."""
import argparse
from array import array
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent / 'conformance/ca12-intv-audio'))
import adapter
import build
import oracle

SHA = 'af2a2c8396986e0d0acf8ec2bb377d08587d486daaab6a87802226f49bdf926e'


def correlation(values, lag):
    a, b = values[:-lag], values[lag:]
    return sum(x*y for x,y in zip(a,b))/math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture-only', action='store_true')
    parser.add_argument('--core', type=Path)
    parser.add_argument('--worker', nargs=4, type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        core, path, pcm, meta = args.worker
        rate, fps, samples = adapter.capture(core, path)
        pcm.write_bytes(samples.tobytes())
        meta.write_text(json.dumps([rate, fps, len(samples)//2]))
        return
    if not args.fixture_only and args.core is None:
        print('SKIP: exact official stand-in core required; run --fixture-only for independent ROM audit')
        return 77
    core = args.core.resolve() if args.core else None
    if not args.fixture_only:
        assert hashlib.sha256(core.read_bytes()).hexdigest() == SHA
    writes=0
    captures={}
    with tempfile.TemporaryDirectory(prefix='ca12-intv-psg-') as d:
        tmp=Path(d)
        for name in build.CASES:
            first=None
            for trial in range(2):
                folder=tmp/name/str(trial);folder.mkdir(parents=True)
                data=build.build(name)
                assert len(data)==8192
                writes+=oracle.inspect(name,data)
                path=folder/'original.bin';path.write_bytes(data)
                path.with_suffix('.cfg').write_bytes(build.CFG)
                pair=(path.read_bytes(),path.with_suffix('.cfg').read_bytes())
                if trial: assert pair==first
                else: first=pair
                if args.fixture_only: continue
                pcm,meta=folder/'audio.pcm',folder/'capture.json'
                subprocess.run([sys.executable,str(Path(__file__).resolve()),'--worker',str(core),str(path),str(pcm),str(meta)],cwd=folder,check=True)
                observed=tuple(json.loads(meta.read_text()))
                rate,fps,count=observed
                assert rate==48000 and 59<fps<61 and 95000<count<98000
                raw=pcm.read_bytes();assert len(raw)==4*count
                if trial:
                    assert (observed,raw)==captures[name],name
                else:
                    captures[name]=(observed,raw)
    print(f'fixture: {len(build.CASES)} independently decoded ROMs x 2, {writes} setup writes; repeat ROM/CFG bytes match')
    if args.fixture_only:return
    mono={}
    noise_rates={}
    print(f'host stand-in: {len(captures)*2} fresh processes, {sum(x[0][2] for x in captures.values())*2} stereo frames, exact fresh-run PCM/metadata')
    for name,(observed,raw) in captures.items():
        rate,fps,count=observed
        s=array('h');s.frombytes(raw)
        values=s[::2];assert values==s[1::2],name
        mono[name]=values
        low,high=min(values),max(values)
        if name=='silent':
            assert low==high
            print(f'{name}: constant PCM {low} (zero AC)')
            continue
        assert set(values)=={low,high}
        v=[x-(low+high)/2 for x in values]
        period=oracle.nominal_period(name,int(rate))
        if period is not None:
            target=float(period)
            lag=round(target)
            r=correlation(v,lag)
            half=correlation(v,round(target/2))
            assert r>=0.98 and half<=-0.96,(name,target,r,half)
            print(f'{name}: predicted {target:.6f}, lag {lag} corr {r:.6f}, half corr {half:.6f}, peak-to-peak {high-low}')
        else:
            # GI AY family noise-clock hypothesis: chip clock /16; aggregate
            # tick cadence only, not a model of the individual noise sequence.
            n=oracle.EXPECTED[name][3]
            tick=rate*32*n/oracle.COLOR_CLOCK
            edges=[i for i in range(1,len(values)) if values[i]!=values[i-1]]
            gaps=[b-a for a,b in zip(edges,edges[1:])]
            ticks=[round(g/tick) for g in gaps]
            assert all(t>0 for t in ticks)
            elapsed=edges[-1]-edges[0];residual=elapsed-sum(ticks)*tick
            assert abs(residual)<=1.0,(name,residual)
            assert abs(correlation(v,round(tick*8)))<0.1
            outside=sum(abs(g-t*tick)>1 for g,t in zip(gaps,ticks))
            noise_rates[name]=len(edges)/count*rate
            print(f'{name}: tick hypothesis {tick:.6f} samples, {len(gaps)} gaps / {sum(ticks)} ticks, aggregate residual {residual:.6f}, {outside} gaps >1 sample')
    assert mono['a257']==mono['b257']==mono['c257']
    assert mono['noise-a31']==mono['noise-b31']==mono['noise-c31']
    attenuation=(max(mono['a257-quiet'])-min(mono['a257-quiet']))/(max(mono['a257'])-min(mono['a257']))
    assert abs(attenuation-10**(-6/20))<0.02
    assert abs(noise_rates['noise-a9']/noise_rates['noise-a31']-31/9)<0.2
    print(f'channel A/B/C exact PCM equality at same divider for tone and noise; two volume steps relative AC amplitude {attenuation:.6f}')
    print('PASS: host-only independent original isolated PSG audio; exact noise sequence/analog output not established')


if __name__=='__main__': sys.exit(run())
