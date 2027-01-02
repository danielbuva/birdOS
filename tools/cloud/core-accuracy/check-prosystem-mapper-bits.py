#!/usr/bin/env python3
"""Ordinary A78 metadata classification with generated headers."""

import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("source", type=Path, help="exact pinned ProSystem directory")
p.add_argument("--cc", default=os.environ.get("CC", "gcc"))
args = p.parse_args()
PATCH = Path(__file__).resolve().parents[3] / "tools/system/prosystem-mapper-bits.patch"
expected = {
    "core/Cartridge.c": "1ccd3e079e7c725b646c4db76f4d7082c91f1e8d",
    "core/Cartridge.h": "86f4ee19abb9ac04a7df7daf414aa65ee83e5bdd",
    "License.txt": "0138fa86a2a2c146b3a50773b899a1193b3cf640",
}


def blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


for name, sha in expected.items():
    assert blob((args.source / name).read_bytes()) == sha, name
header = (args.source / "core/Cartridge.h").read_text()
constants = "\n".join(re.findall(r"^#define CARTRIDGE_TYPE_\w+ \d+", header, re.M))
assert len(constants.splitlines()) == 8
prefix = (
    r"""
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <assert.h>
static uint32_t cartridge_size,cartridge_flags;
static uint8_t cartridge_type,cartridge_controller[2],cartridge_region;
static bool cartridge_pokey,cartridge_bupchip;
"""
    + constants
)
harness = r"""
int main(void){
    const uint8_t flags[]={0,2,3,4,5,6,7,8,9,10,11,0x12,2};
    const uint8_t want[]={0,1,1,3,3,3,3,4,4,4,4,4,2};
    unsigned correct=0;
    for(unsigned i=0;i<sizeof(flags);i++){
        uint8_t h[58]={0}; /* metadata only, not a cartridge file */
        const uint32_t size=i==0?32768:i==12?262144:131072;
        h[49]=size>>24;h[50]=size>>16;h[51]=size>>8;h[52]=size;
        h[53]=0;h[54]=flags[i];h[55]=h[56]=1;h[57]=0;
        cartridge_ReadHeader(h);
        assert(cartridge_size==size&&cartridge_controller[0]==1&&cartridge_controller[1]==1&&cartridge_region==0);
        assert(cartridge_pokey==(bool)(flags[i]&1)&&!cartridge_bupchip&&cartridge_flags==0);
        if(cartridge_type==want[i])correct++;
        else assert(!ENABLED&&i==11&&cartridge_type==CARTRIDGE_TYPE_NORMAL);
    }
    /* This choice also determines whether a state contains 16 KiB
     * of cartridge RAM. Unknown combinations must never add that read. */
    for (unsigned i=0;i<256;i++) {
        uint8_t h[58]={0};
        h[50]=2;h[54]=i;
        cartridge_ReadHeader(h);
        assert((cartridge_type==CARTRIDGE_TYPE_SUPERCART_RAM)==(i>=4 && i<=7));
        assert((cartridge_type==CARTRIDGE_TYPE_SUPERCART_ROM)==
               ((i>=8 && i<=11) || (ENABLED && i>=16 && i<=19)));
    }
    assert(correct==(ENABLED?13:12));
    printf("%u/13\n",correct);
}
"""
with tempfile.TemporaryDirectory(prefix="bird-prosystem-metadata-") as folder:
    work = Path(folder)
    passed = []
    for enabled in (0, 1):
        tree = work / str(enabled)
        (tree / "core").mkdir(parents=True)
        origin = (args.source / "core/Cartridge.c").read_bytes().replace(b"\r\n", b"\n")
        path = tree / "core/Cartridge.c"
        path.write_bytes(origin)
        if enabled:
            subprocess.run(
                ["patch", "-p1", "--fuzz=0", "--batch", "-i", str(PATCH.resolve())], cwd=tree, check=True
            )
        text = path.read_text()
        fn = re.search(
            r"^static void cartridge_ReadHeader\(const uint8_t\* header\)\n\{.*?^\}", text, re.M | re.S
        ).group()
        # All nonclassification source remains byte-identical in normalized form.
        old_fn = re.search(
            r"^static void cartridge_ReadHeader\(const uint8_t\* header\)\n\{.*?^\}",
            origin.decode(),
            re.M | re.S,
        ).group()
        assert text.replace(fn, old_fn) == origin.decode()
        c = tree / "metadata.c"
        c.write_text(prefix + "\n" + fn + "\n" + harness)
        exe = tree / "metadata"
        subprocess.run(
            [
                args.cc,
                "-O2",
                "-std=gnu11",
                "-Wall",
                "-Wextra",
                "-Werror",
                f"-DENABLED={enabled}",
                str(c),
                "-o",
                str(exe),
            ],
            check=True,
        )
        passed.append(subprocess.check_output([exe], text=True).strip())
    assert passed == ["12/13", "13/13"]
    print("ordinary mapper classifications", *passed, "; other metadata exact; no cartridge executed")
