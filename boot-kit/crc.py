#!/usr/bin/env python3
"""Do a build's modules fit another kernel?  crc.py vmlinux.symvers MODULES_DIR

Compares the checksum that each module (.ko) keeps of every kernel symbol it uses with the kernel's own.
Every one has to match, or Linux refuses the module ("disagrees about version of symbol")."""
import struct, sys
from pathlib import Path


def sections(path):
    data = path.read_bytes()
    if data[:6] != b"\x7fELF\x02\x01":
        raise SystemExit(f"{path} is no uncompressed 64-bit module")
    at, size, count, names = (struct.unpack_from("<Q", data, 0x28)[0], *struct.unpack_from("<HHH", data, 0x3A))
    heads = [struct.unpack_from("<IIQQQQIIQQ", data, at + size * i) for i in range(count)]
    for head in heads:
        start = heads[names][4] + head[0]
        yield data[start:data.index(b"\0", start)].decode(), data[head[4]:head[4] + head[5]] if head[1] != 8 else b""


own = {name: int(crc, 16) for crc, name, *_ in (l.split("\t") for l in Path(sys.argv[1]).read_text().splitlines())}
modules = {p.name: dict(sections(p)) for p in sorted(Path(sys.argv[2]).rglob("*.ko"))}
others = {n.decode() for m in modules.values() for n in m.get("__ksymtab_strings", b"").split(b"\0")}
wrong = used = 0
for module, parts in modules.items():
    table = parts.get("__versions", b"")
    for at in range(0, len(table), 64):
        crc, name = struct.unpack_from("<Q", table, at)[0], table[at + 8:at + 64].split(b"\0")[0].decode()
        used += 1
        if own.get(name, crc if name in others else None) != crc:
            wrong += 1
            print(f"{module}: {name} {'differs' if name in own else 'is missing'}")
print(f"{len(modules)} modules, {used} symbols, {wrong} don't fit")
sys.exit(bool(wrong or not used))
