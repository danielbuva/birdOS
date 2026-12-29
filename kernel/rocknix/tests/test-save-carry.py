#!/usr/bin/env python3
"""bird-carry: the question when a game changes its emulator (docs/SAVE_CARRY.md).

Every decision, the native check before it, and a power cut before each change to the
card. The formats themselves are tried with the real cores: tools/cloud/save-carry."""
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[3]
CC = os.environ.get("CC", "cc")
# Stops before the Nth change to the card, or refuses to write from there on.
SHIM = r'''
#define _GNU_SOURCE
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
static int step(void)
{
    static int left = -1, full;
    if (left < 0) { left = atoi(getenv("CUT")); full = getenv("FULL") != 0; }
    if (left && !--left) { if (!full) _exit(99); left = 1; }
    return full && left == 1 ? 1 : 0;
}
#define NEXT(name) __typeof__(&name) next = (__typeof__(&name))dlsym(RTLD_NEXT, #name)
static int broken(const char *path) { return getenv("BROKEN") && strstr(path, getenv("BROKEN")); }
static int short_fd = -1, started;
static int watch(const char *path, int fd)
{
    if (getenv("SHORT_READ") && strstr(path, getenv("SHORT_READ"))) {
        short_fd = fd;
        started = 0;
    }
    return fd;
}
ssize_t read(int fd, void *p, size_t n)
{
    NEXT(read);
    if (fd >= 0 && fd == short_fd && n) {
        if (!started++)
            return next(fd, p, 1);
        short_fd = -1;
        if (getenv("FAIL_LATER")) { errno = EIO; return -1; }
    }
    return next(fd, p, n);
}
int rename(const char *a, const char *b) { NEXT(rename); step(); return next(a, b); }
int unlink(const char *a) { NEXT(unlink); step(); return next(a); }
int mkdir(const char *a, mode_t m) { NEXT(mkdir); step(); return next(a, m); }
int fsync(int fd) { NEXT(fsync); step(); return next(fd); }
ssize_t write(int fd, const void *p, size_t n)
{
    NEXT(write);
    if (fd > 2 && step()) { errno = ENOSPC; return -1; }
    return next(fd, p, n);
}
int open(const char *path, int flags, ...)
{
    NEXT(open);
    va_list args;
    va_start(args, flags);
    int mode = flags & O_CREAT ? va_arg(args, int) : 0;
    va_end(args);
    if (flags & O_CREAT) step();
    if (broken(path)) { errno = EIO; return -1; }
    return watch(path, next(path, flags, mode));
}
int openat(int dir, const char *path, int flags, ...)
{
    NEXT(openat);
    if (broken(path)) { errno = EIO; return -1; }
    return watch(path, next(dir, path, flags));
}
int access(const char *path, int how)
{
    NEXT(access);
    if (broken(path)) { errno = EIO; return -1; }
    return next(path, how);
}
DIR *opendir(const char *path)
{
    NEXT(opendir);
    if (broken(path)) { errno = EIO; return 0; }
    return next(path);
}
struct dirent *readdir(DIR *dir)
{
    NEXT(readdir);
    struct dirent *e = next(dir);
    if (e && getenv("UNREAD") && !strcmp(e->d_name, getenv("UNREAD"))) { errno = EIO; return 0; }
    return e;
}
'''
CHECK = r'''
#define main scope_main
#include "bird-scope.c"
#undef main
int main(int argc, char **argv)
{
    if (argc == 5) {    /* as the owner of a game, which holds SIGTERM back */
        int fd = own_signals();
        return carried(folder_tuple(argv[2]), argv[2], argv[3], fd) ? 0 : CARRY_BACK;
    }
    if (argc != 4) return 2;
    return carry_command(argv[1], argv[2], argv[3]);
}
'''


