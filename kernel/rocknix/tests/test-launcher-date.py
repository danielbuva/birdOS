#!/usr/bin/env python3
"""The independent date table through the real menu reader."""
import pathlib
import runpy
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
CC = shutil.which("clang") or shutil.which("gcc") or shutil.which("cc")
if not CC:
    print("SKIP: needs a native GNU C11 compiler for the actual menu reader")
    sys.exit(77)
menu = runpy.run_path(str(ROOT / "generate-launcher-menu.py"))
home, settings, words = menu["parse"](menu["SOURCE"].read_text())
order = menu["live"](home, settings)
english = menu["texts"](order, settings, words)
key = menu["keys"](menu["slots"](order, settings, words), english)
languages = menu["all_languages"](order, settings, words)
source = (ROOT / "launcher/date-text.tsv").read_text().splitlines()
date_words = {}
for line in source:
    if line and not line.startswith("#"):
        code, _, year, day, *groups = line.split("\t")
        date_words[code] = [year, day, *(word for group in groups for word in group.split("|"))]
expected = {
    "es": ("24 DE DICIEMBRE DE 2026", "24 DIC", "JUE 24 DIC", "JUE 24/12"),
    "pt": ("24 DE DEZEMBRO DE 2026", "24 DE DEZ.", "QUI. 24 DE DEZ.", "QUI. 24/12"),
    "fr": ("24 DÉCEMBRE 2026", "24 DÉC.", "JEU. 24 DÉC.", "JEU. 24/12"),
    "de": ("24. DEZEMBER 2026", "24. DEZ.", "DO. 24. DEZ.", "DO. 24.12."),
    "it": ("24 DICEMBRE 2026", "24 DIC", "GIO 24 DIC", "GIO 24/12"),
    "ru": ("24 ДЕКАБРЯ 2026 Г.", "24 ДЕК.", "ЧТ 24 ДЕК.", "ЧТ 24.12"),
    "zh": ("2026年12月24日", "12月24日", "12月24日周四", "12/24周四"),
    "ja": ("2026年12月24日", "12月24日", "12月24日(木)", "12/24(木)"),
    "ko": ("2026년 12월 24일", "12월 24일", "12월 24일 (목)", "12. 24. (목)"),
}

# The oracle uses the original locale words and their actual generated glyph
# codes, independently of the C formatter and its order.
def encode(own, value):
    words = [menu["shaped"](s).translate(menu["MARKS"]) for s in own]
    used = dict.fromkeys(c for s in words for c in s if ord(c) > 127)
    narrow = [c for c in used if not menu["wide"](c)]
    broad = [c for c in used if menu["wide"](c)]
    code = {c: bytes([i + 1]) for i, c in enumerate(narrow)}
    code.update((c, bytes([len(narrow) + 1 + i // 128, 128 + i % 128]))
                for i, c in enumerate(broad))
    value = value.translate(menu["LOOKALIKE"]).translate(menu["MARKS"])
    return b"".join(code.get(c) or c.encode("ascii") for c in value).hex()


with tempfile.TemporaryDirectory(prefix="bird-date-") as d:
    root = pathlib.Path(d)
    runner = root / "date"
    subprocess.run([CC, "-O0", "-std=gnu11", "-w", "-I", ROOT / "launcher",
                    ROOT / "kernel/rocknix/tests/launcher-date-host.c", "-o", runner],
                   check=True, timeout=60)
    subprocess.run([sys.executable, ROOT / "tools/generate-date-text.py", "--check"], check=True)
    langdir = root / "storage/bird-data/Bird/languages"
    langdir.mkdir(parents=True)
    for choice, (lang, own) in enumerate(languages.items(), 1):
        (langdir / f"{lang}.birdlang").write_bytes(menu["language_file"](key, own, menu["screen_words"](lang)))
        result = subprocess.run([runner, root, str(choice)], check=True, text=True,
                                capture_output=True, timeout=30)
        assert result.stdout.splitlines() == [encode(date_words[lang], s) for s in expected[lang]], (lang, result.stdout)
print("ok - standalone locale dates, restored menu glyph context and English fallback")
