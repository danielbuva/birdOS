#!/usr/bin/env python3
"""Use the published site in an offline browser: site/publish.py writes it, and only its files are served."""
import gzip
import hashlib
import importlib.util
import json
import os
import random
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import urlsplit

try:
    from playwright.sync_api import Error as PlaywrightError, expect, sync_playwright
except ImportError:
    if __name__ == "__main__":
        print("SKIP: install Python Playwright and Chromium for the offline page check")
        sys.exit(77)
    raise unittest.SkipTest("Python Playwright unavailable")

ROOT = Path(__file__).resolve().parent.parent
BASE = "http://localhost/"
USUAL = "play listen read watch create tools recent manage quit"


def every_emulator_a_part(catalog):
    """The catalogue of the "parts" layout (alpha-parts.py LAYOUT). The committed one is of the layout that ships."""
    spec = importlib.util.spec_from_file_location("build_catalog", ROOT / "configurator/build-catalog.py")
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    alpha = runpy.run_path(str(ROOT / "tools/system/alpha-parts.py"))
    built, choices = alpha["lay_out"](alpha["EVERY"], "parts"), builder.choices
    builder.choices = lambda hand, by_id, shared: choices(hand, by_id, shared, built)
    catalog["offer"] = builder.offer(builder.build_model())
    catalog["menu"] = builder.menu(catalog["offer"])
    return catalog


