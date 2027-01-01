#!/usr/bin/env python3
"""Convert made-up cards of other systems to birdOS and back.

Every card is an ordinary file, made with the usual tools: mke2fs, mkfs.fat,
mtools and FATtools. What comes out is read by FATtools, fsck.exfat, bird-grow
and bird-fat-check, never by the converter's own reader alone.
"""
from concurrent.futures import ThreadPoolExecutor
import contextlib
import functools
import hashlib
import http.server
import importlib.util
import io
import json
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import zipfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/"kernel/rocknix/provision"))
os.environ["PATH"] += ":/usr/sbin:/sbin:/usr/local/go/bin"


def skip(why):
    print(f"SKIP: {why}")
    sys.exit(77)


if not importlib.util.find_spec("FATtools"):
    skip("FATtools missing")
for tool in ("mksquashfs", "go", "clang", "mformat", "mcopy", "mdel", "mkfs.fat", "fsck.fat", "fsck.exfat", "mke2fs", "debugfs", "sfdisk", "node"):
    if not shutil.which(tool):
        skip(f"{tool} missing")

from FATtools import Volume  # noqa: E402
import card_parts  # noqa: E402
import image  # noqa: E402
from image import assemble_files, empty_data  # noqa: E402
import packed  # noqa: E402
from layout import Partition, geometry  # noqa: E402
sys.path.insert(0, str(ROOT/"converter"))
from names import load  # noqa: E402

MIB = 1 << 20
SIZE = 3000*MIB
rng = random.Random(7)


def run(*command, ok=True, **more):
    r = subprocess.run([str(c) for c in command], capture_output=True, text=True, **more)
    assert (r.returncode == 0) == ok, f"{command}\n{r.stdout}\n{r.stderr}"
    return r.stdout if ok else r.stderr


def write(tree, files):
    for name, body in files.items():
        path = tree/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body if isinstance(body, bytes) else body.encode())
        os.utime(path, (1_700_000_000, 1_700_000_000))
    return tree


def table(card, parts):
    """An MBR with (start MiB, size MiB, type), the fourth and later logical."""
    lines = "label: dos\n" + "".join(f"start={s*2048}, size={n*2048}, type={t}\n" for s, n, t in parts)
    with open(card, "wb") as f:
        f.truncate(SIZE)
    run("sfdisk", "-q", card, input=lines)


def place(card, part, at):
    run("dd", f"if={part}", f"of={card}", "bs=1M", f"seek={at}", "conv=notrunc,sparse")
    part.unlink()


def ext4(work, tree, mib, *options):
    out = work/"ext4.img"
    run("mke2fs", "-q", "-t", "ext4", *options, "-d", tree, out, f"{mib}M")
    return out


def fat(work, tree, mib):
    out = work/"fat.img"
    with open(out, "wb") as f:
        f.truncate(mib*MIB)
    run("mkfs.fat", "-F", "32", out)
    # Leave a hole early on, so later files lie in pieces.
    (work/"gap").write_bytes(b"x"*200_000)
    for name in ("gap1", "gap2"):
        run("mcopy", "-i", out, work/"gap", f"::{name}")
    run("mdel", "-i", out, "::gap1")
    run("mcopy", "-m", "-s", "-i", out, *sorted(tree.iterdir()), "::")
    run("mdel", "-i", out, "::gap2")
    return out


def exfat(work, tree, start, mib):
    shutil.rmtree(work/"data", ignore_errors=True)
    shutil.copytree(tree, work/"data")
    (work/"data.img").unlink(missing_ok=True)
    image.exfat(work, Partition(1, start*2048, mib*2048, 7))
    return work/"data.img"


SYSTEM = {"etc/os-release": "NAME=old\n", "usr/bin/thing": b"\x7fELF"*999, "bin/sh": b"\x7fELF"}
GAME = {n: rng.randbytes(size) for n, size in
        (("red", 300_000), ("zelda", 700_001), ("metroid", 1_500_000), ("mario", 262_144), ("sonic", 512_000), ("disc", 5_000_000))}
SAVE = {n: rng.randbytes(32768) for n in ("red", "zelda", "metroid", "mario", "sonic")}
SAVE["mario"] = SAVE["mario"][:5000]    # no cartridge has this size, so the emulator matters
MEGA = b"\0"*0x100 + b"SEGA MEGA DRIVE ".ljust(0xB0) + b"RA%b" + b"\0"*80
SONG, BOOK, PNG = rng.randbytes(400_000), rng.randbytes(90_000), b"\x89PNG" + rng.randbytes(2000)


def pieces(path, size):
    """A file with holes, in two thousand pieces."""
    with open(path, "wb") as f:
        for i in range(0, 4001, 2):
            f.seek(i*4096)
            f.write(b"%08d" % i*64)
        f.truncate(size)


def mucollection(path):
    return f"{path}\nfolder\nname\n"


