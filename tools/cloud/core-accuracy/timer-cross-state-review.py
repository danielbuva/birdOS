#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bidirectional actual Gambatte saved-state continuation audit."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys

from build import fetch, digest
from compare import output_json
from inputs import GB_OPTIONS, CASES, materialize, extract_member
from observe import observe, rgb_frame
from wide import MOON, MOON_MEMBERS, gambatte_fields, mooneye_status

HERE = Path(__file__).resolve().parent
TIMER = runpy.run_path(str(HERE / "timer-compare.py"))["TIMER_MEMBERS"]
ORIGINAL = runpy.run_path(str(HERE / "timer-state-review.py"))["ram_diagnostic"]
POINTS = (1, 2, 3, 4, 8, 16, 32, 64)
FOLLOW = 6
SIDES = ("old", "new")


def fields(data):
    if len(data) < 5 or data[:2] != b"\0\1":
        raise ValueError("unexpected state version")
    prefix_end = 5 + int.from_bytes(data[2:5], "big")
    result = {"<header>": data[:prefix_end]}
    i = prefix_end
    while i < len(data):
        end = data.index(b"\0", i)
        name = data[i:end].decode("ascii")
        n = int.from_bytes(data[end+1:end+4], "big")
        i = end+4
        if name in result or i+n > len(data):
            raise ValueError("invalid state field")
        result[name] = data[i:i+n]
        i += n
    return result


def details(data):
    f = fields(data)
    num = lambda k: int.from_bytes(f[k], "big")
    h = f["hram"]
    return dict(cc=num("cc"), pc=num("pc"), ldivup=num("ldivup"),
                ltimaup=num("ltimaup"), tmatime=num("tmatime"),
                div=h[0x104], tima=h[0x105], tma=h[0x106],
                tac=h[0x107], irq=h[0x10f])


def sha(data):
    return hashlib.sha256(data).hexdigest()