class Chooser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.site = Path(folder.name) / "site"
        subprocess.run([sys.executable, "-B", ROOT / "site/publish.py", cls.site], check=True)
        engine = sync_playwright().start()
        cls.addClassCleanup(engine.stop)
        name = os.environ.get("PLAYWRIGHT_BROWSER", "chromium")
        if name not in ("chromium", "firefox", "webkit"):
            raise ValueError(f"unsupported Playwright browser: {name}")
        exe = os.environ.get(f"PLAYWRIGHT_{name.upper()}_EXECUTABLE_PATH")
        if name == "chromium" and not exe:
            exe = shutil.which("chromium-headless-shell")
        try:
            cls.browser = getattr(engine, name).launch(headless=True, executable_path=exe,
                                                       timeout=15000)
        except PlaywrightError as error:
            if not exe and "Executable doesn't exist" in str(error):
                raise unittest.SkipTest(f"{name} is not installed") from error
            raise
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.errors, self.files, self.requests, self.missing, self.downloads = [], {}, [], [], []
        self.catalog = json.loads((self.site / "catalog.json").read_text())
        self.offer = self.catalog["offer"]
        self.visit()

    def visit(self, **context):
        """A browser that was never here before."""
        options = dict(viewport={"width": 390, "height": 844}, service_workers="block") | context
        self.context = self.browser.new_context(**options)
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.page.set_default_timeout(5000)
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("download", lambda d: self.downloads.append(d))
        self.context.route("**/*", self.route)

    def tearDown(self):
        self.assertEqual(self.errors, [])
        self.assertEqual(self.missing, [])

    def route(self, route):
        # WebKit routes the page's own blob: pictures. They are no request.
        if route.request.url.startswith("blob:" + BASE):
            return route.continue_()
        u = urlsplit(route.request.url)
        path = u.path.lstrip("/") or "index.html"
        if u.hostname != "localhost":
            self.missing.append(route.request.url)
            return route.abort()
        self.requests.append(path)
        if path == "catalog.json":
            return route.fulfill(json=self.catalog)
        if path in self.files:
            data = self.files[path]
            return route.abort("failed") if data is None else route.fulfill(body=data, content_type="application/octet-stream")
        if (self.site / path).is_file():
            return route.fulfill(path=self.site / path)
        self.missing.append(path)
        return route.fulfill(status=404)

    def open(self, fragment=""):
        self.page.goto("about:blank")
        self.page.goto(BASE + fragment)
        self.ready()

    def ready(self):
        self.page.locator("body.ready").wait_for()
        self.fits()

    def fits(self):
        self.assertFalse(self.page.evaluate("document.documentElement.scrollWidth > innerWidth"), self.page.url)

    def go(self, name):
        self.page.evaluate("name => { location.hash = name }", name)
        self.page.locator(f'.screen.on[data-screen="{name}"]').wait_for()

    def on(self):
        return self.page.locator(".screen.on").get_attribute("data-screen")

    def key(self, name):
        return self.page.locator(f'[data-k="{name}"]')

    def part(self, name):
        return self.key("part-" + name)

    def unfold(self):
        self.page.evaluate("document.querySelectorAll('.screen.on details').forEach(d => { d.open = true })")

    def picked(self):
        self.go("parts")
        return [i for i in self.page.locator("#part-list input:checked").evaluate_all("e => e.map(i => i.dataset.k.slice(5))")
                if i not in self.switches()]

    def switches(self):
        """The emulators that are on every card and can only be switched off (LAYOUT in alpha-parts.py)."""
        return [c["id"] for c in self.offer["switches"]]

    def pick(self, wanted):
        self.go("parts")
        self.unfold()
        for box in self.page.locator("#part-list input").evaluate_all("e => e.map(i => i.dataset.k.slice(5))"):
            if box not in self.switches():
                self.part(box).set_checked(False)
        for name in wanted:
            self.part(name).set_checked(True)

    def make(self):
        """Presses the button and returns the card file."""
        self.go("card")
        self.key("card-a").click()
        expect(self.page.locator("#card-title")).to_have_text("It's ready")
        with self.page.expect_download() as event:
            self.key("card-save").click()
        self.assertEqual(event.value.suggested_filename, f"birdOS-{self.offer['version']}.img.gz")
        return event.value.path().read_bytes()

    # ---------- What is public now ----------

    def test_nothing_downloads_before_the_release(self):
        self.assertIsNone(self.offer["download"], "dani decides when the download goes up")
        raw = (self.site / "index.html").read_text()
        self.assertIn("nothing downloads yet", raw)  # also without JavaScript
        screens = self.page_names()
        for width in (390, 1280):
            self.visit(viewport={"width": width, "height": 900})
            self.open("#p=full&to=me")
            for name in screens:
                with self.subTest(name, width=width):
                    self.go(name)
                    self.unfold()
                    heading = self.page.locator(".screen.on h1")
                    expect(heading.first).to_be_visible()
                    self.assertTrue(heading.first.inner_text().strip())
                    self.fits()
                    self.assertEqual(self.page.locator("[data-out]:visible, a[download]").count(), 0)
                    self.assertEqual(self.page.get_by_role("button", name="Make my card").count(), 0)
            self.go("build")
            expect(self.page.locator("#bar-size")).to_have_text("You can't make the card yet")
            self.go("card")
            expect(self.page.locator("#card-title")).to_have_text("No card to make yet")
            self.assertEqual(self.page.locator("#card-acts").locator("a, button").all_inner_texts(),
                             ["Share my build", "Tell me on Discord when it's out"])
        self.assertEqual(self.downloads, [])
        self.assertFalse([r for r in self.requests if r.startswith(("card/", "update/", "packs/"))])

    def page_names(self):
        self.open()
        return self.page.locator("[data-screen]").evaluate_all("e => e.map(s => s.dataset.screen)")

    def test_every_link_on_the_page_leads_somewhere(self):
        names = self.page_names()
        self.open("#p=full")
        links = set()
        for name in names:
            self.go(name)
            links |= set(self.page.locator('a[href^="#"]').evaluate_all("e => e.map(a => a.getAttribute('href').slice(1))"))
        self.assertGreater(len(links), 20)
        for link in sorted(links - {"content"}):
            with self.subTest(link):
                self.go("news")
                self.page.evaluate("name => { location.hash = name }", link)
                if link == "home" or link == "good-to-know":
                    self.assertEqual(self.on(), "home")
                elif link in ("roadmap", "making", "news"):
                    self.assertEqual(self.on(), "news")
                else:
                    self.assertNotIn(self.on(), ("news", "home"))

    def test_addresses_of_the_page_before_this_one(self):
        """They are in posts, in issues and in people's bookmarks."""
        for old, now in dict(top="home", get="start", make="start", summary="start", themes="looks", install="install", help="help",
                             converter="move", folders="systems", add="start", source="start", nonsense="home",
                             **{"q-" + q: "q-" + q for q in "change drive games looks memory start update write".split()},
                             **{"q-move": "move", "q-gone": "help", "source=packs&languages=all&options=": "start"}).items():
            with self.subTest(old):
                self.visit()
                self.open("#" + old)
                self.assertEqual(self.on(), now)

    def test_old_links_name_systems_inside_a_part(self):
        for fragment, chosen, gone in [
                ("#p=minimal&add=sys-mame,music", ["arcade"], 0), ("#p=ultra-minimal&add=wifi,hdmi,music,sys-mame", ["arcade"], 2),
                ("#p=minimal&add=nonsense", [], 1), ("#p=standard&del=wifi", ["books", "arcade", "psp", "nds", "portmaster"], 0),
                ("#p=full&del=sys-mame,sys-gb,psp", ["books", "arcade", "nds", "portmaster", "port-compat", "scummvm", "scummvm-cjk", "scummvm-ultima"], 0),
                ("#p=standard&del=sys-cps1,sys-cps2,sys-cps3,sys-fbneo,sys-hbmame,sys-mame,sys-neogeo", ["books", "psp", "nds", "portmaster"], 0)]:
            with self.subTest(fragment):
                self.visit()
                self.open(fragment)
                self.assertEqual(self.on(), "build")
                if gone:
                    expect(self.page.locator("#guest")).to_contain_text("One choice in it isn't available" if gone == 1 else f"{gone} choices in it aren't available")
                self.assertCountEqual(self.picked(), chosen)
        for bad in ("#p=nonsense", "#p=full&tiles=play,listen"):
            self.visit()
            self.open(bad)
            self.assertEqual(self.on(), "start")
            expect(self.page.locator("#toast")).to_contain_text("could not be read")

    def test_only_what_is_ready_is_offered(self):
        self.open()
        self.assertEqual(self.page.locator(".screen.on [data-preset]").evaluate_all("e => e.map(i => i.dataset.preset)"),
                         ["ultra-minimal", "standard", "full", "custom"])
        self.go("start")
        self.page.locator('.screen.on [data-preset="standard"]').click()
        expect(self.page.locator("#build-title")).to_have_text("Your Standard build")
        # ScummVM is added by whoever wants it (dani): no preset most people take has it.
        self.assertEqual(self.picked(), ["books", "arcade", "psp", "nds", "portmaster"])
        self.assertEqual(self.page.locator("#part-list input").evaluate_all("e => e.map(i => i.dataset.k.slice(5))"),
                         [c["id"] for c in self.offer["choices"] if c["id"] not in self.offer["hidden"]] + self.switches())
        self.go("fine-tune")
        self.unfold()
        rows = self.page.locator("#rows input").evaluate_all("e => e.map(i => i.dataset.k.slice(3))")
        self.assertEqual(rows, [r["id"] for r in self.catalog["menu"]["rows"]])

    def test_a_look_that_is_off_is_nowhere(self):
        off = [i for i, look in self.offer["looks"].items() if look.get("off")]
        self.assertTrue(off)
        self.open()
        self.go("looks")
        self.page.locator("#look-all").click()
        shown = self.page.locator("#look-out [data-look]").evaluate_all("e => e.map(b => b.dataset.look)")
        self.assertCountEqual(shown, [""] + [i for i in self.offer["looks"] if i not in off])
        for name in off:
            self.page.locator("#look-find").fill(name)
            expect(self.page.locator("#look-count")).to_contain_text("No look like that")
            self.open(f"#p=standard&apps={name}&look={name}")
            expect(self.page.locator("#build-title")).to_have_text("A Standard build")
            self.open("#look-" + name)
            expect(self.page.locator("#look-info h2")).to_have_text("birdOS")
        self.assertFalse([r for r in self.requests for name in off if name in r])
        # Whoever drew the art of a look is named with it.
        drawn = {i: look["art"] for i, look in self.offer["looks"].items() if look.get("art") and i not in off}
        self.assertTrue(drawn)
        for name, art in drawn.items():
            self.visit()
            self.open("#look-" + name)
            expect(self.page.locator("#look-info .credit")).to_have_text("Art: " + art)

    def test_start_page_numbers_and_cards(self):
        for width in (390, 1280):
            self.visit(viewport={"width": width, "height": 900})
            self.open()
            quick = self.page.locator(".quick")
            self.assertEqual(quick.locator("dt").all_inner_texts(), ["About 1 second", "About 0.1 seconds"])
            stage = self.page.locator('[data-screen="home"] .stage').bounding_box()
            self.assertGreaterEqual(quick.bounding_box()["y"], stage["y"] + stage["height"] - 1)
            self.assertLess(quick.bounding_box()["y"], stage["y"] + stage["height"] + 100)
            for card in self.page.locator(".screen.on .preset").all():
                expect(card.locator(".sz")).to_be_visible()
                self.assertRegex(card.locator(".sz").inner_text(), r"^(about|from) \d+ MB$")
            best = self.page.locator(".screen.on .preset", has_text="Recommended")
            expect(best).to_have_count(1)
            expect(best).to_contain_text("No untried extras")
            # It is true: nothing in it waits for a first player.
            preset = next(p for p in self.catalog["presets"] if p["id"] == best.get_attribute("data-preset"))
            extras = {c["id"]: c["covers"] for c in self.offer["choices"]}
            self.assertFalse([i for i, covers in extras.items() if i not in self.offer["tried"] and set(covers) & set(preset["options"])])

    def test_find_a_system(self):
        self.open("#systems")
        find, count = self.page.locator("#sys-find"), self.page.locator("#sys-count")
        for typed, name in (("n64", "Nintendo 64"), ("megadrive", "Mega Drive"), ("genesis", "Mega Drive"), ("neo-geo", "Neo Geo"), ("Mega CD", "Sega CD"),
                            ("sms", "Master System"), ("gg", "Game Gear"), ("ngp", "Neo Geo Pocket"), ("pce", "PC Engine"), ("ps1", "PlayStation"),
                            ("pico8", "PICO-8"), ("pokemon", "Pok\u00e9mon Mini"), ("nes", "NES / Famicom"), ("gba", "Game Boy Advance")):
            find.fill(typed)
            self.assertIn(name, self.page.locator("#sys-list summary").all_inner_texts(), typed)
        for typed, name in (("ps2", "PlayStation 2"), ("PlayStation 2", "PlayStation 2"), ("game cube", "GameCube"), ("wii", "Wii"), ("3ds", "Nintendo 3DS")):
            find.fill(typed)
            expect(count).to_contain_text(name + " is not supported")
            expect(self.page.locator("#sys-list summary")).to_have_count(0)
        find.fill("zzz")
        expect(count).to_contain_text("Nothing here is called \u201czzz\u201d. A system that isn't on this page is not supported.")

    # ---------- The build and its look ----------

    def try_on(self, name):
        self.go("looks")
        if not self.page.locator(f'[data-look="{name}"]').count():
            self.page.locator("#look-all").click()
        self.page.locator(f'[data-look="{name}"]').click()
        expect(self.page.locator(f'[data-look="{name}"]')).to_have_attribute("aria-pressed", "true")

    def test_a_tried_look_is_in_the_build_from_every_entrance(self):
        def psp_of_the_systems():
            self.go("features")
            self.page.locator('.screen.on a[href="#systems"]').click()
            self.page.locator("#sys-find").fill("psp")
            self.page.locator('#sys-list a[href="#parts"]').first.click()
            self.part("psp").check()
            self.page.locator("#bar-go").click()

        def an_app():
            self.go("apps")
            self.key("app-clock").check()
            self.page.locator("#bar-go").click()

        def the_home_screen():
            self.go("fine-tune")
            self.key("mv1play").click()
            self.page.locator("#bar-what").click()

        def nothing_else():
            self.go("parts")
            self.page.locator("#bar-go").click()

        def ready_made(where, name):
            def run():
                self.go(where)
                self.page.locator(f'.screen.on [data-preset="{name}"]').click()
            return run

        def custom():
            self.go("start")
            self.page.locator('.screen.on [data-preset="custom"]').click()
            self.go("build")

        for how in (psp_of_the_systems, an_app, the_home_screen, nothing_else, ready_made("home", "full"), ready_made("start", "standard"), custom):
            for reload in (False, True):
                with self.subTest(getattr(how, "__qualname__", how), reload=reload):
                    self.visit()
                    self.open()
                    self.try_on("courser")
                    if reload:
                        self.page.reload()
                        self.ready()
                        expect(self.page.locator('[data-look="courser"]')).to_have_attribute("aria-pressed", "true")
                    how()
                    self.page.locator('.screen.on[data-screen="build"]').wait_for()
                    expect(self.page.locator('#build-rows a[href="#looks"] .row-is')).to_have_text("Courser")
                    self.assertIn("&look=courser", self.page.url)

    def test_a_look_in_place_of_another_can_be_undone(self):
        for started in (False, True):
            with self.subTest(started=started):
                self.visit()
                self.open("#p=standard&to=me" if started else "")
                self.try_on("courser")
                self.try_on("gannet")
                toast = self.page.locator("#toast")
                expect(toast).to_contain_text("Gannet took the place of Courser.")
                toast.get_by_role("button", name="Undo").click()
                expect(self.page.locator('[data-look="courser"]')).to_have_attribute("aria-pressed", "true")
                self.page.reload()
                self.ready()
                expect(self.page.locator('[data-look="courser"]')).to_have_attribute("aria-pressed", "true")
                self.assertEqual(bool(self.page.evaluate("localStorage.getItem('birdos-choices')")), started)
        # A link to one look shows it, and leaves the chosen one alone.
        self.open("#look-condor")
        expect(self.page.locator("#look-info h2")).to_have_text("Condor")
        self.go("build")
        expect(self.page.locator("#build-title")).to_have_text("Your Standard build with Courser")

    def test_a_ready_made_build_takes_the_place_with_undo(self):
        self.open("#p=standard&del=psp&to=me")
        self.page.locator("#over").evaluate("e => { e.open = true }")
        self.page.locator("#switch").get_by_role("button", name="Minimal").click()
        expect(self.page.locator("#linked")).to_contain_text("Minimal took the place of your Custom build.")
        self.page.locator("#linked").get_by_role("button", name="Undo").click()
        self.assertEqual(self.picked(), ["books", "arcade", "nds", "portmaster"])

    def test_somebody_elses_build_leaves_mine_alone(self):
        mine = lambda: self.page.evaluate("localStorage.getItem('birdos-choices')")
        self.open("#p=ultra-minimal&add=psp&to=me")
        own = mine()
        self.assertIn("add=psp", own)
        self.page.evaluate("location.hash = '#p=standard'")
        expect(self.page.locator("#guest")).to_be_visible()
        self.page.reload()
        self.ready()
        expect(self.page.locator("#build-title")).to_have_text("A Standard build")
        self.assertEqual(mine(), own)
        self.page.get_by_role("button", name="Go back to my own build").click()
        self.assertEqual(self.picked(), ["psp"])
        expect(self.page.locator("#linked")).to_be_hidden()
        # Made mine, or just changed: either way the first one can come back.
        for change in ("Make it mine", "look"):
            with self.subTest(change):
                self.page.evaluate("location.hash = '#p=standard'")
                expect(self.page.locator("#guest")).to_be_visible()
                if change == "look":
                    self.try_on("courser")
                    self.go("build")
                else:
                    self.page.get_by_role("button", name=change).click()
                expect(self.page.locator("#linked")).to_contain_text("in place of the one you had")
                self.page.locator("#linked").get_by_role("button", name="Undo").click()
                self.assertEqual(mine(), own)

    def test_a_tried_look_and_somebody_elses_build(self):
        for link, title, back in (("#p=standard", "Your Standard build with Courser", "Your Standard build"),
                                  ("#p=standard&apps=gannet&look=gannet", "Your Standard build with Gannet", "Your Standard build with Courser")):
            with self.subTest(link):
                self.visit()
                self.open()
                self.try_on("courser")
                self.page.evaluate("link => { location.hash = link }", link)
                self.page.get_by_role("button", name="Make it mine").click()
                expect(self.page.locator("#build-title")).to_have_text(title)
                self.page.locator("#toast").get_by_role("button", name="Undo").click()
                expect(self.page.locator("#build-title")).to_have_text(back)

    # ---------- A made-up release ----------

    def card(self, varied=False):
        """A made-up build: base, a cluster the page edits, and one part per choice."""
        parts, packs, at = [], {}, 0

        def add(body, plain=False, pack=None):
            nonlocal at
            data = body if plain else gzip.compress(body, mtime=0)
            row = dict(file=f"{len(parts):03}" + (".bin" if plain else ".gz"), bytes=len(data),
                       sha256=hashlib.sha256(data).hexdigest(), raw=len(body))
            if plain:
                row["at"] = at
            if pack:
                row["pack"] = pack
            parts.append(row)
            self.files["card/" + row["file"]] = data
            at += len(body)
        # Two rows can be one part (the players), and some parts have no row.
        ids = list(dict.fromkeys([*(c["part"] for c in self.offer["choices"]), *self.offer["shared"]]))
        wide = (len(ids) + 7) // 8
        # Edited cluster: a bitmap bit per part, one directory entry per part, 1000 bytes for the choices, 128 for the tiles.
        add(b"base" * 1000)
        # The matrix needs distinguishable download sizes even after KB
        # rounding. Keep the small original fixture for the PSP/retry check.
        bodies = {pack: (hashlib.shake_256(pack.encode()).digest(min(4096, 40000 // len(ids)) * (n+1))
                         if varied else (pack.encode() * 3000)[:3000])
                  for n, pack in enumerate(ids)}
        for n, pack in enumerate(ids):
            packs[pack] = dict(bytes=len(bodies[pack]), entries=[4000 + wide + n], bits=[4000, n, 1])
        add(b"\xff" * wide + b"\x85" * len(ids) + b" " * 999 + b"\n" + b" " * 127 + b"\n", plain=True)
        for pack in ids:
            add(bodies[pack], pack=pack)
        plan = dict(schema=1, name="v0.1.0-alpha.1-i0000000", raw=at, choices=[4000 + wide + len(ids), 1000],
                    tiles=[5000 + wide + len(ids), 128], parts=parts, packs=packs)
        data = json.dumps(plan).encode()
        self.files["card/card.json"] = data
        self.offer.update(download=dict(release=plan["name"], sha256=hashlib.sha256(data).hexdigest()))
        return ids

    def republish(self, plan):
        data = json.dumps(plan).encode()
        self.files["card/card.json"] = data
        self.offer["download"]["sha256"] = hashlib.sha256(data).hexdigest()

    def plan(self):
        return json.loads(self.files["card/card.json"])

    def assert_card(self, ids, plan, wanted, hidden=(), tiles=USUAL):
        """Makes the card and compares every byte that a choice writes or leaves alone."""
        parts = [p for p in plan["parts"] if not p.get("pack") or p["pack"] in wanted]
        self.go("card")
        size = sum(p["bytes"] for p in parts)
        self.assertLess(size, 1_000_000)
        expect(self.page.locator("#card-lead")).to_contain_text(f", {max(1, (size + 500) // 1000)} KB.")
        self.requests.clear()
        raw = gzip.decompress(self.make())
        self.assertEqual(len(raw), plan["raw"])
        self.assertEqual(raw[:4000], b"base" * 1000)
        wide = (len(ids) + 7) // 8
        used = -1 << len(ids) & (1 << 8 * wide) - 1
        used |= sum(1 << i for i, part in enumerate(ids) if part in wanted)
        self.assertEqual(int.from_bytes(raw[4000:4000 + wide], "little"), used)
        self.assertEqual(raw[4000 + wide:4000 + wide + len(ids)], bytes(0x85 if part in wanted else 0x05 for part in ids))
        text = "bird-choices 1\n" + "".join(f"{'' if part in wanted else '-'}{part}\n" for part in sorted(ids))
        text += "".join(f"-{row}\n" for row in hidden)
        for (start, length), said in ((plan["choices"], text), (plan["tiles"], tiles + "\n")):
            self.assertEqual(raw[start:start + length], said.ljust(length - 1).encode() + b"\n")
        at = sum(plan["tiles"])
        for row in plan["parts"]:
            if pack := row.get("pack"):
                body = gzip.decompress(self.files["card/" + row["file"]]) if pack in wanted else bytes(row["raw"])
                self.assertEqual(raw[at:at + len(body)], body, pack)
                at += len(body)
        self.assertEqual(at, len(raw))
        self.assertCountEqual([r for r in self.requests if r.startswith("card/")], ["card/" + row["file"] for row in parts])

    def test_choice_matrix_uses_exact_parts_and_sizes(self):
        ids = self.card(varied=True)
        choices = {c["id"]: c for c in self.offer["choices"] if c["id"] not in self.offer["hidden"]}
        # An extra brings what it belongs to, also where only the page says so (UNDER in app.js).
        needs = {i: set(c["requires"]) for i, c in choices.items()}
        for extra in ("scummvm-cjk", "scummvm-ultima"):
            needs[extra].add("scummvm")
        rng = random.Random(80)
        cases = [set(), set(choices)] + [{name} for name in choices]
        cases += [{name for name in choices if rng.getrandbits(1)} for _ in range(4)]
        for case in cases:
            with self.subTest(requested=sorted(case)):
                self.open("#p=ultra-minimal&to=me")
                self.pick(sorted(case))
                selected = set(case)
                while more := {n for i in selected for n in needs[i]} - selected:
                    selected |= more
                self.assertEqual(set(self.picked()), selected)
                self.assert_card(ids, self.plan(), {choices[i]["part"] for i in selected})

    def test_a_part_goes_with_what_needed_it(self):
        self.open("#p=ultra-minimal&to=me")
        self.go("parts")
        self.unfold()
        # By keyboard, and the focus stays where it was.
        self.part("port-compat").focus()
        self.page.keyboard.press("Space")
        expect(self.part("port-compat")).to_be_focused()
        expect(self.part("portmaster")).to_be_checked()
        expect(self.page.locator("#toast")).to_contain_text("Also added")
        self.part("portmaster").focus()
        self.page.keyboard.press("Space")
        expect(self.part("port-compat")).not_to_be_checked()
        for choice in self.offer["choices"]:
            if choice["id"] in self.offer["hidden"]:
                continue
            box = self.page.get_by_role("checkbox", name=choice["name"])
            self.assertGreaterEqual(box.count(), 1, choice["name"])

    def test_an_emulator_on_every_card_is_only_switched_off(self):
        ids = self.card()
        self.open("#p=standard&to=me")
        size = self.page.locator("#bar-size").inner_text()
        self.assertTrue(self.switches())
        self.go("parts")
        expect(self.part("core-gambatte")).to_be_hidden()  # in a closed list, not in the way
        self.unfold()
        for name in self.switches():
            expect(self.part(name)).to_be_checked()
        expect(self.page.locator("#part-list")).to_contain_text("they stay on the card, so it isn't any smaller")
        self.part("core-gambatte").uncheck()
        expect(self.page.locator("#bar-size")).to_have_text(size)
        self.go("build")
        expect(self.page.locator('#build-rows a[href="#parts"]')).to_contain_text("1 emulator switched off")
        self.assertIn("&del=core-gambatte", self.page.url)
        parts = {c["part"] for c in self.offer["choices"] if c["id"] in self.picked()}
        self.assert_card(ids, self.plan(), parts, ["core-gambatte"])
        # An old link that leaves out the two systems of one emulator says the same.
        self.visit()
        self.open("#p=standard&del=sys-gb,sys-gbc&to=me")
        self.go("parts")
        self.unfold()
        expect(self.part("core-gambatte")).not_to_be_checked()

    def test_every_emulator_a_part(self):
        """The layout that isn't shipped: each emulator adds its own size, and brings RetroArch."""
        self.catalog = every_emulator_a_part(self.catalog)
        self.offer = self.catalog["offer"]
        self.assertEqual(self.offer["switches"], [])
        ids = self.card()
        self.assertIn("retroarch", ids)
        self.open("#p=ultra-minimal&to=me")
        self.pick(["core-gambatte", "psp", "music"])
        self.assertCountEqual(self.picked(), ["core-gambatte", "psp", "music"])
        self.assertNotIn("retroarch", self.page.locator("#part-list input").evaluate_all("e => e.map(i => i.dataset.k)"))
        self.assert_card(ids, self.plan(), {"core-gambatte", "retroarch", "ppsspp", "mpv"})
        self.visit()
        self.open("#p=ultra-minimal&to=me")
        self.pick(["books"])
        self.assert_card(ids, self.plan(), {"koreader"})

    def test_menu_reaches_the_card(self):
        ids = self.card()
        self.open("#p=standard&to=me")
        self.go("fine-tune")
        self.unfold()
        order = lambda: self.page.locator("#tile-list li").evaluate_all("e => e.map(i => i.dataset.tile)")
        usual = order()
        self.assertEqual(" ".join(usual), USUAL)
        self.key("mv1play").click()
        self.key("swapfavorites").select_option("create")
        wanted = ["listen", "play", "read", "watch", "favorites", *usual[5:]]
        self.assertEqual(order(), wanted)
        # Manage and Quit can move, but not lose their tile.
        offered = self.key("swapcollections").locator("option").evaluate_all("e => e.map(o => o.value)")
        self.assertFalse({"manage", "quit"} & set(offered))
        for row in ("menu-manage-hardware-tester", "menu-manage-hardware", "menu-quit-sleep"):
            self.key("row" + row).uncheck()
        expect(self.key("rowmenu-manage-hardware-battery")).to_be_disabled()
        expect(self.page.locator("#rows-count")).to_have_text(" (2 hidden)")
        hidden = ["menu-manage-hardware", "menu-quit-sleep"]
        self.go("build")
        link = self.page.evaluate("location.hash")
        parts = {c["part"] for c in self.offer["choices"] if c["id"] in self.picked()}
        self.assert_card(ids, self.plan(), parts, hidden, " ".join(wanted))
        # The link carries it, and a row that is gone is skipped.
        for fragment, tiles, rows in ((link, wanted, 2), ("#p=full&hide=menu-gone,menu-quit-sleep", usual, 1)):
            self.visit()
            self.open(fragment + "&to=me")
            self.go("fine-tune")
            self.assertEqual(order(), tiles)
            expect(self.page.locator("#rows-count")).to_have_text(f" ({rows} hidden)")
        self.key("mv1play").click()
        self.page.locator("#tiles-reset").click()
        self.assertEqual(order(), usual)

    def test_apps_and_looks_reach_the_card(self):
        self.card()
        plan = self.plan()
        at, raw = plan["raw"], b"\x85\x85\x85\xff" + b" " * 1000 + b" " * 31 + b"\n"
        plan.update(raw=at + len(raw), list=[at + 4, 1000], look=[at + 1004, 32], apps={})
        self.files["card/list"] = raw
        plan["parts"].append(dict(file="list", bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), raw=len(raw), at=at))
        for n, (app, name, more) in enumerate((("tiny", "Tiny Web", {"pick": "FAST, BUT NO VIDEO", "later": 5_000_000}),
                                               ("aweb", "A Web", {"pick": "OPENS EVERY PAGE"}),
                                               ("night", "Night", {"menu": "1", "job": None, "needs": []}))):
            body = gzip.compress(app.encode() * 1000, mtime=0)
            self.files["card/" + app] = body
            plan["parts"].append(dict(file=app, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
                                      raw=len(app) * 1000, pack="app:" + app))
            plan["raw"] += len(app) * 1000
            plan["apps"][app] = {"bytes": len(app) * 1000, "entries": [at + n], "bits": [at + 3, n, 1], "name": name,
                                 "about": "A browser", "needs": ["wifi"], "later": 0, "job": "web",
                                 "lines": [f"app\t{app}\t1\t1.0\t{len(app) * 1000}\t{name.upper()}", f"row\t{app}\ttools\tWEB"], **more}
        self.republish(plan)
        # A look that this release's card hasn't got is said and left out, never fetched.
        self.open("#p=ultra-minimal&apps=tiny,gone,courser&to=me")
        expect(self.page.locator("#linked")).to_contain_text("One choice in it isn't available here")
        self.go("apps")
        self.unfold()
        expect(self.key("app-tiny")).to_be_checked()
        expect(self.key("app-aweb")).not_to_be_checked()
        expect(self.page.locator("#app-list")).to_contain_text("Fast, but no video")
        expect(self.page.locator("#app-list")).to_contain_text("Fetches another 5.0 MB on the handheld")
        self.go("card")
        expect(self.page.locator("#card-lead")).to_contain_text("Not in this release yet, so left out: Courser.")
        self.requests.clear()
        out = gzip.decompress(self.make())
        self.assertIn("card/tiny", self.requests)
        self.assertNotIn("card/aweb", self.requests)
        self.assertEqual(out[at:at + 4], b"\x85\x05\x05\xf9")
        text = out[at + 4:at + 1004].decode()
        self.assertTrue(text.startswith("bird-apps 1\napp\ttiny\t1\t1.0\t4000\tTINY WEB\nrow\ttiny\ttools\tWEB\npad\t"))
        self.assertTrue(text.endswith("  \nend\t3\n"))
        self.assertEqual(out[at + 1004:at + 1036], b" " * 31 + b"\n")  # the birdOS menu starts
        self.assertEqual(out[at + 1036:], b"tiny" * 1000 + bytes(4000) + bytes(5000))
        self.go("looks")
        self.page.locator("#look-find").fill("night")
        self.page.locator('[data-look="night"]').click()
        self.go("card")
        expect(self.page.locator("#card-title")).to_have_text("Your card file has earlier choices")
        out = gzip.decompress(self.make())
        self.assertEqual(out[at + 1004:at + 1036], b"night".ljust(31) + b"\n")
        # The page that switches looks stays while there is one to switch to.
        self.go("fine-tune")
        self.unfold()
        expect(self.key("rowmenu-manage-appearance")).to_be_disabled()
        self.go("install")
        expect(self.page.locator("#install-look")).to_contain_text("Night takes over after you first use Quit > Shutdown or Restart")

    def test_languages_reach_the_card(self):
        ids = self.card()
        plan = self.plan()
        at = plan["raw"]
        room = b" " * 15 + b"\n"
        self.files["card/room"] = room
        plan["parts"].append(dict(file="room", bytes=16, sha256=hashlib.sha256(room).hexdigest(), raw=16, at=at))
        plan.update(raw=at + 16, language=[at, 16], languages={})
        for n, code in enumerate(("es", "pt")):
            body = gzip.compress(code.encode() * 100, mtime=0)
            self.files["card/" + code] = body
            plan["parts"].append(dict(file=code, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(), raw=200, pack="lang:" + code))
            plan["languages"][code] = dict(bytes=200, entries=[4000 + (len(ids) + 7) // 8 + len(ids) + n], bits=[4000, 0, 0])
            plan["raw"] += 200
        self.republish(plan)
        self.visit(locale="pt-BR")
        self.open("#p=ultra-minimal&to=me")
        self.go("fine-tune")
        # The browser's language is offered, not chosen.
        expect(self.page.locator("#lang-list input:checked")).to_have_count(1)
        self.page.locator("#lang-hint button").click()
        start = self.page.locator("#start-in")
        expect(start).to_have_value("pt")
        self.key("lang-es").check()
        expect(start).to_have_value("pt")
        start.select_option("es")
        self.key("lang-pt").uncheck()
        self.requests.clear()
        out = gzip.decompress(self.make())
        self.assertIn("card/es", self.requests)
        self.assertNotIn("card/pt", self.requests)
        self.assertEqual(out[at:at + 16], b"es" + b" " * 13 + b"\n")
        self.assertEqual(out[at + 16:], b"es" * 100 + bytes(200))
        self.go("build")
        self.assertIn("&lang=es&start=es", self.page.url)

    def test_a_damaged_or_missing_part_makes_no_file(self):
        self.card()
        self.open("#p=ultra-minimal&add=psp&to=me")
        self.assertEqual(self.page.locator("[data-soon]:not([data-soon=converter]):visible").count(), 0)
        compressed = self.make()
        # libarchive reads every gzip member, as Raspberry Pi Imager does.
        if bsdcat := shutil.which("bsdcat"):
            self.assertEqual(subprocess.run([bsdcat], input=compressed, capture_output=True, check=True).stdout, gzip.decompress(compressed))
        else:
            print("skip - libarchive bsdcat is not installed")
        name = "card/" + next(p["file"] for p in self.plan()["parts"] if p.get("pack") == "ppsspp")
        good, self.files[name] = self.files[name], self.files[name][::-1]
        self.open("#card")
        self.key("card-a").click()
        expect(self.page.locator("#card-lead")).to_contain_text("arrived damaged")
        expect(self.key("card-save")).to_have_count(0)
        # A dropped connection is tried again before it gives up.
        self.files[name] = None
        before = self.requests.count(name)
        self.key("card-a").click()
        expect(self.page.locator("#card-lead")).to_contain_text("The connection was lost", timeout=9000)
        self.assertEqual(self.requests.count(name) - before, 3)
        self.assertEqual(len(self.downloads), 1)
        self.files[name] = good
        self.assertEqual(self.make(), compressed)

    def test_no_card_when_the_build_list_is_wrong(self):
        self.card()
        self.files["card/card.json"] += b" "
        self.open("#p=standard&to=me")
        self.go("card")
        expect(self.page.locator("#card-status")).to_contain_text("can't be reached right now")
        expect(self.key("card-a")).to_have_text("Look again")


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.testsRun and result.skipped:
        print("SKIP: " + result.skipped[0][1])
        sys.exit(77)
    sys.exit(0 if result.wasSuccessful() else 1)