def muos(work, card, extra=None):
    with zipfile.ZipFile(archive := io.BytesIO(), "w", zipfile.ZIP_DEFLATED) as out:
        out.writestr("Read me.txt", "hello"), out.writestr("Zip.md", MEGA % b"\xb0")
    zipped = archive.getvalue()
    table(card, ((16, 64, "c"), (80, 256, "83"), (400, 2500, "7")))
    place(card, fat(work, write(work/"m1", {"boot.img": b"boot"*99}), 64), 16)
    place(card, ext4(work, write(work/"m2", SYSTEM), 256), 80)
    tree = write(work/"m3", {
        "ROMS/Nintendo Game Boy/Red (USA).gb": GAME["red"],          # by what is in it
        "ROMS/gba/Zelda.gba": GAME["zelda"], "ROMS/gba/hacks/Zelda.gba": GAME["metroid"],
        "ROMS/snes/Mario.sfc": GAME["mario"], "ROMS/PSX/Disc/Disc.cue": "FILE Disc.bin\n", "ROMS/PSX/Disc/Disc.bin": GAME["disc"],
        "ROMS/Homebrew/thing.xyz": b"what is this",
        "MUOS/bios/scph1001.bin": b"bios"*1000,
        "MUOS/save/file/Gambatte/Red (USA).srm": SAVE["red"],
        "MUOS/save/file/mGBA/Zelda.srm": SAVE["zelda"],              # two games of this name
        "MUOS/save/file/Snes9x 2005/Mario.srm": SAVE["mario"],       # another emulator
        # Files that say themselves that any emulator reads them, and some that don't.
        "ROMS/snes/Luigi.sfc": b"luigi", "MUOS/save/file/Snes9x 2005/Luigi.srm": SAVE["red"][:8192],
        "ROMS/gba/Wars.gba": b"wars", "MUOS/save/file/gpSP/Wars.srm": SAVE["red"]*4,
        # Two different saves of one game: our own emulator's, wherever it stands, else neither. Two alike are one.
        "ROMS/gba/Two.gba": b"two", "MUOS/save/file/gpSP/Two.srm": SAVE["red"]*4, "MUOS/save/file/mGBA/Two.srm": SAVE["zelda"]*4,
        "ROMS/snes/Doubt.sfc": b"doubt", "MUOS/save/file/Snes9x 2005/Doubt.srm": SAVE["red"][:8192],
        "MUOS/save/file/Snes9x 2010/Doubt.srm": SAVE["zelda"][:8192],
        "ROMS/snes/Alike.sfc": b"alike", "MUOS/save/file/Snes9x 2005/Alike.srm": SAVE["red"][:8192],
        "MUOS/save/file/Snes9x 2010/Alike.srm": SAVE["red"][:8192],
        "ROMS/megadrive/Plain.md": MEGA % b"\xf8", "MUOS/save/file/PicoDrive/Plain.srm": SAVE["red"][:700],
        "ROMS/megadrive/Chip.md": MEGA % b"\xe8", "MUOS/save/file/PicoDrive/Chip.srm": SAVE["red"][:512],
        "ROMS/megadrive/Zip.zip": zipped, "MUOS/save/file/PicoDrive/Zip.srm": SAVE["red"][:8192],
        "MUOS/save/file/PCSX-ReARMed/Disc.srm": b"no card" + SAVE["red"]*4,
        "MUOS/save/state/Gambatte/Red (USA).state1": b"state"*100,
        "MUOS/info/catalogue/Nintendo Game Boy/box/Red (USA).png": PNG,
        "MUOS/info/catalogue/Nintendo Game Boy/box/Gone.png": PNG,
        "MUOS/info/collection/Best of/Red (USA)-6A83E737.cfg": mucollection("/mnt/union/ROMS/Nintendo Game Boy/Red (USA).gb"),
        "MUOS/info/collection/Best of/Mario-11111111.cfg": mucollection("/mnt/mmc/ROMS/snes/Mario.sfc"),
        "MUOS/info/collection/Mario-11111111.cfg": mucollection("/mnt/mmc/ROMS/snes/Mario.sfc"),
        "MUOS/info/collection/Lost-22222222.cfg": mucollection("/mnt/mmc/ROMS/snes/Lost.sfc"),
        "MUOS/theme/active.txt": "x", "Music/Album/01 Söng.mp3": SONG, "Music/mix.m3u": "#EXTM3U\n/mnt/mmc/Music/Album/01 Söng.mp3\nAlbum\\01 Söng.mp3\ngone.mp3\n",
        "Books/Story.epub": BOOK, ".DS_Store": b"x", "ROMS/gba/._Zelda.gba": b"x", "note.txt": "hello",
        **(extra or {}),
    })
    place(card, exfat(work, tree, 400, 2500), 400)
    return ({
        "ROMS/GB/Red (USA).gb": GAME["red"], "ROMS/GBA/Zelda.gba": GAME["zelda"], "ROMS/GBA/hacks/Zelda.gba": GAME["metroid"],
        "ROMS/SNES/Mario.sfc": GAME["mario"], "ROMS/PS/Disc/Disc.cue": b"FILE Disc.bin\n", "ROMS/PS/Disc/Disc.bin": GAME["disc"],
        "ROMS/bios/scph1001.bin": b"bios"*1000, "ROMS/GB/images/Red (USA).png": PNG,
        "Saves/gambatte_p2/GB/Red (USA).gb/Red (USA).srm": SAVE["red"],
        "Saves/mgba_p2/GBA/Zelda.gba/Zelda.srm": SAVE["zelda"],
        "ROMS/SNES/Luigi.sfc": b"luigi", "Saves/snes9x_p2/SNES/Luigi.sfc/Luigi.srm": SAVE["red"][:8192],
        "ROMS/GBA/Wars.gba": b"wars", "Saves/mgba_p2/GBA/Wars.gba/Wars.srm": SAVE["red"]*4,
        "ROMS/GBA/Two.gba": b"two", "Saves/mgba_p2/GBA/Two.gba/Two.srm": SAVE["zelda"]*4, "ROMS/SNES/Doubt.sfc": b"doubt",
        "ROMS/SNES/Alike.sfc": b"alike", "Saves/snes9x_p2/SNES/Alike.sfc/Alike.srm": SAVE["red"][:8192],
        "ROMS/MD/Plain.md": MEGA % b"\xf8", "Saves/genesis_plus_gx_p2/MD/Plain.md/Plain.srm": SAVE["red"][:700],
        "ROMS/MD/Zip.zip": zipped, "Saves/genesis_plus_gx_p2/MD/Zip.zip/Zip.srm": SAVE["red"][:8192],
        "ROMS/MD/Chip.md": MEGA % b"\xe8", "Saves/pcsx_rearmed_p2/PS/Disc/Disc.cue/Disc.srm": b"no card" + SAVE["red"]*4,
        "Bird/state/favorites.txt": b"/storage/roms/SNES/Mario.sfc\n",
        "Bird/state/collections/Best of.txt": b"/storage/roms/SNES/Mario.sfc\n/storage/roms/GB/Red (USA).gb\n",
        "MEDIA/LISTEN/Music/Album/01 Söng.mp3": SONG,
        "MEDIA/LISTEN/Music/mix.m3u": "#EXTM3U\nAlbum/01 Söng.mp3\nAlbum/01 Söng.mp3\ngone.mp3\n".encode(),
        "MEDIA/READ/Books/Story.epub": BOOK,
    }, {"3:ROMS/Homebrew/thing.xyz", "3:MUOS/save/file/Snes9x 2005/Mario.srm", "3:MUOS/save/file/PicoDrive/Chip.srm", "3:MUOS/save/file/gpSP/Two.srm",
        "3:MUOS/save/file/Snes9x 2005/Doubt.srm", "3:MUOS/save/file/Snes9x 2010/Doubt.srm", "3:MUOS/save/state/Gambatte/Red (USA).state1",
        "3:MUOS/info/catalogue/Nintendo Game Boy/box/Gone.png", "3:MUOS/theme/active.txt", "3:note.txt", "1: 1 file", "2: all 3 files",
        "3:MUOS/info/collection/Lost-22222222.cfg > /mnt/mmc/ROMS/snes/Lost.sfc", "3:Music/mix.m3u > gone.mp3"},
        {("folder", "Homebrew")}, [])


