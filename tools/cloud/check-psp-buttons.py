#!/usr/bin/env python3
"""Menu held with R1, L1 and R2 in a PSP game: save, load, fast forward, as in every other game.

    unshare -m python3 tools/cloud/check-psp-buttons.py BUILD/PPSSPPSDL

BUILD and the game as for check-psp-resume.py. The handheld's buttons are a
pipe that a small library passes off as their device, so SDL and PPSSPP read
them as they do there.
"""
import importlib.util
import mmap
import os
import struct
import subprocess
import tempfile
import time
from pathlib import Path

spec = importlib.util.spec_from_file_location("resume", Path(__file__).with_name("check-psp-resume.py"))
psp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(psp)

L1, R1, L2, R2, START, MENU, L3, DOWN = 310, 311, 312, 313, 315, 316, 317, 545
KEYS = [304, 305, 307, 308, 310, 311, 312, 313, 314, 315, 316, 317, 318, 544, 545, 546, 547]
FACTORY = """[ControlMapping]
Up = 10-19
Start = 10-197
L = 10-193
R = 10-192
Fast-forward = 1-61
Pause = 10-106
Save State = 10-4010
Load State = 10-4008
"""
MAPPING = ("190000004b480000df14000000010000,H700 Gamepad,platform:Linux,a:b1,b:b0,x:b3,y:b2,back:b8,start:b9,guide:b10,"
           "leftshoulder:b4,rightshoulder:b5,lefttrigger:b6,righttrigger:b7,leftstick:b11,rightstick:b12,dpup:b13,"
           "dpdown:b14,dpleft:b15,dpright:b16,")
