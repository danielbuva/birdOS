"""Compile original 65C02 RAM payload and normal BLL/BS93 load header."""
from pathlib import Path
import hashlib
import struct
import subprocess

HERE=Path(__file__).resolve().parent
CASES=("page0-palette0","page1-palette0","page0-palette3","page1-palette3")
CA_PIN="5a0069522114382df37845e1aa4ea5e5c5f41587884a4766930514bb6aa093de"
LD_PIN="1515ac684f2dc271d645e5a8915838c917a7cf0ecce9a89e460e1d3aab07d6fa"


def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build(case, folder, ca65, ld65):
    assert case in CASES
    assert digest(ca65)==CA_PIN and digest(ld65)==LD_PIN
    page=0xA0 if case.startswith("page1") else 0x80
    pal=3 if case.endswith("3") else 0
    src=folder/"video.s";src.write_bytes((HERE/"video.s").read_bytes())
    cfg=folder/"ram.cfg";cfg.write_bytes((HERE/"ram.cfg").read_bytes())
    obj=folder/"stage.obj";raw=folder/"stage.bin"
    subprocess.run([str(Path(ca65).resolve()),"-D",f"DISPLAY_PAGE={page}","-D",f"PAL_PHASE={pal}",
                    "-o",str(obj),str(src)],check=True,timeout=30,cwd=folder)
    subprocess.run([str(Path(ld65).resolve()),"-C",str(cfg),"-o",str(raw),str(obj)],
                    check=True,timeout=30,cwd=folder)
    body=raw.read_bytes();assert 0<len(body)<0x7e00
    # BLL is a public direct-RAM load format, not a signed cartridge image.
    return bytes.fromhex("80 08")+struct.pack(">HH",0x200,len(body)+10)+b"BS93"+body