GAMELIST = """<?xml version="1.0"?>
<gameList><game><path>./Zelda.gba</path><name>Zelda &amp; co</name><image>./images/Zelda-image.png</image><favorite>true</favorite></game>
<game><path>./hacks/Metroid.gba</path></game></gameList>"""


def knulli(work, card, extra=None):
    # A logical partition behind an extended one, as real cards have.
    with open(card, "wb") as f:
        f.truncate(SIZE)
    run("sfdisk", "-q", card, input="label: dos\nstart=32768,size=131072,type=c\nstart=163840,size=524288,type=83\n"
        "start=700000,type=f\nstart=819200,size=5000000,type=83\n")
    place(card, fat(work, write(work/"k1", {"boot/batocera": b"b"*5000}), 64), 16)
    place(card, ext4(work, write(work/"k2", SYSTEM), 256), 80)
    tree = write(work/"k3", {
        "system/batocera.conf": 'gba.core=mgba\nsnes.core=snes9x_next\ngb["Red.gb"].core=gambatte\n',
        "system/configs/emulationstation/collections/custom-Road trip.cfg": "/userdata/roms/gba/hacks/Metroid.gba\n/userdata/roms/gb/Red.gb\n",
        "roms/gba/Zelda.gba": GAME["zelda"], "roms/gba/hacks/Metroid.gba": GAME["metroid"], "roms/gba/gamelist.xml": GAMELIST,
        "roms/gba/images/Zelda-image.png": PNG, "roms/gb/Red.gb": GAME["red"], "roms/snes/Mario.sfc": GAME["mario"],
        "roms/megadrive/Sonic: 1?.md": GAME["sonic"], "roms/ports/Game.sh": "#!/bin/sh\n", "roms/ports/game/data": b"d"*7000,
        "saves/gba/Zelda.srm": SAVE["zelda"], "saves/gb/Red.srm": SAVE["red"], "saves/snes/Mario.srm": SAVE["mario"],
        "saves/megadrive/Sonic: 1?.srm": SAVE["sonic"], "saves/gba/Zelda.state.auto": b"s"*50,
        "bios/gba_bios.bin": b"g"*16384, "screenshots/shot.png": PNG, "music/a.mp3": SONG,
        **(extra or {}),
    })
    os.symlink("a.mp3", tree/"music/b.mp3")
    pieces(tree/"roms/gba/pieces.bin", 4000*4096+512)  # mke2fs loses a hole at the end with inline_data
    place(card, ext4(work, tree, 2441, "-O", "inline_data", "-I", "256"), 400)
    return ({
        "ROMS/GBA/Zelda.gba": GAME["zelda"], "ROMS/GBA/hacks/Metroid.gba": GAME["metroid"], "ROMS/GBA/gamelist.xml": GAMELIST.encode(),
        "ROMS/GBA/images/Zelda-image.png": PNG, "ROMS/GB/Red.gb": GAME["red"], "ROMS/SNES/Mario.sfc": GAME["mario"],
        "ROMS/MD/Sonic_ 1_.md": GAME["sonic"], "ROMS/Ports/Game.sh": b"#!/bin/sh\n", "ROMS/Ports/game/data": b"d"*7000,
        "ROMS/GBA/pieces.bin": (work/"k3/roms/gba/pieces.bin").read_bytes(), "ROMS/bios/gba_bios.bin": b"g"*16384, "ROMS/screenshots/shot.png": PNG,
        "Saves/mgba_p2/GBA/Zelda.gba/Zelda.srm": SAVE["zelda"], "Saves/gambatte_p2/GB/Red.gb/Red.srm": SAVE["red"],
        "Saves/genesis_plus_gx_p2/MD/Sonic_ 1_.md/Sonic_ 1_.srm": SAVE["sonic"],
        "Bird/state/favorites.txt": b"/storage/roms/GBA/Zelda.gba\n",
        "Bird/state/collections/Road trip.txt": b"/storage/roms/GBA/hacks/Metroid.gba\n/storage/roms/GB/Red.gb\n",
        "MEDIA/LISTEN/music/a.mp3": SONG,
    }, {"5:system/batocera.conf", "5:saves/snes/Mario.srm", "5:saves/gba/Zelda.state.auto", "5:music/b.mp3", "1: 1 file", "2: all 3 files"},
        set(), ["-same", "MD"])


