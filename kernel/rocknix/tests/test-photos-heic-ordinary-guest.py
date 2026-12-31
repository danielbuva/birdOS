#!/usr/bin/env python3
"""T3z: real pinned Photos HEIC helper, original positive raster fixture.

Build the unmodified recipe with V1d's pinned source/SDK environment.
The exact ARM64 helper runs in QEMU-user only with two generated lossless
color patterns, scratch mapping, and notification pipe. No viewer, user
media, external content, malformed inputs, or physical device.
BIRD_HEIF_ENCODER_ROOT is the extracted signed Debian amd64 encoder SDK;
BIRD_HEIF_GUEST_SYSROOT and BIRD_HEIF_GUEST_LIB supply the matched runtime.
"""
import hashlib
import os
from pathlib import Path
import runpy
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
COLORS = ((220,40,20), (20,160,220), (40,200,60), (230,210,50))
W, H = 128, 64
MEM = 20 + W*W*4


def verify_encoder(root):
    paths = {
        "usr/bin/heif-enc": "0a281e8dde83907ea5dce9ddc250ad538cb594c9b7e5d3a460ed8476b66bcbec",
        "usr/lib/x86_64-linux-gnu/libheif.so.1": "0121d2b9b5d6571763f0ac810a2acb315609a1611a04b5b09727320155d39013",
        "usr/lib/x86_64-linux-gnu/libheif/plugins/libheif-x265.so": "3fc71d2037c1af9e5bd60ccfa0a7da7378bf5c789f255d93a043b9ce760fec4f",
        "usr/lib/x86_64-linux-gnu/libx265.so.215": "9bc81380a0ffefeff2dc18bc67858d5e65a691c14b0cb1a45131e6c1f64a3fa7",
    }
    for path, want in paths.items():
        assert hashlib.sha256((root / path).read_bytes()).hexdigest() == want, path


def decode(qemu, sysroot, libs, binary, image, work, turn, small, notifications):
    with tempfile.TemporaryFile(dir=work) as mapping, image.open("rb") as source:
        mapping.truncate(MEM)
        reader, writer = os.pipe()
        try:
            result = subprocess.run([qemu, "-L", sysroot, "-E", f"LD_LIBRARY_PATH={libs}",
                binary, str(mapping.fileno()), "0", str(MEM), str(W), str(W),
                str(turn), str(small), str(writer)], stdin=source, pass_fds=(mapping.fileno(), writer),
                capture_output=True, timeout=30)
            assert result.returncode == 0, (result.returncode, result.stderr)
        finally:
            os.close(writer)
        try:
            assert os.read(reader, 16) == b"p" * notifications
        finally:
            os.close(reader)
        mapping.seek(0)
        data = mapping.read()
    return struct.unpack_from("<5i", data), data[20:]


def sample(pixels, width, x, y):
    p = struct.unpack_from("<I", pixels, 4*(y*width+x))[0]
    return (p >> 16 & 255, p >> 8 & 255, p & 255)


