#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA12c: reproducible original VSU isolated stereo period checks."""
import argparse,hashlib,json,struct,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent/'conformance'
sys.path.insert(0,str(HERE/'ca12-vb-audio'))
from build_audio import CASES,cartridge
from oracle import predicted,noise_length,analyze,verify_rom
sys.path.insert(0,str(HERE/'ca12-vb-video'))
from adapter import run


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--fixture-only',action='store_true');ap.add_argument('--core',type=Path);ap.add_argument('--core-sha256');ap.add_argument('--case');ap.add_argument('--worker',action='store_true',help=argparse.SUPPRESS);ns=ap.parse_args()
    cases=[c for c in CASES if ns.case is None or c.name==ns.case];assert cases
    if ns.worker:
        assert len(cases)==1 and ns.core and ns.core_sha256
        c=cases[0];core=ns.core.resolve(strict=True);assert hashlib.sha256(core.read_bytes()).hexdigest()==ns.core_sha256
        rate,fps,pcm=run(core,cartridge(c),frames=24,audio_frames=120)
        expected=predicted(c,rate);result=analyze(c,rate,pcm)
        digest=hashlib.sha256(struct.pack(f'<{len(pcm)}h',*pcm)).hexdigest()
        active=pcm[1::2] if c.route=='right' else pcm[::2]
        active=hashlib.sha256(struct.pack(f'<{len(active)}h',*active)).hexdigest()
        print(json.dumps(dict(rate=rate,fps=fps,stereo=len(pcm)//2,expected=float(expected) if expected else None,observed=result,pcm_sha256=digest,active_sha256=active)))
        return 0
    assert [noise_length(i) for i in range(8)]==[32767,1953,254,217,73,63,42,28]
    writes=0
    for c in cases:
        first=cartridge(c);second=cartridge(c);assert first==second and len(first)==131072
        writes+=verify_rom(c,first)
        print(c.name,hashlib.sha256(first).hexdigest(),'lag@44100',predicted(c,44100),flush=True)
    print(f'HOST: {len(cases)} original pairs, {writes} decoded register writes, independent noise cycles')
    if ns.fixture_only:return 0
    if not ns.core or not ns.core_sha256:print('SKIP: SHA-pinned native core unavailable');return 77
    core=ns.core.resolve(strict=True);assert hashlib.sha256(core.read_bytes()).hexdigest()==ns.core_sha256
    total=0;routes={}
    for c in cases:
        previous=None
        for trial in range(2):
            out=subprocess.check_output([sys.executable,'-B',__file__,'--worker','--case',c.name,'--core',str(core),'--core-sha256',ns.core_sha256],text=True,timeout=45)
            result=json.loads(out.splitlines()[-1])
            if previous is not None:assert previous==result,(c.name,'fresh-process PCM changed')
            previous=result
            key=(c.channel,c.divider,c.tap)
            assert routes.setdefault(key,result['active_sha256'])==result['active_sha256'],(c.name,'active PCM changed with route')
            print(c.name,trial+1,result,flush=True);total+=result['stereo']
    print('PASS native host',total,'stereo PCM frames, period/routing only')
    return 0
if __name__=='__main__':raise SystemExit(main())
