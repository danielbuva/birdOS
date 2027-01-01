#!/usr/bin/env python3
"""Original collection name and software update introduction, display-only."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
# Japanese preview title follows the approved アップデート label; only its title pixels changed.
BEFORE={'collection': {'de': '942d89e999d5a04d331d76ed560bcfe67fdb2ba4b9485fd516f11cc6928d18d4', 'en': 'f5da4709aca7639a65707e95fc773f7cef8abee618418569689e6cefe0021329', 'es': 'f6a4434fc53fce106bbbdbd7ac633c0b3f31470693948e709b10147285610a3f', 'fr': '4d81650e906b18fd1c2f50fc9a37ef1c5a1d69037e602ab6077e0fd640bfd838', 'it': '2aceb9bf12e63af94caac685620e39ce155fe9607b04a00c589947dd6ace609d', 'ja': 'a16b2b128cf05ed6f43bba76cd764fb48b4bb80feb9681f47c7245b818540c92', 'ko': 'ff350e25088894ad5dc85c0415bd5f13485c965c9fc68d6dac92b23e236f5615', 'pt': 'ab25be4f7d913bcf355d64df3be520d5e259f834c966227e10c7ab88d3aff3c6', 'ru': '7a078bb2e2efd0a40fee747f6626d2ca13e339d698947cd03c2ac7213fe04c8d', 'zh': '290ee7fed31509d4d7b396f63b2c2886a009e5548c25046ff962d09e9c4e8fa9'}, 'preview': {'de': '38e0cbc73734ad7563780ecd4bdbd0634a22429625f45f92f9f29fff97b3300d', 'en': '70c14ad85e0c0314bcf54fd992686e78f2cd7026f4fd97c81804b10b641642e0', 'es': '6eadaaf343cf78157462b94a8d169dc3ac4b2936dbda2105d2a4da6ffd39f083', 'fr': '1e3def6eb096eb2d4c0a2543bfbeceff64aedb3bd1845caf940095437cfe7cc8', 'it': 'e2894b073c69679f24ac4230b1bf624c911955c45e0e4074ab9bb6d03dd9a225', 'ja': 'ed4d878e476971df0e8ef93000ce12eb3ce5555a22f37a322247881cbafd516f', 'ko': 'b29e6e5abdbca6fe525c9ed6562b7c0aa99888e41c0937181151569f68fd4106', 'pt': '0e1e29fd74e0190d06e34dd7126ca2657078043d5b966ddcad1163a801ca3c7a', 'ru': 'd59493ba85a98ab4070e7368881d6a67085882c14b1285bacbf51879de118cd2', 'zh': '30ab0aa123c0f4c6dcf17ef6e937d92de9881107a6c4ecae42e45502529f809c'}}
cc=shutil.which("clang") or shutil.which("gcc")
if sys.platform!="linux" or not cc:
    print("SKIP: collection and introduction display needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-collection-intro-") as tmp:
    at=Path(tmp)
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    for width in (720,640):
        flags=[] if width==720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        for name,frames,source in (("collection",4,"collection-size-host.c"),("preview",1,"update-intro-size-host.c")):
            exe=at/name
            common=[cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",*flags]
            extra=["-I",ROOT/"launcher"] if name=="collection" else ["-I",KIT,KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm"]
            subprocess.run([*common,Path(__file__).with_name(source),*extra,"-o",exe],check=True)
            for lang,digest in BEFORE[name].items():
                raw=at/"frames.raw"
                args=["-" if lang=="en" else words/(lang+".birdlang")] if name=="collection" else []
                subprocess.run([exe,*args,raw],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                    "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},check=True,timeout=20)
                data=raw.read_bytes()
                assert len(data)==frames*width*480*4,(name,width,lang)
                if width==720: assert hashlib.sha256(data).hexdigest()==digest,(name,lang)
                if width==640 and name=="preview" and lang=="ja":
                    assert hashlib.sha256(data).hexdigest()=="9feee24f05e4dcda5b74c59cc0654abb4a60b8bc3a6eb620157741f51e79a9cf"
print("PASS 50 exact default and 50 narrow name/intro comparisons")
