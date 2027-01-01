#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the code in the optional game launch patches without a GPU."""
from pathlib import Path
import os
import subprocess
import tempfile

repo = Path(__file__).resolve().parents[3]
recipe = repo / "tools/system"
checks = repo / "tools/a53/first-picture"


def postimage(patch):
    """Keep additions and context. The patches carry each tested function whole."""
    return "\n".join(line[1:] if not line or (line.startswith((" ", "+")) and not line.startswith("+++ "))
                     else "@@" for line in patch.read_text().splitlines()
                     if not line.startswith("-")) + "\n"


def section(text, first, last=None):
    start = text.index("\n" + first) + 1
    end = text.index("\n}", text.index(last or first, start)) + 2
    assert "\n@@" not in text[start:end], first
    return text[start:end] + "\n"


def check(folder, name, code):
    (folder / (name + ".inc")).write_text(code)
    binary = folder / name
    command = [os.environ.get("CC", "cc"), "-std=gnu11", "-O2", "-Wall", "-Wextra",
               "-Werror", "-I", str(folder), str(checks / f"check-{name}.c"), "-o", str(binary)]
    if name in ("workers", "pages"):
        command.append("-pthread")
    subprocess.run(command, check=True)
    if name == "pages":
        for case in ("ari64", "no-thread", "no-pages", "classic", "pure", "cached"):
            subprocess.run([binary, case], check=True)
    else:
        subprocess.run([binary], check=True)


def main():
    ra = postimage(recipe / "bird-game-launch.patch")
    n64 = postimage(recipe / "parallel-first.patch")
    pages = postimage(recipe / "parallel-map.patch")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        check(folder, "display", section(ra, "static bool bird_same_mode(") +
              section(ra, "static bool bird_menu_buffer(") +
              section(ra, "static bool gfx_ctx_drm_wait_flip(") +
              section(ra, "static bool gfx_ctx_drm_queue_flip("))
        check(folder, "workers", section(ra, "#define BIRD_PANEL_CARD", "static bool bird_take_gbm(") +
              section(ra, "static pthread_t bird_sound_thread;", "void bird_end_sound("))
        check(folder, "clear", section(ra, "static bool bird_use_clear("))
        check(folder, "pages", section(pages, "static void *bird_prepare_map(", "static void bird_poweron("))
        check(folder, "tables", section(n64, "void init_blocks(") + section(n64, "void poweron_tlb("))


if __name__ == "__main__":
    main()
