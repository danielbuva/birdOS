#!/usr/bin/env python3
"""Actual linked early/later ELF memory and compiler frame inventory.
BSS is reserved virtual storage, not measured RSS. A linked per-function
stack frame is not a deepest nested stack measurement.
"""
import argparse, hashlib, json, os, pathlib, re, subprocess, tempfile
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('repo',type=pathlib.Path);p.add_argument('out',type=pathlib.Path)
p.add_argument('looks',nargs='*');p.add_argument('--expect-head',required=True)
p.add_argument('--cc',type=pathlib.Path,required=True);a=p.parse_args()
repo,out,cc=(x.resolve() for x in (a.repo,a.out,a.cc))
if out==repo or repo in out.parents:p.error('scratch outside checkout required')
head=subprocess.check_output(['git','-C',repo,'rev-parse','HEAD'],text=True).strip()
if not head.startswith(a.expect_head):p.error('review source identity')
inventory=sorted(x.parent.name for x in (repo/'launcher').glob('*/look.h'))
if set(a.looks)-set(inventory):p.error('unknown look')
out.mkdir(exist_ok=False)
def inspect(binary,look):
    sections={}
    for line in subprocess.check_output(['readelf','-SW',binary],text=True).splitlines():
        m=re.match(r'^\s*\[\s*(\d+)\]\s+(\S+)\s+(\S+)\s+[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+([0-9a-fA-F]+)\s+\S+\s+([A-Za-z]+)',line)
        if m:
            _,name,kind,size,flags=m.groups()
            if 'A' in flags:sections[name]={'size':int(size,16),'type':kind,'flags':flags}
    if not all(k in sections for k in ('.text','.rodata','.bss')):raise RuntimeError('ELF sections missing')
    loads=[]
    for line in subprocess.check_output(['readelf','-lW',binary],text=True).splitlines():
        f=line.split()
        if f and f[0]=='LOAD':
            loads.append({'file':int(f[4],16),'mem':int(f[5],16)})
    if not loads:raise RuntimeError('no LOAD segments')
    live=set(re.findall(r'\(\.text\.([^)]+)\)',pathlib.Path(str(binary)+'.map').read_text()))
    stack=[]
    for line in pathlib.Path(str(binary)+'.su').read_text().splitlines():
        f=line.split('\t')
        if len(f)!=3:raise RuntimeError('unexpected compiler stack record')
        origin,depth,kind=f
        name=origin.rsplit(':',1)[-1]
        if name in live:stack.append({'name':name,'source':origin,'bytes':int(depth),'kind':kind})
    if not stack:raise RuntimeError('no linked stack records')
    look_frames=[x for x in stack if f'/launcher/{look}/' in x['source']]
    max_frame=max(stack,key=lambda x:x['bytes'])
    look_frame=max(look_frames,key=lambda x:x['bytes'],default=None)
    app_frame=next((x['bytes'] for x in stack if x['name']=='application'),None)
    return {'file_bytes':binary.stat().st_size,'elf_sha256':hashlib.file_digest(binary.open('rb'),'sha256').hexdigest(),
            'sections':sections,'load_file_bytes':sum(x['file'] for x in loads),'load_mem_bytes':sum(x['mem'] for x in loads),
            'max_linked_static_frame':max_frame,'max_look_source_frame':look_frame,'application_frame':app_frame,
            'linked_functions_with_stack_record':len(stack),'linked_text_sections':len(live),
            'non_static_records':[x for x in stack if x['kind']!='static']}
rows=[]
with tempfile.TemporaryDirectory(prefix='measure-',dir=out) as work:
    work=pathlib.Path(work)
    wrapper=work/'stack-cc'
    wrapper.write_text('''#!/bin/bash
set -e
args=("$@"); out=
for ((i=0;i<${#args[@]};i++));do if [[ ${args[i]} == -o ]];then out=${args[i+1]};fi;done
test -n "$out"
exec "$BIRD_MEMORY_CC" "$@" -fstack-usage "-Wl,-Map,$out.map"
''')
    wrapper.chmod(0o755)
    env={**os.environ,'CC':str(wrapper),'BIRD_MEMORY_CC':str(cc)}
    for name in a.looks or inventory:
        row={'look':name};rows.append(row)
        try:
            with tempfile.TemporaryDirectory(prefix=name+'-',dir=work) as td:
                td=pathlib.Path(td);build=td/'build'
                proc=subprocess.run(['sh',str(repo/'tools/look/build.sh'),name,str(build)],cwd=td,env=env,capture_output=True,text=True,timeout=120,check=True)
                row.update(status='MEASURED',later=inspect(build/'bird-launcher',name),early=inspect(build/'bird-launcher-early',name))
        except (RuntimeError,OSError,subprocess.SubprocessError,ValueError) as e:
            row.update(status='UNVERIFIED',detail=str(e))
            if getattr(e,'stderr',None):row['stderr']=e.stderr[-1800:]
        print(name,row['status'],row.get('later',{}).get('sections',{}).get('.bss',{}).get('size'),row.get('detail',''),flush=True)
        (out/'results.json').write_text(json.dumps({'source':head,'scope':'actual freestanding A53 early/later ELF, static compiler frame sizes filtered by linked text section; not RSS or deepest stack','rows':rows},indent=2)+'\n')
