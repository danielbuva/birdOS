#!/usr/bin/env python3
"""The game guide reader (apps/guide): the download, what belongs to a game, the
buttons and the place. Needs Linux and a compiler."""
import http.server
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[3]
GUIDE = ROOT / "apps/guide"
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "apps/kit"), str(GUIDE)]
import get  # noqa: E402
import index  # noqa: E402
from try_app import KEYS, App  # noqa: E402

CC = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not CC:
    print("SKIP: the guide reader needs Linux and a compiler")
    sys.exit(77)
WORK = pathlib.Path(tempfile.mkdtemp(prefix="bird-guide-"))

PAGES = {
    "Cave Quest": "{{Header Nav|game=Cave Quest}}\nA game about a '''cave'''.<!-- hidden -->\n\n"
                  "== Controls ==\n*{{snes|A}}: [[Cave Quest/Jumping|jump]]\n[[File:Map.png|thumb|a [[map]]]]\n",
    "Template:Cave Quest": "{{#if:x|}}[[Cave Quest/Walkthrough|Walkthrough]] [[/Jumping/]]",
    "Cave Quest/Jumping": "{{Footer Nav|game=Cave Quest}}\nPress jump twice to jump &amp; climb higher up the wall.",
    "Cave Quest/Walkthrough": "==First cave==\nTake the torch at the start of the first cave.\n"
                              "{| class=wikitable\n! Item !! Where\n|-\n| style=\"x\" | Torch || Cave 1\n|}\n",
    "Cave Quest/Secrets": "There is a secret room behind the waterfall, to the left.",
}


def page(title):
    return {"title": title, "revisions": [{"slots": {"main": {"content": PAGES[title]}}}]}


def answer(params):
    if params.get("list") == "categorymembers":
        assert params["cmtitle"] == "Category:Subject:Strategy guides/all books"
        if "cmcontinue" not in params:
            return {"query": {"categorymembers": [{"title": "Cave Quest"}, {"title": "Other/Page"}]},
                    "continue": {"cmcontinue": "x", "continue": "-||"}}
        return {"query": {"categorymembers": [{"title": "Cave"}]}}
    if params.get("list") == "allpages":
        if "apcontinue" not in params:
            return {"query": {"allpages": [{"title": "Cave Quest"}, {"title": "Cave Quest/Jumping"}]},
                    "continue": {"apcontinue": "D", "continue": "-||"}}
        return {"query": {"allpages": [{"title": "Lone page"}, {"title": "Gone/Sub"}]}}
    if "titles" in params:
        return {"query": {"pages": [page(t) for t in params["titles"].split("|") if t in PAGES]}}
    under = [t for t in PAGES if t.startswith(params["gapprefix"])]
    if "gapcontinue" not in params:
        return {"query": {"pages": [page(t) for t in under[:2]]}, "continue": {"gapcontinue": "x", "continue": "g||"}}
    return {"query": {"pages": [page(t) for t in under[2:]]}}


class Api(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        params = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
        body = json.dumps(answer(params)).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class Download(unittest.TestCase):
    def test_wikitext(self):
        text = get.plain(PAGES["Cave Quest"])
        self.assertEqual(text, "A game about a cave.\n\n== Controls ==\n- A: jump")
        table = get.plain(PAGES["Cave Quest/Walkthrough"])
        self.assertIn("== First cave ==", table)
        self.assertIn("  Item | Where\n  Torch | Cave 1", table)

    def test_guide_is_whole_in_the_sidebars_order(self):
        os.environ["BIRD_GUIDE_PAUSE"] = "0"
        self.addCleanup(os.environ.pop, "BIRD_GUIDE_PAUSE")
        said = []
        real = get.ask
        get.ask = lambda params, source: answer(params)
        try:
            text = get.guide("Cave Quest", said.append)
        finally:
            get.ask = real
        self.assertIn("CC BY-SA 4.0", text)
        self.assertIn("https://strategywiki.org/wiki/Cave_Quest\n", text)
        order = [text.index(f"== {name} ==") for name in ("Cave Quest", "Walkthrough", "Jumping", "Secrets")]
        self.assertEqual(order, sorted(order))
        self.assertIn("jump & climb", text)
        self.assertNotIn("{{", text)
        self.assertTrue(said and said[0].startswith("pages "))

    def test_the_shelf_is_listed_whole(self):
        os.environ["BIRD_GUIDE_PAUSE"] = "0"
        self.addCleanup(os.environ.pop, "BIRD_GUIDE_PAUSE")
        real = get.ask
        get.ask = lambda params, source: answer(params)
        try:
            self.assertEqual(get.shelf("wikibooks"), ["Cave", "Cave Quest", "Other"])
        finally:
            get.ask = real

    def test_index_keeps_pages_with_pages_below(self):
        self.assertEqual(index.titles(answer, 0), ["Cave Quest"])


def pdf(pages):
    """A small real PDF, a line of words a page."""
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages)))
    objects = ["<</Type/Catalog/Pages 2 0 R>>", f"<</Type/Pages/Count {len(pages)}/Kids[{kids}]>>",
               "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    for i, words in enumerate(pages):
        text = f"BT /F 24 Tf 40 700 Td ({words}) Tj ET"
        objects.append(f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Resources<</Font<</F 3 0 R>>>>"
                       f"/Contents {5 + 2 * i} 0 R>>")
        objects.append(f"<</Length {len(text)}>>stream\n{text}\nendstream")
    out, at = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, 1):
        at.append(len(out))
        out += f"{number} 0 obj {body} endobj\n".encode()
    table = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{a:010} 00000 n \n" for a in at).encode()
    out += f"trailer <</Size {len(objects) + 1}/Root 1 0 R>>\nstartxref\n{table}\n%%EOF".encode()
    return bytes(out)


