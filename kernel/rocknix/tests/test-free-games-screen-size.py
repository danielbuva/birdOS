#!/usr/bin/env python3
"""Free Games actual list layout with original generated metadata only."""
from array import array
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from screen_text_results import check_text_audit

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
BEFORE = {'de': '1e9c5b9cafa92a6a3d5fa083c37e977e6e72f59533885b8f26d00cf59f0dd133', 'en': '5fa62e0ab798fcc6ac081b94507fcfa2bc649040bd6a9d05dc558e42bd8c751b', 'es': 'ca3c603cb48e895c08b5bba0130eded4bf9231ee974c69db8a8c800bf577560d', 'fr': '31d8cf0ec01afc067a720e29e5f39db19ff26b645f43c342c13b6f2b8c036437', 'it': '3655de011a55d457e5670514bf3278efa5bd295ef342213a8c0dd5dd64d4ccf9', 'ja': 'a2600072d055db7f052dd2f4c0e469859d86b5f75de6e8ff00d3d9966f06d95f', 'ko': '3538dc4d051a93836acf9dc2fb767ff488a32229e6bea1f5c8765b016b2ec163', 'pt': '4f737cc99b2d085588a3b5de5d3aef709e401d26d218209b8713adf47ffb8c13', 'ru': '71858575ccbe91461294eb46486418f5480b79d49d3b8452f11a690ead7c69d0', 'zh': '62900bb14919afff73f1ae5a362d579c0f6c280c774ad0897f7cfcae49cce03f'}
cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: Free Games display needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-games-size-") as temp:
    at = Path(temp)
    languages = at / "languages"
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", languages], check=True)
    catalog=at/"catalog.tsv"
    catalog.write_text("".join(f"GB\tOriginal{i}.gb\t1\t"+("0"*64)+f"\tCC0\tOriginal game {i}\tOriginal author\thttps://example.invalid/game{i}\t-\n" for i in range(10)))
    with (at/"games-catalog.h").open("wb") as header:
        subprocess.run([sys.executable,"-B",ROOT/"apps/games/pack.py",catalog],stdout=header,check=True)
    (at / "layout").write_text("normal\n")
    (at / "style").write_text("colour\n")
    for w in (720, 640):
        flags = [] if w == 720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        subprocess.run([cc, "-std=gnu11", "-O1", "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                        *flags, "-I", KIT, "-I", ROOT / "tools/phone", "-I", at, "-o", at / str(w),
                        Path(__file__).with_name("free-games-screen-size-host.c"), KIT / "bird-kit.c", KIT / "qrcodegen.c"], check=True)
        for language, digest in BEFORE.items():
            path=at/"frame.raw"
            subprocess.run([at / str(w), path], env={**os.environ, "KIT_WORDS": str(languages),
                           "KIT_LANGUAGE": language, "KIT_LAYOUT": str(at / "layout"),
                           "KIT_LAYOUT_STYLE": str(at / "style")}, check=True, timeout=20)
            raw=path.read_bytes()
            assert len(raw)==3*w*480*4
            if w==720: assert hashlib.sha256(raw).hexdigest()==digest,language
    large=at/"large";large.mkdir()
    catalog=large/"catalog.tsv"
    catalog.write_text("".join(f"GB\tOriginal{i}.gb\t1\t"+("0"*64)+
        f"\tCC0\tOriginal game {i:02d}\tOriginal author\thttps://example.invalid/game{i}\t-\n"
        for i in range(24)))
    with (large/"games-catalog.h").open("wb") as header:
        subprocess.run([sys.executable,"-B",ROOT/"apps/games/pack.py",catalog],stdout=header,check=True)
    for h in (480,720):
        flags=[] if h==480 else [f'-DBIRD_CONTRACT_HEADER="{Path(__file__).with_name("square-display-contract.h")}"']
        subprocess.run([cc,"-std=gnu11","-O1","-DKIT_TEXT_AUDIT","-DSQUARE_GAMES_LARGE",
                        "-ffunction-sections","-fdata-sections","-Wl,--gc-sections",*flags,
                        "-I",KIT,"-I",ROOT/"tools/phone","-I",large,"-o",large/str(h),
                        Path(__file__).with_name("free-games-screen-size-host.c"),
                        Path(__file__).with_name("screen-text-audit.c"),KIT/"bird-kit.c",KIT/"qrcodegen.c"],check=True)
    for lang in BEFORE:
        captures={}
        for h in (480,720):
            raw=large/"frame.raw"
            audit=subprocess.run([large/str(h),raw],env={**os.environ,"KIT_WORDS":str(languages),
                "KIT_LANGUAGE":lang,"KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},
                check=True,capture_output=True,text=True,timeout=20)
            check_text_audit(audit,720,lang,"games",3,lambda *_:(0,0,0,0,0))
            pixels=array("I");pixels.frombytes(raw.read_bytes())
            assert len(pixels)==3*720*h
            captures[h]=pixels
        base,tall=captures[480],captures[720]
        def part(data,h,f,y0,y1):
            return data[(f*h+y0)*720:(f*h+y1)*720]
        for f in range(3):
            for y in range(80,388):
                assert part(base,480,f,y,y+1)[50:670]==part(tall,720,f,y,y+1)[50:670],(lang,f,y)
            assert part(base,480,f,435,465)==part(tall,720,f,675,705),(lang,f,"footer")
            assert 0xf1f1f1 in part(tall,720,f,480,608),(lang,f,"extra rows")
print("PASS 30 exact default, 30 narrow; 30 original large square shelf row/footer matches with full extra-row ink")
