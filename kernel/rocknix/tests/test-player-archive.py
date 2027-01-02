#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read the player's ZIP files on a host. Set BIRD_LIBDEFLATE to a directory
containing the host's libdeflate.h and libdeflate.a to check both decoders."""
import io
import os
from pathlib import Path
import random
import struct
import subprocess
import tempfile
import zipfile

PLAYER = Path(__file__).resolve().parents[3] / "apps/player"
READER = r"""
#include "play-files.h"
int main(int argc, char **argv)
{
    int64_t size;
    size_t length;
    char name[1024];
    uint8_t *archive = read_file(argv[1], &size);
    if (!archive)
        return 2;
    uint8_t *game = unzip_game(archive, size, "gb|gbc|gba", name, sizeof(name), &length);
    free(archive);
    if (!game)
        return 1;
    int bad = strcmp(name, "folder/one.GBA") || fwrite(game, 1, length, stdout) != length;
    free(game);
    return bad ? 3 : 0;
}
"""


def cases():
    def pack(data, method, second=False, level=None):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", method, compresslevel=level) as z:
            z.writestr("folder/", b"")
            z.writestr("folder/one.GBA", data)
            z.writestr("read me.txt", b"Notes")
            if second:
                z.writestr("two.gb", b"second game")
            z.comment = b"comment"
        return buf.getvalue()

    data = random.Random(7).randbytes(150000) + b"game" * 100000
    for level in (0, 1, 6, 9):
        yield f"level {level}", pack(data, zipfile.ZIP_DEFLATED, level=level), data
    for method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        good = pack(data, method)
        yield "whole", good, data
        yield "empty", pack(b"", method), None
        yield "two games", pack(data, method, True), None
        yield "cut", good[:-20], None
        record = good.rindex(b"folder/one.GBA") - 46
        assert good[record:record + 4] == b"PK\1\2"
        for name, field, value in (("compressed size", 20, 1), ("too long", 24, len(data) + 1), ("too short", 24, len(data) - 1)):
            bad = bytearray(good)
            struct.pack_into("<I", bad, record + field, value)
            yield name, bad, None
        for name, field in (("CRC", 16), ("encrypted", 8), ("method", 10)):
            bad = bytearray(good)
            bad[record + field] ^= 1
            yield name, bad, None
        bad = bytearray(good)
        bad[good.index(b"folder/one.GBA") + 100] ^= 1
        yield "changed content", bad, None


with tempfile.TemporaryDirectory() as directory:
    work = Path(directory)
    program, archive = work / "read", work / "test.zip"
    source = work / "read.c"
    source.write_text(READER)
    cc = [os.environ.get("CC", "cc"), "-O2", "-std=gnu11", "-I", PLAYER, source, "-o", program]
    readers = {"zlib": []}
    if path := os.environ.get("BIRD_LIBDEFLATE"):
        readers["libdeflate"] = ["-DBIRD_LIBDEFLATE", "-I", path, Path(path) / "libdeflate.a"]
    for library, flags in readers.items():
        subprocess.run([*cc, *flags, "-lz"], check=True)
        if flags:
            symbols = subprocess.check_output(["nm", program], text=True)
            assert "libdeflate_deflate_decompress" in symbols and "libdeflate_crc32" in symbols, "ignored libdeflate"
        for i, (test, body, expected) in enumerate(cases(), 1):
            archive.write_bytes(body)
            result = subprocess.run([program, archive], stdout=subprocess.PIPE, timeout=5)
            assert result.returncode == int(expected is None), (test, result.returncode)
            assert result.stdout == (expected or b""), test
        print(f"ok - {library} read or refused {i} ZIP files as expected")