def setUpModule():
    phone = WORK / "bird-phone"
    phone.write_text("#!/bin/sh\necho 'ready 127.0.0.1 locked'\nexec cat\n")
    phone.chmod(0o755)
    subprocess.run([CC, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-g", "-O1", "-fsanitize=address,undefined",
                    f'-DBIRD_PHONE="{phone}"', "-DGUIDE_PAGE_TIMEOUT_MS=1250", "-I", str(ROOT / "apps/kit"),
                    "-o", str(WORK / "bird-guide"), str(GUIDE / "guide-main.c"), str(GUIDE / "guide.c"),
                    str(ROOT / "apps/kit/bird-kit.c"), str(ROOT / "apps/kit/qrcodegen.c"), "-lm"], check=True)
    # A shared MuPDF brings its own dependencies. Some hosts provide only
    # the static library, with the rest of the libraries listed separately.
    if pathlib.Path("/usr/include/mupdf/fitz.h").exists():
        parts = "mupdf-third freetype harfbuzz jpeg openjp2 jbig2dec gumbo mujs z m".split()
        command = [CC, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-O1",
                   "-o", str(WORK / "bird-page"), str(GUIDE / "page.c"), "-lmupdf"]
        if subprocess.run(command, stderr=subprocess.DEVNULL).returncode:
            subprocess.run([*command, *(f"-l{p}" for p in parts)], stderr=subprocess.DEVNULL)


def tearDownModule():
    shutil.rmtree(WORK)


