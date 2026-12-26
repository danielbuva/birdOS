#!/usr/bin/env python3
"""A game starts while its file still comes in: bird-arrive.h and mGBA, on this computer.

    python3 tools/cloud/check-arrive.py [NEW_MGBA.so OLD_MGBA.so]

First the reader alone, under the thread and address checkers, with files that come
in slowly: every byte the game sees has to be the file's. With two builds of mGBA,
one with tools/system/mgba-arrive.patch and one without, a cartridge of our own then
reads far parts of itself. The whole emulated machine has to come out the same.
"""
import os
import random
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SYSTEM = Path(__file__).resolve().parents[1] / "system"
SLOW = r"""
#define _GNU_SOURCE
#include <stdbool.h>
#include <stdio.h>
#include <unistd.h>
static unsigned slow;
static ssize_t slow_pread(int fd, void *to, size_t size, off_t at) { usleep(slow * (size >> 10)); return pread(fd, to, size, at); }
#define pread slow_pread
#include "bird-arrive.h"
#undef pread
"""
READER = SLOW + r"""
#include <assert.h>
static uint8_t *want, *data;
static int64_t size;
static void *look(void *seed)
{
    unsigned s = (uintptr_t)seed;
    for (int i = 0; i < 200; i++)
    {
        size_t at = (((size_t)rand_r(&s) << 15) ^ rand_r(&s)) % size, length = rand_r(&s) % 3 ? 1 : rand_r(&s) % 200000;
        if (at + length > (size_t)size) length = size - at;
        if (memcmp(data + at, want + at, length)) abort();
    }
    return NULL;
}
/* PATH EXPECTED ok|usual|bad|leave|crash MICROSECONDS_PER_KILOBYTE */
int main(int count, char **word)
{
    pthread_t t[3];
    uint32_t crc;
    FILE *f = fopen(word[2], "rb");
    (void)count;
    slow = atoi(word[4]);
    want = malloc(64 << 20);
    int64_t real = fread(want, 1, 64 << 20, f);
    fclose(f);
    data = bird_arrive(word[1], strchr(word[1], '#') != NULL, &size, &crc);
    if (!strcmp(word[3], "usual")) return free(want), data != NULL;
    if (!data) return puts("not taken"), 1;
    assert(size == real && (!strchr(word[1], '#') || crc == crc32(0, want, size)));
    if (!strcmp(word[3], "crash")) { *(volatile int *)8 = 1; return 0; }
    if (!strcmp(word[3], "bad")) return data[size - 1] + 100;
    assert(!bird_arrive_free(want));
    if (strcmp(word[3], "leave"))
    {
        for (uintptr_t i = 0; i < 3; i++) pthread_create(t + i, NULL, look, (void *)(i + 1));
        for (int i = 0; i < 3; i++) pthread_join(t[i], NULL);
        assert(!memcmp(data, want, size));
        data[0] ^= 1;   /* a core may write */
        /* A .gba has the whole cartridge space behind it, for arqGBA. */
        char *meta = bird_arrive_meta(data);
        assert(strstr(meta, " whole") && !data[BIRD_ARRIVE_GBA - 1] && !data[(size + 0x3fff) & ~0x3fff]);
        data[BIRD_ARRIVE_GBA - 1] = 1;
        free(meta);
    }
    assert(bird_arrive_free(data) && !bird_arrival.base);
    return free(want), 0;
}
"""
GAME = SLOW + r"""
#include <assert.h>
#include <dlfcn.h>
#include <stdarg.h>
#include <time.h>
#include "platform/libretro/libretro.h"
static struct retro_game_info_ext ext;
static bool lent, asked;
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void quiet(enum retro_log_level l, const char *f, ...) { (void)l; (void)f; }
static bool env(unsigned c, void *d)
{
    static const struct retro_game_info_ext *p = &ext;
    if (c == RETRO_ENVIRONMENT_SET_PIXEL_FORMAT) return true;
    if (c == RETRO_ENVIRONMENT_GET_LOG_INTERFACE) return ((struct retro_log_callback *)d)->log = quiet, true;
    if (c == RETRO_ENVIRONMENT_SET_CONTENT_INFO_OVERRIDE)
        for (const struct retro_system_content_info_override *o = d; o->extensions; o++) asked |= !strcmp(o->extensions, "gba") && o->persistent_data;
    if (c == RETRO_ENVIRONMENT_GET_GAME_INFO_EXT) return *(const struct retro_game_info_ext **)d = p, lent;
    return false;
}
static void video(const void *d, unsigned w, unsigned h, size_t p) { (void)d; (void)w; (void)h; (void)p; }
static size_t sound(const int16_t *d, size_t n) { (void)d; return n; }
static void poll_(void) { }
static int16_t input(unsigned a, unsigned b, unsigned c, unsigned d) { (void)a; (void)b; (void)c; (void)d; return 0; }
/* CORE PATH arrive|copy FRAMES STATE MICROSECONDS_PER_KILOBYTE */
int main(int count, char **word)
{
    void *so = dlopen(word[1], RTLD_NOW);
    uint32_t crc;
    int64_t size;
    (void)count;
    if (!so) return puts(dlerror()), 1;
#define S(name) __typeof__(name) *_##name = dlsym(so, #name)
    S(retro_set_environment); S(retro_set_video_refresh); S(retro_set_audio_sample_batch); S(retro_set_input_poll); S(retro_set_input_state); S(retro_init);
    S(retro_load_game); S(retro_run); S(retro_unload_game); S(retro_deinit); S(retro_serialize_size); S(retro_serialize); S(retro_unserialize);
    _retro_set_environment(env); _retro_set_video_refresh(video); _retro_set_audio_sample_batch(sound); _retro_set_input_poll(poll_); _retro_set_input_state(input);
    _retro_init();
    slow = atoi(word[6]);
    double start = now();
    uint8_t *data = bird_arrive(word[2], strchr(word[2], '#') != NULL, &size, &crc);
    assert(data);
    lent = !strcmp(word[3], "arrive");
    assert(!lent || asked);
    if (!lent) for (int64_t i = 0; i < size; i += 4096) *(volatile uint8_t *)(data + i);
    ext = (struct retro_game_info_ext){ .data = data, .size = size, .persistent_data = lent };
    struct retro_game_info game = { .path = word[2], .data = data, .size = size, .meta = bird_arrive_meta(data) };
    assert(_retro_load_game(&game));
    double loaded = now();
    size_t length = _retro_serialize_size();
    void *state = calloc(1, length);
    int frames = atoi(word[4]);
    _retro_run();
    double first = now();
    if (frames < 0) { FILE *f = fopen(word[5], "rb"); assert(f && fread(state, 1, length, f) == length); fclose(f); assert(_retro_unserialize(state, length)); return 0; }
    for (int i = 1; i < frames; i++) _retro_run();
    assert(_retro_serialize(state, length));
    FILE *f = fopen(word[5], "wb"); fwrite(state, 1, length, f); fclose(f); free(state);
    _retro_unload_game(); _retro_deinit();
    assert(bird_arrive_free(data));
    printf("%.1f %.1f\n", loaded - start, first - start);
    return 0;
}
"""
# Copies 4 KB from each of 32 far places into memory over and over, by DMA and by hand.
CODE = r"""
 .arm
 mov r0, #0x04000000
 ldr r1, =0x0403
 strh r1, [r0]
 mov r7, #0
again:
 mov r4, #0
 mov r2, #0x02000000
next:
 add r1, r4, r7
 and r1, r1, #31
 mov r3, #0x08000000
 ldr r5, =STEP
 mla r3, r1, r5, r3
 str r3, [r0, #0xd4]
 str r2, [r0, #0xd8]
 ldr r6, =0x84000400
 str r6, [r0, #0xdc]
 ldr r6, [r3, #0x20]
 str r6, [r2]
 add r2, r2, #0x1000
 add r4, r4, #1
 cmp r4, #32
 bne next
 add r7, r7, #1
 CLOCK
 b again
 .pool
"""
# the clock's three registers lie in the cartridge, where the game also reads
CLOCK = """
 ldr r3, =0x080000c4
 mov r6, #1
 strh r6, [r3, #4]
 mov r6, #7
 strh r6, [r3, #2]
 and r6, r7, #7
 strh r6, [r3]
 ldr r6, [r3]
 ldr r2, =0x0203f000
 str r6, [r2]
"""


