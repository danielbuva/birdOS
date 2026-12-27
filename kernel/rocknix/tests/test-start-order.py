#!/usr/bin/env python3
"""A program laid out by use: start-order.awk, start-blocks.py and the lists that go with them.

Links a small program with a list, runs it, and asks which blocks of it a start needs.
"""
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
TOOLS = ROOT / "tools/system"
BLOCK = 128 << 10

lists = sorted(TOOLS.glob("*-start.txt"))
assert lists
for name in lists:
    lines = [line for line in name.read_text().splitlines() if line and line[0] != "#"]
    assert len(lines) == len(set(lines)) > 1000, name
    assert all(re.fullmatch(r"[\w./*-]+( later)?", line) for line in lines), name


def blocks(root, lines):
    done = subprocess.run([sys.executable, "-B", TOOLS / "start-blocks.py", root], input="\n".join(lines) + "\n",
                          capture_output=True, text=True, check=True)
    return done.stdout.splitlines()


def order(listed, script):
    return subprocess.run(["awk", "-f", TOOLS / "start-order.awk", listed, "-"], input=script,
                          capture_output=True, text=True)


with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    (tmp / "list").write_text("# a comment\n\nwanted\nwanted.o\nkept.o\nmissing\nwords.o later\n")
    assert order(tmp / "list", "=====\n  .data : { }\n=====\n").returncode == 1
    (tmp / "plain").write_text("words\n")
    assert blocks(tmp, ["# a", "/plain", "/gone", "GB /plain"]) == ["# a", "/plain", "/gone", "GB /plain"]
    # A font: its tables, and of its letters only the block they begin in.
    font = bytearray(8*BLOCK)
    tables = ((b"cmap", 300, 900), (b"glyf", BLOCK + 50, 5*BLOCK), (b"post", 6*BLOCK + 50, 900))
    struct.pack_into(">4s4H", font, 0, b"\0\1\0\0", len(tables), 0, 0, 0)
    for k, (name, at, size) in enumerate(tables):
        struct.pack_into(">4s3I", font, 12 + 16*k, name, 0, at, size)
    (tmp / "font.ttf").write_bytes(font)
    assert blocks(tmp, ["/font.ttf"]) == ["/font.ttf 0-1 6-7"]

    linker = shutil.which("ld") and subprocess.run(["ld", "--version"], capture_output=True, text=True).stdout
    if not (linker and "GNU ld" in linker and shutil.which("gcc")):
        print("skip - linking a program needs gcc and GNU ld")
        sys.exit(0)

    big = "".join(f"void far{k}(void) {{ __asm__ volatile(\".space {BLOCK}, 0x90\"); }}\n" for k in range(4))
    (tmp / "main.c").write_text(
        big + "int wanted(void); int whole(void); int kept(void); extern const char words[];\n"
        "int near(void) { return 1; }\n"
        "int main(int c, char **v) { if (c == 9) { far0(); far1(); far2(); far3(); }\n"
        "    return near() + wanted() + whole() + kept() + words[c] == 1 + 2 + 3 + 4 + 7 ? 0 : 1; }\n")
    (tmp / "wanted.c").write_text("int wanted(void) { return 2; }\nint whole(void) { return 3; }\n")
    (tmp / "kept.c").write_text("int kept(void) { return 4; }\n")
    (tmp / "words.c").write_text(f"const char words[{4*BLOCK}] = {{ 7, 7, 7 }};\n")
    for name in ("main", "wanted", "kept", "words"):
        subprocess.run(["gcc", "-O0", "-ffunction-sections", "-c", f"{name}.c", "-o", f"./{name}.o"], cwd=tmp, check=True)
    subprocess.run(["ar", "rc", "libkept.a", "kept.o"], cwd=tmp, check=True)
    script = subprocess.run("echo 'int main(void) { return 0; }' | gcc -xc - -Wl,--verbose -o /dev/null",
                            shell=True, capture_output=True, text=True, check=True).stdout
    laid = order(tmp / "list", script)
    assert laid.returncode == 0, laid.stderr
    (tmp / "start.ld").write_text(laid.stdout)
    link = ["gcc", "./main.o", "./wanted.o", "./words.o", "./libkept.a", "-o", "laid", "-Wl,-T,start.ld,-z,pack-relative-relocs"]
    if subprocess.run(link, cwd=tmp, capture_output=True).returncode:
        link[-1] = "-Wl,-T,start.ld"
        subprocess.run(link, cwd=tmp, check=True)
    subprocess.run([tmp / "laid"], check=True)
    names = subprocess.run(["readelf", "-sW", "laid"], cwd=tmp, capture_output=True, text=True, check=True).stdout
    home = {f[7]: f[6] for f in map(str.split, names.splitlines()) if len(f) == 8}
    assert home["wanted"] == home["whole"] == home["kept"] != home["near"], names
    subprocess.run(["strip", "laid"], cwd=tmp, check=True)
    subprocess.run([tmp / "laid"], check=True)

    data = (tmp / "laid").read_bytes()
    where = subprocess.run(["readelf", "-SW", "laid"], cwd=tmp, capture_output=True, text=True, check=True).stdout
    part = {m[1]: (int(m[2], 16), int(m[3], 16)) for m in
            re.finditer(r"\] (\S+) +PROGBITS +\w+ (\w+) (\w+)", where)}
    assert part[".start"][1] < BLOCK < part[".text"][1] and part[".later"][1] == 4*BLOCK
    assert part[".start"][0] < part[".text"][0] < part[".later"][0] < part[".rodata"][0]
    # A program that outgrew its list stops the build.
    driver = tmp / "usr/lib/dri/sun4i-drm_dri.so"
    driver.parent.mkdir(parents=True)
    shutil.copy(tmp / "laid", driver)
    late = subprocess.run([sys.executable, "-B", TOOLS / "start-blocks.py", tmp], input=f"/{driver.relative_to(tmp)}\n",
                          capture_output=True, text=True)
    assert late.returncode == 1 and "out of date" in late.stderr, late
    line, named, comment = blocks(tmp, ["/laid", "PSP /laid", "# /laid"])
    assert named == "PSP " + line and comment == "# /laid"
    needed = set()
    for text in line.split()[1:]:
        first, _, last = text.partition("-")
        needed |= set(range(int(first), int(last or first) + 1))
    kept = {k for at, size in (part[name] for name in (".start", ".rodata", ".data"))
            for k in range(at//BLOCK, (at + size - 1)//BLOCK + 1)}
    assert 0 in needed and kept <= needed, (line, part)
    assert max(needed) == (len(data) - 1)//BLOCK and len(needed) <= max(needed) + 1 - 6, (line, part)

    # A library that a start only links: what the loader reads and the functions it calls, by either
    # kind of address list, not the rest of the code.
    (tmp / "lib.c").write_text(
        big + "int data[70000] = { 1 };\nint *const place[] = { data, data + 9 };\n"
        "__attribute__((constructor)) void first(void) { data[0] = 2; }\n" + big.replace("far", "away") +
        "__attribute__((constructor)) void second(void) { data[1] = 3; }\n" + big.replace("far", "off") +
        f"const char table[{4*BLOCK}] = {{ 7 }};\nconst char *get(void) {{ return table; }}\n")
    subprocess.run(["gcc", "-O1", "-fPIC", "-fno-reorder-functions", "-fno-toplevel-reorder", "-c", "lib.c"], cwd=tmp, check=True)
    for packed in ("-Wl,-z,pack-relative-relocs", "-Wl,-z,now"):
        if subprocess.run(["gcc", "-shared", "lib.o", "-o", "lib.so", packed], cwd=tmp, capture_output=True).returncode:
            continue
        table = subprocess.run(["readelf", "-SsW", "lib.so"], cwd=tmp, capture_output=True, text=True, check=True).stdout
        code = re.search(r"\] \.text +PROGBITS +(\w+) (\w+) (\w+)", table)
        shift = int(code[2], 16) - int(code[1], 16)
        calls = {(int(m[1], 16) + shift)//BLOCK for m in re.finditer(r"(\w+) +\d+ FUNC .* (?:first|second)\n", table)}
        line, whole = blocks(tmp, ["PSP /lib.so linked", "PSP /lib.so"])
        assert whole == "PSP /lib.so" and line.startswith("PSP /lib.so 0")
        got = {k for a, _, b in (x.partition("-") for x in line.split()[2:]) for k in range(int(a), int(b or a) + 1)}
        end = (int(code[2], 16) + int(code[3], 16))//BLOCK
        assert len(calls) == 2 and got & set(range(2, end - 1)) == calls & set(range(2, end - 1)), (line, calls, code[0])
        assert max(got) == ((tmp / "lib.so").stat().st_size - 1)//BLOCK and len(got) <= max(got) - 10, (line, table)
    assert blocks(tmp, ["PSP /plain linked", "# x linked"]) == ["PSP /plain", "# x linked"]
print("ok - a program laid out by use runs, and its blocks are known")