def rocknix(work, card, extra=None, data_mib=2800):
    table(card, ((16, 128, "c"), (144, data_mib, "83")))
    place(card, fat(work, write(work/"r1", {"KERNEL": b"k"*5000}), 128), 16)
    tree = write(work/"r2", {
        ".config/emulationstation/es_settings.cfg": "x", ".config/retroarch/retroarch.cfg": "x",
        ".config/system/configs/system.cfg": "gba.core=mgba\n",
        "roms/gba/Zelda.gba": GAME["zelda"], "roms/gba/Zelda.srm": SAVE["zelda"], "roms/savestates/gba/Zelda.state": b"s"*50,
        "roms/bios/x.bin": b"b", "roms/snes/Mario.sfc": GAME["mario"], "roms/snes/Mario.srm": SAVE["mario"],
        **(extra or {}),
    })
    pieces(tree/"roms/gba/pieces.bin", 4007*4096)
    place(card, ext4(work, tree, data_mib, "-b", "1024", "-O", "^extent,^64bit"), 144)
    return ({
        "ROMS/GBA/Zelda.gba": GAME["zelda"], "Saves/mgba_p2/GBA/Zelda.gba/Zelda.srm": SAVE["zelda"], "ROMS/bios/x.bin": b"b",
        "ROMS/SNES/Mario.sfc": GAME["mario"], "ROMS/GBA/pieces.bin": (tree/"roms/gba/pieces.bin").read_bytes(),
    }, {"2:.config/emulationstation/es_settings.cfg", "2:.config/retroarch/retroarch.cfg", "2:.config/system/configs/system.cfg",
        "2:roms/savestates/gba/Zelda.state", "2:roms/snes/Mario.srm", "1: 1 file"}, {("core", "SNES")}, [])


def packed_zip(how):
    with zipfile.ZipFile(out := io.BytesIO(), "w", how) as z:
        z.writestr(zipfile.ZipInfo("rom.1"), b"rom"*999, how)
    return out.getvalue()


