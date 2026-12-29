#!/usr/bin/env python3
"""FBNeo starts faster and leaves the same game behind: two builds compared here.

    python3 tools/cloud/check-fbneo-start.py TREE OLD.so NEW.so [SET...] [--games N] [--split] [--strict]

TREE is FBNeo's source, for its list of sets. OLD and NEW are the core built for this
computer without and with tools/system/fbneo-start.patch. No game is needed: each set is
made of random data with four bytes at the end that give the checksum the core expects.

Compared: every block of memory of 64 KB or more after the start, the pictures and sound
of 60 frames, and how the program ends. Blocks that differ between two starts of the old
core (addresses, the clock) don't count. --split leaves the parent's files in its own set.
Some drivers refuse random data or hang. Report those separately. At least one set must
finish on all three runs. With --strict, every set must finish and agree.
"""
import argparse
import os
import random
import re
import subprocess
import sys
import tempfile
import zipfile
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HOST = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <malloc.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "libretro.h"
enum { BLOCKS = 1 << 16, LARGE = 64 << 10 };
static struct { void *at; size_t size; } block[BLOCKS];
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static void *(*real_malloc)(size_t), *(*real_calloc)(size_t, size_t), *(*real_realloc)(void *, size_t);
static void (*real_free)(void *);
static char early[1 << 16]; static size_t early_used;
static void find(void) { real_malloc = dlsym(RTLD_NEXT, "malloc"); real_realloc = dlsym(RTLD_NEXT, "realloc");
    real_free = dlsym(RTLD_NEXT, "free"); real_calloc = dlsym(RTLD_NEXT, "calloc"); }
static void *note(void *p, size_t n) { if (p && n >= LARGE) { pthread_mutex_lock(&lock); for (int i = 0; i < BLOCKS; i++)
    if (!block[i].at) { block[i].at = p; block[i].size = n; break; } pthread_mutex_unlock(&lock); } return p; }
static void drop(void *p) { if (p && malloc_usable_size(p) >= LARGE) { pthread_mutex_lock(&lock); for (int i = 0; i < BLOCKS; i++)
    if (block[i].at == p) { block[i].at = 0; break; } pthread_mutex_unlock(&lock); } }
void *malloc(size_t n) { if (!real_malloc) find(); return note(real_malloc(n), n); }
void *calloc(size_t a, size_t b) { if (!real_calloc) { void *p = early + early_used; early_used += (a * b + 15) & ~15ul; return p; }
    return note(real_calloc(a, b), a * b); }
void *realloc(void *o, size_t n) { if (!real_realloc) find(); drop(o); return note(real_realloc(o, n), n); }
void free(void *p) { if ((char *)p >= early && (char *)p < early + sizeof(early)) return; drop(p); real_free(p); }
static unsigned long sum(unsigned long h, const unsigned char *p, size_t n) { for (; n >= 8; n -= 8, p += 8) { unsigned long w; memcpy(&w, p, 8);
    h = (h ^ w) * 1099511628211ul; h ^= h >> 29; } while (n--) h = (h ^ *p++) * 1099511628211ul; return h; }
