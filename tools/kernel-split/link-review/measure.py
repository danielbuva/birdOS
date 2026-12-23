from pathlib import Path
from elftools.elf.elffile import ELFFile
import hashlib,sys,subprocess,re
from collections import Counter
basefile, imagefile, elffile, branchfile = map(Path,sys.argv[1:5])
base=basefile.read_bytes(); image=imagefile.read_bytes()
with elffile.open('rb') as f:
    e=ELFFile(f)
    syms={s.name:s['st_value'] for s in e.get_section_by_name('.symtab').iter_symbols()}
origin=syms['_text']
start,end=(syms[n]-origin for n in ('__bird_late_start','__bird_late_end'))
assert 0<=start<end<=len(image) and start%4096==end%4096==0
assert syms['__bird_unclassified_start']==syms['__bird_unclassified_end'], 'unclassified ordinary text remains'
def normalized(name):
    return re.sub(r'(?:(?:\.(?:constprop|isra|part|cold|llvm)(?:\.[0-9a-f]+)?)+)$','',name)
ran={normalized(x.strip()) for x in Path(sys.argv[5]).read_text().splitlines() if x.strip() and not x.startswith('#')}
with elffile.open('rb') as f:
    e=ELFFile(f)
    funcs=[s for s in e.get_section_by_name('.symtab').iter_symbols() if s['st_info']['type']=='STT_FUNC']
    counts=Counter(normalized(s.name) for s in funcs)
    late_funcs=[s for s in funcs if origin+start<=s['st_value']<origin+end]
    found=[s.name for s in late_funcs if normalized(s.name) in ran or counts[normalized(s.name)] != 1]
assert not found,found
print('late linked functions',len(late_funcs),'total',len(funcs),'observed or duplicates in late',len(found))
def packed(b): return len(subprocess.check_output(['zstd','-q','-19','-T1','--check','-c'],input=b))
# Use existing reversible encoding for a separate, matched comparison.
# This produces counts only. No staged boot image is written.
import runpy
branch=runpy.run_path(str(branchfile))
def report(label,a,b,mark=0):
    late=b[start:end]
    early=b[:start]+bytes(end-start)+b[end:]
    assert early[:start]+late+early[end:]==b
    whole=packed(a)+mark; combined=packed(b)+mark; first=packed(early)+mark; second=packed(late)+mark
    print(label, f'control={whole} reordered_full={combined} early={first} late={second} saving={whole-first} estimated_ms={(whole-first)/23800:.3f}')
print('baseline Image',len(base),hashlib.sha256(base).hexdigest())
print('reordered Image',len(image),hashlib.sha256(image).hexdigest())
print('late page start/end',hex(start),hex(end),'raw',end-start,'pages',(end-start)//4096)
report('zstd',base,image)
a=branch['change'](base,1); b=branch['change'](image,1)
assert branch['change'](a,-1)==base and branch['change'](b,-1)==image
report('branch+zstd',a,b,len(branch['MARK']))
