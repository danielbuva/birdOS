#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test a whole-file ZIP reader against FBNeo's MiniZip. Host experiment only.

    python3 check-fbneo-unpack.py TREE LIBDEFLATE

TREE is the pinned FBNeo source prepared by cores.sh. The experiment works
on a temporary translation unit and leaves the tree untouched. No core uses it.
LIBDEFLATE holds libdeflate.a and libdeflate.h for this host. No games needed.
Build against FBNeo's copy of zlib, as for the handheld. Also try an allocation
failure, an incomplete decode, a stored file, a split read, a local ZIP64 header, a data descriptor,
a prefix before the ZIP and files that disagree with their checksums.
"""
import argparse
import io
import os
from pathlib import Path
import random
import shlex
import struct
import subprocess
from tempfile import TemporaryDirectory
import zipfile
import zlib

# MiniZip owns the private stream state. Both the fallback and the CRC
# check on close run its original code.
WHOLE = r'''
#include "unzip.c"
#include <libdeflate.h>
/* birdOS: try the whole deflated file. Keep MiniZip's open, file access
   and CRC check on close. On failure it still has the original offset
   and can read into the same space in smaller pieces. */
int ZEXPORT unzTryWholeFile(unzFile file, voidp out, unsigned len)
{
    unz64_s* zip = (unz64_s*)file;
    file_in_zip64_read_info_s* r = zip ? zip->pfile_in_zip_read : NULL;
    if (!r || !out || r->raw || r->compression_method != Z_DEFLATED ||
        (zip->cur_file_info.flag & 1) || !r->read_buffer ||
        len < (256u << 10) || len > (256u << 20) || len != r->rest_read_uncompressed ||
        r->total_out_64 || r->stream.total_in || r->stream.avail_in ||
        !r->rest_read_compressed || r->rest_read_compressed > (32u << 20) ||
        r->rest_read_compressed > len + (64u << 10) ||
        r->pos_in_zipfile + r->byte_before_the_zipfile < r->pos_in_zipfile)
        return 0;

    unsigned packed = (unsigned)r->rest_read_compressed;
    void* input = malloc(packed);
    if (!input)
        return 0;
    struct libdeflate_decompressor* d = libdeflate_alloc_decompressor();
    size_t used = 0;
    int ok = d &&
        !ZSEEK64(r->z_filefunc, r->filestream, r->pos_in_zipfile + r->byte_before_the_zipfile, ZLIB_FILEFUNC_SEEK_SET) &&
        ZREAD64(r->z_filefunc, r->filestream, input, packed) == packed &&
        libdeflate_deflate_decompress_ex(d, input, packed, out, len, &used, NULL) == LIBDEFLATE_SUCCESS &&
        used == packed;
    libdeflate_free_decompressor(d);
    free(input);
    if (!ok)
        return 0;

    r->pos_in_zipfile += packed;
    r->rest_read_compressed = 0;
    r->rest_read_uncompressed = 0;
    r->stream.total_in = packed;
    r->stream.total_out = r->total_out_64 = len;
    r->crc32 = libdeflate_crc32(0, out, len);
    return 1;
}
'''

READER = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#undef NDEBUG
#include <assert.h>
#include "unzip.h"
extern int ZEXPORT unzTryWholeFile(unzFile file, voidp out, unsigned len);
#include <libdeflate.h>

static unsigned tried;
static int fail;
struct libdeflate_decompressor *try_decoder(void)
{
    tried++;
    return fail == 1 ? NULL : libdeflate_alloc_decompressor();
}

enum libdeflate_result try_expand(struct libdeflate_decompressor *d, const void *in, size_t packed,
                                void *out, size_t len, size_t *used, size_t *written)
{
    if (fail == 2) {
        memset(out, 0xaa, len / 2);
        return LIBDEFLATE_BAD_DATA;
    }
    enum libdeflate_result result = libdeflate_deflate_decompress_ex(d, in, packed, out, len, used, written);
    if (fail == 3 && result == LIBDEFLATE_SUCCESS) {
        assert(used && *used);
        --*used;
    }
    return result;
}

int main(int argc, char **argv)
{
    assert(argc == 7);
    unsigned len = strtoul(argv[2], NULL, 0);
    unsigned crc = strtoul(argv[3], NULL, 0);
    int want = atoi(argv[4]), bad = atoi(argv[5]), partial = atoi(argv[6]);
    unsigned char *out = malloc(len + 1);
    assert(out);
    unzFile file = unzOpen(argv[1]);
    assert(file && unzGoToFirstFile(file) == UNZ_OK);
    for (fail = 0; fail < 4; fail++) {
        memset(out, 0xcc, len + 1);
        assert(unzOpenCurrentFile(file) == UNZ_OK);
        if (partial)
            assert(unzReadCurrentFile(file, out, 1) == 1);
        tried = 0;
        assert(!unzTryWholeFile(file, out, len + 1));
        assert(!tried);
        int got = unzTryWholeFile(file, out + partial, len - partial);
        assert(tried == (unsigned)want);
        assert(got == (want && !fail));
        if (!got) {
            assert(unztell64(file) == (unsigned)partial);
            for (unsigned pos = partial; pos < len; ) {
                unsigned step = len - pos < 262144 ? len - pos : 262144;
                assert(unzReadCurrentFile(file, out + pos, step) == (int)step);
                pos += step;
            }
        }
        assert(out[len] == 0xcc && crc32(0, out, len) == crc);
        assert(unzeof(file) && unztell64(file) == len);
        assert(unzReadCurrentFile(file, out + len, 1) == 0 && out[len] == 0xcc);
        assert(unzCloseCurrentFile(file) == (bad ? UNZ_CRCERROR : UNZ_OK));
    }
    assert(unzClose(file) == UNZ_OK);
    free(out);
}
'''


class Stream(io.BytesIO):
    def seek(self, *args):
        raise io.UnsupportedOperation


def archive(data, kind):
    out = Stream() if kind == "descriptor" else io.BytesIO()
    method = zipfile.ZIP_STORED if kind == "store" else zipfile.ZIP_DEFLATED
    with zipfile.ZipFile(out, "w", method, compresslevel=1) as package:
        with package.open("test.bin", "w", force_zip64=kind == "zip64") as member:
            member.write(data)
    result = out.getvalue()
    if kind == "prefix":
        return b"stub" * 35 + result
    if kind == "checksum":
        wrong = struct.pack("<I", zlib.crc32(data) ^ 1)
        result = bytearray(result)
        result[14:18] = wrong
        offset = result.rindex(b"PK\1\2") + 16
        result[offset:offset + 4] = wrong
    return result


def check(reader, folder):
    rng = random.Random(1)
    path = folder / "test.zip"
    n = direct = checks = 0
    for size in (0, 1, 262143, 262144, 262145, 1048576, 8388608, 33554433):
        for data in (b"A" * size, rng.randbytes(size)):
            for kind in ("default", "store", "zip64", "descriptor", "prefix", "checksum", "partial"):
                if size > 1048576 and kind != "default" or kind == "partial" and not size:
                    continue
                path.write_bytes(archive(data, kind))
                partial = kind == "partial"
                bad = kind == "checksum"
                with zipfile.ZipFile(path) as package:
                    packed = package.getinfo("test.bin").compress_size
                want = (size >= 262144 and kind != "store" and not partial and
                        packed <= 32 << 20)
                subprocess.run([reader, path, str(size), str(zlib.crc32(data)),
                                str(int(want)), str(int(bad)), str(int(partial))], check=True)
                direct += want
                n += 1
                checks += bad
    print(f"{n} archives, {direct} whole reads, {checks} CRC errors caught. Repeated with three forced fallbacks.")


def build(tree, lib, folder):
    burn = tree / "src/burner"
    z = tree / "src/dep/libs/zlib"
    reader = folder / "reader"
    (folder / "reader.c").write_text(READER)
    (folder / "whole.c").write_text(WHOLE)
    cc = [*shlex.split(os.getenv("CC", "cc")), "-std=gnu11", "-DHAVE_UNISTD_H", "-D_FILE_OFFSET_BITS=64", "-O2",
          "-I", str(z), "-I", str(burn), "-I", str(lib)]
    # Retry after allocation failure, partial output and a decoder that left input unread.
    subprocess.run([*cc, "-Dlibdeflate_alloc_decompressor=try_decoder",
                    "-Dlibdeflate_deflate_decompress_ex=try_expand", "-c", folder / "whole.c",
                    "-o", folder / "input.o"], check=True)
    subprocess.run([*cc, folder / "reader.c", folder / "input.o", burn / "ioapi.c",
                    *[z / (x + ".c") for x in ("inflate", "zutil", "inffast", "crc32", "adler32", "inftrees")],
                    lib / "libdeflate.a", "-o", reader], check=True)
    return reader


if __name__ == "__main__":
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("tree", type=Path)
    ask.add_argument("lib", type=Path)
    args = ask.parse_args()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        check(build(args.tree, args.lib, root), root)
