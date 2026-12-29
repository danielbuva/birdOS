#!/usr/bin/env python3
"""Ordinary button paths through Add to, Collections, Random and Recent.

The real hosted menu reads its own index and synthetic title-only cards.
No game or editor is run. The only list edit adds a game to Finished on a
disposable card; these tests do not model disk durability.
"""
from pathlib import Path
import os
import runpy
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = os.environ.get("CC") or shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform not in ("linux", "darwin"):
    print("SKIP: the film runner needs a C compiler on Linux or macOS")
    sys.exit(77)
matrix = runpy.run_path(str(ROOT / "tools/cloud/theme-host-matrix.py"))
HOME, GAMES, RECENT, COLLECTIONS, COLLECTION, ADD = 0, 3, 9, 10, 11, 12
LONG = "A very long " + ("synthetic title " * 12).strip() + ".gba"
GROUP = "A Collection " + "X" * 50
MISSING = "/storage/roms/GBA/Absent.gba"


def make_card(root, count, groups, kind):
    card = root / "storage"
    games = card / "roms/GBA"
    state = card / "bird-data/Bird/state"
    games.mkdir(parents=True)
    state.mkdir(parents=True)
    (card / "media").mkdir()
    names = [f"Game {i:04d}.gba" for i in range(count)]
    if names:
        names[0] = LONG
    paths = [f"/storage/roms/GBA/{name}" for name in names]
    for name in names:
        (games / name).touch()
    for name, target in (("ROMS", "../roms"), ("MEDIA", "../media")):
        (card / "bird-data" / name).symlink_to(target)
    matrix["index"](ROOT, card)
    matrix["runtime"](root)
    (state / "home-tiles").write_text("collections recent play listen read watch create tools manage quit\n")
    (state / "home-style").write_text("everything\n")
    (state / "recent-games").write_text("36\n")
    (state / "favorites.txt").write_text("")
    history = paths[-60:]
    if kind == "mixed":
        history = [paths[0], MISSING, paths[1], paths[0], paths[2]]
    elif kind == "missing":
        history = [MISSING]
    (state / "recent.txt").write_text("".join(p + "\n" for p in history))
    if groups:
        collections = state / "collections"
        collections.mkdir()
        for i in range(groups):
            lines = history if kind == "mixed" else paths if i == 0 else paths[:1]
            if kind == "empty":
                lines = []
            elif kind == "missing":
                lines = [MISSING]
            name = GROUP if i == 0 else f"Group {i:02d}"
            (collections / f"{name}.txt").write_text("".join(p + "\n" for p in lines))
    return paths


def film(work):
    source = matrix["film_source"](ROOT, work)
    s = source.read_text()
    write = "        if (fwrite(film_screen, 1, sizeof(film_screen), film_video) != sizeof(film_screen)) exit(1);"
    anchor = "                    active_system, catalog.entry_count, favorite_count, recent_count);"
    assert s.count(write) == s.count(anchor) == 1
    s = s.replace(write, "        /* The clock and frame boundaries remain; this test needs no video. */")
    s = s.replace(anchor, anchor + r'''
            fprintf(stderr, "DETAIL %s %u %u\n", film_note, current_count(), item_on_row(selection));
            if (view == VIEW_COLLECTIONS || view == VIEW_COLLECTION || view == VIEW_RECENT ||
                view == VIEW_ADD || view == VIEW_GAMES) {
                for (u32 n = 0U; n < current_count(); n++) {
                    u32 item = item_on_row(n);
                    fprintf(stderr, "ROW %s %u %u %s\n", film_note, n,
                            view == VIEW_ADD ? add_row_is_member(n) : 0U,
                            item < ITEM_MEDIA ? catalog_entry_path(item) : item_name(item));
                }
            }''')
    source.write_text(s)
    binary = work / "film"
    subprocess.run([CC, "-std=gnu11", "-O2", "-w", "-DFILM_PLAIN", "-o", binary, source],
                   check=True, timeout=120)
    return binary


def lists(root):
    state = root / "storage/bird-data/Bird/state"
    return {str(p.relative_to(state)): p.read_bytes()
            for p in [state / "favorites.txt", state / "recent.txt", *sorted((state / "collections").glob("*.txt"))]}


