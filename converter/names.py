#!/usr/bin/env python3
"""Write names.tsv, the folder names the converter knows, from the lists the
handheld itself uses. names.py --check only compares."""
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    module = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def table():
    index = load(ROOT/"bird-library-index.py")
    saves = load(ROOT/"kernel/rocknix/provision/import_os_saves.py")
    extra = {}
    for alias, folder in saves.SYSTEM_ALIASES.items():
        extra.setdefault(folder, []).append(alias)
    yield "# Made by names.py. Do not edit."
    for system in index.CATALOG.SYSTEMS:
        name = system.directory
        aliases = dict.fromkeys((*index.ROM_ALIASES.get(name, ()), *extra.get(name, ())))
        yield "\t".join(("system", name, " ".join(system.extensions), "|".join(aliases)))
    routes = {}
    for ending, name in index.ROM_ROUTES.items():
        routes.setdefault(name, []).append(ending)
    for name in sorted(routes):
        yield "\t".join(("route", name, " ".join(sorted(routes[name])), ""))
    # What the page lets a card leave out, and the folders that need it.
    catalog = json.loads((ROOT/"site/catalog.json").read_text())
    folder = {o["id"]: o.get("folder") for o in catalog["options"]}
    for option in sorted(catalog["options"], key=lambda o: o.get("folder") or ""):
        if option.get("folder"):
            yield "\t".join(("called", option["folder"], "", option["name"]))
    folder.update(psp="PSP", nds="NDS", portmaster="Ports", books="READ")
    for part in catalog["offer"]["choices"]:
        if needs := [folder[o] for o in part["covers"] if folder.get(o)]:
            yield "\t".join(("part", part["part"], " ".join(needs), part["id"]+"|"+part["name"]))
    for kind in index.CATALOG.MEDIA_KINDS:
        yield "\t".join(("media", kind.directory, " ".join(kind.extensions),
                         "|".join(index.MEDIA_ALIASES[kind.directory])))
    yield f"makers\t\t\t{index.MAKERS.pattern}"
    # To tell what is on a card before there is a birdOS image to ask.
    routes = saves.read_routes(ROOT/"kernel/rocknix/stock-root/run-content.sh")
    for name, (core, _) in sorted(routes.items()):
        yield "\t".join(("starts", name, "", core))
    for alias, core in saves.CORE_ALIASES.items():
        yield "\t".join(("core", core, "", alias))
    # When a save is good without knowing the old emulator.
    for core, folders in saves.PLAYS.items():
        yield "\t".join(("plays", core, folders, ""))
    for folder, sizes in saves.CARTRIDGE.items():
        yield "\t".join(("fits", folder, " ".join(str(int(kb*1024)) for kb in sizes), saves.HEAD.get(folder, b"").decode()))
    for folder, suffix in sorted(saves.ONLY_ONE):
        yield "\t".join(("only", folder, suffix, ""))


if __name__ == "__main__":
    text, path = "\n".join(table())+"\n", Path(__file__).with_name("names.tsv")
    if sys.argv[1:] == ["--check"]:
        sys.exit(path.read_text() != text and "names.tsv is out of date: run converter/names.py")
    path.write_text(text)
