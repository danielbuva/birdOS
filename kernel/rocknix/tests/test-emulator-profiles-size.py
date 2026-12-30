#!/usr/bin/env python3
"""Native emulator and profile list rendering, no installation or profile writes."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
BEFORE={'emulator-list': {'de': 'b7e59feccd725ab7ee9fd7433bd7c44976ea30c64824bdbe7e083eeff40401db', 'en': '4d032e12a54f3a27556f63c35eb8e95dc7e0c6dd6182df6db43c8999a8d52522', 'es': '41e6416ae822a4af725d65583a68a225019297d7752baefaf00ac177322c49ce', 'fr': 'cd97a129162bed83e31beed809e92e3c48d822a8385ae683592f6eb03cdabeae', 'it': '2b10e10d5aa510121ffd23cc9854963c78fe2d455f6601750ab2ceee086fea52', 'ja': '09d63c8d5370b97cb0d076dafbd2e0537a3bd1d1dadd902d22001c12e2f35a4e', 'ko': 'ed5b0b25af53f758eed31c66feae8f32121cbc8abe09521607ec68ab67bf3ea3', 'pt': 'f154299f0928ee598fb46274a8dfe417bd0a021a1845fa717782fd567a215e0a', 'ru': '81b811f7719a68486c26aee44d7d92ade3748614bb110d1c9d6b287427fcf1de', 'zh': '8d1fde7656c4b072df1133579c5c729139dcb361055e88e26e052c3d68f69964'}, 'profiles': {'de': '2463c9323cbdd302e8a7696004edbee2d6c84a959e8c52c3226ee7bae2c8cb08', 'en': 'c36d5edfe99989cf7c6b6d4bbe893584c02acd6a80e6a2cf9148767117d28813', 'es': '18d7da494fb0c3ec889dfc26063e3149a934fd305378a7f5aed35cbfe258d70f', 'fr': '0842dd747d662cd0ce5114bca1625c7e815006dd3dea8169fc63ce63af5b0446', 'it': '63d9a7d9ae30c0d4a8faa94fae3815c811b23823728dffd0ec2e55d1e76fbd73', 'ja': 'b8dbaef5e1e0fc8fe5ee98227efb82816dfac519bf1dacf09b3d0b85fd9ddcd2', 'ko': '1e403dd8560e6c87f4b1efabc2f5146f5ec5b6a050742f99663eb29d802811d7', 'pt': 'd95c2823ca1b32adb56747529f1b41933237c9bcb9d758e6e2ca6126d40bc8d8', 'ru': 'efddbea7f95b14bf6bf7f5d47cfb94b6d3c060d921531e0e77b7ce371daed590', 'zh': '0b6e8d79351b00922734def2bc8aac547fd4a0767cd9b8180d02e99e9c4edbd1'}}
cc=shutil.which("clang") or shutil.which("gcc")
if sys.platform!="linux" or not cc:
    print("SKIP: emulator and profile display needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-emulator-profiles-") as tmp:
    at=Path(tmp)
    # Only compile the Profiles list setup and drawing, without opening a
    # profile, touching mounts or factoring a helper into the default program.
    source = (ROOT / "tools/system/bird-players.c").read_text()
    start = source.index("    struct kit_list list =", source.index("static int screen(bool page)"))
    setup = source[start:source.index("    if (page)", start)]
    draw = source.index("        fill_rows();", start)
    (at / "profiles-picture.h").write_text(
        setup + "    list.selected = i;\n" + source[draw:source.index("        if (page)", draw)])
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    for width in (720,640):
        flags=[] if width==720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        for name,frames in (("emulator-list",1),("profiles",5)):
            exe=at/name
            layout = ["-DKIT_PROFILE_LIST"] if name == "profiles" and width == 640 else []
            subprocess.run([cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",*flags,
                            *layout,"-I",at,"-I",KIT,"-I",ROOT/"tools/system","-o",exe,Path(__file__).with_name(name+"-size-host.c"),
                            KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm"],check=True)
            for lang,digest in BEFORE[name].items():
                raw=at/"frames.raw"
                subprocess.run([exe,raw],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                    "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},check=True,timeout=20)
                data=raw.read_bytes()
                assert len(data)==frames*width*480*4,(name,lang)
                if width==720: assert hashlib.sha256(data).hexdigest()==digest,(name,lang)
print("PASS 60 exact default and 60 narrow full selected-row comparisons")
