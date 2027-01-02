#!/usr/bin/env python3
"""Build the ordinary FreeIntv memory routines without a core, BIOS or cartridge."""

import argparse
import hashlib
from pathlib import Path
import os
import re
import shutil
import statistics
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("source", type=Path, help="exact pinned FreeIntv source directory")
p.add_argument("--cc", default=os.environ.get("CC", "gcc"))
p.add_argument("--bench", action="store_true")
args = p.parse_args()
PATCH = Path(__file__).resolve().parents[3] / "tools/system/freeintv-method4-ram.patch"
blobs = {
    "ivoice.c": "1caeec58ae810feb6ff21f945619c93806d2e28d",
    "ivoice.h": "7a1364f71f563b193f4db24964ca0d508b49f792",
    "cart.c": "70ae65885cbe7b15abd408a0fbf4c60d87f70d5d",
    "memory.c": "0b08118a59713951dd27ba30ef5515938b689027",
    "memory.h": "27e2c0854470fae5ad1b1197355a9579b8901538",
}


def blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


assert blob((args.source / "LICENSE").read_bytes()) == "961f35efa9ee4afe002ba6e852df1f35037129a7"
assert all(blob((args.source / "src" / name).read_bytes()) == sha for name, sha in blobs.items())
prefix = r"""
#include <stdio.h>
int stic_gram,stic_reg,DisplayEnabled,STICMode;
static void ivoice_wr(int a,int v){(void)a;(void)v;}
static int ivoice_rd(int a){(void)a;return 0;}
static void PSGNotify(int a,int v){(void)a;(void)v;}
"""
harness = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include <time.h>
#include "memory.h"
static int first,last;
static void loadRange(int a,int b){first=a;last=b;}
"""
tail = r"""
static void controls(void) {
    writeMem(0x2000,0xBEEF);assert(readMem(0x2000)==0xBEEF);
    /* The normal, nonmapped ROM read/write policy stays intact. */
    static const int rom[]={0x1001,0x3001,0x5001,0x6801,0xA801,0xB001,0xD400,0xD801,0xF001};
    for(unsigned i=0;i<sizeof(rom)/sizeof(*rom);i++){
        int a=rom[i];int v=readMem(a);writeMem(a,0x1357);assert(readMem(a)==v);
    }
}
int main(int argc,char **argv){
    assert(argc==3);int mapped=atoi(argv[1]),repeat=atoi(argv[2]);
    MemoryInit();controls();load4();assert(first==0x5000&&last==0x6fff);
    unsigned good=0;
    for(unsigned i=0;i<1024;i++){
        unsigned v=0xA000|((i*73u+19u)&255u);
        writeMem(0xD000+i,v);good+=readMem(0xD000+i)==(v&255u);
    }
    assert(good==EXPECTED);controls();
    MemoryInit();controls();
    assert(readMem(0xD003)==0xffff);
    writeMem(0xD003,0x1245);assert(readMem(0xD003)==0xffff);
    if(mapped==1)load4();
    for(unsigned i=0;i<1024;i++)writeMem((mapped==1?0xD000:0x2000)+i, i|0xA000);
    uint64_t sum=0;struct timespec b,e;clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&b);
    static const int bases[]={0x2000,0x5000,0x100,0xA000};
    for(int j=0;j<repeat;j++){
        int a=mapped==2?bases[j&3]+((j>>2)&127):(mapped==1?0xD000:0x2000)+(j&1023);
        sum+=(unsigned)readMem(a);
    }
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&e);
    printf("%u %llu %lld\n",good,(unsigned long long)sum,(long long)(e.tv_sec-b.tv_sec)*1000000000LL+e.tv_nsec-b.tv_nsec);
}
"""


def check_voice(tree, enabled):
    source = (tree / "src/ivoice.c").read_text()
    pair = source[
        source.index("ivoice_t intellivoice;") : source.index(
            "/* ===", source.index("void ivoiceUnserialize(")
        )
    ]
    probe = (
        r"""
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#define AUDIO_FREQUENCY 44100
#include "src/ivoice.h"
"""
        + pair
        + r"""
