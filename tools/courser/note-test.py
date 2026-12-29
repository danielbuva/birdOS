#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure solid note-line ink separately in the actual hosted Courser panel."""
import argparse
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import tempfile

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("text_review", ROOT / "tools/cloud/theme-text-review.py")
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)

WIDTH, HEIGHT = 304, 284
PANEL_X, PANEL_Y = 416, 156


def instrument(work, source):
    header = work / "launcher/courser/courser.h"
    text = header.read_text()
    anchor = "static inline void cr_dot(int x, int y, u32 tone, u32 share) {"
    assert text.count(anchor) == 1
    text = text.replace(anchor, """
static int test_note_line = -1;
static u8 test_note_ink[3][CPANEL * (CBODY - CLOC)];
""" + anchor)
    mark = "    *out = share >= 256U ? tone : cr_mix(*out, tone, share);"
    assert text.count(mark) == 1
    text = text.replace(mark, mark + """
    if (test_note_line >= 0 && tone == CSOFT && share && *out == CSOFT &&
        x >= 0 && x < CPANEL && y >= 0 && y < CBODY - CLOC)
        test_note_ink[test_note_line][y * CPANEL + x] = 1U;
""")
    start = text.index("static int cr_wrapped(")
    end = text.index("/* ---- words ---- */", start)
    wrapped = text[start:end]
    wrapped = wrapped.replace("    int used = 0;", """    int used = 0;
    int test_note = font == &cr_small && gap == 20 && tone == CSOFT;
    if (test_note) for (u32 i = 0U; i < sizeof(test_note_ink); i++)
        ((u8 *)test_note_ink)[i] = 0U;""")
    wrapped, count = re.subn(r"(        \(void\)cr_text\(font, x, y[^;]+;)", r"        if (test_note) test_note_line = used;\n\1\n        test_note_line = -1;", wrapped)
    assert count == 1
    header.write_text(text[:start] + wrapped + text[end:])
    film = source.read_text()
    film = film.replace("static void audit_route(const char *name) {",
                        """static void audit_route(const char *name) {
    memset(test_note_ink, 0, sizeof(test_note_ink));
    cr_forget();""")
    film = film.replace("static void audit_checkpoint(void) {",
                        """static void audit_checkpoint(void) {
    const char *path = getenv("COUR_NOTE_MASK");
    FILE *mask = fopen(path, "ab");
    if (!mask || fwrite(test_note_ink, 1, sizeof(test_note_ink), mask) != sizeof(test_note_ink) || fclose(mask)) exit(6);
""")
    source.write_text(film)


def check_images(output, raw, routes):
    units = WIDTH * HEIGHT
    assert len(raw) == len(routes) * 3 * units
    pairs, intersections = 0, []
    for n, route in enumerate(routes):
        lines = [set(i for i, value in enumerate(raw[(n * 3 + line) * units:(n * 3 + line + 1) * units]) if value)
                 for line in range(3)]
        active = [line for line in lines if line]
        if len(active) < 2:
            continue
        pairs += len(active) - 1
        union = set.union(*active)
        image = Image.open(output / (route + ".png")).convert("RGB")
        top = min(union) // WIDTH
        bottom = max(union) // WIDTH + 1
        actual = {y * WIDTH + x for y in range(top, bottom) for x in range(22, WIDTH - 22)
                  if image.getpixel((PANEL_X + x, PANEL_Y + y)) == (91, 96, 107)}
        assert actual == union, f"{route}: note-mask union differs from pictured solid ink: extra {len(actual-union)} missing {len(union-actual)}"
        for i in range(len(active) - 1):
            hit = active[i] & active[i + 1]
            if hit:
                intersections.append((route, i, len(hit)))
    return pairs, intersections


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true", help="record existing collisions without enforcing the regression")
    parser.add_argument("--output", type=Path, help="keep disposable native captures")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="bird-courser-note-") as tmp:
        work = Path(tmp)
        languages, expected, choices, _, _, release, preview, hdr = review.language_files(ROOT, work)
        source = review.adapter(ROOT, work, hdr)
        instrument(work, source)
        exe = work / "film"
        subprocess.run([os.environ.get("CC", "clang"), "-std=gnu11", "-O0", "-w",
                        '-DBIRD_LOOK="courser/look.h"', "-o", str(exe), str(source)],
                       check=True, timeout=180)
        base = work / "base"
        review.make_card(ROOT, base, "courser", release)
        routes = ["home", "home-long", "play", "systems", "long-game", "long-folder", "long-media", "manage"]
        routes += ["settings-" + str(page) for page in review.settings_pages(ROOT)]
        pairs, failures = 0, []
        for lang in ("ru", "zh", "ja", "ko"):
            output = (args.output or work) / lang
            temp = work / ("run-" + lang)
            temp.mkdir()
            path = work / (lang + ".mask")
            os.environ["COUR_NOTE_MASK"] = str(path)
            row = review.run_one(exe, base, temp, "courser", lang, languages[lang], routes,
                                 output, expected[lang], choices[lang], preview)
            assert len(row.get("captures", [])) == len(routes), (lang, row)
            raw = path.read_bytes()
            if args.output:
                (output / "mask.bin").write_bytes(raw)
            total, hits = check_images(output, raw, routes)
            pairs += total
            failures += [(lang, *hit) for hit in hits]
            print(lang, total, hits, flush=True)
        assert pairs > 0, "no multiline wide note states"
        print("Courser solid note line pairs:", pairs, "intersections:", failures)
        if not args.report:
            assert not failures, "adjacent note lines overlap"


if __name__ == "__main__":
    main()