def play(work, binary, base, name, keys, added=None):
    root = work / name
    shutil.copytree(base, root, symlinks=True)
    before = lists(root)
    plan = work / (name + ".plan")
    matrix["buttons"](plan, keys)
    p = subprocess.run([binary, root, plan], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                       check=True, timeout=90, text=True)
    assert not (root / "run/bird/bird-launch-request").exists(), name
    if added:
        before["collections/Finished.txt"] = (added + "\n").encode()
    assert lists(root) == before, name
    rows = {r["label"]: r for r in matrix["observations"](p.stderr)}
    assert len(rows) == len(keys) + 1, name
    for line in p.stderr.splitlines():
        if line.startswith("DETAIL "):
            _, key, count, item = line.split()
            rows[key].update(count=int(count), item=int(item), rows=[])
        elif line.startswith("ROW "):
            _, key, n, member, title = line.split(" ", 4)
            assert int(n) == len(rows[key]["rows"]), (name, line)
            rows[key]["rows"].append((int(member), title))
    return rows


def state(rows, key, view, count=None, selection=None, first=None):
    got = rows[key]
    assert got["view"] == view, (key, got)
    for field, wanted in (("count", count), ("selection", selection), ("first", first)):
        if wanted is not None:
            assert got[field] == wanted, (key, field, got[field], wanted)
    return got


def names(row):
    return [title for _, title in row["rows"]]


def moved(rows, before, after, view, count):
    a, b = state(rows, before, view, count), state(rows, after, view, count)
    assert 0 <= b["selection"] < count and a["selection"] != b["selection"], (before, after)


