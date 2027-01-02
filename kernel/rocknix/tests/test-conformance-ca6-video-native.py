#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""CA6a: lossless headless Mednafen recording, separate digital-class check."""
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

sys.path.insert(0,str(Path(__file__).resolve().parent/"conformance/ca6-video"))
from build import build, cases
from oracle import pixels, dimensions
SCENES=tuple((f"{target}-{height}",target,height) for target,height in cases())

def capture(exe, decoder, probe, work, scene, seconds):
    name,target,sprite_height=scene
    width,height=dimensions(target)
    rom=work/("original."+target)
    rom.write_bytes(build(target=="gg",sprite_height==16))
    home=work/"home";home.mkdir()
    mov=work/"capture.mov"
    env=dict(os.environ,HOME=str(home),MEDNAFEN_HOME=str(home),
             SDL_VIDEODRIVER="dummy",SDL_AUDIODRIVER="dummy",LC_ALL="C")
    cmd=[str(exe),"-video.driver","softfb","-sound.driver","dummy",
         "-qtrecord.w_double_threshold","0","-qtrecord.h_double_threshold","0",
         "-qtrecord.vcodec","png","-sms.slstart","24","-sms.slend","215",
         "-qtrecord",str(mov),str(rom)]
    with (work/"capture.log").open("wb") as log:
        p=subprocess.Popen(cmd,cwd=work,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            try:
                p.wait(timeout=seconds)
                raise RuntimeError(f"Mednafen ended before capture: {p.returncode}")
            except subprocess.TimeoutExpired:
                p.send_signal(signal.SIGINT)
                p.wait(timeout=5)
                assert p.returncode==0, (name,p.returncode)
        finally:
            if p.poll() is None:
                p.kill();p.wait()
    metadata=json.loads(subprocess.check_output([str(probe),"-v","error",
                    "-select_streams","v:0","-show_entries",
                    "stream=width,height,nb_frames,pix_fmt,codec_name","-of","json",str(mov)],timeout=20))
    stream=metadata["streams"][0]
    assert stream["codec_name"]=="png" and stream["pix_fmt"]=="rgb24",stream
    assert int(stream["nb_frames"])>100,(name,"insufficient captured frames",stream)
    w,h=int(stream["width"]),int(stream["height"])
    assert w%width==0 and h%height==0 and w>=width and h>=height,(name,w,h)
    # Deterministically select frames 60, 80, 100 after startup, lossless RGB.
    raw=subprocess.check_output([str(decoder),"-v","error","-threads","1",
          "-i",str(mov),"-vf","select=eq(n\\,60)+eq(n\\,80)+eq(n\\,100)",
          "-fps_mode","passthrough","-frames:v","3","-pix_fmt","rgb24","-f","rawvideo","-"],timeout=30)
    assert len(raw)==3*w*h*3,(name,stream,len(raw))
    return raw, w,h

def compare(scene,raw,w,h):
    name,target,sprite_height=scene
    width,height=dimensions(target)
    sx,sy=w//width,h//height
    expected=pixels(target,sprite_height)
    assert len(expected)==width*height*3
    counts=[]; mappings={}
    first=None
    # Each repeated source pixel must be byte-for-byte identical throughout
    # its whole recording rectangle. Do not rescale/interpolate to make a
    # difference disappear. No inferred shift/crop/geometry adjustment.
    for k in range(3):
        frame=raw[k*w*h*3:(k+1)*w*h*3]
        down=bytearray(width*height*3)
        blocks=0
        for y in range(height):
            for x in range(width):
                at=((y*sy)*w+x*sx)*3; rgb=frame[at:at+3]
                j=(y*width+x)*3; down[j:j+3]=rgb
                for dy in range(sy):
                    row=((y*sy+dy)*w+x*sx)*3
                    if frame[row:row+sx*3]!=rgb*sx:
                        blocks+=1;break
        exact=sum(down[i:i+3]==expected[i:i+3] for i in range(0,len(expected),3))
        # Separate class check: expected channels are either zero or max.
        # Require a consistent mapping from each digital channel to a common
        # rendered intensity, and exact same RGB on all three late frames.
        # Strict expected RGB remains a separate gate; report its mismatches.
        assert set(expected)<={0,255}
        for a,b in zip(expected,down):
            mappings.setdefault(a,set()).add(b)
        stable=first is None or down==first
        if first is None:first=bytes(down)
        digital=sum(all((a==0)==(b==0) for a,b in zip(expected[i:i+3],down[i:i+3])) for i in range(0,len(expected),3))
        counts.append((blocks,exact,stable,digital))
    # Compute class if and ONLY if there is a common black / nonzero pair.
    class_ok=(mappings.get(0)=={0} and len(mappings.get(255,()))==1
             and next(iter(mappings[255]))>0)
    return counts, mappings, class_ok, hashlib.sha256(first).hexdigest()

def run_one(exe,decoder,probe,base,scene,trial,seconds):
    work=base/f"{scene[0]}-{trial}";work.mkdir()
    raw,w,h=capture(exe,decoder,probe,work,scene,seconds)
    counts,mapping,ok,first=compare(scene,raw,w,h)
    return scene[0],trial,w,h,counts,mapping,ok,first

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mednafen",type=Path)
    ap.add_argument("--mednafen-sha256")
    ap.add_argument("--ffmpeg",default="ffmpeg")
    ap.add_argument("--ffprobe",default="ffprobe")
    ap.add_argument("--workers",type=int,default=2)
    ap.add_argument("--seconds",type=float,default=4.0)
    ns=ap.parse_args()
    if not (1<=ns.workers<=4 and 3<=ns.seconds<=10):ap.error("workers 1..4; capture 3..10 seconds")
    if bool(ns.mednafen)!=bool(ns.mednafen_sha256):ap.error("supply executable and SHA together")
    if not ns.mednafen:
        print("SKIP native replay: approved Mednafen executable absent");return 77
    exe=ns.mednafen.resolve(strict=True)
    if hashlib.sha256(exe.read_bytes()).hexdigest()!=ns.mednafen_sha256:ap.error("Mednafen SHA mismatch")
    d,p=shutil.which(ns.ffmpeg),shutil.which(ns.ffprobe)
    if not d or not p:print("SKIP native replay: ffmpeg/ffprobe absent");return 77
    for tool in (d,p):
        print(subprocess.check_output([tool,"-version"],text=True).splitlines()[0],
              "SHA256",hashlib.sha256(Path(tool).read_bytes()).hexdigest())
    total=exact=digital=0; failed=False; common={}; previous={}
    with tempfile.TemporaryDirectory(prefix="bird-sega8-native-video-") as tmp:
        with ThreadPoolExecutor(max_workers=ns.workers) as pool:
            jobs=[pool.submit(run_one,exe,d,p,Path(tmp),scene,trial,ns.seconds)
                  for scene in SCENES for trial in range(2)]
            for job in jobs:
                name,trial,w,h,counts,mapping,ok,first=job.result()
                print(name,trial,f"{w}x{h}",counts,"class map",mapping,"SHA",first)
                width,height=dimensions(next(s[1] for s in SCENES if s[0]==name))
                total+=width*height*len(counts)
                exact+=sum(x[1] for x in counts)
                digital+=sum(x[3] for x in counts)
                failed|=not ok or any(x[0] or not x[2] for x in counts)
                for k,v in mapping.items():common.setdefault(name.split("-")[0],{}).setdefault(k,set()).update(v)
                failed|=previous.setdefault(name,first)!=first
    failed|=any(m.get(0)!={0} or len(m.get(255,()))!=1 for m in common.values())
    print(f"Native host: {total} compared pixel positions; {digital} same zero/nonzero RGB placements; {exact} exact RGB; class mapping {common}")
    print("FAIL: native class placement/replication/stability differs" if failed else "PASS: exact digital-class placement and stable replicated frames")
    print("PASS: all compared RGB pixels exact" if exact==total else "FAIL: strict RGB comparison differs (separate from class gate)")
    return int(failed or exact!=total)

if __name__=="__main__":raise SystemExit(main())
