#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CF2: repeat actual clock zone, locale, date text, routes and catalog generation."""
import argparse,hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
PIN='77b5e45415fa684fcc42de3421a6b0f15cc9b2c137f258083850346e8f76eea8'
DATE_FILES=('tools/generate-date-text.py','generate-launcher-menu.py','launcher/menu.tsv','launcher/date-text.tsv','launcher/menu-text/glyphs.txt')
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

def generate_date(dest,seed,epoch):
    for name in DATE_FILES:
        p=dest/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,p);os.utime(p,(epoch,epoch))
    env=dict(os.environ,PYTHONHASHSEED=str(seed),SOURCE_DATE_EPOCH=str(epoch),LC_ALL='C',TZ='UTC')
    subprocess.run([sys.executable,'-B','tools/generate-date-text.py'],cwd=dest,env=env,check=True,timeout=30)
    subprocess.run([sys.executable,'-B','tools/generate-date-text.py','--check'],cwd=dest,env=env,check=True,timeout=30)
    p=dest/'launcher/date-text.generated.h'
    return p.read_bytes(),p.stat().st_mode&0o777

def date_repeatability():
    with tempfile.TemporaryDirectory(prefix='bird-date-a-') as a,tempfile.TemporaryDirectory(prefix='bird-date-other-b-') as b:
        left=generate_date(Path(a),17,946684800);right=generate_date(Path(b),393,1577836800)
        compare('date text.generated.h',left[0],right[0]);assert left[1]==right[1]
        compare('checked-in date text.generated.h',left[0],(ROOT/'launcher/date-text.generated.h').read_bytes())
        print('mode',oct(left[1]),'ten date locales; no theme inputs')

def generate_languages(dest,seed,epoch,reverse=False):
    names=['generate-launcher-menu.py','launcher/menu.tsv']
    for folder in ('launcher/menu-text','launcher/screen-text'):
        names.extend(str(path.relative_to(ROOT)) for path in (ROOT/folder).iterdir() if path.is_file())
    for name in sorted(names,reverse=reverse):
        p=dest/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,p);os.utime(p,(epoch,epoch))
    env=dict(os.environ,PYTHONHASHSEED=str(seed),SOURCE_DATE_EPOCH=str(epoch),LC_ALL='C',TZ='UTC')
    subprocess.run([sys.executable,'-B','generate-launcher-menu.py','--languages','language-out'],cwd=dest,env=env,check=True,timeout=30)
    return {p.name:(p.read_bytes(),p.stat().st_mode&0o777) for p in (dest/'language-out').iterdir()}

def language_repeatability():
    with tempfile.TemporaryDirectory(prefix='bird-locale-a-') as a,tempfile.TemporaryDirectory(prefix='bird-locale-other-b-') as b:
        left=generate_languages(Path(a),17,946684800);right=generate_languages(Path(b),393,1577836800,reverse=True)
        expected={name+'.birdlang' for name in ('de','es','fr','it','ja','ko','pt','ru','zh')}
        assert left.keys()==right.keys()==expected
        for name in sorted(left):
            compare(name,left[name][0],right[name][0]);assert left[name][1]==right[name][1]
        print('language files',len(left),'total bytes',sum(len(data) for data,_ in left.values()),'no theme inputs')

