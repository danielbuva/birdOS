#!/usr/bin/env python3
"""V1c: actual Achievements program default/explicit device byte comparison.

BIRD_ACHIEVEMENTS_SOURCE points at extracted rcheevos and chdr recipe pins
(apps/achievements/upstream.tsv, apply the listed patch), with arm64/ containing
the signed Debian 13 libcurl4-openssl-dev and libcurl4t64 8.14.1-2+deb13u7.
Archive input SHA256s are in upstream.tsv; Debian package SHA256s:
013f0a7c3cda820a77133a7cc36e8b07d1646260c7f8dee8c93b63641b823485
264718feb6d2466fff82da4dd783a1f221ae73031fbda7a9e398cc5861fd2303.
Verify the extracted content; no downloader, program execution or service.
This is a comparison cross-link, not a production system runtime SDK claim.
"""
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
def fingerprint(folder,count,expected):
    files=sorted(p for p in folder.rglob("*") if p.is_file())
    h=hashlib.sha256()
    for p in files:
        h.update(str(p.relative_to(folder)).encode()+b"\0"+hashlib.sha256(p.read_bytes()).digest())
    assert len(files)==count and h.hexdigest()==expected,folder

def checked_sources():
    source=os.environ.get("BIRD_ACHIEVEMENTS_SOURCE")
    if not source:
        print("SKIP: extracted pinned Achievements/curl sources required")
        sys.exit(77)
    d=Path(source).resolve()
    fingerprint(d/"rcheevos",117,"accbe7ccacaa7ba5c9adbc1840b468034afaad07593685c7f05dda24c3cb4f3d")
    fingerprint(d/"chdr",131,"7c77d918e018c0c1fe4ffd34b90586c50a8005b3bb37b49ac5be04e6cd0ac270")
    includes=d/"arm64/usr/include/aarch64-linux-gnu"
    libs=d/"arm64/usr/lib/aarch64-linux-gnu"
    fingerprint(includes/"curl",12,"fecaf4e9291f8bddade6fff152d47e692801f72d5de1dfdff42634eec863bbf7")
    assert hashlib.sha256((libs/"libcurl.so").read_bytes()).hexdigest()=="98c0caeb9ff368f8ecc9223f1f22a922d2fd28c2326969d38eaba85316850b16"
    return d,includes,libs

def main():
    cc=shlex.split(os.environ.get("BIRD_Q8_CC",""))
    if not cc:
        print("SKIP: matched ARM64 Clang required")
        sys.exit(77)
    assert "clang version 19.1.7" in subprocess.check_output([*cc,"--version"],text=True)
    d,includes,libs=checked_sources()
    sysroot=next(Path(x.split("=",1)[1]) for x in cc if x.startswith("--sysroot="))
    # Debian's cross libm linker script names /usr/aarch64-linux-gnu/lib/...
    # Keep compiler headers on the target sysroot and resolve the actual library
    # via the enclosing extracted Debian root, not a stub or a new library.
    linkroot=sysroot.parents[1]
    assert (linkroot/"usr/aarch64-linux-gnu/lib/libm.so.6").is_file()
    cc=["--ld-path="+x.split("=",1)[1] if x.startswith("-fuse-ld=/") else x for x in cc]
    cc += ["-I"+str(includes),"-L"+str(libs),"-Wno-unused-command-line-argument",
           f"-Wl,--sysroot={linkroot},--build-id=none"]
    env={k:v for k,v in os.environ.items() if k not in ("BIRD_DEVICE","BIRD_LOCAL_LAUNCHER_DIR")}
    with tempfile.TemporaryDirectory(prefix="bird-achievements-default-") as tmp:
        work=Path(tmp)
        for name in ("rcheevos","chdr"):
            (work/name).symlink_to(d/name,target_is_directory=True)
        compiler=work/"compiler"
        images=[]
        for mode in ("default","explicit"):
            extra=[f'-DBIRD_CONTRACT_HEADER="{ROOT/"launcher/bird-device-contract.h"}"'] if mode=="explicit" else []
            compiler.write_text("#!/bin/sh\nexec "+shlex.join([*cc,*extra])+' "$@"\n')
            compiler.chmod(0o755)
            out=work/mode
            subprocess.run(["sh",ROOT/"apps/achievements/build.sh",out],cwd=work,
                           env={**env,"CC":str(compiler)},check=True,timeout=180)
            image=(out/"bin/achievements").read_bytes()
            assert image[:6]==b"\x7fELF\x02\x01" and struct.unpack_from("<H",image,18)==(183,)
            readelf=shutil.which("readelf")
            if readelf:
                dynamic=subprocess.check_output([readelf,"-d",out/"bin/achievements"],text=True)
                assert "libcurl.so.4" in dynamic and "libm.so.6" in dynamic and "libc.so.6" in dynamic
            images.append(image)
        assert images[0]==images[1]
        print(f"PASS actual Achievements ARM64 recipe: {len(images[0])} bytes, SHA256 {hashlib.sha256(images[0]).hexdigest()}")

if __name__=="__main__":
    main()
