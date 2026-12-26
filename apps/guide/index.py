#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""index.py OUT: the titles of StrategyWiki's guides, one a line, for matching
on the handheld. Run when birdOS is built, so no handheld asks the site which
games it has. A guide is a page of the main namespace with pages below it."""
import sys
import time

import get


def titles(ask=get.ask, pause=get.SOURCES["strategywiki"]["pause"]):
    seen, parents, more = set(), set(), {}
    while True:
        data = ask(dict({"action": "query", "list": "allpages", "apnamespace": "0", "aplimit": "500",
                         "apfilterredir": "nonredirects"}, **more))
        for page in data["query"]["allpages"]:
            name = page["title"]
            if "/" in name:
                parents.add(name.split("/")[0])
            else:
                seen.add(name)
        more = data.get("continue")
        if not more:
            return sorted(seen & parents)
        time.sleep(pause)


if __name__ == "__main__":
    found = titles()
    if len(found) < 100:
        sys.exit(f"only {len(found)} guides: not writing a list that short")
    with open(sys.argv[1], "w", encoding="utf-8") as out:
        out.write("".join(t + "\n" for t in found))
    print(f"{len(found)} guides")
