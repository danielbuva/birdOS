# SPDX-License-Identifier: GPL-2.0-or-later
"""Optional wider author diagnostics. Original payloads remain in scratch."""
import base64
import hashlib
import json
from pathlib import Path
import re
import platform
import tarfile
import shutil
import subprocess
import sys
import tempfile

from build import fetch, digest
from inputs import LOCK, GB_OPTIONS, extract_member, member

MOON = ('mooneye.tgz', 'https://gekkio.fi/files/mooneye-test-suite/mts-20260714-0944-31510e1/mts-20260714-0944-31510e1.tar.gz', '5f0694e4e9e58441db23ff057a5ab681870d4cfaed91267e99885936db8e6f1d', 'MIT')
SAMESUITE = ('samesuite.tgz', 'https://codeload.github.com/LIJI32/SameSuite/tar.gz/f15645fb049a47ea235f6d2c9a033e72d8087901', '3d0f3ca03ae38fa9ec5f8f4049009a5a37f51e6366761b7fec8d9cf85899de19', 'X11')
RGBDS = ('rgbds-linux.tar.xz', 'https://github.com/gbdev/rgbds/releases/download/v0.8.0/rgbds-0.8.0-linux-x86_64.tar.xz', '06a157032be07745f6fec584fdb63bda84e453785d7b24cd71874e97e44128e3', 'MIT')
HOLY = ('holy-mapperel.7z', 'https://github.com/pinobatch/holy-mapperel/releases/download/v0.02/holy-mapperel-bin-0.02.7z', '70f85671e21f293599baebb662faeb06a4c04e9c9ceb283d96d4197f09e4ce7a', 'Zlib')
HOLY_SOURCE = ('holy-source.tgz', 'https://codeload.github.com/pinobatch/holy-mapperel/tar.gz/v0.02', 'ab4b6b08d3cf9d3040ce8c0a05585e06ecedb767e98d2c34135f172156521f63', 'Zlib')
API = {
    'pad_test_rom.h': ('https://api.github.com/repos/cochimbo/plumsg/contents/tests/pad_test_rom.h?ref=6e2285f1ffe9f46d4b8e24fef6635c6b9febad73', '130d71d03e697435fcb1a5172ae9f85a76b5dbd4c3d7ade1c29dcdbe5120071e', 'MIT'),
    'test_rom.h': ('https://api.github.com/repos/cochimbo/plumsg/contents/tests/test_rom.h?ref=6e2285f1ffe9f46d4b8e24fef6635c6b9febad73', 'de1e4d6f77f34413f18b4bafb8e7fafa5bcfa3ccd0b8e73807e6afa1a168a6b2', 'MIT'),
    'make_test_rom_pce.py': ('https://api.github.com/repos/hmderdoc/lamegear_triple_plus/contents/tools/make_test_rom_pce.py?ref=8bb30e8b56b456dbaf415cfe41aa49f8585b14b6', 'cfe796b7f571d2384b19a8829474dbed6aea4cc0dd201ecc722e8b4c16a6c113', 'GPL-3.0'),
}
MOON_MEMBERS = {
    'daa': ('acceptance/instr/daa', '1498d92d70592a07a2493ef764609916616f0b023b21408189e277201e6c14c1', '076e92501c142478c3b87e5d852b94732577a67972615bce3c7acba3812c2ca2'),
    'reg_f': ('acceptance/bits/reg_f', '4b193e887ee3ac82b38b796729e1503e9a78da3e1140f8bd5600d0884f2e2627', '36324ca3629e8ff1043fc8adbd8baf4f9b7b39b63e56da47c87c9e8ce1fac594'),
    'tima_reload': ('acceptance/timer/tima_reload', '1ca70c725bd1e027b07d3058839bd140eccddd9f4ca41305c4f8ab3acaff8a98', 'c2558b67e8fdb5a50f79c32bcc2bbbb92725a906be0b2ac2eedf9fdead20a010'),
}
GBA_MEMBERS = {
    'memory': ('memory/memory.gba', '21024fb6aae6343f5f0466dd54e3149de1fbeb23f78e7d85a015c983684d2f87'),
    'sram': ('save/sram.gba', 'a37ad99c31e3f805eb05a00e498b65bd78e6f43a0a139cd695bea1f88229af2c'),
}
WIDE_CASES = [
    dict(id='GB/mooneye-daa', core='gambatte', rom='daa.gb', oracle='mooneye', symbols='daa.sym', frames=2400, options={**GB_OPTIONS, 'gambatte_gb_hwmode':'GB'}),
    dict(id='GB/mooneye-reg-f', core='gambatte', rom='reg_f.gb', oracle='mooneye', symbols='reg_f.sym', frames=1200, options={**GB_OPTIONS, 'gambatte_gb_hwmode':'GB'}),
    dict(id='GB/mooneye-tima-reload', core='gambatte', rom='tima_reload.gb', oracle='mooneye', symbols='tima_reload.sym', frames=1200, options={**GB_OPTIONS, 'gambatte_gb_hwmode':'GB'}),
    dict(id='GBC/samesuite-bgpi-blocking',core='gambatte',rom='blocking_bgpi_increase.gb',oracle='samesuite',frames=1200, options={**GB_OPTIONS,'gambatte_gb_hwmode':'GBC'}),
    *[dict(id='GBA/'+name, core='mgba', rom=name+'.gba', oracle='gba', glyphs='gba-glyphs.asm', frames=1200, options={'mgba_use_bios':'OFF'}) for name in GBA_MEMBERS],
    dict(id='NES/holy-mmc1', core='nestopia', rom='holy-mmc1.nes', oracle='holy', frames=3600, options={'nestopia_favored_system':'ntsc'}),
    dict(id='SNES/spc700', core='snes9x', rom='spctest.sfc', oracle='snes', glyphs='spc-font.bin', frames=3600, final=0x557, num_offset=4),
    dict(id='MD/plumsg-pad', core='genesis_plus_gx', rom='md-pad.bin', oracle='md-pad', frames=160),
    dict(id='PCE/lamegear-pad', core='beetle_pce_fast', rom='pce-pad.pce', oracle='pce-pad', frames=160),
]


