#!/usr/bin/env python3
"""V1: byte-for-byte default vs explicit RG34XX-SP contract, compile/link only.

Set BIRD_Q8_CC to the matched ARM64 Clang/LLD command. The same compiler,
flags, sources and build directory are used for each pair; no device/card
tree, media, real settings, or programs are run. This is a comparison build,
not a release or a claim to cover programs with unavailable dependencies.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
KIT = ("apps/kit/bird-kit.c", "apps/kit/qrcodegen.c")
CONTRACT = ROOT / "launcher/bird-device-contract.h"
THEME = ROOT / "launcher/theme.generated.h"
# Self-contained, project-owned program recipes. Preserve special source sets
# and Picture's kit flag. Static comparison links remove host linker variance.
APPS = {
    "calculator": (("apps/calculator/calculator.c",), ()),
    "battery": (("apps/battery/battery.c",), ()),
    "screen": (("apps/screen/screen.c",), ()),
    "shortcuts": (("apps/shortcuts/shortcuts.c",), ()),
    "files": (("apps/files/files.c",), ("-std=gnu17",)),
    "notes": (("apps/notes/notes-main.c","apps/notes/notes.c"), ()),
    "picture": (("apps/picture/picture.c",), ("-DKIT_PICTURE_LIST",)),
    "clock": (("apps/clock/clock.c","apps/clock/clock-data.c","apps/clock/ring.c"), ()),
    "guide": (("apps/guide/guide-main.c","apps/guide/guide.c"), ()),
    "radio": (("apps/radio/app.c","apps/radio/radio-data.c","apps/radio/radio-player.c"), ()),
    "tv": (("apps/tv/app.c","apps/tv/list.c","apps/tv/guide.c","apps/radio/radio-data.c","apps/radio/radio-player.c"), ()),
    "playtime": (("apps/playtime/screen.c",), ()),
    "patches": (("apps/patches/patches-main.c","apps/patches/patches.c"), ()),
    "games": (("apps/games/games.c",), ()),
    # Native music UI executable only; no skin generation or media playback.
    "warbler-deck": (("apps/warbler-deck/deck.c",), ()),
}
def sections(path):
    """Record the actual linked ELF regions, not a disassembly/latency estimate."""
    readelf = shutil.which("readelf")
    assert readelf, "readelf is required for the cross-device comparison"
    raw = path.read_bytes()
    result = {}
    for line in subprocess.check_output([readelf, "-SW", path], text=True).splitlines():
        match = re.match(r"\s*\[\s*\d+\]\s+(\.\S+)\s+(\S+)\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)", line)
        if match:
            name, kind, address, offset, size = match.groups()
            address, offset, size = (int(v, 16) for v in (address, offset, size))
            digest = None if kind == "NOBITS" else hashlib.sha256(raw[offset:offset+size]).hexdigest()
            result[name] = (address, size, digest)
    assert {".text", ".rodata", ".bss"} <= result.keys(), path
    return result


def changes(before, after):
    """Distinguish address and size changes from byte changes within regions."""
    result = []
    for name in sorted(before.keys() | after.keys()):
        if name not in before or name not in after:
            result.append(f"{name}:presence")
            continue
        a,b=before[name],after[name]
        fields = [label for label,x,y in zip(("address","size","bytes"),a,b) if x!=y]
        if fields:
            result.append(f"{name}:{'+'.join(fields)}")
    return " ".join(result) or "none"


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--cross-device", action="store_true", help="compare same-display H700 app binaries across real source contracts")
args = parser.parse_args()

cc = os.environ.get("BIRD_Q8_CC")
if not cc:
    print("SKIP: V1 needs BIRD_Q8_CC with the ARM64 source-build compiler")
    sys.exit(77)
cc = shlex.split(cc)
assert "clang version 19.1.7" in subprocess.check_output([*cc,"--version"],text=True)
env = {k:v for k,v in os.environ.items() if k not in ("BIRD_DEVICE","BIRD_LOCAL_LAUNCHER_DIR")}
flags = ["-std=gnu11","-mcpu=cortex-a53","-Os","-static","-s","-ffunction-sections",
         "-fdata-sections","-Wl,--gc-sections,--build-id=none",
         "-I"+str(ROOT/"apps/kit"),"-I"+str(ROOT/"tools/phone"),
         "-I"+str(ROOT/"apps/radio"),"-I"+str(ROOT/"launcher")]
explicit = f'-DBIRD_CONTRACT_HEADER="{CONTRACT}"'
# The matching sysroot's real static libm, if an app needs it (no stub).
sysroot = next((Path(x.split("=",1)[1]) for x in cc if x.startswith("--sysroot=")),None)
assert sysroot and (sysroot/"lib/libm-2.41.a").is_file()
math = [str(sysroot/"lib/libm-2.41.a"),str(sysroot/"lib/libmvec.a")]
assert Path(math[1]).is_file()
with tempfile.TemporaryDirectory(prefix="bird-device-default-") as tmp:
    work=Path(tmp)
    with (work/"games-catalog.h").open("w") as f:
        subprocess.run([sys.executable,"-B",ROOT/"apps/games/pack.py",ROOT/"apps/games/catalog.tsv"],stdout=f,check=True)
    flags.append("-I"+str(work))
    if args.cross_device:
        # Three source targets currently have the same build facts except model
        # and DT/panel names. Their applications must not depend on those names.
        # The 720x480 and 720x720 controls demonstrate actual specialization.
        contracts = {"rg34xxsp": CONTRACT, **{name: ROOT/"devices"/name/"bird-device-contract.h"
                     for name in ("rg35xxsp","rg35xxh","rg28xx","rgcubexx")}}
        for name,(src,extra) in APPS.items():
            outputs = {}
            regions = {}
            for device, contract in contracts.items():
                out=work/f"{name}-{device}"
                subprocess.run([*cc,*flags,*extra,f'-DBIRD_CONTRACT_HEADER="{contract}"',
                                *(str(ROOT/s) for s in (*src,*KIT)),*math,"-o",out],
                               check=True,env=env,timeout=90)
                outputs[device]=out.read_bytes()
                regions[device]=sections(out)
            baseline = "rg35xxsp"
            for other in ("rg35xxh","rg28xx"):
                assert outputs[baseline]==outputs[other], (name,other,changes(regions[baseline],regions[other]))
            print(f"{name}: 3 narrow targets byte-identical ({len(outputs[baseline])} bytes, "
                  f"{hashlib.sha256(outputs[baseline]).hexdigest()})",flush=True)
            for target in ("rg35xxsp","rgcubexx"):
                # Differences in linked code can be address relocation/layout;
                # report observations rather than attributing every byte to work.
                delta = changes(regions["rg34xxsp"],regions[target])
                print(f"  {target} vs rg34xxsp: {len(outputs[target])-len(outputs['rg34xxsp']):+d} ELF bytes; {delta}",flush=True)
        print(f"PASS {len(APPS)} narrow-target groups (three real source contracts each), "
              "with original and square geometry controls; compile/link only")
        print("NOT ESTABLISHED: real panel, sticks, other hardware differences, provider SDK, full image, or identical runtime behavior")
        sys.exit(0)
    for name,(src,extra) in APPS.items():
        outputs=[]
        for mode in ("default","explicit"):
            out=work/f"{name}-{mode}"
            subprocess.run([*cc,*flags,*extra,*([explicit] if mode=="explicit" else []),
                            *(str(ROOT/s) for s in (*src,*KIT)),*math,"-o",out],check=True,env=env,timeout=90)
            outputs.append(out.read_bytes())
        assert outputs[0]==outputs[1],name
        print(f"{name} {len(outputs[0])} {hashlib.sha256(outputs[0]).hexdigest()}",flush=True)
    # Use the existing freestanding build recipe, with an explicit canonical
    # header passed by a compiler wrapper rather than inventing a device dir.
    clang=Path(cc[0]);lld=clang.parent/"ld.lld"
    readelf=clang.parent/"llvm-readelf"
    if not readelf.is_file():
        readelf=Path(shutil.which("readelf") or "")
    assert lld.is_file() and readelf.is_file()
    held=[]
    for component in ("final-launcher","bird-input-tester"):
        outputs=[]
        gates=[]
        for mode in ("default","explicit"):
            wrapper=work/"compiler"
            args=[str(clang)]
            if mode=="explicit":
                args += [explicit]
                if component=="final-launcher":args += [f'-DBIRD_THEME_HEADER="{THEME}"']
            wrapper.write_text("#!/bin/sh\nexec "+shlex.join(args)+' "$@"\n')
            wrapper.chmod(0o755)
            out=work/f"{component}-{mode}"
            result=subprocess.run(["sh",ROOT/"kernel/rocknix/build-bird-local-binary.sh","--build",component,
                                   "--object",work/"program.o","--output",out],
                                  env={**env,"CLANG":str(wrapper),"LLD":str(lld),"READELF":str(readelf)},
                                  capture_output=True,text=True,timeout=120)
            if result.returncode and not (component=="bird-input-tester" and out.is_file()
                                            and result.stderr.strip().endswith("input tester exceeded its binary budget")):
                raise RuntimeError(f"{component} {mode}: {result.stderr}")
            gates.append(result.returncode)
            outputs.append(out.read_bytes())
        assert gates[0]==gates[1] and outputs[0]==outputs[1],component
        if gates[0]:
            held.append(component)
            print(f"HELD {component}: identical output, existing binary size gate failed in both builds",flush=True)
        else:
            print(f"{component} {len(outputs[0])} {hashlib.sha256(outputs[0]).hexdigest()}",flush=True)
print(f"PASS {len(APPS)+2-len(held)} actual ARM64 program pairs byte-for-byte; {len(held)} held by existing build gates")
print("NOT RUN BY THIS TEST: other app/SDK builds; see these independent parity gates:")
for test in ("test-terminal-default-device-build.py", "test-achievements-default-device-build.py",
             "test-photos-default-device-build.py", "test-system-app-default-device-build.py",
             "test-bluetooth-default-device-build.py", "test-transfer-default-device-build.py",
             "test-remote-default-device-build.py"):
    assert (Path(__file__).parent / test).is_file(), test
    print("  " + test)
print("NOT ESTABLISHED BY THIS TEST: full external provider/Browser WPE/streaming-engine "
      "builds, production SDK, complete image, startup/device or theme parity.")