def stock(work, card, extra=None):
    # GPT, with the games first and the system behind, as Anbernic ships it.
    with open(card, "wb") as f:
        f.truncate(SIZE)
    run("sfdisk", "-q", card, input="label: gpt\nstart=73728,size=4096000,type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7\n"
        "start=4169728,size=32768\nstart=4202496,size=1048576\n")
    # Its first stage lies over the end of the table's list, from entry 57 on.
    with open(card, "r+b") as f:
        f.seek(16*512)
        f.write(b"\x10\x00\x00\xeaeGON.BT0" + random.Random(9).randbytes(60000))
    raw = work/"env"
    raw.write_bytes(random.Random(8).randbytes(16*MIB))
    place(card, raw, 2036)
    place(card, ext4(work, write(work/"s3", SYSTEM), 512), 2052)
    tree = write(work/"s1", {
        "Roms/GBA/Zelda.gba": GAME["zelda"], "Roms/GBA/Imgs/Zelda.png": PNG, "Roms/SFC/Mario.sfc": GAME["mario"],
        "Roms/SFC/a rather long name that needs several pieces to store (Japan) (Rev 1).sfc": GAME["metroid"],
        "Roms/ARCADE/thing.zip": b"zip", "Roms/VARCADE/tall.zip": b"zip2",
        # One arcade game twice, packed in two ways.
        "Roms/MAME/twice.zip": packed_zip(zipfile.ZIP_STORED), "Roms/VARCADE/twice.zip": packed_zip(zipfile.ZIP_DEFLATED),
        "saves_RA/Roms/GBA/Zelda.srm": SAVE["zelda"], "states_RA/Roms/GBA/Zelda.state": b"s",
        "bios/gba_bios.bin": b"g"*16384, "anbernic/bezels/x.png": PNG,
        "lists/content_favorites.lpl": json.dumps({"items": [{"path": "/mnt/mmc/Roms/SFC/Mario.sfc"}, {"path": "/mnt/mmc/Roms/GBA/Zelda.gba"}]}),
        **(extra or {}),
    })
    place(card, fat(work, tree, 2000), 36)
    return ({
        "ROMS/GBA/Zelda.gba": GAME["zelda"], "ROMS/GBA/Imgs/Zelda.png": PNG, "ROMS/SNES/Mario.sfc": GAME["mario"],
        "ROMS/SNES/a rather long name that needs several pieces to store (Japan) (Rev 1).sfc": GAME["metroid"],
        "ROMS/FBNEO/thing.zip": b"zip", "ROMS/MAME/tall.zip": b"zip2", "ROMS/MAME/twice.zip": packed_zip(zipfile.ZIP_STORED), "ROMS/bios/gba_bios.bin": b"g"*16384,
        "Saves/mgba_p2/GBA/Zelda.gba/Zelda.srm": SAVE["zelda"],
        "Bird/state/favorites.txt": b"/storage/roms/SNES/Mario.sfc\n/storage/roms/GBA/Zelda.gba\n",
    }, {"3: all 3 files", "1:states_RA/Roms/GBA/Zelda.state", "1:anbernic/bezels/x.png"}, set(),
        ["-same", "GBA", "-folder", "ARCADE=FBNEO"])


def paperplane(work, card, extra=None):
    """As its 0.2.0 image and its first start leave it: the games in entry 3, behind an empty
    fourth partition, and no settings.txt until somebody changes a setting."""
    table(card, ((16, 64, "b"), (80, 256, "83"), (400, 2592, "c"), (336, 64, "83")))
    place(card, fat(work, write(work/"p1", {"card.txt": "LAYOUT=1\n"}), 64), 16)
    place(card, ext4(work, write(work/"p2", SYSTEM), 256), 80)
    tree = write(work/"p3", {
        "Roms/gba/Sub/Zelda.gba": GAME["zelda"], "Roms/wonderswancolor/Klon.wsc": GAME["red"], "Roms/snes/Mario.sfc": GAME["mario"],
        "Roms/snes/boxart/Mario.png": PNG, "Saves/gba/Zelda.srm": SAVE["zelda"], "Saves/snes/Mario.srm": SAVE["mario"],
        "Saves/PSP/SAVEDATA/A/DATA.BIN": b"d"*50, "States/snes/Mario.state": b"s", "Bios/gba_bios.bin": b"g"*16384,
        "README.txt": "PaperPlane game partition.", "PaperPlane/logs/boot-00001.txt": "log", "Screenshots/a.png": PNG, **(extra or {}),
    })
    place(card, fat(work, tree, 2592), 400)
    return ({
        "ROMS/GBA/Sub/Zelda.gba": GAME["zelda"], "ROMS/WS/Klon.wsc": GAME["red"], "ROMS/SNES/Mario.sfc": GAME["mario"],
        "ROMS/SNES/boxart/Mario.png": PNG, "Saves/mgba_p2/GBA/Sub/Zelda.gba/Zelda.srm": SAVE["zelda"],
        "ROMS/bios/gba_bios.bin": b"g"*16384, "ROMS/screenshots/a.png": PNG,
    }, {"1: 1 file", "2: all 3 files", "3:Saves/snes/Mario.srm", "3:Saves/PSP/SAVEDATA/A/DATA.BIN", "3:States/snes/Mario.state",
        "3:README.txt", "3:PaperPlane/logs/boot-00001.txt"}, {("core", "SNES")}, [])


def unknown(work, card):
    """No system at all: a card filled on a computer, some of it RetroPie's,
    and formatted without a partition table."""
    with open(card, "wb") as f:
        f.truncate(SIZE)
    tree = write(work/"u1", {
        "Nintendo - Game Boy/Red.gb": GAME["red"], "Game Boy Advance (GBA)/Zelda.gba": GAME["zelda"],
        "RetroPie/roms/snes/Mario.sfc": GAME["mario"], "RetroPie/BIOS/x.bin": b"b", "Games/Sega Mega Drive/Sonic.md": GAME["sonic"],
        "Games/Cave.vec": b"v"*900, "Loose.gbc": GAME["metroid"], "README.md": "not a game", "Media/Music/a.mp3": SONG,
        "Work/plan.gba.txt": "private", "Ports/Game.sh": "#!/bin/sh\n",
    })
    place(card, fat(work, tree, 2900), 0)
    return ({
        "ROMS/GB/Red.gb": GAME["red"], "ROMS/GBA/Zelda.gba": GAME["zelda"], "ROMS/SNES/Mario.sfc": GAME["mario"],
        "ROMS/bios/x.bin": b"b", "ROMS/MD/Sonic.md": GAME["sonic"], "ROMS/VECTREX/Cave.vec": b"v"*900,
        "ROMS/GBC/Loose.gbc": GAME["metroid"], "MEDIA/LISTEN/Music/a.mp3": SONG, "ROMS/Ports/Game.sh": b"#!/bin/sh\n",
    }, {"1:README.md", "1:Work/plan.gba.txt"}, set(), [])


