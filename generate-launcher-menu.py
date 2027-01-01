#!/usr/bin/env python3
"""Generate launcher/menu.generated.h from launcher/menu.tsv (docs/MENU.md)."""

from __future__ import annotations

import argparse
import hashlib
import dataclasses
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent
SOURCE = ROOT / "launcher/menu.tsv"
HEADER = ROOT / "launcher/menu.generated.h"
THEMES = ROOT / "kernel/rocknix/provision/themes.py"  # holds MENU_TREE
SCREENS = ROOT / "launcher/screen-text"  # what screens and apps say, the same way
FORMAT = r"%(?:%|[-+#0]*\d*(?:\.\d+)?(?:hh|h|ll|l|z)?[a-zA-Z])"
TEXTS = ROOT / "launcher/menu-text"   # LANGUAGE.tsv: English, a tab, the same in that language
STATE = "/storage/bird-data/Bird/state"

KINDS = ("page", "list", "open", "setting", "info", "power", "apps", "later")
LISTS = ("systems", "ports", "favorites", "recent", "search", "listen", "read", "watch",
         "collections")
# A button shortcut in a game: the row's name is translated, its buttons are not.
KEYS = {"keys-menu": "MENU", "keys-dpad": "MENU + X", "keys-save": "MENU + R1",
        "keys-load": "MENU + L1", "keys-fast": "MENU + R2", "keys-quit": "MENU + START",
        "keys-brightness": "MENU + VOLUME"}
INFOS = ("reserve", "second-card", "time-left", "version", *KEYS)
# How a frontend tells the supervisor what to do next: its exit status.
ACTIONS = {"launch": 10, "shutdown": 11, "portmaster": 12, "reboot": 14,
           "input-tester": 15, "update": 17, "bluetooth": 18, "import-saves": 19,
           "problem-report": 20, "wifi": 21, "sleep": 22,
           "open-app": 23,  # which app is in the request file
           "licenses": 24,
           "together": 25,
           "collections": 26,  # what to do is in the request file
           "players": 27, "start-picture": 28,
           "emulators": 29,
           "downloads": 30, "folders": 31, "about": 32}
# Rows the menu acts on itself. It never leaves one for the supervisor.
# home-tiles: A starts arranging Home. brightness, volume: A opens the panel at that row.
OWN_ACTIONS = ("home-tiles", "brightness", "volume")
STORES = ("word", "battery", "code")  # code: ON with a saved unlock code
LABELLED = ("word", "code")  # their choices have texts of their own
# Old card words remain generated for the legacy button readers, not live rows.
LEGACY_SETTINGS = {"button-layout", "button-style"}
HOME_MAX = 18      # the most tiles Home can hold
SERVED = 48        # rows of a page that another program fills
TILES = 9          # the first nine roots; at most two more wait for a tile
MAX_ROWS = 9
MAX_APPS = 64      # rows that installed apps and themes bring, on top of the fixed ones
MAX_NODES = 128    # behind the roots: one bit each in the launcher's mask of hidden rows
MAX_TEXT = 18      # what a row shows without scrolling
MAX_NARROW = 29    # "NAME: VALUE" of a row drawn whole in narrower letters
MAX_PAGE_TEXT = 14  # what the name down the side has room for
MAX_NOTE = 60      # the note under the list, in two lines of NOTE_LINE
NOTE_LINE = 30
MAX_WORD = 12      # one of the words in the help line
MAX_INSIDE = 28    # a line under a row of the page that Start opens
MAX_RESERVE = 11   # its row goes on with ": 999 MB"
# The menu's letters are one byte each. Names never hold a small letter, so the
# letters with a mark take those codes. The launcher's font has them in this order.
ACCENTED = "ÁÀÂÃÉÊÍÓÔÕÚÑÇÈÌÒÙÄÖÜËÎÏÛ"
GLYPHS = re.compile(r"[A-Z0-9 !%&'()*,./:>?" + ACCENTED + "-]+")
MARKS = {ord(c): chr(ord("a") + i) for i, c in enumerate(ACCENTED)}
# A translation may also write Russian, Chinese, Japanese or Korean. Their
# glyphs travel in the language's own file (docs/LANGUAGES.md).
CYRILLIC = "".join(map(chr, range(0x410, 0x430))) + "\u0401"
WIDE = "\u3000-\u30ff\u4e00-\u9fff\uac00-\ud7a3\uff01-\uff5e"
TRANSLATED = re.compile(r"[A-Z0-9 !%&'()*,./:>?_" + ACCENTED + CYRILLIC + WIDE + "-]+")
# These Russian letters look like Latin ones and use theirs.
LOOKALIKE = str.maketrans("\u0410\u0412\u0415\u041a\u041c\u041d\u041e\u0420\u0421\u0422\u0425", "ABEKMHOPCTX")
GLYPH_FILE = TEXTS / "glyphs.txt"


