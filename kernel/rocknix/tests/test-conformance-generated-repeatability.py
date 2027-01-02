#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CF2: repeat actual clock zone and file routing table generation."""
import argparse,hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
PIN='77b5e45415fa684fcc42de3421a6b0f15cc9b2c137f258083850346e8f76eea8'
FILES=('apps/clock/zones.py','apps/file-transfer/make-page.py','bird-library-index.py','generate-launcher-catalog.py','site/catalog.json')

def compare(name,a,b):
    if a!=b:
        offset=next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))
        raise AssertionError((name,'first differing byte',offset,len(a),len(b)))
    print(name,len(a),'bytes sha256',hashlib.sha256(a).hexdigest())

def generate(dest,zone,seed,epoch):
    for name in FILES:
        p=dest/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,p);os.utime(p,(epoch,epoch))
    (dest/'zone1970.tab').write_bytes(zone);os.utime(dest/'zone1970.tab',(epoch,epoch))
    env=dict(os.environ,PYTHONHASHSEED=str(seed),SOURCE_DATE_EPOCH=str(epoch),LC_ALL='C',TZ='UTC')
    zones=subprocess.check_output([sys.executable,'-B','apps/clock/zones.py','zone1970.tab'],cwd=dest,env=env,timeout=30)
    subprocess.run([sys.executable,'-B','apps/file-transfer/make-page.py','--tables','routes.json'],cwd=dest,env=env,check=True,timeout=30)
    routes=(dest/'routes.json').read_bytes();data=json.loads(routes)
    assert data['systems'] and len({s['folder'] for s in data['systems']})==len(data['systems'])
    return zones,routes,len(data['systems'])

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--zone-table',type=Path,default=Path('/usr/share/zoneinfo/zone1970.tab'));ap.add_argument('--zone-sha256',default=PIN);ns=ap.parse_args()
    if not ns.zone_table.is_file():print('SKIP: pinned zone table unavailable');return 77
    zone=ns.zone_table.read_bytes();actual=hashlib.sha256(zone).hexdigest()
    if actual!=ns.zone_sha256:print('SKIP: input differs from explicit pin',actual);return 77
    with tempfile.TemporaryDirectory(prefix='bird-generated-a-') as a,tempfile.TemporaryDirectory(prefix='bird-generated-b-') as b:
        left=generate(Path(a),zone,17,946684800);right=generate(Path(b),zone,393,1577836800)
        for name,x,y in zip(('clock zones.h','file routes.json'),left[:2],right[:2]):compare(name,x,y)
        assert left[2]==right[2];print('systems',left[2]);print('matches checked-in zones.h:',left[0]==(ROOT/'apps/clock/zones.h').read_bytes())
    return 0
if __name__=='__main__':raise SystemExit(main())