def birdos(work, card, extra=None):
    """A birdOS card goes over as it is, with what belongs to a second card."""
    table(card, ((16, 128, "c"), (144, 2800, "7")))
    place(card, fat(work, write(work/"b1", {"SYSTEM": b"s"*5000}), 128), 16)
    same = {
        "ROMS/SNES/Mario.sfc": GAME["mario"], "MEDIA/READ/Story.epub": BOOK,
        "Saves/snes9x_p2/SNES/Mario.sfc/Mario.srm": SAVE["mario"],
        "Saves/snes9x_p2/SNES/Mario.sfc@04552b55/Mario.srm": SAVE["zelda"],
        "Saves/.games/SNES/Mario.sfc": b"0123456789abcdef\n",
        "States/snes9x_p2/SNES/Mario.sfc@04552b55/Mario.state": b"s"*70,
        "Bird/state/favorites.txt": b"/storage/roms/SNES/.sd2/sfc/Mario.sfc\n",
        **(extra or {}),
    }
    tree = write(work/"b2", {**same, "Bird/layout": "bird-layout-v1-A\n", "Bird/state/save-profile": "bird-saves-v1\n",
                             "Bird/library/report.txt": "old"})
    place(card, exfat(work, tree, 144, 2800), 144)
    return same, {"1: 1 file", "2:Bird/layout", "2:Bird/state/save-profile", "2:Bird/library/report.txt"}, set(), []


def bird_image(work):
    (work/"boot/bird-releases/v1").mkdir(parents=True)
    for name in ("mount-storage.sh", "SYSTEM"):
        (work/"boot"/name).touch()
    # The small files in one, as every build since 19.
    run("mksquashfs", ROOT/"kernel/rocknix/stock-root", work/"boot/bird-releases/v1/bird.sqfs", *packed.FLAGS)
    (work/"boot/bird-grow").write_text("x")
    (work/"uboot.bin").write_bytes(b"not a loader\n"*100)
    data = empty_data(work, "A")
    (data/"Bird/runtime/v1").mkdir()
    (data/"Bird/runtime/v1/SYSTEM").write_bytes(rng.randbytes(4 << 20))
    (data/"Bird/runtime/v1/packs").mkdir()
    for part in ("koreader", "ppsspp", "scummvm", "ds"):
        (data/f"Bird/runtime/v1/packs/{part}.birdpack").write_bytes(rng.randbytes(300_000))
    for name, size in (("choices.txt", 4096), ("state/home-tiles", 128), *((f"state/{file}", 16) for _, file in card_parts.WORDS), (f"state/{card_parts.TESTERS[1]}", 512)):
        (data/"Bird"/name).write_bytes(b" "*(size-1) + b"\n")
    assemble_files(work, geometry("A", (144 + 2048)*2048), work/"birdos.img", host_fs=True, grow=True)
    return work/"birdos.img"


@contextlib.contextmanager
def serving(page):
    web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(quiet, directory=page))
    threading.Thread(target=web.serve_forever, daemon=True).start()
    try:
        yield {**os.environ, "BIRD_PAGE": f"http://127.0.0.1:{web.server_port}/"}
    finally:
        web.shutdown()
        web.server_close()


def fetched(work, app, bird, base):
    """The app fetches birdOS in pieces from the page, as a browser does."""
    page = work/"page"
    page.mkdir()
    card_parts.split(bird, page/"card", "v1", "Bird/runtime/v1/packs", "Bird/choices.txt", "Bird/state/home-tiles",
                     unsigned_fixture=True)
    catalog = json.loads((ROOT/"site/catalog.json").read_text())
    catalog["offer"]["download"] = {"release": "v1", "sha256": sum_of(page/"card/card.json")}
    (page/"catalog.json").write_text(json.dumps(catalog))
    (work/"get").mkdir()
    with serving(page) as env:
        out = run(app, "get", "-part", "scummvm", work/"get", env=env).strip()
        assert out == run(app, "get", "-part", "scummvm", work/"get", env=env).strip() and len(list((work/"get").iterdir())) == 1
        (page/"card/000.gz").write_bytes(b"x"*(page/"card/000.gz").stat().st_size)
        assert "damaged" in run(app, "get", work/"get", ok=False, env=env)
    raw = work/"fetched.img"
    with open(raw, "wb") as f:
        subprocess.run(["gzip", "-dc", out], stdout=f, check=True)
    got, parts = files(raw, 144*MIB), {n.split("/")[-1][:-9] for n in base if n.endswith(".birdpack")}
    text = got.pop("Bird/choices.txt").decode()
    assert text.split() == ["bird-choices", "1", "ds", "koreader", "ppsspp", "scummvm"], text  # Standard, and what was asked for
    assert got.pop("Bird/state/home-tiles").split() == [t.encode() for t in catalog["menu"]["tiles"]]
    assert got == {k: v for k, v in base.items() if k not in ("Bird/choices.txt", "Bird/state/home-tiles")} and len(parts) == 4
    out = run(app, "get", work/"get", env={**os.environ, "BIRD_PAGE": "http://127.0.0.1:1/"}, ok=False)
    assert "can't be reached" in out
    raw.unlink()


