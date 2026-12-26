#!/usr/bin/env python3
"""Which programs under FOLDER call bpf or io_uring? Reads only, starts nothing.

    python3 -B calls.py FOLDER [FOLDER ...] > calls.txt

The next kernel may leave out two system calls: bpf (280, 386 on 32-bit ARM) and
io_uring (425 to 427). For each program or library this looks for the number in the
register a system call takes it from, in front of the call itself (svc) or of the C
library's syscall(), and for the names in its text. It also lists what is packed and
can't be read.
"""
import mmap
import os
import re
import struct
import sys

CALLS64 = {280: "bpf", 425: "io_uring_setup", 426: "io_uring_enter", 427: "io_uring_register"}
CALLS32 = {386: "bpf", 425: "io_uring_setup", 426: "io_uring_enter", 427: "io_uring_register"}
TEXT = re.compile(rb"io_uring[a-z_]*|liburing[.\w]*|\bbpf\(|bpf_prog_load|libbpf[.\w]*|/sys/fs/bpf|uv__io_uring\w*")
PACKED = (".squashfs", ".zip", ".7z", ".tar", ".gz", ".xz", ".zst", ".jar", ".pk3", ".img", ".appimage")
NEAR = 10    # instructions between the number and the call


def elf(data):
    """(bits, machine, executable parts, addresses of the pointers to syscall())"""
    if data[:4] != b"\x7fELF" or data[5] != 1 or data[4] not in (1, 2):
        return None
    wide = data[4] == 2
    machine, = struct.unpack_from("<H", data, 18)
    if wide:
        start, = struct.unpack_from("<Q", data, 32)
        size, count = struct.unpack_from("<HH", data, 54)
        rows = [struct.unpack_from("<IIQQQQ", data, start + i * size) for i in range(count)]
        parts = [(kind, flags, off, addr, length) for kind, flags, off, addr, _, length in rows]
    else:
        start, = struct.unpack_from("<I", data, 28)
        size, count = struct.unpack_from("<HH", data, 42)
        rows = [struct.unpack_from("<IIIIIII", data, start + i * size) for i in range(count)]
        parts = [(kind, flags, off, addr, length) for kind, off, addr, _, length, _, flags in rows]

    def place(address):
        for kind, _, off, addr, length in parts:
            if kind == 1 and addr <= address < addr + length:
                return address - addr + off
        return None

    slots = set()
    dynamic = next((p for p in parts if p[0] == 2), None)
    if dynamic:
        step, form = (16, "<QQ") if wide else (8, "<II")
        tags = {}
        for at in range(dynamic[2], dynamic[2] + dynamic[4] - step + 1, step):
            tag, value = struct.unpack_from(form, data, at)
            if not tag:
                break
            tags.setdefault(tag, value)
        strings, symbols = place(tags.get(5, 0)), place(tags.get(6, 0))
        tables = [(tags.get(23), tags.get(2)), (tags.get(7), tags.get(8)), (tags.get(17), tags.get(18))]
        entry = (24, "<QQ") if wide else (8, "<II")
        for table, length in tables:
            at = place(table) if table else None
            if at is None or not length or strings is None or symbols is None:
                continue
            for i in range(length // entry[0]):
                slot, info = struct.unpack_from(entry[1], data, at + i * entry[0])
                symbol = info >> 32 if wide else info >> 8
                name, = struct.unpack_from("<I", data, symbols + symbol * (24 if wide else 16))
                if data[strings + name:strings + name + 8] == b"syscall\0":
                    slots.add(slot)
    return wide, machine, [p[1:] for p in parts if p[0] == 1 and p[1] & 1], slots


def arm64(data, code, slots):
    """Numbers in w8 before svc, or in w0 before a call that ends in syscall()."""
    _, off, addr, length = code
    length &= ~3

    def word(at):
        return struct.unpack_from("<I", data, off + at)[0] if 0 <= at <= length - 4 else 0

    def is_syscall(at):    # a stub: maybe bti, then adrp x16, page; ldr x17, [x16, #low]
        at += 4 * (word(at) == 0xD503245F)
        first, second = word(at), word(at + 4)
        if first & 0x9F00001F != 0x90000010 or second & 0xFFC003FF != 0xF9400211:
            return False
        page = (first >> 5 & 0x7FFFF) << 2 | first >> 29 & 3
        page -= (page & 1 << 20) << 1
        return ((addr + at) & ~0xFFF) + (page << 12) + ((second >> 10 & 0xFFF) << 3) in slots

    for number in CALLS64:
        for register, how in ((8, "svc"), (0, "syscall()")):
            if how != "svc" and not slots:
                continue
            for base in (0x52800000, 0xD2800000):
                form = struct.pack("<I", base | number << 5 | register)
                at = data.find(form, off, off + length)
                while at >= 0:
                    here = at - off
                    if here % 4 == 0:
                        for next in range(here + 4, here + 4 + NEAR * 4, 4):
                            code = word(next)
                            if how == "svc" and code & 0xFFE0001F == 0xD4000001:
                                yield number, how, addr + here
                                break
                            if how != "svc" and code >> 26 in (0x25, 5):    # bl, b
                                jump = code & 0x3FFFFFF
                                if is_syscall(next + (jump - ((jump & 1 << 25) << 1)) * 4):
                                    yield number, how, addr + here
                                break
                    at = data.find(form, at + 1, off + length)


def arm32(data, code, slots):
    """Numbers in r7 before svc; in r0 anywhere, if the program uses syscall() at all."""
    _, off, addr, length = code
    chunk = data[off:off + length]
    for number in CALLS32:
        for register, how in ((7, "svc"), (0, "syscall()")):
            if how != "svc" and not slots:
                continue
            forms = [(struct.pack("<I", 0xE3000000 | (number & 0xF000) << 4 | register << 12 | number & 0xFFF), 4),    # movw
                     (struct.pack("<HH", 0xF240 | number >> 11 << 10 & 0x400 | number >> 12, (number >> 8 & 7) << 12 | register << 8 | number & 255), 2)]
            for form, step in forms:
                at = chunk.find(form)
                while at >= 0:
                    near = chunk[at + 4:at + 4 + NEAR * 4]
                    if at % step == 0 and (how != "svc" or b"\x00\x00\x00\xef" in near or b"\x00\xdf" in near):
                        yield number, how, addr + at
                    at = chunk.find(form, at + 2)


def main(folders):
    seen, count, packed, hits = set(), {}, {}, 0
    for top in folders:
        for folder, _, files in os.walk(top):
            for name in files:
                path = os.path.join(folder, name)
                try:
                    info = os.lstat(path)
                    if not os.path.isfile(path) or os.path.islink(path) or info.st_size < 64 or (info.st_dev, info.st_ino) in seen:
                        continue
                    seen.add((info.st_dev, info.st_ino))
                    if name.lower().endswith(PACKED):
                        packed.setdefault(os.path.splitext(name.lower())[1], []).append((info.st_size, path))
                        continue
                    with open(path, "rb") as file:
                        if file.read(4) != b"\x7fELF":
                            continue
                        with mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
                            what = elf(data)
                            kind = {183: "arm64", 40: "arm32"}.get(what[1], f"machine {what[1]}") if what else "odd"
                            count[kind] = count.get(kind, 0) + 1
                            if kind not in ("arm64", "arm32"):
                                continue
                            found = {(number, how) for code in what[2]
                                     for number, how, _ in (arm64 if kind == "arm64" else arm32)(data, code, what[3])}
                            words = sorted({m[0].decode() for m in TEXT.finditer(data)})[:12]
                            names = CALLS64 if kind == "arm64" else CALLS32
                            if found or words:
                                hits += 1
                                calls = " ".join(sorted(f"{names[n]}:{how}" for n, how in found)) or "-"
                                print(f"{kind}\t{calls}\t{' '.join(words) or '-'}\t{path}", flush=True)
                except (OSError, ValueError, struct.error, IndexError) as error:
                    print(f"unread\t{type(error).__name__}\t{error}\t{path}", flush=True)
    for kind, rows in sorted(packed.items()):
        rows.sort(reverse=True)
        print(f"packed\t{kind}\t{len(rows)} files\t{' '.join(path for size, path in rows[:40] if size > 1 << 20 and kind in ('.squashfs', '.appimage', '.img'))}")
    print("read", " ".join(f"{kind} {n}" for kind, n in sorted(count.items())), "hits", hits)


if __name__ == "__main__":
    main(sys.argv[1:] or sys.exit(__doc__))
