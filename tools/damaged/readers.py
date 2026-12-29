#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Small programs of the handheld that read one or two files of the card:

  readers.py [COUNT] [--seed N] [--only TEXT]

notice: why a port did not run (bird-port-notice.py)
emulators: Settings > Applications > Emulators (tools/system/emulators.py)
card: the look at the card's free-space record (card_map.py)
themes: what themes.py takes from the card
link: where a resume point goes back after playing together (bird-link.sh)
None may end with an exception that its caller doesn't expect."""
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import damage

ROOT = Path(__file__).resolve().parents[2]


def load(path):
    path = ROOT/path
    if str(path.parent) not in sys.path:
        sys.path.append(str(path.parent))
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def each(files, rng, count, most, only):
    """(case, what to do, what undoes it) for the damage of each of files."""
    for path in files:
        good = path.read_bytes()
        for name, data in [*damage.spoil(good, rng, count, most), ("folder", "folder"), ("gone", None)]:
            if only in f"{path.name} {name}":
                damage.place(path, data)
                yield f"{path.name} {name}", contextlib.nullcontext
                damage.place(path, good)
        if only in f"{path.name} can't be read":
            yield f"{path.name} can't be read", lambda path=path: damage.broken(path)


def notice(top, rng, count, most, only):
    program = load("bird-port-notice.py")
    ports, log, word = top/"ports", top/"exit.log", top/"notice"
    for folder, items in (("alpha", ["Alpha.sh"]), ("sprout", ["SPROUT.sh", "sprout"])):
        (ports/folder).mkdir(parents=True)
        (ports/folder/"port.json").write_text(json.dumps({"items": items, "attr": {
            "title": "-SPROUT-", "rtr": False, "inst": "Copy the files.\n", "runtime": ["frt.squashfs"]}}))
    (ports/"SPROUT.sh").write_text('GAMEDIR="/$directory/ports/sprout"\nharbourmaster runtime_check frt\n')
    log.write_text("Bird foreground exit request uptime=99.00\n")
    word.write_text("nothing\n")

    def look(own):
        said = program.message(str(ports/"SPROUT.sh"), 100.0, 103.0, word, ports, log)
        if said:
            title, text = said
            text = [program.plain(title).replace("\n", " ")[:program.TITLE_COLUMNS], program.shown(text)
                    if hasattr(program, "shown") else program.wrap(text)]
            assert not any("\0" in t for t in text) and len(text[1].encode()) < 128 << 10, "the screen can't take it"
        assert said or own, "no notice, though the port's own files are good"

    files = [ports/"sprout/port.json", ports/"SPROUT.sh", ports/"alpha/port.json", log, word]
    for case, around in each(files, rng, count, most, only):
        def job(own=case.startswith(("port.json", "SPROUT", "exit.log", "notice"))):
            with around():
                look(own)
        yield f"notice {case}", damage.run(job)
    for name, text in (("a long text", "x " * 200000), ("a runtime of another kind", None)):
        good = files[0].read_bytes()
        port = json.loads(good)
        port["attr"].update({"inst": text, "runtime": []} if text else {"runtime": 7})
        files[0].write_text(json.dumps(port))
        yield f"notice {name}", damage.run(lambda: look(False))
        files[0].write_bytes(good)
    yield "notice a folder can't be read", damage.run(lambda: in_broken(ports/"alpha", lambda: look(False)))
    yield "notice the ports can't be listed", damage.run(lambda: in_broken(ports, lambda: look(True)))


def in_broken(path, job):
    with damage.broken(path):
        job()


def emulators(top, rng, count, most, only):
    program = load("tools/system/emulators.py")
    program.DATA, program.REAL, program.CMDLINE = top/"data", top/"none", top/"cmdline"
    program.CMDLINE.write_text("a bird_release=v1 b\n")
    runtime, release = top/"data/Bird/runtime", top/"release"
    (runtime/"v1/packs").mkdir(parents=True)
    (release/"update").mkdir(parents=True)
    build = runtime/"v1.build.json"
    build.write_text(json.dumps({"release": "v1", "packs": {"ppsspp": [1, "a"], "arcade": [2, "b"]}}))
    (runtime/"v1/packs/ppsspp.birdpack").write_bytes(b"x")
    parts = release/"update/parts.tsv"
    parts.write_text("ppsspp\tPPSSPP\narcade\tArcade games\nother\tOther\n")
    for case, around in each([build, parts], rng, count, most, only):
        def job():
            with around():
                for name, title, on in program.rows(release):
                    assert name in program.BIG and title and isinstance(on, bool)
        yield f"emulators {case}", damage.run(job)


