#!/usr/bin/env python3
"""PSP games go on where they were left: the real emulator, on this computer.

    unshare -m python3 tools/cloud/check-psp-resume.py BUILD/PPSSPPSDL

BUILD is a build of the sources that tools/system/providers.sh prepares, with
its options, and SDL3 with SDL_OFFSCREEN on. Needs root for the private
mounts and Mesa's software renderer. The disc is our own: it adds one to the
word at 0x08900000 at every vblank.
"""
import os
import random
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def iso_entry(name, where, size, folder=0):
    n = 33 + len(name) + (len(name) + 1) % 2
    return (struct.pack("<BB", n, 0) + struct.pack("<I", where) + struct.pack(">I", where) +
            struct.pack("<I", size) + struct.pack(">I", size) + bytes(7) + bytes([folder, 0, 0]) +
            struct.pack("<HBBB", 1, 0, 1, len(name)) + name).ljust(n, b"\0")


def volume(root):
    return (b"\1CD001\1".ljust(156, b"\0") + iso_entry(b"\0", root, 2048, 2)).ljust(2048, b"\0")


def sfo(items):
    keys = data = index = b""
    for k, v in sorted(items.items()):
        raw = v.encode() + b"\0"
        room = (len(raw) + 3) & ~3
        index += struct.pack("<HHIII", len(keys), 0x204, len(raw), room, len(data))
        keys += k.encode() + b"\0"
        data += raw.ljust(room, b"\0")
    at = 20 + len(index)
    keys = keys.ljust((len(keys) + 3) & ~3, b"\0")
    return b"\0PSF" + struct.pack("<IIII", 0x101, at, at + len(keys), len(items)) + index + keys + data


base = 0x08804000
B = base + 256 + 52             # the import table
stubs, nids, name, entry = B + 32, B + 64, B + 80, B
jal = lambda i: 0x0C000000 | ((stubs + 8 * i) >> 2)
code = struct.pack("<26I", 0x3C100890, 0xAE000000,      # lui s0,0x0890; sw zero,0(s0)
    0x24040000, 0x240501E0, 0x24060110, jal(1), 0,      # sceDisplaySetMode(0, 480, 272)
    0x3C040400, 0x24050200, 0x24060003, 0x24070001, jal(2), 0,  # SetFrameBuf(0x04000000, 512, 8888, 1)
    jal(0), 0, 0x8E080000, 0x25080001, 0xAE080000,      # WaitVblankStart; ++*s0
    0x3C040400, 0x3C020001, 0x00822021, 0x24050200, 0x24060003, 0x24070001, 0x08000000 | ((base + 28) >> 2), 0)
module = struct.pack("<HBB28sIIIII", 0, 1, 1, b"BIRDTEST", 0, 0, 0, entry, entry + 20)
table = (struct.pack("<IHHBBHII", name, 0, 0x4001, 5, 0, 3, nids, stubs).ljust(32, b"\0") +
         struct.pack("<8I", *([0x03E00008, 0] * 4)) + struct.pack("<4I", 0x984C27E7, 0x0E20F177, 0x289D82FE, 0) +
         b"sceDisplay\0".ljust(16, b"\0"))
body = code.ljust(256, b"\0") + module + table
# Before that it makes the folder ms0:/PSP/SAVEDATA/ULUS99999X, so a test sees where saves go.
E = base + len(body)            # two import entries, stub, nid, name, path, start code
S, N, T, P, C = E + 40, E + 48, E + 52, E + 72, E + 108
body = (body.replace(module, module[:-8] + struct.pack("<II", E, E + 40)) + table[:20] +
        struct.pack("<IHHBBHII", T, 0, 0x4001, 5, 0, 1, N, S) + struct.pack("<3I", 0x03E00008, 0, 0x06A70004) +
        b"IoFileMgrForUser\0".ljust(20, b"\0") + b"ms0:/PSP/SAVEDATA/ULUS99999X\0".ljust(36, b"\0") +
        struct.pack("<7I", 0x3C040000 | P >> 16, 0x34840000 | P & 0xFFFF, 0x240501FF, 0x0C000000 | S >> 2, 0,
                    0x08000000 | base >> 2, 0))
segment = struct.pack("<8I", 1, 0x100, base, 0x100 + 256, len(body), len(body), 7, 0x40)
elf = (b"\x7fELF\1\1\1" + b"\0" * 9 + struct.pack("<HHIIIIIHHHHHH", 2, 8, 1, C, 52, 0, 0x10a23001, 52, 32, 1, 40, 0, 0) +
       segment).ljust(0x100, b"\0") + body


