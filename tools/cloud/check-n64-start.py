#!/usr/bin/env python3
"""N64 games start while they are still read: the reader itself, on this computer.

    python3 tools/cloud/check-n64-start.py TREE

TREE is the source that tools/system/cores.sh prepares for mupen64plus_next.
Builds its rom.c with the thread and the address checker and feeds it cartridges
of our own in every form: what the game sees has to be the file, byte for byte.
It then asks for every game in the core's table: the short way must give the
settings that the sum of the whole file gives.
"""
import os
import random
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DRIVER = r"""
#include "main/rom.c"
#include <assert.h>
static uint32_t memory[CART_ROM_MAX_SIZE / 4];
void* g_mem_base;
int g_RomWordsLittleEndian;
m64p_media_loader g_media_loader;
char* retro_dd_path_img;
uint32_t* mem_base_u32(void* base, uint32_t address) { (void)base; return memory + (address - MM_CART_ROM) / 4; }
void DebugMessage(int level, const char* message, ...) { (void)level; (void)message; }

static uint32_t* whole(const char* path, size_t* size)
{
    FILE* f = fopen(path, "rb"); uint32_t* data = calloc(1, CART_ROM_MAX_SIZE);
    *size = fread(data, 1, CART_ROM_MAX_SIZE, f); fclose(f); return data;
}

int main(int count, char** word)
{
    if (!strcmp(word[1], "table"))
    {
        _romdatabase full; romdatabase_search* s; int same = 0, sums = 0, none = 0;
        romdatabase_open(inifile); full = g_romdatabase; memset(&g_romdatabase, 0, sizeof(full));
        for (s = full.list; s != NULL; s = s->next_entry)
        {
            romdatabase_entry* e;
            if (!s->entry.crc1 && !s->entry.crc2) { ++none; continue; }
            e = romdatabase_settled(s->entry.crc1, s->entry.crc2);
            if (e == NULL) ++sums;
            else { ++same; if (!same_settings(e, &s->entry)) return printf("other settings: %s\n", s->entry.goodname), 1; }
        }
        return printf("%d games settled by their number, %d by a sum, %d have no number\n", same, sums, none), 0;
    }
    /* PATH EXPECTED streamed|whole|broken [SEED] */
    size_t size, real, i; uint32_t* want = whole(word[2], &real); uint8_t* view = (uint8_t*)memory;
    unsigned char* head = rom_stream_open(word[1], &size); md5_state_t m; md5_byte_t a[16], b[16];
    if (!strcmp(word[3], "whole")) return free(want), head != NULL;
    if (head == NULL) return puts("not streamed"), 1;
    assert(size == real);
    md5_init(&m); md5_append(&m, (md5_byte_t*)want, size); md5_finish(&m, a);
    if (!strcmp(word[3], "cut")) assert(truncate(word[1], size / 2) == 0);
    assert(open_rom(head, size) == M64ERR_SUCCESS); free(head);
    srand(count > 4 ? atoi(word[4]) : 0);
    if (!strcmp(word[3], "close")) { rom_wait(size / 2, 4); goto done; }
    if (!strcmp(word[3], "streamed") && rand() % 2) { rom_md5(b); assert(!memcmp(a, b, 16)); }
    swap_buffer(memory, 4, rom_file_order() / 4); swap_buffer(want, 4, size / 4);
    for (i = 0; i < 300; ++i)
    {
        size_t at = (size_t)rand() * 4 % size, length = rand() % 3 ? 4 : rand() % 400000;
        if (at + length > size) length = size - at;
        rom_wait(at, length);
        if (strcmp(word[3], "streamed")) continue;
        assert(!memcmp(view + at, (uint8_t*)want + at, length));
    }
    rom_wait(0, CART_ROM_MAX_SIZE);
    if (rom_stream_failed() != (strcmp(word[3], "streamed") != 0)) return puts("wrong verdict"), 1;
    if (!strcmp(word[3], "streamed")) assert(!memcmp(memory, want, size));
done:
    close_rom(); free(want); romdatabase_close();
    return stream.fd != -1;
}
"""