JOIN = """
const {readFileSync, writeFileSync} = require('node:fs');
const [dir, out, choices, tiles] = process.argv.slice(2);
const read = async f => new Uint8Array(readFileSync(dir + '/' + f)).buffer;
birdCompose.compose(JSON.parse(readFileSync(dir + '/card.json')), ['koreader'], {choices, tiles}, read)
  .then(async b => writeFileSync(out, Buffer.from(await b.arrayBuffer())));
"""


def as_the_page(work, app, bird):
    """Leaving parts out gives the very card that site/compose.js makes."""
    page = work/"page"
    catalog = json.loads((page/"catalog.json").read_text())
    catalog["presets"] = [{"id": "standard", "options": []}]
    (page/"catalog.json").write_text(json.dumps(catalog))
    card_parts.split(bird, page/"card2", "v1", "Bird/runtime/v1/packs", "Bird/choices.txt", "Bird/state/home-tiles",
                     unsigned_fixture=True)
    shutil.rmtree(page/"card")
    (page/"card2").rename(page/"card")
    with serving(page) as env:
        ours = run(app, "get", "-part", "koreader", work/"get", env=env).strip()
    (work/"join.js").write_text((ROOT/"site/compose.js").read_text() + JOIN)
    run("node", work/"join.js", page/"card", work/"js.gz", "bird-choices 1\n-ds\nkoreader\n-ppsspp\n-scummvm\n",
        " ".join(catalog["menu"]["tiles"]) + "\n")
    a, b = (subprocess.run(["sh", "-c", 'gzip -dc "$1" | sha256sum', "sh", f], capture_output=True, check=True).stdout for f in (ours, work/"js.gz"))
    assert a == b, "the page and the app make different cards"
    return ours


class quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def files(card, start):
    """Everything on BIRD-DATA, read by code that shares nothing with the app."""
    out = {}
    with open(card, "rb") as f:
        data = card_parts.Data(f)
        assert data.base == start

        def walk(prefix, clusters):
            for name, (_, attributes, first, size, flat) in data.listing(clusters).items():
                chain = data.chain(first, size, flat) if size else []
                if attributes & 0x10:
                    walk(f"{prefix}{name}/", chain)
                else:
                    out[prefix+name] = b"".join(data.read(data.at(c), data.cluster) for c in chain)[:size]
        walk("", data.root_clusters())
    return out


def sum_of(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def names():
    """How the handheld reads the folder names of other cards."""
    index = load(ROOT/"bird-library-index.py")
    known = {a for d, aliases in index.ROM_ALIASES.items() for a in (d, *aliases)}
    tried = known | {f"Any Console ({n})" for n in known} | {f"Nintendo - {n.title()}" for n in known} | {f"SEGA {n}" for n in known}
    tried |= {"what", "arcade", " gba ", "Game Boy (what)", "Foo - Game Boy", "Pok\u00e9mon Mini", "Poke\u0301mon Mini", "PORTS"}
    return json.dumps({n: index.system_for(n) or "" for n in tried})


def only_make(out):
    """The made-up cards and a stand-in for birdOS, for a try on another computer."""
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="bird-converter.") as name:
        work = Path(name)
        (work/"bird").mkdir()
        made = {"birdos.img": bird_image(work/"bird")}
        for make in (muos, knulli, rocknix, stock, unknown):
            (work/make.__name__).mkdir()
            made[f"{make.__name__}.card"] = work/f"{make.__name__}.img"
            make(work/make.__name__, made[f"{make.__name__}.card"])
        for to, path in made.items():
            with open(out/f"{to}.gz", "wb") as f:
                subprocess.run(["gzip", "-1c", path], stdout=f, check=True)


