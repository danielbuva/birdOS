#!/usr/bin/env python3
"""disc-fast.py TREE: read compressed disc images (CHD) faster, with the same bytes.

Every emulator of a disc system carries its own copy of libchdr and 7-Zip's LZMA
decoder. For each block read from the card they unpack it, rebuild the error correction
bytes of its sectors and check the block's CRC. This puts our versions of all three into
every copy below TREE. It ends with an error if a copy doesn't look as it did.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def once(path, text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f"disc-fast: {path}: expected once: {old!r}")
    return text.replace(old, new)


def ecc(path, text):
    body = re.compile(r"^void ecc_generate\(uint8_t \*sector\)\n\{\n.*?^\}\n", re.M | re.S)
    if len(body.findall(text)) != 1:
        raise SystemExit(f"disc-fast: {path}: ecc_generate looks different")
    return body.sub(lambda _: f"""#include "{HERE}/cd-neon.h"
void ecc_generate(uint8_t *sector)
{{
	cd_ecc(sector);
}}
""", text)


def crc(path, text):
    # Newer copies can go on from an earlier sum. The folding starts from the usual one only.
    head = re.search(r"^(?:static )?uint16_t crc16(?:_update)?\((uint16_t crc, )?const void \*data, uint32_t length\)\n\{\n",
                     text, re.M)
    loop = re.search(r"^\s+while \(length-- != 0\)\n\s+crc = \(crc << 8\) \^ s_table\[\(crc >> 8\) \^ \*src\+\+\];\n",
                     text, re.M)
    if not head or not loop or loop.start() < head.start():
        raise SystemExit(f"disc-fast: {path}: crc16 looks different")
    return (text[:head.start()] + f'#include "{HERE}/cd-neon.h"\n' + text[head.start():loop.start()] +
            ("\tif (length >= 16 && crc == 0xffff)" if head[1] else "\tif (length >= 16)") + """
	{
		uint8_t left[16];
		uint32_t done = cd_fold(src, length, left);
		int at;
		src += done;
		length -= done;
		for (crc = 0, at = 0; at < 16; at++)
			crc = (crc << 8) ^ s_table[(crc >> 8) ^ left[at]];
	}
""" + text[loop.start():])


def lzma(path, text, assembly):
    tail = f'\n__asm__(".include \\"{assembly}\\"\\n.text\\n");\n'
    if "Z7_LZMA_DEC_OPT" in text:       # 7-Zip 23 and later
        return "#define Z7_LZMA_DEC_OPT\n" + text + tail
    old = "int MY_FAST_CALL LZMA_DECODE_REAL(CLzmaDec *p, SizeT limit, const Byte *bufLimit);\n"
    return "#define _LZMA_DEC_OPT\n" + once(path, text, old, old + """
/* The assembly is newer than this file. Its caller there knows a damaged block by a
 * remainLen this one doesn't have, so end the data here: nothing is read after it. */
static int MY_FAST_CALL bird_decode(CLzmaDec *p, SizeT limit, const Byte *bufLimit)
{
  int res = LZMA_DECODE_REAL(p, limit, bufLimit);
  if (res != SZ_OK)
    p->remainLen = kMatchSpecLenStart;
  return res;
}
#undef LZMA_DECODE_REAL
#define LZMA_DECODE_REAL bird_decode
""") + tail


def main():
    tree = Path(sys.argv[1]).resolve()
    found = {"ecc": 0, "crc": 0, "lzma": 0}
    for path in sorted(tree.rglob("*.c")):
        name = path.name
        if name not in ("cdrom.c", "chd.c", "libchdr_cdrom.c", "libchdr_chd.c", "LzmaDec.c"):
            continue
        data = path.read_bytes().decode("latin-1").replace("\r\n", "\n")
        if name == "LzmaDec.c" and "LzmaDec_DecodeReal_3" in data:
            kind, assembly = "lzma", path.parent / "lzma-a53.s"
            own = path.parents[2] / "Asm/arm64/LzmaDecOpt.S"
            build = tree / "Makefile"
            if own.exists() and build.exists() and "Asm/arm64/LzmaDecOpt" in build.read_text(errors="replace"):
                # This one builds 7-Zip's assembly by itself: ours takes its place.
                own.write_text((HERE / "lzma-a53.S").read_text())
                found[kind] += 1
                continue
            # Assembler text without the C preprocessor's part, for .include
            subprocess.run([*os.environ.get("CC", "cc").split(), "-E", "-P", "-x", "assembler-with-cpp",
                            HERE / "lzma-a53.S", "-o", assembly], check=True)
            text = assembly.read_text()
            # Several macros carry the names of instructions. The compiler's own code
            # follows in the same file and must not see them.
            macros = sorted(set(re.findall(r"^\s*\.macro\s+(\w+)", text, re.M)))
            assembly.write_text(text + "".join(f"\n.purgem {name}" for name in macros) + "\n")
            data = lzma(path, data, assembly)
        elif name.endswith("cdrom.c") and "void ecc_generate(" in data:
            kind, data = "ecc", ecc(path, data)
        elif name.endswith("chd.c") and "uint16_t crc16(" in data:
            kind, data = "crc", crc(path, data)
        else:
            continue
        found[kind] += 1
        path.write_bytes(data.encode("latin-1"))
    if not all(found.values()):
        raise SystemExit(f"disc-fast: nothing to change in {tree}: {found}")
    print("disc-fast:", ", ".join(f"{count} x {kind}" for kind, count in found.items()))


if __name__ == "__main__":
    main()