def source_file(cache, name):
    """GitHub JSON contents endpoint, lock decoded source bytes, not API metadata."""
    url, sha, _ = API[name]
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / (sha+'-'+name)
    for p in (target, cache/name):
        if p.is_file() and digest(p)==sha:
            return p
    with tempfile.TemporaryDirectory(prefix='source-',dir=cache) as tmp:
        p=Path(tmp)/'response.json'
        subprocess.run(['curl','--proto','=https','--proto-redir','=https','--fail','--silent','--show-error','--location','--retry','2','--max-time','90','--output',str(p),url],check=True)
        raw=json.loads(p.read_text())
        if raw.get('encoding')!='base64' or not 0 < raw.get('size',0) < 100000:
            raise ValueError('invalid source API response')
        body=base64.b64decode(raw['content'])
        if len(body)!=raw['size'] or hashlib.sha256(body).hexdigest()!=sha:
            raise ValueError('locked source SHA mismatch: '+name)
        p.write_bytes(body); p.replace(target)
    return target


def build_pad(cache, out, method):
    with tempfile.TemporaryDirectory(prefix='author-pad-',dir=out) as temp:
        d=Path(temp)
        if method=='md-pad':
            for name in ('pad_test_rom.h','test_rom.h'):
                shutil.copyfile(source_file(cache,name),d/name)
            (d/'buildpad.cpp').write_text('#include "pad_test_rom.h"\n#include <fstream>\nint main(int argc,char** argv){ if(argc!=2)return 2; auto b=plumsg::testrom::buildPadTest();std::ofstream f(argv[1],std::ios::binary);f.write(reinterpret_cast<const char*>(b.data()),b.size());return f?0:1;}\n')
            subprocess.run(['g++','-std=c++17','-O2','buildpad.cpp','-o','buildpad'],cwd=d,check=True,timeout=90)
            paths=[d/f'pad{i}.bin' for i in range(2)]
            for p in paths: subprocess.run([str(d/'buildpad'),str(p)],check=True,timeout=30)
            sha='f5bf0132c01062d9f63f8e54e94380ffab19fbebee392cf6e94b7833c695c675'; name='md-pad.bin'
        else:
            script=d/'make_test_rom_pce.py';shutil.copyfile(source_file(cache,script.name),script)
            paths=[d/f'run{i}'/'test.pce' for i in range(2)]
            for p in paths: subprocess.run([sys.executable,'-B',str(script),str(p.parent)],check=True,timeout=30)
            sha='bc7d28bc41341a41a2b53a022c7e1920249af253d1590ee97f613f8c80bcdb26'; name='pce-pad.pce'
        if any(digest(p)!=sha for p in paths): raise ValueError('generated author ROM mismatch: '+name)
        shutil.copyfile(paths[0],out/name)


