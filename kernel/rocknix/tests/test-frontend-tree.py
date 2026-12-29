#!/usr/bin/env python3
"""The menu's tree for a frontend that isn't ours (launcher/bird-menu-tree.h).

tools/frontend/plain.c includes the header on its own and prints its pages. They must be the ones
of launcher/menu.tsv, with what the card changes."""
import importlib.util
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("menu", ROOT / "generate-launcher-menu.py")
menu = importlib.util.module_from_spec(spec)
sys.modules["menu"] = menu
spec.loader.exec_module(menu)
STATE, ALL = "storage/bird-data/Bird/state/home-tiles", (1 << len(menu.LISTS)) - 1


class Tree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.program = pathlib.Path(cls.tmp.name) / "plain"
        source = ROOT / "tools/frontend/plain.c"
        if sys.platform != "linux":
            print("SKIP: plain.c needs Linux headers")
            sys.exit(77)
        for early in ([], ["-DEARLY"]):
            subprocess.run([shutil.which("clang") or "cc", "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                            "-fsanitize=address,undefined", *early, "-o", cls.program, source], check=True)
        cls.home, settings, _ = menu.parse(menu.SOURCE.read_text())
        menu.live(cls.home, settings)
        cls.roots = {node.id: node for node in cls.home.children}

    def rows(self, files=(), lists=ALL):
        with tempfile.TemporaryDirectory(dir=self.tmp.name) as card:
            for name, text in dict(files).items():
                path = pathlib.Path(card, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                if text is None:
                    path.mkdir()
                else:
                    path.write_text(text)
            return subprocess.run([self.program, "--rows", card, hex(lists)], check=True, text=True,
                                  stdout=subprocess.PIPE).stdout.splitlines()

    def expected(self, tiles, leave_out=(), apps=(), own=()):
        """The same rules, written a second time from docs/MENU.md."""
        # The plain menu has no clock, so it has no row for one.
        # Nor a runner that lists a job, so no Downloads. Nor a second theme: only
        # a look with several (LOOK_THEMES) has the Theme row.
        leave_out = (*leave_out, "manage.appearance.topbar.clock", "manage.applications.downloads",
                     "manage.appearance.colors")
        spares = [node for node in self.home.children if node.id not in tiles]
        out = []

        def below(node):
            rows = [(child, below(child)) for child in node.children
                    if child.id not in leave_out and not child.part.startswith("app:")
                    and (child.part in own or not child.part.startswith("own:"))]
            rows = [(c, r) for c, r in rows if r or c.kind != "page"]
            rows += [(label, []) for place, label in apps if place == node.id]
            for spare in spares:
                holder = "play" if spare.id in ("favorites", "collections") else "manage"
                if node.id == holder and (spare.kind != "page" or below(spare)):
                    rows.append((spare, below(spare)))
            return rows

        def write(rows, depth):
            for node, children in rows:
                label = node if isinstance(node, str) else node.label
                quiet = not depth and node.kind == "page" and not children
                out.append("  " * depth + label + (" (quiet)" if quiet else ""))
                write(children, depth + 1)
        # Home leaves Create and Tools out while they hold nothing.
        write([(self.roots[tile], below(self.roots[tile])) for tile in tiles
               if tile not in ("create", "tools") or below(self.roots[tile])], 0)
        return out

    usual = "play listen read watch create tools recent manage quit".split()

    def test_the_file(self):
        self.assertEqual(self.rows(), self.expected(self.usual))

    def test_added_by_the_owner(self):
        """A row for a folder a person adds to the card is there with the folder only."""
        own = self.expected(self.usual, own=("own:DraStic",))
        self.assertNotEqual(own, self.expected(self.usual))
        self.assertEqual(self.rows({"storage/bird-data/DraStic/drastic": ""}), own)

    def test_tiles(self):
        tiles = "quit manage favorites play listen read watch tools recent".split()
        self.assertEqual(self.rows({STATE: " ".join(tiles) + "\n"}), self.expected(tiles))
        # Tools has no app yet, so without a tile it is nowhere. Recent is the last row of Manage.
        for tile in ("tools", "recent"):
            tiles = [t if t != tile else "favorites" for t in self.usual]
            rows = self.rows({STATE: " ".join(tiles) + "\n"})
            self.assertEqual(rows, self.expected(tiles))
            self.assertEqual("  RECENT" in rows, tile == "recent")
        for bad in ("play", "play play read watch create tools recent manage quit",
                    "play listen read watch create tools recent favorites quit"):
            self.assertEqual(self.rows({STATE: bad + "\n"}), self.expected(self.usual))

    def test_rows_left_out(self):
        choices = "bird-choices 1\nds\n-menu-manage-system-report\n-wifi   \n-menu-quit-sleep\n-menu-play\n"
        self.assertEqual(self.rows({"storage/bird-data/Bird/choices.txt": choices}), self.expected(
            self.usual, ("manage.system.report", "manage.network.wifi", "quit.sleep",
                                                     "play.together")))

    def test_apps(self):
        rows = "bird-apps 1\nrow\tclock\ttools\tCLOCK\nrow\tkerf\tcreate.music\tKERF\n"
        place = "storage/bird-data/Bird/apps/installed.tsv"
        apps = [("tools", "CLOCK"), ("create.music", "KERF")]
        self.assertEqual(self.rows({place: rows + "end\t2\n"}), self.expected(self.usual, apps=apps))
        self.assertEqual(self.rows({place: rows}), self.expected(self.usual))
        # The count of what did not fit is not a row.
        self.assertEqual(self.rows({place: rows + "left\t3\nend\t3\n"}), self.expected(self.usual, apps=apps))

    def test_locked(self):
        lock = "storage/bird-data/Bird/state/lock"
        rows = self.rows({lock: "kids"})
        self.assertEqual([r for r in rows if r[0] != " "], ["FAVORITES", "QUIT"])
        for word in ("kiosk", "anything else", "", None):
            rows = self.rows({lock: word})
            self.assertEqual([r for r in rows if r[0] != " "],
                             ["PLAY", "LISTEN", "READ", "WATCH", "RECENT", "QUIT"])
            self.assertNotIn("    PORTMASTER", rows)

    def test_an_empty_card(self):
        rows = self.rows(lists=0)
        self.assertNotIn("  SYSTEMS", rows)
        self.assertIn("  PORTMASTER", rows)  # under Tools
        self.assertNotIn("  PORTS", rows)
        self.assertEqual([r for r in rows if r[0] != " "][-2:], ["SETTINGS", "QUIT"])


if __name__ == "__main__":
    unittest.main()