def forge(data, at, want):
    """Sets four bytes so that the whole has this CRC-32."""
    data[at:at + 4] = bytes(4)
    base = zlib.crc32(data)
    rows = []
    for bit in range(32):
        data[at:at + 4] = struct.pack("<I", 1 << bit)
        rows.append([zlib.crc32(data) ^ base, 1 << bit])
    left, answer = base ^ want, 0
    for bit in range(32):
        row = next(r for r in rows if r[0] >> bit & 1)
        rows.remove(row)
        rows = [[a ^ row[0], b ^ row[1]] if a >> bit & 1 else [a, b] for a, b in rows]
        if left >> bit & 1:
            left, answer = left ^ row[0], answer ^ row[1]
    data[at:at + 4] = struct.pack("<I", answer)
    assert zlib.crc32(data) == want


def cartridge(d, size, title=b"BIRD ARRIVES", code=b"BRDE", step=0x7A040, clock=False):
    (d / "code.s").write_text(CODE.replace("STEP", hex(step)).replace("CLOCK", CLOCK if clock else ""))
    subprocess.run(["clang", "--target=armv4t-none-eabi", "-c", d / "code.s", "-o", d / "code.o"], check=True)
    subprocess.run(["llvm-objcopy", "-O", "binary", "-j", ".text", d / "code.o", d / "code"], check=True)
    text = (d / "code").read_bytes()
    assert len(text) > 90
    rom = bytearray(random.Random(size).randbytes(size))
    rom[:0x200] = bytes(0x200)
    rom[:4] = struct.pack("<I", 0xEA00007E)
    rom[0xA0:0xAC], rom[0xAC:0xB0], rom[0xB0:0xB2], rom[0xB2] = title.ljust(12, b"\0"), code, b"BD", 0x96
    rom[0xBD] = -(sum(rom[0xA0:0xBD]) + 0x19) & 0xFF
    rom[0x200:0x200 + len(text)] = text
    return rom