@dataclasses.dataclass
class Node:
    id: str
    label: str
    kind: str
    target: str = ""
    part: str = ""
    recent: bool = False
    page: str = ""  # the page it is on, when its id doesn't say so
    line: int = 0
    children: list["Node"] = dataclasses.field(default_factory=list)
    index: int = 0
    parent: int = 0

    @property
    def action(self) -> str:
        return "open-app" if self.target.startswith("app:") else self.target

    @property
    def app(self) -> str:
        """Its address, if it has one."""
        if self.action == "open-app":
            return self.target
        return "app:" + self.target if self.recent else ""

    @property
    def place(self) -> str:
        """The id of its page. An id stays when its row moves to another page:
        cards name rows by it (choices.txt, Favorites, Home's tiles)."""
        return self.page or self.id.rpartition(".")[0]

    @property
    def key(self) -> str:
        """The name of this row in a card's choices.txt."""
        return "menu-" + self.id.replace(".", "-")


@dataclasses.dataclass
class Setting:
    name: str
    store: str
    choices: list[tuple[str, str, str]]


def fail(line: int, message: str) -> None:
    raise SystemExit(f"{SOURCE.name}:{line}: {message}")


def parse(text: str) -> tuple[Node, dict[str, Setting], dict[str, str]]:
    """The whole tree, with what doesn't exist yet, the settings and the single words."""
    home = Node("", "HOME", "page")
    nodes = {"": home}
    settings: dict[str, Setting] = {}
    words: dict[str, str] = {}
    in_settings = in_words = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("#"):
            in_settings |= line.startswith("# setting\t")
            in_words |= line.startswith("# word\t")
            continue
        if not line.strip():
            continue
        fields = line.split("\t")
        if in_words:
            if len(fields) != 2 or not re.fullmatch("[a-z-]+", fields[0]) or fields[0] in words:
                fail(number, "a word has a name of its own and a text")
            if not GLYPHS.fullmatch(fields[1]) or len(fields[1]) > word_limit(fields[1]):
                fail(number, f"word does not fit: {fields[1]!r}")
            words[fields[0]] = fields[1]
            continue
        if in_settings:
            if len(fields) != 5:
                fail(number, "a setting has five columns")
            name, store, label, value, note = fields
            if store not in STORES:
                fail(number, f"unknown store {store!r}")
            if not GLYPHS.fullmatch(note) or len(note) > MAX_NOTE or not two_lines(note):
                fail(number, f"note does not fit: {note!r}")
            if store == "word" and not re.fullmatch(r"[A-Za-z0-9-]{0,15}", value):
                fail(number, f"value is not one short word: {value!r}")
            setting = settings.setdefault(name, Setting(name, store, []))
            if setting.store != store or label in (c[0] for c in setting.choices):
                fail(number, "contradicts an earlier line")
            setting.choices.append((label, value, note))
            continue
        if not 3 <= len(fields) <= 7:
            fail(number, "a row has three to seven columns")
        fields += [""] * (7 - len(fields))
        node = Node(*fields[:5], recent=fields[5] == "recent", page=fields[6], line=number)
        if fields[5] not in ("", "recent"):
            fail(number, f"unknown mark {fields[5]!r}")
        if not re.fullmatch(r"[a-z0-9]+(\.[a-z0-9]+)*", node.id) or node.id in nodes:
            fail(number, f"bad or repeated id {node.id!r}")
        if not re.fullmatch(r"[a-z0-9-]{1,40}", node.key):
            fail(number, "id is too long for choices.txt")
        if node.part and not re.fullmatch(r"((app:)?[a-z0-9-]{1,40}|own:[A-Za-z][A-Za-z/-]{0,39})", node.part):
            fail(number, f"bad part {node.part!r}")
        if node.kind not in KINDS:
            fail(number, f"unknown kind {node.kind!r}")
        if not GLYPHS.fullmatch(node.label) or len(node.label) > MAX_TEXT:
            fail(number, f"label does not fit: {node.label!r}")
        if node.kind in ("page", "list", "apps") and len(node.label) > MAX_PAGE_TEXT:
            fail(number, f"page name does not fit: {node.label!r}")
        if (node.kind in ("page", "apps", "later")) == bool(node.target):
            fail(number, "a page has no target, and everything else that works has one")
        if node.action == "open-app" and not re.fullmatch(r"app:[a-z0-9-]{1,40}", node.target):
            fail(number, f"bad app {node.target!r}")
        if node.recent and node.kind != "open":
            fail(number, "only something that opens goes into Recent")
        parent = nodes.get(node.place)
        if parent is None or parent.kind != "page":
            fail(number, "its page must come first")
        nodes[node.id] = node
        parent.children.append(node)
    return home, settings, words


