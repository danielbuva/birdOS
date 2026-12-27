#!/usr/bin/env python3
"""The menu tree (docs/MENU.md): the header is current, and lines the launcher
could not show are refused where they are written."""
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("menu", ROOT/"generate-launcher-menu.py")
menu = importlib.util.module_from_spec(spec)
sys.modules["menu"] = menu
spec.loader.exec_module(menu)

text = menu.SOURCE.read_text()
home, settings, words = menu.parse(text)
order = menu.live(home, settings)
languages = menu.all_languages(order, settings, words)
assert menu.HEADER.read_text() == menu.header(order, settings, words, languages), "run generate-launcher-menu.py"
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

# Two rows never share a number (one would open the other's screen), and the
# supervisor's two tables and the handoff's list hold the same numbers.
numbers = list(menu.ACTIONS.values())
assert len(set(numbers)) == len(numbers), sorted(numbers)
listed = [int(n) for n in re.search(r"^\t\t([0-9|]+)\) return 0 ;;$", supervisor, re.M).group(1).split("|")]
handoff = [int(n) for n in re.findall(r"^\t\t([0-9]+)\) consume_handoff_action", supervisor, re.M)]
after = supervisor.split('case "$RESULT" in\n\t\t10) run_games', 1)[1].split("esac", 1)[0]
later = [10] + [int(n) for n in re.findall(r"^\t\t([0-9]+)\)", after, re.M)]
assert listed == handoff == later, (listed, handoff, later)
assert set(numbers) <= set(listed), sorted(set(numbers) - set(listed))

# A row that arrives: one changed line, and the page above it appears.
grown = text.replace("tools.clock\tCLOCK\tlater", "tools.clock\tCLOCK\topen\tupdate\t\trecent")
assert grown != text
ids = [n.id for n in menu.live(*menu.parse(grown)[:2])]
assert "tools.clock" in ids and "tools.web" not in ids


# The store itself is a fixed row that opens by address, like an installed app.
store = text.replace("applications.store\tAPP STORE\tlater", "applications.store\tAPP STORE\topen\tapp:store")
nodes = {n.id: n for n in menu.live(*menu.parse(store)[:2])}
assert nodes["manage.applications.store"].app == "app:store"
assert "ACTION_OPEN_APP" in menu.header(list(nodes.values()), settings, words, {}).split("APP STORE", 1)[1].split("\n")[0]


def refused(old, new, reason):
    assert text.count(old) >= 1, old
    try:
        tree, values, said = menu.parse(text.replace(old, new, 1))
        menu.fit(menu.live(tree, values), values, said, lambda message: menu.fail(0, message))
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
refused("THE SCREEN DOESN'T DIM IN THE MENU", "THE SCREEN DOESN'T DIM IN THE MENU FOR AS LONG AS IT IS OPEN AND EVEN LONGER", "note does not fit")
refused("setting\tmenu-dim", "setting\tcharge-limit", "exactly one row")

# Every language has every text, each one fits, and its file is for this menu only.
english = menu.texts(order, settings, words)
names = menu.slots(order, settings, words)
key = menu.keys(names, english)
assert set(languages) == {"es", "pt", "fr", "de", "it", "ru", "zh", "ja", "ko"} and all(len(t) == len(english) for t in languages.values())


def parts(data):
    assert data[:8] == b"BIRDLANG"
    sizes = [int.from_bytes(data[8 + 4 * i:12 + 4 * i], "little") for i in range(3)]
    assert len(data) == 20 + sum(sizes)
    block = data[20:20 + sizes[0]]
    count = int.from_bytes(block[:4], "little")
    keys = [int.from_bytes(block[4 + 4 * i:8 + 4 * i], "little") for i in range(count)]
    assert keys == sorted(set(keys)) and set(keys) == set(key) - {0}
    at = 4 + 4 * count
    for _ in keys:
        at = block.index(0, at) + 1
    return block[4 + 4 * count:at], block[at:]


for name, own in languages.items():
    texts, glyphs = parts(menu.language_file(key, own, menu.screen_words(name)))
    assert (texts.isascii() and not glyphs) or name in ("ru", "zh", "ja", "ko"), name
    assert [t for t, e in zip(own, english) if bool(t) != bool(e)] == [], name
# A changed English text changes its own key and no other.
changed = menu.keys(names, english[:-1] + ["X"])
assert changed[:-1] == key[:-1] and changed[-1] != key[-1]
# A language nobody has checked is complete and fits, and no build holds it.
for waiting in sorted(menu.TEXTS.glob("*.tsv")):
    if waiting.stem not in languages:
        own = menu.translated(waiting.stem, waiting.read_text(), order, settings, words)
        assert len(own) == len(english), waiting.stem
        # Its file: every text, then glyphs for the letters the launcher lacks.
        texts, tail = parts(menu.language_file(key, own, {}))
        assert bool(tail) == any(ord(c) > 0x7F for t in own for c in t.translate(menu.LOOKALIKE).translate(menu.MARKS))
        assert not tail or (len(tail) - 1 - 8 * tail[0]) % 24 == 0, waiting.stem
spanish = (menu.TEXTS/"es.tsv").read_text()


def wrong(old, new, reason):
    assert spanish.count(old) == 1, old
    try:
        menu.translated("es", spanish.replace(old, new), order, settings, words)
    except SystemExit as error:
        assert reason in str(error), (reason, error)
    else:
        raise AssertionError(f"accepted: {new!r}")


wrong("QUIT\tSALIR\n", "", "nothing for 'QUIT'")
wrong("QUIT\tSALIR", "QUIT\tSalir", "letters the menu has")
wrong("QUIT\tSALIR", "QUIT\tSALIR DE AQU\u00cd YA", "longer than 14")
wrong("CHARGE LIMIT\tCARGA M\u00c1X.", "CHARGE LIMIT\tL\u00cdMITE DE CARGA", "row does not fit")
wrong("NONE\tNO HAY", "NONE\tNO HAY NINGUNA", "longer than 12")
wrong("FILES\tTÍTULOS", "FILES\tARCHIVOS", "row does not fit")
wrong("PAGE\tPASAR", "PAGE\tP\u00c1GINA", "no room for a mark")
wrong("PAGE\tPASAR", "PAGE\tPASAR\nNO SUCH ROW\tNADA", "the menu has no")
print("ok - the menu tree is current and refuses rows that would not fit")