def cartridge(size, seed):
    r = random.Random(seed)
    body = b"".join(r.choice((bytes(4096), r.randbytes(4096), r.randbytes(16) * 256)) for _ in range(size // 4096 + 1))
    # the number of Super Mario 64, so that the table settles it, or one of nobody
    number = bytes.fromhex("635A2BFF8B022326") if seed % 2 else r.randbytes(8)
    return (bytes.fromhex("803712400000000f80000400") + bytes(4) + number + bytes(8) + b"BIRD TEST CART      " + body)[:size]


def swapped(data, n):
    return b"".join(data[i:i + n][::-1] for i in range(0, len(data), n))


def under(check, tree):
    core, common = tree / "mupen64plus-core", tree / "libretro-common"
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "driver.c").write_text(DRIVER)
        program = d / "reader"
        subprocess.run(["clang", "-O1", "-g", "-w", "-fcommon", "-no-pie", *([check] if check else []), "-DM64P_CORE_PROTOTYPES",
                        "-D__LIBRETRO__", "-DM64P_PLUGIN_API", "-I", core / "src", "-I", core / "src/api", "-I", core / "custom", "-I", core / "src/main",
                        "-I", core / "subprojects/md5", "-I", common / "include", d / "driver.c", core / "src/main/util.c",
                        core / "subprojects/md5/md5.c",
                        *(common / (n + ".c") for n in (
                            "formats/zip/rzip_archive", "encodings/encoding_deflate", "encodings/encoding_crc32",
                            "encodings/encoding_utf", "features/features_cpu", "streams/file_stream", "vfs/vfs_implementation",
                            "compat/compat_strl", "file/file_path", "file/file_path_io", "string/stdstring", "string/rstrtod", "time/rtime")),
                        *("-Wl,--defsym=" + n + "=0" for n in ("open_rom_file_storage", "close_file_storage",
                                                              "scan_and_expand_disk_format")),  # only for a disk
                        "-lpthread", "-lm", "-o", program], check=True)

        def run(*words):
            r = subprocess.run([program, *map(str, words)], capture_output=True, text=True)
            if r.returncode or r.stderr:
                sys.exit(f"{check}: {words}: {r.stdout}{r.stderr[-3000:]}")
            return r.stdout

        if not check:
            return print(run("table").strip())
        for n, size in enumerate((4096, 100 * 1024, 128 * 1024, 128 * 1024 + 4, 1024 * 1024 + 4, 3 * 1024 * 1024)):
            z64 = cartridge(size, n)
            (d / "want").write_bytes(z64)
            for name, data in ("a.z64", z64), ("a.v64", swapped(z64, 2)), ("a.n64", swapped(z64, 4)):
                (d / name).write_bytes(data)
                run(d / name, d / "want", "streamed", n)
                with zipfile.ZipFile(d / "a.zip", "w", zipfile.ZIP_DEFLATED) as z:
                    z.write(d / name, name)
                for seed in range(4):
                    run(d / "a.zip", d / "want", "streamed", seed)
                run(d / "a.zip", d / "want", "close")
                run(d / name, d / "want", "close")
        # what it leaves to the core's own reader
        for files, how in ((["a.z64"], zipfile.ZIP_STORED), (["a.z64", "a.n64"], zipfile.ZIP_DEFLATED), (["want"], zipfile.ZIP_DEFLATED)):
            with zipfile.ZipFile(d / "b.zip", "w", how) as z:
                for name in files:
                    z.write(d / name, name)
            run(d / "b.zip", d / "want", "whole")
        (d / "odd").write_bytes(z64[:-1])
        (d / "short").write_bytes(z64[:4092])
        (d / "other").write_bytes(bytes(8192))
        for name in "odd", "short", "other", "missing", ".":
            run(d / name, d / "want", "whole")
        # a card that fails, and a zip that is damaged near its end
        run(d / "a.z64", d / "want", "cut")
        with zipfile.ZipFile(d / "a.zip", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("a.z64", z64)
        damaged = bytearray((d / "a.zip").read_bytes())
        damaged[-3000] ^= 1
        (d / "a.zip").write_bytes(damaged)
        run(d / "a.zip", d / "want", "broken")
        print("every form reads as the file under", check)


def main():
    tree = Path(sys.argv[1]).resolve()
    with ThreadPoolExecutor() as pool:
        list(pool.map(lambda check: under(check, tree), ("-fsanitize=thread", "-fsanitize=address,undefined", None)))


if __name__ == "__main__":
    main()