def disc(elf):
    s = sfo(dict(DISC_ID="ULUS99999", TITLE="Made up", CATEGORY="UG", DISC_VERSION="1.00", PSP_SYSTEM_VER="1.00"))
    here = lambda me, up: iso_entry(b"\0", me, 2048, 2) + iso_entry(b"\1", up, 2048, 2)
    sectors = {16: volume(20), 20: here(20, 20) + iso_entry(b"PSP_GAME", 21, 2048, 2),
               21: here(21, 20) + iso_entry(b"PARAM.SFO", 23, len(s)) + iso_entry(b"SYSDIR", 22, 2048, 2),
               22: here(22, 21) + iso_entry(b"EBOOT.BIN", 24, len(elf)), 23: s, 24: elf}
    data = b"".join(sectors.get(i, b"").ljust(2048, b"\0") for i in range(25))
    return data.ljust(300 * 2048, b"\0")


EXE = str(Path(sys.argv[1]).resolve())
RUN, ROMS = Path("/run/bird"), Path("/storage/roms")
CARD = ROMS / "savestates/psp/ppsspp-sa/bird"
SAVED = ROMS / "psp/PSP/SAVEDATA/ULUS99999X"
GAME = ROMS / "psp/game.iso"
games = 0


def play(seconds=4, writer=True, meanwhile=None, early=False, before=()):
    """One game until SIGTERM: its claim, and its log."""
    global games
    games += 1
    env = dict(os.environ, HOME="/storage", SDL_VIDEODRIVER="offscreen", SDL_AUDIODRIVER="dummy",
               LIBGL_ALWAYS_SOFTWARE="1", LP_NUM_THREADS="1", INVOCATION_ID=f"{games:032x}")
    if writer:
        env["BIRD_SAVE_WRITER"] = "1"
    with open(TMP / "log", "w") as log:
        p = subprocess.Popen([*before, EXE, "-d", "--pause-menu-exit", GAME], env=env, stdout=log, stderr=log)
        if meanwhile:
            meanwhile()
        time.sleep(seconds)
        assert p.poll() is None, (TMP / "log").read_text(errors="replace")[-3000:]
        p.terminate()
        # Before SDL listens the signal just ends it.
        assert p.wait(30) in ((0, -signal.SIGTERM) if early else (0,))
    assert not list(RUN.glob("saving-*"))
    return RUN / f"unsaved-{games:032x}", (TMP / "log").read_text(errors="replace")


def count(claim):
    """How far the game had come, from the RAM in the state it left."""
    data = (claim / "0.data").read_bytes()
    at = data.index(code) + 0xFC000
    return int.from_bytes(data[at:at + 4], "little")


def write(claim):
    assert subprocess.run([EXE, "--bird-write-save", claim.name[8:]], timeout=60).returncode == 0
    assert not claim.exists() and not list(RUN.glob("done-*")) and not list(CARD.glob(".*"))


def cards():
    return sorted(p.name[64:] for p in CARD.iterdir())


def check(what, good):
    print("ok  " if good else "FAIL", what, flush=True)
    if not good:
        raise SystemExit(1)