def generate_catalog(dest,seed,epoch):
    # Fictional inventory metadata only: there are no underlying content files.
    rows=(
        ('PLAY','GAME BOY','Fictional Alpha','ROMS/GB/Fictional Alpha.gb','RETROARCH','gambatte_libretro.so'),
        ('PLAY','GAME BOY','Fictional Beta','ROMS/GB/nested/Fictional Beta.gb','RETROARCH','gambatte_libretro.so'),
        ('PLAY','GAME BOY ADVANCE','Fictional Alpha','ROMS/GBA/Fictional Alpha.gba','RETROARCH','mgba_libretro.so'),
        ('PLAY','GAME BOY ADVANCE','Fictional Écho','ROMS/GBA/Fictional Écho.gba','RETROARCH','mgba_libretro.so'),
        ('LISTEN','Fictional Audio','Fictional Tone','MEDIA/LISTEN/Fictional Audio/Fictional Tone.wav','MPV','ext-mpv-general'),
        ('READ','Fictional Library','Fictional Notes','MEDIA/READ/Fictional Library/Fictional Notes.epub','KOREADER','ext-koreader'),
        ('WATCH','Fictional Video','Fictional Scene','MEDIA/WATCH/Fictional Video/Fictional Scene.mp4','MPV','ext-mpv-general'),
    )
    source=dest/'generate-launcher-catalog.py';shutil.copyfile(ROOT/source.name,source)
    inventory=dest/'input.tsv'
    inventory.write_text('section\tcategory\tdisplay_name\trelative_path\tlauncher\tcore\n'+'\n'.join('\t'.join(row) for row in rows)+'\n',encoding='utf-8')
    for p in (source,inventory):os.utime(p,(epoch,epoch))
    env=dict(os.environ,PYTHONHASHSEED=str(seed),SOURCE_DATE_EPOCH=str(epoch),LC_ALL='C',TZ='UTC')
    subprocess.run([sys.executable,'-B',source.name,'--from-inventory',inventory.name,'--output','header.h',
                    '--inventory-output','inventory.tsv','--binary-output','catalog.bin'],cwd=dest,env=env,check=True,timeout=30)
    assert inventory.read_bytes()==(dest/'inventory.tsv').read_bytes()
    files={p.name:(p.read_bytes(),p.stat().st_mode&0o777) for p in
           (dest/'header.h',dest/'inventory.tsv',dest/'catalog.bin')}
    assert not (dest/'ROMS').exists() and not (dest/'MEDIA').exists()
    return files

def catalog_repeatability():
    with tempfile.TemporaryDirectory(prefix='bird-catalog-a-') as a,tempfile.TemporaryDirectory(prefix='bird-catalog-other-b-') as b:
        left=generate_catalog(Path(a),17,946684800);right=generate_catalog(Path(b),393,1577836800)
        assert left.keys()==right.keys()=={'header.h','inventory.tsv','catalog.bin'}
        for name in sorted(left):
            compare(name,left[name][0],right[name][0]);assert left[name][1]==right[name][1]
        print('four fictional game records, two systems; three fictional media records; metadata only')

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--zone-table',type=Path,default=Path('/usr/share/zoneinfo/zone1970.tab'));ap.add_argument('--zone-sha256',default=PIN);only=ap.add_mutually_exclusive_group();only.add_argument('--date-only',action='store_true');only.add_argument('--languages-only',action='store_true');only.add_argument('--catalog-only',action='store_true');ns=ap.parse_args()
    if ns.catalog_only:catalog_repeatability();return 0
    if not ns.languages_only:date_repeatability()
    if ns.date_only:return 0
    language_repeatability()
    if ns.languages_only:return 0
    catalog_repeatability()
    if not ns.zone_table.is_file():print('SKIP: pinned zone table unavailable');return 77
    zone=ns.zone_table.read_bytes();actual=hashlib.sha256(zone).hexdigest()
    if actual!=ns.zone_sha256:print('SKIP: input differs from explicit pin',actual);return 77
    with tempfile.TemporaryDirectory(prefix='bird-generated-a-') as a,tempfile.TemporaryDirectory(prefix='bird-generated-b-') as b:
        left=generate(Path(a),zone,17,946684800);right=generate(Path(b),zone,393,1577836800)
        for name,x,y in zip(('clock zones.h','file routes.json'),left[:2],right[:2]):compare(name,x,y)
        assert left[2]==right[2];print('systems',left[2]);print('matches checked-in zones.h:',left[0]==(ROOT/'apps/clock/zones.h').read_bytes())
    return 0
if __name__=='__main__':raise SystemExit(main())
