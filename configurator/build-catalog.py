#!/usr/bin/env python3
"""Build the birdOS release configurator catalog (site/catalog.json).

Game systems are derived from the dispatcher's fixed path table in
kernel/rocknix/stock-root/run-content.sh (the runtime authority for which
emulator and core run each folder) and display names from
generate-launcher-catalog.py. Everything else comes from options.json.

Sizes come from pack-sizes.tsv, which `--measure INVENTORY` regenerates from a
SYSTEM output-inventory.tsv (kernel/work/*/output-inventory.tsv on the Mac).
Use `--measure-packs packs-manifest.json` for the built download sizes.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import re
import runpy
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
HERE = ROOT / "configurator"
RUN_CONTENT = ROOT / "kernel/rocknix/stock-root/run-content.sh"
LAUNCHER_CATALOG = ROOT / "generate-launcher-catalog.py"
OPTIONS = HERE / "options.json"
SIZES = HERE / "pack-sizes.tsv"
DOWNLOADS = HERE / "pack-downloads.tsv"
OUTPUT = ROOT / "site/catalog.json"
ALPHA_PARTS = ROOT / "tools/system/alpha-parts.py"
PRUNE_TOOL = ROOT / "kernel/rocknix/system-prune.py"
PRUNE_POLICY = ROOT / "kernel/rocknix/system-prune.tsv"

ARCADE = {"ATOMISWAVE", "CPS1", "CPS2", "CPS3", "FBNEO", "HBMAME", "MAME", "NAOMI", "NEOGEO"}
COMPUTERS = {"PC88", "PC98", "X1", "VIC20", "PLUS4", "C128", "PET", "AMIGA", "C64", "CPC", "EASYRPG", "SCUMMVM", "TIC80", "ZXS"}
# Systems whose core cannot run without user-supplied BIOS files.
BIOS = {
    "ATARIST": ["tos.img"],
    "PC88": ["quasi88/n88.rom"],
    "PC98": ["np2kai/bios.rom", "np2kai/font.bmp"],
    "3DO": ["panafz10.bin"],
    "CHANNELF": ["sl31253.bin", "sl31254.bin"],
    "ODYSSEY2": ["o2rom.bin"],
    "X68000": ["keropi/iplrom.dat", "keropi/cgrom.dat"],
    "DREAMCAST": ["dc/dc_boot.bin", "dc/dc_flash.bin"],
    "NAOMI": ["dc/naomi.zip"],
    "ATOMISWAVE": ["dc/awbios.zip"],
    "A5200": ["5200.rom"],
    "AMIGA": ["kick34005.A500"],
    "COLECO": ["colecovision.rom"],
    "INTV": ["exec.bin", "grom.bin"],
    "LYNX": ["lynxboot.img"],
    "NEOCD": ["neocd/000-lo.lo", "neocd/neocd_z.rom"],
    "NEOGEO": ["neogeo.zip"],
    "PCECD": ["syscard3.pce"],
    "SEGACD": ["bios_CD_U.bin"],
}
# Systems wired up after the first device-tested set. They show an "untested"
# pill until a device run confirms launch, input, audio, save and exit.
UNTESTED = {"32X", "A5200", "A7800", "AMIGA", "ARDUBOY", "ATARI800", "ATARIST", "C64", "CAVESTORY", "PC88", "PC98", "X1", "VIC20", "PLUS4", "C128", "PET", "3DO", "J2ME", "WOLF", "OUTRUN", "ONSCRIPTER", "APPLE2", "DAPHNE", "CHANNELF", "CHIP8", "COLECO", "CPC", "DOOM", "EASYRPG", "INTV", "LYNX", "MEGADUCK", "MS", "NEOCD", "NEOGEO", "NGP", "ODYSSEY2", "PCECD", "POKEMINI", "PS", "QUAKE", "SATURN", "SCUMMVM", "SEGACD", "SEGAPICO", "SG1000", "SGB", "SUPERGRAFX", "SUPERVISION", "TIC80", "UZEBOX", "VB", "VECTREX", "VIRCON32", "WASM4", "WS", "X68000", "ZX81", "ZXS"}
# Honest per-system notes, shown instead of the generic core line.
NOTES = {
    "ATARIST": "Hatari. Needs a TOS ROM (tos.img); the free EmuTOS works as one.",
    "PC88": "QUASI88. Add the machine's ROM files in bios/quasi88/ (n88.rom and its companions).",
    "PC98": "Neko Project II kai. Needs the PC-98 ROM and font files in bios/np2kai/.",
    "X1": "X Millennium.",
    "VIC20": "VICE.",
    "PLUS4": "VICE: Commodore Plus/4 and C16.",
    "C128": "VICE.",
    "PET": "VICE.",
    "3DO": "Opera. Needs a 3DO BIOS (panafz10.bin). Only some games run well on the H700.",
    "J2ME": "nano_j2me: Java phone games, one .jar each. No Java to install.",
    "WOLF": "ECWolf. One folder for each game, with its own data files. Spear of Destiny too.",
    "OUTRUN": "Cannonball. Needs your own Out Run arcade ROM files.",
    "ONSCRIPTER": "ONScripter: NScripter visual novels. One folder for each, with its script, its data and a default.ttf.",
    "APPLE2": "AppleWin. You bring three Apple II ROM files, in bios/apple2.",
    "DAPHNE": "HypseusHW. You bring each game's files. Some recorded arcade sounds are left out.",
    "CAVESTORY": "NXEngine. Copy the free game's folder here, with Doukutsu.exe in it.",
    "DOOM": "PrBoom. Copy a WAD here, for example the free Freedoom.",
    "EASYRPG": "EasyRPG Player, for RPG Maker 2000 and 2003 games: one .zip or .easyrpg per game.",
    "SCUMMVM": "ScummVM. One folder per game.",
    "QUAKE": "TyrQuake. Copy the game's id1 folder here.",
    "PS": "PCSX ReARMed with its ARM64 dynarec. A real BIOS (scph1001.bin) is optional.",
    "SATURN": "YabaSanshiro. Honest warning: the H700 is too slow for most Saturn games; some 2D games are playable, 3D ones mostly are not.",
    "NEOCD": "NeoCD. Needs the Neo Geo CD BIOS in bios/neocd/.",
    "AMIGA": "PUAE 2021. Most games need a Kickstart ROM (kick34005.A500).",
    "SEGACD": "Genesis Plus GX. Needs the Sega CD BIOS (bios_CD_U.bin, plus _E/_J for other regions).",
    "SGB": "mGBA as a Super Game Boy, with the border and colors a game brings. Copy those Game Boy games here.",
    "VB": "Beetle VB, shown in red and black on the normal screen.",
}
# Non-RetroArch dispatcher folders and the hand-authored option that owns each.
STANDALONE = {"NDS": "nds", "OPENBOR": "openbor", "PSP": "psp", "Ports": "portmaster"}
SYSTEMS_SOURCE = ROOT / "generate-launcher-catalog.py"
STATUSES = {"supported", "untested", "planned", "included"}
SELECTABLE = {"supported", "untested"}
# Words a new card can hold in Bird/state (docs/MENU.md): what Home shows, the controller whose
# buttons the screens draw, and how. The first controller, and each one's first style, is the usual one.
HOMES = ["games", "systems"]
CONTROLLERS = {"nintendo": ["plain", "colour", "purple", "no-letters"], "xbox": ["plain", "colour"],
               "playstation": ["plain", "colour"], "dreamcast": ["colour", "plain"],
               "gamecube": ["colour", "plain"], "neogeo": ["colour", "plain"]}
PARTS = {"zip", "add", "source", "background", "menu", "apps"}
LOOK = {"picture", "clip", "kind", "about", "like", "moves", "measured"}
# The page's groups, one for each look.
KINDS = {"lists", "tiles", "cards", "tech", "places", "friends"}
# How a look organizes the menu; the page asks this first.
LAYOUTS = {"shelf", "row", "carousel", "wall", "tabs", "pages", "tiles", "sections", "cards", "list", "cross", "strip",
           "wheel", "special"}
TAGS = {"games", "dark", "light", "calm", "colorful", "big", "old"}
MEASURES = {"menu", "ready", "battery", "memory"}
MENU_TOOL = ROOT / "generate-launcher-menu.py"
# Without these rows a card could no longer be updated or switched off, and the
# page is the only place that brings a hidden row back.
MENU_KEEP = {"manage.system.updates", "quit.shutdown"}


def dispatcher_tuples() -> dict[str, tuple[str, str, str]]:
    text = RUN_CONTENT.read_text(encoding="utf-8")
    body = text[text.index("rocknix_tuple() {"):]
    body = body[: body.index("\n}\n")]
    found = re.findall(
        r"/storage/roms/([A-Za-z0-9]+)/\*\)\s+printf '%s %s %s\\n' (\S+) (\S+) (\S+) ;;", body
    )
    if not found:
        raise SystemExit("run-content.sh: rocknix_tuple table not found")
    return {d: (platform, emulator, core) for d, platform, emulator, core in found}


def display_names() -> dict[str, str]:
    text = LAUNCHER_CATALOG.read_text(encoding="utf-8")
    return dict(re.findall(r'System\("([^"]+)", "([^"]+)"', text))


def title(name: str) -> str:
    keep = {"NES", "SNES", "MSX", "CPS", "II", "III", "I", "DOS", "PSP", "HBMAME", "MAME", "PC", "64",
            "CD", "32X", "SG-1000", "TIC-80", "ZX", "CPC"}
    words = []
    for w in name.split():
        words.append(w if w in keep else w.capitalize())
    out = " ".join(words)
    return out.replace("Pico-8", "PICO-8").replace("Finalburn Neo", "FinalBurn Neo").replace(
        "NES Famicom", "NES / Famicom").replace("Naomi", "NAOMI").replace("Game And Watch", "Game & Watch").replace(
        "Playstation", "PlayStation").replace("Colecovision", "ColecoVision").replace(
        "Pokemon", "Pokémon").replace("Wonderswan", "WonderSwan").replace("Atari St", "Atari ST").replace(
        "Rpg Maker", "RPG Maker").replace("Zx81", "ZX81").replace("Wasm-4", "WASM-4").replace(
        "Supergrafx", "SuperGrafx").replace("Chip-8", "CHIP-8").replace(
        "3do", "3DO").replace("Pc-88", "PC-88").replace("Pc-98", "PC-98").replace("Vic-20", "VIC-20").replace(
        "Plus 4", "Plus/4").replace("Commodore PET", "PET").replace("Commodore Pet", "Commodore PET").replace(
        "Wolfenstein 3d", "Wolfenstein 3D").replace("Onscripter", "ONScripter").replace("Java Phone", "Java phone games")


ALSO = ("arq_gba",)


def core_pack(core: str) -> str:
    return "core-" + core.replace("_", "-")


def expand_presets(raw_presets, options, by_id, ids, opt_in):
    """Expand preset choices in catalogue order, with dependencies exactly once."""
    presets = []
    for p in raw_presets:
        chosen: list[str] = []
        for item in p["options"]:
            if item == "@all":
                chosen += [o["id"] for o in options if o["status"] in SELECTABLE and not o.get("by_hand")]
            elif item.startswith("@"):
                chosen += [o["id"] for o in options if o["group"] == item[1:] and o["status"] in SELECTABLE
                           and not opt_in & set(o["packs"])]
            else:
                if item not in by_id:
                    raise SystemExit(f"preset {p['id']}: unknown option {item}")
                chosen.append(item)
        closed: set[str] = set()
        def add(oid: str) -> None:
            if oid in closed:
                return
            for r in by_id[oid]["requires"]:
                add(r)
            closed.add(oid)
        for oid in chosen:
            add(oid)
        presets.append({**p, "options": [i for i in ids if i in closed]})

    return presets


def build_model() -> dict:
    src = json.loads(OPTIONS.read_text(encoding="utf-8"))
    tuples = dispatcher_tuples()
    names = display_names()
    packs: dict[str, list[str]] = dict(src["packs"])
    # A second emulator for a system's games (other_cores in run-content.sh) that no system has as
    # its usual one, so no option names it. It is in SYSTEM, on every card.
    for core in ALSO:
        packs.setdefault(core_pack(core), [f"usr/lib/libretro/{core}_libretro.so",
                                           f"usr/lib/libretro/{core}_libretro.info"])
    options = []
    for directory, (_platform, emulator, core) in sorted(tuples.items(), key=lambda kv: kv[0].lower()):
        if emulator != "retroarch":
            if directory not in STANDALONE:
                raise SystemExit(f"dispatcher folder {directory} uses {emulator} but no option owns it")
            continue
        pid = core_pack(core)
        packs.setdefault(pid, [f"usr/lib/libretro/{core}_libretro.so", f"usr/lib/libretro/{core}_libretro.info"])
        options.append({
            "id": "sys-" + directory.lower(),
            "group": "arcade" if directory in ARCADE else "computers" if directory in COMPUTERS else "consoles",
            "name": title(names.get(directory, directory)),
            "desc": NOTES.get(directory, f"RetroArch {core.replace('_', ' ')} core."),
            "packs": [pid],
            "folder": directory,
            "core": core,
            "bios": BIOS.get(directory, []),
            "status": "untested" if directory in UNTESTED else "supported",
        })
    for directory, owner in STANDALONE.items():
        if directory not in tuples:
            raise SystemExit(f"standalone folder {directory} is no longer dispatched")
    hand = {o["id"]: o for o in src["options"]}
    for directory, owner in STANDALONE.items():
        hand[owner]["folder"] = directory
    options += src["options"]
    # What the library picks up from each folder, for the install steps.
    types = {s.directory: list(s.extensions) for s in runpy.run_path(str(SYSTEMS_SOURCE))["SYSTEMS"]}
    for o in options:
        if o.get("folder") in types:
            o["types"] = types[o["folder"]]

    ids = [o["id"] for o in options]
    if len(ids) != len(set(ids)):
        raise SystemExit("duplicate option ids")
    groups = {g["id"] for g in src["groups"]}
    by_id = {o["id"]: o for o in options}
    for o in options:
        o.setdefault("requires", [])
        o.setdefault("bios", [])
        if o.get("dtb") not in (None, "hdmi-on"):
            raise SystemExit(f"{o['id']}: unknown dtb choice {o['dtb']}")
        if o["group"] not in groups:
            raise SystemExit(f"{o['id']}: unknown group {o['group']}")
        if o["status"] not in STATUSES:
            raise SystemExit(f"{o['id']}: unknown status {o['status']}")
        for r in o["requires"]:
            if r not in by_id:
                raise SystemExit(f"{o['id']}: requires unknown option {r}")
        for p in o["packs"]:
            if p not in packs:
                raise SystemExit(f"{o['id']}: unknown pack {p}")

    # Requirement cycles would make the page's closure ambiguous.
    def visit(oid: str, stack: tuple[str, ...]) -> None:
        if oid in stack:
            raise SystemExit("requirement cycle: " + " -> ".join(stack + (oid,)))
        for r in by_id[oid]["requires"]:
            visit(r, stack + (oid,))
    for oid in by_id:
        visit(oid, ())

    # A core that is a choice of its own (alpha-parts.py CHOSEN) comes only when it is
    # picked: a named group leaves it out, "@all" takes it. An option marked "by_hand" is in no
    # preset, "@all" included: only the person adds it.
    opt_in = runpy.run_path(str(ALPHA_PARTS))["CHOSEN"]
    presets = expand_presets(src["presets"], options, by_id, ids, opt_in)
    return {"groups": src["groups"], "options": options, "packs": packs, "presets": presets,
            "external": src.get("external_pack_bytes", {})}


def offer(model: dict) -> dict:
    """What the page may show now. The rest of the catalog stays complete, so
    turning a part back on is one line in options.json."""
    src = json.loads(OPTIONS.read_text(encoding="utf-8"))["offer"]
    by_id = {o["id"]: o for o in model["options"]}
    parts, hidden, tried, download = src["parts"], src["hidden"], src["tried"], src["download"]
    if set(parts) != PARTS or any(type(on) is not bool for on in parts.values()):
        raise SystemExit("offer: parts must be true or false for " + ", ".join(sorted(PARTS)))
    if not parts["zip"] and any(on for part, on in parts.items() if part not in ("menu", "apps")):
        raise SystemExit("offer: the older parts need zip, the older download they belong to")
    unknown = [i for i in [*hidden, *tried] if i not in by_id]
    if unknown or set(hidden) & set(tried):
        raise SystemExit("offer: unknown or both hidden and tried: " + ", ".join(unknown))
    for o in model["options"]:
        # Only the older page offers options with their own needs. Today's offers the
        # build's parts, and choices() below checks what those need.
        if parts["zip"] and o["id"] not in hidden and set(o["requires"]) & set(hidden):
            raise SystemExit(f"offer: {o['id']} is shown but needs a hidden option")
    # A published build is named by its own release, never by what main is building by then.
    version = None
    if download is not None:
        published = re.fullmatch(r"v(\d+\.\d+\.\d+(?:-[a-z]+\.\d+)?)-i[0-9a-f]{7}", download.get("release", ""))
        if (set(download) - {"build"} != {"release", "sha256"} or type(download.get("build", 1)) is not int
                or not re.fullmatch(r"[0-9a-f]{64}", download["sha256"]) or not published):
            raise SystemExit("offer: the download must name a build")
        version = published[1]
    # A release offers only the themes the owner has gone through and cleared, one at a
    # time: their ids, and "original" for the built-in menu. Before a release all are shown.
    cleared, looks = src["cleared"], src["looks"]
    if set(cleared) - set(looks) - {"original"}:
        raise SystemExit("offer: cleared themes that don't exist: " + ", ".join(sorted(set(cleared) - set(looks) - {"original"})))
    if download is not None:
        if "original" not in cleared:
            raise SystemExit('offer: no release until the built-in menu is cleared ("original" in "cleared")')
        looks = {name: look for name, look in looks.items() if name in cleared}
    later = src["later"]
    if not set(later) <= {"apps", "themes", "tongues", "menu-layout"}:
        raise SystemExit("offer: unknown row in later")
    rows, shared, small, kept = choices(src["choices"], by_id, src["shared"])
    tried = sorted({*tried, *(r["id"] for r in rows if set(r["covers"]) <= set(tried))})
    # Each other menu look: its picture and clip, what it is, what it reminds of, whether
    # it moves by itself (null until its maker says), and what A measured against our menu.
    # Until then measured is null and the page says so. Never an estimate.
    for name, look in src["looks"].items():
        # "easy" marks a look made to be read with poor eyes, "ages" one made for those years.
        # A look with other people's art (apps/ID/CREDITS*) names them beside its picture,
        # "art" the words and "art_url" where the work and its license are.
        if any((ROOT / "apps" / name).glob("CREDITS*")) and not (look.get("art") and look.get("art_url")):
            raise SystemExit(f"offer: the look {name} needs art and art_url, its art is someone else's")
        if not LOOK <= set(look) <= LOOK | {"easy", "ages", "art", "art_url", "off", "tags", "words", "layout"} or not set(look.get("tags", [])) <= TAGS or \
                look["kind"] not in KINDS or look.get("layout") not in LAYOUTS or look["moves"] not in (True, False, None) or not all(
                # A look that is off keeps its files off the site, in configurator/held/.
                (ROOT / ("configurator/held" if look.get("off") else "site") / (look[k].rsplit("/", 1)[-1] if look.get("off") else look[k])).is_file()
                for k in ("picture", "clip") if look[k]) or not (
                look["measured"] is None or set(look["measured"]) == MEASURES):
            raise SystemExit("offer: a look needs " + ", ".join(sorted(LOOK)) + "; measured is null or " + ", ".join(sorted(MEASURES)))
    return {"stage": src["stage"], "version": version, "download": download, "parts": parts, "later": later,
            "base_bytes": src["base_bytes"] + kept, "shared": shared, "choices": rows, "emulators": small, "looks": looks, "cleared": cleared,
            # A part whose every system is hidden is hidden with them.
            "hidden": sorted({*hidden, *(r["id"] for r in rows if set(r["covers"]) <= set(hidden))}), "tried": tried}


def listed(names: list) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def core_rows(built: dict, by_id: dict) -> list:
    """A row for each emulator that is a part of its own, by the systems it plays."""
    sizes = {line.split("\t")[0]: int(line.split("\t")[1])
             for line in DOWNLOADS.read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")}
    consumers = {part: [] for part in built if part.startswith("core-")}
    for option in by_id.values():
        for part in dict.fromkeys(option["packs"]):
            if part in consumers:
                consumers[part].append(option)
    rows = []
    for part, users in consumers.items():
        if not users:
            raise SystemExit(f"offer: no system uses the part {part}")
        rows.append({"id": part, "part": part, "bytes": sizes[part], "name": listed([o["name"] for o in users]),
                     "desc": "", "covers": [o["id"] for o in users],
                     "bios": sorted({b for o in users for b in o["bios"]})})
    return sorted(rows, key=lambda r: r["name"].lower())


def choices(hand: list, by_id: dict, shared: dict, built: dict | None = None) -> tuple:
    """The parts a card can leave out. The build owns the list and what each needs.
    An emulator that alpha-parts.py keeps in SYSTEM is on every card: the page
    shows it and offers nothing, and its bytes are part of the base."""
    every = built or runpy.run_path(str(ALPHA_PARTS))["PARTS"]
    built = {k: v for k, v in every.items() if v[0]}
    rows = hand + core_rows(every, by_id)
    stay = [r for r in rows if r["part"] in every and r["part"] not in built]
    rows = [r for r in rows if r not in stay]
    # The player is no emulator, so the page does not list it among them.
    small = [{"id": r["part"], "name": r["name"], "covers": r["covers"], "bios": r.get("bios", []),
                 "untested": True} for r in stay if r["part"] != "mpv"]
    kept = sum({r["part"]: r["bytes"] for r in stay}.values()) + \
        sum(n for p, n in shared.items() if p not in built)
    shared = {p: n for p, n in shared.items() if p in built}
    if {r["part"] for r in rows} != set(built) - set(shared):
        raise SystemExit("offer: choices must be the packed parts of alpha-parts.py")
    part = {r["id"]: r["part"] for r in rows}
    covered = [i for r in rows for i in r["covers"]]
    if len(part) != len(rows) or len(covered) != len(set(covered)) or not set(covered) <= set(by_id):
        raise SystemExit("offer: a choice is repeated or covers an unknown option")
    out = []
    for r in rows:
        needs = set(built[r["part"]][2]) & set(built)
        if {part[i] for i in r.get("requires", [])} != needs - set(shared):
            raise SystemExit(f"offer: {r['id']} must require what alpha-parts.py does")
        out.append({"requires": [], "bios": [], "shared": sorted(needs & set(shared)), **r})
    return out, shared, small, kept


def prune_rules():
    """The release SYSTEM's prune policy is the never-shipped list."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("system_prune", PRUNE_TOOL)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    prunes, masks, cores = tool.read_policy(PRUNE_POLICY)
    return lambda path: tool.pruned(path, prunes, cores)