def word_limit(english: str) -> int:
    return MAX_NOTE if " " in english else MAX_WORD


def existing(node: Node) -> bool:
    return node.kind != "later" and (node.kind != "page" or any(map(existing, node.children)))


def live(home: Node, settings: dict[str, Setting]) -> list[Node]:
    """What the launcher holds: every root, and below them only what exists.
    Children of one page are neighbours."""
    order = [home]
    for node in order:
        children = [c for c in node.children if node is home or existing(c)]
        if node is not home and len(children) > MAX_ROWS:
            fail(node.line, f"{node.id or 'home'} has more than {MAX_ROWS} rows")
        node.children = children
        for child in children:
            if child.kind == "apps":
                child.kind = "page"  # the launcher hides it until an app is on it
            child.parent, child.index = node.index, len(order)
            order.append(child)
    if not TILES <= len(home.children) <= TILES + 2:
        raise SystemExit(f"{SOURCE.name}: {len(home.children)} roots for {TILES} tiles")
    for name in ("manage", "quit"):
        if name not in [root.id for root in home.children[:TILES]]:
            raise SystemExit(f"{SOURCE.name}: {name} needs a tile")
    if len(order) - len(home.children) > MAX_NODES:
        raise SystemExit(f"{SOURCE.name}: more than {MAX_NODES} rows")
    lists = [n.target for n in order if n.kind == "list"]
    if sorted(lists) != sorted(LISTS):
        raise SystemExit(f"{SOURCE.name}: each list needs exactly one place: {', '.join(LISTS)}")
    used = [n.target for n in order if n.kind == "setting"]
    if not LEGACY_SETTINGS <= settings.keys() or sorted(used) != sorted(settings.keys() - LEGACY_SETTINGS):
        raise SystemExit(f"{SOURCE.name}: each setting needs exactly one row and its choices")
    for node in order:
        if node.kind == "info" and node.target not in INFOS:
            fail(node.line, f"unknown info {node.target!r}")
        if node.kind in ("open", "power") and node.action not in ACTIONS and node.action not in OWN_ACTIONS:
            fail(node.line, f"unknown action {node.target!r}")
    return order


def macro(prefix: str, name: str) -> str:
    return prefix + re.sub(r"[^A-Z0-9]", "_", name.upper())


def text(value: str) -> str:
    return '"' + value.translate(MARKS) + '"' if value else "0"


def texts(order: list[Node], settings: dict[str, Setting], words: dict[str, str]) -> list[str]:
    """Every text of the menu in the order the launcher takes them from a language file."""
    out = [n.label for n in order]
    for s in settings.values():
        for label, _, note in s.choices:
            out += [label if s.store in LABELLED else "", note]
    return out + list(words.values())


def slots(order: list[Node], settings: dict[str, Setting], words: dict[str, str]) -> list[str]:
    """What each text of texts() is, by a name that stays when rows move."""
    out = [f"row {n.id}" for n in order]
    for s in settings.values():
        for i, (_, value, _) in enumerate(s.choices):
            out += [f"choice {s.name} {value or i}", f"note {s.name} {value or i}"]
    return out + [f"word {name}" for name in words]


