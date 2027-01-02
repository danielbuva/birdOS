#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""CA5b isolated Mega Drive audio channels: fixture and optional native capture."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import math
import os
from pathlib import Path
import signal
import struct
import subprocess
import sys
import tempfile
import time
import wave

sys.path.insert(0,str(Path(__file__).resolve().parent/"conformance/ca5-audio"))
from cartridge import CASES, build, validate, frequency


def digest(data):
    return hashlib.sha256(data).hexdigest()


def capture(exe, work, rom, rate):
    wav = work/"audio.wav"
    home = work/"home"; home.mkdir()
    env = dict(os.environ, HOME=str(home), SDL_VIDEODRIVER="dummy",
               SDL_AUDIODRIVER="dummy", LC_ALL="C")
    cmd = [str(exe), "-video.driver", "softfb", "-sound.driver", "dummy",
           "-sound.rate",str(rate), "-soundrecord",str(wav),str(rom)]
    with (work/"capture.log").open("wb") as log:
        p = subprocess.Popen(cmd, cwd=work, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            # Await observed PCM bytes, rather than sleeping a fixed wall time.
            # Two seconds of frames leave a half-second steady-state analysis
            # window after startup, even on a loaded host.
            deadline=time.monotonic()+25
            while time.monotonic()<deadline and p.poll() is None:
                if wav.exists() and wav.stat().st_size>=44+rate*8:
                    break
                time.sleep(.05)
            assert p.poll() is None and wav.exists() and wav.stat().st_size>=44+rate*8, "capture ended or deadline reached before 2 s of PCM"
            p.send_signal(signal.SIGINT)
            p.wait(timeout=5)
            assert p.returncode==0, f"native emulator exit {p.returncode}"
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
    with wave.open(str(wav),"rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getcomptype())==(2,2,rate,"NONE")
        assert w.getnframes()>=2*rate
        w.setpos(w.getnframes()-rate//2)
        pcm=w.readframes(rate//2)
    assert len(pcm)==rate*2
    return pcm


def analyze(case, pcm, rate):
    raw=struct.unpack("<"+"h"*(len(pcm)//2),pcm)
    period=rate/frequency(case) if frequency(case) else None
    results=[]
    for lane,enabled in enumerate((bool(case.panning&2),bool(case.panning&1))):
        original=raw[lane::2]
        mean=sum(original)/len(original)
        vals=[x-mean for x in original]
        rms=math.sqrt(sum(x*x for x in vals)/len(vals))
        if not enabled:
            assert rms<4, (case.name,lane,"unexpected side energy",rms)
            results.append((rms,None,None));continue
        assert rms>30, (case.name,lane,"expected side silent",rms)
        # This is an independently computed recurrence, not exact amplitude,
        # phase, DAC scale, inaccessible analog filtering or absolute pitch
        # in physical hardware. A +/-2 lag search must peak within one sample.
        candidates=[]
        for lag in range(round(period)-2,round(period)+3):
            a,b=vals[:-lag],vals[lag:]
            cross=sum(x*y for x,y in zip(a,b))
            energy=math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
            candidates.append((cross/energy,lag))
        correlation,lag=max(candidates)
        assert abs(lag-period)<=1 and correlation>.95,(case.name,lane,period,lag,correlation)
        results.append((rms,lag,correlation))
    if case.panning==3:
        assert raw[::2]==raw[1::2], (case.name,"both routes differ")
    return results


def run_one(exe, base, case, trial, rate):
    work=base/f"{case.name}-{trial}";work.mkdir()
    rom=work/"original.md";rom.write_bytes(build(case))
    pcm=capture(exe,work,rom,rate)
    return case.name,trial,analyze(case,pcm,rate),len(pcm)//4


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fixture-only",action="store_true")
    ap.add_argument("--output",type=Path,help="write original ROMs to a new directory")
    ap.add_argument("--mednafen",type=Path)
    ap.add_argument("--mednafen-sha256")
    ap.add_argument("--workers",type=int,default=2)
    ns=ap.parse_args()
    if not 1<=ns.workers<=4: ap.error("workers must be 1..4")
    if bool(ns.mednafen)!=bool(ns.mednafen_sha256): ap.error("provide executable and exact SHA-256 together")
    if ns.output: ns.output.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="bird-md-audio-") as temp:
        base=Path(temp)
        for case in CASES:
            a=base/"one"; b=base/"two"
            a.mkdir(exist_ok=True);b.mkdir(exist_ok=True)
            for folder in (a,b):
                rom=build(case);validate(rom);(folder/f"{case.name}.md").write_bytes(rom)
            first=(a/f"{case.name}.md").read_bytes();second=(b/f"{case.name}.md").read_bytes()
            assert first==second
            if ns.output: (ns.output/f"{case.name}.md").write_bytes(first)
            print(case.name,digest(first),f"{frequency(case):.5f} Hz" if frequency(case) else "silence")
        print(f"HOST: {len(CASES)} original byte-identical 128 KiB ROM pairs; expected frequencies from chip clocks")
        if ns.fixture_only: return 0
        if not ns.mednafen:
            print("SKIP native replay: no approved pinned host executable supplied")
            return 77
        exe=ns.mednafen.resolve(strict=True)
        if digest(exe.read_bytes())!=ns.mednafen_sha256.lower(): ap.error("emulator SHA mismatch")
        with ThreadPoolExecutor(max_workers=ns.workers) as pool:
            pending=[pool.submit(run_one,exe,base,case,trial,48000) for case in CASES for trial in range(2)]
            total=0
            for f in pending:
                name,trial,results,n=f.result(); total+=n
                print(name,trial,"L/R (AC RMS, period samples, correlation)",results)
        print(f"PASS native host: {len(CASES)*2} independent initializations; {total} steady stereo PCM frames")
    return 0

if __name__=="__main__": raise SystemExit(main())