def matches(path: str, prefix: str) -> bool:
    if path == prefix or path.startswith(prefix.rstrip("/") + "/"):
        return True
    return prefix.endswith(".") and path.startswith(prefix) or path.startswith(prefix + ".")


def measure(model: dict, inventory: pathlib.Path) -> None:
    files: list[tuple[str, int]] = []
    with inventory.open(encoding="utf-8") as fh:
        header = fh.readline().rstrip("\n").split("\t")
        ip, it, isz = header.index("path"), header.index("type"), header.index("size")
        for line in fh:
            f = line.rstrip("\n").split("\t")
            if f[it] == "file":
                files.append((f[ip], int(f[isz])))
    total = sum(s for _, s in files)
    claimed: set[str] = set()
    rows = []
    for pid, prefixes in sorted(model["packs"].items()):
        hit = [(p, s) for p, s in files if any(matches(p, x) for x in prefixes)]
        # external_pack_bytes covers content outside SYSTEM (KOReader) and
        # modules a newer kernel builds that this inventory still has built in.
        if prefixes and not hit and pid not in model["external"]:
            raise SystemExit(f"pack {pid}: no inventory file matches {prefixes}")
        claimed.update(p for p, _ in hit)
        size = sum(s for _, s in hit) if prefixes and hit else model["external"].get(pid, 0)
        rows.append((pid, size, len(hit)))
    is_pruned = prune_rules()
    dropped = [(p, s) for p, s in files if p not in claimed and is_pruned(p)]
    claimed.update(p for p, _ in dropped)
    base = total - sum(s for p, s in files if p in claimed)
    with SIZES.open("w", encoding="utf-8") as out:
        out.write("# pack\tbytes\tfiles  (uncompressed; measured from " + inventory.parent.name + "/" + inventory.name + ")\n")
        out.write(f"@system-total\t{total}\t{len(files)}\n")
        out.write(f"@never-shipped\t{sum(s for _, s in dropped)}\t{len(dropped)}\n")
        out.write(f"@base\t{base}\t{len(files) - len(claimed)}\n")
        for pid, size, count in rows:
            out.write(f"{pid}\t{size}\t{count}\n")
    print(f"wrote {SIZES}")