def call(program, *words, code=0):
    r = subprocess.run([program, *map(str, words)], capture_output=True, text=True)
    if r.returncode != code or (code == 0 and r.stderr):
        sys.exit(f"{words}: {r.returncode}: {r.stdout}{r.stderr[-3000:]}")
    return r


def reader(check):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "a.c").write_text(READER)
        subprocess.run(["clang", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter", "-Wno-unused-function", check, "-I", SYSTEM, d / "a.c", "-lz", "-lpthread", "-o", d / "a"], check=True)
        for size, slow in (131073, 5), (1 << 20, 100), ((3 << 20) + 77, 20):
            r = random.Random(size)
            body = b"".join(r.choice((bytes(4096), r.randbytes(4096))) for _ in range(size // 4096 + 1))[:size]
            (d / "g.gba").write_bytes(body)
            with zipfile.ZipFile(d / "g.zip", "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("readme.txt", "x" * 5000)
                z.writestr("a game.gba", body)
                z.comment = b"a comment"
            for path in d / "g.gba", f"{d}/g.zip#a game.gba":
                call(d / "a", path, d / "g.gba", "ok", slow)
                call(d / "a", path, d / "g.gba", "leave", slow)
        with zipfile.ZipFile(d / "s.zip", "w") as z:
            z.writestr("g.gba", body)
        (d / "small").write_bytes(body[:131072])
        for path in f"{d}/s.zip#g.gba", f"{d}/g.zip#other.gba", f"{d}/g.gba#a game.gba", d / "small", d / "none", d:
            call(d / "a", path, d / "g.gba", "usual", 0)
        if "address" not in check:   # it has its own handler, which this one hands over to
            call(d / "a", d / "g.gba", d / "g.gba", "crash", 0, code=-11 if not check.endswith("thread") else 66)
        spoiled = bytearray((d / "g.zip").read_bytes())
        spoiled[len(spoiled) // 2] ^= 1
        (d / "b.zip").write_bytes(spoiled)
        r = call(d / "a", f"{d}/b.zip#a game.gba", d / "g.gba", "bad", 0, code=1)
        assert "could not be read" in r.stderr
        print("the reader is right under", check)


def game(new, old):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "g.c").write_text(GAME)
        subprocess.run(["clang", "-O1", "-g", "-w", "-I", SYSTEM, "-I", Path(new).resolve().parents[1] / "src", d / "g.c", "-lz", "-lpthread", "-ldl", "-o", d / "g"], check=True)
        # 42 us a KB is the card's 23.8 MB/s
        # a sum of 1 is a hack's; the other is the real game's, so that both get their clock
        for size, title, code, step, crc in (16 << 20, b"READS ALL", b"BRDE", 0x7A040, 0), (16 << 20, b"READS 1 MB", b"BRDE", 0x8000, 0), (16 << 20, b"POKEMON RUBY", b"AXVE", 0x8000, 0xF0815EE7), (16 << 20, b"POKEMON HACK", b"AXVE", 0x8000, 1), ((12 << 20) + 512, b"TRIMMED", b"BRDE", 0x8000, 0), (1 << 20, b"SMALL", b"BRDE", 0x7A040, 0):
            rom = cartridge(d, size, title, code, step, crc != 0)
            if crc:
                forge(rom, 0x800000, crc)
            (d / "a.gba").write_bytes(rom)
            with zipfile.ZipFile(d / "a.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
                z.write(d / "a.gba", "a.gba")
            for frames in 1, 90:
                was = call(d / "g", old, d / "a.gba", "copy", frames, d / "old", 42).stdout.split()
                now = []
                for path in d / "a.gba", f"{d}/a.zip#a.gba":
                    now += call(d / "g", new, path, "arrive", frames, d / "new", 42).stdout.split()
                    if (d / "old").read_bytes() != (d / "new").read_bytes():
                        sys.exit(f"{title}: another machine after {frames} pictures")
                call(d / "g", new, d / "a.gba", "copy", frames, d / "new", 0)
                assert (d / "old").read_bytes() == (d / "new").read_bytes()
            state = (d / "old").read_bytes()
            # it may be between two rounds, and the clock changes the first part
            if crc:
                assert state[EWRAM + 0x3F000:EWRAM + 0x3F004] == struct.pack("<HH", state[EWRAM + 0x3F000], 7), "no clock"
            assert sum(bytes(rom[i * step + 4:i * step + 4096]) in state for i in range(32)) >= 30, "the cartridge did not run"
            call(d / "g", new, d / "a.gba", "arrive", -1, d / "old", 42)
            print(f"{title.decode()}, {size >> 10} KB: the same machine; loaded after {was[0]} ms, now {now[0]}, from a zip {now[2]}; first picture after {was[1]} ms, now {now[1]}, from a zip {now[3]}")
        # the one cartridge that only its sum tells apart: it starts again as what it is
        rom = cartridge(d, 16 << 20)
        forge(rom, 0x800000, 0x793A328F)
        (d / "a.gba").write_bytes(rom)
        call(d / "g", old, d / "a.gba", "copy", 600, d / "old", 0)
        call(d / "g", new, d / "a.gba", "arrive", 600, d / "new", 42)
        call(d / "g", new, d / "a.gba", "arrive", -1, d / "old", 42)
        a, b = (d / "old").read_bytes(), (d / "new").read_bytes()
        flags = lambda s: struct.unpack_from("<H", s, UNL)[0] & 0x1F
        assert flags(a) == flags(b) != 0, (flags(a), flags(b))
        print("the cartridge known by its sum is found late, also from a saved position")


UNL = 0x2C2
EWRAM = 0x21000


def main():
    with ThreadPoolExecutor() as pool:
        jobs = [pool.submit(reader, "-fsanitize=" + c) for c in ("thread", "address,undefined")]
        if len(sys.argv) > 2:
            jobs.append(pool.submit(game, *map(os.path.abspath, sys.argv[1:3])))
        for job in jobs:
            job.result()


if __name__ == "__main__":
    main()
