#!/usr/bin/env python3
"""The file browser (apps/files, docs/TRANSFER.md): its jobs on a real folder,
putting downloads in their place, and the screen with its buttons."""
import fcntl
import os
from pathlib import Path
import shutil
import signal
import subprocess
from host_wait import process_read, process_wait
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps/kit"))
from try_app import App  # noqa: E402

CC = os.environ.get("CC", "clang")
passed = 0


def check(what, true):
    global passed
    if not true:
        sys.exit(f"FAIL - {what}")
    passed += 1


def build(out, card, *extra):
    command = [CC, "-std=gnu17", "-O0", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function", f"-I{ROOT}/tools/phone",
               f"-I{ROOT}/apps/kit", f'-DFILES_ROOT="{card}"', f'-DFILES_PYTHON="{sys.executable}"',
               f'-DFILES_UNSAVED="{card.parent}/unsaved-*"', f'-DFILES_SAVES="{card.parent}/saves.lock"', f"{ROOT}/apps/files/files.c",
               f"{ROOT}/apps/kit/bird-kit.c", f"{ROOT}/apps/kit/qrcodegen.c", *extra, "-o", str(out)]
    done = subprocess.run([*command, "-fsanitize=address,undefined", "-fno-sanitize-recover=undefined"], capture_output=True, text=True)
    if done.returncode:
        if "sanitizer" not in done.stderr and "clang_rt" not in done.stderr:
            sys.exit(done.stderr)
        print("skip - no sanitizer runtime on this host")
        subprocess.run(command, check=True)


