#!/usr/bin/env python3
"""V1 follow-up: actual pinned Terminal build, default/explicit byte parity.

No linked program is run. The existing app recipe creates temporary packages.
"""
import hashlib
import os
from pathlib import Path
import runpy
import shlex
import struct
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
cc=shlex.split(os.environ.get("BIRD_Q8_CC",""))
if not cc:
    print("SKIP: matched ARM64 Clang/LLD required (BIRD_Q8_CC)")
    sys.exit(77)
assert "clang version 19.1.7" in subprocess.check_output([*cc,"--version"],text=True)
# Clang 19 deprecates the path form of -fuse-ld; preserve the same linker.
cc=["--ld-path="+x.split("=",1)[1] if x.startswith("-fuse-ld=/") else x for x in cc]
d=runpy.run_path(str(HERE/"test-terminal-native-ordinary.py"))["pinned_sources"]()
env={k:v for k,v in os.environ.items() if k not in ("BIRD_DEVICE","BIRD_LOCAL_LAUNCHER_DIR")}
with tempfile.TemporaryDirectory(prefix="bird-terminal-default-device-") as tmp:
    work=Path(tmp)
    for name in ("libvterm","spleen"):
        (work/name).symlink_to(d/name,target_is_directory=True)
    compiler=work/"compiler"
    images=[]
    for mode in ("default","explicit"):
        extra=[f'-DBIRD_CONTRACT_HEADER="{ROOT/"launcher/bird-device-contract.h"}"'] if mode=="explicit" else []
        compiler.write_text("#!/bin/sh\nexec "+shlex.join([*cc,*extra])+' "$@"\n')
        compiler.chmod(0o755)
        out=work/mode
        flags="-mcpu=cortex-a53 -Os -static -s -ffunction-sections -fdata-sections -Wl,--gc-sections,--build-id=none"
        subprocess.run(["bash",ROOT/"apps/terminal/build.sh",out],cwd=work,
                       env={**env,"CC":str(compiler),"FLAGS":flags},check=True,timeout=180)
        image=(out/"bin/terminal").read_bytes()
        assert image[:6]==b"\x7fELF\x02\x01" and struct.unpack_from("<H",image,18)==(183,)
        images.append(image)
    assert images[0]==images[1]
    print(f"PASS actual Terminal ARM64 recipe: {len(images[0])} bytes, SHA256 {hashlib.sha256(images[0]).hexdigest()}")
