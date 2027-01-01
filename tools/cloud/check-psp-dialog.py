#!/usr/bin/env python3
"""A PSP game with the console's own dialog up doesn't flash while pictures are skipped.

    unshare -m python3 tools/cloud/check-psp-dialog.py BUILD/PPSSPPSDL
    python3 tools/cloud/check-psp-dialog.py --button-disc PATH.iso [--half-rate]

The second form only builds a disc. It draws green while a face button is
down and purple otherwise. It samples and draws once per vblank or every
other vblank with --half-rate. It has no file I/O.

BUILD as for check-psp-resume.py. The game is our own: it draws a plain
picture into two buffers in turn and has the dialog drawn after the swap, as
WipEout Pure does. At FrameSkip 3 PPSSPP 2.0.2 shows it without the dialog for
one refresh and with it for three. Needs clang and lld with MIPS, and root.
"""
import importlib.util
import os
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

spec = importlib.util.spec_from_file_location("resume", Path(__file__).with_name("check-psp-resume.py"))
psp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(psp)

GAME = r"""
typedef unsigned u32;
int sceDisplaySetMode(int, int, int), sceDisplaySetFrameBuf(u32, int, int, int), sceDisplayWaitVblankStart(void);
int sceGeListEnQueue(u32, u32, int, void *), sceGeDrawSync(int);
int sceUtilityMsgDialogInitStart(void *), sceUtilityMsgDialogUpdate(int), sceUtilityMsgDialogGetStatus(void);
static u32 list[2][64], vertex[2][8];
static struct { u32 size, language, swap, threads[4], result[6], type, error; char text[512]; u32 options, button; }
    dialog = { 580, 1, 0, { 0x11, 0x13, 0x12, 0x10 }, { 0 }, 1, 0, "Load", 1, 0 };

static void picture(int b, u32 color) {
    volatile u32 *l = (u32 *)((u32)list[b] | 0x40000000), *v = (u32 *)((u32)vertex[b] | 0x40000000);
    v[0] = v[3] = color;
    v[1] = v[2] = v[5] = 0;
    v[4] = 272 << 16 | 480;
#define GE(command, value) *l++ = (u32)(command) << 24 | ((value) & 0xffffff)
    GE(0x9c, b * 0x88000); GE(0x9d, 0x40000 | 512); GE(0xd2, 3);        /* where, 8888 */
    GE(0x15, 0); GE(0x16, 271 << 10 | 479); GE(0xd4, 0); GE(0xd5, 271 << 10 | 479);
    GE(0x13, 0); GE(0xd3, 0x701); GE(0x12, 1 << 23 | 2 << 7 | 7 << 2);  /* clear color and depth */
    GE(0x10, (u32)vertex[b] >> 8 & 0xf0000); GE(1, (u32)vertex[b]); GE(4, 6 << 16 | 2);
    GE(0xd3, 0); GE(0x0f, 0); GE(0x0c, 0);
    sceGeListEnQueue((u32)list[b] | 0x40000000, 0, -1, 0);
    sceGeDrawSync(0);
}

#ifdef BUTTON_DISC
int sceCtrlPeekBufferPositive(void *, int);
void start(void) {
    u32 pad[4] = { 0 };
    sceDisplaySetMode(0, 480, 272);
    for (int b = 0;; b ^= 1) {
        sceDisplayWaitVblankStart();
#ifdef HALF_RATE
        sceDisplayWaitVblankStart();
#endif
        sceCtrlPeekBufferPositive(pad, 1);
        picture(b, pad[1] & 0xf000 ? 0xff50e030 : 0xffb03090);
        sceDisplaySetFrameBuf(0x04000000 + b * 0x88000, 512, 3, 1);
    }
}
#else
void start(void) {
    sceDisplaySetMode(0, 480, 272);
    for (int n = 0, b = 0;; n++, b ^= 1) {
        picture(b, 0xff90c080);
        sceDisplayWaitVblankStart();
        sceDisplaySetFrameBuf(0x04000000 + b * 0x88000, 512, 3, 1);
        if (n == 180)
            sceUtilityMsgDialogInitStart(&dialog);
        else if (sceUtilityMsgDialogGetStatus() == 2)
            sceUtilityMsgDialogUpdate(1);
    }
}
#endif
"""
IMPORTS = r"""
.set noreorder
.section .head, "ax"
j start
nop
.org 0x100
.2byte 0; .byte 1, 1; .ascii "BIRDTEST"; .space 20; .4byte 0, 0, 0, imports, imports_end
.macro LIB label, name, n
.section .imports, "a"
.4byte name_\label; .2byte 0, 0x4001; .byte 5, 0; .2byte \n; .4byte nid_\label, stub_\label
.section .rodata
name_\label: .asciz "\name"
.section .nids, "a"
nid_\label:
.section .stubs, "ax"
stub_\label:
.endm
.macro FN name, nid
.section .stubs, "ax"
.global \name
\name: jr $ra
nop
.section .nids, "a"
.4byte \nid
.endm
LIB display, sceDisplay, 3
FN sceDisplaySetMode, 0x0E20F177
FN sceDisplaySetFrameBuf, 0x289D82FE
FN sceDisplayWaitVblankStart, 0x984C27E7
LIB ge, sceGe_user, 2
FN sceGeListEnQueue, 0xAB49E76A
FN sceGeDrawSync, 0xB287BD61
#ifdef BUTTON_DISC
LIB ctrl, sceCtrl, 1
FN sceCtrlPeekBufferPositive, 0x3A622550
#else
LIB utility, sceUtility, 3
FN sceUtilityMsgDialogInitStart, 0x2AD8E239
FN sceUtilityMsgDialogUpdate, 0x95FC253B
FN sceUtilityMsgDialogGetStatus, 0x9A1C91D7
#endif
"""
LAYOUT = """SECTIONS { . = 0x08804000; .all : { *(.head) *(.text*) *(.stubs) imports = .; *(.imports) imports_end = .;
*(.nids) *(.rodata*) *(.data*) *(.bss*) . = ALIGN(16); LONG(0) } /DISCARD/ : { *(.reginfo .MIPS*) } }"""
# Writes the time and the color a quarter up the middle at every picture shown.
SHIM = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
static unsigned (*swap)(void *, void *), (*size)(void *, void *, int, int *);
static void *(*get)(const char *);
static unsigned shown(void *display, void *surface) {
    static FILE *f;
    static void (*pixels)(int, int, int, int, unsigned, unsigned, void *);
    unsigned char c[4] = { 0 };
    struct timespec t;
    int w = 0, h = 0;
    if (!f) {
        f = fopen(getenv("SHOWN"), "w");
        pixels = get("glReadPixels");
    }
    clock_gettime(CLOCK_MONOTONIC, &t);
    size(display, surface, 0x3057, &w);
    size(display, surface, 0x3056, &h);
    pixels(w / 2, h / 4, 1, 1, 0x1908, 0x1401, c);
    fprintf(f, "%ld.%09ld %02x%02x%02x\n", t.tv_sec, t.tv_nsec, c[0], c[1], c[2]);
    fflush(f);
    return swap(display, surface);
}
void *dlsym(void *library, const char *name) {
    static void *(*real)(void *, const char *);
    if (!real) real = dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.2.5");
    void *p = real(library, name);
    if (p && !strcmp(name, "eglGetProcAddress")) {
        get = p;
        size = real(library, "eglQuerySurface");
    }
    if (p && !strcmp(name, "eglSwapBuffers")) {
        swap = p;
        return shown;
    }
    return p;
}
"""


def build(tmp, buttons=False, half_rate=False):
    for name, text in (("game.c", GAME), ("imports.S", IMPORTS), ("layout", LAYOUT), ("shim.c", SHIM)):
        (tmp / name).write_text(text)
    mips = ["clang", "--target=mipsel-none-elf", "-march=mips2", "-mabi=32", "-msoft-float", "-mno-abicalls", "-fno-pic"]
    if buttons:
        mips.append("-DBUTTON_DISC")
        if half_rate:
            mips.append("-DHALF_RATE")
    for command in ([*mips, "-G0", "-O2", "-ffreestanding", "-fno-builtin", "-c", "game.c"], [*mips, "-c", "imports.S"],
                    ["ld.lld", "-T", "layout", "-e", "start", "imports.o", "game.o", "-o", "game.elf"],
                    ["llvm-objcopy", "-O", "binary", "-j", ".all", "game.elf", "game.bin"]):
        subprocess.run(command, cwd=tmp, check=True)
    if not buttons:
        subprocess.run(["cc", "-shared", "-fPIC", "shim.c", "-ldl", "-o", "shim.so"], cwd=tmp, check=True)
    body = (tmp / "game.bin").read_bytes()
    segment = struct.pack("<8I", 1, 0x100, 0x08804000, 0x200, len(body), len(body), 7, 0x40)
    return psp.disc((b"\x7fELF\1\1\1" + bytes(9) + struct.pack(
        "<HHIIIIIHHHHHH", 2, 8, 1, 0x08804000, 52, 0, 0x10a23001, 52, 32, 1, 40, 0, 0) + segment).ljust(0x100, b"\0") + body)


if sys.argv[1] == "--button-disc":
    if len(sys.argv) < 3 or sys.argv[3:] not in ([], ["--half-rate"]):
        sys.exit("Give a new .iso path and optionally --half-rate")
    with tempfile.TemporaryDirectory() as directory:
        image = build(Path(directory), buttons=True, half_rate="--half-rate" in sys.argv[3:])
        with Path(sys.argv[2]).open("xb") as f:
            f.write(image)
    sys.exit(0)

subprocess.run("mount --make-rprivate / && mkdir -p /storage && mount -t tmpfs t /storage", shell=True, check=True)
with tempfile.TemporaryDirectory() as directory:
    tmp = Path(directory)
    psp.GAME.parent.mkdir(parents=True)
    psp.GAME.write_bytes(build(tmp))
    ini = Path("/storage/.config/ppsspp/PSP/SYSTEM/ppsspp.ini")
    ini.parent.mkdir(parents=True)
    ini.write_text("[General]\nFirstRun = False\n[Graphics]\nGraphicsBackend = 0 (OPENGL)\nVSync = False\nFrameSkip = 3\n")
    env = dict(os.environ, HOME="/storage", SDL_VIDEODRIVER="offscreen", SDL_AUDIODRIVER="dummy", LIBGL_ALWAYS_SOFTWARE="1",
               LP_NUM_THREADS="1", LD_PRELOAD=str(tmp / "shim.so"), SHOWN=str(tmp / "shown"))
    with open(tmp / "log", "w") as log:
        p = subprocess.Popen([psp.EXE, "-d", "--pause-menu-exit", psp.GAME], env=env, stdout=log, stderr=log)
        time.sleep(8)
        p.terminate()
        assert p.wait(30) == 0, (tmp / "log").read_text(errors="replace")[-3000:]
    shown = [line.split() for line in (tmp / "shown").read_text().splitlines()]
    end = float(shown[-1][0])
    plain = [float(t) for t, color in shown if color == "80c090"]
    psp.check("the plain picture is shown 15 times a second", 14 < len(plain[5:35]) / (plain[35] - plain[5]) < 16)
    late = [color for t, color in shown if end - 2.5 < float(t) < end - .5]
    psp.check("with the dialog up only one picture is shown", len(late) > 20 and len(set(late)) == 1 and late[0] != "80c090")
