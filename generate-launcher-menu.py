#!/usr/bin/env python3
"""Generate launcher/menu.generated.h from launcher/menu.tsv (docs/MENU.md)."""

from __future__ import annotations

import argparse
import dataclasses
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent
SOURCE = ROOT / "launcher/menu.tsv"
HEADER = ROOT / "launcher/menu.generated.h"
STATE = "/storage/bird-data/Bird/state"

KINDS = ("page", "list", "open", "setting", "info", "power", "apps", "later")
LISTS = ("systems", "ports", "favorites", "recent", "listen", "read", "watch")
INFOS = ("reserve",)
# How a frontend tells the supervisor what to do next: its exit status.
ACTIONS = {"launch": 10, "shutdown": 11, "portmaster": 12, "reboot": 14,
           "input-tester": 15, "update": 17, "bluetooth": 18, "import-saves": 19,
           "problem-report": 20, "wifi": 21, "sleep": 22,
           "open-app": 23}  # which app is in the request file
STORES = ("word", "battery", "tiles")
TILES = 9          # the first nine roots; at most one more waits for a tile
MAX_ROWS = 9
MAX_APPS = 32       # rows that installed apps bring, on top of the fixed ones
MAX_NODES = 64     # one bit each in the launcher's mask of hidden rows
MAX_TEXT = 18      # what a row shows without scrolling
MAX_PAGE_TEXT = 14  # what the name down the side has room for
MAX_NOTE = 30      # the line under the list
GLYPHS = re.compile(r"[A-Z0-9 !%&'()*,./:>?-]+")


@dataclasses.dataclass
class Node:
    id: str
    label: str
    kind: str
    target: str = ""
    part: str = ""
    recent: bool = False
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


def parse(text: str) -> tuple[Node, dict[str, Setting]]:
    """The whole tree, with what doesn't exist yet, and the settings."""
    home = Node("", "HOME", "page")
    nodes = {"": home}
    settings: dict[str, Setting] = {}
    in_settings = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("#"):
            in_settings |= line.startswith("# setting\t")
            continue
        if not line.strip():
            continue
        fields = line.split("\t")
        if in_settings:
            if len(fields) != 5:
                fail(number, "a setting has five columns")
            name, store, label, value, note = fields
            if store not in STORES:
                fail(number, f"unknown store {store!r}")
            if not GLYPHS.fullmatch(note) or len(note) > MAX_NOTE:
                fail(number, f"note does not fit: {note!r}")
            if store == "word" and not re.fullmatch(r"[A-Za-z0-9-]{0,15}", value):
                fail(number, f"value is not one short word: {value!r}")
            setting = settings.setdefault(name, Setting(name, store, []))
            if setting.store != store or label in (c[0] for c in setting.choices):
                fail(number, "contradicts an earlier line")
            setting.choices.append((label, value, note))
            continue
        if not 3 <= len(fields) <= 6:
            fail(number, "a row has three to six columns")
        fields += [""] * (6 - len(fields))
        node = Node(*fields[:5], recent=fields[5] == "recent", line=number)
        if fields[5] not in ("", "recent"):
            fail(number, f"unknown mark {fields[5]!r}")
        if not re.fullmatch(r"[a-z0-9]+(\.[a-z0-9]+)*", node.id) or node.id in nodes:
            fail(number, f"bad or repeated id {node.id!r}")
        if not re.fullmatch(r"[a-z0-9-]{1,40}", node.key):
            fail(number, "id is too long for choices.txt")
        if node.part and not re.fullmatch(r"(app:)?[a-z0-9-]{1,40}", node.part):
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
        parent = nodes.get(node.id.rpartition(".")[0])
        if parent is None or parent.kind != "page":
            fail(number, "its page must come first")
        nodes[node.id] = node
        parent.children.append(node)
    return home, settings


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
    if not TILES <= len(home.children) <= TILES + 1:
        raise SystemExit(f"{SOURCE.name}: {len(home.children)} roots for {TILES} tiles")
    for name in ("manage", "quit"):
        if name not in [root.id for root in home.children[:TILES]]:
            raise SystemExit(f"{SOURCE.name}: {name} needs a tile")
    if [k for k, s in settings.items() if s.store == "tiles"] != \
            [f"tile-{i}" for i in range(1, TILES + 1)]:
        raise SystemExit(f"{SOURCE.name}: each home tile needs its setting, in order")
    if len(order) > MAX_NODES:
        raise SystemExit(f"{SOURCE.name}: more than {MAX_NODES} rows")
    lists = [n.target for n in order if n.kind == "list"]
    if sorted(lists) != sorted(LISTS):
        raise SystemExit(f"{SOURCE.name}: each list needs exactly one place: {', '.join(LISTS)}")
    used = [n.target for n in order if n.kind == "setting"]
    if sorted(used) != sorted(settings):
        raise SystemExit(f"{SOURCE.name}: each setting needs exactly one row and its choices")
    for node in order:
        if node.kind == "info" and node.target not in INFOS:
            fail(node.line, f"unknown info {node.target!r}")
        if node.kind in ("open", "power") and node.action not in ACTIONS:
            fail(node.line, f"unknown action {node.target!r}")
        if node.kind == "setting":
            choices = [c[0] for c in settings[node.target].choices]
            if settings[node.target].store == "tiles":
                choices = [root.label for root in home.children]
            for label in choices:
                if len(f"{node.label}: {label}") > MAX_TEXT:
                    fail(node.line, f"row does not fit: {node.label}: {label}")
    return order


