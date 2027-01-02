# SPDX-License-Identifier: GPL-2.0-or-later
"""Public Mednafen command-line WAV capture; isolated fresh HOME per cartridge."""
import array
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import wave


def capture(executable, rom, folder):
    folder=Path(folder).resolve(); rom=Path(rom).resolve()
    home=folder/'home';home.mkdir(); out=folder/'audio.wav'
    env=dict(os.environ,HOME=str(home),MEDNAFEN_HOME=str(home),SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy')
    cmd=[str(Path(executable).resolve()),'-video.driver','softfb','-sounddriver','sdl','-sound.rate','48000','-soundrecord',str(out),str(rom)]
    with open(folder/'capture.log','wb') as log:
        proc=subprocess.Popen(cmd,cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT)
        deadline=time.monotonic()+8
        try:
            # Need >=1s of actual recorded PCM; wait by output size, not wall time.
            # 2 channels can reach this size in 2s; mono will take 4s.
            while time.monotonic()<deadline and proc.poll() is None:
                if out.exists() and out.stat().st_size>=2*48000*2*1.2: break
                time.sleep(.03)
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.terminate(); proc.wait(timeout=5)
    if not out.exists(): raise RuntimeError((folder/'capture.log').read_text(errors='replace')[-2000:])
    with wave.open(str(out),'rb') as w:
        assert w.getsampwidth()==2 and w.getcomptype()=='NONE'
        data=array.array('h',w.readframes(w.getnframes()))
        if sys.byteorder!='little':data.byteswap()
        return w.getframerate(),w.getnchannels(),data