def load_sizes() -> dict[str, int]:
    sizes = {}
    for line in SIZES.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        name, size, _count = line.split("\t")
        sizes[name] = int(size)
    return sizes


def measure_packs(manifest: pathlib.Path, model: dict) -> None:
    """Record sizes only. A local build must never advertise downloadable assets."""
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if data.get("schema") != 1 or not data.get("packs"):
        raise SystemExit("expected a nonempty v1 pack manifest")
    lines = ["# pack\tdownload_bytes\texpanded_bytes  (first-use data in addition to the pack)"]
    for pid, info in sorted(data["packs"].items()):
        size, expanded = info["bytes"], info.get("expanded_bytes", 0)
        if (pid not in model["packs"] or type(size) is not int or size <= 0 or
                type(expanded) is not int or expanded < 0):
            raise SystemExit(f"invalid pack or sizes for {pid}")
        lines.append(f"{pid}\t{size}\t{expanded}")
    DOWNLOADS.write_text("\n".join(lines) + "\n", encoding="utf-8")


def pack_catalog(model: dict, sizes: dict) -> dict:
    packs = {pid: {"bytes": sizes[pid]} for pid in sorted(model["packs"])}
    for line in DOWNLOADS.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line:
            continue
        pid, download, expanded = line.split("\t")
        packs[pid]["download_bytes"] = int(download)
        if int(expanded):
            packs[pid]["expanded_bytes"] = int(expanded)
    return packs


