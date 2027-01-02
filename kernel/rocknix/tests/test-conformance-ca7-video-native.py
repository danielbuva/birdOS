#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""CA7a native host replay, independent PCE picture and digital classes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

fixture=Path(os.environ.get("BIRD_CA7_VIDEO_SOURCE",Path(__file__).resolve().parent/"conformance/ca7-video"))
sys.path.insert(0,str(fixture))
from build import SCENES,build
from oracle import W,H,samples,ppm
from check import decode


def active_scanlines(data):
    # Exact pinned Mednafen 1.32.1 VCE/VDC coordinate contract (see
    # native-mednafen.md). The source's crop origin is scanline 14.
    # VSW is N+1 lines, VDS N+2; VCE's scanline zero occurs after
    # the three-line VSYNC interval. No observed-picture fitting.
    regs, _, _ = decode(data)
    assert regs[10] == 0x0202 and regs[11] == 0x041f
    assert regs[12] == 0x1702 and regs[13]+1 == H
    vsw = (regs[12] & 31) + 1
    vds = (regs[12] >> 8) + 2
    start = vsw + vds - 3 - 14
    end = start + H - 1
    assert (start,end) == (11,234)
    return start,end


def capture(exe,decoder,probe,work,name,seconds):
    data=build(name)
    rom=work/"original.pce";rom.write_bytes(data)
    start,end=active_scanlines(data)
    home=work/"home";home.mkdir()
    mov=work/"capture.mov"
    env=dict(os.environ,HOME=str(home),MEDNAFEN_HOME=str(home),
             SDL_VIDEODRIVER="dummy",SDL_AUDIODRIVER="dummy",LC_ALL="C")
    # Explicit source-derived active scanlines and no horizontal overscan.
    cmd=[str(exe),"-video.driver","softfb","-sound.driver","dummy",
         "-pce.slstart",str(start),"-pce.slend",str(end),"-pce.h_overscan","0",
         "-qtrecord.w_double_threshold","0","-qtrecord.h_double_threshold","0",
         "-qtrecord.vcodec","png","-qtrecord",str(mov),str(rom)]
    with (work/"capture.log").open("wb") as log:
        p=subprocess.Popen(cmd,cwd=work,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            try:
                p.wait(timeout=seconds)
                raise RuntimeError(f"Mednafen ended before capture: {p.returncode}")
            except subprocess.TimeoutExpired:
                p.send_signal(signal.SIGINT);p.wait(timeout=5);assert p.returncode==0
        finally:
            if p.poll() is None:p.kill();p.wait()
    stream=json.loads(subprocess.check_output([str(probe),"-v","error","-select_streams","v:0","-show_entries","stream=width,height,nb_frames,pix_fmt,codec_name","-of","json",str(mov)],timeout=20))["streams"][0]
    assert stream["codec_name"]=="png" and stream["pix_fmt"]=="rgb24",stream
    assert int(stream["nb_frames"])>100,stream
    w,h=stream["width"],stream["height"]
    raw=subprocess.check_output([str(decoder),"-v","error","-threads","1","-i",str(mov),
        "-vf","select=eq(n\\,60)+eq(n\\,80)+eq(n\\,100)","-fps_mode","passthrough","-frames:v","3","-pix_fmt","rgb24","-f","rawvideo","-"],timeout=30)
    assert len(raw)==3*w*h*3
    return raw,w,h


def compare(name,raw,w,h):
    expected=ppm(samples(name)).split(b"\n",3)[3]
    if w%W or h%H or w<W or h<H:
        return None,{},False,None
    sx,sy=w//W,h//H
    mappings=[{} for _ in range(3)]
    counts=[];first=None
    for k in range(3):
        frame=raw[k*w*h*3:(k+1)*w*h*3]
        down=bytearray(W*H*3);blocks=0
        for y in range(H):
            for x in range(W):
                at=(y*sy*w+x*sx)*3;rgb=frame[at:at+3]
                j=(y*W+x)*3;down[j:j+3]=rgb
                for dy in range(sy):
                    row=((y*sy+dy)*w+x*sx)*3
                    if frame[row:row+sx*3]!=rgb*sx:
                        blocks+=1;break
        exact=sum(down[i:i+3]==expected[i:i+3] for i in range(0,len(expected),3))
        for i,(a,b) in enumerate(zip(expected,down)):
            mappings[i%3].setdefault(a,set()).add(b)
        stable=first is None or down==first
        if first is None:first=bytes(down)
        counts.append((blocks,exact,stable))
    ok=all(monotone(m) for m in mappings)
    return counts,mappings,ok,hashlib.sha256(first).hexdigest()


def monotone(mapping):
    # No fitting by arbitrary position/color: each of eight level classes
    # must map consistently to a strictly increasing observed intensity.
    keys=sorted(mapping)
    if keys!=[(x*255+3)//7 for x in range(8)] or any(len(mapping[k])!=1 for k in keys):return False
    values=[next(iter(mapping[k])) for k in keys]
    return values[0]==0 and all(a<b for a,b in zip(values,values[1:]))


def run(exe,d,p,base,name,trial,seconds):
    work=base/f"{name}-{trial}";work.mkdir()
    raw,w,h=capture(exe,d,p,work,name,seconds)
    counts,mapping,ok,sha=compare(name,raw,w,h)
    return name,trial,w,h,counts,mapping,ok,sha


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mednafen",type=Path);ap.add_argument("--mednafen-sha256")
    ap.add_argument("--workers",type=int,default=2);ap.add_argument("--seconds",type=float,default=4)
    ns=ap.parse_args()
    if not (1<=ns.workers<=4 and 3<=ns.seconds<=10):ap.error("workers 1..4; seconds 3..10")
    if bool(ns.mednafen)!=bool(ns.mednafen_sha256):ap.error("supply executable and SHA together")
    if not ns.mednafen:print("SKIP native replay: approved executable absent");return 77
    exe=ns.mednafen.resolve(strict=True)
    if hashlib.sha256(exe.read_bytes()).hexdigest()!=ns.mednafen_sha256:ap.error("Mednafen SHA mismatch")
    d,p=shutil.which("ffmpeg"),shutil.which("ffprobe")
    if not d or not p:print("SKIP native replay: decoder absent");return 77
    for tool in (d,p):print(subprocess.check_output([tool,"-version"],text=True).splitlines()[0],"SHA256",hashlib.sha256(Path(tool).read_bytes()).hexdigest())
    total=exact=0;failed=False;common=[{} for _ in range(3)];previous={}
    with tempfile.TemporaryDirectory(prefix="bird-pce-native-video-") as tmp:
        with ThreadPoolExecutor(max_workers=ns.workers) as pool:
            jobs=[pool.submit(run,exe,d,p,Path(tmp),name,trial,ns.seconds) for name in SCENES for trial in range(2)]
            for job in jobs:
                name,trial,w,h,counts,mapping,ok,sha=job.result()
                if counts is None:
                    print(name,trial,f"{w}x{h}","geometry differs; no crop/rescale");failed=True;continue
                # Compact mapping: unique count, minimum and maximum for each level.
                print(name,trial,f"{w}x{h}",counts,"R/G/B maps",[{k:(len(v),min(v),max(v)) for k,v in m.items()} for m in mapping],"SHA",sha)
                total+=W*H*len(counts);exact+=sum(x[1] for x in counts)
                failed|=not ok or any(x[0] or not x[2] for x in counts)
                failed|=previous.setdefault(name,sha)!=sha
                for channel in range(3):
                    for k,v in mapping[channel].items():common[channel].setdefault(k,set()).update(v)
    failed|=not all(monotone(m) for m in common)
    print(f"Native host: {total} compared positions, {exact} exact RGB")
    print("FAIL: class/replication/stability/geometry differs" if failed else "PASS: exact digital-class placement and stable frames (not necessarily exact RGB)")
    return int(failed)

if __name__=="__main__":raise SystemExit(main())
