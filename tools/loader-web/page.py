#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate a single offline page from the published text only."""

import json
import sys
from pathlib import Path

from check import validate
from query import DEFAULT, Map, slow


def page(m, out):
    total, events = validate(m)
    data = {
        "digest": m.folder.name,
        "nodes": m.rows,
        "links": m.calls,
        "state": m.state,
        "order": m.order,
        "total": total,
        "events": events,
        "slow": slow(m.rows),
    }
    template = Path(__file__).with_name("page.html").read_text(encoding="utf-8")
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(template.replace("__MAP__", raw), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    m = Map(sys.argv[1] if len(sys.argv) > 1 else DEFAULT)
    page(
        m,
        Path(__file__).resolve().parents[2]
        / "kernel/work/loader-web"
        / (m.folder.name + ".html"),
    )