def macro(prefix: str, name: str) -> str:
    return prefix + re.sub(r"[^A-Z0-9]", "_", name.upper())


def text(value: str) -> str:
    return '"' + value + '"' if value else "0"


def header(order: list[Node], settings: dict[str, Setting]) -> str:
    out = ["/* Generated by generate-launcher-menu.py from menu.tsv. Do not edit. */",
           "#ifndef BIRD_MENU_GENERATED_H", "#define BIRD_MENU_GENERATED_H", ""]
    kinds = [k for k in KINDS if k not in ("apps", "later")]
    out += [f"#define {macro('MENU_KIND_', k)} {i}U" for i, k in enumerate(kinds)] + [""]
    out += [f"#define {macro('MENU_LIST_', k)} {i}U" for i, k in enumerate(LISTS)] + [""]
    out += [f"#define {macro('ACTION_', k)} {v}" for k, v in ACTIONS.items()] + [""]
    out += [f"#define {macro('MENU_INFO_', k)} {i}U" for i, k in enumerate(INFOS)] + [""]
    out += [f"#define {macro('SETTING_', k)} {i}U" for i, k in enumerate(settings)]
    out += [f"#define SETTING_COUNT {len(settings)}U", ""]
    out += [f"#define {macro('MENU_NODE_', n.id or 'home')} {n.index}U" for n in order]
    out += [f"#define MENU_NODE_COUNT {len(order)}U",
            f"#define MENU_APPS {MAX_APPS}U",
            f"#define MENU_PAGE_MAX {MAX_ROWS}U",
            f"#define MENU_TILES {TILES}U",
            f"#define MENU_ROOTS {len(order[0].children)}U /* nodes 1 to this */",
            f"#define MENU_TEXT_MAX {MAX_TEXT}U", ""]
    out += ["struct menu_node {",
            "    const char *label;",
            "    const char *key;  /* its name in choices.txt */",
            "    const char *part; /* the optional part it needs, or 0 */",
            "    const char *app;  /* the address of an app, or 0 */",
            "    unsigned char kind;",
            "    unsigned char target; /* a list, an action, a setting or an info */",
            "    unsigned char parent;",
            "    unsigned char first; /* its rows are neighbours */",
            "    unsigned char count;",
            "    unsigned char recent; /* opening it counts as activity */",
            "};", "",
            "struct menu_choice {",
            "    const char *label, *value, *note;",
            "};", "",
            "struct menu_setting {",
            "    const char *path, *temp;",
            "    const struct menu_choice *choice;",
            "    unsigned count;",
            "};", "",
            "/* The launcher fills the last ones with the rows of installed apps. */",
            "static struct menu_node menu_node[MENU_NODE_COUNT + MENU_APPS] = {"]
    prefix = {"list": "MENU_LIST_", "open": "ACTION_", "power": "ACTION_",
              "setting": "SETTING_", "info": "MENU_INFO_"}
    for n in order:
        target = macro(prefix[n.kind], n.action) if n.kind in prefix else "0"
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
        out.append(f"static const struct menu_choice menu_{name}_choice[] = {{")
        for label, value, note in s.choices:
            if s.store != "word":
                label = value = ""
            out.append(f'    {{"{label}", "{value}", "{note}"}},')
        out += ["};"]
    out += ["", "static const struct menu_setting menu_setting[SETTING_COUNT] = {"]
    for s in settings.values():
        name = s.name.replace("-", "_")
        path = f"{STATE}/" + {"word": s.name, "battery": "battery-policy", "tiles": "home-tiles"}[s.store]
        out += [f"    [{macro('SETTING_', s.name)}] = {{",
                f'        "{path}",', f'        "{path}.new",',
                f"        menu_{name}_choice, {len(s.choices)}U}},"]
    out += ["};", "", "#endif", ""]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="fail if the header is stale")
    args = ap.parse_args()
    home, settings = parse(SOURCE.read_text())
    generated = header(live(home, settings), settings)
    if args.check:
        if not HEADER.exists() or HEADER.read_text() != generated:
            print(f"{HEADER.relative_to(ROOT)} is stale; run generate-launcher-menu.py", file=sys.stderr)
            return 1
        return 0
    HEADER.write_text(generated)
    print(f"wrote {HEADER.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
