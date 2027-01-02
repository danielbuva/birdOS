#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA11c original ColecoVision SN76489 sound-only diagnostics."""
import argparse,hashlib,struct,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'conformance/ca11-coleco-audio'))
import build,oracle,adapter
Z80='788a3f6833d627c9bd6742888d9e5269ef02d3f28df38233753b613ec5f4a6b4'
GME='b5d824b8774a8d934e796464ebd45f161f2d7c455ad16e25b0cacf84c638ae70'


def sha(data):return hashlib.sha256(data).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--fixture-only',action='store_true');p.add_argument('--z80ex',type=Path);p.add_argument('--gme',type=Path);p.add_argument('--out',type=Path);a=p.parse_args()
    if bool(a.z80ex)!=bool(a.gme):p.error('provide both exact native libraries')
    native=bool(a.z80ex)
    if native:
        a.z80ex=a.z80ex.resolve(strict=True);a.gme=a.gme.resolve(strict=True)
        assert sha(a.z80ex.read_bytes())==Z80 and sha(a.gme.read_bytes())==GME
    if a.out:a.out.mkdir(parents=True,exist_ok=False)
    writes_count=pcm_count=0;results={}
    for case in build.CASES:
        first,second=build.make(case),build.make(case);assert first==second and len(first)==32768
        trace=build.static_trace(first);assert oracle.registers(trace)==oracle.expected(case)
        print(case[0],sha(first),'expected',oracle.expected(case),'period',oracle.tone_period(case))
        if native:
            observed=adapter.cpu_trace(first,a.z80ex);again=adapter.cpu_trace(second,a.z80ex)
            assert observed==again==trace;assert oracle.registers(observed)==oracle.expected(case)
            left,right=adapter.render(observed,a.gme),adapter.render(again,a.gme);assert left==right
            results[case[0]]=oracle.check(case,left);print('  native',results[case[0]],'PCM SHA256',sha(struct.pack(f'<{len(left)}h',*left)))
            writes_count+=len(observed)*2;pcm_count+=len(left)
        if a.out:(a.out/(case[0]+'.col')).write_bytes(first)
    print(f'HOST: {len(build.CASES)} original reproducible ROM pairs; independent register decode')
    if native:
        ratio=results['tone0-quiet']['ac_rms']/results['tone0']['ac_rms'];assert .45<ratio<.56,ratio
        print(f'PASS CPU/PSG witnesses: {writes_count} actual port writes; {pcm_count} stereo PCM frames, repeat-exact; attenuation ratio {ratio:.6f}')
    elif not a.fixture_only: print('SKIP: exact native Z80Ex and GME facilities absent');return 77
    return 0
if __name__=='__main__':raise SystemExit(main())