def menu(offered: dict) -> dict:
    """The tiles and rows of launcher/menu.tsv that a card can change."""
    spec = importlib.util.spec_from_file_location("launcher_menu", MENU_TOOL)
    tool = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = tool
    spec.loader.exec_module(tool)
    tree, settings = tool.parse(tool.SOURCE.read_text(encoding="utf-8"))[:2]
    nodes = tool.live(tree, settings)[1:]
    if not MENU_KEEP <= {n.id for n in nodes}:
        raise SystemExit("menu: a row that must stay is gone")

    def name(label: str) -> str:
        return {"WI-FI": "Wi-Fi", "RAM RESERVE": "RAM reserve"}.get(label, label.capitalize())

    # A row about something the page doesn't offer yet stays out as well, and one that waits for a try.
    untold = set(offered["hidden"]) | {c["part"] for c in offered["choices"] if c["id"] in offered["hidden"]}

    def rows(root: str, page: str, depth: int = 0) -> list:
        found = []
        for n in nodes:
            if n.place != page or n.part and (
                    n.part in untold or n.part.startswith(("app:", "own:Bird/dev/"))):
                continue
            stays = any(k == n.id or k.startswith(n.id + ".") for k in MENU_KEEP)
            own = [] if stays else [{"id": n.key, "name": name(n.label), "root": root, "depth": depth}]
            if n.kind == "page":
                inner = rows(root, n.id, depth + len(own))
                found += own + inner if inner else []
            else:
                found += own
        return found

    roots = [n for n in nodes if "." not in n.id]
    return {"roots": [{"id": n.id, "name": name(n.label)} for n in roots],
            "tiles": [n.id for n in roots[:tool.TILES]], "fixed": ["manage", "quit"],
            "rows": [row for n in roots for row in rows(n.id, n.id)],
            # Only languages a reader has checked have a line in menu.tsv. English is built in.
            "languages": [value for _, value, _ in settings["language"].choices if value],
            "homes": HOMES, "controllers": [{"id": c, "styles": s} for c, s in CONTROLLERS.items()]}