def build_samesuite(source, tool, out):
    runner=[]
    if sys.platform!='linux':
        raise RuntimeError('pinned RGBDS requires Linux')
    if platform.machine()!='x86_64':
        qemu=shutil.which('qemu-x86_64')
        if not qemu:
            raise RuntimeError('install qemu-x86_64 to run the pinned RGBDS tools')
        runner=[qemu]
    with tempfile.TemporaryDirectory(prefix='samesuite-',dir=out) as temp:
        d=Path(temp); bindir=d/'bin';bindir.mkdir();src=d/'source';src.mkdir()
        with tarfile.open(tool) as t:
            for name in ('rgbasm','rgblink','rgbfix'):
                m=t.getmember(name)
                if not m.isfile() or m.size>16<<20: raise ValueError('bad RGBDS member')
                p=bindir/name;p.write_bytes(t.extractfile(m).read());p.chmod(0o700)
        for name in ('include/base.inc','include/common.inc','include/config.inc','include/hardware.inc','include/hexdigits.2bpp','ppu/blocking_bgpi_increase.asm'):
            p=src/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(member(source,name))
        for n in range(2):
            rom=src/f'probe{n}.gb'; obj=src/f'probe{n}.o'; sym=src/f'probe{n}.sym'
            for args in ((bindir/'rgbasm','-I','include/','-o',obj,'ppu/blocking_bgpi_increase.asm'),
                         (bindir/'rgblink','-o',rom,'-n',sym,obj),
                         (bindir/'rgbfix','-jv',rom)):
                subprocess.run([*runner,*map(str,args)],cwd=src,check=True,timeout=120)
            if digest(rom)!='ca7fec76227298fa5a0322343239d9dd8403037831423713adfffdb67b6c386c' or digest(sym)!='7eefccd3818316757ad5d4cf4845171c8e360ab9ac18e23d665ac73d55596f8f':
                raise ValueError('assembled SameSuite ROM/symbols mismatch')
        shutil.copyfile(rom,out/'blocking_bgpi_increase.gb')


