#!/usr/bin/env python3
"""Measure actual theme early/later program and exact standalone theme gzip member.
No external assets, theme installation, base archive or device work. Uses normal
freestanding build and current composition entry/pack routines. External-pack
required themes are explicitly binary-only; no full-size claim for either.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('repo', type=Path); p.add_argument('out', type=Path)
    p.add_argument('looks', nargs='*'); p.add_argument('--expect-head', default='d4211422'); a = p.parse_args()
    repo, out = a.repo.resolve(), a.out.resolve()
    if repo == out or repo in out.parents:
        p.error('scratch output outside checkout required')
    head = subprocess.check_output(['git', '-C', repo, 'rev-parse', 'HEAD'], text=True).strip()
    if not head.startswith(a.expect_head):
        p.error('review source identity')
    inventory = sorted(x.parent.name for x in (repo/'apps').glob('*/app.tsv') if re.search(r'^menu\t', x.read_text(), re.M))
    if set(a.looks)-set(inventory): p.error('unknown look')
    out.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0,str(repo/'kernel/rocknix/provision'))
    import themes
    rows=[]
    for name in a.looks or inventory:
        row={'look':name}; rows.append(row)
        with tempfile.TemporaryDirectory(dir=out,prefix=name+'-') as wd:
            wd=Path(wd)
            proc=subprocess.run(['sh',repo/'tools/look/build.sh',name,wd],capture_output=True,text=True,timeout=120)
            if proc.returncode:
                row['status']='UNVERIFIED'; row['detail']=proc.stderr[-4000:]
            else:
                # All normal app scripts use tools/look/build.sh (xmbird's
                # wrapper delegates). Additional ordinary early data is the
                # checked-in Goshawk art file copied by apps/goshawk/build.sh.
                files={'menu': (wd/'bird-launcher-early').read_bytes()}
                if name=='goshawk': files['art.gsk']=(repo/'apps/goshawk/art.gsk').read_bytes()
                part=[themes.entry(themes.FILES,0o40755,number=1)]
                for number,(key,data) in enumerate(sorted(files.items()),2):
                    where,mode=(themes.MENU,0o100755) if key=='menu' else (f'{themes.FILES}/{key}',0o100644)
                    part.append(themes.entry(where,mode,data,number))
                compressed=themes.packed(part)
                row.update(status='BINARY_ONLY' if name in {'artbook','plumage'} else 'MEASURED',
                    early_files={k:len(v) for k,v in files.items()},
                    early_bytes=sum(map(len,files.values())), later_bytes=(wd/'bird-launcher').stat().st_size,
                    early_elf_sha256=hashlib.sha256(files['menu']).hexdigest(),
                    theme_gzip_member_bytes=len(compressed),
                    theme_gzip_sha256=hashlib.sha256(compressed).hexdigest())
        (out/'results.json').write_text(json.dumps({'source':head,'scope':'host real early/later programs, exact standalone theme cpio gzip member (not whole archive or delta)','rows':rows},indent=2)+'\n')
        print(name,row.get('status'),row.get('theme_gzip_member_bytes',''),flush=True)

if __name__=='__main__': main()
