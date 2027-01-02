# SPDX-License-Identifier: GPL-2.0-or-later
"""Use only documented Stella debugger input/step/snapshot commands."""
import hashlib
import os
from pathlib import Path
import subprocess
import time
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'atari2600-video'))
from adapter import EXE_SHA256, compare
from oracle import ORDER


def capture(exe,rom,folder,states):
    from PIL import Image,UnidentifiedImageError
    assert hashlib.sha256(exe.read_bytes()).hexdigest()==EXE_SHA256,'wrong Stella executable'
    folder.mkdir();home=folder/'home';conf=home/'.config/stella';conf.mkdir(parents=True)
    script=['frame #8']
    for keys in states:
        # The debugger sets electrical pin levels, not active-high presses.
        for key in ORDER:script.append(f'joy0{key} #{0 if key in keys else 1}')
        script.extend(('frame #4','saveSnap'))
    (conf/'autoexec.script').write_text('\n'.join(script)+'\n',encoding='ascii')
    snaps=folder/'snapshots';snaps.mkdir()
    env=dict(os.environ,HOME=str(home),XDG_CONFIG_HOME=str(home/'.config'),XDG_DATA_HOME=str(home/'.local/share'),XDG_CACHE_HOME=str(home/'.cache'),SDL_AUDIODRIVER='dummy',SDL_VIDEODRIVER='dummy')
    command=[str(exe),'-video','software','-debug','-dbg.fontsize','small','-format','NTSC','-snapsavedir',str(snaps),'-ss1x','1','-uimessages','0','-saveonexit','none',str(rom)]
    with (folder/'stella.log').open('wb') as log:
        proc=subprocess.Popen(command,env=env,cwd=folder,stdout=log,stderr=log)
        try:
            stop=time.monotonic()+30
            while time.monotonic()<stop:
                paths=sorted(snaps.glob('*.png'),key=lambda p:(p.stat().st_mtime_ns,p.name))
                assert len(paths)<=len(states),'unexpected extra snapshot'
                if len(paths)==len(states):
                    try:
                        images=[]
                        for p in paths:
                            with Image.open(p) as image:
                                rgb=image.convert('RGB');rgb.load();images.append(rgb)
                        return images
                    except (OSError,UnidentifiedImageError):pass
                if proc.poll() is not None:break
                time.sleep(.05)
            raise AssertionError(f'{len(paths)}/{len(states)} complete snapshots; see stella.log')
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(2)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(2)