def keys(names: list[str], english: list[str]) -> list[int]:
    """One number for a text's place and its English, or 0 where there is none.
    A language file finds its texts by these, so after an update an old file
    still has every text that didn't change and English shows for the rest."""
    out = []
    for name, value in zip(names, english):
        key = 0
        if value:
            key = 2166136261
            for byte in packed(name) + packed(value):
                key = (key ^ byte) * 16777619 % 2**32
        out.append(key)
    used = [k for k in out if k]
    if len(set(used)) != len(used):
        raise SystemExit("two menu texts have the same key")
    return out


def packed(value: str) -> bytes:
    return value.translate(MARKS).encode("ascii") + b"\0"


def wide(c: str) -> bool:
    return ord(c) >= 0x3000


def two_lines(note: str) -> bool:
    """The launcher breaks a long note at the last space that fits."""
    if columns(note) <= NOTE_LINE:
        return True
    cut = note.rfind(" ", 0, NOTE_LINE + 1)
    return cut > 0 and columns(note[cut + 1:]) <= NOTE_LINE and columns(note[:cut]) <= NOTE_LINE


def columns(value: str) -> int:
    """Letter cells a text takes: a wide character takes two."""
    return len(value) + sum(map(wide, value))


def glyphs() -> dict[str, list[int]]:
    """Rows of dots for each character the font in the launcher does not have."""
    out = {}
    for line in GLYPH_FILE.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            code, *rows = line.split()
            out[chr(int(code.removeprefix("U+"), 16))] = [int(r, 16) for r in rows]
    return out


def shaped(text: str) -> str:
    """A translated text with the look-alike Russian letters as Latin ones. A
    word of only those keeps one of its own, so that a look can tell it is not
    English and does not write it small, where the two differ."""
    out = text.translate(LOOKALIKE)
    cyrillic = re.search("[\u0400-\u04ff]", text)
    if cyrillic and not re.search("[\u0400-\u04ff]", out):
        at = cyrillic.start()
        out = out[:at] + text[at] + out[at + 1:]
    return out


def menu_letters(own: list[str], pages: list[str]) -> list[str]:
    """What the launcher's font lacks, narrow letters first: of the menu's own texts,
    then of what a page says that another program fills (launcher/bird-page-out.h)."""
    table = glyphs()
    said = [shaped(t).translate(MARKS) for t in own]
    said += ["".join(c for c in shaped(t.upper()).translate(MARKS) if c in table) for t in pages]
    used = dict.fromkeys(c for t in said for c in t if ord(c) > 0x7F)
    return sorted(used, key=wide)