def check(pixels, output_w, turn, small):
    w, h = (64, 32) if small else (W, H)
    # Full image exact-color comparison; only thumbnail interior samples
    # are checked, since the encoder chooses the thumbnail resampling.
    coords = ((x,y) for y in range(h) for x in range(w)) if not small else (
        (w//4,h//4), (3*w//4,h//4), (w//4,3*h//4), (3*w//4,3*h//4))
    maximum = 0
    for x, y in coords:
        dx,dy = ((x,y), (h-1-y,x), (w-1-x,h-1-y), (y,w-1-x))[turn]
        rgb = sample(pixels, output_w, dx, dy)
        want = COLORS[(y >= h//2)*2 + (x >= w//2)]
        maximum = max(maximum, *(abs(a-b) for a,b in zip(rgb,want)))
    assert maximum == 0, (small,turn,maximum)
    return maximum


def main():
    source = os.environ.get("BIRD_PHOTOS_SOURCE")
    cc, cxx = [shlex.split(os.environ.get(n,"")) for n in ("BIRD_PHOTOS_CC","BIRD_PHOTOS_CXX")]
    qemu, encoder, sysroot, libs = [os.environ.get(n) for n in
        ("BIRD_Q8_QEMU","BIRD_HEIF_ENCODER_ROOT","BIRD_HEIF_GUEST_SYSROOT","BIRD_HEIF_GUEST_LIB")]
    if not all((source,cc,cxx,qemu,encoder,sysroot,libs,shutil.which("cmake"))):
        print("SKIP: matched Photos build, ARM64 runtime, QEMU and signed HEIF encoder required")
        sys.exit(77)
    try:
        from PIL import Image
    except ImportError:
        print("SKIP: Pillow required to generate original color pattern")
        sys.exit(77)
    encoder,sysroot,libs = (Path(p).resolve() for p in (encoder,sysroot,libs))
    verify_encoder(encoder)
    assert hashlib.sha256((libs / "libstdc++.so.6").read_bytes()).hexdigest() == (
        "872a80722a2469067c6167d4a1a7958c6b19f7942cb5a34f9404c25a36c3fa1b")
    for compiler in (cc,cxx):
        assert "clang version 19.1.7" in subprocess.check_output([*compiler,"--version"],text=True)
    assert "version 10.0.13" in subprocess.check_output([qemu,"--version"],text=True)
    assert "cmake version 3.31.6" in subprocess.check_output(["cmake","--version"],text=True)
    helper = runpy.run_path(str(HERE / "test-photos-default-device-build.py"))
    source = helper["checked_sources"](source)
    env = {k:v for k,v in os.environ.items() if k not in ("BIRD_DEVICE","BIRD_LOCAL_LAUNCHER_DIR")}
    with tempfile.TemporaryDirectory(prefix="bird-photos-heic-") as tmp:
        work = Path(tmp)
        for name in helper["SOURCES"]:
            (work/name).symlink_to(source/name,target_is_directory=True)
        drivers = (work/"cc",work/"cxx")
        for path,cmd in zip(drivers,(cc,cxx)):
            path.write_text("#!/bin/sh\nexec "+shlex.join(cmd)+' "$@"\n')
            path.chmod(0o755)
        subprocess.run(["bash",ROOT/"apps/photos/build.sh",work/"out"],cwd=work,
            env={**env,"CC":str(drivers[0]),"CXX":str(drivers[1])},check=True,timeout=600)
        binary = work/"out/bin/photos-heic"
        im = Image.new("RGB",(W,H))
        for index,color in enumerate(COLORS):
            x,y=(index%2)*(W//2),(index//2)*(H//2)
            im.paste(color,(x,y,x+W//2,y+H//2))
        png=work/"original.png";im.save(png)
        encoder_env={**env,"LD_LIBRARY_PATH":str(encoder/"usr/lib/x86_64-linux-gnu"),
            "LIBHEIF_PLUGIN_PATH":str(encoder/"usr/lib/x86_64-linux-gnu/libheif/plugins")}
        for thumb in (False,True):
            image=work/("thumb.heic" if thumb else "full.heic")
            subprocess.run([encoder/"usr/bin/heif-enc","-L","--no-alpha","-p","x265:pools=none",
                "-p","x265:frame-threads=1",*(["-t","64"] if thumb else []),
                "-o",image,png],env=encoder_env,check=True,timeout=60)
            original=image.read_bytes()
            for small in ((0,1) if thumb else (0,)):
                for turn in range(4):
                    meta,pixels=decode(qemu,sysroot,libs,binary,image,work,turn,small,
                                      2 if thumb and not small else 1)
                    w,h=(64,32) if small else (W,H)
                    if turn&1:
                        w,h=h,w
                    fw,fh=(H,W) if turn&1 else (W,H)
                    assert meta==(3,w,h,fw,fh),(thumb,small,turn,meta)
                    maximum=check(pixels,w,turn,small)
                    print(f"PASS HEIC thumb={thumb} small={small} turn={turn}: "
                          f"{w}x{h}, max original channel error {maximum}",flush=True)
            assert image.read_bytes()==original


if __name__=="__main__":
    main()