int main(void)
{
    struct ivoiceSerialized state;
    int16_t original, current;
    uint8_t page;
    memset(&state, 0x88, sizeof state);
    intellivoice.cur_buf = &original;
    intellivoice.rom[5] = &page;
    intellivoice.cur_len = 19;
    ivoiceBuffer[1] = 7;
    ivoiceSerialize(&state);
    assert(state.main.cur_buf == (FIXED ? NULL : &original));
    assert(state.main.rom[5] == (FIXED ? NULL : &page));
    /* The legacy representation includes the old process's pointers. */
    state.main.cur_buf = &original;
    state.main.rom[5] = &page;
    intellivoice.cur_len = ivoiceBuffer[1] = 0;
    intellivoice.cur_buf = &current;
    intellivoice.rom[5] = NULL;
    ivoiceUnserialize(&state);
    assert(intellivoice.cur_len == 19 && ivoiceBuffer[1] == 7);
    assert(intellivoice.cur_buf == &current && intellivoice.rom[5] == NULL);
}
"""
    )
    (tree / "voice.c").write_text(probe)
    subprocess.run(
        [args.cc, "-std=c11", "-O2", f"-DFIXED={enabled}", "voice.c", "-o", "voice"], cwd=tree, check=True
    )
    subprocess.run([tree / "voice"], check=True)


with tempfile.TemporaryDirectory(prefix="bird-freeintv-") as folder:
    work = Path(folder)
    exes = []
    for enabled in (0, 1):
        tree = work / str(enabled)
        (tree / "src").mkdir(parents=True)
        for name in blobs:
            (tree / "src" / name).write_bytes(
                (args.source / "src" / name).read_bytes().replace(b"\r\n", b"\n")
            )
        if enabled:
            subprocess.run(
                ["patch", "-p1", "--fuzz=0", "--batch", "-i", str(PATCH.resolve())], cwd=tree, check=True
            )
            subprocess.run(
                ["patch", "-p1", "--fuzz=0", "--batch", "-i", PATCH.with_name("freeintv-voice-state.patch")],
                cwd=tree,
                check=True,
            )
        check_voice(tree, enabled)
        memory = (tree / "src/memory.c").read_text()
        memory = memory[memory.index("unsigned int Memory[0x10000];") :]
        cart = (tree / "src/cart.c").read_text()
        load4 = re.search(r"^void load4\(\)\n\{.*?^\}", cart, re.M | re.S).group()
        (tree / "memory.c").write_text(prefix + memory)
        (tree / "test.c").write_text(harness + load4 + "\n" + tail)
        exe = tree / "test"
        exes.append(exe)
        subprocess.run(
            [
                args.cc,
                "-O2",
                "-std=gnu11",
                f"-DEXPECTED={1024 if enabled else 0}",
                "-I",
                str(tree / "src"),
                str(tree / "memory.c"),
                str(tree / "test.c"),
                "-o",
                str(exe),
            ],
            check=True,
        )

    def run(exe, mapped, repeat):
        return tuple(map(int, subprocess.check_output([exe, str(mapped), str(repeat)], text=True).split()))

    a, b = [run(exe, 0, 1024) for exe in exes]
    assert a[:2] == (0, b[1]) and b[0] == 1024
    print(
        "ordinary method-4 writes 0/1024 -> 1024/1024; ordinary RAM, ROM and next-map controls pass",
        flush=True,
    )
    if args.bench:
        for mapped in (0, 1, 2):
            times = [[], []]
            sums = [set(), set()]
            for i in range(7):
                for j in [0, 1] if i % 2 == 0 else [1, 0]:
                    r = run(exes[j], mapped, 2000000)
                    sums[j].add(r[1])
                    times[j].append(r[2] / 1e6)
            assert len(sums[0]) == len(sums[1]) == 1
            if mapped != 1:
                assert sums[0] == sums[1]
            print(
                "mapped",
                mapped,
                "host CPU ms/2M reads",
                *map(statistics.median, times),
                "sums",
                sums,
                flush=True,
            )