def main():
    if sys.argv[1:2] == ["--make"]:
        return only_make(Path(sys.argv[2]))
    run(sys.executable, ROOT/"converter/names.py", "--check")
    with tempfile.TemporaryDirectory(prefix="bird-converter.") as name:
        work = Path(name)
        app = work/"bird-converter"
        env = {**os.environ, "CGO_ENABLED": "0", "GOFLAGS": "-mod=mod", "GOTOOLCHAIN": "local"}
        run("go", "vet", ".", cwd=ROOT/"converter", env=env)
        run("go", "build", "-trimpath", "-ldflags", "-s -w", "-o", app, ".", cwd=ROOT/"converter", env=env)
        for system, arch in (("darwin", "arm64"), ("windows", "amd64")):
            run("go", "vet", ".", cwd=ROOT/"converter", env={**env, "GOOS": system, "GOARCH": arch})
        image.run("clang", "-DBIRD_FAT_CHECK_HOST", ROOT/"launcher/bird-fat-check.c", "-o", work/"fat-check")
        run("clang", "-DBIRD_GROW_HOST", ROOT/"launcher/bird-grow.c", "-o", work/"grow")
        (work/"bird").mkdir()
        bird = bird_image(work/"bird")
        base = files(bird, 144*MIB)
        (work/"net").mkdir()
        fetched(work/"net", app, bird, base)
        less = as_the_page(work/"net", app, bird)
        print("ok - birdOS from its page, in pieces")
        with open(f"{bird}.gz", "wb") as f:
            subprocess.run(["gzip", "-1c", bird], stdout=f, check=True)
        cards = work/"cards"
        cards.mkdir()
        def convert(make):
            kind = make.__name__
            folder = work/kind
            folder.mkdir()
            card, backup = cards/f"{kind}.img", folder/f"{kind}.birdbackup"
            want, kept, questions, options = make(folder, card)
            run("cp", "--sparse=always", card, folder/"was.img")
            # Looking changes nothing.
            before = sum_of(card)
            seen = json.loads(run(app, "preview", card, bird, backup))
            assert seen["system"] == kind and not backup.exists() and sum_of(card) == before
            # Two cards: the old one is only read, and the copy in between is no backup.
            copy, new = folder/"on-its-way.birdmove", folder/"new.img"
            if want:
                run(app, "move-off", *options, card, bird, copy)
                assert sum_of(card) == before and copy.stat().st_size < sum(map(len, want.values())) + 64*MIB
                run("cp", "--sparse=always", card, new)
                assert "still the old card" in run(app, "move-on", "-erase", new, copy, ok=False) and sum_of(new) == before
                with open(new, "wb") as f:
                    f.truncate(SIZE + 512*MIB)
                assert "is erased" in run(app, "move-on", new, copy, ok=False)
                assert "not a complete backup" in run(app, "back", "-other", new, copy, ok=False)
                run(app, "move-on", "-erase", new, copy)
                got = files(new, 144*MIB)
                note = json.loads(got.pop("Bird/library/converted.json"))
                assert note["from"] == kind and not note["backup"]
                assert got == {**base, **want}, (kind, got.keys() ^ (base | want).keys())
                run(work/"fat-check", new)
                assert not copy.exists() and "Only on the old card" in copy.with_suffix(".txt").read_text()
                new.unlink()
            args = [app, "convert", *options, card, Path(f"{bird}.gz") if kind == "stock" else bird, backup]
            plan = json.loads(run(*args))
            assert {k["path"] for k in plan["kept"]} == kept, (kind, {k["path"] for k in plan["kept"]} ^ kept)
            assert {(q["kind"], q["key"]) for q in plan["questions"] or [] if not q.get("given")} == questions, plan["questions"]
            got = files(card, 144*MIB)
            note = json.loads(got.pop("Bird/library/converted.json"))
            assert note["from"] == kind
            assert got == {**base, **want}, (kind, {k for k in got.keys() | (base | want).keys()
                                                    if got.get(k) != {**base, **want}.get(k)})
            # The checkers and the tools of the handheld agree.
            run(work/"fat-check", card)
            run("dd", f"if={card}", f"of={folder/'data.check'}", "bs=1M", "skip=144", "conv=sparse")
            run("fsck.exfat", "-n", folder/"data.check")
            (folder/"data.check").unlink()
            with open(card, "rb") as f, open(bird, "rb") as g:
                a, b = f.read(144*MIB), g.read(144*MIB)
                assert a[512:] == b[512:] and a[:474] == b[:474], "the loader or BIRD changed"
                assert struct.unpack_from("<I", a, 474)[0] == SIZE//512 - 144*2048, "BIRD-DATA must fill the card"
            now = sum_of(card)
            run(work/"grow", card, card)
            assert sum_of(card) == now, "nothing is left to grow"
            assert "On the new card" in Path(f"{backup}.txt").read_text()
            # And back. What was played on birdOS is saved first.
            keep = folder/f"{kind}-bird.birdbackup"
            assert "would be lost" in run(app, "back", card, backup, ok=False)
            assert "file of its own" in run(app, "back", "-keep", keep, "-report", backup, card, backup, ok=False)
            run(app, "back", "-keep", keep, card, backup)
            run(app, "back", "-drop", card, backup, ok=False)  # it is the old card now
            check = json.loads(run(app, "preview", *options, card, bird, folder/"none"))
            assert [m["to"] for m in check["moves"]] == [m["to"] for m in plan["moves"]]
            for option in ("-other",):  # and forward again from the saved birdOS card
                run(app, "back", option, card, keep)
                assert files(card, 144*MIB) == {**got, "Bird/library/converted.json": json.dumps(note, separators=(",", ":")).encode()}
                run(app, "back", option, card, backup)
            (folder/"was.img").replace(cards/f"{kind}.img")  # the Go tests compare every used byte
            keep.unlink()
            backup.unlink()
            print(f"ok - {kind} to birdOS and back")

        chosen = [make for make in (muos, knulli, rocknix, stock, paperplane, unknown, birdos) if make.__name__ in sys.argv[1:] or not sys.argv[1:]]
        with ThreadPoolExecutor(3) as pool:
            jobs = [pool.submit(convert, make) for make in chosen]
        failed = [job.exception() for job in jobs if job.exception()]
        assert not failed, "\n\n".join(map(str, failed))
        if sys.argv[1:]:
            return
        out = run("go", "test", "-count=1", "-v", ".", cwd=ROOT/"converter",
                  env={**env, "BIRD_CARDS": str(cards), "BIRD_IMAGE": str(bird), "BIRD_NAMES": names()})
        assert "SKIP" not in out, out
        print("ok - cut off at many writes, finished and taken back each time")


if __name__ == "__main__":
    main()