class Reader(unittest.TestCase):
    def setUp(self):
        self.card = pathlib.Path(tempfile.mkdtemp(prefix="bird-guide-card-"))
        (self.card / "roms/snes").mkdir(parents=True)
        self.media = self.card / "media"
        (self.media / "READ/Guides").mkdir(parents=True)
        self.game = self.card / "roms/snes/Cave Quest (USA).sfc"
        self.game.touch()
        self.share = self.card / "share"
        self.share.mkdir()
        shutil.copy(GUIDE / "get.py", self.share)
        (self.share / "titles.txt").write_text("Cave Quest\nCave Quest II\nOther\n")
        self.state = self.card / "state/places"
        self.env = {"BIRD_MEDIA": str(self.media), "BIRD_GUIDE_STATE": str(self.state),
                    "BIRD_GUIDE_SHARE": str(self.share), "BIRD_PYTHON": sys.executable,
                    "BIRD_GUIDE_RUN": str(self.card)}

    def tearDown(self):
        shutil.rmtree(self.card)

    def start(self, *words, env=None):
        app = App([str(WORK / "bird-guide"), str(self.game), *words], env={**self.env, **(env or {})})
        time.sleep(0.4)
        return app

    def has(self):
        return subprocess.run([str(WORK / "bird-guide"), str(self.game), "has"],
                              env={**os.environ, **self.env}).returncode == 0

    def places(self):
        lines = self.state.read_text().splitlines()
        return {l.split("\t")[1]: l.split("\t")[2:] for l in lines if l[0] == "P"}

    def long_guide(self, name="cave quest.txt", folder=None):
        path = (folder or self.media / "READ/Guides") / name
        path.write_text("== One ==\n" + "".join(f"line {i} of the way\n" for i in range(100)) +
                        "== Two ==\n" + "".join(f"more {i}\n" for i in range(100)))
        return path

    def test_which_files_are_a_games_guide(self):
        self.assertFalse(self.has())
        (self.media / "READ/Guides/Cave Quest II.txt").touch()
        (self.game.parent / "Cave Quest (USA).png").touch()     # box art, not a guide
        self.assertFalse(self.has())
        self.long_guide("Cave Quest (StrategyWiki).txt")
        self.assertTrue(self.has())
        (self.media / "READ/Guides/Cave Quest (StrategyWiki).txt").unlink()
        (self.game.parent / "Cave Quest (USA).txt").write_text("beside, as ROCKNIX does\n")
        self.assertTrue(self.has())

    def test_menu_finds_one_but_reader_offers_both(self):
        self.long_guide(self.game.with_suffix(".txt").name, self.game.parent)
        other = self.long_guide()
        self.assertTrue(self.has())
        app = self.start()
        app.press("down")
        app.press("a")
        app.press("b")
        self.assertEqual(app.end(), 0)
        self.assertEqual(list(self.places()), [str(other)])

    def test_text_tabs_match_spaces(self):
        path = self.game.with_suffix(".txt")

        def first_screen(data):
            self.state.unlink(missing_ok=True)
            path.write_bytes(data)
            app = self.start()
            pixels = app.pixels()
            app.press("b")
            self.assertEqual(app.end(), 0)
            self.assertTrue(any(pixels))
            self.assertIn(str(path), self.places())
            return pixels

        # One line for every possible tab width, including a multibyte
        # character, an initial tab, adjacent tabs and a final one.
        text = "".join("é" * i + "\tEnd\t\tNext\n" for i in range(8)) + "Last\t"
        raw = b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode() + b"\x01\n\n"
        self.assertEqual(first_screen(raw), first_screen(text.expandtabs(8).encode()))

    def test_a_named_pipe_cannot_block_the_reader(self):
        os.mkfifo(self.game.with_suffix(".txt"))
        app = self.start()
        pixels = app.pixels()
        app.press("a")
        self.assertEqual(app.end(), 0)
        self.assertTrue(any(pixels))
        self.assertFalse(self.places())

    def test_place_is_kept_while_open_and_after(self):
        path = str(self.long_guide())
        app = self.start()
        for _ in range(3):
            app.press("down")
        time.sleep(1.0)                                         # settled, not closed
        at = int(self.places()[path][0])
        self.assertEqual(path and pathlib.Path(path).read_bytes()[at:at + 14], b"line 2 of the ")
        app.press("r2")                                         # the next section
        app.press("b")
        self.assertEqual(app.end(), 0)
        at = int(self.places()[path][0])
        self.assertTrue(pathlib.Path(path).read_bytes()[at:].startswith(b"== Two =="))
        app = self.start()                                      # and it opens there
        app.press("b")
        self.assertEqual(app.end(), 0)
        self.assertEqual(int(self.places()[path][0]), at)

    def test_menu_that_opened_it_does_not_close_it(self):
        self.long_guide()
        app = self.start()
        app.send(1, KEYS["menu"], 0)                            # the chord's Menu, let go
        time.sleep(0.3)
        self.assertIsNone(app.process.poll())
        app.send(1, KEYS["menu"], 1)
        app.press("y")                                          # Menu + Y: back to the game
        self.assertEqual(app.end(), 0)

    def test_release_and_place_timer_leave_the_picture_alone(self):
        self.long_guide()
        app = self.start()
        first = app.pixels()
        app.send(1, KEYS["down"], 1)
        time.sleep(0.1)
        moved = app.pixels()
        # A mark in the test panel disappears if the reader draws again,
        # even if it would have drawn exactly the same picture.
        with app.panel.open("r+b") as panel:
            panel.write(b"mark")
        app.send(1, KEYS["down"], 0)
        time.sleep(0.9)
        quiet = app.pixels()
        app.press("up", settle=0.1)
        back = app.pixels()
        app.press("b")
        self.assertEqual(app.end(), 0)
        self.assertNotEqual(first, moved)
        self.assertEqual(quiet, b"mark" + moved[4:])
        self.assertEqual(back, first)

    def test_download(self):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Api)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        app = self.start(env={"BIRD_GUIDE_API": f"http://127.0.0.1:{server.server_port}/w/api.php",
                              "BIRD_GUIDE_PAUSE": "0", "no_proxy": "127.0.0.1"})
        if os.environ.get("BIRD_GUIDE_SHOTS"):
            app.shot(os.environ["BIRD_GUIDE_SHOTS"] + "/find.png")
        app.press("a")                                          # the first title offered
        got = self.media / "READ/Guides/snes/Cave Quest (USA) (StrategyWiki).txt"
        for _ in range(100):
            if got.exists():
                break
            time.sleep(0.1)
        self.assertIn("secret room", got.read_text())
        time.sleep(0.5)
        if os.environ.get("BIRD_GUIDE_SHOTS"):
            app.shot(os.environ["BIRD_GUIDE_SHOTS"] + "/read.png")
            app.press("x")
            app.shot(os.environ["BIRD_GUIDE_SHOTS"] + "/contents.png")
            app.press("b")
        app.press("b")
        app.end()
        self.assertTrue(self.has())
        self.assertFalse(list(got.parent.glob("*.part")))

    def test_download_from_wikibooks(self):
        """With no list shipped, what is on the shelf is what is offered."""
        (self.share / "titles.txt").unlink()
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Api)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        app = self.start(env={"BIRD_GUIDE_API": f"http://127.0.0.1:{server.server_port}/w/api.php",
                              "BIRD_GUIDE_PAUSE": "0", "no_proxy": "127.0.0.1"})
        time.sleep(1.0)
        if os.environ.get("BIRD_GUIDE_SHOTS"):
            app.shot(os.environ["BIRD_GUIDE_SHOTS"] + "/wikibooks.png")
        app.press("a")
        got = self.media / "READ/Guides/snes/Cave Quest (USA) (Wikibooks).txt"
        for _ in range(100):
            if got.exists():
                break
            time.sleep(0.1)
        text = got.read_text()
        self.assertIn("From Wikibooks", text)
        self.assertIn("https://en.wikibooks.org/wiki/Cave_Quest\n", text)
        time.sleep(0.5)
        app.press("b")
        app.end()

    def with_drawer(self, *steps):
        """A page drawer that can send a reply in pieces or stop in the middle."""
        self.game.with_suffix(".pdf").touch()
        drawer = self.share / "bird-page"
        drawer.write_text(f"""#!{sys.executable}
import sys, time
for command, pieces in {steps!r}:
    assert sys.stdin.readline().rstrip() == command
    for piece in pieces:
        if isinstance(piece, bytes):
            sys.stdout.buffer.write(piece)
            sys.stdout.buffer.flush()
        else:
            time.sleep(piece)
""")
        drawer.chmod(0o755)
        return self.start(env={"BIRD_PAGE": str(drawer)})

    def test_pages_and_contents_without_mupdf(self):
        one, two = b"\x23\x56\x87\0" * 64, b"\x11\x34\x77\0" * 64
        app = self.with_drawer(("count", [b"cou", 0.03, b"nt 2\n"]),
                               ("show 0 720", [b"page 64 1\n" + one[:31], 0.03, one[31:]]),
                               ("outline", [b"entry 0 One\nentry 1 Two\nend\n"]),
                               ("show 1 720", [b"page 64 1\n" + two]))
        # A single row, centered in the 720 by 456 reading area.
        start = (227 * 720 + 328) * 4
        before = app.pixels()[start:start + len(one)]
        app.press("x")
        app.press("down")
        app.press("a", settle=0.2)
        after = app.pixels()[start:start + len(two)]
        with app.panel.open("r+b") as panel:
            panel.write(b"mark")
        time.sleep(0.8)
        quiet = app.pixels()[:4]
        app.press("b")
        self.assertEqual(app.end(), 0)
        self.assertEqual((before, after), (one, two))
        self.assertEqual(quiet, b"mark")
        self.assertEqual(self.places()[str(self.game.with_suffix(".pdf"))], ["100000", "0"])

    def test_a_stalled_drawer_shows_the_same_errors_as_a_broken_file_or_page(self):
        def error(*steps):
            app = self.with_drawer(*steps)
            for _ in range(50):
                if any(app.pixels()[:4096]):
                    break
                time.sleep(0.05)
            time.sleep(0.05)
            pixels = app.pixels()
            app.press("a")
            self.assertEqual(app.end(), 0)
            self.assertTrue(any(pixels))
            return pixels

        count = ("count", [b"count 1\n"])
        file_error = error(("count", []))
        self.assertEqual(file_error, error(("count", [b"count 1?\n"])))
        self.assertEqual(file_error, error(("count", [b"count ", 5, b"1\n"])))
        page_error = error(count, ("show 0 720", [b"page 0 3\n"]))
        self.assertNotEqual(file_error, page_error)
        short = b"page 2 3\n" + bytes(6)
        self.assertEqual(page_error, error(count, ("show 0 720", [short])))
        self.assertEqual(page_error, error(count, ("show 0 720", [short, 5, bytes(18)])))

    def test_buttons_are_kept_while_the_drawer_works(self):
        page = b"page 1 1\n" + bytes(4)
        app = self.with_drawer(("count", [b"count 3\n"]), ("show 0 720", [page]),
                               ("show 1 720", [0.3, page]), ("show 2 720", [0.3, page]))
        # Both the next page and B arrive while the first turn is busy.
        app.press("r2")
        app.press("r2")
        app.press("b")
        self.assertEqual(app.end(), 0)
        self.assertEqual(self.places()[str(self.game.with_suffix(".pdf"))], ["200000", "0"])

    def test_a_page_search_hit_miss_and_bad_reply(self):
        app = self.with_drawer(("count", [b"count 2\n"]),
                               ("show 0 720", [b"page 1 1\n" + bytes(4)]),
                               ("find 1 1", [b"at 1 0\n"]),
                               ("show 1 720", [b"page 1 1\n\xab\xcd\xef\0"]),
                               ("find 0 1", [b"none\n"]),
                               ("find 0 1", [b"at 0 0?\n"]))
        for key in ("y", "a", "start"):     # type 1
            app.press(key, settle=0.1)
        hit = app.pixels()
        app.send(1, KEYS["select"], 1)
        time.sleep(0.1)
        miss = app.pixels()
        app.send(1, KEYS["select"], 0)
        time.sleep(0.1)
        cleared = app.pixels()
        app.press("select", settle=0.1)
        error = app.pixels()
        app.press("a")
        self.assertEqual(app.end(), 0)
        self.assertEqual(self.places()[str(self.game.with_suffix(".pdf"))], ["100000", "0"])
        self.assertIn(b"\xab\xcd\xef\0", hit)
        self.assertEqual(hit, cleared)
        footer = 456 * 720 * 4
        self.assertEqual(hit[:footer], miss[:footer])
        self.assertNotEqual(hit[footer:], miss[footer:])
        self.assertNotEqual(hit[:footer], error[:footer])

    def test_an_incomplete_outline_shows_an_error(self):
        app = self.with_drawer(("count", [b"count 1\n"]), ("show 0 720", [b"page 1 1\n" + bytes(4)]),
                               ("outline", [b"entry 0 One\n", 5, b"end\n"]))
        page = app.pixels()
        app.press("x")
        for _ in range(50):
            if app.pixels() != page:
                break
            time.sleep(0.05)
        error = app.pixels()
        app.press("a")
        self.assertEqual(app.end(), 0)
        self.assertNotEqual(page, error)

    def test_a_pdf_guide(self):
        if not (WORK / "bird-page").exists():
            self.skipTest("MuPDF isn't installed")
        path = self.media / "READ/Guides/Cave Quest.pdf"
        path.write_bytes(pdf(["The first cave", "A secret behind the waterfall", "The end"]))
        app = self.start(env={"BIRD_PAGE": str(WORK / "bird-page")})
        app.press("r2", settle=0.5)
        app.press("r1", settle=0.5)                             # nearer
        if os.environ.get("BIRD_GUIDE_SHOTS"):
            app.shot(os.environ["BIRD_GUIDE_SHOTS"] + "/pdf.png")
        app.press("b")
        self.assertEqual(app.end(), 0)
        at, zoom = self.places()[str(path)]
        self.assertEqual((int(at) // 100000, zoom), (1, "1"))

    def test_search_in_a_pdf(self):
        if not (WORK / "bird-page").exists():
            self.skipTest("MuPDF isn't installed")
        path = WORK / "search.pdf"
        path.write_bytes(pdf(["The first cave", "A secret behind the waterfall", "The end"]))
        said = subprocess.run([str(WORK / "bird-page"), str(path)], input=b"count\nfind 0 waterfall\nfind 0 dragon\n",
                              check=True, stdout=subprocess.PIPE).stdout.decode().splitlines()
        self.assertEqual(said[0], "count 3")
        self.assertTrue(said[1].startswith("at 1 "))
        self.assertEqual(said[2], "none")


if __name__ == "__main__":
    unittest.main()
