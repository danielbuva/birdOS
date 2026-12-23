#!/usr/bin/env python3
"""The menu tree (docs/MENU.md): the header is current, and lines the launcher
could not show are refused where they are written."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("menu", ROOT/"generate-launcher-menu.py")
menu = importlib.util.module_from_spec(spec)
sys.modules["menu"] = menu
spec.loader.exec_module(menu)

text = menu.SOURCE.read_text()
home, settings = menu.parse(text)
order = menu.live(home, settings)
assert menu.HEADER.read_text() == menu.header(order, settings), "run generate-launcher-menu.py"
assert [r.id for r in order[1:]][:10] == ["play", "listen", "read", "watch", "create", "tools",
                                         "recent", "manage", "quit", "favorites"]
assert all(n.kind != "later" for n in order)

# Every action a row can hand off is one the supervisor runs, and the launcher
# passes on: its handoff takes the range from launch to sleep.
supervisor = (ROOT/"kernel/rocknix/stock-root/supervisor.sh").read_text()
for name, number in menu.ACTIONS.items():
    if name == "open-app" and "run_app" not in supervisor:
        continue  # reserved: its half comes with the app installer
    assert f"|{number}" in supervisor or f"{number}|" in supervisor, (name, number)

# A row that arrives: one changed line, and the page above it appears.
grown = text.replace("tools.clock\tCLOCK\tlater", "tools.clock\tCLOCK\topen\tupdate\t\trecent")
assert grown != text
ids = [n.id for n in menu.live(*menu.parse(grown))]
assert "tools.clock" in ids and "tools.web" not in ids


# The store itself is a fixed row that opens by address, like an installed app.
store = text.replace("applications.store\tAPP STORE\tlater", "applications.store\tAPP STORE\topen\tapp:store")
nodes = {n.id: n for n in menu.live(*menu.parse(store))}
assert nodes["manage.software.applications.store"].app == "app:store"
assert "ACTION_OPEN_APP" in menu.header(list(nodes.values()), settings).split("APP STORE", 1)[1].split("\n")[0]


def refused(old, new, reason):
    assert text.count(old) >= 1, old
    try:
        menu.live(*menu.parse(text.replace(old, new, 1)))
    except SystemExit as error:
        assert reason in str(error), (reason, error)
    else:
        raise AssertionError(f"accepted: {new!r}")


refused("play.systems\tSYSTEMS", "play.systems\tEVERY SYSTEM THERE IS", "label does not fit")
refused("play.systems\tSYSTEMS", "play.systems\tSyst\u00e8mes", "label does not fit")
refused("play.systems\t", "arcade.systems\t", "its page must come first")
refused("listen\tLISTEN\tlist", "play\tLISTEN\tlist", "repeated id")
refused("list\tlisten", "list\tread", "exactly one place")
refused("quit\tQUIT\tpage", "favorites2\tQUIT\tpage", "its page must come first")
refused("open\tsleep", "open\tnap", "unknown action")
refused("open\tsleep", "open\tapp:My App", "bad app")
refused("power\tshutdown", "power\t", "has one")
refused("menu-dim\tword\tON\tD11", "menu-dim\tword\tON\tD 11", "not one short word")
refused("menu-dim\tword\tON", "menu-dim\tword\tEVERY MINUTE", "row does not fit")
refused("THE MENU STAYS LIT", "THE MENU STAYS LIT FOR AS LONG AS IT IS OPEN", "note does not fit")
refused("setting\tmenu-dim", "setting\tcharge-limit", "exactly one row")
print("ok - the menu tree is current and refuses rows that would not fit")