PAD = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <linux/input.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
/* With no display to wait for, Mesa would queue up every picture of a fast game. */
static unsigned (*swap)(void *, void *);
static void (*finish)(void);
static unsigned shown(void *display, void *surface) {
    if (finish) finish();
    return swap(display, surface);
}
void *dlsym(void *library, const char *name) {
    static void *(*real)(void *, const char *);
    if (!real) real = dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.2.5");
    void *p = real(library, name);
    if (p && !strcmp(name, "eglGetProcAddress")) finish = ((void *(*)(const char *))p)("glFinish");
    if (!p || strcmp(name, "eglSwapBuffers")) return p;
    swap = p;
    return shown;
}
static const short keys[] = { KEYS };
static int pad = -1;
static int real_open(const char *path, int flags, int mode) {
    static int (*next)(const char *, int, ...);
    if (!next) next = dlsym(RTLD_NEXT, "open");
    if (strcmp(path, "/dev/input/event0")) return next(path, flags, mode);
    return pad = next(getenv("PAD"), O_RDWR | O_NONBLOCK | O_CLOEXEC);
}
int open(const char *path, int flags, ...) {
    va_list a; va_start(a, flags); int mode = va_arg(a, int); va_end(a);
    return real_open(path, flags, mode);
}
int open64(const char *path, int flags, ...) {
    va_list a; va_start(a, flags); int mode = va_arg(a, int); va_end(a);
    return real_open(path, flags, mode);
}
int ioctl(int fd, unsigned long what, ...) {
    static int (*next)(int, unsigned long, ...);
    va_list a; va_start(a, what); void *p = va_arg(a, void *); va_end(a);
    if (!next) next = dlsym(RTLD_NEXT, "ioctl");
    if (fd < 0 || fd != pad || _IOC_TYPE(what) != 'E') return next(fd, what, p);
    size_t size = _IOC_SIZE(what);
    memset(p, 0, size);
    if (what == EVIOCGID) *(struct input_id *)p = (struct input_id){ 0x19, 0x484b, 0x14df, 0x100 };
    else if (_IOC_NR(what) == _IOC_NR(EVIOCGNAME(0))) strncpy(p, "H700 Gamepad", size - 1);
    else if (_IOC_NR(what) == 0x20) *(unsigned char *)p = 1 << EV_SYN | 1 << EV_KEY | 1 << EV_ABS;
    else if (_IOC_NR(what) == 0x20 + EV_ABS) *(unsigned char *)p = 1 << ABS_X | 1 << ABS_Y;
    else if (_IOC_NR(what) == 0x40 + ABS_X || _IOC_NR(what) == 0x40 + ABS_Y)
        *(struct input_absinfo *)p = (struct input_absinfo){ .minimum = -1800, .maximum = 1800 };
    else if (_IOC_NR(what) == 0x20 + EV_KEY)
        for (size_t i = 0; i < sizeof(keys) / sizeof(*keys); i++) ((unsigned char *)p)[keys[i] / 8] |= 1 << keys[i] % 8;
    return size;
}
"""
PAGE = psp.RUN / "menu-pick"
INI = Path("/storage/.config/ppsspp/PSP/SYSTEM/controls.ini")
check = psp.check


class Game:
    """One game with its buttons, and the page the in-game menu shares with it."""
    number = 0

    def __init__(self):
        Game.number += 1
        PAGE.unlink(missing_ok=True)
        env = dict(os.environ, HOME="/storage", SDL_VIDEODRIVER="offscreen", SDL_AUDIODRIVER="dummy", LIBGL_ALWAYS_SOFTWARE="1",
                   LP_NUM_THREADS="1", INVOCATION_ID=f"{0xb0 + Game.number:032x}", BIRD_SAVE_WRITER="1",
                   LD_PRELOAD=str(TMP / "pad.so"), PAD=str(TMP / "pad"), SDL_GAMECONTROLLERCONFIG=MAPPING)
        self.log = open(TMP / "log", "w")
        self.program = subprocess.Popen([psp.EXE, "-d", "--pause-menu-exit", psp.GAME], env=env, stdout=self.log, stderr=self.log)
        for _ in range(100):
            time.sleep(.1)
            if PAGE.exists() and PAGE.stat().st_size and self.page()[2]:
                break
        else:
            raise SystemExit((TMP / "log").read_text(errors="replace")[-3000:])
        self.pad = os.open(TMP / "pad", os.O_RDWR | os.O_NONBLOCK)
        time.sleep(1)

    def page(self):
        """count, id, ready, slot, state files, fast"""
        return struct.unpack_from("<I28sIi1024si", PAGE.read_bytes())

    def fast(self):
        return self.page()[5]

    def pick(self, word):
        with open(PAGE, "r+b") as f, mmap.mmap(f.fileno(), 4096) as page:
            page[4:32] = word.encode().ljust(28, b"\0")
            page[0:4] = struct.pack("<I", struct.unpack("<I", page[0:4])[0] + 1)
        time.sleep(.3)

    def press(self, *keys, up=None):
        """Down one after the other, up in the order asked for, last first by itself."""
        for key, value in [(k, 1) for k in keys] + [(k, 0) for k in up or keys[::-1]]:
            os.write(self.pad, struct.pack("<qqHHi", 0, 0, 1, key, value) + bytes(24))
            time.sleep(.06)
        time.sleep(.5)

    def holding(self, first, *then):
        """first is down, then Menu, then something else moves: a button, or the stick."""
        def event(kind, key, value):
            os.write(self.pad, struct.pack("<qqHHi", 0, 0, kind, key, value) + bytes(24))
            time.sleep(.06)
        event(1, first, 1)
        event(1, MENU, 1)
        for key in then:
            event(1, key, 1)
            event(1, key, 0)
        for value in (900, 1800, 900, 0):
            event(3, 0, value)
        event(1, MENU, 0)
        event(1, first, 0)
        time.sleep(.5)

    def state(self, slot=0):
        path = Path(self.page()[4].split(b"\0")[0].decode() % slot)
        return path.stat().st_mtime_ns if path.exists() else 0

    def end(self):
        """How many of its pictures the game had counted."""
        self.program.terminate()
        assert self.program.wait(30) == 0
        os.close(self.pad)
        claim = psp.RUN / f"unsaved-{0xb0 + Game.number:032x}"
        n = psp.count(claim)
        subprocess.run([psp.EXE, "--bird-write-save", claim.name[8:]], check=True, timeout=60)
        for left in psp.CARD.iterdir():
            left.unlink()
        return n


def main():
    INI.write_text(FACTORY)
    game = Game()
    check("a game starts at normal speed", game.fast() == 1)
    game.press(R2)
    game.press(L2)
    check("R2 and L2 alone do nothing", game.fast() == 1 and not game.state())
    game.press(MENU, R2)
    check("Menu + R2: fast forward, from the first press on", game.fast() == 2)
    game.press(MENU, R2, up=(MENU, R2))
    check("and back, with Menu let go first, and nothing is saved", game.fast() == 1 and not game.state())
    game.press(R2, MENU)
    check("R2 before Menu does nothing", game.fast() == 1 and not game.state())
    game.pick("fast")
    on = game.fast()
    game.pick("fast")
    check("the in-game menu's row does the same", (on, game.fast()) == (2, 1))
    game.press(MENU, R1)
    saved = game.state()
    check("Menu + R1 saves", saved)
    game.press(MENU, L1)
    check("Menu + L1 saves nothing", game.state() == saved)
    for key in (R1, R2):
        game.holding(key, DOWN)
        game.holding(key)
    check("R1 or R2 held before Menu: nothing is saved, nothing is fast", game.state() == saved and game.fast() == 1)
    game.press(MENU)
    check("Menu alone still opens nothing", game.program.poll() is None and game.fast() == 1)
    game.end()

    # The counter in the game's memory: 60 a second, more with fast forward, back with a state.
    game = Game()
    time.sleep(6)
    plain = game.end()
    game = Game()
    game.press(MENU, R2)
    time.sleep(6 - .62)
    fast = game.end()
    check(f"fast forward is fast ({plain} pictures, then {fast})", fast > 1.5 * plain)
    game = Game()
    game.press(MENU, R1)
    time.sleep(6)
    game.press(MENU, L1)
    back = game.end()
    check(f"Menu + L1 loads ({back} pictures)", back < plain * .6)

    game = Game()
    game.press(MENU, R1)
    time.sleep(6)
    game.holding(L1, DOWN)
    game.holding(L1)
    on = game.end()
    check(f"L1 held before Menu loads nothing ({on} pictures)", on > plain)

    INI.write_text(FACTORY.replace("Fast-forward = 1-61", "Fast-forward = 10-106"))
    game = Game()
    game.press(R2)
    check("somebody's own buttons stay: R2 saves", game.state())
    game.press(L3)
    check("and L3 is fast forward", game.fast() == 2)
    game.end()


if __name__ == "__main__":
    subprocess.run("mount --make-rprivate / && mkdir -p /storage /run/bird /dev/input && mount -t tmpfs t /storage && "
                   "mount -t tmpfs t /run/bird && mount -t tmpfs t /dev/input && mknod /dev/input/event0 c 13 64", shell=True, check=True)
    with tempfile.TemporaryDirectory() as directory:
        TMP = psp.TMP = Path(directory)
        (TMP / "pad.c").write_text(PAD.replace("KEYS", ", ".join(map(str, KEYS))))
        subprocess.run(["cc", "-shared", "-fPIC", "-O1", "-Wall", "-o", TMP / "pad.so", TMP / "pad.c", "-ldl"], check=True)
        os.mkfifo(TMP / "pad")
        psp.SAVED.parent.mkdir(parents=True)
        psp.CARD.mkdir(parents=True)
        psp.GAME.write_bytes(psp.disc(psp.elf))
        INI.parent.mkdir(parents=True)
        INI.with_name("ppsspp.ini").write_text("[General]\nFirstRun = False\n[Graphics]\nGraphicsBackend = 0 (OPENGL)\nVSync = False\n")
        main()