def menu_block(key: list[int], own: list[str], pages: list[str] = []) -> bytes:
    """A count, that many keys in rising order, their texts, then the glyphs
    they need. A Cyrillic letter with its own
    shape is one byte from 1 up. A wide character is two: a byte above those,
    below a space, and one from 0x80 up. Names on a card hold neither."""
    used = menu_letters(own, pages)
    own = [shaped(t).translate(MARKS) for t in own]
    narrow = [c for c in used if not wide(c)]
    broad = [c for c in used if wide(c)]
    first = len(narrow) + 1
    if first > 0x20 or len(broad) > (0x20 - first) * 128:
        raise SystemExit("too many letters for one language file")
    code = {c: bytes([i + 1]) for i, c in enumerate(narrow)}
    code |= {c: bytes([first + i // 128, 0x80 + i % 128]) for i, c in enumerate(broad)}
    pairs = sorted((k, t) for k, t in zip(key, own) if k)
    out = len(pairs).to_bytes(4, "little") + b"".join(k.to_bytes(4, "little") for k, _ in pairs)
    out += b"".join(b"".join(code.get(c) or c.encode("ascii") for c in t) + b"\0" for _, t in pairs)
    if used:
        table = glyphs()
        for c in used:
            if c not in table or len(table[c]) != (12 if wide(c) else 8):
                raise SystemExit(f"no glyph for {c!r}: run tools/menu-glyphs.py")
        out += bytes([len(narrow)]) + b"".join(bytes(table[c]) for c in narrow)
        out += b"".join(r.to_bytes(2, "little") for c in broad for r in table[c])
    return out


def screen_words(name: str) -> dict[str, str]:
    """What screens and apps say in a language: English, a tab, the same."""
    path = SCREENS / f"{name}.tsv"
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) != 2 or not all(parts) or parts[0] in out:
            raise SystemExit(f"{path.name}: {line!r} is not one English text and one translation")
        if re.findall(FORMAT, parts[0]) != re.findall(FORMAT, parts[1]):
            raise SystemExit(f"{path.name}: {line!r} has other %-marks than the English")
        out[parts[0]] = parts[1]
    return out


def page_phrases() -> list[str]:
    """What the programs behind the menu's pages say there, in English."""
    return [l for l in (SCREENS / "pages.txt").read_text(encoding="utf-8").splitlines()
            if l and not l.startswith("#")]


def language_file(key: list[int], own: list[str], screens: dict[str, str]) -> bytes:
    """<code>.birdlang (docs/LANGUAGES.md): the menu's part first, so the menu
    reads no further, then the words of screens and apps, then their glyphs."""
    pages = [screens[p] for p in page_phrases() if p in screens]
    menu = menu_block(key, own, pages)
    letters = "".join(menu_letters(own, pages)) if screens else ""
    # Same tab-separated records as older files. A screen can now look
    # up a label by binary search without building a table at launch.
    pairs = [*screens.items(), *([("MENU LETTERS", letters)] if letters else [])]
    words = "".join(f"{english}\t{said}\n" for english, said in sorted(pairs)).encode()
    table = glyphs() if screens else {}
    used = sorted({c for said in screens.values() for c in said if c in table})
    rows = "".join(f"U+{ord(c):04X} " + " ".join(f"{r:x}" for r in table[c]) + "\n" for c in used).encode()
    parts = [menu, words + b"\0", rows + b"\0"]
    return b"BIRDLANG" + b"".join(len(p).to_bytes(4, "little") for p in parts) + b"".join(parts)


def translated(name: str, table: str, order: list[Node], settings: dict[str, Setting],
               words: dict[str, str]) -> list[str]:
    """The texts in one language. Each has to be there and fit like the English one."""
    def stop(message: str) -> None:
        raise SystemExit(f"{name}: {message}")

    known: dict[str, str] = {}
    for number, line in enumerate(table.splitlines(), 1):
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != 2 or fields[0] in known or not TRANSLATED.fullmatch(fields[1]):
            stop(f"line {number} is not one new English text, a tab and letters the menu has: {line!r}")
        known[fields[0]] = fields[1]
    unused = set(known)

    def say(english: str, limit: int, prefix: str = "") -> str:
        if not english or (prefix == "haptics:" and english.isdigit()):
            return english  # a step is a number in every language
        # A row or a choice may need another word than the same English one elsewhere.
        key = prefix + english if prefix + english in known else english
        if key not in known:
            stop(f"nothing for {english!r}")
        unused.discard(key)
        if columns(known[key]) > limit:
            stop(f"longer than {limit}: {known[key]!r}")
        return known[key]

    own = [dataclasses.replace(n, label=say(
        n.label, MAX_PAGE_TEXT if n.kind in ("page", "list") else
        MAX_RESERVE if n.kind == "info" and n.target not in KEYS else MAX_TEXT, n.id + ":")) for n in order]
    mine = {k: Setting(s.name, s.store, [
        (c[0] if k == "language" or s.store not in LABELLED else say(c[0], MAX_TEXT, k + ":"), c[1],
         c[2] if k == "language" else say(c[2], MAX_NOTE)) for c in s.choices])
        for k, s in settings.items()}
    for s in mine.values():
        for c in s.choices:
            if not two_lines(c[2]):
                stop(f"does not break into two lines: {c[2]!r}")
    said = {k: say(w, word_limit(w), f"word.{k}:") for k, w in words.items()}
    for k, w in said.items():
        marked = w.translate(MARKS) != w and any(c in ACCENTED + "\u0419\u0401" for c in w)
        # The quick panel's two words are drawn large, with room above, and a toast has room.
        if " " not in w and k not in ("on", "off", "quick-title", "brightness", "volume", "random-game", "restarting") and not k.startswith("card-") and marked:
            stop(f"the help line and the picture panel have no room for a mark: {w!r}")
    if unused:
        stop(f"the menu has no {sorted(unused)[0]!r}")
    fit(own, mine, said, stop)
    return texts(own, mine, said)


def fit(order: list[Node], settings: dict[str, Setting], words: dict[str, str], stop) -> None:
    """A setting's row shows its name and any of its values without scrolling,
    and so does the second card's, up to 9999 files."""
    for name in ("fastest-note", "fastest-more", "all-extras-note", "all-extras-more",
                 "last-note", "last-more", "title-note", "title-more"):
        if columns(words.get(name, "")) > MAX_INSIDE:
            stop(f"longer than {MAX_INSIDE}: {words[name]!r}")
    for node in order:
        if node.target == "second-card":
            for k, word in words.items():
                label = f"{node.label}: {'9999 ' if k == 'card-files' else ''}{word}"
                if k.startswith("card-") and not k.endswith("-note") and columns(label) > MAX_NARROW:
                    stop(f"row does not fit: {label}")
        if node.target in KEYS and columns(f"{node.label}: {KEYS[node.target]}") > MAX_NARROW:
            stop(f"row does not fit: {node.label}: {KEYS[node.target]}")
        if node.kind != "setting":
            continue
        name = node.target
        choices = [c[0] for c in settings[name].choices]
        if name == "charge-limit":
            choices = ["100%"]
        elif name == "passthrough":
            choices = [words["on"], words["off"]]
        for label in choices:
            if columns(f"{node.label}: {label}") > MAX_NARROW:
                stop(f"row does not fit: {node.label}: {label}")


def header(order: list[Node], settings: dict[str, Setting], words: dict[str, str],
           languages: dict[str, list[str]]) -> str:
    english = texts(order, settings, words)
    key = keys(slots(order, settings, words), english)
    # Room to spare: a file fetched after this build may say more.
    room = 20 + 2 * max(len(menu_block(key, t)) for t in [english, *languages.values()])
    room = (room + 1023) // 1024 * 1024
    out = ["/* Generated by generate-launcher-menu.py from menu.tsv. Do not edit. */",
           "#ifndef BIRD_MENU_GENERATED_H", "#define BIRD_MENU_GENERATED_H", ""]
    kinds = [k for k in KINDS if k not in ("apps", "later")]
    out += [f"#define {macro('MENU_KIND_', k)} {i}U" for i, k in enumerate(kinds)]
    out += [f"#define MENU_KIND_SERVED {len(kinds)}U", ""]
    out += [f"#define {macro('MENU_LIST_', k)} {i}U" for i, k in enumerate(LISTS)] + [""]
    out += [f"#define {macro('ACTION_', k)} {v}" for k, v in ACTIONS.items()]
    out += [f"#define ACTION_LAST {max(ACTIONS.values())}", ""]
    out += [f"#define {macro('MENU_INFO_', k)} {i}U" for i, k in enumerate(INFOS)]
    out += [f"#define MENU_INFO_COUNT {len(INFOS)}U", ""]
    out += [f"#define MENU_INFO_KEYS {INFOS.index(next(iter(KEYS)))}U", "static const char *const menu_keys[] = {",
            "#ifdef BIRD_DEVICE_MENU_M",
            "    " + ", ".join(text(v.replace("MENU", "M", 1)) for v in KEYS.values()),
            "#else",
            "    " + ", ".join(text(v) for v in KEYS.values()), "#endif", "};", ""]
    # tools/system/VERSION, as 0.1.0 and ALPHA 1: fixed when the menu is built.
    version, _, stage = (ROOT / "tools/system/VERSION").read_text().strip().partition("-")
    out += [f'#define MENU_VERSION "{version}"',
            f'#define MENU_VERSION_NOTE {text(stage.upper().replace(".", " "))}', ""]
    out += [f"#define {macro('SETTING_', k)} {i}U" for i, k in enumerate(settings)]
    out += [f"#define SETTING_COUNT {len(settings)}U", ""]
    out += [f"#define {macro('MENU_NODE_', n.id or 'home')} {n.index}U" for n in order]
    # A node's number is one byte: the fixed ones, the apps', Home's tiles, its shelf
    # and the rows of a page that another program fills.
    if len(order) + MAX_APPS + HOME_MAX + 1 + SERVED > 256:
        sys.exit("menu.tsv: node numbers above 255: fewer rows, MAX_APPS, HOME_MAX or SERVED")
    out += [f"#define MENU_NODE_COUNT {len(order)}U",
            f"#define MENU_APPS {MAX_APPS}U",
            f"#define MENU_PAGE_MAX {MAX_ROWS}U",
            f"#define MENU_TILES {TILES}U",
            f"#define HOME_MAX {HOME_MAX}U",
            f"#define MENU_SERVED {SERVED}U",
            f"#define MENU_ROOTS {len(order[0].children)}U /* nodes 1 to this */",
            f"#define MENU_TEXT_MAX {MAX_TEXT}U",
            f"#define MENU_ROW_MAX {MAX_NARROW + 1}U",  # "NAME  VALUE"
            f"#define MENU_NOTE_MAX {MAX_NOTE}U /* a note, or a word that is several */",
            f"#define MENU_WORD_MAX {MAX_WORD}U", ""]
    out += ["/* The texts a language file can replace: the nodes, each choice's label and",
            " * note, then the words. Each has the key it is found by, or 0. */",
            f"#define MENU_TEXT_COUNT {len(english)}U",
            f"#define MENU_TEXT_BYTES {room}U", ""]
    out += [f"#define {macro('WORD_', k)} {i}U" for i, k in enumerate(words)]
    out += [f"#define WORD_COUNT {len(words)}U", ""]
    out += ["static const unsigned menu_text_key[MENU_TEXT_COUNT] = {"]
    out += ["    " + " ".join(f"{k}U," for k in key[i:i + 6]) for i in range(0, len(key), 6)]
    out += ["};", ""]
    out += ["struct menu_node {",
            "    const char *label;",
            "    const char *key;  /* its name in choices.txt */",
            "    const char *part; /* the optional part it needs, or 0 */",
            "    const char *app;  /* the address of an app, or 0 */",
            "    unsigned char kind;",
            "    unsigned char target; /* a list, an action, a setting or an info */",
            "    unsigned char parent;",
            "    unsigned char first; /* its rows are neighbors */",
            "    unsigned char count;",
            "    unsigned char recent; /* opening it counts as activity */",
            "};", "",
            "struct menu_choice {",
            "    const char *label, *value, *note;",
            "};", "",
            "struct menu_setting {",
            "    const char *path, *temp;",
            "    struct menu_choice *choice;",
            "    unsigned count;",
            "};", "",
            "/* The launcher fills the last ones with the rows of installed apps. */",
            "/* Every node there can be: the rows here, one an app, one a Home tile that",
            " * is not a root. A table a frontend keeps by node has this many. */",
            "#define MENU_NODES_ALL (MENU_NODE_COUNT + MENU_APPS + HOME_MAX + 1U + MENU_SERVED)", # HOME_SHELF, then these
            "static struct menu_node menu_node[MENU_NODES_ALL] = {"]
    prefix = {"list": "MENU_LIST_", "open": "ACTION_", "power": "ACTION_",
              "setting": "SETTING_", "info": "MENU_INFO_"}
    for n in order:
        target = macro(prefix[n.kind], n.action) if n.kind in prefix else "0"
        if n.kind == "open" and n.action in OWN_ACTIONS:
            target = "0"
        first = n.children[0].index if n.children else 0
        out.append(f"    [{macro('MENU_NODE_', n.id or 'home')}] = {{{text(n.label)}, "
                   f"{text(n.key if n.id else '')}, {text(n.part)}, "
                   f"{text(n.app)}, {macro('MENU_KIND_', n.kind)}, "
                   f"{target}, {n.parent}, {first}, {len(n.children)}, {int(n.recent)}}},")
    out += ["};", "", "/* Where each list lives. */",
            f"static const unsigned char menu_list_node[{len(LISTS)}] = {{"]
    where = {n.target: n for n in order if n.kind == "list"}
    out += [f"    [{macro('MENU_LIST_', k)}] = {macro('MENU_NODE_', where[k].id)}," for k in LISTS]
    out += ["};", ""]
    for s in settings.values():
        name = s.name.replace("-", "_")
        out.append(f"static struct menu_choice menu_{name}_choice[] = {{")
        for label, value, note in s.choices:
            if s.store not in LABELLED:
                label = ""
            if s.store != "word":
                value = ""
            out.append(f'    {{"{label.translate(MARKS)}", "{value}", "{note.translate(MARKS)}"}},')
        out += ["};"]
    out += ["", "static const struct menu_setting menu_setting[SETTING_COUNT] = {"]
    for s in settings.values():
        name = s.name.replace("-", "_")
        path = f"{STATE}/" + {"word": s.name, "battery": "battery-policy", "code": s.name}[s.store]
        out += [f"    [{macro('SETTING_', s.name)}] = {{",
                f'        "{path}",', f'        "{path}.new",',
                f"        menu_{name}_choice, {len(s.choices)}U}},"]
    out += ["};", "", f'#define HOME_TILES_PATH "{STATE}/home-tiles"',
            f'#define HOME_TILES_TEMP "{STATE}/home-tiles.new"',
            "", "static __attribute__((unused)) const char *menu_word[WORD_COUNT] = {"]
    out += [f"    [{macro('WORD_', k)}] = {text(w)}," for k, w in words.items()]
    out += ["};", "", "#endif", ""]
    return "\n".join(out)


def all_languages(order: list[Node], settings: dict[str, Setting],
                  words: dict[str, str]) -> dict[str, list[str]]:
    names = [value for _, value, _ in settings["language"].choices if value]
    if not set(names) <= {p.stem for p in TEXTS.glob("*.tsv")}:
        raise SystemExit("each language needs a choice in menu.tsv and a file in launcher/menu-text")
    def read(n: str) -> list[str]:
        return translated(f"{n}.tsv", (TEXTS / f"{n}.tsv").read_text(), order, settings, words)

    # A file without a choice in menu.tsv waits for someone who reads the
    # language. It is checked like the others and goes into no build.
    for path in TEXTS.glob("*.tsv"):
        if path.stem not in names:
            read(path.stem)
    for path in SCREENS.glob("*.tsv"):
        screen_words(path.stem)
    return {n: read(n) for n in names}


def tree_stamped() -> str:
    """themes.py with the digest of the menu tree as it is now."""
    rows = (line for line in SOURCE.read_bytes().splitlines() if line.strip() and not line.startswith(b"#"))
    tree = hashlib.sha256(b"".join(line + b"\n" for line in rows)).hexdigest()[:8]
    return re.sub(r'^MENU_TREE = "[0-9a-f]{8}"$', f'MENU_TREE = "{tree}"', THEMES.read_text(), flags=re.M)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="fail if the header is stale")
    ap.add_argument("--languages", type=pathlib.Path, metavar="FOLDER",
                    help="write each released language's <code>.birdlang, and nothing else")
    args = ap.parse_args()
    home, settings, words = parse(SOURCE.read_text())
    order = live(home, settings)
    fit(order, settings, words, lambda message: fail(0, message))
    languages = all_languages(order, settings, words)
    if args.languages:
        args.languages.mkdir(parents=True, exist_ok=True)
        key = keys(slots(order, settings, words), texts(order, settings, words))
        for name, own in languages.items():
            (args.languages / f"{name}.birdlang").write_bytes(language_file(key, own, screen_words(name)))
        return 0
    generated = header(order, settings, words, languages)
    if args.check:
        if not HEADER.exists() or HEADER.read_text() != generated:
            print(f"{HEADER.relative_to(ROOT)} is stale; run generate-launcher-menu.py", file=sys.stderr)
            return 1
        if THEMES.read_text() != tree_stamped():
            print(f"{THEMES.relative_to(ROOT)} has an old MENU_TREE; run generate-launcher-menu.py", file=sys.stderr)
            return 1
        return 0
    THEMES.write_text(tree_stamped())
    HEADER.write_text(generated)
    print(f"wrote {HEADER.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
