#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Put function names into a kernel message from a kernel built without KALLSYMS.

    kernel-names.py NAMES [LOG ...]    or the log on standard input
    kernel-names.py --modules FOLDER   write modules.map for a build's modules

NAMES is the folder names-bNUMBER that release.sh puts beside a signed build, or
one System.map. A LOG may be a folder of Bird/log/crash. The address stays, and the
name follows in brackets:

    pc : 0xffff800080123456 [vfs_read+0x56]
    lr : 0xffff80007a001234 [hid+0x1234 hid_input_report+0x1c]

Modules are placed anew at each start. The kernel itself says which one an address
lies in and how far from the start of its code, and modules.map knows the rest.

The names are only right for the build that crashed. Bird/log/last-restart.txt and
the crash folder's summary name it in the line "before". The line "birdOS" is the
build that started after it. The log's "Linux version" can't tell two builds apart,
its date is fixed. NAMES/build.txt says whose names these are, and a log that names
another build is refused.
"""
import bisect
from pathlib import Path
import re
import struct
import sys

ADDRESS = re.compile(r"(?<![0-9a-fA-F])(?:0x)?(ffff[0-9a-f]{12})(?![0-9a-fA-F])(?! \[\w+(?: init)?\+0x)")
PLACE = re.compile(r"\[(\w+)( init)?\+0x([0-9a-f]+)\]")
BEFORE = re.compile(r"^before (?:running|clean) .*$", re.M)
RELEASE = re.compile(r"\bv\d+\.\d+\.\d+(?:-[a-z]+\.\d+)?-i[0-9a-f]{7,40}\b")
CODE, INIT = 6, "init"    # SHF_ALLOC | SHF_EXECINSTR


def read_map(text):
    rows = [line.split() for line in text.splitlines()]
    rows = sorted((int(a, 16), name) for a, kind, name in rows
                  if kind in "tTwW" and not name.startswith("$"))    # code, without the assembler's marks
    end = next((int(line.split()[0], 16) for line in text.splitlines() if line.endswith(" _einittext")), None)
    if not rows or end is None:
        raise ValueError("this is no System.map of an arm64 kernel")
    return [a for a, _ in rows], [n for _, n in rows], end


def module_code(data):
    """(part, offset from the start of its code, name) of a module's functions, "" at the end of each part.

    Linux lays the sections with code one after the other, in the file's order, and those whose
    name begins with .init elsewhere (kernel/module/main.c, layout_sections). Two things may move
    what follows the first section, so only that one is listed: erratum 843419 can raise a
    section's alignment, and the jump table's size is known only when the module is loaded."""
    if data[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<HH", data, 16) != (1, 183):
        raise ValueError("this is no arm64 module")
    start, = struct.unpack_from("<Q", data, 40)
    size, count, names = struct.unpack_from("<HHH", data, 58)
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, start + i * size) for i in range(count)]

    def text(table, at):
        begin = sections[table][4] + at
        return data[begin:data.index(b"\0", begin)].decode()

    first = {}
    for i, (name, _kind, flags, *_rest) in enumerate(sections):
        part = INIT if text(names, name).startswith(".init") else ""
        if flags & CODE == CODE and sections[i][5]:
            first.setdefault(part, i)
    symbols = next((s for s in sections if s[1] == 2), None)
    if symbols is None:
        raise ValueError("the module has no symbol table")
    rows = []
    for part, index in first.items():
        found = {}
        for at in range(symbols[4], symbols[4] + symbols[5], 24):
            name, info, _other, section, value, _size = struct.unpack_from("<IBBHQQ", data, at)
            if section == index and info & 15 in (0, 2):    # functions, and labels of assembly
                name = text(symbols[6], name)
                if name and name[0] not in "$.":
                    # A function's own name goes before a label or an alias at the same place.
                    found[value] = min(found.get(value, (9, "")), ((info & 15 != 2) + 2 * (name in ("init_module", "cleanup_module")), name))
        rows += [(part, value, name) for value, (_, name) in sorted(found.items())]
        rows.append((part, sections[index][5], ""))
    return rows


def write_modules(folder):
    lines = []
    for path in sorted(Path(folder).rglob("*.ko")):
        module = path.stem.replace("-", "_")
        try:
            rows = module_code(path.read_bytes())
        except (ValueError, struct.error) as error:
            raise SystemExit(f"{path}: {error}")
        lines += [f"{module}{' ' + part if part else ''}\t{offset:x}\t{name}" for part, offset, name in rows]
    if not lines:
        raise SystemExit(f"{folder} has no modules")
    return "\n".join(lines) + "\n"


def read_modules(text):
    modules = {}
    for line in text.splitlines():
        place, offset, name = line.split("\t")
        starts, names = modules.setdefault(place, ([], []))
        starts.append(int(offset, 16))
        names.append(name)
    return modules


def name(text, table, modules={}):
    starts, names, end = table

    def one(match):
        address = int(match[1], 16)
        i = bisect.bisect_right(starts, address) - 1
        if i < 0 or address >= end:
            return match[0]
        return f"{match[0]} [{names[i]}+{address - starts[i]:#x}]"

    def in_module(match):
        places, functions = modules.get(match[1] + (match[2] or ""), ([], []))
        offset = int(match[3], 16)
        i = bisect.bisect_right(places, offset) - 1
        if i < 0 or not functions[i]:
            return match[0]
        return f"{match[0][:-1]} {functions[i]}+{offset - places[i]:#x}]"
    return ADDRESS.sub(one, PLACE.sub(in_module, text))


def main(arguments):
    if arguments[:1] == ["--modules"] and len(arguments) == 2:
        sys.stdout.write(write_modules(arguments[1]))
        return
    if not arguments or arguments[0].startswith("-"):
        sys.exit(__doc__)
    where, build, modules = Path(arguments[0]), "", {}
    if where.is_dir():
        modules = read_modules((where / "modules.map").read_text())
        build = (where / "build.txt").read_text() if (where / "build.txt").is_file() else ""
        where = where / "System.map"
    table = read_map(where.read_text())
    files = []
    for path in map(Path, arguments[1:]):
        files += sorted(path.iterdir()) if path.is_dir() else [path]
    logs = [path.read_text(errors="replace") for path in files] or [sys.stdin.read()]
    text = "\n".join(logs)
    said, ours = set(RELEASE.findall("\n".join(BEFORE.findall(text)) or text)), set(RELEASE.findall(build))
    if said and ours and not said & ours:
        sys.exit(f"these names are of {' '.join(ours)}, the log is of {' '.join(sorted(said))}")
    for log in logs:
        sys.stdout.write(name(log, table, modules))


if __name__ == "__main__":
    main(sys.argv[1:])
