#!/usr/bin/env python3
"""Where a file goes (docs/TRANSFER.md): one set of cases for the transfer page, run by
node with its ZIP reading and code, and for apps/files/place.py on the handheld."""
import hashlib
import hmac
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CARD = {"cores": {"GBA": "mgba", "GB": "gambatte", "PS": "pcsx_rearmed", "N64": "mupen64plus_next"}, "saves": True,
        "games": ["ROMS/GBA/On Card.gba", "ROMS/GB/Twice.gb", "ROMS/GBA/Twice.gba", "ROMS/NDS/Cards.nds",
                  "ROMS/N64/Race.z64", "ROMS/PS/Quest/Quest.cue"]}


def iso(system):
    data = bytearray(17 * 2048)
    data[16 * 2048:16 * 2048 + 40] = b"\1CD001\1\0" + system.ljust(32)
    return bytes(data)


def raw(system):
    data = bytearray(17 * 2352)
    data[16 * 2352 + 24:16 * 2352 + 64] = b"\1CD001\1\0" + system.ljust(32)
    return bytes(data)


def compare(got, want):
    wrong = {k: (got.get(k), want.get(k)) for k in {*got, *want} if got.get(k) != want.get(k)}
    for name, (is_, should) in sorted(wrong.items()):
        print(f"FAIL - {name}: {is_!r}, not {should!r}")
    if wrong:
        sys.exit(1)


def on_handheld(temporary, drop, want):
    subprocess.run([sys.executable, ROOT / "apps/file-transfer/make-page.py", "--tables", temporary / "tables.json"], check=True)
    sys.path.insert(0, str(ROOT / "apps/files"))
    import place
    items = [place.Item(p.relative_to(drop).as_posix(), place.Plain(p)) for p in sorted(drop.rglob("*")) if p.is_file()]
    sorter = place.Sorter(json.loads((temporary / "tables.json").read_text()), CARD | {"games": lambda: CARD["games"]})
    got = {t.item.path: t.dest or ("!" if t.kind == "refused" else " ".join(["?", *t.choices])) for t in sorter.sort(items)}
    # Its refusals speak of the handheld, the page's of sending.
    compare(got, {k: "!" if v.startswith("!") else v for k, v in want.items()})


