#!/usr/bin/env python3
"""Q10c: actual recipe-pinned Terminal TU with ARM64 GCC/Clang warnings."""
import os
from pathlib import Path
import runpy
import shlex
import struct
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
helpers=runpy.run_path(str(HERE/"test-terminal-native-ordinary.py"))
ccs=[shlex.split(os.environ.get(name,"")) for name in ("BIRD_Q8_CC","BIRD_ARM64_GCC")]
if not all(ccs):
    print("SKIP: matched ARM64 Clang and GCC required (BIRD_Q8_CC/BIRD_ARM64_GCC)")
    sys.exit(77)
d=helpers["pinned_sources"]()
with tempfile.TemporaryDirectory(prefix="bird-terminal-compile-") as temp:
    work=Path(temp)
    helpers["prepare"](work,d)
    for cc,version,name in zip(ccs,("clang version 19.1.7","14.2.0"),("clang","gcc")):
        assert version in subprocess.check_output([*cc,"--version"],text=True)
        cc=[arg for arg in cc if not arg.startswith("-fuse-ld=")]
        obj=work/(name+".o")
        result=subprocess.run([*cc,"-mcpu=cortex-a53","-Os","-std=gnu11","-Wall","-Wextra","-Werror",
                               "-Wformat=2","-Wno-format-nonliteral","-Wstrict-prototypes",
                               "-ffunction-sections","-fdata-sections","-I",work,
                               "-I",work/"libvterm/include","-c",ROOT/"apps/terminal/terminal.c","-o",obj],
                              text=True,capture_output=True,timeout=90)
        assert result.returncode==0 and not result.stderr,(name,result.returncode)
        elf=obj.read_bytes()[:64]
        assert elf[:6]==b"\x7fELF\x02\x01" and struct.unpack_from("<HH",elf,16)==(1,183)
        print(f"PASS Terminal: actual ARM64 {name} expanded-warning compile, no diagnostics")
