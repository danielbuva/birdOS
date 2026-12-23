#!/usr/bin/env python3
"""Relocations each ELF file asks for at every start, and the 4 KB pages they write to.

relocs.py [--root DIR] [--least N] FILE...   Files named by a * that match nothing are left out.
Every library a file needs is read too. Reads the dynamic section only, runs nothing.
relative: R_AARCH64_RELATIVE and the entries packed in DT_RELR. other: all the rest, PLT included.
A page counts once per file, however many relocations it holds. The loader copies each one.
"""
import argparse, glob, os, struct
LIBS = ("usr/lib", "lib", "usr/lib/pulseaudio", "usr/lib/dri")


def read(path):
    d = open(path, "rb").read()
    if d[:6] != b"\x7fELF\2\1":
        return None
    phoff, phsize, phnum = struct.unpack_from("<Q", d, 32)[0], *struct.unpack_from("<HH", d, 54)
    ph = [struct.unpack_from("<IIQQQQQQ", d, phoff + i * phsize) for i in range(phnum)]
    load = [(p[3], p[5], p[2]) for p in ph if p[0] == 1]

    def at(address):
        for start, size, offset in load:
            if start <= address < start + size:
                return address - start + offset
        raise ValueError(f"{path}: address {address:#x} is in no segment")

    tags, needed = {}, []
    for p in ph:
        for o in range(p[2], p[2] + p[5], 16) if p[0] == 2 else ():
            tag, value = struct.unpack_from("<QQ", d, o)
            if not tag:
                break
            needed.append(value) if tag == 1 else tags.__setitem__(tag, value)
    names = [d[(o := at(tags[5]) + n):d.index(b"\0", o)].decode() for n in needed]
    relative, other, pages = 0, 0, set()
    for table, size in ((7, 8), (23, 2)):                      # RELA, JMPREL
        for o in range(0, tags.get(size, 0) if table in tags else 0, 24):
            where, info = struct.unpack_from("<QQ", d, at(tags[table]) + o)
            if info & 0xffffffff == 1027:
                relative += 1
            else:
                other += 1
            pages.add(where >> 12)
    where = 0
    for o in range(0, tags.get(35, 0) if 36 in tags else 0, 8):  # RELRSZ, RELR
        entry, = struct.unpack_from("<Q", d, at(tags[36]) + o)
        if entry & 1:
            hits = [where + 8 * bit for bit in range(63) if entry >> (bit + 1) & 1]
            where += 63 * 8
        else:
            hits, where = [entry], entry + 8
        relative += len(hits)
        pages.update(h >> 12 for h in hits)
    kind = struct.unpack_from("<H", d, 16)[0]
    return dict(relative=relative, other=other, pages=len(pages), needed=names, fixed=kind == 2, packed=36 in tags)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--root", default="/"); a.add_argument("--least", type=int, default=500); a.add_argument("files", nargs="+")
    a = a.parse_args(); seen, todo = {}, []
    for f in a.files:
        todo += sorted(glob.glob(os.path.join(a.root, f.lstrip("/"))))
    named = {os.path.realpath(f) for f in todo}
    while todo:
        f = os.path.realpath(todo.pop())
        if f in seen or not os.path.isfile(f):
            continue
        seen[f] = read(f)
        for n in seen[f]["needed"] if seen[f] else ():
            todo += [p for p in (os.path.join(a.root, l, n) for l in LIBS) if os.path.exists(p)][:1]
    rows = sorted(((r["relative"] + r["other"], f, r) for f, r in seen.items() if r), reverse=True)
    print("| File | Relative | Other | Pages | Packed (RELR) | |\n| --- | ---: | ---: | ---: | --- | --- |")
    for total, f, r in rows:
        if total > a.least:
            print(f"| {os.path.relpath(f, os.path.realpath(a.root))} | {r['relative']} | {r['other']} | {r['pages']} | {'yes' if r['packed'] else 'no'} | {'' if f in named else 'library'}{' fixed address' if r['fixed'] else ''} |")
    print(f"\n{len(rows)} files read, {sum(t <= a.least for t, _, _ in rows)} at or below {a.least}.")


if __name__ == "__main__":
    main()