def main():
    claim, log = play()
    first = count(claim)
    # It reads its settings for the handheld's 720x480, before it knows the screen. SDL's screen here is another.
    check("drawn at the size the screen really has", "NotifyDisplayResized: 1024x768" in log)
    check("saves are where the resume point looks for them", SAVED.is_dir())
    write(claim)
    check("one point on the card", cards() == ["_resume.ppst"])
    point = next(CARD.iterdir())
    state = point.read_bytes()
    ahead = "the resume point was read ahead"
    claim, log = play()
    second = count(claim)
    check("goes on from the card", second > first + 100)
    check("  read while the game started", ahead in log and not (RUN / "psp-reading-ahead").exists())
    later, log = play()
    third = count(later)
    check("goes on from RAM before the card has it", third > second + 100 and ahead in log)
    write(claim)
    # Start by start the writer is a little later: before the program has chosen the copy, between, after.
    shutil.copytree(later, TMP / "later")
    chosen = set()
    for wait in range(0, 200, 25):
        if not later.exists():
            shutil.copytree(TMP / "later", later)
        claim, log = play(3, meanwhile=lambda: (time.sleep(wait / 1000), write(later)))
        assert count(claim) > third + 60, wait
        chosen.add(ahead in log)
        shutil.rmtree(claim)
    check(f"the writer ends while the game starts: goes on all the same {chosen}", True)
    (RUN / "psp-reading-ahead").touch()
    claim, log = play()
    check("one that took the program down is not read ahead", count(claim) > third + 100 and ahead not in log and
          not (RUN / "psp-reading-ahead").exists())
    write(claim)

    (SAVED / "DATA.BIN").write_bytes(b"from another handheld")
    claim, _ = play()
    check("a newer save starts normally", count(claim) < first + 100)
    write(claim)
    check("and the old point goes to the last slot", cards() == ["_4.ppst", "_resume.ppst"])
    held = point.with_name(point.name.replace("_resume", "_4")).read_bytes()

    for name, data in (("empty", b""), ("cut", state[:len(state) // 2]), ("not a state", b"x" * 99999),
                       ("damaged", state[:200] + bytes(5000) + state[5200:])):
        point.write_bytes(data)
        claim, _ = play(3)
        check(f"{name}: starts normally", count(claim) < first + 100)
        write(claim)
        kept = point.with_name(point.name.replace("_resume", "_kept"))
        if data:
            check("  and is kept", kept.read_bytes() == data)
        else:
            check("  and holds nothing up", not kept.exists() and point.stat().st_size > 1000)
    check("the slot was left alone", point.with_name(point.name.replace("_resume", "_4")).read_bytes() == held)

    # What an incompatible PPSSPP would find: a part it can't read.
    claim, _ = play(3)
    data = bytearray((claim / "0.data").read_bytes())
    at = data.index(b"sceKernelThread")
    data[at:at + 4] = b"XXXX"
    (claim / "0.data").write_bytes(data)
    write(claim)
    claim, log = play(6)
    check("unreadable inside: the game starts again, once", log.count("Load state failure") == 1 and count(claim) > 30)
    write(claim)

    (RUN / "psp-resume-trying").write_text(str(point))
    claim, _ = play(3)
    check("a point that took the emulator down is not tried twice",
          count(claim) < first + 100 and not (RUN / "psp-resume-trying").exists())
    write(claim)
    old = point.read_bytes()
    play(3, writer=False)
    check("without a writer nothing changes", point.read_bytes() == old and not list(RUN.glob("unsaved-*")))

    claim, _ = play(3)
    shutil.copytree(claim, TMP / "claim")
    seen = set()
    new = None
    for _ in range(60):
        if not claim.exists():
            shutil.copytree(TMP / "claim", claim)
        point.write_bytes(old)
        p = subprocess.Popen([EXE, "--bird-write-save", claim.name[8:]])
        time.sleep(random.random() * .06)
        p.kill()
        p.wait()
        now = point.read_bytes()
        assert now == old or not new or now == new
        # Killed between making its file and noting the name (once in about 1,000): an empty, hidden file stays.
        for left in CARD.glob(".*"):
            if not left.stat().st_size:
                left.unlink()
        seen.add(now == old)
        write(claim) if claim.exists() else shutil.rmtree(RUN / claim.name.replace("unsaved", "done"), True)
        for left in CARD.glob(".*"):
            raise SystemExit(f"left behind: {left}")
        new = new or point.read_bytes()
        assert point.read_bytes() == new != old
    check(f"writer killed 60 times: old or new, never less {seen}", True)

    for i in range(60):
        play(random.random() * .3, early=True)
        shutil.rmtree(RUN / f"unsaved-{games:032x}", True)
        for name in "psp-reading-ahead", "psp-resume-trying":
            (RUN / name).unlink(missing_ok=True)
    check("left 60 times in its first moments: it always ends", True)

    # Left while it still waits for its point: that is no fault of the point. On one core
    # the point, read at a lower priority, comes well after the game.
    trying, left = RUN / "psp-resume-trying", 0

    def asked():
        end = time.monotonic() + 10
        while not trying.exists() and time.monotonic() < end:
            time.sleep(.0005)

    for _ in range(20):
        claim, _ = play(0, meanwhile=asked, before=("taskset", "-c", "0"))
        left += not claim.exists()
        assert not trying.exists(), "the next start would begin the game anew"
        shutil.rmtree(claim, True)
    check(f"left while the point is loaded, {left} of 20 times before it was: the next start tries it again", left > 0)

    subprocess.run(["mount", "-o", "remount,size=60m", "/run/bird"], check=True)
    (RUN / "fill").write_bytes(bytes(30 << 20))
    play(3)
    check("no room in RAM: no claim, and the old point stays",
          not list(RUN.glob("unsaved-*")) and point.read_bytes() == new)


if __name__ == "__main__":
    subprocess.run("mount --make-rprivate / && mkdir -p /storage /run/bird && mount -t tmpfs t /storage && "
                   "mount -t tmpfs t /run/bird", shell=True, check=True)
    with tempfile.TemporaryDirectory() as directory:
        TMP = Path(directory)
        SAVED.parent.mkdir(parents=True)
        CARD.mkdir(parents=True)
        GAME.write_bytes(disc(elf))
        ini = Path("/storage/.config/ppsspp/PSP/SYSTEM/ppsspp.ini")
        ini.parent.mkdir(parents=True)
        ini.write_text("[General]\nFirstRun = False\n[Graphics]\nGraphicsBackend = 0 (OPENGL)\nVSync = False\n")
        main()
