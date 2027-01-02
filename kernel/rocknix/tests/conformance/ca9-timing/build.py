# SPDX-License-Identifier: CC0-1.0
"""Original 128 KiB WonderSwan timer witness."""
from pathlib import Path
import struct
import subprocess
HERE=Path(__file__).resolve().parent

def cartridge(mode,folder,assembler,objcopy):
    folder.mkdir()
    subprocess.run([assembler,'--32','--defsym',f'MODE={mode}',str(HERE/'timing.s'),'-o','timing.o'],cwd=folder,check=True)
    subprocess.run([objcopy,'-O','binary','-j','.text','timing.o','timing.bin'],cwd=folder,check=True)
    bank=(folder/'timing.bin').read_bytes()
    assert len(bank)==65536 and bank[-16:-11]==bytes.fromhex('ea000000f0')
    out=bytearray(bytes(65536)+bank)
    out[-2:]=struct.pack('<H',sum(out[:-2])&0xffff)
    return bytes(out)
