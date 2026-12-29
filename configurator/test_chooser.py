#!/usr/bin/env python3
"""Use the published site in an offline browser: site/publish.py writes it, and only its files are served.

One look, LIVE, runs on the page here as all do online (tools/look-web, needs clang and wasm-ld). The others are clips."""
import base64
import gzip
import hashlib
import hmac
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
LIVE, CLIP = "weaver", "courser"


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


def can_run_looks():
    if not shutil.which("clang") or not shutil.which("wasm-ld"):
        return False
    return "wasm32" in subprocess.run(["clang", "--print-targets"], capture_output=True, text=True).stdout


class Chooser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.site = Path(folder.name) / "site"
        cls.runs, looks = can_run_looks(), Path(folder.name) / "looks"
        if cls.runs:
            subprocess.run([sys.executable, "-B", ROOT / "tools/look-web/build.py", looks, LIVE], check=True, stdout=subprocess.DEVNULL)
        else:
            print("skip - clang with wasm32 and wasm-ld are needed for a look that runs on the page")
        subprocess.run([sys.executable, "-B", ROOT / "site/publish.py", cls.site, *(["--looks", looks] if cls.runs else [])],
                       check=True, stderr=subprocess.DEVNULL)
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
        options = dict(viewport={"width": 390, "height": 844}, service_workers="block", reduced_motion="reduce") | context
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
        """As if a link to it was pressed. A changed address alone is the browser's Back."""
        self.page.evaluate("""name => { const a = document.createElement("a"); a.href = "#" + name;
            document.body.append(a); a.click(); a.remove() }""", name)

    def texts(self):
        # All that anyone can open: the testers' two pages are there only with their link.
        return [n for n in self.page.locator("[data-page]").evaluate_all("e => e.map(a => a.dataset.page)")
                if n not in ("testers", "updates")]

    VIEWS = ["setup", "make-start", "make-look", "make-games", "make-apps", "make-prefs", "make-review", "make-ready", "install",
             "install-keep-1", "install-keep-9", "install-fresh-7"]

    def reads(self, name):
        """The short text with this name shows."""
        self.page.wait_for_function("name => (document.querySelector('[data-page]:not([hidden])')?.dataset.page || '') === name", arg=name)
        expect(self.page.locator("#read")).to_be_visible()

    def sees(self, name):
        """This view shows: "" or a part of the landing page, the welcome, a step or a page of the guide."""
        if name == "setup" or name == "install" or name.startswith("install-"):
            expect(self.page.locator("#" + name.split("-")[0])).to_be_visible()
        elif name.startswith("make-"):
            expect(self.page.locator(f'#make section[data-step="{name[5:]}"]')).to_be_visible()
        else:
            expect(self.page.locator("#home")).to_be_visible()
            if name:
                self.page.wait_for_function("""id => { const at = document.getElementById(id).getBoundingClientRect().top;
                    return scrollY > 0 && at > -5 && at < innerHeight - 40 }""", arg=name)
            else:
                self.page.wait_for_function("scrollY === 0")

    def step(self, name):
        """To a step of the wizard."""
        self.go("make-" + name)
        self.sees("make-" + name)

    def key(self, name):
        return self.page.locator(f'[data-k="{name}"]')

    def on(self, name):
        expect(self.key(name)).to_have_attribute("aria-pressed", "true")

    def unfold(self):
        self.page.evaluate("document.querySelectorAll('main details').forEach(d => { d.open = true })")

    def wear(self, name):
        self.step("look")
        while not self.key("l-" + name).count():
            self.page.locator("#look-more").click()
        self.key("l-" + name).click()
        self.on("l-" + name)

    def picked(self):
        self.step("games")
        return self.page.locator("#extras input:checked").evaluate_all("e => e.map(i => i.dataset.k.slice(2))")

    def mine(self):
        return self.page.evaluate("localStorage.getItem('birdos-choices')")

    def make(self):
        """Presses the button and returns the card file."""
        self.step("ready")
        self.key("make").click()
        with self.page.expect_download() as event:
            self.key("get").click()
        # With no public download, the card is a testers' one and goes by their build's version.
        self.assertEqual(event.value.suggested_filename, f"birdOS-{self.offer['version'] or '0.1.0-dev.1'}.img.gz")
        return event.value.path().read_bytes()

    # Holds back the second half of one part, as a slow connection would, until window.letGo() is called.
    SLOW = """(() => { const real = window.fetch;
      window.fetch = (url, how) => real(url, how).then(r => {
        if (String(url) !== window.slow) return r;
        return r.arrayBuffer().then(all => new Response(new ReadableStream({ start(c) {
          const half = all.byteLength >> 1;
          c.enqueue(new Uint8Array(all, 0, half));
          window.letGo = () => { try { c.enqueue(new Uint8Array(all, half)); c.close(); } catch (e) { /* cancelled */ } };
        } })));
      }); })()"""

    # ---------- What is public now ----------

    def test_nothing_downloads_before_the_release(self):
        self.assertIsNone(self.offer["download"], "dani decides when the download goes up")
        for context in (dict(), dict(viewport={"width": 1280, "height": 900}), dict(is_mobile=True, has_touch=True)):
            if context.get("is_mobile") and self.browser.browser_type.name == "firefox":
                continue
            self.visit(**context)
            self.open("#p=full&to=me")
            for name in [""] + self.VIEWS + self.texts():
                with self.subTest(name, **context):
                    self.go(name)
                    self.reads(name) if name in self.texts() else self.sees(name)
                    self.unfold()
                    self.fits()
                    self.assertEqual(self.page.locator("[data-out]:visible, a[download]").count(), 0)
                    self.assertEqual(self.page.get_by_role("button", name="card file").count(), 0)
            self.step("ready")
            keys = self.page.locator("#build-acts button").evaluate_all("e => e.map(b => b.dataset.k)")
            self.assertEqual(keys, ["send" if context.get("is_mobile") else "installer"])
            self.key(keys[0] if not context.get("is_mobile") else "copy").click()
            if not context.get("is_mobile"):
                expect(self.page.locator("#build-fine")).to_contain_text("Coming soon")
        self.assertEqual(self.downloads, [])
        self.assertFalse([r for r in self.requests if r.startswith(("card/", "update/", "packs/"))])
        # The picture of a build is no card. It is all that can be saved.
        self.visit()
        self.open("#p=standard&to=me")
        self.step("review")
        with self.page.expect_download() as event:
            self.key("save").click()
        self.assertEqual(event.value.suggested_filename, "my-build.png")

    def test_from_the_front_to_the_guide(self):
        self.open()
        self.page.locator("#home .pitch .btn").click()
        self.sees("setup")
        self.page.locator("#begin").click()
        self.sees("make-start")
        self.key("p-standard").click()
        for name in ("look", "games", "apps", "prefs", "review"):
            self.page.locator("#next").click()
            self.sees("make-" + name)
            self.fits()
        self.page.locator("#build-name").fill("Pip")
        self.page.reload()
        self.ready()
        expect(self.page.locator("#build-name")).to_have_value("Pip")
        self.page.locator("#next").click()
        self.sees("make-ready")
        # The code holds the build, as the link does.
        code = self.page.locator("#ticket strong").inner_text()
        self.assertEqual(self.page.evaluate("code => fetch('codes.json').then(r => r.json()).then(c => birdCode.decode(code, c))", code), "#p=standard")
        self.page.locator("#next").click()
        self.sees("install")
        for way, steps in (("keep", 9), ("fresh", 7)):
            self.go("install")
            self.page.locator(f'a[href="#install-{way}-1"]').click()
            for n in range(1, steps + 1):
                expect(self.page.locator("#install-n")).to_have_text(f"Step {n} of {steps}")
                self.assertTrue(self.page.locator("#install-title").inner_text().strip())
                self.fits()
                self.page.locator("#install-next").click()
            self.sees("")
        self.go("setup")
        expect(self.page.locator("#begin")).to_have_text("Continue setting up")

    def test_opened_by_the_installer_the_build_goes_back_to_it(self):
        self.open("#installer=8123")
        self.sees("setup")
        self.step("ready")
        self.assertEqual(self.page.locator("#next").get_attribute("href"), "http://127.0.0.1:8123/#p=ultra-minimal")
        self.visit()
        self.open("#installer=evil.example")
        self.step("ready")
        self.assertEqual(self.page.locator("#next").get_attribute("href"), "#install")

    def test_the_notice_stays_closed(self):
        self.open()
        expect(self.page.locator("#soon")).to_contain_text("Coming soon")
        self.page.locator("#soon-close").click()
        self.page.reload()
        self.ready()
        expect(self.page.locator("#soon")).to_be_hidden()

    # ---------- Addresses ----------

    def test_every_link_on_the_page_leads_somewhere(self):
        self.open("#p=full&to=me")
        texts, links = self.texts(), set()
        for name in [""] + self.VIEWS + texts:
            self.go(name)
            links |= set(self.page.locator('a[href^="#"]').evaluate_all("e => e.map(a => a.getAttribute('href').slice(1))"))
        self.assertGreater(len(links), 30)
        for link in sorted(links - {"testers", "updates"}):  # Only the testers' own links lead there.
            with self.subTest(link):
                self.go("ask")
                self.sees("ask")
                self.go(link)
                if link.startswith("license-"):
                    self.reads("licenses")
                elif link.startswith("theme-"):
                    self.reads("theme")
                    expect(self.page.locator("#one-name")).not_to_have_text("Theme")
                elif link in texts:
                    self.reads(link)
                elif link == "update-file":
                    self.reads("q-update")
                else:
                    self.sees({"parts": "make-games"}.get(link, link))

    def test_back_goes_to_where_the_page_was(self):
        self.open()
        self.go("move")
        self.sees("move")
        link = self.page.locator('#move a[href="#moving"]')
        link.scroll_into_view_if_needed()
        was = self.page.evaluate("scrollY")
        link.click()
        self.reads("moving")
        self.page.locator("#back").click()
        self.sees("move")
        self.page.wait_for_function("was => Math.abs(scrollY - was) < 3", arg=was)

    def test_addresses_of_the_pages_before_this_one(self):
        """They are in posts, in issues and in people's bookmarks."""
        views = dict(top="", home="", move="move", news="news", nonsense="", start="make-start", plays="make-games", add="make-games",
                     parts="make-games", looks="make-look", look="make-look", apps="make-apps", tiles="make-prefs",
                     language="make-prefs", languages="make-prefs", get="make-review", make="make-review", summary="make-review",
                     build="make-review", card="make-review", share="make-review", send="make-ready", source="make-review", install="install",
                     **{"fine-tune": "make-prefs", "menu-layout": "make-prefs", "home-screen": "make-prefs",
                        "source=packs&languages=all&options=": "make-review"})
        texts = dict(help="help", features="features", systems="systems", folders="systems", included="systems", roadmap="roadmap",
                     making="roadmap", converter="moving", speed="q-speed", **{"good-to-know": "about", "q-move": "moving", "update-file": "q-update", "q-gone": "help"},
                     **{"q-" + q: "q-" + q for q in
                        "back blue change drive experimental files games looks memory speed start undo update worked write".split()})
        for old, now in (views | texts).items():
            with self.subTest(old):
                self.visit()
                self.open("#" + old)
                self.reads(now) if old in texts else self.sees(now)

    def test_old_links_name_systems_inside_a_part(self):
        # The systems that are a choice each: "full" takes them, no other preset does.
        single = runpy.run_path(str(ROOT / "tools/system/alpha-parts.py"))["CHOSEN"]
        single = [c["id"] for c in self.offer["choices"] if c["part"] in single]
        for fragment, chosen, gone in [
                ("#p=minimal&add=sys-mame,music", ["arcade"], 0), ("#p=ultra-minimal&add=wifi,hdmi,music,sys-mame", ["arcade"], 2),
                ("#p=minimal&add=nonsense", [], 1), ("#p=standard&del=wifi", ["books", "arcade", "psp", "nds", "portmaster", "port-compat"], 0),
                ("#p=full&del=sys-mame,sys-gb,psp", ["books", "arcade", "nds", "portmaster", "port-compat", "scummvm", "scummvm-cjk", "scummvm-ultima", *single], 0),
                ("#p=standard&del=sys-cps1,sys-cps2,sys-cps3,sys-fbneo,sys-hbmame,sys-mame,sys-neogeo", ["books", "psp", "nds", "portmaster", "port-compat"], 0)]:
            with self.subTest(fragment):
                self.visit()
                self.open(fragment + "&to=me")
                self.sees("make-ready")
                self.step("review")
                if gone:
                    expect(self.page.locator("#guest")).to_contain_text("1 choice in that link is no longer available" if gone == 1 else f"{gone} choices in that link are no longer available")
                self.assertCountEqual(self.picked(), chosen)
        # One that can't be read changes nothing.
        for bad in ("#p=nonsense", "#p=full&tiles=play,listen"):
            self.visit()
            self.open(bad)
            self.step("start")
            self.on("p-ultra-minimal")
            expect(self.page.locator("#guest")).to_be_hidden()
            self.assertIsNone(self.mine())

    # ---------- Looks ----------

    def test_a_look_that_is_off_is_nowhere(self):
        off = [i for i, look in self.offer["looks"].items() if look.get("off")]
        self.assertTrue(off)
        self.assertFalse([p for p in self.site.rglob("*") for name in off if name in p.name])
        self.open("#make-look")
        while self.page.locator("#look-more").is_visible():
            self.page.locator("#look-more").click()
        shown = self.page.locator("#look-tiles button").evaluate_all("e => e.map(b => b.dataset.k.slice(2))")
        self.assertCountEqual(shown, [""] + [i for i in self.offer["looks"] if i not in off])
        # Whoever drew the art of a look is named with it.
        drawn = {i: look["art"] for i, look in self.offer["looks"].items() if look.get("art") and i not in off}
        self.assertTrue(drawn)
        for name, art in drawn.items():
            expect(self.key("l-" + name).locator("small")).to_have_text("Art: " + art)
        self.key("l-" + next(iter(drawn))).click()
        expect(self.page.locator("#says-note")).to_contain_text("Art: " + next(iter(drawn.values())))
        for name in off:
            self.page.locator("#look-find").fill(name)
            expect(self.page.locator("#look-tiles")).to_contain_text("No themes match")
            self.visit()
            self.open(f"#p=standard&apps={name}&look={name}&to=me")
            self.assertNotIn(name, self.mine())
            self.open("#look-" + name)
            self.open("#license-" + name)
            expect(self.page.locator("#licenses-title")).to_have_text("Themes on this page")
        self.assertFalse([r for r in self.requests for name in off if name in r])

    def test_the_themes_page(self):
        self.open()
        self.page.locator("#home a[href='#themes']").click()
        offered = [i for i, look in self.offer["looks"].items() if not look.get("off")]
        tiles = self.page.locator("#all-tiles a")
        expect(tiles).to_have_count(len(offered) + 1)
        self.page.locator("#all-find").fill("pinball")
        expect(self.page.locator('#all-tiles a[href="#theme-roller"]')).to_be_visible()
        self.page.locator("#all-find").fill("")
        self.page.locator('#all-tags [data-k="t-kids"]').click()
        young = [i for i in offered if self.offer["looks"][i].get("ages") and int(self.offer["looks"][i]["ages"].split()[0]) < 13]
        expect(tiles).to_have_count(len(young))
        self.page.locator('#all-tags [data-k="t-kids"]').click()
        last = self.page.locator('#all-tiles a[href="#theme-weaver"]')
        last.scroll_into_view_if_needed()
        at = self.page.evaluate("scrollY")
        last.click()
        expect(self.page.locator("#one-name")).to_have_text("Weaver")
        expect(self.page.locator("#one-in video")).to_have_count(1)
        self.page.locator("#back").click()
        expect(tiles).to_have_count(len(offered) + 1)
        self.page.wait_for_function(f"Math.abs(scrollY - {at}) < 80")

    def test_find_a_look(self):
        self.open("#make-look")
        # The search and the tags are there without a tap.
        expect(self.page.locator("#look-find")).to_be_visible()
        expect(self.key("t-kids")).to_be_visible()
        self.page.locator("#look-find").fill("pinball")
        expect(self.key("l-roller")).to_be_visible()
        self.page.locator("#look-find").fill("")
        self.key("t-kids").click()
        young = [i for i, look in self.offer["looks"].items() if not look.get("off") and look.get("ages") and int(look["ages"].split()[0]) < 13]
        self.assertCountEqual(self.page.locator("#look-tiles button").evaluate_all("e => e.map(b => b.dataset.k.slice(2))"), young)

    def test_playing_with_choices_moves_nothing_and_opens_nothing(self):
        self.open()
        for name in ("", "gannet", CLIP):
            self.wear(name)
        self.step("start")
        at = self.page.evaluate("[scrollY, location.hash]")
        for name in ("standard", "full", "ultra-minimal"):
            self.key("p-" + name).click()
            self.on("p-" + name)
            self.assertEqual(self.page.evaluate("[scrollY, location.hash]"), at)
        self.assertEqual(self.page.locator("dialog, #toast, [role=alert]").count(), 0)
        self.assertEqual(self.mine(), f"#p=ultra-minimal&apps={CLIP}&look={CLIP}")
        self.page.reload()
        self.ready()
        self.step("look")
        self.on("l-" + CLIP)
        # The screen shows the look that is on, and the original takes the buttons at once.
        expect(self.page.locator("#console")).to_have_attribute("data-mode", "clip")
        self.wear("")
        expect(self.page.locator("#console")).to_have_attribute("data-mode", "menu")
        self.page.locator('[data-key="a"]').click()
        expect(self.page.locator("#says-sr")).not_to_be_empty()

    def test_on_a_phone_the_screen_stays_while_themes_go_by(self):
        if self.browser.browser_type.name == "firefox":
            self.skipTest("no touch screen in Firefox")
        self.visit(is_mobile=True, has_touch=True)
        self.open("#make-look")
        expect(self.page.locator("#base")).to_be_visible()
        # The search and the tags are on the first screen, and the buttons make way while one is on.
        expect(self.page.locator("#look-find")).to_be_in_viewport()
        expect(self.key("t-kids")).to_be_in_viewport()
        self.key("t-kids").tap()
        expect(self.page.locator("#base")).to_be_hidden()
        expect(self.page.locator("#look-tiles button").first).to_be_in_viewport()
        self.key("t-kids").tap()
        expect(self.page.locator("#base")).to_be_visible()
        self.page.evaluate("scrollTo(0, document.body.scrollHeight / 2)")
        self.page.wait_for_function("() => { const r = document.getElementById('lid').getBoundingClientRect(); return r.top >= 0 && r.top < 20 }")
        self.page.locator("#screen").tap()
        expect(self.page.locator("#says-sr")).not_to_be_empty()

    # ---------- A look that runs ----------

    def frame(self):
        return self.page.evaluate("document.querySelector('#screen canvas').toDataURL()")

    def changes(self, was):
        self.page.wait_for_function("was => document.querySelector('#screen canvas').toDataURL() !== was", arg=was)

    def test_a_look_runs_and_takes_the_buttons(self):
        if not self.runs:
            self.skipTest("clang with wasm32 and wasm-ld are needed")
        self.open("#make-look")
        self.assertFalse([r for r in self.requests if r.endswith((".wasm", ".mjs"))], "fetched only when somebody picks it")
        self.wear(LIVE)
        expect(self.page.locator("#console")).to_have_attribute("data-mode", "live")
        self.page.wait_for_function("""() => { const c = document.querySelector('#screen canvas'), d = c.getContext('2d').getImageData(0, 0, 720, 480).data;
            return new Set(new Uint32Array(d.buffer)).size > 3 }""")
        self.page.wait_for_timeout(1500)  # its lines draw themselves first
        still = self.frame()
        self.page.locator('[data-key="down"]').click()
        self.changes(still)
        was = self.frame()
        self.page.locator("#screen").focus()
        self.page.keyboard.press("ArrowUp")
        self.changes(was)
        # A tool of the handheld is not here, and the page says so.
        for _ in range(9):
            if "on the handheld, not here" in self.page.locator("#says-text").inner_text():
                break
            self.page.keyboard.press("Enter")
            self.page.wait_for_timeout(900)
        expect(self.page.locator("#says-sr")).to_contain_text("on the handheld, not here")
        # What it is made of, one press away.
        made = json.loads((self.site / "looks-live/looks.json").read_text())
        self.assertEqual(list(made["looks"]), [LIVE])
        self.page.locator("#says-note a", has_text="About this theme").click()
        self.reads("licenses")
        links = self.page.locator("#licenses-in a").evaluate_all("e => e.map(a => a.getAttribute('href'))")
        for file in made["looks"][LIVE]:
            self.assertIn(f"looks-live/licenses/{LIVE}/{file}", links)
            self.assertTrue((self.site / "looks-live/licenses" / LIVE / file).stat().st_size)
        head = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        for source in ("launcher", "apps/" + LIVE, "tools/look-web"):
            self.assertIn(f"https://github.com/danielbuva/birdOS/tree/{head}/{source}", links)
            self.assertTrue((ROOT / source).is_dir())

    def test_a_look_that_cannot_run_is_a_clip(self):
        if not self.runs:
            self.skipTest("clang with wasm32 and wasm-ld are needed")
        for broken in (None, b"not a program"):
            with self.subTest(broken):
                self.files[f"looks-live/{LIVE}.wasm"] = broken
                self.visit()
                self.open()
                self.wear(LIVE)
                expect(self.page.locator("#console")).to_have_attribute("data-mode", "clip")
                expect(self.page.locator("#says-text")).to_contain_text("This is a recording.")

    # ---------- What is in it ----------

    def test_only_what_is_ready_is_offered(self):
        self.open("#make-start")
        self.assertEqual(self.page.locator("#choices button").evaluate_all("e => e.map(i => i.dataset.k.slice(2))"),
                         ["ultra-minimal", "standard", "full", "custom"])
        # A build begins with the one that adds nothing untried.
        self.on("p-ultra-minimal")
        preset = next(p for p in self.catalog["presets"] if p["id"] == "ultra-minimal")
        extras = {c["id"]: c["covers"] for c in self.offer["choices"]}
        self.assertFalse([i for i, covers in extras.items() if i not in self.offer["tried"] and set(covers) & set(preset["options"])])
        self.key("p-standard").click()
        # ScummVM is added by whoever wants it (dani): no preset most people take has it.
        self.assertEqual(self.picked(), ["books", "arcade", "psp", "nds", "portmaster", "port-compat"])
        self.visit()
        self.open("#p=full&to=me")
        self.step("games")
        self.assertEqual(self.page.locator("#extras input").evaluate_all("e => e.map(i => i.dataset.k.slice(2))"),
                         [c["id"] for c in self.offer["choices"] if c["id"] not in self.offer["hidden"]])

    def test_a_part_goes_with_what_it_belongs_to_and_custom_comes_back(self):
        self.open("#p=ultra-minimal&to=me")
        self.step("start")
        self.key("p-custom").click()
        self.step("games")
        expect(self.key("x-port-compat")).to_have_count(0)
        # By keyboard, and the focus stays where it was.
        for name in ("x-portmaster", "x-port-compat"):
            self.key(name).focus()
            self.page.keyboard.press("Space")
            expect(self.key(name)).to_be_checked()
            expect(self.key(name)).to_be_focused()
        self.step("start")
        self.key("p-full").click()
        self.step("start")
        self.key("p-custom").click()
        self.assertEqual(self.picked(), ["portmaster", "port-compat"])
        self.key("x-portmaster").uncheck()
        expect(self.key("x-port-compat")).to_have_count(0)
        self.assertEqual(self.mine(), "#p=ultra-minimal&own=1")

    def test_find_a_system(self):
        self.open("#systems")
        find, count = self.page.locator("#sys-find"), self.page.locator("#sys-count")
        for typed, name in (("n64", "Nintendo 64"), ("megadrive", "Mega Drive"), ("genesis", "Mega Drive"), ("neo-geo", "Neo Geo"), ("Mega CD", "Sega CD"),
                            ("sms", "Master System"), ("gg", "Game Gear"), ("ngp", "Neo Geo Pocket"), ("pce", "PC Engine"), ("ps1", "PlayStation"),
                            ("pico8", "PICO-8"), ("pokemon", "Pok\u00e9mon Mini"), ("nes", "NES / Famicom"), ("gba", "Game Boy Advance")):
            find.fill(typed)
            names = self.page.locator("#sys-list summary").evaluate_all("e => e.map(s => s.firstChild.textContent)")
            self.assertIn(name, names, typed)
        for typed, name in (("ps2", "PlayStation 2"), ("PlayStation 2", "PlayStation 2"), ("game cube", "GameCube"), ("wii", "Wii"), ("3ds", "Nintendo 3DS")):
            find.fill(typed)
            expect(count).to_contain_text(name + " isn\u2019t supported")
            expect(self.page.locator("#sys-list summary")).to_have_count(0)
        find.fill("zzz")
        expect(count).to_contain_text("No system called \u201czzz\u201d was found.")

    def test_somebody_elses_build_leaves_mine_alone(self):
        self.open("#p=ultra-minimal&add=psp&to=me")
        own = self.mine()
        self.assertIn("add=psp", own)
        self.go("p=standard&name=Robin")
        self.sees("make-review")
        expect(self.page.locator("#guest")).to_contain_text("Robin")
        self.page.reload()
        self.ready()
        expect(self.page.locator("#build-title")).to_have_text("Shared setup")
        self.assertEqual(self.mine(), own)
        self.key("back").click()
        expect(self.page.locator("#guest")).to_be_hidden()
        self.assertEqual(self.mine(), own)
        # Made mine, or just changed: the build is one's own.
        for change in ("mine", "keep", "l-gannet"):
            with self.subTest(change):
                self.visit()
                self.open("#p=ultra-minimal&add=psp&to=me")
                self.go("p=standard")
                expect(self.page.locator("#guest")).to_be_visible()
                self.wear("gannet") if change == "l-gannet" else self.key(change).click()
                expect(self.page.locator("#guest")).to_be_hidden()
                self.step("review")
                expect(self.page.locator("#build-title")).to_have_text("Summary")
                self.assertEqual(self.mine(), "#p=standard" + ("&apps=gannet&look=gannet" if change == "l-gannet" else ""))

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
        # Edited cluster: a bitmap bit per part, one directory entry per part, 4096 bytes for the choices, 128 for the tiles.
        add(b"base" * 1000)
        # The matrix needs distinguishable download sizes even after KB
        # rounding. Keep the small original fixture for the PSP/retry check.
        bodies = {pack: (hashlib.shake_256(pack.encode()).digest(min(4096, 40000 // len(ids)) * (n+1))
                         if varied else (pack.encode() * 3000)[:3000])
                  for n, pack in enumerate(ids)}
        for n, pack in enumerate(ids):
            packs[pack] = dict(bytes=len(bodies[pack]), entries=[4000 + wide + n], bits=[4000, n, 1])
        add(b"\xff" * wide + b"\x85" * len(ids) + b" " * 4095 + b"\n" + b" " * 127 + b"\n", plain=True)
        for pack in ids:
            add(bodies[pack], pack=pack)
        plan = dict(schema=1, name="v0.1.0-alpha.1-i0000000", raw=at, choices=[4000 + wide + len(ids), 4096],
                    tiles=[8096 + wide + len(ids), 128], parts=parts, packs=packs)
        data = json.dumps(plan).encode()
        self.files["card/card.json"] = data
        # As build-catalog.py names it once there is a download.
        self.offer.update(download=dict(release=plan["name"], sha256=hashlib.sha256(data).hexdigest()), version=plan["name"][1:-9])
        return ids

    def encrypted_card(self, apps=True, change=None, apart=False):
        """The made-up card of card() as configurator/testers.py leaves it, and the testers' key."""
        ids = self.card()
        plan = self.plan()
        plan["name"] = "v0.1.0-dev.1-i0000000"
        if not apps:
            plan.pop("apps", None)
        if change:
            change(plan)
        self.republish(plan)
        # Nothing public is left, so the catalog names no version: the testers' build brings its own.
        self.offer.update(download=None, version=None)
        with tempfile.TemporaryDirectory() as tmp:
            parts, out = Path(tmp) / "parts", Path(tmp) / "out"
            parts.mkdir()
            for name in [n for n in self.files if n.startswith("card/")]:
                (parts / name.removeprefix("card/")).write_bytes(self.files.pop(name))
            tool = runpy.run_path(str(ROOT / "configurator/testers.py"))
            tool["encrypt"].__globals__["HERE"] = ROOT / "configurator"
            key = tool["key_from"](Path(tmp) / "key")
            source = Path(tmp) / "loader.tar.xz"
            source.write_bytes(b"the changed loader")
            tool["encrypt"](parts, out, key, source, apart)
            with self.assertRaises(SystemExit):  # a key in the repository would be public
                tool["key_from"](ROOT / "key")
            release = json.loads((parts / "card.json").read_text()) | {"name": "v0.1.0-alpha.1-i0000000"}
            (parts / "card.json").write_text(json.dumps(release))
            with self.assertRaises(SystemExit):  # a release goes out through offer.download
                tool["encrypt"](parts, Path(tmp) / "not", key, source)
            self.files.update({"testers/" + p.name: p.read_bytes() for p in out.iterdir()})
        return ids, plan, base64.urlsafe_b64encode(key).decode().rstrip("=")

    def test_testers_get_the_development_build_with_their_link_and_nobody_else(self):
        ids, plan, key = self.encrypted_card()
        # Without the link the testers' pages are not there.
        for page in ("testers", "updates"):
            self.open("#" + page)
            expect(self.page.locator(f'article[data-page="{page}"]')).to_be_hidden()
        # Without the link the page is the public one, and asks for nothing.
        self.open("#make-ready")
        expect(self.page.locator("#soon")).to_contain_text("Coming soon.")
        expect(self.key("make")).to_have_count(0)
        self.assertFalse([r for r in self.requests if r.startswith("testers/")])
        self.open("#testers=" + key)
        expect(self.page.locator("#soon")).to_contain_text("Development build 0.1.0-dev.1 for testers.")
        # A tester who chooses nothing starts on Standard, and is told what DS games need.
        self.step("review")
        expect(self.page.locator("#what-list")).to_contain_text("Standard")
        expect(self.page.locator("#what-list")).to_contain_text("Not included. Add your own copy to the card, or choose DSperate")
        self.assertNotIn(key, self.page.url)
        # A link to a setup doesn't pass the key on, and it is remembered here.
        self.step("review")
        self.assertNotIn(key, self.page.evaluate("JSON.stringify(history.state)"))
        self.open("#make-ready")
        expect(self.page.locator("#ticket")).to_be_empty()
        # The card file is the main way, with what to do with it below.
        expect(self.key("make")).to_have_text("Create the card file")
        expect(self.key("make")).to_have_class("btn")
        expect(self.page.locator("#test-how")).to_contain_text("choose Ignore or Eject")
        self.key("make").click()
        expect(self.key("get")).to_have_class("btn")
        with self.page.expect_download() as event:
            self.key("get").click()
        self.assertEqual(event.value.suggested_filename, "birdOS-0.1.0-dev.1.img.gz")
        self.assertEqual(len(gzip.decompress(event.value.path().read_bytes())), plan["raw"])
        # The bootloader's source, for them alone, beside the card file and in the banner.
        for place in ("#build-fine", "#soon"):
            with self.page.expect_download() as event:
                self.page.locator(place).get_by_role("button", name="Download the bootloader source").click()
            self.assertEqual(event.value.suggested_filename, "birdOS-0.1.0-dev.1-bootloader-source.tar.xz")
            self.assertEqual(event.value.path().read_bytes(), b"the changed loader")
        self.assertNotIn(b"the changed loader", self.files["testers/source"])
        # Writing the card: no installer, which can't fetch a build that is no release.
        self.page.locator("#next").click()
        expect(self.page.locator("#install-title")).to_have_text("Get your card file")
        for title in ("Put a new card in your computer", "Write the card", "Put the card in your handheld", "Turn it on", "Add your games"):
            self.page.locator("#install-next").click()
            expect(self.page.locator("#install-title")).to_have_text(title)
        self.page.get_by_role("button", name="Leave test mode").click()
        self.ready()
        expect(self.page.locator("#soon")).not_to_contain_text("Development")

    def test_testers_are_told_only_what_is_true_of_their_build(self):
        _, _, key = self.encrypted_card(apps=False)
        self.open("#testers=" + key)
        expect(self.page.locator("#soon")).to_contain_text("Development build")
        for gone in ("#move", "#steps .map"):
            expect(self.page.locator(gone)).to_be_hidden()
        expect(self.page.locator("#steps")).not_to_contain_text("Run the installer", use_inner_text=True)
        # A card without apps has no Apps step, from either side or by its address.
        self.step("games")
        expect(self.page.locator("#progressbar .steps")).not_to_contain_text("Apps")
        self.page.locator("#next").click()
        expect(self.page.locator('section[data-step="prefs"]')).to_be_visible()
        self.page.locator("#prev").click()
        expect(self.page.locator('section[data-step="games"]')).to_be_visible()
        self.open("#make-apps")
        expect(self.page.locator('section[data-step="prefs"]')).to_be_visible()

    def test_a_testers_card_names_the_channel_and_no_other_card_does(self):
        def room(plan):
            at = plan["raw"]
            body = b" " * 511 + b"\n"
            self.files["card/channel"] = body
            plan["parts"].append(dict(file="channel", bytes=len(body), raw=len(body), at=at,
                                      sha256=hashlib.sha256(body).hexdigest()))
            plan.update(raw=at + 512, testers=[at, 512])

        _, _, key = self.encrypted_card(change=room)
        self.open("#testers=" + key)
        self.step("ready")
        link = base64.urlsafe_b64decode(key + "=")
        theirs = hmac.new(link, b"birdOS testers updates", hashlib.sha256).digest()
        word = base64.urlsafe_b64encode(theirs).decode().rstrip("=")
        out = gzip.decompress(self.make())[-512:]
        self.assertEqual(out.split(), [b"bird-testers", b"1",
                         b"https://github.com/danielbuva/birdOS/releases/download/update-files", word.encode()])
        self.assertEqual((len(out), out[-1:]), (512, b"\n"))
        self.assertNotIn(key.encode(), out)

    def test_testers_turn_a_downloaded_file_into_the_update_file(self):
        _, _, key = self.encrypted_card()
        theirs = hmac.new(base64.urlsafe_b64decode(key + "="), b"birdOS testers updates", hashlib.sha256).digest()
        step = runpy.run_path(str(ROOT / "configurator/publish-update.py"))
        update = os.urandom(2500)
        build = dict(build=40, release="v0.1.0-dev.2-i0000000", line="Faster start", piece=1000, bytes=len(update))
        sealed = [step["seal"](theirs, f"update 40 {n} 3", update[n * 1000:(n + 1) * 1000]) for n in range(3)]
        older = dict(build, build=39, release="v0.1.0-dev.1-i1111111", line="First build")
        self.files["testers/builds"] = step["seal"](theirs, "builds", json.dumps([build, older]).encode())
        self.open("#testers=" + key)
        expect(self.page.locator("#soon")).to_contain_text("Development build")
        self.page.locator("#soon").get_by_role("link", name="Testers\u2019 guide").click()
        guide = self.page.locator('article[data-page="testers"]')
        for said in ("wait about 10 seconds", "Hold L2 and R2", "Report a problem", "Software update"):
            expect(guide).to_contain_text(said)
        self.page.locator("#soon").get_by_role("link", name="Updates").click()
        box = self.page.locator("#updates")
        expect(box).to_contain_text("v0.1.0-dev.2-i0000000: Faster start")
        expect(box).to_contain_text("v0.1.0-dev.1-i1111111: First build")
        expect(box.get_by_role("link", name="Download the update")).to_have_attribute(
            "href", "https://github.com/danielbuva/birdOS/releases/download/update-files/update-40")
        chooser = box.get_by_label("The downloaded file").first
        whole = b"".join(sealed)
        for body in (whole[:100] + bytes([whole[100] ^ 1]) + whole[101:], sealed[1] + sealed[0] + sealed[2], whole[:-5]):
            chooser.set_input_files(files=[dict(name="update-40", mimeType="application/octet-stream", buffer=body)])
            expect(box).to_contain_text("damaged, incomplete or another one")
            chooser.set_input_files(files=[])
        chooser.set_input_files(files=[dict(name="update-40", mimeType="application/octet-stream", buffer=whole)])
        with self.page.expect_download() as event:
            box.get_by_role("link", name="Save birdOS-v0.1.0-dev.2-i0000000.birdupdate").click()
        self.assertEqual(event.value.path().read_bytes(), update)

    def themed_card(self, change=None):
        """A testers' card with one theme that is in the very first start."""
        made = {"head": os.urandom(600_000), "look-night": b"night" * 40}
        where = {}

        def themed(plan):
            at = plan["raw"]
            texts = b" " * 999 + b"\n" + b" " * 31 + b"\n" + b"-" * 8 + b"off" + b"-----"
            where.update(list=at, look=at + 1000, named=at + 1032, first=at + len(texts))
            self.files["card/list"] = texts
            plan["parts"].append(dict(file="list", bytes=len(texts), raw=len(texts), at=at,
                                      sha256=hashlib.sha256(texts).hexdigest()))
            body = gzip.compress(b"night" * 1000, mtime=0)
            self.files["card/night"] = body
            plan["parts"].append(dict(file="night", bytes=len(body), raw=5000, pack="app:night",
                                      sha256=hashlib.sha256(body).hexdigest()))
            plan["parts"].append(dict(file="", bytes=0, raw=700_000, first=True))
            plan["apps"] = {"night": dict(bytes=len(body), entries=[at + 1036], bits=[at + 1037, 0, 1], name="Night",
                                          about="A theme", needs=[], later=0, job=None, menu="1",
                                          lines=["app\tnight\t1\t1.0\t5000\tNIGHT"])}
            files = {}
            for key, raw in made.items():
                packed = gzip.compress(raw, mtime=0)
                self.files[f"card/first-{key}.gz"] = packed
                files[key] = dict(file=f"first-{key}.gz", bytes=len(packed), raw=len(raw),
                                  sha256=hashlib.sha256(packed).hexdigest())
            pieces = [["head", len(made["head"])], ["look-night", len(made["look-night"])], [None, 100]]
            plan.update(list=[at, 1000], look=[at + 1000, 32], raw=at + len(texts) + 5000 + 700_000,
                        first=dict(files=files, looks={"night": dict(pieces=pieces, chain=[],
                                                                      write=[[at + 1032, "4f4b"]])}))
            if change:
                change(plan, at)

        _, _, key = self.encrypted_card(change=themed)
        return key, where, made

    def test_testers_theme_is_in_the_very_first_start(self):
        key, where, made = self.themed_card()
        self.open("#testers=" + key)
        expect(self.page.locator("#soon")).to_contain_text("Development build")
        room = lambda out: out[-700_000:]

        def made_with(link, size):
            self.open(link)
            self.step("ready")
            expect(self.page.locator("#build-fine")).to_contain_text("The card file is " + size)
            self.requests.clear()
            return gzip.decompress(self.make()), [r for r in self.requests if r.startswith("testers/first-")]

        # No theme: the room stays empty and nothing of it is fetched.
        out, fetched = made_with("#p=standard&to=me", "")
        self.assertEqual((room(out), fetched), (bytes(700_000), []))
        self.assertEqual(out[where["named"]:where["named"] + 2], b"--")
        # A theme, then a theme with parts left out: its start is there, and the size counts it.
        for preset in ("standard", "ultra-minimal"):
            out, fetched = made_with(f"#p={preset}&apps=night&look=night&to=me", "606 KB" if preset == "ultra-minimal" else "")
            start = made["head"] + made["look-night"]
            self.assertEqual(room(out), start + bytes(700_000 - len(start)))
            self.assertEqual(sorted(fetched), ["testers/first-head.gz", "testers/first-look-night.gz"])
            self.assertEqual(out[where["look"]:where["look"] + 32], b"night".ljust(31) + b"\n")
            self.assertEqual(out[where["named"]:where["named"] + 2], b"OK")
        self.page.locator("#next").click()
        for _ in range(4):
            self.page.locator("#install-next").click()
        expect(self.page.locator("#install-title")).to_have_text("Turn it on")
        expect(self.page.locator("#install-text")).not_to_contain_text("appears after")

    # The first download of the bootloader source stops halfway, as when the network changes. A range is
    # answered as GitHub Pages does, or not at all where window.deaf is set.
    BROKEN = """(() => { const real = window.fetch;
      window.ranges = [];
      window.fetch = (url, how) => {
        if (String(url) !== "testers/source") return real(url, how);
        const range = how && how.headers && how.headers.Range;
        window.ranges.push(range || "");
        return real(url).then(r => r.arrayBuffer()).then(all => {
          const length = String(all.byteLength);
          if (window.ranges.length === 1) return new Response(new ReadableStream({ start(c) { c.enqueue(new Uint8Array(all, 0, all.byteLength >> 1)); },
            pull(c) { c.error(new TypeError("network changed")); } }), { headers: { "Content-Length": length } });
          if (!range || window.deaf) return new Response(all);
          const at = Number(range.slice(6, -1));
          return new Response(all.slice(at), { status: 206, headers: { "Content-Range": `bytes ${at}-${length - 1}/${length}` } });
        });
      }; })()"""

    def test_the_loader_source_continues_where_it_stopped(self):
        _, _, key = self.encrypted_card()
        self.page.add_init_script(self.BROKEN)
        for deaf in (False, True):
            with self.subTest(deaf=deaf):
                self.open("#testers=" + key)
                self.page.evaluate("deaf => { window.deaf = deaf; window.ranges = []; }", deaf)
                with self.page.expect_download() as event:
                    self.page.locator("[data-k=boot-source]").first.click()
                self.assertEqual(event.value.path().read_bytes(), b"the changed loader")
                half = len(self.files["testers/source"]) >> 1
                self.assertEqual(self.page.evaluate("window.ranges"), ["", f"bytes={half}-"])

    def test_the_fast_sd_card_speed_is_offered_only_by_a_card_that_has_it(self):
        # "off" stands at 1040 without a theme; the theme's first start writes its own at 1045.
        def offer_fast(plan, at):
            plan["fast"] = [[at + 1040, "313530"]]
            look = plan["first"]["looks"]["night"]
            look["write"].append([at + 1045, "6f6666"])
            look["fast"] = [[at + 1045, "313530"]]
        key, where, _ = self.themed_card(change=offer_fast)
        self.open("#testers=" + key)
        self.step("prefs")
        expect(self.key("sd-standard")).to_have_attribute("aria-pressed", "true")
        choice = self.key("sd-fast")
        # Both sides are on the choice itself, before anything is pressed.
        expect(self.key("sd-standard")).to_contain_text("Safe stock speed every OS uses")
        for said in ("Fast (1.8 V), experimental", "24 MB/s \u2192 74 MB/s", "30\u2013\u206040 ms", "~5 ms", "Anbernic turns this mode off",
                     "1 out of 290+ starts", "parts of the board may still use 3.3 V", "3 handhelds"):
            expect(choice).to_contain_text(said)
            expect(choice.get_by_text(said)).to_be_visible()

        def made(link, speed):
            self.open(link)
            self.step("prefs")
            self.key("sd-" + speed).click()
            self.assertEqual("&sd=fast" in self.page.evaluate("localStorage.getItem('birdos-choices')"), speed == "fast")
            self.step("ready")
            warning = self.page.locator("#ready-warn")
            expect(warning).to_contain_text("could damage the card or the handheld") if speed == "fast" else expect(warning).to_be_empty()
            out = gzip.decompress(self.make())
            return out, (out[where["list"] + 1040:][:3], out[where["list"] + 1045:][:3])

        for link, standard_has, fast_has in (("#p=standard&to=me", (b"off", b"---"), (b"150", b"---")),
                                             ("#p=standard&apps=night&look=night&to=me", (b"off", b"off"), (b"off", b"150"))):
            with self.subTest(link):
                standard, there = made(link, "standard")
                self.assertEqual(there, standard_has)
                fast, there = made(link, "fast")
                self.assertEqual(there, fast_has)
                # The three bytes and nothing else.
                differ = [i for i in range(len(standard)) if standard[i] != fast[i]]
                at = where["list"] + (1045 if "look" in link else 1040)
                self.assertTrue(differ and set(differ) <= set(range(at, at + 3)))
                self.assertEqual(len(standard), len(fast))

    def test_a_theme_without_the_fast_speed_is_not_made_fast(self):
        def only_the_card(plan, at):
            plan["fast"] = [[at + 1040, "313530"]]

        def not_off(plan, at):
            plan["fast"] = [[at + 1045, "313530"]]
            plan["first"]["looks"]["night"]["fast"] = [[at + 1045, "313530"]]
        # The card check refuses both cards.
        for change, why in ((only_the_card, "first start of night has no list"), (not_off, 'where "off" is')):
            with self.assertRaisesRegex(SystemExit, why):
                self.themed_card(change=change)
            self.files.clear()
        # And the page makes no standard card instead, should one reach it.
        self.open("")
        said = self.page.evaluate("""async () => {
            try {
                await birdCompose.compose({ schema: 1, packs: {}, parts: [], look: [0, 32], fast: [[0, "313530"]],
                    first: { files: {}, looks: { night: { pieces: [] } } } }, [], { look: "night" }, null, null, true);
                return "made";
            } catch (e) { return e.message; }
        }""")
        self.assertIn("can\u2019t be set on this card", said)

    def test_a_card_without_the_choice_is_made_as_before(self):
        _, _, key = self.encrypted_card()
        self.open("#testers=" + key)
        self.step("prefs")
        expect(self.page.locator("#sd-speed")).to_be_hidden()
        # A link that asks for it changes nothing.
        self.open("#p=standard&sd=fast&to=me")
        self.step("ready")
        expect(self.page.locator("#ready-warn")).to_be_empty()
        self.assertEqual(gzip.decompress(self.make())[:4000], b"base" * 1000)

    def test_a_loader_source_sent_apart_is_named_and_not_put_online(self):
        _, _, key = self.encrypted_card(apart=True)
        self.assertNotIn("testers/source", self.files)
        self.open("#testers=" + key)
        expect(self.page.locator("#soon")).to_contain_text("Development build")
        expect(self.page.get_by_role("button", name="Download the bootloader source")).to_have_count(0)
        self.step("ready")
        expect(self.page.locator("#build-fine")).to_contain_text("birdOS-0.1.0-dev.1-bootloader-source.tar.xz, sent to you with your link")

    def test_the_progress_moves_inside_a_part(self):
        _, _, key = self.encrypted_card()
        self.page.add_init_script(self.SLOW)
        self.open("#testers=" + key)
        self.step("ready")
        # The first part of the card, the base that every card has.
        self.page.evaluate("window.slow = 'testers/000.gz'")
        before = self.page.locator("#progress").evaluate("p => p.value")
        self.key("make").click()
        self.page.wait_for_function("!!window.letGo")
        self.page.wait_for_function("document.getElementById('progress').value > 0")
        half = self.page.locator("#progress").evaluate("p => p.value")
        expect(self.page.locator("#build-fine")).to_contain_text("KB of")
        self.page.evaluate("window.letGo()")
        expect(self.key("get")).to_be_visible()
        self.assertEqual(before, 0)
        self.assertLess(half, 1)
        # Cancel doesn't wait for the rest of a part.
        self.page.evaluate("delete window.letGo")
        self.open("#make-ready")
        self.page.evaluate("window.slow = 'testers/000.gz'")
        self.key("make").click()
        self.page.wait_for_function("!!window.letGo")
        self.key("stop").click()
        self.page.evaluate("window.letGo()")
        expect(self.key("make")).to_be_visible()

    def test_a_wrong_testers_link_says_so(self):
        self.encrypted_card()
        self.open("#testers=" + "A" * 43)
        expect(self.page.locator("#soon")).to_contain_text("This test link doesn\u2019t work any more.")
        self.step("ready")
        expect(self.key("make")).to_have_count(0)

    def republish(self, plan):
        data = json.dumps(plan).encode()
        self.files["card/card.json"] = data
        self.offer["download"]["sha256"] = hashlib.sha256(data).hexdigest()

    def plan(self):
        return json.loads(self.files["card/card.json"])

    def assert_card(self, ids, plan, wanted, hidden=(), tiles=USUAL):
        """Makes the card and compares every byte that a choice writes or leaves alone."""
        parts = [p for p in plan["parts"] if not p.get("pack") or p["pack"] in wanted]
        size = sum(p["bytes"] for p in parts)
        self.assertLess(size, 1_000_000)
        self.step("ready")
        expect(self.page.locator("#build-fine")).to_contain_text(f"The card file is {max(1, (size + 500) // 1000)} KB.")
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
        # An extra brings what it belongs to, also where only the page says so (UNDER in build.js).
        needs = {i: set(c["requires"]) for i, c in choices.items()}
        for extra in ("scummvm-cjk", "scummvm-ultima"):
            needs[extra].add("scummvm")
        rng = random.Random(80)
        cases = [set(), set(choices)] + [{name} for name in choices]
        cases += [{name for name in choices if rng.getrandbits(1)} for _ in range(4)]
        for case in cases:
            with self.subTest(requested=sorted(case)):
                self.open("#p=ultra-minimal&own=1&add=" + ",".join(sorted(case)) + "&to=me")
                selected = set(case)
                while more := {n for i in selected for n in needs[i]} - selected:
                    selected |= more
                self.assertEqual(set(self.picked()), selected)
                self.assert_card(ids, self.plan(), {choices[i]["part"] for i in selected})

    def test_an_emulator_on_every_card_is_shown_and_never_a_choice(self):
        self.open("#p=standard&to=me")
        self.step("games")
        shown = self.page.locator("#included li")
        self.assertGreater(len(self.offer["emulators"]), 40)
        expect(shown).to_have_count(len(self.offer["emulators"]))
        expect(shown.first).to_contain_text(", included")
        expect(self.page.locator("#included input, #included button, #included a")).to_have_count(0)
        # The best known in sight, the rest one press away.
        expect(self.page.locator("#included li:visible")).to_have_count(8)
        expect(self.key("more-included")).to_contain_text(f"Show {len(self.offer['emulators']) - 8} more")
        self.key("more-included").click()
        expect(self.page.locator("#included li:visible")).to_have_count(len(self.offer["emulators"]))
        self.step("start")
        self.key("p-standard").click()
        self.step("games")
        expect(self.page.locator("#included li:visible")).to_have_count(len(self.offer["emulators"]))
        # An old link or a remembered build that left one out has it back.
        self.visit()
        self.open("#p=standard&del=core-gambatte,sys-gb,sys-gbc&to=me")
        self.step("games")
        expect(shown).to_have_count(len(self.offer["emulators"]))
        expect(self.page.locator("#what-list")).not_to_contain_text("switched off")

    def test_every_emulator_a_part(self):
        """The layout that isn't shipped: each emulator adds its own size, and brings RetroArch."""
        self.catalog = every_emulator_a_part(self.catalog)
        self.offer = self.catalog["offer"]
        self.assertEqual(self.offer["emulators"], [])
        ids = self.card()
        self.assertIn("retroarch", ids)
        for wanted, parts in ((["core-gambatte", "psp", "music"], {"core-gambatte", "retroarch", "ppsspp", "mpv"}), (["books"], {"koreader"})):
            self.open("#p=ultra-minimal&to=me")
            for box in self.picked():
                self.key("x-" + box).uncheck()
            for box in wanted:
                self.key("x-" + box).check()
            self.assertCountEqual(self.picked(), wanted)
            expect(self.key("x-retroarch")).to_have_count(0)
            self.assert_card(ids, self.plan(), parts)

    def test_the_home_screen_reaches_the_card(self):
        ids = self.card()
        self.open("#p=standard&to=me")
        self.step("prefs")
        order = lambda: self.page.locator("#tiles li:not(.off) [data-k^=u-]").evaluate_all("e => e.map(i => i.dataset.k.slice(2))")
        usual = order()
        self.assertEqual(" ".join(usual), USUAL)
        self.key("d-play").click()
        self.assertEqual(order(), ["listen", "play", *usual[2:]])
        # One from below comes onto the screen, and what has to stay on it stays.
        spare = self.page.locator("#tiles li.off [data-k^=u-]").first
        name = spare.get_attribute("data-k")[2:]
        spare.click()
        wanted = order()
        self.assertIn(name, wanted)
        self.assertEqual(len(wanted), 9)
        self.assertLessEqual({"manage", "quit"}, set(wanted))
        # Home can also hold fewer or more tiles than nine.
        self.key("t-" + name).click()
        self.assertEqual(order(), [tile for tile in wanted if tile != name])
        self.assertTrue(self.key("t-quit").is_disabled())
        self.key("t-" + name).click()
        wanted = order()
        self.assertEqual(wanted[wanted.index("manage") - 1], name)
        self.key("t-play").click()
        wanted = order()
        self.assertEqual(len(wanted), 8)
        # Rows that an older link hides stay hidden, one that is gone is skipped, and they can all come back.
        hidden = ["menu-manage-controls", "menu-quit-sleep"]
        link = self.mine() + "&hide=menu-gone,menu-manage-controls-tester," + ",".join(hidden) + "&to=me"
        self.visit()
        self.open(link)
        self.step("prefs")
        self.assertEqual(order(), wanted)
        parts = {c["part"] for c in self.offer["choices"] if c["id"] in {"books", "arcade", "psp", "nds", "portmaster", "port-compat"}}
        self.assert_card(ids, self.plan(), parts, hidden, " ".join(wanted))
        self.step("review")
        expect(self.page.locator("#what-list")).to_contain_text("2 menu items hidden")
        self.page.get_by_role("button", name="Show hidden menu items").click()
        self.step("prefs")
        self.page.locator("#tiles-reset").click()
        self.assertEqual(order(), usual)
        self.assertEqual(self.mine(), "#p=standard")

    def test_buttons(self):
        """A layout brings its usual style, the link carries only what differs, and the link reads back."""
        self.open("#p=standard")
        self.step("prefs")
        press = lambda k: self.page.locator(f'[data-k="{k}"]').click()
        press("c-dreamcast")
        self.assertEqual(self.mine(), "#p=standard&buttons=dreamcast")
        press("y-plain")
        self.assertEqual(self.mine(), "#p=standard&buttons=dreamcast&letters=plain")
        expect(self.page.locator("#yes-back")).to_contain_text("bottom button")
        self.open("#make-prefs")
        expect(self.page.locator('[data-k="y-plain"]')).to_have_attribute("aria-pressed", "true")
        press("c-nintendo")
        self.assertEqual(self.mine(), "#p=standard")

    def test_the_handheld_is_not_selected(self):
        self.open("#make-look")
        styles = self.page.evaluate("""() => ["#screen", "#base [data-key=a]", "#base", "#says-text"].map(q =>
            getComputedStyle(document.querySelector(q)).userSelect)""")
        self.assertEqual(styles, ["none"] * 4)
        # Held on the handheld, a selection can't start in the text beside it.
        started = """() => document.querySelector("#make h1").dispatchEvent(new Event("selectstart", { bubbles: true, cancelable: true }))"""
        self.page.locator("#base").dispatch_event("pointerdown")
        self.assertFalse(self.page.evaluate(started))
        self.page.locator("#base").dispatch_event("pointerup")
        self.assertTrue(self.page.evaluate(started))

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
        # A release offers only cleared looks: one the card has and the offer hasn't is nowhere.
        self.open("#p=ultra-minimal&apps=night&look=night&to=me")
        self.step("look")
        self.page.locator("#look-more").click()
        self.page.locator("#look-find").fill("night")
        expect(self.key("l-night")).to_have_count(0)
        self.offer["looks"]["night"] = {}
        self.page.goto("about:blank")
        # A look that this release's card hasn't got is said and left out, never fetched.
        self.open("#p=ultra-minimal&apps=tiny,gone,courser&to=me")
        self.step("review")
        expect(self.page.locator("#guest")).to_contain_text("1 choice in that link is no longer available")
        self.step("apps")
        self.on("a-tiny")
        expect(self.key("a-aweb")).to_have_attribute("aria-pressed", "false")
        self.step("ready")
        expect(self.page.locator("#build-fine")).to_contain_text("Not included in this release yet: Courser.")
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
        self.step("look")
        self.page.locator("#look-more").click()
        self.page.locator("#look-find").fill("night")
        self.key("l-night").click()
        self.step("ready")
        # The file that is there has the earlier choices, so it is offered no more.
        expect(self.key("get")).to_have_count(0)
        expect(self.key("make")).to_have_text("Create the card file again")
        out = gzip.decompress(self.make())
        self.assertEqual(out[at + 1004:at + 1036], b"night".ljust(31) + b"\n")
        self.go("install-fresh-6")
        expect(self.page.locator("#install-text")).to_contain_text("Night appears after you choose Quit, then Shutdown or Restart")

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
        self.open("#p=ultra-minimal&to=me")
        self.step("prefs")
        self.on("s-")
        self.key("s-pt").click()
        self.key("s-es").click()
        self.on("s-es")
        self.requests.clear()
        out = gzip.decompress(self.make())
        self.assertIn("card/es", self.requests)
        self.assertNotIn("card/pt", self.requests)
        self.assertEqual(out[at:at + 16], b"es" + b" " * 13 + b"\n")
        self.assertEqual(out[at + 16:], b"es" * 100 + bytes(200))
        self.assertIn("&lang=es&start=es", self.mine())

    def test_updating_by_copying_takes_the_update_and_the_themes(self):
        self.open("#q-update")
        rows = self.page.locator("#update-files li")
        expect(rows).to_have_count(1)
        expect(rows).to_contain_text("soon")
        self.page.locator("#add-theme").select_option(LIVE)
        expect(rows).to_have_count(2)
        expect(rows.last).to_contain_text("ends in .birdapp")
        self.assertFalse(self.page.locator('#add-theme option[value="artbook"]').count())
        self.key("drop-" + LIVE).click()
        expect(rows).to_have_count(1)
        # A release with its build number: each file by its own name, the chosen themes already there.
        self.card()
        self.offer["download"]["build"] = 21
        self.visit()
        self.open(f"#p=standard&apps={LIVE},{CLIP}&look={LIVE}&to=me")
        self.go("q-update")
        rows = self.page.locator("#update-files li")
        expect(rows).to_have_count(3)
        links = rows.locator("a").evaluate_all("e => e.map(a => a.getAttribute('href').split('/releases/download/v0.1.0-alpha.1-i0000000/')[1])")
        self.assertEqual(links, ["birdOS-0.1.0-alpha.1-i0000000-build21.birdupdate", f"{CLIP}-21.birdapp", f"{LIVE}-21.birdapp"])

    def test_a_damaged_or_missing_part_makes_no_file(self):
        self.card()
        self.open("#p=ultra-minimal&add=psp&to=me")
        compressed = self.make()
        # libarchive reads every gzip member, as Raspberry Pi Imager does.
        if bsdcat := shutil.which("bsdcat"):
            self.assertEqual(subprocess.run([bsdcat], input=compressed, capture_output=True, check=True).stdout, gzip.decompress(compressed))
        else:
            print("skip - libarchive bsdcat is not installed")
        name = "card/" + next(p["file"] for p in self.plan()["parts"] if p.get("pack") == "ppsspp")
        good, self.files[name] = self.files[name], self.files[name][::-1]
        self.open("#send")
        self.key("make").click()
        expect(self.page.locator("#build-fine")).to_contain_text("arrived damaged")
        expect(self.key("get")).to_have_count(0)
        # A dropped connection is tried again before it gives up.
        self.files[name] = None
        before = self.requests.count(name)
        self.key("make").click()
        expect(self.page.locator("#build-fine")).to_contain_text("The connection was lost", timeout=9000)
        self.assertEqual(self.requests.count(name) - before, 3)
        self.assertEqual(len(self.downloads), 1)
        self.files[name] = good
        self.assertEqual(self.make(), compressed)

    def test_no_card_when_the_build_list_is_wrong(self):
        self.card()
        self.files["card/card.json"] += b" "
        self.open("#p=standard&to=me")
        expect(self.page.locator("#build-fine")).to_contain_text("can\u2019t be downloaded right now")
        expect(self.key("again")).to_have_text("Try again")
        expect(self.key("make")).to_have_count(0)


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.testsRun and result.skipped:
        print("SKIP: " + result.skipped[0][1])
        sys.exit(77)
    sys.exit(0 if result.wasSuccessful() else 1)
