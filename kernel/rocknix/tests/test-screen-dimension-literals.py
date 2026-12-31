#!/usr/bin/env python3
"""V6: keep new literal panel dimensions visible in code review.

A 720/640/480 token may be an intentional art reference, a buffer length,
a time or a scale constant. This conservative lexical gate retains today's
occurrences and asks for review of any additional ones; it never rewrites art.
"""
from collections import Counter
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
TREES = ("apps", "launcher", "tools/system")
SKIP_EXACT = {"apps/guide/guide-font.h"}  # generated font data
LEX = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', re.S)
DIM = re.compile(r"(?<![\w.])(?:720|640|480)(?:[uUlL]{1,3}|\.0*[fFlL]?)?(?![\w.])")
TOKEN = re.compile(r"\w+|[^\s\w]")


def occurrences(source):
    # Remove prose and literals but retain a placeholder for string tokens.
    # Keep line boundaries and normalize token spacing (no line numbers).
    def mask(match):
        token = match.group()
        return (' STR ' if token[0] in {'"', "'"} else " ") + "\n" * token.count("\n")
    code = LEX.sub(mask, source)
    return Counter(" ".join(TOKEN.findall(line)) for line in code.splitlines()
                   for _ in DIM.finditer(line))


def inventory():
    names = subprocess.check_output(["git", "ls-files", "-z", *TREES],
                                    cwd=ROOT).decode().split("\0")
    result = Counter()
    for name in names:
        p = Path(name)
        if (p.suffix not in {".c", ".h"} or name in SKIP_EXACT
                or ".generated." in name or "/guest/" in name or "/disc/" in name
                or p.name.startswith(("check-", "test-", "ps-test-"))):
            continue
        for snippet, count in occurrences((ROOT / p).read_text(errors="replace")).items():
            result[name, snippet] += count
    return result


def check(old, new):
    return new - old


def main():
    normal = occurrences("int w=720;")
    assert normal == occurrences("  int w = 720 ; /* 640 */")
    assert normal == occurrences('// 480\nint w=720;')
    assert not occurrences('int w=KIT_W, h=KIT_H; char *s="720"; int n=48000+1720+0x480;')
    assert sum(occurrences("int w=720U, h=480L;").values()) == 2
    assert sum(occurrences("double x=640.0;").values()) == 1
    assert check(normal, occurrences("int w=720;\nint w=720;")) == normal
    assert not check(normal, occurrences("int w=KIT_W;"))
    baseline = Counter()
    for line in (HERE / "screen-dimension-literals.tsv").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        name, count, snippet = line.split("\t", 2)
        assert (name, snippet) not in baseline and int(count) > 0
        baseline[name, snippet] = int(count)
    found = inventory()
    new = check(baseline, found)
    assert not new, "Review new panel-size literals (use build dimensions where appropriate):\n" + "\n".join(
        f"{path}: {snippet} ({n} extra)" for (path, snippet), n in sorted(new.items()))
    print(f"PASS {sum(found.values())} reviewed literal occurrences in "
          f"{len({p for p, _ in found})} files; no new dimensions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
