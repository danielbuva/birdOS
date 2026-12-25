#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run ordinary, independently checked simulated-card save preservation cases.

The real converter and existing card builders are used. No physical devices,
malformed filesystem inputs, game execution, or production releases.
Use bounded --start/--count batches; only completed unique seeds count.
"""
import argparse
import errno
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
MIB = 1 << 20


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fixtures():
    p = ROOT / 'kernel/rocknix/tests/test-converter.py'
    spec = importlib.util.spec_from_file_location('converter_fixtures', p)
    f = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(f)
    return f


def independent_exfat(f, card, expected, offset):
    with card.open('rb') as stream:
        data = f.card_parts.Data(stream)
        assert data.base == offset
        for key, want in expected.items():
            name = key.split(':', 1)[1]
            (_, attrs, _, size, _), clusters = data.find(name)
            assert not attrs & 0x10
            h = hashlib.sha256(); left = size
            for c in clusters:
                n = min(left, data.cluster)
                h.update(data.read(data.at(c), n)); left -= n
            assert left == 0 and h.hexdigest() == want, f'save/state differs: {name}'


def sparse_partition(card, part, start, length):
    with card.open('rb') as src, part.open('wb') as dst:
        dst.truncate(length)
        end = start + length; at = start
        while at < end:
            try:
                data = os.lseek(src.fileno(), at, os.SEEK_DATA)
            except OSError as e:
                if e.errno == errno.ENXIO:  # ENXIO, no more allocated ranges
                    break
                raise
            if data >= end:
                break
            hole = min(end, os.lseek(src.fileno(), data, os.SEEK_HOLE))
            src.seek(data); dst.seek(data-start)
            left = hole-data
            while left:
                b = src.read(min(left, MIB)); assert b
                dst.write(b); left -= len(b)
            at = hole


def independent_other(card, expected, kind, offset, length):
    with tempfile.TemporaryDirectory(prefix='matrix-read-', dir=card.parent) as td:
        td = Path(td); part = td/'partition.img'
        if kind == 'ext4':
            sparse_partition(card, part, offset, length)
        for i, (key, want) in enumerate(expected.items()):
            name = key.split(':', 1)[1]; output = td/f'file-{i}'
            logical_size=None; inline_size=None
            if kind == 'ext4':
                stat=subprocess.run(['debugfs','-R',f'stat "/{name}"',str(part)],check=True,capture_output=True,text=True).stdout
                logical_size=int(re.search(r'\bSize:\s*(\d+)',stat)[1])
                inline=re.search(r'Size of inline data:\s*(\d+)',stat)
                if inline: inline_size=int(inline[1])
                subprocess.run(['debugfs','-R',f'dump "/{name}" "{output}"',str(part)],check=True,capture_output=True)
            else:
                subprocess.run(['mcopy','-i',f'{card}@@{offset}',f'::/{name}',str(output)],check=True,capture_output=True)
            assert output.is_file(), f'expected file missing: {name}'
            # e2fsprogs debugfs dump includes the full inline_data storage,
            # which exceeds the inode's logical file length for short saves.
            actual=output.stat().st_size
            if logical_size is not None and actual!=logical_size:
                assert inline_size==actual and logical_size<=actual, f'unexpected independent dump length: {name}'
            with output.open('rb') as stream:
                got=hashlib.file_digest(stream,'sha256').hexdigest() if logical_size is None else digest(stream.read(logical_size))
                assert got==want, f'save/state differs: {name}'


def verify(manifest, card, side):
    f=fixtures(); m=json.loads(manifest.read_text()); kind, at, length=m['Volume']
    if side=='progress':
        # Model ordinary gameplay changing the first byte of one existing
        # battery save, with no allocation or volume metadata change. Only
        # our own named disposable regular working image may be written.
        assert card.absolute()==manifest.parent.absolute()/'working.img'
        assert stat.S_ISREG(card.lstat().st_mode) and not card.is_symlink()
        independent_exfat(f,card,m['Target'],144*MIB)
        with os.fdopen(os.open(card,os.O_RDWR|os.O_NOFOLLOW),'r+b') as stream:
            data=f.card_parts.Data(stream);assert data.base==144*MIB
            name=m['ProgressPath'].split(':',1)[1];assert name.startswith('Saves/')
            (_,attrs,_,size,_),clusters=data.find(name);assert size>0 and clusters and not attrs&0x10
            pos=data.at(clusters[0]);old=data.read(pos,1);stream.seek(pos);stream.write(bytes([old[0]^255]));stream.flush();os.fsync(stream.fileno())
        independent_exfat(f,card,m['TargetAfter'],144*MIB)
    elif side in ('target','new'):
        independent_exfat(f,card,m['TargetAfter'] if side=='new' else m['Target'],144*MIB)
    elif kind=='exfat':
        independent_exfat(f,card,m['Source'],at*MIB)
    else:
        independent_other(card,m['Source'],kind,at*MIB,length*MIB)


def case(seed, f, folder, base):
    rng = random.Random(seed ^ 0xB17D2026)
    layout = [f.muos, f.knulli, f.rocknix, f.stock, f.birdos][seed%5]
    kind = layout.__name__
    # Ordinary filenames, with distinct near-matching and duplicate stem game
    # paths. The compatible save has an unambiguous unique title; other original
    # save/state bytes are independently accounted for in the verified backup.
    prefix = ['Practice', '保存', 'Café', 'A very long original diagnostic title ' * 3,
              'Twin names A', 'Twin names B', 'Two folders'][seed%7]
    stem = f'{prefix}-{seed}'; game = stem+'.gba'
    battery = rng.randbytes([1,511,512,513,32768,131071][(seed//6)%6])
    state = rng.randbytes([17,4096,65537][(seed//36)%3])
    gamebytes = rng.randbytes(4096)  # opaque, never executed
    answers = {'folders':{},'cores':{}}
    target_save=f'Saves/mgba_p2/GBA/{game}/{stem}.srm'
    if kind=='muos':
        part,vol=3,('exfat',400,2500); rom='ROMS/gba/'+game
        save=f'MUOS/save/file/mGBA/{stem}.srm'; oldstate=f'MUOS/save/state/mGBA/{stem}.state1'
    elif kind=='knulli':
        part,vol=5,('ext4',400,2441); rom='roms/gba/'+game
        save=f'saves/gba/{stem}.srm'; oldstate=f'saves/gba/{stem}.state.auto'; answers['cores']['MD']=True
    elif kind=='rocknix':
        part,vol=2,('ext4',144,2800); rom='roms/gba/'+game
        save=f'roms/gba/{stem}.srm'; oldstate=f'roms/savestates/gba/{stem}.state'
    elif kind=='stock':
        part,vol=1,('fat',36,2000); rom='Roms/GBA/'+game
        save=f'saves_RA/Roms/GBA/{stem}.srm'; oldstate=f'states_RA/Roms/GBA/{stem}.state'; answers['cores']['GBA']=True; answers['folders']['ARCADE']='FBNEO'
    else:
        part,vol=2,('exfat',144,2800); rom='ROMS/GBA/'+game
        save=target_save; oldstate=f'States/mgba_p2/GBA/{game}/{stem}.state'
    extra={rom:gamebytes,save:battery,oldstate:state}; source={f'{part}:{save}':digest(battery),f'{part}:{oldstate}':digest(state)}
    target={f'2:{target_save}':digest(battery)}
    only=[f'{part}:{oldstate}']
    if kind=='birdos':
        target[f'2:{oldstate}']=digest(state); only=[]
    if seed%3==1:  # same stem in another game folder, ordinary user organization
        parent=rom.rsplit('/',1)[0]
        extra[parent+'/Other/Shared Title.gba']=rng.randbytes(1024)
        extra[parent+'/Another/Shared Title.gba']=rng.randbytes(1024)
    if kind in ('knulli','rocknix') and seed%4==0:  # ext4 only; distinct case names
        other=oldstate.replace(stem,stem.swapcase())
        if other!=oldstate:
            extra[other]=rng.randbytes(117); source[f'{part}:{other}']=digest(extra[other]); only.append(f'{part}:{other}')
    card=folder/'source.img'
    fill_ratio=None
    # A small, ordinary resized ROCKNIX data partition with real allocated
    # nonzero bytes. The new image gets the entire card. No synthetic ENOSPC
    # is counted as a completed conversion.
    if kind=='rocknix' and (seed//5)%7==1:
        vol=('ext4',144,256)
        extra['personal/space-used.dat']=rng.randbytes(4096)*(212*MIB//4096)
        layout(folder,card,extra,data_mib=256)
        with tempfile.TemporaryDirectory(prefix='capacity-',dir=folder) as td:
            part=Path(td)/'data.img';sparse_partition(card,part,144*MIB,256*MIB)
            h=subprocess.check_output(['dumpe2fs','-h',str(part)],stderr=subprocess.DEVNULL,text=True)
            blocks=int(re.search(r'^Block count:\s*(\d+)',h,re.M)[1]);free=int(re.search(r'^Free blocks:\s*(\d+)',h,re.M)[1])
            fill_ratio=(blocks-free)/blocks
            assert fill_ratio>=0.8, f'near-full fixture only {fill_ratio:.1%} allocated'
    else:
        layout(folder,card,extra)
    # Independent, explicit cut settings: each forward mode sees odd/even
    # counters and each mode sees all reverse positions. q//16 advances the
    # reverse phase even when the forward counter wraps. Report them as
    # configured write counters, not physical sector-write ordinals.
    q=seed//6
    mode=seed%6; forward_cut=1+q%16; reverse_cut=1+(q+q//16-3)%20
    return {'Seed':seed,'Mode':mode,'ForwardCut':forward_cut,'ReverseCut':reverse_cut,'Image':str(base),'Card':str(card),'Checker':str(Path(__file__).resolve()),'Answers':answers,
            'Source':source,'Target':target,'OnlyBackup':only,'Volume':vol,'Layout':kind,'SourceFill':fill_ratio,
            'ProgressPath':f'2:{target_save}' if seed>=30 else '',
            'TargetAfter':{**target,f'2:{target_save}':digest(bytes([battery[0]^255])+battery[1:])} if seed>=30 else target}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify',nargs=3,metavar=('MANIFEST','CARD','SIDE'))
    parser.add_argument('--work',type=Path)
    parser.add_argument('--start',type=int,default=0); parser.add_argument('--count',type=int,default=5)
    args=parser.parse_args()
    if args.verify:
        manifest,card,side=args.verify; verify(Path(manifest),Path(card),side);return
    if args.work is None or args.start<0 or args.count<1:
        parser.error('provide --work with a nonnegative --start and positive --count')
    f=fixtures(); work=args.work.resolve(); work.mkdir(parents=True,exist_ok=True)
    # Never reuse an unverified failed case; inspect it before deciding on a rerun.
    results=work/'results.jsonl'; seen=set()
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    if results.exists():
        for line in results.read_text().splitlines():
            r=json.loads(line); assert r['commit']==commit, 'use a new work directory for a different checkout'; seen.add(r['seed'])
    basefolder=work/'base'; base=basefolder/'birdos.img'
    if not base.exists():
        basefolder.mkdir(); base=f.bird_image(basefolder)
    test=work/'matrix.test'
    subprocess.run(['go','test','-c','-tags','save_matrix','-o',str(test),'.'],cwd=ROOT/'converter',check=True)
    for seed in range(args.start,args.start+args.count):
        if seed in seen: continue
        folder=work/f'seed-{seed}'; folder.mkdir(); started=time.monotonic()
        m=case(seed,f,folder,base); manifest=folder/'manifest.json'; manifest.write_text(json.dumps(m,ensure_ascii=False))
        with (folder/'trial.log').open('w') as log:
            subprocess.run([str(test),'-test.run','^TestSaveMatrix$','-test.v','-test.timeout','20m'],env={**os.environ,'BIRD_MATRIX':str(manifest)},stdout=log,stderr=subprocess.STDOUT,check=True)
        record={'seed':seed,'layout':m['Layout'],'mode':m['Mode'],'forward_cut':m['ForwardCut'] if m['Mode'] in (3,5) else None,'reverse_cut':m['ReverseCut'],'seconds':round(time.monotonic()-started,3),'commit':commit,'source_fill':m['SourceFill'],'new_progress':bool(m['ProgressPath']),'source_save_state_files':len(m['Source']),'target_save_state_files':len(m['Target'])}
        with results.open('a') as stream: stream.write(json.dumps(record)+'\n'); stream.flush(); os.fsync(stream.fileno())
        print(json.dumps(record),flush=True); shutil.rmtree(folder)


if __name__=='__main__':
    main()
