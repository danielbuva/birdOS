#!/usr/bin/env python3
"""Original positive kit frames on both device contracts (no physical panel).

The 720 hashes come from the pre-change port tree plus current main, 0dde6eed
and e02fd018. A later intentional text/visual change should explicitly review
the corresponding golden, not weaken the pixel comparison.
"""
from array import array
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
sys.path.insert(0, str(KIT))
import try_app

BEFORE = {
    "en": "1fe2f82f3554d9c5dd854b9abbe18b188a96ccfcee4a783ce1731252c1c4ac4e",
    "es": "bb2b6ca0c52ca31033d9dc3171712ff89d73941041007b2a16c43b304eb58260",
    "pt": "6f3be00699722ab9fd9ac5f3265b5937eae4b803625e7c799292bd80880fce9e",
    "fr": "ad6b9e2741ad92a189de42b5ac05a3608aab4bafb52b584376e28ecb202f1fd4",
    "de": "8a665cd8dae1dd32971536b28599fb042608500d483bdad7a7f0c6dfb4025c65",
    "it": "61facef365f3da197cad5e6d31b21df184894dd39fa25113d85cd1c3bbf91d83",
    "ru": "30157e4d6d94470bb63e2370a19632479f590e63cdeb56d27622c7ea43a2c41c",
    "zh": "d35452d6eb25031332ed4f6827410fe4d0cee0cd6515130c96ad0ed03c251b27",
    "ja": "5e7c5451af0f8eadc09b44d8ddd97b0a836ccc0514da56a30455d5a2e5141fb4",
    "ko": "490d72ef2b357113a1cb326987979068b7528c3ff613f8aa252ff296212fed19",
}


def crop(frame, width, i, x, y, w, h):
    return b"".join(frame[(i*480+y+k)*width+x:(i*480+y+k)*width+x+w].tobytes()
                    for k in range(h))


def bounds(frame, width, i):
    block = frame[i*480*width:(i+1)*480*width]
    indices = [j for j, p in enumerate(block) if p == 0xd0d0d0 and 70 <= j//width < 390]
    return min(j%width for j in indices), min(j//width for j in indices), max(j%width for j in indices), max(j//width for j in indices)


cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: kit needs Linux and a native compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-kit-sizes-") as tmp:
    at = Path(tmp)
    languages = at/"languages"
    subprocess.run([sys.executable, "-B", ROOT/"generate-launcher-menu.py", "--languages", languages], check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    host = Path(__file__).with_name("app-kit-sizes-host.c")
    for width in (720, 640):
        flags = [] if width == 720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", "-I", KIT, *flags,
                        "-o", at/str(width), host, KIT/"bird-kit.c", KIT/"qrcodegen.c"], check=True)
    for lang, digest in BEFORE.items():
        frames = []
        for width in (720, 640):
            env = {**os.environ, "KIT_WORDS": str(languages), "KIT_LANGUAGE": lang,
                   "KIT_LAYOUT": str(at/"layout"), "KIT_LAYOUT_STYLE": str(at/"style")}
            path = at/f"{width}.raw"
            subprocess.run([at/str(width), str(width), path], env=env, check=True, timeout=20)
            raw = path.read_bytes()
            assert len(raw) == width*480*4*9, (lang, width)
            if width == 720:
                assert hashlib.sha256(raw).hexdigest() == digest, lang
            pixels = array("I")
            pixels.frombytes(raw)
            if sys.byteorder != "little":
                pixels.byteswap()
            frames.append(pixels)
            try_app.W, try_app.H = width, 480
            try_app.png(at/"frame.png", raw[:width*480*4])
            assert struct.unpack_from(">II", (at/"frame.png").read_bytes(), 16) == (width, 480)
        a, b = frames
        # Count all list text pixels, including the selected row and values.
        for color in (0xf1f1f1, 0xa6a6a6, 0x161616):
            assert sum(p == color for p in a[80*720:376*720]) == sum(p == color for p in b[80*640:376*640]), (lang, color)
        # The dialog's complete contents, keyboard and QR retain every pixel;
        # only their placement moves to the new center.
        for i in (1, 2):
            x,y,r,d = bounds(a,720,i)
            xx,yy,rr,dd = bounds(b,640,i)
            assert (r-x,d-y,x-xx,y-yy) == (rr-xx,dd-yy,40,0), (lang,i)
            assert crop(a,720,i,x,y,r-x+1,d-y+1) == crop(b,640,i,xx,yy,rr-xx+1,dd-yy+1), (lang,i)
        assert crop(a,720,3,53,160,614,234) == crop(b,640,3,13,160,614,234), lang
        assert crop(a,720,4,210,84,300,300) == crop(b,640,4,170,84,300,300), lang
        # Four long, existing app hint rows: splitting on group boundaries cannot
        # lose any glyph or button ink. Each row is on a freshly cleared screen.
        for i in range(5,9):
            assert sum(p != 0x111111 for p in a[(i*480+426)*720:(i+1)*720*480]) == sum(
                p != 0x111111 for p in b[(i*480+426)*640:(i+1)*640*480]), (lang,i)
    # A list value may be long or share the label callback's mutable buffer.
    # The actual row must preserve the old bounded bytes without formatting.
    copy_test=Path(__file__).with_name("kit-list-value-copy-host.c")
    for width, height, device in ((720,480,None),(640,480,"rg35xxsp"),(720,720,"rgcubexx")):
        extra=[] if device is None else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"']
        exe=at/f"value-copy-{width}x{height}"
        subprocess.run([cc,"-std=gnu11","-O1","-Wall","-Wextra","-Werror","-I",KIT,"-DKIT_PICTURE_LIST",
                        "-Wl,--wrap=snprintf",*extra,copy_test,KIT/"bird-kit.c",KIT/"qrcodegen.c","-o",exe],check=True)
        subprocess.run([exe],env={**os.environ,"KIT_WORDS":str(languages),"KIT_LANGUAGE":"en",
                                 "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},check=True,timeout=20)
print("PASS 90 exact default frames, 90 narrow frames; 40 long-hint ink, 40 complete dialog/keyboard/QR and 30 list-ink comparisons")
