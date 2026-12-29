#!/usr/bin/env python3
"""Check the parts of a card image before the site serves them.

Usage: check-card.py DIRECTORY
"""
import gzip
import hashlib
import json
from pathlib import Path
import sys

OPTIONS = Path(__file__).resolve().parent / "options.json"
FILE_LIMIT = 100_000_000  # GitHub Pages takes no larger file
SITE_LIMIT = 950_000_000  # and no more than 1 GB in all


def check(folder: Path, offer: dict) -> dict:
    raw = (folder / "card.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != offer["download"]["sha256"]:
        raise SystemExit("card.json is not the one options.json names")
    plan = json.loads(raw)
    if plan["schema"] != 1 or plan["name"] != offer["download"]["release"]:
        raise SystemExit("card.json is for another build")
    if set(plan["packs"]) != {c["part"] for c in offer["choices"]}:
        raise SystemExit("the build has other parts than the page offers")
    if "tiles" not in plan:
        raise SystemExit("the card has no room for the home tiles")
    if offer.get("parts", {}).get("apps") and not plan.get("apps"):
        raise SystemExit("the page offers apps and the card has none")
    looks = {name for name, app in plan.get("apps", {}).items() if app.get("menu")}
    if looks - set(offer["cleared"]):
        raise SystemExit("the card has themes that are not cleared: " + " ".join(sorted(looks - set(offer["cleared"]))))
    # The files of the chosen look's first start stand apart; their room in the card is no file.
    first = plan.get("first", {"looks": {}, "files": {}})
    # The program that greets a new card has one too. It is no theme to choose, and no card gets its package.
    own = {"", "welcome"} if "app:welcome" in plan.get("unused", {}) else {""}
    if set(first["looks"]) - looks - own or first["looks"] and looks - set(first["looks"]):
        raise SystemExit("the first starts are for other themes than the card's")
    # The parts that differ for the faster SD card speed: each stands in for one part, to the same length.
    fast, usual = plan.get("fast", {}), {p["file"]: p for p in plan["parts"] if not p.get("first")}
    if set(fast) - set(usual):
        raise SystemExit("the faster speed replaces parts the card doesn't have")
    for name, other in fast.items():
        data = (folder / other["file"]).read_bytes()
        if len(gzip.decompress(data) if other["file"].endswith(".gz") else data) != usual[name]["raw"]:
            raise SystemExit(other["file"] + " doesn't unpack to the length of " + name)
    files = [p for p in plan["parts"] if not p.get("first")] + list(first["files"].values()) + list(fast.values())
    wanted = {p["file"] for p in files} | {"card.json"}
    have = {p.name for p in folder.iterdir()}
    if wanted != have:
        raise SystemExit("missing or extra files: " + " ".join(sorted(wanted ^ have)))
    for part in files:
        data = (folder / part["file"]).read_bytes()
        if len(data) != part["bytes"] or hashlib.sha256(data).hexdigest() != part["sha256"]:
            raise SystemExit(part["file"] + " is damaged")
        if len(data) >= FILE_LIMIT:
            raise SystemExit(part["file"] + " is too large for the site")
    if sum(p["bytes"] for p in files) > SITE_LIMIT:
        raise SystemExit("the parts are too large for the site")
    return plan


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    done = check(Path(sys.argv[1]), json.loads(OPTIONS.read_text())["offer"])
    print(len(done["parts"]), "parts for", done["name"])