def source_choices(model: dict) -> dict:
    """The lab profiles are separate from the release pack inventory."""
    # Only the Pages generator needs the source recipe. Some pack builders
    # mount just this module, not the rest of tools/system.
    import runpy
    language = runpy.run_path(str(ROOT / "tools/system/languages.py"))
    resources = {}
    for tag, (reader, psp) in sorted(language["CATALOGS"].items()):
        resources[tag] = {
            "reader": "saved" if reader in language["HIDDEN_READER"] else "menu" if reader else "",
            "psp": bool(psp),
        }
    # Only the routes supported by provision/components.py. The host tests
    # check the complete set against the actual route emitter.
    options = sorted(o["id"] for o in model["options"] if o["status"] == "supported"
                     and (o.get("core") or o["packs"] == ["mpv"]))
    for option in model["options"]:
        if option["id"] in options and not set(option["requires"]).issubset(options):
            raise SystemExit(f"unsupported source dependency for {option['id']}")
    return {"schema": "bird-selection-v1", "profiles": ["packs", "native", "full", "multilib"],
            "options": options, "languages": resources}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--measure", type=pathlib.Path, help="SYSTEM output-inventory.tsv to measure pack sizes from")
    ap.add_argument("--measure-packs", type=pathlib.Path, help="record sizes from a local packs-manifest.json")
    ap.add_argument("--check", action="store_true", help="fail if site/catalog.json is stale")
    args = ap.parse_args()
    model = build_model()
    if args.measure:
        measure(model, args.measure)
    if args.measure_packs:
        measure_packs(args.measure_packs, model)
    sizes = load_sizes()
    missing = [p for p in model["packs"] if p not in sizes]
    if missing:
        raise SystemExit("pack-sizes.tsv lacks " + ", ".join(missing) + "; rerun with --measure")
    catalog = {
        "schema": 1,
        "comment": "Generated by configurator/build-catalog.py. Do not edit.",
        "sizes": {"system_total": sizes["@system-total"], "never_shipped": sizes["@never-shipped"],
                  "base": sizes["@base"]},
        "offer": offer(model),
        "menu": menu(offer(model)),
        "groups": model["groups"],
        "options": model["options"],
        "packs": pack_catalog(model, sizes),
        "presets": model["presets"],
        "source": source_choices(model),
    }
    text = json.dumps(catalog, indent=1, sort_keys=False) + "\n"
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != text:
            print("site/catalog.json is stale; run configurator/build-catalog.py", file=sys.stderr)
            return 1
        return 0
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUTPUT}: {len(model['options'])} options, {len(model['packs'])} packs, {len(model['presets'])} presets")
    return 0


if __name__ == "__main__":
    sys.exit(main())
