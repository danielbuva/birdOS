# SPDX-License-Identifier: GPL-2.0-or-later
"""Every theme's copy of the Clock file's reader, taken out of launcher/ and run on damaged files (clock.c).

  python3 -B tools/damaged/looks/clock.py [COUNT [SEED [CASE]]]"""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host  # noqa: E402

FUNCTION = re.compile(r"^static[^\n;]*\([^;{]*\)\s*\{\n.*?^\}\n", re.M | re.S)


def copies():
    """[(file, function's text, its name, the zone's variable)] of every theme that names the file."""
    found = []
    for path in sorted((host.ROOT / "launcher").glob("*/*.h")):
        text = path.read_text()
        count = 0 if ".generated." in path.name else text.count("clock/clock.tsv")
        here = [f for f in FUNCTION.findall(text) if "clock/clock.tsv" in f] if count else []
        if len(here) != count:
            sys.exit(f"{path}: {len(here)} functions of {count} readers were found")
        for body in here:
            name = re.search(r"(\w+)\(void\)", body)[1]
            zone = re.search(r"(\w+(?:\.zone)?)\[\w+\] = (?:line|zone)\[", body)[1]
            zone = zone if zone != "zone" else re.search(r"(\w+\.zone)\[i\] = zone\[i\]", body)[1]
            state = zone.split(".")[0]
            kept = re.search(rf"^static (?:struct (?:\w+ )?\{{(?:(?!^static).)*?\}} {state};|char {state}\[64\];)", text, re.M | re.S)
            if not kept:
                sys.exit(f"{path}: no {state}")
            found.append((path, kept[0], body, name, zone, state))
    return found


def source():
    out, table = [], []
    for path, kept, body, name, zone, state in copies():
        # Lifelist reads two more files there; look.c has those.
        body = re.sub(r"ll_read_lines\(([^;]*), \w+\);", r"read_lines(\1, NULL);", body).replace("ll_loaded = 1;", "")
        body = re.sub(r"ll_count_system = \w+;", "", body)
        extra = "static struct { u8 known; u64 size, free; } kes_card;\n" if "kes_card" in body else ""
        out.append(f"/* {path.parent.name}/{path.name} */\n{extra}{kept}\n{body}\n")
        table.append(f'    {{"{path.parent.name}", (void (*)(void)){name}, {zone}, &{state}, sizeof({state})}},\n')
    defines = sorted({word for text in out for word in re.findall(r"\b[A-Z]{2}_ZONE_CACHE\b", text)})
    return ("".join(f'#define {word} "/run"\n' for word in defines) + "".join(out)
            + "static const struct { const char *name; void (*read)(void); const char *zone; void *state; size_t size; } copies[] = {\n"
            + "".join(table) + "};\n"), len(table)


def run(count, *more):
    host.apps.ready()
    with tempfile.TemporaryDirectory() as work:
        text, many = source()
        Path(work, "copies.h").write_text(text)
        program = Path(work, "clock")
        subprocess.run([host.apps.compiler(), "-std=gnu11", "-O1", "-g1", "-w", "-funsigned-char", "-fsanitize=address,undefined",
                        "-fno-sanitize=function", "-fno-sanitize-recover=all", host.apps.UNWRITTEN, "-D_GNU_SOURCE", "-I", work,
                        "-Wl," + ",".join("--wrap=" + call for call in host.apps.CALLS), "-o", program,
                        host.HERE / "clock.c"], check=True)
        return f"{many} readers of the clock's file, {host.apps.run(program, count, *more)}"


if __name__ == "__main__":
    print(run(*(sys.argv[1:] or ["1000"])))
