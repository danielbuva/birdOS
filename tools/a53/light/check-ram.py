#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare PC Engine data accesses with the original handlers, one bank at a time."""
from pathlib import Path
import subprocess
import sys


def between(text, first, stop):
    start = text.index(first)
    return text[start:text.index(stop, start)]


def program(source):
    cpu = (source / "mednafen/pce_fast/huc6280.c").read_text()
    machine = (source / "libretro.cpp").read_text()
    access = between(cpu, "static INLINE uint8 RdMem(", "static INLINE uint8 RdOp(")
    if "BaseRAM[" not in access:
        raise ValueError("Use a prepared source tree with the direct RAM accesses")
    handlers = between(machine, "static DECLFR(BaseRAMRead)", "static DECLFW(BaseRAMWrite_Mirrored)")
    handlers += between(machine, "static DECLFW(BaseRAMWrite_Mirrored)", "\n}") + "\n}\n"
    mapping = between(machine, "HuCPU.PCERead[0xF8] = BaseRAMRead;", "for(x = 0xf8;")
    return r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t uint8;
typedef uint16_t uint16;
#define INLINE inline
#define DECLFR(name) uint8 name(unsigned A)
#define DECLFW(name) void name(unsigned A, uint8 V)
static uint8 BaseRAM[32768 + 8192];
static struct {
    uint8 MPR[9];
    uint8 (*PCERead[256])(unsigned);
    void (*PCEWrite[256])(unsigned, uint8);
} HuCPU;
static unsigned reads, writes, last;
static uint8 value;
static DECLFR(read_other) {
    ++reads;
    last = A;
    return (A >> 13) ^ A;
}
static DECLFW(write_other) {
    ++writes;
    last = A;
    value = V;
}
""" + handlers + access + r"""
int main(int argc, char **argv) {
    for (unsigned b = 0; b < 256; ++b) {
        HuCPU.PCERead[b] = read_other;
        HuCPU.PCEWrite[b] = write_other;
    }
""" + mapping + r"""
    for (unsigned b = 0; b < 256; ++b) {
        memset(HuCPU.MPR, b, sizeof HuCPU.MPR);
        int other = HuCPU.PCERead[b] == read_other;
        for (unsigned p = 0; p < 8192; ++p) {
            unsigned addr = ((p & 7) << 13) | p;
            unsigned phys = (b << 13) | p;
            BaseRAM[p] = b ^ (p * 67);
            uint8 want = HuCPU.PCERead[b](phys);
            reads = writes = last = 0;
            uint8 got = RdMem(addr);
            if (argc == 2 && !strcmp(argv[1], "fault") && b == 251 && p == 8191)
                got ^= 1;
            if (got != want || reads != (unsigned)other || (other && last != phys)) {
                fprintf(stderr, "read mismatch at %02x:%04x\n", b, p);
                return 3;
            }
            uint8 v = ~BaseRAM[p];
            HuCPU.PCEWrite[b](phys, v);
            uint8 expected = BaseRAM[p];
            BaseRAM[p] = ~v;
            writes = last = value = 0;
            WrMem(addr, v);
            if (BaseRAM[p] != expected || writes != (unsigned)other ||
                (other && (last != phys || value != v))) {
                fprintf(stderr, "write mismatch at %02x:%04x\n", b, p);
                return 3;
            }
        }
        // Reading a word at the end of a page can cross into a different bank.
        for (unsigned page = 0; page < 8; ++page) {
            HuCPU.MPR[page] = b;
            HuCPU.MPR[page + 1] = (b + 1) & 255;
            unsigned a = (page << 13) + 8191;
            unsigned lo = HuCPU.PCERead[b]((b << 13) + 8191);
            unsigned hi = HuCPU.PCERead[(b + 1) & 255](((b + 1) & 255) << 13);
            if (RdMem16(a) != (lo | hi << 8))
                return 4;
        }
    }
    puts("ok - all 256 banks, 8192 offsets and 2048 word crossings");
}
"""


def main(source, out):
    out.mkdir()
    exe = (out / "check").resolve()
    subprocess.run(["gcc", "-Wall", "-Wextra", "-Werror", "-O2", "-fsanitize=address,undefined",
                    "-fno-sanitize-recover=all", "-x", "c", "-", "-o", exe],
                   input=program(source), text=True, check=True)
    subprocess.run([exe], check=True)
    fault = subprocess.run([exe, "fault"], stderr=subprocess.PIPE, text=True)
    if fault.returncode != 3 or fault.stderr.strip() != "read mismatch at fb:1fff":
        raise RuntimeError(f"Unexpected fault result {fault}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: check-ram.py NEW/src-beetle_pce_fast NEW_TEST_DIRECTORY")
    main(*map(Path, sys.argv[1:]))
