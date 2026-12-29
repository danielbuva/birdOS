#!/usr/bin/env python3
"""tools/system/drastic-start.c, the change to a DS game's start, with a made-up program and
library in place of DraStic and SDL."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
recipe = ROOT / "tools/system"
patch = (recipe / "drastic-touch.patch").read_text()
window = patch.index(" SDL_Window* SDL_CreateWindow(")
assert patch[window:].split("\n")[1] == "+    drastic_open();", "the window calls it first"
build = (recipe / "providers.sh").read_text()
library = build[build.index('-o "$dest/lib/libdrastouch.so"'):]
assert "/recipe/drastic-start.c" in library[:library.index("-ldl")], "part of libdrastouch.so"

if not sys.platform.startswith("linux") or not shutil.which("cc"):
    print("SKIP: needs Linux and a C compiler")
    sys.exit(77)

HEADER = """
#include <stdint.h>
typedef uint32_t Uint32;
typedef struct SDL_AudioSpec SDL_AudioSpec;
typedef struct SDL_Window SDL_Window;
int SDL_OpenAudio(SDL_AudioSpec *, SDL_AudioSpec *);
SDL_Window *SDL_CreateWindow(const char *, int, int, int, int, Uint32);
void helper(void);
"""
# In place of SDL. Its constructor runs before the preloaded library's.
SDL = r"""
#include <assert.h>
#include <pthread.h>
#include <SDL2/SDL.h>
static void *external(void *arg) { return arg; }
void helper(void)
{
    pthread_t thread;
    void *result;
    assert(!pthread_create(&thread, NULL, external, helper));
    assert(!pthread_join(thread, &result) && result == helper);
}
__attribute__((constructor)) static void early(void) { helper(); }
int SDL_OpenAudio(SDL_AudioSpec *a, SDL_AudioSpec *b) { helper(); return a == b ? 42 : 0; }
SDL_Window *SDL_CreateWindow(const char *s, int x, int y, int w, int h, Uint32 f)
{ helper(); return x + y + w + h + f ? 0 : (SDL_Window *)s; }
"""
# What libdrastouch.c does around a window.
TOUCH = """
#define _GNU_SOURCE
#include <dlfcn.h>
#include <SDL2/SDL.h>
#include "drastic-start.h"
SDL_Window *SDL_CreateWindow(const char *s, int x, int y, int w, int h, Uint32 f)
{
    drastic_open();
    return ((SDL_Window *(*)(const char *, int, int, int, int, Uint32))dlsym(RTLD_NEXT, "SDL_CreateWindow"))(s, x, y, w, h, f);
}
"""
GAME = r"""
#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include <unistd.h>
#include <SDL2/SDL.h>
static atomic_int ran;
static void *worker(void *arg) { ran++; return arg; }
static void *maker(void *arg)
{
    pthread_t thread;
    void *result;
    assert(!pthread_create(&thread, NULL, worker, arg));
    assert(!pthread_join(thread, &result) && result == arg);
    return arg;
}
int main(int argc, char **argv)
{
    enum { N = 4 };
    pthread_t own[N];
    pthread_attr_t attr;
    void *result;
    assert(argc == 3);
    assert(!pthread_attr_init(&attr) && !pthread_attr_setstacksize(&attr, 1 << 20));
    for (int i = 0; i < N; i++)
        assert(!pthread_create(own + i, i ? NULL : &attr, worker, argv + i));
    helper();
    if (*argv[1] == '1') {
        usleep(30000);
        assert(!ran);
    }
    if (*argv[2] == 'a')
        assert(SDL_OpenAudio(NULL, NULL) == 42);
    if (*argv[2] == 'w')
        assert(SDL_CreateWindow(*argv, 0, 0, 0, 0, 0) == (SDL_Window *)*argv);
    for (int i = 0; i < N; i++)
        assert(!pthread_join(own[i], &result) && result == argv + i);
    /* Nothing is held afterwards. */
    assert(SDL_CreateWindow(*argv, 0, 0, 0, 0, 0) && SDL_OpenAudio(NULL, NULL));
    assert(!pthread_create(own, NULL, maker, argv));
    assert(!pthread_join(*own, &result) && result == argv && ran == N + 1);
    return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    (d / "SDL2").mkdir()
    for name, text in {"SDL2/SDL.h": HEADER, "sdl.c": SDL, "touch.c": TOUCH, "game.c": GAME}.items():
        (d / name).write_text(text)

    def cc(*args):
        subprocess.run(["cc", "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", "-pthread", "-I.",
                        "-I", recipe, *args], cwd=d, check=True)

    cc("-fPIC", "-shared", "sdl.c", "-o", "sdl.so")
    cc("-fPIC", "-shared", "touch.c", recipe / "drastic-start.c", "-ldl", "-o", "touch.so")

    def play(changed, opens):
        env = {k: v for k, v in os.environ.items() if k != "LD_PRELOAD"}
        if changed:
            env["LD_PRELOAD"] = "./touch.so"
        began = time.monotonic()
        subprocess.run(["./game", str(int(changed)), opens], cwd=d, env=env, check=True, timeout=20)
        return time.monotonic() - began

    for kind in (("-fPIE", "-pie"), ("-fno-pie", "-no-pie")):
        cc(*kind, "game.c", "./sdl.so", "-o", "game")
        for opens in ("audio", "window"):
            assert play(False, opens) < 2
            assert play(True, opens) < 2, opens
    assert 3 <= play(True, "nothing") < 10, "three seconds at most"
print("ok - the change to a DS game's start: both ways on, never longer than three seconds")