def materialize_wide(cache,out,cases):
    errs={}; records={}
    def archive(lock):
        path=fetch(cache,*lock[:3]);records[lock[0]]=list(lock);return path
    for spec in cases:
        try:
            method=spec['oracle']; rom=spec['rom']; stem=Path(rom).stem
            if method=='mooneye':
                path=archive(MOON);rel,sha,sym_sha=MOON_MEMBERS[stem]
                extract_member(path,rel+'.gb',sha,out/rom)
                extract_member(path,rel+'.sym',sym_sha,out/spec['symbols'])
            elif method=='samesuite':
                build_samesuite(archive(SAMESUITE),archive(RGBDS),out)
            elif method=='gba':
                path=archive(LOCK['gba-source']); rel,sha=GBA_MEMBERS[stem]
                extract_member(path,rel,sha,out/rom)
                extract_member(path,'lib/glyphs.asm','538beb37f40b1fd56beed9253e0e9eab25444c748adba7440a2093f49e3cbcc9',out/spec['glyphs'])
            elif method=='snes':
                path=archive(LOCK['snes-roms']);extract_member(path,'spctest/spctest.sfc','3909f03d55b07081a4e9ac437ba5179731ec6c8ac3c715f712daec0f398dde63',out/rom)
                extract_member(path,'spctest/font.bin','6b1a819ad846775eb0187d5f031155c8232418036c3e970aab1800931b6d69e1',out/spec['glyphs'])
            elif method=='holy':
                import py7zr  # optional, only this explicit test requires it
                path=archive(HOLY);archive(HOLY_SOURCE)
                member_name='testroms/M1_P128K_C32K_W8K.nes'
                with py7zr.SevenZipFile(path) as z:
                    if z.getnames().count(member_name)!=1: raise ValueError('missing/ambiguous mapper ROM')
                    data=z.read([member_name])[member_name].read(1<<20)
                if hashlib.sha256(data).hexdigest()!='3d330d32bb45d41ce6c9666b80f580ff2912444b44f833ee89d062794abdfe32': raise ValueError('mapper ROM hash mismatch')
                (out/rom).write_bytes(data)
            elif method in ('md-pad','pce-pad'):
                for name in (('pad_test_rom.h','test_rom.h') if method=='md-pad' else ('make_test_rom_pce.py',)):
                    records[name]=list(API[name])
                build_pad(cache,out,method)
            else: raise ValueError('unknown wide input')
        except (ImportError,OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
            errs[spec['id']]=type(exc).__name__+': '+str(exc)[:300]
            print(spec['id'],'BLOCKED',errs[spec['id']],flush=True)
    (out/'wide-manifest.json').write_text(json.dumps({'locks':records,'errors':errs,'files':{x.name:digest(x) for x in sorted(out.iterdir()) if x.is_file()}},sort_keys=True,indent=2)+'\n')
    return errs


def gambatte_fields(data, include_halt=False):
    """Pinned StateSaver labels, lengths (big endian 24-bit), big endian values."""
    if len(data)<5 or data[:2]!=b'\0\1': return None
    i=5+int.from_bytes(data[2:5],'big'); fields={}; need={'pc','rombank','b','c','d','e','h','l'}
    if include_halt: need.add('halt')
    while i<len(data) and not need<=fields.keys():
        end=data.find(b'\0',i,min(i+48,len(data)))
        if end<0 or end+4>len(data): return None
        try: name=data[i:end].decode('ascii')
        except UnicodeDecodeError: return None
        size=int.from_bytes(data[end+1:end+4],'big');i=end+4
        if i+size>len(data): return None
        if name in need:
            if name in fields or size not in ((2,4) if name in ('pc','rombank') else (1,)): return None
            fields[name]=int.from_bytes(data[i:i+size],'big')
        i+=size
    return fields if need<=fields.keys() else None


def mooneye_status(fields,rom,symbols):
    if fields is None: return None
    hits=re.findall(r'^([0-9a-f]{2}):([0-9a-f]{4}) quit@halt_execution_0$',symbols,re.M)
    if len(hits)!=1: raise ValueError('ambiguous author terminal symbol')
    bank,pc=(int(x,16) for x in hits[0]);off=bank*0x4000+(pc-0x4000)
    if bank!=1 or rom[off-1:off+2]!=b'\x40\x18\xfe': raise ValueError('wrong author terminal bytes')
    # These exact author cartridges are MBC0 32KiB: Gambatte's Mbc0
    # saveState does not set rombank, and fixed ROM maps bank 1 at 4000.
    if len(rom)!=32768 or rom[0x147:0x149]!=b'\0\0': return None
    if fields['pc']!=pc or fields['rombank']!=0: return None
    regs=[fields[x] for x in 'bcdehl']; detail='terminal PC %04x fixed bank %d, B/C/D/E/H/L %s'%(pc,bank,'/'.join(f'{r:02x}' for r in regs))
    return {'status':'PASS' if regs==[3,5,8,13,21,34] else 'FAIL' if regs==[0x42]*6 else 'UNRESOLVED','detail':detail}


def samesuite_status(fields,ram,rom):
    # SameSuite base.inc: result code at CFFE, then Fibonacci or 42 regs,
    # LD B,B; HALT; NOP. Test-specific expected C000..C007 palette index bytes.
    sig=b'\x40\x76\x00'; pc=rom.find(sig)
    if rom[0x143]!=0x80 or pc!=0x52c or rom.count(sig)!=1: raise ValueError('wrong native CGB author terminal')
    if fields is None or not fields.get('halt') or fields['pc'] not in (pc+1,pc+2): return None
    if len(ram)!=32768 or fields['rombank']!=0: return {'status':'UNRESOLVED','detail':'native CGB RAM/fixed bank not established'}
    regs=[fields[x] for x in 'bcdehl']; actual=ram[:8]; want=bytes([0xc4,0xc5]*4); code=ram[0xffe]
    detail=f'32KiB CGB RAM, terminal {fields["pc"]:04x}, result {code:02x}, actual {actual.hex()}/expected {want.hex()}, regs '+','.join(f'{v:02x}' for v in regs)
    if code==ord('P') and regs==[3,5,8,13,21,34] and actual==want: status='PASS'
    elif code==ord('F') and regs==[0x42]*6 and actual!=want: status='FAIL'
    else: status='UNRESOLVED'
    return {'status':status,'detail':detail}


def holy_status(image,ram,rom):
    """Mapperel author result in actual 2KB RAM and exact ROM-font label."""
    if len(ram)!=2048 or image.width!=256 or image.height not in (224,240): return None
    chr_off=16+rom[4]*16384; font=rom[chr_off:chr_off+1024]
    if len(font)!=1024: return None
    expected='DETAILED TEST RESULT: '+f'{ram[31]:02X}{ram[32]:02X}'
    def match(x,y):
        for i,ch in enumerate(expected):
            tile=font[(ord(ch)&63)*16:(ord(ch)&63)*16+16]
            for row in range(8):
                mask=tile[row]|tile[row+8]
                for col in range(8):
                    px=image.getpixel((x+i*8+col,y+row)); actual=px[0]>128  # author palette: blue background, light yellow text
                    if actual!=bool(mask&(128>>col)): return False
        return True
    if not any(match(16,y) for y in range(48,73)): return None
    mapper,prg,chrrom,chrbank,chrerr,saved,wram,wrbank,wrerr,drvprg,drvchr=[ram[x] for x in (0x15,0x17,0x18,0x19,0x1a,0x1b,0x1c,0x1d,0x1e,0x1f,0x20)]
    good=(mapper==1 and prg==31 and chrrom!=0 and chrbank==3 and chrerr==0 and saved==0 and wram!=0 and wrbank==0 and wrerr==0 and drvprg==drvchr==0)
    return {'status':'PASS' if good else 'FAIL','detail':f'mapper {mapper}, PRG {(prg+1)*4}K, CHR {(chrbank+1)*8}K ROM={chrrom!=0} err={chrerr:02x}, WRAM {(wrbank+1)*8}K present={wram!=0} err={wrerr:02x}, saved={saved!=0}, code={drvprg:02x}{drvchr:02x}'}


# Actual single-button input schedule (libretro ids), idle at both ends.
MD_STAGES=(None,4,5,6,7,0,8,1,3,None)
PCE_STAGES=(None,4,7,5,6,8,0,2,3,None)

def pad_mask(method,frame):
    stages=MD_STAGES if method=='md-pad' else PCE_STAGES
    stage=max(0,min(len(stages)-1,(frame-40)//12+1)) if frame>=40 else 0
    button=stages[stage]
    return stage,0 if button is None else 1<<button


def md_pad_sample(image,ram,stage):
    if len(ram)!=65536 or image.size!=(320,224): return None
    hi,lo=(ram[1],ram[0]) if sys.byteorder=='little' else ram[:2]
    button=MD_STAGES[stage]; bits={4:(1,1),5:(2,2),6:(4,0),7:(8,0),0:(16,0),8:(32,0),1:(0,16),3:(0,32)}
    h,l=bits.get(button,(0,0)); rgbcode=(h<<1)|((l&0x30)<<5)
    want=(bool(rgbcode&0x00e),bool(rgbcode&0x0e0),bool(rgbcode&0xe00))
    pixels=list(image.crop((152,104,168,120)).getdata()); actual=tuple(v>0 for v in pixels[0]);
    good=hi&63==63^h and lo&63==51^l and len(set(pixels))==1 and actual==want
    return good,f'{hi&63:02x}/{lo&63:02x}:{pixels[0][0]},{pixels[0][1]},{pixels[0][2]}'


def pad_status(method,samples):
    stages=MD_STAGES if method=='md-pad' else PCE_STAGES
    if len(samples)!=len(stages) or any(len(samples.get(i,[]))<3 for i in range(len(stages))): return None
    if method=='md-pad':
        good=all(v[0] for s in samples.values() for v in s)
        detail='TH high/low + backdrop, '+','.join(samples[i][-1][1] for i in range(len(stages)))
    else:
        idle=samples[0][0]  # two active-low idle nibbles; high bits depend on modeled region
        bits={4:1,7:2,5:4,6:8,8:1,0:2,2:4,3:8}
        good=idle&15==14 and all(all(v==((idle-bits.get(btn,0))&255) for v in samples[i]) for i,btn in enumerate(stages))
        detail='VBlank RAM hash deltas '+','.join('/'.join(f'{v:02x}' for v in sorted(set(samples[i]))) for i in range(len(stages)))
    return {'status':'PASS' if good else 'FAIL','detail':detail}