def child(core, assets, case, frames, out, restore):
    spec = json.loads(case.read_text())
    expected_ram = spec.pop("ram_size")
    symbols = spec.pop("symbols", None)
    rom = (assets/spec["rom"]).read_bytes()
    symbols = (assets/symbols).read_text() if symbols else None
    spec.update(oracle="state-probe", frames=frames)
    out.mkdir()
    rows, audio = [], {}
    def audio_checkpoint(frame, pcm):
        if len(pcm)%4:
            raise RuntimeError("non-stereo PCM")
        audio[frame] = dict(samples=len(pcm)//4, sha256=sha(pcm))
    def checkpoint(frame, data, ram, picture):
        if len(ram)!=expected_ram or (frame and picture is None):
            raise RuntimeError("unexpected actual RAM or missing software picture")
        f = fields(data)
        term = mooneye_status(gambatte_fields(data), rom, symbols) if symbols else None
        row = dict(frame=frame, state=sha(data), state_size=len(data),
                   shape={k:len(v) for k,v in f.items()}, ram=sha(ram),
                   picture=sha(rgb_frame(picture).tobytes()) if picture else None,
                   audio=audio.pop(frame) if frame else None,
                   terminal=term["status"] if term else None,
                   timer=details(data))
        rows.append(row)
        (out/f"{frame:04d}.state").write_bytes(data)
    value = observe(core,spec,assets,out/"picture.png",checkpoint=checkpoint,
                    restore=restore.read_bytes() if restore else None,
                    audio_checkpoint=audio_checkpoint,capture_restore=restore is not None)
    if (value.get("detail")!="no author terminal marker within bounded run" or
            value.get("runs")!=frames or value.get("options")!=spec["options"] or
            len(rows)!=frames+bool(restore) or audio):
        raise RuntimeError("state review negotiation/run failed: "+str(value))
    output_json(out/"trace.json",rows)


def run(core, assets, case, frames, out, restore=None):
    cmd=[sys.executable,"-B",str(Path(__file__).resolve()),"--child",str(core),
         str(assets),str(case),str(frames),str(out)]
    if restore:
        cmd.append(str(restore))
    proc=subprocess.run(cmd,capture_output=True,text=True,timeout=100)
    (out/"stderr.log").write_text(proc.stderr) if out.exists() else None
    if proc.returncode:
        raise RuntimeError("child failed: "+proc.stderr[-1000:])
    return json.loads((out/"trace.json").read_text())


def assets_and_cases(cache,out):
    assets=out/"assets"
    if materialize(cache,assets,1,[CASES[0],CASES[2]]):
        raise RuntimeError("author motion assets unavailable")
    archive=fetch(cache,*MOON[:3])
    specs={}
    opts={**GB_OPTIONS,"gambatte_gb_hwmode":"GB"}
    for n,checksum in TIMER.items():
        extract_member(archive,"acceptance/timer/"+n,checksum,assets/n)
        if n.endswith(".gb"):
            stem=n[:-3]
            specs[stem]=dict(rom=n,symbols=stem+".sym",options=opts,ram_size=8192)
    for stem in ("daa","reg_f"):
        path,romhash,symhash=MOON_MEMBERS[stem]
        for ext,h in ((".gb",romhash),(".sym",symhash)):
            extract_member(archive,path+ext,h,assets/(stem+ext))
        specs[stem]=dict(rom=stem+".gb",symbols=stem+".sym",options=opts,ram_size=8192)
    for delay,toggle,name in ((0,False,"ordinary"),(1,False,"pending"),(8,True,"toggle")):
        (assets/(name+".gb")).write_bytes(ORIGINAL(delay,toggle))
        specs[name]=dict(rom=name+".gb",options=opts,ram_size=8192)
    specs["dmg-acid2"]=dict(rom="dmg-acid2.gb",options=opts,ram_size=8192)
    specs["cgb-acid2"]=dict(rom="cgb-acid2.gbc",options={**opts,"gambatte_gb_hwmode":"GBC"},ram_size=32768)
    spec_dir=out/"cases";spec_dir.mkdir()
    for name,spec in sorted(specs.items()):
        output_json(spec_dir/(name+".json"),spec)
    output_json(out/"assets.json",{p.name:digest(p) for p in sorted(assets.iterdir()) if p.is_file()})
    return assets, {name:spec_dir/(name+".json") for name in sorted(specs)}


def diff_rows(a,b):
    # Exact output/state digests independent from timer diagnostic verdict.
    return [k for k in ("state","ram","picture","audio","terminal","shape") if a[k]!=b[k]]


def field_delta(a,b):
    x,y=fields(a.read_bytes()),fields(b.read_bytes())
    changed=sorted(k for k in x.keys()|y.keys() if x.get(k)!=y.get(k))
    h1,h2=x.get("hram",b""),y.get("hram",b"")
    return dict(fields=changed, hram=[i for i,(v,w) in enumerate(zip(h1,h2)) if v!=w])


def analyze_point(origin,control,cross,source_dir,control_dir,cross_dir,point):
    same=[]; different=[]; eventual=[]
    fields_changed=set();io_changed=set()
    immediate=diff_rows(control[0],cross[0])
    initial_shape=control[0]["shape"]==cross[0]["shape"]
    for index in range(1,FOLLOW+1):
        ref=origin[index]
        a,b=control[index],cross[index]
        s=diff_rows(ref,a)
        d=diff_rows(a,b)
        if s:same.append([index,s])
        if d:
            different.append([index,d])
            delta=field_delta(control_dir/f"{index:04d}.state",cross_dir/f"{index:04d}.state")
            fields_changed.update(delta["fields"]);io_changed.update(delta["hram"])
            eventual.append([index,a["timer"],b["timer"],a["terminal"],b["terminal"]])
    immediate_delta=field_delta(control_dir/"0000.state",cross_dir/"0000.state") if immediate else dict(fields=[],hram=[])
    source=origin[0]
    return dict(point=point,source_terminal=source["terminal"],source_timer=source["timer"],
                load_shape_equal=initial_shape,immediate_difference=immediate,
                immediate_fields=immediate_delta,same_version_differences=same,
                continuation_differences=different,changed_fields=sorted(fields_changed),
                hram_offsets=sorted(io_changed),first_difference=eventual[0] if eventual else None,
                last_difference=eventual[-1] if eventual else None)


def main():
    if len(sys.argv)>1 and sys.argv[1]=="--child":
        _,_,core,assets,case,frames,out,*state=sys.argv
        child(Path(core),Path(assets),Path(case),int(frames),Path(out),Path(state[0]) if state else None)
        return 0
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path);p.add_argument("--cache",required=True,type=Path)
    p.add_argument("--old",required=True,type=Path);p.add_argument("--new",required=True,type=Path)
    p.add_argument("--jobs",type=int,default=5)
    a=p.parse_args()
    if not 1<=a.jobs<=6:p.error("jobs must be 1..6")
    out,cache=a.out.resolve(),a.cache.resolve();root=HERE.parents[2]
    if any(path==root or root in path.parents for path in (out,cache)) or cache==out or out in cache.parents:
        p.error("independent output/cache must be outside source tree")
    out.mkdir()
    cores={"old":a.old.resolve(strict=True),"new":a.new.resolve(strict=True)}
    output_json(out/"builds.json",{k:digest(v) for k,v in cores.items()})
    assets,cases=assets_and_cases(cache,out)
    origins=out/"origins";origins.mkdir()
    source={}
    for name,case in cases.items():
        for side in SIDES:
            folder=origins/(name+"-"+side)
            source[name,side]=run(cores[side],assets,case,max(POINTS)+FOLLOW,folder)
        print("captured",name,flush=True)
    # Each repeat reopens the exact same immutable saved bytes. Compare with
    # independently restored same-side controls and uninterrupted continuation.
    for repeat in (1,2):
        rep=out/f"run-{repeat}";rep.mkdir()
        def one(item):
            name,side,point=item
            other="new" if side=="old" else "old"
            folder=rep/f"{name}-{side}-{point}";folder.mkdir()
            src=origins/(name+"-"+side)
            state=src/f"{point:04d}.state"
            control=run(cores[side],assets,cases[name],FOLLOW,folder/"control",state)
            cross=run(cores[other],assets,cases[name],FOLLOW,folder/"cross",state)
            return name,side,analyze_point(source[name,side][point-1:point+FOLLOW],control,cross,src,folder/"control",folder/"cross",point)
        items=[(name,side,point) for name in cases for side in SIDES for point in POINTS]
        report={}
        with ThreadPoolExecutor(max_workers=a.jobs) as pool:
            for name,side,row in pool.map(one,items):
                key=f"{name}/{side}/{row['point']}"
                report[key]=row
                print(repeat,key,bool(row["immediate_difference"]),bool(row["continuation_differences"]),flush=True)
        output_json(rep/"results.json",report)
    first=json.loads((out/"run-1/results.json").read_text());second=json.loads((out/"run-2/results.json").read_text())
    summary={"identical_reports":first==second,"points":len(first),"programs":len(cases)}
    for side in SIDES:
        rows=[v for k,v in first.items() if k.split("/")[1]==side]
        summary[side]=dict(points=len(rows),same_version_different=sum(bool(r["same_version_differences"]) for r in rows),
                           load_shape_different=sum(not r["load_shape_equal"] for r in rows),
                           immediate_different=sum(bool(r["immediate_difference"]) for r in rows),
                           continuation_different=sum(bool(r["continuation_differences"]) for r in rows))
    output_json(out/"summary.json",summary)
    print(json.dumps(summary,indent=2,sort_keys=True))
    return 0 if summary["identical_reports"] else 2


if __name__=="__main__":
    sys.exit(main())
