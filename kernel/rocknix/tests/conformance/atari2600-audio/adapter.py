"""Capture standard SDL disk backend stereo float32 from an independent Stella."""
import hashlib
import math
import os
from pathlib import Path
import struct
import subprocess
import time

EXE_SHA256="251afb191f453a1b4272a0c6d37c5ca74e0c28c11cb687e31c18a906032a4131"

def capture(exe,rom,folder):
    assert hashlib.sha256(exe.read_bytes()).hexdigest()==EXE_SHA256
    folder.mkdir()
    home=folder/"home";home.mkdir()
    raw=folder/"audio.raw"
    log=folder/"stella.log"
    env=dict(os.environ,HOME=str(home),XDG_CONFIG_HOME=str(home/".config"),
             XDG_DATA_HOME=str(home/".local/share"),XDG_CACHE_HOME=str(home/".cache"),
             SDL_VIDEODRIVER="dummy",SDL_AUDIODRIVER="disk",SDL_DISKAUDIOFILE=str(raw))
    # Explicit audio settings; buffer enough fragments for the headless SDL sink.
    command=[str(exe),"-video","software","-format","NTSC","-uimessages","0",
             "-audio.enabled","1","-audio.preset","1","-audio.sample_rate","48000",
             "-audio.stereo","0","-audio.volume","100","-audio.fragment_size","1024",
             "-audio.headroom","6","-audio.buffer_size","12","-loglevel","2",
             "-logtoconsole","1","-saveonexit","none",str(rom)]
    with log.open("wb") as stream:
        proc=subprocess.Popen(command,env=env,cwd=folder,stdout=stream,stderr=stream)
        try:
            limit=time.monotonic()+15
            while time.monotonic()<limit and proc.poll() is None:
                if raw.exists() and raw.stat().st_size>=72000*8:
                    break
                time.sleep(.02)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(3)
    trace=log.read_text(errors="replace")
    assert "Channels: 2 (Mono)" in trace and "Sample rate:   48000 Hz" in trace,trace[-2000:]
    data=raw.read_bytes()
    assert len(data)>=72000*8 and len(data)%8==0,(len(data),trace[-1000:])
    values=list(struct.iter_unpack("<ff",data[:72000*8]))
    assert all(math.isfinite(l) and -1<=l<=1 and l==r for l,r in values)
    return [l for l,r in values],len(data)//8