def main():
    if sys.platform != "linux":
        print("SKIP: the file browser needs Linux")
        sys.exit(77)
    if not shutil.which(CC):
        print(f"SKIP: no {CC} on this host")
        sys.exit(77)
    with tempfile.TemporaryDirectory(prefix="bird-files.") as temporary:
        temporary = Path(temporary)
        card, program = temporary / "card", temporary / "files"
        build(program, card)

        def put(path, data=b"x", time_=1_700_000_000):
            path = card / path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            os.utime(path, (time_, time_))

        def tree(top=""):
            return {p.relative_to(card).as_posix(): p.read_bytes() for p in (card / top).rglob("*") if p.is_file() and "Bird/" not in str(p)}

        def do(*words):
            done = subprocess.run([program, "do", *words], capture_output=True, text=True)
            check(f"{words} leaves no error: {done.stderr}", "Sanitizer" not in done.stderr)
            check(f"{words} leaves nothing half done", not [p for p in (card / "Bird/incoming").iterdir() if p.name != "journal"])
            return done.stdout.splitlines()[-1].partition("\t")[2]

        put("ROMS/GBA/One.gba", b"one")
        put("ROMS/GBA/Set/a.gba", b"a" * 3_000_000)
        put("ROMS/GBA/Set/deep/b.gba", b"b")
        (card / "ROMS/GBA/Set/empty").mkdir()
        save = "Saves/mgba_p2/GBA/One.gba/One.srm"
        put(save, b"new save")
        put(save + ".bird-1", b"old save", 1_600_000_000)
        for top in ("MEDIA/WATCH", "Downloads"):
            (card / top).mkdir(parents=True)

        check("copy", do("copy", "ROMS/GB", "ROMS/GBA/One.gba", "ROMS/GBA/Set") == "")
        check("copied", (card / "ROMS/GB/Set/deep/b.gba").read_bytes() == b"b" and (card / "ROMS/GB/Set/empty").is_dir())
        check("the date came along", int((card / "ROMS/GB/One.gba").stat().st_mtime) == 1_700_000_000)
        do("copy", "ROMS/GB", "ROMS/GBA/One.gba", "ROMS/GBA/Set")
        check("a taken name gets a number", (card / "ROMS/GB/One (2).gba").read_bytes() == b"one" and (card / "ROMS/GB/Set (2)/a.gba").exists())
        check("not into itself", "into itself" in do("copy", "ROMS/GBA/Set/deep", "ROMS/GBA/Set"))
        check("moved", do("move", "ROMS/GBC", "ROMS/GB/One (2).gba", "ROMS/GB/Set (2)") == "" and (card / "ROMS/GBC/Set (2)/deep/b.gba").exists() and not (card / "ROMS/GB/Set (2)").exists())
        check("renamed", do("rename", "ROMS/GBC/One (2).gba", "ROMS/GBC/Two.gba") == "" and (card / "ROMS/GBC/Two.gba").exists())
        check("another spelling", do("rename", "ROMS/GBC/Two.gba", "ROMS/GBC/TWO.gba") == "")
        check("a taken name stays", "taken" in do("rename", "ROMS/GBC/TWO.gba", "ROMS/GBC/Set (2)"))
        check("a bad name", "doesn't work" in do("rename", "ROMS/GBC/TWO.gba", "ROMS/GBC/a:b"))
        check("folder", do("folder", "ROMS/GBC/New") == "" and (card / "ROMS/GBC/New").is_dir() and "taken" in do("folder", "ROMS/GBC/New"))
        check("tops stay", "has to stay" in do("remove", "ROMS") and "has to stay" in do("remove", "Bird/state"))
        check("saves don't move", "can't go" in do("move", "ROMS", save) and (card / save).exists())
        check("removed", do("remove", "ROMS/GBC/Set (2)", "ROMS/GBC/New") == "" and not (card / "ROMS/GBC/Set (2)").exists())
        check("an old save again", do("again", save + ".bird-1") == "" and (card / save).read_bytes() == b"old save")
        check("and the one before is kept", (card / (save + ".bird-2")).read_bytes() == b"new save" and (card / (save + ".bird-1")).exists())
        put("ROMS/NDS/Mario.dsv", b"new")
        put("ROMS/NDS/Mario.dsv.bird-1", b"old")
        put("ROMS/GBA/Game.gba.bird-1", b"old")
        check("an old DS save", do("again", "ROMS/NDS/Mario.dsv.bird-1") == "" and
              (card / "ROMS/NDS/Mario.dsv").read_bytes() == b"old" and (card / "ROMS/NDS/Mario.dsv.bird-2").read_bytes() == b"new")
        check("not of a game", "isn't an old save" in do("again", "ROMS/GBA/Game.gba.bird-1"))
        (card / "ROMS/GBA/Game.gba.bird-1").unlink()
        check("only an old save", "isn't an old save" in do("again", save))

        # The last game's save is still on its way. Everything that is no save can go: the card may be full.
        for path in ("ROMS/NDS/Kart.dsv", "ROMS/NDS/Set/deep/Kart.nds", "ROMS/NDS/Set/deep/Kart.dsv", "ROMS/PSP/PSP/SAVEDATA/ULUS1/DATA.BIN", "ROMS/GG/Set/one.gg"):
            put(path)
        put("Saves/mgba_p2/GBA/Two.gba/Two.srm")
        (temporary / "unsaved-1").write_text("")
        waits = ("Saves/mgba_p2/GBA/Two.gba/Two.srm", "Saves/mgba_p2/GBA/Two.gba", "ROMS/NDS/Kart.dsv", "ROMS/NDS/Set", "ROMS/PSP/PSP/SAVEDATA", "ROMS/PSP/PSP/SAVEDATA/ULUS1")
        for path in waits:
            check(f"{path} waits for the last game's save", "still being saved" in do("remove", path) and (card / path).exists())
        check("a game doesn't", do("remove", "ROMS/GG/Set") == "" and not (card / "ROMS/GG/Set").exists())
        (temporary / "unsaved-1").unlink()
        with open(temporary / "saves.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            behind = subprocess.Popen([program, "do", "remove", waits[0]], stdout=subprocess.DEVNULL)
            time.sleep(0.3)
            check("a sync is not disturbed", behind.poll() is None and (card / waits[0]).exists())
        check("then it goes", process_wait(behind, "delete after a sync", 60) == 0 and not (card / waits[0]).exists())
        for path in waits[1:-1]:
            check(f"{path} goes", do("remove", path) == "" and not (card / path).exists())

        # A copy of its own is running: nobody else changes files.
        put("ROMS/PS/Big.chd", b"")
        os.truncate(card / "ROMS/PS/Big.chd", 6 << 30)
        busy = subprocess.Popen([program, "do", "copy", "MEDIA/WATCH", "ROMS/PS/Big.chd"], stdout=subprocess.PIPE, text=True)
        if process_read(busy, busy.stdout.readline, "big-copy first progress line", 120).startswith("step"):
            other = subprocess.run([program, "do", "remove", "ROMS/GB/One.gba"], capture_output=True, text=True).stdout
            check("one at a time", "Another program" in other and (card / "ROMS/GB/One.gba").exists())
            busy.send_signal(signal.SIGTERM)
            check("B stops a big copy at once", busy.wait(5) is not None and not list((card / "MEDIA/WATCH").iterdir()))
            check("and leaves nothing", not (card / "Bird/incoming/1").exists())
        else:
            process_wait(busy, "big-copy process exit", 120)
            print("skip - not enough room for the big copy")
        (card / "ROMS/PS/Big.chd").unlink()

        # Downloads into their place.
        app = temporary / "app"
        (app / "lib").mkdir(parents=True)
        (app / "lib/place.py").write_bytes((ROOT / "apps/files/place.py").read_bytes())
        subprocess.run([sys.executable, ROOT / "apps/file-transfer/make-page.py", "--tables", app / "lib/tables.json"], check=True)
        (temporary / "cores.sh").write_text("    /storage/roms/GBA/*) printf '%s %s %s\\n' x retroarch mgba ;;\n")
        put("Bird/state/save-profile")

        def place(answers, *paths):
            done = subprocess.run([sys.executable, "-IB", app / "lib/place.py", card, program, *paths], input="".join(a + "\n" for a in answers),
                                  capture_output=True, text=True, env={**os.environ, "BIRD_CORES": str(temporary / "cores.sh")})
            check(f"no error for {paths}: {done.stderr}", not done.stderr)
            lines = done.stdout.splitlines()
            return [l for l in lines if l.startswith("ask")], lines[-1].partition("\t")[2]

        def pack(path, files):
            (card / path).parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(card / path, "w", zipfile.ZIP_DEFLATED) as out:
                for name, data in files.items():
                    out.writestr(name, data)

        put("Downloads/New.gba", b"new")
        asks, end = place([], "Downloads/New.gba")
        check(f"a game moves: {end}", not asks and (card / "ROMS/GBA/New.gba").read_bytes() == b"new" and not (card / "Downloads/New.gba").exists() and end.startswith("New: now in "))
        port = {"My Port.sh": b"#!/bin/bash\n", "myport/data": b"1" * 900_000, "myport/saves/slot": b"fresh"}
        pack("Downloads/port.zip", port)
        asks, end = place([], "Downloads/port.zip")
        check(f"a port unpacks: {end}", end == "My Port: now in Ports." and (card / "ROMS/Ports/myport/data").stat().st_size == 900_000 and not (card / "Downloads/port.zip").exists())
        put("ROMS/Ports/myport/saves/slot", b"mine")
        pack("Downloads/port.zip", port | {"myport/data": b"2"})
        asks, end = place(["no"], "Downloads/port.zip")
        check("left alone", len(asks) == 1 and (card / "Downloads/port.zip").exists() and (card / "ROMS/Ports/myport/data").stat().st_size == 900_000)
        place(["yes"], "Downloads/port.zip")
        check("an update keeps the port's saves", (card / "ROMS/Ports/myport/data").read_bytes() == b"2" and (card / "ROMS/Ports/myport/saves/slot").read_bytes() == b"mine")
        put("Downloads/One.srm", b"s" * 512)
        asks, end = place([""], "Downloads/One.srm")
        check("B changes nothing", len(asks) == 1 and (card / "Downloads/One.srm").exists() and (card / save).read_bytes() == b"old save")
        place(["yes"], "Downloads/One.srm")
        check("a save goes in and the old one stays", (card / save).read_bytes() == b"s" * 512 and (card / (save + ".bird-3")).read_bytes() == b"old save" and not (card / "Downloads/One.srm").exists())
        put("Downloads/what.bin", b"\0" * 5000)
        asks, end = place(["MD"], "Downloads/what.bin")
        check("asks for the system", "\tMD\t" in asks[0] and (card / "ROMS/MD/what.bin").exists())
        for name, data in (("Quest.cue", b'FILE "Quest.bin" BINARY\n'), ("Quest.bin", b"SEGADISCSYSTEM  "), ("else.pdf", b"x")):
            put("Downloads/disc/" + name, data)
        place([], "Downloads/disc/Quest.cue")
        check("a sheet brings its disc, and only that", (card / "ROMS/SEGACD/Quest/Quest.bin").exists() and [p.name for p in (card / "Downloads/disc").iterdir()] == ["else.pdf"])
        place([], "Downloads/disc")
        check("an empty folder goes", (card / "MEDIA/READ/disc/else.pdf").exists() and not (card / "Downloads/disc").exists())
        pack("Downloads/bad.zip", {"a.gba": b"q" * 5000, "b.gb": b"w" * 5000})
        with zipfile.ZipFile(card / "Downloads/bad.zip") as box:
            at = box.getinfo("b.gb").header_offset + 34
        data = bytearray((card / "Downloads/bad.zip").read_bytes())
        data[at + 3] ^= 0x55
        (card / "Downloads/bad.zip").write_bytes(data)
        asks, end = place([], "Downloads/bad.zip")
        check(f"a damaged ZIP says so and stays: {end}", "damaged" in end and (card / "Downloads/bad.zip").exists() and not (card / "ROMS/GB/b.gb").exists() and not (card / "ROMS/GBA/a.gba").exists())

        # The screen.
        def start(*words, binary=program):
            screen = App([str(binary), *words], env={"BIRD_APP": str(app), "BIRD_CHANGED": str(temporary / "changed")})
            screen.settle(.5)
            return screen

        def press(screen, *names):
            for name in names:
                screen.press(name, settle=.25)

        shots = os.environ.get("SHOTS")
        screen = start()
        rows = screen.pixels()[80 * 720 * 4:]
        press(screen, "a")
        check("the first folder opens", screen.pixels()[80 * 720 * 4:] != rows)
        press(screen, "b")
        check("the same top rows return", screen.pixels()[80 * 720 * 4:] == rows)
        press(screen, "b")
        check("the top list closes", screen.end() == 0)
        screen = start("MEDIA/Missing/Test.txt")
        warning = screen.pixels()
        press(screen, "b")
        check("a folder that disappeared reports an error", warning != screen.pixels())
        check("after the error the top rows work", screen.pixels()[80 * 720 * 4:] == rows)
        press(screen, "b")
        check("B leaves after the error", screen.end() == 0)

        # Simulate a read error for one name at each level. Permissions
        # alone cannot do this reliably when tests run as root.
        broken = temporary / "bad-entry.c"
        broken.write_text("""#include <errno.h>
#include <string.h>
#include <sys/stat.h>
int __real_fstatat(int, const char *, struct stat *, int);
int __wrap_fstatat(int fd, const char *name, struct stat *info, int flags) {
    int result = __real_fstatat(fd, name, info, flags);
    if (!result && (!strcmp(name, "ROMS") || !strcmp(name, "Bad.txt"))) {
        errno = EIO;
        return -1;
    }
    return result;
}
""")
        probe, local = temporary / "screen", temporary / "local"
        build(probe, local, broken, "-Wl,--wrap=fstatat")
        downloads = local / "Downloads"
        downloads.mkdir(parents=True)
        for name in ("First.txt", "Last.txt"):
            (downloads / name).touch()
        screen = start(binary=probe)
        top = screen.pixels()[80 * 720 * 4:]
        press(screen, "a")
        siblings = screen.pixels()[80 * 720 * 4:]
        press(screen, "b", "b")
        check("absent optional roots need no warning", screen.end() == 0 and siblings != top)
        (local / "ROMS").mkdir()
        (downloads / "Bad.txt").touch()
        screen = start(binary=probe)
        check("a top folder read error is visible", screen.pixels() == warning)
        press(screen, "b")
        check("other top folders stay available", screen.pixels()[80 * 720 * 4:] == top)
        press(screen, "a")
        check("a file read error is visible", screen.pixels()[80 * 720 * 4:] != siblings)
        press(screen, "b")
        check("both readable files are still listed", screen.pixels()[80 * 720 * 4:] == siblings)
        press(screen, "b", "b", "b")
        check("B leaves after file errors", screen.end() == 0)

        screen = start(str(card / "ROMS/GBA/One.gba"))
        if shots:
            screen.shot(f"{shots}/1.png")
        press(screen, "a")
        if shots:
            screen.shot(f"{shots}/2.png")
        press(screen, "a")  # Copy
        if shots:
            screen.shot(f"{shots}/3.png")
        press(screen, "start")
        time.sleep(.5)
        check("copied with buttons", (card / "ROMS/GBA/One (2).gba").exists())
        check("the menu will know", (temporary / "changed").exists())
        press(screen, "select", "y", "down", "y", "x")
        if shots:
            screen.shot(f"{shots}/4.png")
        press(screen, "b", "b", "b", "b")
        check("B leaves from the top", screen.end() == 0)
        before = tree()
        screen = start("ROMS/GBA/New.gba")
        press(screen, "a", "up")
        if shots:
            screen.shot(f"{shots}/5.png")
        press(screen, "up", "a")
        if shots:
            screen.shot(f"{shots}/6.png")
        press(screen, "b", "b", "b", "b", "b")
        screen.end()
        check("asking to delete deletes nothing", tree() == before)
    print(f"files: ok ({passed} checks)")


if __name__ == "__main__":
    main()