def main():
    with tempfile.TemporaryDirectory(prefix="bird-page.") as temporary:
        temporary = Path(temporary)
        drop = temporary / "drop"

        def put(path, data=b"x"):
            path = drop / path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        def pack(path, files):
            path = drop / path
            path.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as out:
                for name, data in files.items():
                    out.writestr(name, data)

        want = {}
        put("Bird Game.gba"); want["Bird Game.gba"] = "ROMS/GBA/Bird Game.gba"
        # A name the card can't hold, which a Mac can't either.
        long = "Long: Name?.zip" if sys.platform == "linux" else "Long_ Name_.zip"
        pack(f"snes/RPG/{long}", {"a.bin": b"1"}); want[f"snes/RPG/{long}"] = "ROMS/SNES/RPG/Long_ Name_.zip"
        pack("One.zip", {"One.sfc": b"rom", "readme.txt": b"hi"}); want["One.zip"] = "ROMS/SNES/One.zip"
        pack("Disk.zip", {"Disk.d64": b"disk"}); want["Disk/Disk.d64"] = "ROMS/C64/Disk.d64"
        pack("Set.zip", {"a.gba": b"a", "b.gb": b"b"}); want["Set/a.gba"] = "ROMS/GBA/a.gba"; want["Set/b.gb"] = "ROMS/GB/b.gb"
        pack("fighter.zip", {"ft.01": b"a", "ft.02": b"b"}); want["fighter.zip"] = "? FBNEO MAME NEOGEO CPS1 CPS2 CPS3 NAOMI ATOMISWAVE HBMAME"
        pack("CPS2/other.zip", {"ot.01": b"a"}); want["CPS2/other.zip"] = "ROMS/CPS2/other.zip"
        put("neogeo.zip"); want["neogeo.zip"] = "ROMS/bios/neogeo.zip"
        put("DC_BOOT.BIN"); want["DC_BOOT.BIN"] = "ROMS/bios/dc/dc_boot.bin"
        put("cart.bin", b"\0" * 256 + b"SEGA MEGA DRIVE"); want["cart.bin"] = "ROMS/MD/cart.bin"
        put("small.bin", b"\0" * 4096); want["small.bin"] = "ROMS/A2600/small.bin"
        put("what.bin", b"\0" * 5000); want["what.bin"] = "? A2600 ATARI800 CHANNELF MD MEGADUCK ODYSSEY2 PLUS4 SEGAPICO SUPERVISION"
        put("film.iso", iso(b"PSP GAME")); want["film.iso"] = "ROMS/PSP/film.iso"
        put("wrong.iso", iso(b"PLAYSTATION")); want["wrong.iso"] = "! PlayStation doesn't open .iso files here. It opens .chd, .cue, .pbp, .m3u."
        put("d.chd", b"MComprHD" + b"\0" * 100 + b"CHGD"); want["d.chd"] = "ROMS/DREAMCAST/d.chd"
        put("Disc/Epic.cue", b'FILE "Epic (Track 1).bin" BINARY\n  TRACK 01 MODE2/2352\nFILE "Epic (Track 2).bin" BINARY\n')
        put("Disc/Epic (Track 1).bin", raw(b"PLAYSTATION")); put("Disc/Epic (Track 2).bin")
        for name in ("Epic.cue", "Epic (Track 1).bin", "Epic (Track 2).bin"):
            want[f"Disc/{name}"] = f"ROMS/PS/Epic/{name}"
        pack("Two.zip", {"Two.m3u": b"Two 1.cue\r\nTwo 2.cue\r\n", "Two 1.cue": b'FILE "Two 1.bin" BINARY\n', "Two 1.bin": b"SEGADISCSYSTEM  ",
                         "Two 2.cue": b'FILE "Two 2.bin" BINARY\n', "Two 2.bin": b"SEGADISCSYSTEM  "})
        for name in ("Two.m3u", "Two 1.cue", "Two 1.bin", "Two 2.cue", "Two 2.bin"):
            want[f"Two/{name}"] = f"ROMS/SEGACD/Two/{name}"
        pack("port.zip", {"My Port.sh": b"#!/bin/bash\n", "myport/port.json": b"{}", "myport/data/x.gba": b"x", "myport/run.sh": b""})
        for name in ("My Port.sh", "myport/port.json", "myport/data/x.gba", "myport/run.sh"):
            want[f"port/{name}"] = f"ROMS/Ports/{name}"
        put("Loose.sh", b"GAMEDIR=\"/$directory/ports/loosegame\"\n"); want["Loose.sh"] = "ROMS/Ports/Loose.sh"
        put("loosegame/a.dat"); want["loosegame/a.dat"] = "ROMS/Ports/loosegame/a.dat"
        put("Album/1.mp3"); want["Album/1.mp3"] = "MEDIA/LISTEN/Album/1.mp3"
        put("book.epub"); want["book.epub"] = "MEDIA/READ/book.epub"
        put("README.md"); put("Album/.DS_Store")
        put("On Card.srm", b"s" * 512); want["On Card.srm"] = "Saves/mgba_p2/GBA/On Card.gba/On Card.srm"
        put("on card.sav", b"s" * 512); want["on card.sav"] = "Saves/mgba_p2/GBA/On Card.gba/On Card.srm"
        put("x/On Card.sav", b"s" * 528); want["x/On Card.sav"] = "! This doesn't look like a plain save file."
        put("Bird Game.srm"); want["Bird Game.srm"] = "Saves/mgba_p2/GBA/Bird Game.gba/Bird Game.srm"
        put("Twice.srm"); want["Twice.srm"] = "? ROMS/GB/Twice.gb ROMS/GBA/Twice.gba"
        put("gb/Twice.srm"); want["gb/Twice.srm"] = "Saves/gambatte_p2/GB/Twice.gb/Twice.srm"
        put("Quest.mcr", b"m" * 131072); want["Quest.mcr"] = "Saves/pcsx_rearmed_p2/PS/Quest/Quest.cue/Quest.srm"
        put("Nobody.srm"); want["Nobody.srm"] = "! Its game isn't on the handheld. Send the game first, or both together."
        put("Cards.srm"); want["Cards.srm"] = "! This game keeps its saves in a way this handheld can't fill from here."
        put("Race.srm"); want["Race.srm"] = "Saves/mupen64plus_next_p2/N64/Race.z64/Race.srm"
        put("On Card.state1"); want["On Card.state1"] = "! Save states only work in the emulator that made them. Send the normal save instead."
        put("a.7z"); want["a.7z"] = "! Unpack it first. Only ZIP files open here."
        put("odd.xyz"); want["odd.xyz"] = "?"
        put("broken.zip", b"not a zip"); want["broken.zip"] = "! This ZIP is damaged or isn't one."

        on_handheld(temporary, drop, want)
        if not shutil.which("node"):
            print("SKIP: no node on this host, only the handheld's half ran")
            sys.exit(77)
        subprocess.run([sys.executable, ROOT / "apps/file-transfer/make-page.py", "--parts", temporary], check=True)
        (temporary / "run.js").write_text("""
const fs = require("fs"), path = require("path"), page = require("./sort.js");
const drop = path.join(__dirname, "drop"), items = [];
for (const name of fs.readdirSync(drop, { recursive: true }).sort()) {
  const full = path.join(drop, name);
  if (fs.statSync(full).isFile()) items.push({ path: name, source: new page.PlainFile(new File([fs.readFileSync(full)], path.basename(name))) });
}
(async () => {
  const card = JSON.parse(process.argv[2]), out = {};
  for (const t of await page.sortFiles(items, card)) out[t.from] = t.dest || (t.kind === "refused" ? "! " + t.why : ["?", ...(t.choices || [])].join(" "));
  const box = fs.readFileSync(path.join(__dirname, "big.zip")), read = [];
  for (const entry of await page.zipEntries(new Blob([box]))) {
    const whole = [], late = [];
    for await (const piece of entry.pieces(1000)) whole.push(...piece);
    for await (const piece of entry.pieces(1000, 1500)) late.push(...piece);
    read.push([entry.name, entry.size, page.hex(page.sha256(Buffer.concat(whole))), page.hex(page.sha256(Buffer.concat(late)))]);
  }
  fs.writeFileSync(path.join(__dirname, "made.zip"), Buffer.from(await page.zipOf([["Saves/é/a.srm", page.bytes("one"), Date.now()], ["b", new Uint8Array(0), 0]]).arrayBuffer()));
  console.log(JSON.stringify({ out, read, mac: page.hex(page.hmac(page.bytes("k".repeat(32)), page.bytes("text"))) }));
})();
""")
        body = bytes(range(256)) * 40
        with zipfile.ZipFile(temporary / "big.zip", "w") as out:
            out.writestr("deep/ä.bin", body, zipfile.ZIP_DEFLATED)
            out.writestr("plain.bin", body, zipfile.ZIP_STORED)
            with out.open(zipfile.ZipInfo("big64.bin"), "w", force_zip64=True) as one:
                one.write(body)
        done = subprocess.run(["node", temporary / "run.js", json.dumps(CARD)], capture_output=True, text=True)
        if done.returncode:
            sys.exit(done.stderr)
        got = json.loads(done.stdout)
        compare(got["out"], want)
        whole, late = hashlib.sha256(body).hexdigest(), hashlib.sha256(body[1500:]).hexdigest()
        assert got["read"] == [[n, len(body), whole, late] for n in ("deep/ä.bin", "plain.bin", "big64.bin")], got["read"]
        assert got["mac"] == hmac.new(b"k" * 32, b"text", hashlib.sha256).hexdigest()
        with zipfile.ZipFile(temporary / "made.zip") as made:
            assert made.testzip() is None and made.read("Saves/é/a.srm") == b"one" and made.read("b") == b""
        print(f"transfer page: ok ({len(want)} files sorted, twice)")


if __name__ == "__main__":
    main()
