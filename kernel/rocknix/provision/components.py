"""Resolve existing configurator IDs once during offline installation."""
import json
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[3] / "site/catalog.json"


def resolve(options):
    catalog = json.loads(CATALOG.read_text())
    if catalog["schema"] != 1:
        raise ValueError("unknown catalog schema")
    known = {o["id"]: o for o in catalog["options"]}
    pending = list(options)
    selected = set()
    packs = set()
    while pending:
        name = pending.pop()
        if name in selected:
            continue
        item = known.get(name)
        if not item or item["status"] != "supported":
            raise ValueError(f"unsupported option {name}")
        selected.add(name)
        pending.extend(item.get("requires", []))
        packs.update(item["packs"])
    if "portmaster" in selected and "wifi" not in selected:
        raise ValueError("PortMaster requires Wi-Fi")
    if not packs <= catalog["packs"].keys():
        raise ValueError("unknown component")
    return sorted(selected), sorted(packs)
