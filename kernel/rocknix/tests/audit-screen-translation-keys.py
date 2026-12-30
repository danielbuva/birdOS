#!/usr/bin/env python3
"""E10: conservative source-only screen key census; never removes translations.

Direct argument literals are high-confidence candidates. Indirect tables,
dynamic templates, generated text, and aliases require separate review.
"""
import argparse
import ast
import collections
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[3]
LANGS = "de es fr it ja ko pt ru zh".split()
DIR = "launcher/screen-text"
# Positions in known translating calls. The scanner will not treat arbitrary
# quoted code, paths, user text, or comments as required UI translation keys.
ARGS = {"kit_page": (0,), "kit_status": (0,), "kit_help": (0,), "kit_word": (0,),
        "words_of": (0,), "kit_message": (0, 1), "kit_confirm": (0, 1, 2, 3),
        "kit_choose_rows": (0, 1), "kit_text": (4,), "kit_text_cut": (5,),
        "kit_text_wrap": (5,), "kit_text_wrap_spacing": (6,)}
TOKEN = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|/\*.*?\*/|//[^\n]*|[()]|,', re.S)
CALL = re.compile(r"\b(" + "|".join(ARGS) + r")\s*\(")
STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"')
COMMENTS = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|/\*.*?\*/|//[^\n]*', re.S)


def strip_comments(s):
    return COMMENTS.sub(lambda m: "".join("\n" if c=="\n" else " " for c in m[0])
                        if m[0].startswith(("//", "/*")) else m[0], s)


def args(s, start):
    depth, last, fields = 1, start, []
    for m in TOKEN.finditer(s, start):
        token = m[0]
        if token == "(":
            depth += 1
        elif token == ")":
            depth -= 1
            if not depth:
                fields.append(s[last:m.start()])
                return fields
        elif token == "," and depth == 1:
            fields.append(s[last:m.start()])
            last = m.end()
    return []


def literal(s):
    strings = list(STRING.finditer(s))
    if not strings or STRING.sub("", s).strip():
        return None
    try:
        return "".join(ast.literal_eval(m[0]) for m in strings)
    except (ValueError, SyntaxError):
        return None


def lines(s):
    return [l for l in s.splitlines() if l and not l.startswith("#")]


def keys(s):
    return {l.split("\t", 1)[0] for l in lines(s) if "\t" in l}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ref", help="read tracked files at this existing local Git ref")
    cli = p.parse_args()
    if cli.ref:
        ref = subprocess.check_output(["git", "rev-parse", "--verify", cli.ref+"^{commit}"],
                                      cwd=ROOT, text=True).strip()
        names = subprocess.check_output(["git","ls-tree","-r","--name-only",ref],
                                        cwd=ROOT,text=True).splitlines()
        def read(path):
            return subprocess.check_output(["git","show",f"{ref}:{path}"],cwd=ROOT).decode("utf-8","replace")
    else:
        ref = "checkout"
        names = subprocess.check_output(["git","ls-files"],cwd=ROOT,text=True).splitlines()
        def read(path):
            return (ROOT/path).read_text(encoding="utf-8",errors="replace")
    dictionaries = {lang: keys(read(f"{DIR}/{lang}.tsv")) for lang in LANGS}
    menu_dicts = {lang: keys(read(f"launcher/menu-text/{lang}.tsv")) for lang in LANGS}
    common = set(lines(read(f"{DIR}/same.txt")))
    page_keys = set(lines(read(f"{DIR}/pages.txt")))
    catalog = set.union(*dictionaries.values())
    direct = collections.defaultdict(set)
    # Whole-source occurrence check is intentionally broad: this makes
    # "unseen" a candidate list only, not proof of unused code.
    corpus = [read(f"{DIR}/pages.txt"), read("launcher/menu.tsv")]
    for path in names:
        if not path.startswith(("apps/","launcher/","tools/system/","kernel/rocknix/stock-root/","kernel/rocknix/provision/")):
            continue
        if path.startswith(("launcher/screen-text/","launcher/menu-text/")):
            continue
        if Path(path).suffix not in (".c",".h",".cpp",".py",".sh",".tsv",".txt"):
            continue
        if path.endswith(".generated.h") or "/tests/" in path:
            continue
        raw = read(path)
        corpus.append(raw)
        if Path(path).suffix not in (".c",".h",".cpp"):
            continue
        s = strip_comments(raw)
        for m in CALL.finditer(s):
            fields = args(s,m.end())
            for n in ARGS[m[1]]:
                if n >= len(fields):
                    continue
                k = literal(fields[n])
                if k and k not in common and k.strip():
                    direct[k].add(f"{path}:{s.count(chr(10),0,m.start())+1}")
    print(f"Snapshot: {ref}")
    for label, dicts in (("screen", dictionaries), ("menu", menu_dicts)):
        union=set.union(*dicts.values())
        print(f"{label} union {len(union)}")
        for lang, values in dicts.items():
            print(f"  {lang}: {len(values)} keys, {len(union-values)} absent from union")
    all_required = set(direct) | (page_keys-common)
    print(f"High-confidence direct literal candidates: {len(direct)}; declared page phrases: {len(page_keys)}; exact same-text exceptions: {len(common)}")
    missing = [(k, ",".join(l for l in LANGS if k not in dictionaries[l]))
               for k in sorted(all_required) if any(k not in dictionaries[l] for l in LANGS)]
    print(f"Missing-language candidate keys: {len(missing)}")
    for k,langs in missing:
        print(f"MISSING\t{langs}\t{k!r}\t{', '.join(sorted(direct.get(k,{'pages.txt'}))[:3])}")
    # Presence by exact source substring includes dynamic tables and app manifests
    # but cannot prove use; split/escaped/constructed strings may not be found.
    joined="\n".join(corpus)
    unused=[k for k in sorted(catalog) if k not in direct and k not in page_keys and k not in joined]
    print(f"No exact occurrence candidates (not proven unused): {len(unused)}")
    for k in unused:
        print(f"UNSEEN\t{k!r}")


if __name__ == "__main__":
    main()
