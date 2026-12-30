#!/usr/bin/env python3
"""Positive Radio home, favorites, country, genre and station layouts."""
from array import array
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
BEFORE = {'de': '0c987c394d8469c240fe400003677f6e68dae820dd28165f7b2a0893e0d5f992', 'en': '888cdc7fc3da35e1eb849339ecb039d974cc1ae28eb2c28d9a3505ba1fcc0dac', 'es': 'e910a328fbb5c679d3bba6244cdaf9697073218f113a56027cfb197800fe5fab', 'fr': '8bf7a10c262cd23f3778bedb59f61cb36c21623990ac715b7fa415f234184a75', 'it': 'a2df07f99bd9782253c1710b7c53d53e251db915d82ecd57569eb76f118a4fc5', 'ja': '8fa8456b57812ee1bf3dd49a3e52885085cf0510b954dc178b1550707f7bb959', 'ko': '2305b6433be6cfe2e27227ef4013e6db2e623b0ff88fb19805d9fd8bbe4b1c27', 'pt': '4e41e971b62c347420345de69aae90958fcc5075023276b1ff9159bfcf7ba6b7', 'ru': 'efabfd6ef53b951fd4e9d3270d8bf28744cc83bef1a8f9c6cb1d2e06d5b77cc0', 'zh': '5fab98c318b046392c212724a109ac9983496166cf1e70dfd43f2681deb6db03'}
cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: Radio needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-radio-size-") as temp:
    at = Path(temp)
    languages = at / "languages"
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", languages], check=True)
    (at / "layout").write_text("normal\n")
    (at / "style").write_text("colour\n")
    shapes=((720,480),(640,480),(720,720))
    for w,h in shapes:
        flags=([f'-DBIRD_CONTRACT_HEADER="{Path(__file__).with_name("square-display-contract.h")}"']
               if h==720 else [] if w==720 else
               [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        subprocess.run([cc, "-std=gnu11", "-O1", "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                        *flags, "-I", KIT, "-I", ROOT / "tools/phone", "-o", at / f"{w}-{h}",
                        Path(__file__).with_name("radio-screen-size-host.c"), KIT / "bird-kit.c", KIT / "qrcodegen.c"], check=True)
    for language, digest in BEFORE.items():
        counts=[]
        frames=[]
        for w,h in shapes:
            path=at/"frame.raw"
            subprocess.run([at / f"{w}-{h}", path], env={**os.environ, "KIT_WORDS": str(languages),
                           "KIT_LANGUAGE": language, "KIT_LAYOUT": str(at / "layout"),
                           "KIT_LAYOUT_STYLE": str(at / "style")}, check=True, timeout=20)
            raw=path.read_bytes()
            assert len(raw)==7*w*h*4
            if w==720 and h==480: assert hashlib.sha256(raw[:6*w*h*4]).hexdigest()==digest,language
            a=array("I");a.frombytes(raw);frames.append(a)
            counts.append(([sum(p==0xa6a6a6 for p in a[(i*h+h-80)*w:(i*h+h-54)*w]) for i in (0,3)],
                           [sum(p!=0x111111 for p in a[(i*h+h-54)*w:(i+1)*h*w]) for i in range(6)]))
        assert counts[0]==counts[1], (language,counts)
        base,tall=frames[0],frames[2]
        for y in range(80,388):
            assert base[(6*480+y)*720+50:(6*480+y)*720+670]==tall[(6*720+y)*720+50:(6*720+y)*720+670],(language,y)
        assert base[(6*480+435)*720:(6*480+465)*720]==tall[(6*720+675)*720:(6*720+705)*720],language
        assert 0xf1f1f1 in tall[(6*720+480)*720:(6*720+608)*720],language
print("PASS 60 exact default frames, 60 narrow, 7→12 square list rows and preserved visible row/footer pixels")