def volume():
    """A small exFAT volume: two folders, a file in pieces and one in one."""
    count, sector, heap = 400, 512, 16

    def entry(name, first, size, folder=False, contiguous=True):
        names = [name[i:i + 15] for i in range(0, len(name), 15)]
        out = struct.pack("<BBHH26x", 0x85, 1 + len(names), 0, 16 if folder else 32)
        out += struct.pack("<BBxB4xQ4xIQ", 0xC0, 3 if contiguous else 1, len(name), size, first, size)
        return out + b"".join(b"\xc1\0" + part.encode("utf-16-le").ljust(30, b"\0") for part in names)
    fat = [0] * (count + 2)
    fat[2] = fat[3] = fat[13] = 0xFFFFFFFF
    fat[10], fat[11], fat[20], fat[21] = 11, 20, 21, 13
    bits = bytearray((count + 7) // 8)
    for used in (2, 3, 4, 5, 6, 10, 11, 20, 21, 13, 30, 31):
        bits[used - 2 >> 3] |= 1 << (used - 2 & 7)
    clusters = {2: bytes(bits),
                3: struct.pack("<BB18xIQ", 0x81, 0, 2, len(bits)) + entry("Bird", 4, 512, True) + entry("ROMS", 5, 1024, True),
                4: entry("a note.txt", 30, 700), 5: entry("Zelda.sfc", 10, 2500, contiguous=False)}
    image = bytearray((heap + count) * sector)
    image[3:11] = b"EXFAT   "
    struct.pack_into("<IIIII", image, 80, 4, 4, heap, count, 3)
    image[108], image[109] = 9, 0
    struct.pack_into(f"<{count + 2}I", image, 4 * sector, *fat)
    for cluster, body in clusters.items():
        at = (heap + cluster - 2) * sector
        image[at:at + len(body)] = body
    return bytes(image)


def card(top, rng, count, most, only):
    program = load("kernel/rocknix/provision/card_map.py")
    good, path = volume(), top/"card"
    # The parts that say something: the start, the table and the two folders.
    places = (*range(80, 110), *range(2048, 2048 + 140), *range(8192, 8192 + 60), *range(8704, 8704 + 200), *range(9216, 9216 + 200),
              *range(9728, 9728 + 100))
    cases = [("whole", good), ("empty", b""), ("cut", good[:9000]), ("half", good[:4096])]
    # The top folder leads to itself, on a card of 512 MB. A card larger than it is. A short record.
    # The same for a file in pieces and a folder in one: their entries are in the clusters at 9728 and 8704.
    refused = "a folder without an end", "too many blocks", "a short record", "a file without an end", "a folder of 512 MB"
    size, blocks = 512 * ((1 << 20) - 100), 1 << 20
    # A record for so many blocks, in clusters 1000 to 1255.
    larger = ((92, blocks), (8704 + 20, 1000), (8704 + 24, blocks // 8), *((2048 + 4 * c, c + 1) for c in range(1000, 1255)))
    for name, changes in (("a file without an end", (*larger, (2048 + 4 * 11, 10), (9728 + 32 + 8, size), (9728 + 32 + 24, size))),
                          ("a folder of 512 MB", (*larger, (8704 + 64 + 8, size), (8704 + 64 + 24, size))),
                          ("a folder without an end", (*larger, (2048 + 4 * 3, 3))), ("too many blocks", ((92, 1 << 30),)),
                          ("a short record", ((8704 + 24, 2),))):
        now = bytearray(good)
        for at, value in changes:
            struct.pack_into("<I", now, at, value)
        cases.append((name, bytes(now)))
    for _ in range(count * 25):
        now = bytearray(good)
        for _ in range(rng.choice((1, 1, 2, 4))):
            now[rng.choice(places)] = rng.choice((0, 1, 2, 3, 127, 128, 255, rng.randrange(256)))
        cases.append(("bytes " + " ".join(f"{i}={now[i]}" for i in range(len(good)) if now[i] != good[i]), bytes(now)))
    for name, data in cases:
        if only not in name:
            continue
        # As large as a card is, without room for it here.
        path.write_bytes(data)
        if len(data) == len(good):
            os.truncate(path, 1 << 30)

        def job():
            try:
                found = program.Volume(path).faults()
            except (ValueError, OSError):
                assert name != "whole"
            else:
                assert name != "whole" or not found, found
                assert name not in refused, "taken for a card that can be read"
        yield f"card {name}", damage.run(job)


def themes(top, rng, count, most, only):
    program = load("kernel/rocknix/provision/themes.py")
    data = top/"data"
    state = data/program.STATE
    wav = b"RIFF" + struct.pack("<I", 36 + 2000) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 48000, 96000, 2, 16) + \
        b"data" + struct.pack("<I", 2000) + b"\1\2" * 1000
    listed = data/"Bird/apps/installed.tsv"
    files = {listed: b"bird-apps 1\napp\tplain\t1\t1\t1000\tPLAIN\napp\twren\t3\t1\t1000\tWREN\napp\tplumage\t2\t1\t1000\tPLUMAGE\nend\t3\n",
             data/program.HOME_SETTING: b"systems\n", data/program.HOME_TILES: b"play recent\n", data/program.OWN_FILE: b"T" * 3000,
             data/program.MADE_FILE: b"M" * 3000, state/"theme-choice-plain": b"12\n", data/program.HOME_REFUSED: b"v1\nx\n",
             data/f"Bird/app-files/{program.MADE_APP}/sounds/move.wav": wav, state/"wallpaper-12.xrgb": b"x"}
    for path, body in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    said = []
    console = SimpleNamespace(ask=lambda *a: False, tell=lambda *a: said.append(a), show=lambda *a: None)
    here = SimpleNamespace(console=console, work=top/"run/bird-update", data=data, flash=top/"flash", running="v1",
                           charged=lambda: True)
    here.work.mkdir(parents=True)
    program.chosen = lambda flash: None
    for case, around in each(list(files), rng, count, most, only):
        def job():
            with around():
                for theme in ("plain", "wren", "gone", program.HOME, program.PICTURE, program.OWN, program.MADE):
                    with contextlib.suppress(OSError, ValueError):   # what each caller expects
                        program.installed(data, theme, "v1")
                    program.choice(data, theme)
                program.look_sounds(data, top/"run", program.MADE)
                for theme in ("plain", "wren"):
                    assert program.run(here, [theme]) in (0, 1)
                if case.startswith("installed.tsv") and "UTF-8" in case:
                    assert program.installed(data, "plain") == "1", "a line of another app hides this one"
        yield f"themes {case}", damage.run(job)
    # A photo that says it is as large as the card.
    large = data/program.STAGED
    large.touch()
    os.truncate(large, 3 << 30)

    def photo():
        program.start_archive = lambda path: b""
        program.fitted = lambda *a, **k: (b"", b"")
        assert program.run(here, ["picture"]) == 0
        assert said[-1] == ("NOTHING CHANGED",), "the other pictures are not offered"
    (here.flash/"bird-releases/v1").mkdir(parents=True)
    yield "themes a photo of 3 GB", damage.run(photo)


def link(top, rng, count, most, only):
    card, record = top/"Bird", top/"Bird/state/link-resume"
    copy, save, state = card/"link-backup/core/FC/A.nes", top/"Saves/FC/A.nes", top/"States/core/FC/A.nes"
    aside = copy.with_name("A.nes.resume")
    good = f"{copy}\n{save}\n{state}\n".encode()
    env = {**os.environ, "BIRD_LINK_CARD": str(card), "BIRD_PLAYER_NOW": str(top/"none"), "BIRD_NETPLAY_DIR": str(top/"run"),
           "BIRD_PSP_CONFIG": str(top/"no.ini"), "BIRD_LINK_BT_MARK": str(top/"no-mark"), "BIRD_LINK_LOG": str(top/"log"),
           "BIRD_WIFI_WANTED": str(top/"no"), "BIRD_NETWORK_PROGRAM": "true"}
    cases = [*damage.spoil(good, rng, count, most), ("gone", None), ("whole", good),
             *((f"line {n} is another place", good.replace(str(p).encode() + b"\n", b"/nowhere\n")) for n, p in enumerate((copy, save, state), 1)),
             *((f"line {n} is another game's", good.replace(str(p).encode() + b"\n", str(p).encode()[:-5] + b"B.nes\n"))
               for n, p in enumerate((copy, save, state), 1)),
             *((f"line {n} is on another card", good.replace(str(p).encode(), b"/nowhere" + str(p).encode()))
               for n, p in enumerate((copy, save, state), 1))]
    for case, data in cases:
        if only not in case:
            continue
        for traded in (False, True):
            subprocess.run(["rm", "-rf", card, top/"Saves", top/"States"], check=True)
            for folder in (record.parent, copy, aside, save, state, *(p.with_name("B.nes") for p in (copy, save, state))):
                folder.mkdir(parents=True)
            (copy/"A.srm").write_text("before")
            (save/"A.srm").write_text("traded" if traded else "before")
            (aside/"A.state.auto").write_text("resume")
            damage.place(record, data)
            subprocess.run(["bash", ROOT/"tools/system/bird-link.sh", "tidy"], env=env, capture_output=True, timeout=20)
            back, there = state/"A.state.auto", aside/"A.state.auto"
            here = [p for p in (back, there) if p.exists()]
            wrong = None
            if not here or any(p.read_text() != "resume" for p in here):
                wrong = "the resume point is gone"
            elif traded and back.exists():
                wrong = "the resume point would undo the trade"
            elif case == "whole" and not traded and (there.exists() or record.exists() or not back.exists()):
                wrong = "a good note doesn't bring the resume point back"
            elif not back.exists() and not traded and data is not None and case != "empty":
                notes = [p.read_bytes() for p in (record, record.with_name("link-resume.damaged")) if p.exists()]
                if data not in notes:
                    wrong = "the resume point stays away, and the note of its place is gone"
            yield f"link {case}, {'traded' if traded else 'as it was'}", wrong


def work(rng, count, only="", most=None):
    which, _, rest = only.partition(" ")
    for part in (notice, emulators, card, themes, link):
        if part.__name__.startswith(which) or not which:
            with tempfile.TemporaryDirectory(prefix="bird-damaged-", dir=damage.MEMORY) as tmp:
                yield from part(Path(tmp), rng, count, most, rest)


if __name__ == "__main__":
    sys.exit(damage.main(work, __doc__))
