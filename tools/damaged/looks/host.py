# SPDX-License-Identifier: GPL-2.0-or-later
"""Builds a look (launcher/NAME) into the damaged-file harness look.c, makes its card and runs cases.

  python3 -B tools/damaged/looks/host.py NAME [COUNT [SEED [CASE]]]

runs one by hand for as many cases as you like. The host tests run a few of each."""
import importlib.util
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools/look"))
import demo  # noqa: E402

spec = importlib.util.spec_from_file_location("damaged_host", HERE.parent / "apps/host.py")
apps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(apps)

STATE = "bird-data/Bird/state/"
CLOCK = ".config/bird-apps/clock/clock.tsv"
PICTURES = "bird-data/Bird/app-files/scraper/"
PLAYTIME = ".config/bird-apps/playtime/playtime-totals"
EXTENSIONS = {"GBA": "gba", "SNES": "sfc", "GB": "gb"}


def fnv(data, h=14695981039346656037):
    for byte in data:
        h = (h ^ byte) * 1099511628211 % 2**64
    return h


def pictures(add):
    """Box art of any colors and details for some games (apps/scraper/bird-art.h)."""
    some = random.Random(5)
    for folder, ext in EXTENSIONS.items():
        entries, blobs = [], b""
        for i, name in enumerate(demo.GAMES[folder]):
            w, h = ((208, 208), (288, 128), (96, 272), (0, 0))[i % 4]
            data = some.randbytes(w * h // 2 + ((w + 15) // 16) * ((h + 15) // 16) * 8)
            data += bytes(-len(data) % 512)
            text = lambda s, n: s.encode()[:n - 1].ljust(n, b"\0")
            about = (struct.pack("<HBB", 1990 + i, i % 5, 0) + text("Adventure", 28) + text("Somebody", 40)
                     + text("" if i % 2 else "Another", 40) + text("A long description. " * 30 if i % 3 else "", 400))
            at = len(blobs) // 512
            entries.append(struct.pack("<QQIHHB3sI", fnv(f"/storage/roms/{folder}/{name}.{ext}".encode()), i + 1, at, w, h,
                                       ord("B"), bytes(3), at + len(data) // 512))
            blobs += data + about
        body = b"".join(sorted(entries, key=lambda e: struct.unpack_from("<Q", e)))
        total = 14695981039346656037 ^ 1 ^ (len(entries) << 32)
        for word in struct.unpack(f"<{len(body) // 8}Q", body):
            total = (total ^ word) * 1099511628211 % 2**64
            total ^= total >> 32
        # The details of the first game are sector 0 of nothing: 0 means none.
        add(f"storage/{PICTURES}{folder}.a", struct.pack("<QQQII", 0x3154524144524942, 1, total, len(entries), 0) + body)
        add(f"storage/{PICTURES}{folder}.pix", blobs, "R")


def played():
    totals = ["bird-playtime 1", "b 0badf00d", "d 2026-12-20 4000 3600"]
    journal = ["g 0badf00d 12 1797000000 /storage/roms/GB/Tetris.gb", "e 0badf00d 900 1797000900 0"]
    for i, name in enumerate(demo.GAMES["GBA"]):
        path = f"/storage/roms/GBA/{name}.gba"
        totals += [f"t {i * 4000 + 60} {i + 1} {1797000000 + i} {path}", f"f {1700000000 + i * 86400} {path}"]
    for i, name in enumerate(demo.GAMES["SNES"]):
        at = 100 + i * 2000
        journal += [f"g 1badf00d {at} {1798000000 + at} /storage/roms/SNES/{name}.sfc", f"s 1badf00d {at + 200} {1798000200 + at}",
                    f"w 1badf00d {at + 900} {1798000900 + at}", f"e 1badf00d {at + 1800} {1798001800 + at} 0"]
    return "\n".join(totals) + "\n", "\n" + "\n\n".join(journal) + "\n"


def runs(w, h, colors=6):
    """A picture of Art Book's pack (tools/artbook/make-pack.py)."""
    some = random.Random(w * h)
    out = struct.pack("<HH", colors, 0) + struct.pack(f"<{colors}I", *(some.getrandbits(32) | 0xff000000 for _ in range(colors)))
    for _ in range(h):
        x = 0
        while x < w:
            n = min(some.randrange(1, 60), w - x)
            out += bytes((n, some.randrange(colors)))
            x += n
    return w, h, out


def letters(size):
    records, masks = b"", b""
    for i in range(191):
        w, h = i % (size // 2 + 1), size * 2 // 3
        records += struct.pack("<IbbBBBxxx", len(masks), 0, 3, w, h, w + 1)
        masks += b"\xf8" * ((w * h + 1) // 2)
    return size, size + 4, struct.pack("<BBBx", size, size + 4, size) + records + masks


def artbook(add):
    def pack(entries):
        table, data = b"", b""
        for name, (w, h, body) in sorted(entries.items()):
            table += struct.pack("<24sIIHH", name.encode(), 8 + 36 * len(entries) + len(data), len(body), w, h)
            data += body + bytes(-len(body) % 4)
        return b"ABN1" + struct.pack("<I", len(entries)) + table + data

    first = {"colors": (15, 1, struct.pack("<15I", *(0xff000000 | i * 0x111111 for i in range(15))))}
    first.update({f"f/{name}": letters(size) for name, size in
                  (("list", 18), ("bold", 16), ("text", 20), ("help", 12), ("logo", 24), ("name", 54))})
    first.update({f"i/{name}": runs(20, 14) for name in "a b x y lr ud bat0 bat25 bat50 bat75 bat100 batc date players".split()})
    first.update({f"r/menu-{name}": runs(230, 480) for name in "play listen read watch create tools recent manage quit".split()})
    more = {}
    for folder in demo.GAMES:
        more.update({f"s/{folder}": runs(230, 480), f"L/{folder}": runs(400, 100), f"l/{folder}": runs(200, 40)})
    add("opt/bird/theme/first.abn", pack(first), "O")
    add("storage/bird-data/Bird/app-files/artbook/systems.abn", pack(more), "O")


def phoebe(add):
    some = random.Random(9)
    add("opt/bird/theme/first.phb", b"PHB1" + struct.pack("<I", 1) + some.randbytes(100800), "O")
    add("storage/bird-data/Bird/app-files/phoebe/art.phb", b"PHB1" + struct.pack("<I", 9) + some.randbytes(9 * 100800), "O")


def warbler(add):
    sheets = ((275, 116), (344, 87), (136, 36), (108, 13), (155, 18), (42, 9), (58, 24), (307, 10), (68, 433), (68, 433),
              (92, 85), (275, 315), (275, 82), (280, 110))
    pixels = sum(w * h for w, h in sheets)
    add("storage/.config/bird-apps/warbler-deck/skin.bin",
        struct.pack("<II", 0x314b5357, pixels) + random.Random(3).randbytes((28 + pixels) * 4), "O")


def plumage(add):
    """The small made-up theme of its own test, on the card and in the start archive."""
    with tempfile.TemporaryDirectory() as made:
        subprocess.run(["node", ROOT / "tools/es-theme/test.mjs", made, "0"], check=True, stdout=subprocess.DEVNULL,
                       env=dict(os.environ, PLUMAGE_ART=made + "/art"))
        add("storage/bird-data/Bird/app-files/plumage/theme.bird", Path(made, "good/theme.bird").read_bytes(), "O")
        add("opt/bird/theme/start.bird", Path(made, "good/start.bird").read_bytes(), "O")
    records(add)


def records(add):
    totals, journal = played()
    add("storage/" + PLAYTIME, totals, "O")
    add("storage/" + STATE + "play-log", journal, "O")


# What each look has on the card, or in the start archive, besides the clock and the box art.
LOOKS = {
    "robin": lambda add: add("storage/" + STATE + "robin.txt", "413", "W"),
    "magpie": lambda add: add("storage/" + STATE + "magpie.txt", "magpie 1 400\n", "W"),
    "swift": lambda add: add("storage/" + STATE + "swift", "t 2\ns 5 100 200\ns 11 719 479\ns 0 0 0\ns 3 360 240\n", "W"),
    "lyrebird": lambda add: (add("storage/" + STATE + "lyrebird",
                                 "lyrebird 1\n1360\n/storage/roms/GBA/Golden Sun.gba\n", "W"),
                             add("storage/" + STATE + "start-picture-new.rgb", random.Random(1).randbytes(720 * 480 * 3), "O")),
    "treecreeper": records,
    "lifelist": records,
    "artbook": artbook,
    "goshawk": lambda add: add("opt/bird/theme/art.gsk", (ROOT / "apps/goshawk/art.gsk").read_bytes(), "O"),
    "phoebe": phoebe,
    "warbler": warbler,
    "plumage": plumage,
}

# Builds of a look that draw less often: every frame costs a test much more than a handheld.
# A made theme's program asks for play times and a game's details. Plumage's test theme has none, so that
# is done at the end (look.c).
# What waits in Dunnock, Art Book and Lorikeet comes and goes too quickly here for a press to fall into it.
OPTIONS = {"dunnock": ["-DLOOK_LAST=(saver = 1, dk_hold_ms = 1, look_waits())"],
           "artbook": ["-DLOOK_ANIMATE_AFTER_APPS", "-DLOOK_LAST=(saver = 1, look_apps_ready = 0, abn_systems_tried = 0, look_waits())"],
           "lorikeet": ["-DLOOK_LAST=(saver = 0, lo.wipe_way = 1, lo.next = boot_ms() + 99, lo.rest_due = 1, look_waits())"],
           "plumage": ["-DLOOK_LAST=(runtime_dir_fd = storage_dir_fd = -1, ms_played_read = 0, ms_fetch_played(), details())"],
           "pipit": ["-DLOOK_LAST=details()"],
           "lyrebird": ["-DLYREBIRD_MS=0U"], "goshawk": ["-DGOS_MOVES=0"],
           "warbler": ["-DWARBLER_STILL"], "lifelist": ["-DLL_TURN_MS=0U"]}


def make_card(name, folder):
    """Its list, "KIND PATH<tab>FILE": W, the look writes it; O, its own to read; R, others have it too; -, not damaged here."""
    card = Path(folder, "card")
    demo.create_card(card / "storage")
    lines = []

    def add(path, data, kind="-"):
        file = card / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data.encode() if isinstance(data, str) else data)
        lines.append(f"{kind} /{path}\t{file}\n")

    for path in ("library.catalog", "recent.txt", "favorites.txt", *(f"collections/{one}.txt" for one in demo.COLLECTIONS)):
        lines.append(f"- /storage/{STATE}{path}\t{card / 'storage' / STATE / path}\n")
    add("storage/" + CLOCK, "bird-clock 1\nzone\tEurope/Madrid\nhours\t12\n", "R")
    add("storage/bird-data/Bird/apps/installed.tsv",
        "bird-apps 1\napp\tscraper\t1\t1.0\t1\tSCRAPER\nrow\tscraper\ttools\tSCRAPER\nend\t2\n")
    # The tours walk the nine roots.
    add("storage/" + STATE + "home-style", "everything\n")
    add("run/bird/application-contract-ready", "")
    add("sys/class/power_supply/battery/capacity", "64\n")
    add("sys/class/power_supply/battery/status", "Discharging\n")
    add("storage/roms/GB/Tetris.gb", "")  # without the folder there is no card
    pictures(add)
    LOOKS.get(name, lambda add: None)(add)
    listed = Path(folder, "card.list")
    listed.write_text("".join(lines))
    return listed


def build(name, folder, *options):
    program = Path(folder, name)
    wraps = "-Wl," + ",".join("--wrap=" + call for call in apps.CALLS)
    # -O0: the compiler takes longer than the cases do.
    subprocess.run([apps.compiler(), "-std=gnu11", "-O0", "-g1", "-w", "-fsanitize=address,undefined",
                    "-fno-sanitize-recover=all", "-fno-sanitize=shift-base", apps.UNWRITTEN, "-D_GNU_SOURCE", f'-DBIRD_LOOK="{name}/look.h"',
                    wraps, *OPTIONS.get(name, ()), *options, "-o", program, HERE / "look.c"], check=True)
    return program


def run(program, listed, count, seed=1, *case, kind=None):
    os.environ["LOOK_CARD"] = str(listed)
    tour = ROOT / "tools" / program.name / "tour.txt"
    os.environ["LOOK_TOUR"] = str(tour if tour.exists() else ROOT / "tools/magpie/tour.txt")
    return apps.run(program, count, seed, *case, kind=kind)


def check(cases):
    """A host test: {look: ((kind, count[, seed]), ...)}."""
    apps.ready()
    with tempfile.TemporaryDirectory() as work:
        for name, kinds in cases.items():
            if name == "plumage" and not shutil.which("node"):
                print("skip - plumage: no node to make its theme")
                continue
            folder = Path(work, name + "-files")
            folder.mkdir()
            program, listed = build(name, folder), make_card(name, folder)
            for kind, count, *seed in kinds:
                print(f"{name}, {('files it reads', 'while it writes')[kind]}: {run(program, listed, count, *seed, kind=kind)}")


if __name__ == "__main__":
    if len(sys.argv) < 2 or not (ROOT / "launcher" / sys.argv[1] / "look.h").exists():
        sys.exit("usage: host.py LOOK [COUNT [SEED [CASE]]]")
    apps.ready()
    with tempfile.TemporaryDirectory() as work:
        print(run(build(sys.argv[1], work), make_card(sys.argv[1], work), *(sys.argv[2:] or ["1000"])))
