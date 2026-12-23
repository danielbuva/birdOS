#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate an offline page from the published text only. Pass one map to isolate it."""

import json
import sys
from pathlib import Path

from check import validate, verify_map
from query import (
    MAPS,
    NAMES,
    PROPER,
    SCENARIOS,
    Map,
    handoffs,
    proper_totals,
    published,
    slow,
)

WORK = Path(__file__).resolve().parents[2] / "kernel/work/loader-web"

# Header, description, left boundary and right boundary, with trace identifiers.
LABELS = {
    "spl": (
        "First stage",
        "From ROM to secure firmware",
        "Follow the first stage from the card image at 0x20000 to the jump at 0x40000000.",
        ("Boot ROM", "Closed on-chip code", "Internal calls unknown"),
        ("BL31", "Secure firmware", "Trace stops before entry"),
    ),
    "bl31": (
        "BL31",
        "Inside secure firmware",
        "Follow exception level 3 from the first instruction at 0x40000000 to the return into non-secure EL2.",
        ("First stage", "Images loaded", "Jump at 0x23284"),
        ("U-Boot proper", "Packaged next stage", "EL2 entry at 0x4a000000"),
    ),
    "bird-boot": (
        "bird-boot",
        "From BL31 to the Linux entry",
        "Separate 2 GiB experiment with the build 15 files. The final branch lands at 0x40200000. Linux stays outside the trace.",
        ("BL31", "Model with bird-boot in RAM", "EL2 entry at 0x4a000000"),
        ("Linux", "Entry registers ready", "No kernel code executed"),
    ),
    "restart": (
        "Restart",
        "Reloading the watchdog",
        "One synthetic secure monitor call after boot. The model stops when the reloaded watchdog expires.",
        ("Reset request", "SYSTEM_RESET", "Function 0x84000009"),
        ("Watchdog", "Modeled expiry", "Physical reset unknown"),
    ),
    "power-off": (
        "Power-off",
        "Asking the power chip to shut down",
        "One synthetic secure monitor call after boot. Follow the two-wire transaction and the requests to close the cores.",
        ("Power request", "SYSTEM_OFF", "Function 0x84000008"),
        (
            "Wait for interrupt",
            "After the shutdown request",
            "Physical outcome unknown",
        ),
    ),
}


def data(m):
    verify_map(m)
    total, events = validate(m)
    key = str(m.folder.relative_to(MAPS))
    name = next((k for k, v in NAMES.items() if key == v), "spl")
    return {
        "digest": key.split("/")[0],
        "name": name,
        "labels": LABELS[name],
        "root": m.root,
        "entry": m.entry,
        "terminal": m.order[-1]["callee"],
        "nodes": m.rows,
        "links": m.calls,
        "state": m.state,
        "order": m.order,
        "total": total,
        "events": events,
        "slow": slow(m.rows),
    }


def page(m=None, out=None):
    maps = published(SCENARIOS) if m is None else [m]
    if out is None:
        tag = (
            "loader-web"
            if m is None
            else str(m.folder.relative_to(MAPS)).replace("/", "-")
        )
        out = WORK / (tag + ".html")
    template = Path(__file__).with_name("page.html").read_text(encoding="utf-8")
    payload = []
    for i, mapping in enumerate(maps):
        item = data(mapping)
        item["prefix"] = []
        if i and mapping.root in maps[i - 1].nodes:
            path = maps[i - 1].route(maps[i - 1].root, mapping.root)
            item["prefix"] = payload[-1]["prefix"] + [r["id"] for r in path[:-1]]
        payload.append(item)
    if (
        m is None
        and (PROPER / "totals.tsv").exists()
        and any(x["name"] == "bird-boot" for x in payload)
    ):
        from check import check_proper

        check_proper()
        payload[0]["comparison"] = {"calls": proper_totals(), "state": list(handoffs())}
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(template.replace("__MAP__", raw), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    page(Map(sys.argv[1]) if len(sys.argv) > 1 else None)
