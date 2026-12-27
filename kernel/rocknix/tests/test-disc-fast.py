#!/usr/bin/env python3
"""Disc images read faster: every copy of the reader is changed or the build ends, the
made-up image follows the standard, and on an AArch64 host the fast code gives its bytes."""
import importlib.util
import platform
import random
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DISC = ROOT / "tools/system/disc"
RECIPE = (ROOT / "tools/system/cores.sh").read_text()


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), DISC / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check = load("check-disc")
cores = re.search(r'^cores_with_discs="(.*)"$', RECIPE, re.M)[1].split()
built = {line.split()[1] for line in (ROOT / "tools/system/cores.lock").read_text().splitlines()}
assert len(cores) == 8 and set(cores) <= built
assert RECIPE.count("cores_check_disc /recipe") == 1

# A code word sums to nothing, plain and with each byte times a power of two.
rng = random.Random(1)
sector = check.ecc(check.SYNC + b"\0\2\0\1" + rng.randbytes(2336))
data = sector[12:]


def sums(places):
    plain = weighted = 0
    for place in places:
        weighted = check.twice(weighted) ^ data[place]
        plain ^= data[place]
    return plain | weighted


for at in range(86):
    assert not sums(at + 86 * row for row in range(26))
for at in range(52):
    assert not sums([(at // 2 * 86 + 88 * step) % 2236 + at % 2 for step in range(43)] + [2236 + at, 2288 + at])
assert check.crc16(b"123456789") == 0x29B1

with tempfile.TemporaryDirectory() as folder:
    tree = Path(folder) / "src"
    tree.mkdir()
    table = "\tstatic const uint16_t s_table[256] = { 0 };\n"
    reader = ("uint16_t crc16(const void *data, uint32_t length)\n{\n\tuint16_t crc = 0xffff;\n" + table +
              "\tconst uint8_t *src = (uint8_t*)data;\n\twhile (length-- != 0)\n"
              "\t\tcrc = (crc << 8) ^ s_table[(crc >> 8) ^ *src++];\n\treturn crc;\n}\n")
    files = {
        "libchdr_cdrom.c": "void ecc_generate(uint8_t *sector)\n{\n\tint byte;\n\tslow(sector);\n}\nint after;\n",
        "libchdr_chd.c": reader,
        "LzmaDec.c": "#define LZMA_DECODE_REAL LzmaDec_DecodeReal_3\n#ifdef Z7_LZMA_DEC_OPT\n#endif\n",
        "other/LzmaDec.c": "#define LZMA_DECODE_REAL LzmaDec_DecodeReal_3\n"
                           "int MY_FAST_CALL LZMA_DECODE_REAL(CLzmaDec *p, SizeT limit, const Byte *bufLimit);\r\n",
    }
    (tree / "other").mkdir()

    def run():
        for name, text in files.items():
            (tree / name).write_text(text)
        return subprocess.run(["python3", "-B", DISC / "disc-fast.py", tree], capture_output=True, text=True)

    # Beside the decoder's folder, or one further up, as in pcsx_rearmed (src/real/LzmaDec.c).
    owns = [tree / "Asm/arm64/LzmaDecOpt.S", tree.parent / "Asm/arm64/LzmaDecOpt.S"]
    for own in owns:
        own.parent.mkdir(parents=True)
        own.write_text("LzmaDec_DecodeReal_3:\n")
    done = run()
    assert not any("LzmaDec_DecodeReal_3" in own.read_text() for own in owns)
    assert done.stdout == "disc-fast: 1 x ecc, 1 x crc, 2 x lzma\n", done
    text = (tree / "libchdr_cdrom.c").read_text()
    assert "slow" not in text and "cd_ecc(sector);" in text and text.endswith("int after;\n")
    assert (tree / "LzmaDec.c").read_text().startswith("#define Z7_LZMA_DEC_OPT\n")
    text = (tree / "other/LzmaDec.c").read_text()
    assert text.startswith("#define _LZMA_DEC_OPT\n") and "#define LZMA_DECODE_REAL bird_decode" in text
    # With link-time optimization the compiler's code follows the assembly in one file.
    text = (tree / "lzma-a53.s").read_text()
    macros = set(re.findall(r"^\s*\.macro\s+(\w+)", text, re.M))
    assert "shl" in macros and macros == set(re.findall(r"^\.purgem (\w+)$", text, re.M))
    # A newer libchdr has the loop in a function that can also go on in the middle.
    files["libchdr_chd.c"] = reader.replace("uint16_t crc16(", "static uint16_t crc16_update(uint16_t crc, ").replace(
        "\tuint16_t crc = 0xffff;\n", "") + (
        "uint16_t crc16(const void *data, uint32_t length)\n{\n\treturn crc16_update(0xffff, data, length);\n}\n")
    assert run().stdout == done.stdout
    assert "if (crc == 0xffff && length >= 16)\n\t{\n" in (tree / "libchdr_chd.c").read_text()
    files["libchdr_chd.c"] = reader
    run()
    assert "\tif (length >= 16)\n\t{\n" in (tree / "libchdr_chd.c").read_text()
    for name, old, new in (("libchdr_cdrom.c", "void ecc_generate", "int ecc_generate"),
                           ("libchdr_chd.c", "^ *src++", "^ src[0]"), ("LzmaDec.c", "DecodeReal_3", "DecodeReal_4")):
        keep = files[name]
        files[name] = keep.replace(old, new)
        if name == "LzmaDec.c":
            other = files.pop("other/LzmaDec.c")
            (tree / "other/LzmaDec.c").unlink()
        assert run().returncode, name
        files[name] = keep

    if platform.machine() in ("aarch64", "arm64"):
        program = tree / "fast.c"
        program.write_text('#include <stdio.h>\n#include "' + str(DISC / "cd-neon.h") + '"\n' + """
int main(void)
{
	static uint8_t sector[2448];
	uint8_t left[16];
	while (fread(sector, 1, 2352, stdin) == 2352) {
		cd_ecc(sector);
		cd_fold(sector, 2352, left);
		fwrite(sector, 1, 2352, stdout);
		fwrite(left, 1, 16, stdout);
	}
	return 0;
}
""")
        subprocess.run(["cc", "-O2", "-march=armv8-a+crypto", program, "-o", tree / "fast"], check=True)
        sectors = [check.SYNC + bytes((0, 2, n, n % 3)) + rng.randbytes(2336) for n in range(30)]
        out = subprocess.run([tree / "fast"], input=b"".join(sectors), capture_output=True, check=True).stdout
        for n, sector in enumerate(sectors):
            whole, left = out[2368 * n:][:2352], out[2368 * n + 2352:][:16]
            assert whole == check.ecc(sector), n
            # The 16 bytes left have the CRC of the whole, from a start of 0.
            crc = 0
            for byte in left:
                crc ^= byte << 8
                for _ in range(8):
                    crc = (crc << 1 ^ (0x1021 if crc & 0x8000 else 0)) & 0xFFFF
            assert crc == check.crc16(whole), n
        print("ok - the fast error correction and CRC give the standard's bytes")
    else:
        print("skip - running the fast code needs an AArch64 host")
print("ok - eight emulators read discs through the fast code, or their build ends")
