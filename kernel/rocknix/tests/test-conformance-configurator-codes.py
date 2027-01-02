#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CE: generated append-only chooser code identities, ordinary copied inputs."""
import importlib.util,json,pathlib,shutil,subprocess,sys,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[3]

def main():
    with tempfile.TemporaryDirectory(prefix='bird-codes-positive-') as tmp:
        dest=pathlib.Path(tmp)
        for name in ('configurator/build-codes.py','site/catalog.json','site/codes.json'):
            p=dest/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,p)
        for p in ROOT.glob('apps/*/app.tsv'):
            target=dest/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
        src=dest/'configurator/build-codes.py';spec=importlib.util.spec_from_file_location('codes_copy',src);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        file=dest/'site/codes.json';original=file.read_bytes();old=json.loads(original);catalog=json.loads((dest/'site/catalog.json').read_text())
        for added in (False,True):
            file.write_bytes(original)
            if added:
                # New app identity in disposable catalogue metadata only.
                p=dest/'apps/fictional-ordinary-app/app.tsv';p.parent.mkdir();p.write_text('birdapp\t1\nid\tfictional-ordinary-app\n')
            reference={k:old[k]+[x for x in now if x not in old[k]] for k,now in (
                ('presets',[p['id'] for p in catalog['presets']]),('roots',[r['id'] for r in catalog['menu']['roots']]),('items',m.wanted(catalog)))}
            expected=('{\n'+',\n'.join(f'  "{k}": '+json.dumps(v) for k,v in reference.items())+'\n}\n').encode()
            subprocess.run([sys.executable,'-B',str(src)],check=True,cwd=dest,timeout=20)
            assert file.read_bytes()==expected
            observed=json.loads(expected)
            for k in old:assert observed[k][:len(old[k])]==old[k]
            if added:assert 'apps fictional-ordinary-app' in observed['items'] and len(observed['items'])==len(old['items'])+1
            else:assert expected==original
            subprocess.run([sys.executable,'-B',str(src),'--check'],check=True,cwd=dest,timeout=20)
            print('PASS', 'new fictional app appended, previous identities preserved' if added else 'existing code file byte-identical')
    return 0
if __name__=='__main__':raise SystemExit(main())