static struct retro_core_option_v2_definition *options; static unsigned long seen = 5381; static int bytes = 2; static char folder[4096];
static void quiet(enum retro_log_level l, const char *s, ...) { if (getenv("LOG")) { va_list a; va_start(a, s); vfprintf(stderr, s, a); va_end(a); } }
static bool environment(unsigned c, void *d) {
    switch (c) {
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE: ((struct retro_log_callback *)d)->log = quiet; return true;
    case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION: *(unsigned *)d = 2; return true;
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2: options = ((struct retro_core_options_v2 *)d)->definitions; return true;
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2_INTL: options = ((struct retro_core_options_v2_intl *)d)->us->definitions; return true;
    case RETRO_ENVIRONMENT_GET_VARIABLE: { struct retro_variable *v = d; v->value = NULL;
        for (int i = 0; options && options[i].key; i++) if (!strcmp(options[i].key, v->key)) v->value = options[i].default_value;
        return v->value != NULL; }
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY: case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY: *(const char **)d = folder; return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: bytes = *(int *)d == RETRO_PIXEL_FORMAT_XRGB8888 ? 4 : 2; return true;
    }
    return false;
}
static unsigned pictures; static size_t samples;
static void video(const void *p, unsigned w, unsigned h, size_t n) {
    if (p && w && h) pictures++;
    for (unsigned y = 0; p && y < h; y++) seen = sum(seen, (unsigned char *)p + y * n, w * bytes);
}
static size_t sound(const int16_t *p, size_t n) { samples += n; seen = sum(seen, (unsigned char *)p, n * 4); return n; }
static void one(int16_t a, int16_t b) { int16_t pair[] = {a, b}; sound(pair, 1); }
static void poll(void) {} static int16_t input(unsigned a, unsigned b, unsigned c, unsigned d) { return 0; }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
int main(int count, char **word) { /* CORE SET FOLDER */
    setvbuf(stdout, 0, _IOLBF, 0); snprintf(folder, sizeof(folder), "%s", word[3]);
    double start = now(); void *core = dlopen(word[1], RTLD_NOW); if (!core) return puts(dlerror()), 1;
#define CORE(name) ((__typeof__(name) *)dlsym(core, #name))
    CORE(retro_set_environment)(environment); CORE(retro_set_video_refresh)(video); CORE(retro_set_audio_sample)(one);
    CORE(retro_set_audio_sample_batch)(sound); CORE(retro_set_input_poll)(poll); CORE(retro_set_input_state)(input);
    CORE(retro_init)(); struct retro_game_info game = { .path = word[2] };
    if (!CORE(retro_load_game)(&game)) return puts("refused"), 1;
    printf("start %.1f ms\n", now() - start);
    for (int i = 0; i < BLOCKS; i++) if (block[i].at) printf("block %zu %016lx\n", block[i].size, sum(1, block[i].at, block[i].size));
    for (int i = 0; i < 60; i++) CORE(retro_run)();
    if (pictures && samples) printf("seen %016lx %u %zu\n", seen, pictures, samples);
    CORE(retro_unload_game)(); CORE(retro_deinit)(); return 0;
}
"""

TABLE = []
for value in range(256):
    for _ in range(8):
        value = value >> 1 ^ (0xEDB88320 if value & 1 else 0)
    TABLE.append(value)
TOP = {value >> 24: at for at, value in enumerate(TABLE)}


def with_sum(data, wanted):
    """data with its last four bytes changed so that its CRC-32 is wanted."""
    data, state = data[:-4], wanted ^ 0xFFFFFFFF
    for _ in range(4):
        at = TOP[state >> 24]
        state = ((state ^ TABLE[at]) << 8 | at) & 0xFFFFFFFF
    data += (state ^ zlib.crc32(data) ^ 0xFFFFFFFF).to_bytes(4, "little")
    assert zlib.crc32(data) == wanted
    return data


def read_sets(tree):
    text = (tree / "dats/FinalBurn Neo (ClrMame Pro XML, Arcade only).dat").read_text("utf-8", "replace")
    pairs = re.compile(r'(\w+)="([^"]*)"')
    return {(head := dict(pairs.findall(game[1])))["name"]:
            (head, [dict(pairs.findall(rom)) for rom in re.findall(r"<rom ([^>]*)/>", game[2])])
            for game in re.finditer(r"<game ([^>]*)>(.*?)</game>", text, re.S)}


def compare(first, again, new):
    """Compare a pair of control starts and a start with the changed core."""
    def changed(a, b):
        return set(a - b) | set(b - a)

    moving = {line.split()[1] for line in changed(first[1], again[1])}
    other = {line for line in changed(first[1], new[1]) if line.split()[1] not in moving}
    if other:
        return "DIFFERENT", other
    if first[0] != again[0] or first[2] != again[2]:
        return "unstable", other
    if (first[0], first[2]) != (new[0], new[2]):
        return "DIFFERENT", other
    if any(code or not blocks or len(seen) != 1 for code, blocks, seen, _ in (first, again, new)):
        return "incomplete", other
    return "same", other


def main():
    options = argparse.ArgumentParser()
    options.add_argument("tree", type=Path)
    options.add_argument("old", type=Path)
    options.add_argument("new", type=Path)
    options.add_argument("sets", nargs="*")
    options.add_argument("--games", type=int, default=0, help="more sets of up to 40 MB, chosen at random")
    options.add_argument("--split", action="store_true")
    options.add_argument("--strict", action="store_true", help="require every set to complete all three runs")
    options.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 1) // 2))
    options.add_argument("--seed", type=int, default=1)
    word = options.parse_args()
    if word.jobs < 1:
        options.error("--jobs must be positive")
    random.seed(word.seed)
    sets = read_sets(word.tree)
    small = [name for name, (head, roms) in sets.items() if roms and "isbios" not in head
             and sum(int(rom["size"]) for rom in roms) < 40 << 20]
    names = word.sets + random.sample(small, word.games)
    phrases = [random.randbytes(16) for _ in range(64)]
    pool = b"".join(random.choice(phrases) if random.random() < .55 else random.randbytes(16) for _ in range(1 << 18))

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        (root / "host.c").write_text(HOST)
        subprocess.run(["clang", "-O2", "-w", "-rdynamic", f"-I{word.tree}/src/burner/libretro/libretro-common/include",
                        root / "host.c", "-o", root / "host", "-ldl", "-lpthread"], check=True)

        def make(name, folder, split=False):
            done = set()
            with zipfile.ZipFile(folder / f"{name}.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
                for rom in sets[name][1]:
                    size = int(rom["size"])
                    if "crc" in rom and size >= 8 and rom["name"] not in done and not (split and "merge" in rom):
                        at = random.randrange(len(pool))
                        data = (pool[at:] + pool * (size // len(pool) + 1))[:size]
                        archive.writestr(rom["name"], with_sum(data, int(rom["crc"], 16)))
                        done.add(rom["name"])

        def run(core, name, folder):
            for file in (folder / "fbneo").glob("*"):
                file.unlink()
            command = [root / "host", core.resolve(), folder / f"{name}.zip", folder]
            try:
                end = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20)
                code, out = end.returncode, end.stdout
            except subprocess.TimeoutExpired as late:  # some drivers never come back from random code
                code, out = "never", late.stdout or b""
            lines = out.decode("utf-8", "replace").splitlines()
            return (code, Counter(line for line in lines if line.startswith("block ")),
                    [line for line in lines if line.startswith("seen ")],
                    next((float(line.split()[1]) for line in lines if line.startswith("start")), 0))

        def check(name):
            with tempfile.TemporaryDirectory(dir=root) as own:
                folder = Path(own)
                (folder / "fbneo").mkdir()
                parent = sets[name][0].get("cloneof")
                make("neogeo", folder)
                if word.split and parent:
                    make(parent, folder)
                make(name, folder, word.split and bool(parent))
                first, again, new = run(word.old, name, folder), run(word.old, name, folder), run(word.new, name, folder)
            result, other = compare(first, again, new)
            return name, result, first, again, new, other

        counts = Counter()
        spent = [0.0, 0.0]
        with ThreadPoolExecutor(word.jobs) as pool_of_threads:
            for name, result, first, again, new, other in pool_of_threads.map(check, names):
                counts[result] += 1
                if result != "same":
                    print(f"{result} {name}: exits {first[0]}, {again[0]}, {new[0]}, "
                          f"{len(other)} differing blocks", *sorted(other)[:4])
                    continue
                spent = [spent[0] + first[3], spent[1] + new[3]]
                if word.sets:
                    print(f"same {name}: {first[3]:.0f} -> {new[3]:.0f} ms")
        print(f"{len(names)} sets, {counts['same']} same, {counts['DIFFERENT']} different, "
              f"{counts['incomplete']} incomplete, {counts['unstable']} unstable, "
              f"{spent[0] / 1e3:.1f} -> {spent[1] / 1e3:.1f} s for matching starts")
        if counts["DIFFERENT"] or not counts["same"]:
            return 1
        return int(word.strict and counts["same"] != len(names))


if __name__ == "__main__":
    sys.exit(main())
