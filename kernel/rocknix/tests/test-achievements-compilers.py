#!/usr/bin/env python3
"""Q10d: expanded warning gate for recipe-pinned Achievements TUs."""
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
sources=runpy.run_path(str(HERE/"test-achievements-default-device-build.py"))
ccs=[shlex.split(os.environ.get(name,"")) for name in ("BIRD_Q8_CC","BIRD_ARM64_GCC")]
if not all(ccs):
    print("SKIP: matched ARM64 Clang and GCC required")
    sys.exit(77)
d,includes,libs=sources["checked_sources"]()
with tempfile.TemporaryDirectory(prefix="bird-achievements-compile-") as temp:
    work=Path(temp)
    for cc,version,name in zip(ccs,("clang version 19.1.7","14.2.0"),("clang","gcc")):
        assert version in subprocess.check_output([*cc,"--version"],text=True)
        cc=[arg for arg in cc if not arg.startswith("-fuse-ld=")]
        for tu in ("achievements","hash","disc","screen"):
            obj=work/f"{tu}-{name}.o"
            flags=["-mcpu=cortex-a53","-Os","-std=gnu11","-ffunction-sections","-fdata-sections",
                   "-DRC_DISABLE_LUA","-Wall","-Wextra","-Werror","-Wno-unused-function",
                   "-Wformat=2","-Wno-format-nonliteral","-Wstrict-prototypes"]
            dirs=[includes,d/"rcheevos/include",d/"rcheevos/src",d/"rcheevos/src/rapi",d/"chdr",
                  d/"chdr/include",d/"chdr/deps/miniz-3.1.2",d/"chdr/deps/lzma-26.02/include",
                  d/"chdr/deps/zstd-1.6.0",ROOT/"apps/achievements",ROOT/"apps/kit",ROOT/"tools/phone"]
            result=subprocess.run([*cc,*flags,*[f"-I{x}" for x in dirs],"-c",
                                   ROOT/"apps/achievements"/f"{tu}.c","-o",obj],
                                  text=True,capture_output=True,timeout=90)
            assert result.returncode==0 and not result.stderr,(tu,name,result.returncode)
            elf=obj.read_bytes()[:64]
            assert elf[:6]==b"\x7fELF\x02\x01" and struct.unpack_from("<HH",elf,16)==(1,183)
            print(f"PASS {tu}: actual {name} ARM64 expanded-warning compile, no diagnostics")
