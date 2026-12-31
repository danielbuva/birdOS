#!/usr/bin/env python3
"""Check the parts of a card image before the site serves them.

Usage: check-card.py DIRECTORY
"""
import hashlib
import json
from pathlib import Path
import sys

OPTIONS = Path(__file__).resolve().parent / "options.json"
# Older cards without a model and the current download page are for this handheld.
BASE_MODEL = "anbernic,rg34xx-sp"
FILE_LIMIT = 100_000_000  # GitHub Pages takes no larger file
SITE_LIMIT = 950_000_000  # and no more than 1 GB in all


def check(folder: Path, offer: dict, *, model: str = BASE_MODEL) -> dict:
    raw = (folder / "card.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != offer["download"]["sha256"]:
        raise SystemExit("card.json is not the one options.json names")
    plan = json.loads(raw)
    if plan["schema"] != 1 or plan["name"] != offer["download"]["release"]:
        raise SystemExit("card.json is for another build")
    if plan.get("model", BASE_MODEL) != model:
        raise SystemExit("card.json is for another handheld")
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
    files = [p for p in plan["parts"] if not p.get("first")] + list(first["files"].values())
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
    check_speed(folder, plan, first["looks"])
    return plan


def check_speed(folder: Path, plan: dict, looks: dict):
    """A card that offers the faster SD card speed says where "off" becomes "150", also under every first look."""
    if "fast" not in plan:
        if any("fast" in look for look in looks.values()):
            raise SystemExit("themes offer the fast speed and the card doesn't")
        return
    plain = [(p["at"], (folder / p["file"]).read_bytes()) for p in plan["parts"] if "at" in p]
    for name, look in [(None, {"write": []}), *looks.items()]:
        speed = plan["fast"] if name is None else look.get("fast")
        what = "the card" if name is None else f"the first start of {name or 'the original menu'}"
        if not speed:
            raise SystemExit(what + " has no list for the fast speed")
        for offset, new in speed:
            old = None
            for at, data in plain:
                if at <= offset and offset + 3 <= at + len(data):
                    old = bytearray(data[offset - at:offset - at + 3])
            # What the look writes is there first.
            for where, text in look["write"]:
                for i, byte in enumerate(bytes.fromhex(text), where - offset):
                    if old is not None and 0 <= i < 3:
                        old[i] = byte
            if old != b"off" or bytes.fromhex(new) != b"150":
                raise SystemExit(what + ": the fast speed's bytes don't stand where \"off\" is")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    done = check(Path(sys.argv[1]), json.loads(OPTIONS.read_text())["offer"])
    print(len(done["parts"]), "parts for", done["name"])