def save(seed, size=0x2000):
    return (hashlib.sha256(seed.encode()).digest() * (size // 32 + 1))[:size]


def memory(seed):
    """A Sega CD's, with its format at the end."""
    return save(seed, 0x1000) + bytes(0xFC0) + b"_" * 11 + bytes(21) + b"SEGA_CD_ROM\0\1\0\0\0RAM_CARTRIDGE___"


def state(battery, old=b"", flags=0, inside=False, core=b"core memory "):
    """A resume point as RetroArch writes it (bird-pair.h)."""
    body = core * 4 + battery + bytes(-(len(core) * 4 + len(battery)) % 8)
    out = b"RASTATE\1" + b"MEM " + struct.pack("<I", len(body)) + body
    at = 16 + len(core) * 4 if inside else 0
    part = struct.pack("<4I72s", 0, len(battery), flags, at, old) + (b"" if inside else battery + bytes(-len(battery) % 8))
    head = b"BIRD" + struct.pack("<3I72s", 80 + len(part) + 8, 2, 1, b"writer")
    return out + head + part + bytes(8) + b"END \0\0\0\0"


def packed(data):
    piece = zlib.compress(data)
    return b"#RZIPv\1#" + struct.pack("<IQI", max(len(data), 1), len(data), len(piece)) + piece


class Card:
    def __init__(self, tmp, tool, shim):
        self.tmp, self.tool, self.shim = tmp, tool, shim
        self.data, self.run = tmp / "data", tmp / "run"

    def fresh(self):
        for path in (self.data, self.run):
            shutil.rmtree(path, ignore_errors=True)
            path.mkdir()

    def put(self, path, data, when=1_700_000_000):
        path = self.data / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, (when, when))

    def claim(self, name, target, *marks):
        folder = self.run / f"unsaved-{name * 32}"
        folder.mkdir()
        (folder / "0.path").write_text(target)
        for mark in marks:
            (folder / mark).touch()
        return folder

    def ask(self, title, new, old="-", answers="", cut=0, full=False, **env):
        rom = self.data / "ROMS" / title
        env = dict(os.environ, ANSWERS=answers, TZ="UTC", **env)
        if "BROKEN" in env or "UNREAD" in env or "SHORT_READ" in env:
            env.update(LD_PRELOAD=str(self.shim), CUT="0")
        if cut:
            env.update(LD_PRELOAD=str(self.shim), CUT=str(cut), **({"FULL": "1"} if full else {}))
        run = subprocess.run([self.tool, title.split("/")[0], title, rom, new, old], capture_output=True, text=True, env=env,
                             timeout=10)
        asked = [line.split()[1] for line in run.stdout.splitlines() if line.startswith("ASK")]
        return run.returncode, asked, run.stdout

    def files(self, below="Saves"):
        top = self.data / below
        return {p.relative_to(top).as_posix(): p.read_bytes() for p in sorted(top.rglob("*")) if p.is_file()}

    def note(self, title):
        path = self.data / "Saves/.cores" / title
        return path.read_text() if path.exists() else None


def game_boy(kind):
    rom = bytearray(0x8000)
    rom[0x147] = kind
    return bytes(rom)


def mega_drive(product=b"GM 00000000-00", title=b"PET", header=b"RA\xf8\x20\0\x20\0\1\0\x20\x3f\xff"):
    rom = bytearray(0x20000)
    rom[0x100:0x110], rom[0x150:0x180], rom[0x180:0x18E], rom[0x1B0:0x1BC] = \
        b"SEGA MEGA DRIVE ", title.ljust(48), product, header
    return bytes(rom)


def sega_8(codemasters=False):
    rom = bytearray(0x8000)
    rom[0x7FF0:0x7FF8] = b"TMR SEGA"
    if codemasters:
        rom[0x7FE6:0x7FEA] = struct.pack("<2H", 0x1234, 0x10000 - 0x1234)
    return bytes(rom)


def main(tmp):
    data, run, tool, shim = tmp / "data", tmp / "run", tmp / "bird-carry", tmp / "shim.so"
    client = tmp / "client"
    client.write_text(f'#!/bin/sh\n[ "$1" = save-again ] && echo again >>{tmp}/again\n'
                      f'for c in {run}/unsaved-*; do [ -e "$c/job" ] && rm -r "$c"; done\nexit 0\n')
    client.chmod(0o755)
    script = ROOT / "kernel/rocknix/stock-root/run-content.sh"
    for name, extra in (("content-tuples.h", ()), ("content-others.h", ("others",))):
        (tmp / name).write_text(subprocess.run(["bash", ROOT / "tools/system/content-tuples.sh", script, *extra], check=True,
                                               capture_output=True, text=True).stdout)
    common = [f'-DDATA="{data}"', f'-DBIRD_RUN="{run}"', f"-I{ROOT}/apps/player", f"-I{ROOT}/tools/phone",
              f"-I{ROOT}/launcher", f"-I{ROOT}/apps/kit", f"-I{ROOT}/tools/system", f"-I{tmp}"]
    subprocess.run([CC, "-std=gnu11", "-O1", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-Wall",
                    "-Wextra", "-Werror", "-Wno-format-truncation", "-DCARRY_TEST", f'-DCLIENT="{client}"', *common,
                    "-o", tmp / "checked", ROOT / "tools/system/bird-carry.c", "-lz"], check=True)
    subprocess.run([CC, "-std=gnu11", "-O1", "-w", "-DCARRY_TEST", f'-DCLIENT="{client}"', *common, "-o", tool,
                    ROOT / "tools/system/bird-carry.c", "-lz"], check=True)
    if sys.platform != "linux":
        print("SKIP: built bird-carry for tests, need Linux input headers and LD_PRELOAD for the app and power cuts")
        raise SystemExit(77)
    # And as it ships.
    subprocess.run([CC, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wno-format-truncation", *common[2:],
                    "-o", tmp / "shipped", ROOT / "tools/system/bird-carry.c", ROOT / "apps/kit/bird-kit.c",
                    ROOT / "apps/kit/qrcodegen.c", "-lz"], check=True)
    (tmp / "shim.c").write_text(SHIM)
    subprocess.run([CC, "-shared", "-fPIC", "-w", "-o", shim, tmp / "shim.c", "-ldl"], check=True)
    card = Card(tmp, tmp / "checked", shim)
    pet, gambatte, mgba = "GB/Shelf/Pet & Go.gb", "gambatte_p2/GB/Shelf/Pet & Go.gb/Pet & Go", "mgba_p2/GB/Shelf/Pet & Go.gb/Pet & Go"
    a, b = save("a", 0x8000), save("b", 0x8000)

    def game(kind=0x1B, mine=a, theirs=None):
        card.fresh()
        card.put(f"ROMS/{pet}", game_boy(kind))
        if mine:
            card.put(f"Saves/{gambatte}.srm", mine)
        if theirs:
            card.put(f"Saves/{mgba}.srm", theirs, 1_600_000_000)

    # Only the old one has a save.
    game()
    before = card.files()
    assert card.ask(pet, "mgba", answers="b")[:2] == (3, ["only-old"]) and card.files() == before
    assert card.ask(pet, "mgba", answers="s")[:2] == (0, ["only-old"])
    assert card.note(pet) == "mgba\n" and f"{mgba}.srm" not in card.files()
    assert card.ask(pet, "gambatte", "mgba")[:2] == (0, []) and card.note(pet) == "gambatte\n"
    assert card.ask(pet, "mgba", "gambatte", "c")[:2] == (0, ["only-old"])
    files = card.files()
    assert files[f"{mgba}.srm"] == files[f"{gambatte}.srm"] == a and card.note(pet) == "mgba\n"
    assert int((data / f"Saves/{mgba}.srm").stat().st_mtime) == 1_700_000_000
    # The same on both sides: nothing to ask.
    assert card.ask(pet, "gambatte", "mgba")[:2] == (0, [])
    # An unused or missing save is none.
    for nothing in (None, b"\xff" * 0x8000, bytes(0x8000)):
        game(mine=nothing)
        assert card.ask(pet, "mgba")[:2] == (0, []) and card.ask(pet, "mgba", "gambatte")[:2] == (0, [])

    # Both have one. Without a note nobody knows which is in use.
    game(theirs=b)
    before = card.files()
    assert card.ask(pet, "mgba", answers="b")[:2] == (3, ["either"]) and card.files() == before
    for core in ("mgba", "gambatte"):
        assert card.ask(pet, core, "?", "b")[:2] == (3, ["either"]) and card.files() == before
    assert card.ask(pet, "mgba", answers="s")[:2] == (0, ["either"]) and card.note(pet) == "mgba\n"
    before = card.files()
    assert card.ask(pet, "mgba", "gambatte", "b")[:2] == (3, ["both"]) and card.files() == before
    assert card.ask(pet, "mgba", "gambatte", "s")[:2] == (0, ["both"]) and card.files() == before
    for again in range(2):      # what was kept once is not kept twice
        assert card.ask(pet, "mgba", "gambatte", "c")[:2] == (0, ["both"])
        files = card.files()
        assert files[f"{mgba}.srm"] == files[f"{gambatte}.srm"] == a and files[f"{mgba}.srm.bird-1"] == b
        assert f"{mgba}.srm.bird-2" not in files
        card.put(f"Saves/{mgba}.srm", b)
    # Another save arrives while the person reads: asked again, about that one.
    c = save("c", 0x8000)
    (tmp / "c").write_bytes(c)
    result = card.ask(pet, "mgba", "gambatte", "cc", WHILE_ASKED=f"cp {tmp}/c '{data}/Saves/{mgba}.srm'")
    assert result[:2] == (0, ["both", "both"])
    assert {card.files()[f"{mgba}.srm.bird-{i}"] for i in (1, 2)} == {b, c}

    # What nobody tried is not offered.
    for kind in (0x22, 0xFE, 0xFC, 0x05, 0x00):
        game(kind)
        assert card.ask(pet, "mgba", answers="s")[:2] == (0, ["cannot"]) and f"{mgba}.srm" not in card.files()
    (data / f"ROMS/{pet}").unlink()
    assert card.ask(pet, "mgba", "gambatte", "b")[:2] == (3, ["cannot"])

    # Half bytes, and a game in a .zip.
    nibbles = bytes(0xF0 | v & 15 for v in save("n", 512)) + b"\xff" * 7680
    zipped = pet.replace(".gb", ".zip")
    card.fresh()
    (data / "ROMS/GB/Shelf").mkdir(parents=True)
    with zipfile.ZipFile(data / f"ROMS/{zipped}", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("read me.txt", "hello")
        z.writestr("Pet.gb", game_boy(6))
    card.put(f"Saves/gambatte_p2/{zipped}/Pet & Go.srm", nibbles)
    result = card.ask(zipped, "mgba", answers="c")
    assert result[:2] == (0, ["only-old"]), result
    half = card.files()[f"mgba_p2/{zipped}/Pet & Go.srm"]
    assert len(half) == 256 and half[0] == nibbles[0] & 15 | (nibbles[1] & 15) << 4
    assert card.ask(zipped, "gambatte", "mgba")[:2] == (0, [])      # the same save, written differently

    # The clock is translated, and one that lies ahead is left out.
    now = int(time.time())
    game(0x10)
    card.put(f"Saves/{gambatte}.rtc", struct.pack("<Q", now - 5000))
    assert card.ask(pet, "mgba", answers="c")[0] == 0
    assert card.files()[f"{mgba}.rtc"] == bytes(40) + struct.pack("<Q", now - 5000)
    for unix, wanted in ((now, struct.pack("<Q", now - 93784)), (now + 200000, None)):
        game(0x10, None, b)
        card.put(f"Saves/{mgba}.rtc", struct.pack("<10IQ", 0, 0, 0, 0, 0, 4, 3, 2, 1, 0, unix))
        assert card.ask(pet, "gambatte", "mgba", "c")[0] == 0
        assert card.files().get(f"{gambatte}.rtc") == wanted

    # Mega Drive: FF that genesis_plus_gx leaves out comes back. Save chips by list.
    title = "MD/Pet.md"
    for rom, asked in ((mega_drive(), "only-old"), (mega_drive(header=b" " * 12), "only-old"),
                       (mega_drive(b"GM T-50396 -00", b"NHLPA Hockey '93", b"RA\xe8\x40\0\x20\0\1\0\x20\0\1"), "only-old"),
                       (mega_drive(b"GM T-81406 -00", b"NBA JAM TOURNAMENT EDITION"), "cannot"),
                       (mega_drive(b"GM T-120096-00", b"MICRO MACHINES II", b" " * 12), "cannot"),
                       (mega_drive(header=b"RA\xe8\x40\0\x20\0\1\0\x20\0\1"), "cannot"),
                       (mega_drive(header=b"RA\xf8\x20\0\x40\0\1\0\x40\xff\xff"), "only-old"),
                       (mega_drive(b"SF-001        "), "cannot"), (bytes(0x20000), "cannot")):
        card.fresh()
        card.put(f"ROMS/{title}", rom)
        card.put(f"Saves/genesis_plus_gx_p2/{title}/Pet.srm", a[:100])
        start = rom[0x1B5]
        asked = "cannot" if start == 0x40 else asked
        assert card.ask(title, "picodrive", answers="c")[1] == [asked], rom[0x150:0x1BC]
        if asked == "only-old":
            assert card.files()[f"picodrive_p2/{title}/Pet.srm"] == a[:100] + b"\xff" * (0x10000 - 100)
            assert card.ask(title, "genesis_plus_gx", "picodrive")[:2] == (0, [])
    for folder, golf, asked in (("MS", False, "only-old"), ("GG", False, "only-old"), ("GG", True, "cannot")):
        title = f"{folder}/Pet.{'sms' if folder == 'MS' else 'gg'}"
        card.fresh()
        card.put(f"ROMS/{title}", sega_8(golf))
        card.put(f"Saves/genesis_plus_gx_p2/{title}/Pet.srm", a[:0x1000])
        assert card.ask(title, "gearsystem", "genesis_plus_gx", "c")[1] == [asked]
    # Arcade: the two emulators share nothing.
    card.fresh()
    card.put("ROMS/CPS1/sf2.zip", b"x")
    assert card.ask("CPS1/sf2.zip", "mame2003_plus")[:2] == (0, [])
    card.put("Saves/fbneo_p2/CPS1/sf2.zip/sf2.fs", save("fs"))
    before = card.files()
    assert card.ask("CPS1/sf2.zip", "mame2003_plus", "fbneo", "b")[:2] == (3, ["cannot"]) and card.files() == before

    # GBA: mGBA and arqGBA write the same bytes. Saved positions stay, and that is said first.
    title = "GBA/Pet.gba"
    mine, theirs = "mgba_p2/GBA/Pet.gba/Pet.srm", "arq_gba_p2/GBA/Pet.gba/Pet.srm"
    position = "States/mgba_p2_s1/GBA/Pet.gba/Pet.state.auto"
    for size in (0x200, 0x2000, 0x8000, 0x10000, 0x20000):
        card.fresh()
        card.put(f"Saves/{mine}", save("g", size))
        assert card.ask(title, "arq_gba", answers="c")[:2] == (0, ["only-old"])
        assert card.files()[theirs] == save("g", size) and card.note(title) == "arq_gba\n"
    card.fresh()
    card.put(f"Saves/{mine}", save("g", 0x1000))       # no cartridge has this much
    assert card.ask(title, "arq_gba", answers="s")[:2] == (0, ["cannot"]) and theirs not in card.files()
    # mGBA's positions come along to arqGBA, which opens them. The one the game resumes from doesn't,
    # and the originals stay as they were.
    kept_mgba, arq = "States/mgba_p2_s1/GBA/Pet.gba/Pet", "States/arq_gba_p2_s1/GBA/Pet.gba/Pet"
    copies = {f"{arq[7:]}.state{n}" for n in ("", ".png", "2")}
    for saved in (None, save("g", 0x8000)):          # no save at all, or the same on both sides
        card.fresh()
        for n in ("", ".png", "2", ".auto"):
            card.put(f"{kept_mgba}.state{n}", f"mgba{n}".encode())
        card.put(f"{kept_mgba}.other", b"not a position")
        if saved:
            card.put(f"Saves/{mine}", saved)
            card.put(f"Saves/{theirs}", saved)
        before = card.files("States/mgba_p2_s1")
        assert card.ask(title, "arq_gba")[:2] == (0, []) and card.note(title) == "arq_gba\n"
        assert {k for k in card.files("States") if k.startswith("arq") and ".carried" not in k} == copies
        assert card.files("States")[f"{arq[7:]}.state2"] == b"mgba2" and card.files("States/mgba_p2_s1") == before
        # Back to mGBA: what was copied is mGBA's own, so nothing is left behind.
        assert card.ask(title, "mgba", "arq_gba")[:2] == (0, [])
        # A newer mGBA position replaces the copy. One saved in arqGBA is never replaced.
        card.put(f"{kept_mgba}.state", b"mgba later", when=1_700_000_100)
        card.put(f"{arq}.state2", b"made in arqGBA", when=1_700_000_050)
        card.put(f"{kept_mgba}.state2", b"mgba later", when=1_700_000_100)
        assert card.ask(title, "arq_gba", "mgba")[:2] == (0, [])
        after = card.files("States")
        assert after[f"{arq[7:]}.state"] == b"mgba later" and after[f"{arq[7:]}.state2"] == b"made in arqGBA"
        # ...and that one stays behind on the way back, which is said first.
        assert card.ask(title, "mgba", "arq_gba", "b")[:2] == (3, ["positions"])
        assert card.ask(title, "mgba", "arq_gba", "s")[:2] == (0, ["positions"])
    card.fresh()            # one screen is enough: the save question says it already
    card.put(f"{kept_mgba}.state", b"position")
    card.put(f"Saves/{mine}", save("g", 0x8000))
    assert card.ask(title, "arq_gba", answers="c")[:2] == (0, ["only-old"])
    assert card.files("States")[f"{arq[7:]}.state"] == b"position"
    card.fresh()            # a card that won't take the copy says that the positions stay
    card.put(f"{kept_mgba}.state", b"position")
    (card.data / f"{arq}.state").mkdir(parents=True)
    assert card.ask(title, "arq_gba", answers="s")[1] in ([], ["positions"])

    # A single byte of the list can't tell us whether a position is a copy.
    card.tool = tool
    carried = f"{Path(arq).parent}/.carried"
    copy_hash = b"@" + hashlib.sha256(b"copy").hexdigest().encode() + b" "
    for fail in (True, False):
        card.fresh()
        card.put(f"{kept_mgba}.state", b"mgba later", when=1_700_000_100)
        card.put(f"{kept_mgba}.state1", b"other")
        card.put(f"{arq}.state", b"copy")
        card.put(carried, copy_hash + b"4 1700000000 Pet.state\n")
        before = card.files("States")
        trouble = {"FAIL_LATER": "1"} if fail else {}
        result = card.ask(title, "arq_gba", "mgba", "b", SHORT_READ=".carried", **trouble)
        if fail:
            assert result[:2] == (3, ["positions"]) and card.files("States") == before, result
        else:
            assert result[:2] == (0, []) and card.files("States")[f"{arq[7:]}.state"] == b"mgba later", result

    # A damaged line must never turn arqGBA's own position into a replaceable copy.
    card.tool = tmp / "checked"
    for bad in (b"4 1700000000Pet.state\n", b"4 1700000000  Pet.state\n", b"04 1700000000 Pet.state\n",
                b"4 1700000000\nPet.state\n", b"4 -9223372036854775808 Pet.state\n", b"4 " + b"9" * 80 + b" Pet.state\n",
                b"4 1700000000 Pet.state\0broken\n", b"x\0" + b"4 1700000000 Pet.state\n"):
        card.fresh()
        for n in ("", "1", "2"):
            card.put(f"{kept_mgba}.state{n}", b"mgba later", when=1_700_000_100)
            card.put(f"{arq}.state{n}", b"copy" if n else b"mine")
        mine_hash = b"@" + hashlib.sha256(b"mine").hexdigest().encode() + b" "
        card.put(carried, copy_hash + b"4 1699999998 Pet.state1\n" + mine_hash + bad + copy_hash + b"4 1700000002 Pet.state2\n")
        assert card.ask(title, "arq_gba", "mgba")[:2] == (0, []), bad
        after = card.files("States")
        assert after[f"{arq[7:]}.state"] == b"mine", bad
        assert all(after[f"{arq[7:]}.state{n}"] == b"mgba later" for n in "12"), bad

    # On a card that rounds to two seconds, a new position and its picture can both have
    # the old size and time. Neither may be replaced, even when the other slot is renewed.
    for elapsed in (0, 1, 2, 3):
        card.fresh()
        for n in ("", ".png", "1"):
            card.put(f"{kept_mgba}.state{n}", b"copy")
        assert card.ask(title, "arq_gba")[:2] == (0, [])
        for n in ("", ".png"):
            card.put(f"{arq}.state{n}", b"mine", when=1_700_000_000 + elapsed)
        assert card.ask(title, "mgba", "arq_gba", "s")[:2] == (0, ["positions"]), elapsed
        for n in ("", ".png", "1"):
            card.put(f"{kept_mgba}.state{n}", b"mgba later", when=1_700_000_100)
        assert card.ask(title, "arq_gba", "mgba")[:2] == (0, [])
        after = card.files("States")
        assert all(after[f"{arq[7:]}.state{n}"] == b"mine" for n in ("", ".png"))
        assert after[f"{arq[7:]}.state1"] == b"mgba later"

    # An old list without hashes is useful only while both emulators have identical bytes.
    card.fresh()
    for n in ("", "1"):
        card.put(f"{kept_mgba}.state{n}", b"copy")
        card.put(f"{arq}.state{n}", b"copy" if n else b"mine")
    card.put(carried, b"4 1700000000 Pet.state\n4 1700000000 Pet.state1\n")
    assert card.ask(title, "arq_gba", "mgba")[:2] == (0, [])
    assert (data / carried).read_bytes() == copy_hash + b"4 1700000000 Pet.state1\n"
    for n in ("", "1"):
        card.put(f"{kept_mgba}.state{n}", b"mgba later", when=1_700_000_100)
    assert card.ask(title, "arq_gba", "mgba")[:2] == (0, [])
    after = card.files("States")
    assert after[f"{arq[7:]}.state"] == b"mine" and after[f"{arq[7:]}.state1"] == b"mgba later"

    # Same size and a difference of a second. Either record could be the one left after a cut.
    card.tool = tool
    for previous in (b"copy", b"next"):
        card.fresh()
        card.put(f"{kept_mgba}.state", b"last", when=1_700_000_010)
        card.put(f"{arq}.state", previous)
        both = copy_hash + b"4 1700000000 Pet.state\n@" + hashlib.sha256(b"next").hexdigest().encode()
        card.put(carried, both + b" 4 1700000001 Pet.state\n")
        before = card.files("States")
        for path in (f"{kept_mgba}.state", f"{arq}.state"):
            assert card.ask(title, "arq_gba", "mgba", "b", SHORT_READ=path, FAIL_LATER="1")[:2] == (3, ["positions"])
            assert card.files("States") == before
        assert card.ask(title, "arq_gba", "mgba")[:2] == (0, [])
        assert card.files("States")[f"{arq[7:]}.state"] == b"last"

    # A cut at any change, and a card that is full from there on: mGBA's positions and arqGBA's own are never
    # touched, a copy is whole or absent, and it is still known as one, so a newer position replaces it later.
    for full in (False, True):
        for cut in range(1, 80):
            card.fresh()
            for n in ("", "1", ".png"):
                card.put(f"{kept_mgba}.state{n}", b"mgba" * 9)
            card.put(f"{arq}.state2", b"made in arqGBA")
            before = card.files("States/mgba_p2_s1")
            done = card.ask(title, "arq_gba", answers="s", cut=cut, full=full)
            after = card.files("States")
            assert card.files("States/mgba_p2_s1") == before and after[f"{arq[7:]}.state2"] == b"made in arqGBA"
            assert all(after.get(f"{arq[7:]}.state{n}") in (None, b"mgba" * 9) for n in ("", "1", ".png")), (cut, full)
            if card.note(title) is None:
                assert card.ask(title, "arq_gba", answers="s")[0] == 0
            assert card.ask(title, "mgba", "arq_gba", "s")[0] == 0
            card.put(f"{kept_mgba}.state1", b"mgba later", when=1_700_000_100)
            assert card.ask(title, "arq_gba", "mgba", "s")[0] == 0
            assert card.files("States")[f"{arq[7:]}.state1"] == b"mgba later", (cut, full)
            if done[0] != 99 and not full:
                break
    # The hashes and a long title take the list past 64 KiB well before the last slot.
    card.fresh()
    long_name = "s" * 224
    long_game = f"GBA/{long_name}.gba"
    source_dir = f"States/mgba_p2_s1/{long_game}"
    dest_dir = f"States/arq_gba_p2_s1/{long_game}"
    for slot in range(220):
        card.put(f"{source_dir}/{long_name}.state{slot}", b"copy")
    assert card.ask(long_game, "arq_gba", "mgba")[:2] == (0, [])
    assert (data / dest_dir / ".carried").stat().st_size > 65536
    assert card.ask(long_game, "mgba", "arq_gba")[:2] == (0, [])
    card.put(f"{source_dir}/{long_name}.state219", b"later", when=1_700_000_100)
    assert card.ask(long_game, "arq_gba", "mgba")[:2] == (0, [])
    assert (data / dest_dir / f"{long_name}.state219").read_bytes() == b"later"
    card.tool = tmp / "checked"
    card.fresh()            # an empty file is no position, and stops no other one
    for n, held in (("", b""), ("1", b"one"), ("2", b"two")):
        card.put(f"{kept_mgba}.state{n}", held)
    assert card.ask(title, "arq_gba")[:2] == (0, [])
    assert {f"{arq[7:]}.state{n}" for n in "12"} <= set(card.files("States"))
    card.fresh()            # a card that won't take them says so, also after the question about the save
    card.put(f"{kept_mgba}.state", b"one")
    card.put(f"Saves/{mine}", save("g", 0x8000))
    card.put(arq.rsplit("/", 1)[0], b"no folder")
    assert card.ask(title, "arq_gba", answers="cs")[:2] == (0, ["only-old", "positions"])

    # The card took a resume point but not the battery: the newest save is only in there.
    auto = "States/gambatte_p2_s1/GB/Shelf/Pet & Go.gb/Pet & Go.state.auto"
    digest = hashlib.sha256(a).hexdigest().encode()
    for made, first in ((state(b, digest), True), (packed(state(b, digest)), True), (state(b, digest, inside=True), True),
                        (state(b, digest, 1), False), (state(b), False), (state(a), False), (state(b, digest)[:900], False),
                        (b"RASTATE\1", False), (save("junk", 3000), False)):
        game()
        card.put(auto, made)
        assert card.ask(pet, "mgba", "gambatte", "b")[:2] == (3, ["first-there" if first else "only-old"])
    game(mine=None)             # it was the very first save
    card.put(auto, state(b, hashlib.sha256(b"").hexdigest().encode()))
    assert card.ask(pet, "mgba", answers="b")[:2] == (3, ["first-there"])
    assert card.ask(pet, "mgba", answers="s")[:2] == (0, ["first-there"]) and card.note(pet) == "mgba\n"

    # Saves that only RAM has.
    target = f"{data}/States/%s_p2_s1/%s/x.state.auto"
    game()
    card.claim("1", target % ("gambatte", pet), "job")
    assert card.ask(pet, "mgba", "gambatte", "c")[:2] == (0, ["only-old"]) and (tmp / "again").exists()
    (tmp / "again").unlink()
    game()
    card.claim("2", target % ("gambatte", "GB/Shelf/Another.gb"), "failed")
    card.claim("3", target % ("gambatte", "GB/Pet & Go.gb"), "failed")
    card.claim("4", target % ("gambatte", pet), "failed", "superseded")
    card.claim("5", target % ("gearsystem", pet), "failed")
    assert card.ask(pet, "mgba", "gambatte", "c")[:2] == (0, ["only-old"]) and not (tmp / "again").exists()
    game()
    card.claim("6", target % ("gambatte", pet), "failed")
    assert card.ask(pet, "mgba", "gambatte", "b")[:2] == (3, ["first-there"]) and (tmp / "again").exists()
    game()
    card.claim("7", target % ("mgba", pet), "failed")       # the card refuses it, and the note too
    assert card.ask(pet, "mgba", "gambatte", "")[:2] == (3, []) and card.note(pet) is None

    # The very first save, chosen and started before the card has it. RAM is asked too.
    game(mine=None)
    card.claim("8", target % ("gambatte", pet), "failed")
    assert card.ask(pet, "mgba", answers="s")[:2] == (0, ["first-there"]) and card.note(pet) == "mgba\n"
    game()                      # the client stores it, and the newer one is offered
    claim = card.claim("9", target % ("gambatte", pet), "job")
    assert card.ask(pet, "mgba", answers="c")[:2] == (0, ["only-old"]) and not claim.exists()

    # The note names a core that never made a save: whoever has one is asked about.
    title = "MS/Pet.sms"
    card.fresh()
    card.put(f"ROMS/{title}", sega_8())
    card.put(f"Saves/gearsystem_p2/{title}/Pet.srm", a)
    assert card.ask(title, "genesis_plus_gx", answers="s")[:2] == (0, ["only-old"])
    assert card.ask(title, "picodrive", "genesis_plus_gx", "c")[:2] == (0, ["only-old"])
    assert card.files()[f"picodrive_p2/{title}/Pet.srm"] == a
    card.put(f"Saves/genesis_plus_gx_p2/{title}/Pet.srm", c, 1_800_000_000)     # of two others the newest
    assert "old=genesis_plus_gx" in card.ask(title, "picodrive", answers="b")[2]

    # No clock to bring: the one that stands there belongs to another save.
    game(0x10, a, b)
    card.put(f"Saves/{mgba}.rtc", b"r" * 48)
    assert card.ask(pet, "mgba", "gambatte", "c")[0] == 0
    assert f"{mgba}.rtc" not in card.files() and card.files()[f"{mgba}.rtc.bird-1"] == b"r" * 48

    # A file that is no save. The old one stays behind, the new one's own core has to say.
    for bad in (b"#RZIPv\1#" + b"x" * 40, bytes(0x100001)):
        game(mine=bad)
        before = card.files()
        assert card.ask(pet, "mgba", "gambatte", "b")[:2] == (3, ["cannot"]) and card.files() == before
        assert card.ask(pet, "mgba", "gambatte", "s")[:2] == (0, ["cannot"]) and card.note(pet) == "mgba\n"
        game(theirs=bad)
        assert card.ask(pet, "mgba", "gambatte")[:2] == (0, []) and card.note(pet) == "mgba\n"
        assert card.files()[f"{mgba}.srm"] == bad

    # Numbers in a damaged resume point lead nowhere (this build runs with ASan).
    good = state(b, digest)
    at = good.index(b"BIRD") + 88
    for field, value in ((1, 0xFFFFFFF0), (1, 0xFFFFFFFF), (3, len(good) + 100), (3, 0xFFFFFFFF), (3, at), (1, 0),
                         (1, len(good) - at - 88 - 3)):
        bad = bytearray(good)
        struct.pack_into("<I", bad, at + 4 * field, value)
        struct.pack_into("<I", bad, at - 88 + 12, 9)        # more parts than there are
        game()
        card.put(auto, bytes(bad))
        assert card.ask(pet, "mgba", "gambatte", "b")[:2] == (3, ["only-old"]), (field, value)
    # A resume point in an older form of the states is nobody's.
    game()
    card.put(auto.replace("_s1", "_s0"), good)
    assert card.ask(pet, "mgba", "gambatte", "b")[:2] == (3, ["only-old"])

    # Sega CD. All three regions get it, and the one that differs was played since.
    disc, old, new = "SEGACD/Pet.chd", memory("old"), memory("new")
    pico, genesis = f"picodrive_p2/{disc}/Pet.srm", f"genesis_plus_gx_p2/{disc}/scd_%s.brm"
    points = f"States/genesis_plus_gx_p2_s1/{disc}/Pet"

    def cd(regions=""):
        card.fresh()
        card.put(f"ROMS/{disc}", b"disc")
        card.put(f"Saves/{pico}", new)
        for region in regions:
            card.put(f"Saves/{genesis % region}", old)
    cd()
    assert card.ask(disc, "genesis_plus_gx", "picodrive", "c")[:2] == (0, ["only-old"])
    assert all(card.files()[genesis % r] == new for r in "UEJ")
    played = memory("played")
    card.put(f"Saves/{genesis % 'E'}", played, 1_000_000_000)      # the handheld's clock was wrong
    card.put(f"Saves/genesis_plus_gx_p2/{disc}/4Mbit_cart.brm", memory("cart"))
    result = card.ask(disc, "picodrive", "genesis_plus_gx", "c")
    assert result[:2] == (0, ["both"]) and "cart=1" in result[2] and card.files()[pico] == played
    cd()
    empty = bytes(0x1FC0) + memory("x")[0x1FC0:]
    card.put(f"Saves/{pico}", empty)
    assert card.ask(disc, "genesis_plus_gx", "picodrive")[:2] == (0, [])
    cd("U")
    card.put(points + ".state1", b"another")
    card.put(points + ".state.auto", b"resume" * 1000)
    card.put(points + ".state.auto.png", b"picture")
    assert card.ask(disc, "genesis_plus_gx", "picodrive", "c")[:2] == (0, ["both"])
    slots = {k.rsplit("/", 1)[1]: v for k, v in card.files("States").items()}
    assert slots == {"Pet.state1": b"another", "Pet.state2": b"resume" * 1000, "Pet.state2.png": b"picture"}

    # There and back without playing: its resume point still fits, only files are filled in.
    cd()
    card.put(f"Saves/{genesis % 'U'}", new)
    card.put(points + ".state.auto", b"resume" * 1000)
    assert card.ask(disc, "genesis_plus_gx", "picodrive")[:2] == (0, [])
    assert all(card.files()[genesis % r] == new for r in "UEJ")
    assert [k.rsplit("/", 1)[1] for k in card.files("States")] == ["Pet.state.auto"]
    # The second time, with older ones for the other regions: it still fits.
    cd()
    for region, data_, when in (("U", new, 1_800_000_000), ("E", old, 1), ("J", old, 1)):
        card.put(f"Saves/{genesis % region}", data_, when)
    card.put(points + ".state.auto", b"resume" * 1000)
    assert card.ask(disc, "genesis_plus_gx", "picodrive")[:2] == (0, [])
    assert [k.rsplit("/", 1)[1] for k in card.files("States")] == ["Pet.state.auto"]
    # Two alike and the third is empty, only formatted or gone: that one was played last.
    formatted = bytes(0x1FC0) + new[0x1FC0:]
    for third in (bytes(0x2000), formatted, b"", None):
        for from_, to in (("genesis_plus_gx", "picodrive"), ("-", "picodrive"), ("picodrive", "genesis_plus_gx")):
            cd("UE")
            if to == "genesis_plus_gx":
                card.put(f"Saves/{pico}", old)     # the same is no reason to fill it in unasked
            if third is not None:
                card.put(f"Saves/{genesis % 'J'}", third, 1_800_000_000)
            before = card.files()
            asked = "both" if to == "genesis_plus_gx" else "unsure"
            assert card.ask(disc, to, from_, "b")[:2] == (3, [asked]) and card.files() == before, (third, to)
            assert card.ask(disc, to, from_, "s")[:2] == (0, [asked])
    # All three differ: a guess too.
    cd()
    for region in "UEJ":
        card.put(f"Saves/{genesis % region}", memory(region))
    assert card.ask(disc, "picodrive", "genesis_plus_gx", "b")[1] == ["unsure"]
    # A sync was cut: the old one that is left was not played. Also another player's.
    for place in ("Bird/sync/stage", "Bird/players/p2/sync/stage"):
        for done in (1, 2, 3):
            cd("UEJ")
            for region in "UEJ"[:done]:
                card.put(f"Saves/{genesis % region}", played)
            card.put(place + "/0", played)
            assert card.ask(disc, "picodrive", "genesis_plus_gx", "b")[1] == ["both" if done == 3 else "unsure"], done
            card.put(place + "/0", memory("another"))       # left over from another game
            assert card.ask(disc, "picodrive", "genesis_plus_gx", "b")[1] == ["both"]
    # An older number beside the live one stays, and the live one goes.
    cd("U")
    card.put(points.replace("_s1", "_s0") + ".state.auto", b"ancient")
    card.put(points + ".state.auto", b"resume" * 1000)
    assert card.ask(disc, "genesis_plus_gx", "picodrive", "c")[0] == 0
    assert sorted(k.split("/")[0][-2:] + k[-6:] for k in card.files("States")) == ["s0e.auto", "s1state1"]

    # Cut after the save and before its note, then played on with the usual one: asked.
    game()
    card.put(f"Saves/{mgba}.srm", a)
    card.put(f"Saves/{gambatte}.srm", c)
    assert card.ask(pet, "mgba", answers="b")[1] == ["either"]

    # Keep another save even if the temporary name is a hard link to it.
    game()
    stage = data / "Saves/.bird-carry"
    other = data / "Saves/another.srm"
    other.write_bytes(c)
    os.link(other, stage)
    assert card.ask(pet, "mgba", "gambatte", "c")[0] == 3 and other.read_bytes() == c
    assert stage.samefile(other)
    game()
    stage.write_bytes(b"interrupted")
    assert card.ask(pet, "mgba", "gambatte", "c")[0] == 0 and not stage.exists()
    game()
    os.mkfifo(stage)
    assert card.ask(pet, "mgba", "gambatte", "c")[0] == 3 and stage.is_fifo()
    game()
    source = data / f"Saves/{gambatte}.srm"
    source.unlink()
    os.mkfifo(source)
    assert card.ask(pet, "mgba", "gambatte", "b")[0] == 3 and source.is_fifo()
    game()
    (data / "ROMS" / pet).unlink()
    os.mkfifo(data / "ROMS" / pet)
    assert card.ask(pet, "mgba", "gambatte", "b")[0] == 3

    # What can't be read is not missing: back to the menu, and nothing noted.
    card.tool = tool
    def unread(asked=(), **env):
        before = card.files()
        assert card.ask(pet, "mgba", "gambatte", "c", **env)[:2] == (3, list(asked)) and card.files() == before, env
    game(mine=None)
    card.put(auto, state(b, hashlib.sha256(b"").hexdigest().encode()))
    unread(BROKEN=".state.auto")
    unread(BROKEN="Pet & Go.srm")
    game(mine=None)
    claim = card.claim("a", target % ("gambatte", pet), "failed")
    unread(SHORT_READ="0.path", FAIL_LATER="1")
    unread(["first-there"], SHORT_READ="0.path")
    for env in ({"BROKEN": "0.path"}, {"BROKEN": "/unsaved-"}, {"UNREAD": "0.path"}, {"UNREAD": "unsaved-" + "a" * 32}):
        unread(**env)
    for bad_path in (b"", b"/other\0" + target.encode(), b"x" * 4096):
        (claim / "0.path").write_bytes(bad_path)
        unread()
    card.fresh()
    card.put("ROMS/CPS1/sf2.zip", b"x")
    card.put("Saves/fbneo_p2/CPS1/sf2.zip/sf2.fs", save("fs"))
    assert card.ask("CPS1/sf2.zip", "mame2003_plus", "fbneo", "s", UNREAD="sf2.fs")[:2] == (3, [])
    # A game's name may hold what marks a kept save. Only the end of the name counts.
    card.put("Saves/fbneo_p2/CPS1/sf2.zip/sf2.bird-edition.fs", save("fs"))
    (data / "Saves/fbneo_p2/CPS1/sf2.zip/sf2.fs").rename(data / "Saves/fbneo_p2/CPS1/sf2.zip/sf2.fs.bird-12")
    assert card.ask("CPS1/sf2.zip", "mame2003_plus", "fbneo", "b")[:2] == (3, ["cannot"])
    (data / "Saves/fbneo_p2/CPS1/sf2.zip/sf2.bird-edition.fs").unlink()
    assert card.ask("CPS1/sf2.zip", "mame2003_plus", "fbneo", "b")[:2] == (0, [])
    # The longest name the menu's list takes.
    card.fresh()
    title = "GB/" + "n" * 232 + ".gb"
    card.put(f"ROMS/{title}", game_boy(0x1B))
    card.put(f"Saves/gambatte_p2/{title}/{'n' * 232}.srm", a)
    card.put(f"Saves/mgba_p2/{title}/{'n' * 232}.srm", b)
    assert card.ask(title, "mgba", "gambatte", "c")[:2] == (0, ["both"])
    assert card.files()[f"mgba_p2/{title}/{'n' * 232}.srm"] == a and b in card.files().values()

    # A cut before every change, and a card that is full from there on. The old emulator's
    # files never change. The new one's name holds its old save or the carried one, whole,
    # and once it is replaced the old one is kept. Starting again finishes the work.
    card.tool = tool
    # No game starts with another emulator unless the card took the note.
    game()
    assert card.ask(pet, "mgba", "gambatte", "s", 1, True)[:2] == (3, ["only-old"]) and card.note(pet) is None


    def clock_game():
        game(0x10, a, b)
        card.put(f"Saves/{gambatte}.rtc", struct.pack("<Q", now - 5000))
        card.put(f"Saves/{mgba}.rtc", struct.pack("<10IQ", *[1] * 10, now - 9), 1_600_000_000)

    def disc_game():
        cd("U")
        card.put(points + ".state.auto", b"resume" * 1000)

    def none_yet():
        game(0x10, a)
        card.put(f"Saves/{gambatte}.rtc", struct.pack("<Q", now - 5000))
    steps = 0
    for prepare, title, to, came, name, loser, winner in (
            (clock_game, pet, "mgba", "gambatte", f"{mgba}.srm", b, a),
            (none_yet, pet, "mgba", "gambatte", f"{mgba}.srm", None, a),
            (disc_game, disc, "genesis_plus_gx", "picodrive", genesis % "U", old, new)):
        prepare()
        source = {k: v for k, v in card.files().items() if k.startswith(came)}
        assert card.ask(title, to, came, "c")[0] == 0
        whole = card.files(), card.files("States") if (data / "States").exists() else {}
        for full in (False, True):
            cut = 0
            while True:
                cut += 1
                prepare()
                status, _, said = card.ask(title, to, came, "c", cut, full)
                files = card.files()
                assert {k: v for k, v in files.items() if k.startswith(came)} == source
                assert files.get(name) in (loser, winner), (name, cut, full)
                assert loser is None or files[name] == loser or files[name + ".bird-1"] == loser, (cut, full)
                states = card.files("States") if (data / "States").exists() else {}
                if title == disc:
                    assert b"resume" * 1000 in states.values()
                    # An old resume point must not stand beside the new save.
                    assert files[name] == loser or not any(k.endswith(".auto") for k in states)
                if status == 0:
                    break
                assert status == (3 if full else 99), said
                assert not full or not any(p.name == ".bird-carry" for p in data.rglob("*"))
                steps += 1
                assert card.ask(title, to, came, "cc")[0] == 0
                files = card.files()
                files.pop(".bird-carry", None)
                assert (files, {k: v for k, v in (card.files("States") if (data / "States").exists() else {}).items()
                                if not k.startswith(".bird")}) == whole, (cut, full)
    assert steps > 60, steps

    # The check before it, in the native owner.
    from systemd_fixture import systemd_flags
    cc, cflags, libs = systemd_flags()
    (tmp / "check.c").write_text(CHECK)
    fake = tmp / "fake"
    fake.write_text(f'#!/bin/sh\necho "$*" >>{tmp}/called\nexit ${{STATUS:-0}}\n')
    fake.chmod(0o755)
    screen, seen = tmp / "screen", tmp / "seen"
    screen.write_text(f'#!/bin/sh\necho "$*" >>{seen}\nexit 1\n')
    screen.chmod(0o755)
    subprocess.run([cc, *cflags, "-O1", "-w", f'-DCARRY="{fake}"', f'-DASK="{screen}"', f'-DPART_SCREEN="{screen}"', *common, "-o", tmp / "check", tmp / "check.c", *libs],
                   check=True)

    def check(core, title=pet, status=0):
        called = tmp / "called"
        called.unlink(missing_ok=True)
        code = subprocess.run([tmp / "check", core, title, "/rom"], capture_output=True,
                              env=dict(os.environ, STATUS=str(status))).returncode
        return code, called.read_text().strip() if called.exists() else None
    card.fresh()
    (data / "Bird/state").mkdir(parents=True)
    (data / "Bird/state/saves-p2").touch()
    assert check("gambatte") == (0, None) and check("snes9x", "SNES/x.sfc") == (0, None)
    assert check("mgba") == (0, f"GB {pet} /rom mgba -")
    assert check("mgba", status=3)[0] == 3 and not seen.exists()
    # Nobody is sent back to the menu without a word: bird-carry fails, crashes, or an older build's saves stay behind.
    for status in 2, 127:
        assert check("mgba", status=status)[0] == 3 and "COULDN'T CHECK YOUR SAVES" in seen.read_text(), status
        seen.unlink()
    works = fake.read_text()
    fake.write_text("#!/bin/sh\nkill -SEGV $$\n")
    assert check("mgba")[0] == 3 and "COULDN'T CHECK YOUR SAVES" in seen.read_text()
    fake.write_text(works)
    seen.unlink()
    (data / "Bird/state/saves-p2").unlink()
    card.put(f"Saves/mgba_p1_{'a' * 64}_{'b' * 64}/{pet}/Pet & Go.srm", b"older")
    (data / "Saves/mgba_p2").write_text("not a folder")
    assert check("mgba") == (3, None) and "THE CARD CAN'T BE WRITTEN" in seen.read_text()
    seen.unlink()
    (data / "Saves/mgba_p2").unlink()
    (data / "Bird/state/saves-p2").touch()
    card.put(f"Saves/.cores/{pet}", b"mgba\n")
    assert check("mgba") == (0, None) and check("gambatte") == (0, f"GB {pet} /rom gambatte mgba")
    card.put(f"Saves/.cores/{pet}", b"?\n")     # a sync left it: asked whatever starts
    assert check("gambatte") == (0, f"GB {pet} /rom gambatte ?") and check("mgba") == (0, f"GB {pet} /rom mgba ?")
    card.put(f"Saves/.cores/{pet}", b"mgba\n")
    (run / "netplay").mkdir()
    (run / "netplay/args").touch()
    assert check("gambatte") == (0, None)       # two handhelds playing together
    shutil.rmtree(run / "netplay")
    # A note that can't be read, or a cut left empty, is no missing one. Nobody asks without a second emulator.
    card.put(f"Saves/.cores/{pet}", b"")
    assert check("gambatte") == (0, f"GB {pet} /rom gambatte ?")
    (data / f"Saves/.cores/{pet}").unlink()
    (data / f"Saves/.cores/{pet}").mkdir()
    (data / "Saves/.cores/SNES/x.sfc").mkdir(parents=True)
    assert check("gambatte") == (0, f"GB {pet} /rom gambatte ?") and check("snes9x", "SNES/x.sfc") == (0, None)
    (data / f"Saves/.cores/{pet}").rmdir()
    # Turned off while it asks: over at once, and nothing noted.
    fake.write_text("#!/bin/sh\nexec sleep 60\n")
    card.put("Saves/.cores/GB/other.gb", b"mgba\n")
    asking = subprocess.Popen([tmp / "check", "-", "GB/other.gb", "/rom", "owner"], stdout=subprocess.DEVNULL)
    time.sleep(0.5)
    assert asking.poll() is None
    asking.terminate()
    assert asking.wait(5) == 3
    # Both ways to start a game ask, the script after it knows the title.
    text = script.read_text()
    assert text.index("bird-scope owner") < text.index("bird-scope carry") < text.index("retroarch --bird-session")
    print(f"save carry: every decision, {steps} cuts and full cards")


with tempfile.TemporaryDirectory() as folder:
    main(Path(folder))