def main():
    with tempfile.TemporaryDirectory(prefix="bird-collections-recent-screen-") as temp:
        work = Path(temp)
        binary = film(work)
        cards = {}
        paths = {}
        for label, count, groups, kind in (("none", 0, 0, ""), ("one", 1, 1, ""),
                                            ("many", 520, 32, ""), ("mixed", 3, 1, "mixed"),
                                            ("missing", 3, 1, "missing"), ("empty", 3, 1, "empty")):
            cards[label] = work / (label + "-card")
            paths[label] = make_card(cards[label], count, groups, kind)

        def route(case, suffix, keys, **kw):
            return play(work, binary, cards[case], case + "-" + suffix, keys, **kw)

        # Empty roots stay on Home, and X from the Play page does not open a game.
        for case in ("none", "missing"):
            rows = route(case, "recent-empty", "bdaxb")
            state(rows, "key02", HOME, selection=1)
            state(rows, "key03", HOME, selection=1)
        rows = route("none", "collections-empty", "baxb")
        state(rows, "key01", HOME, selection=0)
        state(rows, "key02", HOME, selection=0)
        rows = route("none", "random-empty", "bddax")
        state(rows, "key03", HOME, selection=0)
        state(rows, "key04", HOME, selection=0)

        # A named list with no resolvable rows stays in its names page.
        for case in ("missing", "empty"):
            rows = route(case, "collections-empty", "baaxb")
            state(rows, "key01", COLLECTIONS, 1)
            state(rows, "key02", COLLECTIONS, 1, 0)
            state(rows, "key03", COLLECTIONS, 1, 0)

        # Single-row lists keep their only selection on X. Y shows membership;
        # B restores the exact prior row. Long names remain full in the model.
        for case, view, keys, opened in (("one", COLLECTION, "baaxydbxb", "key02"),
                                         ("one", RECENT, "bdaxydbxb", "key02")):
            rows = route(case, str(view), keys)
            assert names(state(rows, opened, view, 1, 0)) == paths[case]
            state(rows, "key03", view, 1, 0)
            add = state(rows, "key04", ADD, 5)["rows"]
            assert add[0] == (0, "NEW COLLECTION") and (1, GROUP.upper()) in add
            state(rows, "key06", view, 1, 0)
            state(rows, "key07", view, 1, 0)
        rows = route("one", "random-collection", "bax")
        state(rows, "key02", COLLECTION, 1, 0)
        rows = route("one", "random", "bddax")
        state(rows, "key04", GAMES, 1, 0)

        # One ordinary add; reopening the same game offers Remove, not another
        # addition. The new collection contains exactly one line.
        rows = route("one", "add", "baayddayddb", added=paths["one"][0])
        assert (0, "FINISHED") in state(rows, "key05", ADD, 5, 2)["rows"]
        assert (1, "FINISHED") in state(rows, "key09", ADD, 5, 2)["rows"]
        state(rows, "key10", COLLECTION, 1, 0)

        # Duplicates in source lists show once. Recent is newest first; the
        # collection remains in addition order. Missing rows are not offered.
        rows = route("mixed", "collections", "baaxydbxb")
        assert names(state(rows, "key02", COLLECTION, 3, 0)) == paths["mixed"]
        moved(rows, "key02", "key03", COLLECTION, 3)
        assert (1, GROUP.upper()) in state(rows, "key04", ADD)["rows"]
        assert rows["key06"]["selection"] == rows["key03"]["selection"]
        moved(rows, "key06", "key07", COLLECTION, 3)
        rows = route("mixed", "recent", "bdaxydbxb")
        assert names(state(rows, "key02", RECENT, 3, 0)) == [paths["mixed"][i] for i in (2, 0, 1)]
        moved(rows, "key02", "key03", RECENT, 3)
        assert (1, GROUP.upper()) in state(rows, "key04", ADD)["rows"]
        assert rows["key06"]["selection"] == rows["key03"]["selection"]
        moved(rows, "key06", "key07", RECENT, 3)

        # Maximum 32 collection names, 512 displayed members and four Recent
        # pages. The input list contains 520 members or 60 history lines.
        rows = route("many", "names", "baRRRRLb")
        assert names(state(rows, "key01", COLLECTIONS, 32, 0)) == [GROUP.upper(), *[f"GROUP {i:02d}" for i in range(1, 32)]]
        for key, pos in (("key02", 9), ("key03", 18), ("key04", 27), ("key05", 4), ("key06", 27)):
            state(rows, key, COLLECTIONS, 32, pos)
        rows = route("many", "random-collection", "bax")
        picked = state(rows, "key02", COLLECTION, 512)
        assert 0 <= picked["selection"] < 512
        rows = route("many", "collections", "baaRRxydbxb")
        assert names(state(rows, "key02", COLLECTION, 512, 0)) == paths["many"][:512]
        state(rows, "key03", COLLECTION, 512, 9, 9)
        state(rows, "key04", COLLECTION, 512, 18, 18)
        moved(rows, "key04", "key05", COLLECTION, 512)
        assert (1, GROUP.upper()) in state(rows, "key06", ADD, 36)["rows"]
        assert rows["key08"]["selection"] == rows["key05"]["selection"]
        moved(rows, "key08", "key09", COLLECTION, 512)
        rows = route("many", "add-pages", "baayRRRRb")
        for key, pos in (("key03", 0), ("key04", 9), ("key05", 18), ("key06", 27), ("key07", 0)):
            state(rows, key, ADD, 36, pos)
        rows = route("many", "recent", "bdaRRxydbxb")
        assert names(state(rows, "key02", RECENT, 36, 0)) == list(reversed(paths["many"][-36:]))
        state(rows, "key03", RECENT, 36, 9, 9)
        state(rows, "key04", RECENT, 36, 18, 18)
        moved(rows, "key04", "key05", RECENT, 36)
        assert rows["key08"]["selection"] == rows["key05"]["selection"]
        moved(rows, "key08", "key09", RECENT, 36)
        rows = route("many", "recent-pages", "bdaRRRRb")
        for key, pos in (("key02", 0), ("key03", 9), ("key04", 18), ("key05", 27), ("key06", 0)):
            state(rows, key, RECENT, 36, pos)
        rows = route("many", "random", "bddaxx")
        state(rows, "key04", GAMES, 520)
        moved(rows, "key04", "key05", GAMES, 520)
    print("PASS actual Add to, Collections, Random and Recent screens on six synthetic cards")


if __name__ == "__main__":
    main()
