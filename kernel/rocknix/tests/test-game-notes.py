#!/usr/bin/env python3
"""Notes pinned to a game (apps/notes): written with the buttons or by a phone,
kept through every change, only read while the menu is locked. The screen is a
file and the phone is a stand-in for "bird-phone form"."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
CC = os.environ.get("CC") or shutil.which("clang") or shutil.which("cc")
checks = 0


def check(what, true):
    global checks
    if not true:
        sys.exit(f"FAIL - {what}")
    checks += 1


def until(test, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return True
        time.sleep(0.02)
    return False


def main():
    if sys.platform != "linux":
        print("SKIP: the app kit is Linux's")
        sys.exit(77)
    if not CC:
        print("SKIP: no C compiler")
        sys.exit(77)
    sys.path.insert(0, str(ROOT / "apps/kit"))
    from try_app import App
    with tempfile.TemporaryDirectory(prefix="bird-notes.") as temporary:
        temporary = Path(temporary)
        program = temporary / "bird-notes"
        subprocess.run([CC, "-std=gnu11", "-O1", "-g", "-Wall", "-Wextra", "-Werror", f"-I{ROOT}/apps/kit",
                        f"-I{ROOT}/tools/phone", "-o", program,
                        *(ROOT / p for p in ("apps/notes/notes-main.c", "apps/notes/notes.c",
                                             "apps/kit/bird-kit.c", "apps/kit/qrcodegen.c"))], check=True)
        phone = temporary / "phone"
        phone.write_text(f"""#!/bin/sh
[ "$1" = form ] && cp "$2" {temporary}/form
[ -e {temporary}/no-wifi ] && exit 78
echo 'page 192.168.1.7 ABCD2345 locked'
[ -e {temporary}/answer ] || {{ cat >/dev/null; echo gone >{temporary}/left; exit 1; }}
echo phone
printf 'answers\\nnote\\t  Key is behind the waterfall  \\n'
[ -e {temporary}/two ] && printf 'answers\\nnote\\tBomb the left wall\\n'
""")
        phone.chmod(0o755)
        notes, lock = temporary / "notes", temporary / "lock"
        env = {"BIRD_NOTES": str(notes), "BIRD_PHONE": str(phone), "BIRD_LOCK": str(lock),
               "BIRD_NOTES_FORM": str(temporary / "form-file")}
        game = "/storage/roms/GB/Zelda (USA).zip#Zelda.gb"
        saved = notes / "GB/Zelda (USA).txt"

        def has(path=game):
            return subprocess.run([program, path, "has"], env={**os.environ, **env}).returncode == 0

        def run(*buttons, path=game, shot=None):
            """Presses the buttons; the status, 124 while it is still open."""
            app = App([str(program), path], env=env)
            app.settle(0.3)
            for button in buttons:
                if button == "wait":
                    time.sleep(1)
                else:
                    app.press(button, settle=0.15)
            if shot:
                time.sleep(0.3)
                app.shot(shot)
            return app.end(0.5)

        shots = os.environ.get("SHOTS")
        check("no note yet", not has())
        check("B goes back to the menu", run("b") == 0)
        check("Menu goes back to the game", run("menu") == 3)
        check("looking writes nothing", not notes.exists())

        # A letter typed on the pad keyboard, then START finishes.
        check("typing", run("a", "a", "a", "start", "b") == 0)
        check("the note is on the card", saved.is_file() and saved.read_text().count("\n") == 1)
        first = saved.read_text()
        check("two letters", len(first.strip()) == 2)
        check("found by another ending", has("/storage/roms/GB/Zelda (USA).gb"))
        check("not by another game", not has("/storage/roms/GB/Zelda II.gb"))

        (temporary / "answer").touch()
        check("from a phone", run("down", "a", "wait", "b") == 0)
        check("added after the first, trimmed",
              saved.read_text() == first + "Key is behind the waterfall\n")
        check("the form asks for one line", "text\tnote\t" in (temporary / "form").read_text())
        check("the form is removed", not (temporary / "form-file").exists())

        check("the form takes more than one", "again\t1" in (temporary / "form").read_text())
        (temporary / "two").touch()
        before = saved.read_text()
        check("two from one scan", run("down", "a", "wait", "b") == 0 and
              saved.read_text() == before + "Key is behind the waterfall\nBomb the left wall\n")
        saved.write_text(before)
        (temporary / "two").unlink()

        (temporary / "answer").unlink()
        check("leaving the code screen", run("down", "a", "wait", "b", "wait", "b") == 0)
        check("the phone's side is told", until((temporary / "left").exists))
        check("and nothing changes", saved.read_text().count("\n") == 2)
        (temporary / "no-wifi").touch()
        check("no saved network", run("down", "a", "wait", "a", "b", shot=shots and f"{shots}/no-network.png") == 0)
        (temporary / "no-wifi").unlink()

        lock.touch()
        before = saved.read_text()
        check("locked: Y and A change nothing", run("y", "a", "a", "y", "a", "b", "b") == 0 and saved.read_text() == before)
        env["BIRD_LOCK"] = str(lock / "mode")
        check("lock lookup failed", run("y", "a", "a", "y", "a", "b", "b") == 0 and saved.read_text() == before)
        env["BIRD_LOCK"] = str(lock)
        lock.unlink()

        saved.write_text("x" * 700 + "\n")
        check("a line too long is never cut", run("down", "down", "y", "a", "b") == 0 and saved.read_text() == "x" * 700 + "\n")

        def read_first(text):
            saved.write_bytes(text)
            app = App([str(program), game], env=env)
            app.settle(0.3)
            pixels = app.pixels()
            for key in ("down", "down", "a"):
                app.press(key, settle=0.15)
            full = app.pixels()
            app.press("b")
            app.press("b")
            check("the list and the first note appeared", app.end() == 0 and any(pixels) and pixels != full)
            return pixels, full

        # A long line crosses several read boundaries. Its last letter
        # straddles the 480-byte limit, and the last note has no newline.
        prefix = b"x" * 479
        check("the list still shows the same two notes",
              read_first(b" " * 16384 + prefix + "é".encode() + b"\r\nNext") ==
              read_first(prefix + b"\nNext\n"))
        excess = "Line\n" * 64 + "Extra"
        saved.write_text(excess)
        check("a 65th note protects the file",
              run("down", "down", "y", "a", "b") == 0 and saved.read_text() == excess)
        saved.unlink()
        os.mkfifo(saved)
        check("an unreadable note gives a message and returns", run("a") == 0)
        saved.unlink()
        saved.write_text(before)

        if shots:
            run(shot=f"{shots}/notes-list.png")
            run("a", shot=f"{shots}/notes-keyboard.png")
            run("down", "down", "down", "a", shot=f"{shots}/note.png")
            run("down", "a", shot=f"{shots}/note-phone.png")

        # Delete both: Y, then A on "DELETE". The file goes with the last.
        check("deleting one", run("down", "down", "y", "a", "b") == 0 and saved.read_text() == "Key is behind the waterfall\n")
        check("deleting the last", run("down", "down", "y", "a", "b") == 0 and not saved.exists())
        check("gone for the menu", not has())
    print(f"game notes: ok ({checks} checks)")


if __name__ == "__main__":
    main()
