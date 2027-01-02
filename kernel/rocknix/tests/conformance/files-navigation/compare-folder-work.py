#!/usr/bin/env python3
"""Compare ordinary read-only folder listing and exact canvases before/after."""
import argparse, os, subprocess, pathlib, tempfile, hashlib, sys, re
args=argparse.ArgumentParser(description=__doc__)
args.add_argument('--repo',type=pathlib.Path,default=pathlib.Path.cwd(),help='patched repository checkout')
args.add_argument('--before',type=pathlib.Path,required=True,help='baseline files.c from before the patch')
opt=args.parse_args()
P=opt.repo.resolve(); before_source=opt.before.resolve()
fixture=pathlib.Path(__file__).resolve().with_name('compare-folder-work.c')
with tempfile.TemporaryDirectory(prefix="bird-cb-files-") as tmp:
    w=pathlib.Path(tmp); card=w/'card'; card.mkdir()
    for n in ['ROMS','MEDIA','Saves','Downloads']: (card/n).mkdir()
    parent=card/'Downloads/Original documents and articles'
    leaf=parent/'Original read-only folder/Original collection'; leaf.mkdir(parents=True)
    for i in range(2048):
        p=parent/f'Original item {i:04d}.txt'; p.write_text(f'Original document {i}\n')
        os.utime(p,(1700000000,1700000000))
    (leaf/'Original note.txt').write_text('Original note\n')
    for p in card.rglob('*'): os.utime(p,(1700000000,1700000000))
    def snapshot():
        return [(str(p.relative_to(card)),p.stat().st_mode,p.stat().st_mtime_ns,p.read_bytes() if p.is_file() else None) for p in sorted(card.rglob('*'))]
    before=snapshot()
    words=w/'words'; subprocess.run([sys.executable,'-B',P/'generate-launcher-menu.py','--languages',words],check=True)
    (w/'layout').write_text('normal\n'); (w/'style').write_text('colour\n')
    for device in [None,'rg35xxsp','rgcubexx']:
        name=device or 'normal'
        counts={}
        for kind,source in [('old',before_source),('new',P/'apps/files/files.c')]:
            bin=w/kind; out=w/f'{kind}.raw'
            cmd=[os.environ.get('CC','gcc'),'-std=gnu17','-O2','-ffunction-sections','-fdata-sections','-Wl,--gc-sections','-I',P/'apps/kit','-I',P/'tools/phone',f'-DBIRD_FILES_SOURCE="{source}"']
            if device: cmd += [f'-DBIRD_CONTRACT_HEADER="{P}/devices/{device}/bird-device-contract.h"']
            subprocess.run([*cmd,fixture,P/'apps/kit/bird-kit.c',P/'apps/kit/qrcodegen.c','-o',bin],check=True)
            proc=subprocess.run([bin,card,out],env={**os.environ,'TZ':'UTC','LC_ALL':'C','KIT_WORDS':str(words),'KIT_LANGUAGE':'en','KIT_LAYOUT':str(w/'layout'),'KIT_LAYOUT_STYLE':str(w/'style')},check=True,capture_output=True,text=True)
            counts[kind]=[tuple(map(int, re.fullmatch(r'(\d+) rows=(\d+) here_scans=(\d+) widths=(\d+) selected=(\d+)',line).groups())) for line in proc.stdout.splitlines()]
            print(name,kind,proc.stdout,sep='\n',flush=True)
        assert len(counts['old'])==len(counts['new'])==7
        for old_count,new_count in zip(counts['old'],counts['new']):
            i,rows,scans,widths,selected=old_count
            assert new_count[:2]==(i,rows) and new_count[-1]==selected
            assert scans==rows and new_count[2]==1
            assert new_count[3]<=widths
        assert sum(r[3] for r in counts['new'])<sum(r[3] for r in counts['old'])
        old=(w/'old.raw').read_bytes(); new=(w/'new.raw').read_bytes()
        assert old==new,name
        print(name,'all exact listing bytes, metadata and seven canvases',hashlib.sha256(old).hexdigest(),flush=True)
    assert before==snapshot()
