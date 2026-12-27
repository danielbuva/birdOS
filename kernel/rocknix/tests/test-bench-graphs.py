#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""tools/bench/chart.py: every graph from one file. Missing is never zero, and a sample says so."""
import contextlib
import copy
import importlib.util
import io
import json
from pathlib import Path
import re
import shutil
import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET

BENCH = Path(__file__).resolve().parents[3] / "tools/bench"
SVG = "{http://www.w3.org/2000/svg}"
spec = importlib.util.spec_from_file_location("chart", BENCH / "chart.py")
chart = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chart)


def row(metric, value, of="ms", **more):
    return dict(metric=metric, value=value, of=of, **more)


def start(*marks):
    names = ("hold", "start_light", "start_first_picture", "start", "start_usable")
    return [row(name, at) for name, at in zip(names, marks) if at is not None]


def bench(sample=False, **systems):
    return {"format": 1, "sample": sample, "systems": [
        {"format": 1, "system": name, "version": "1", "unit": "X", "rows": rows}
        for name, rows in systems.items()]}


def bars(svg):
    """(x, width) of every bar, in drawing order."""
    found = []
    for item in ET.fromstring(svg).iter():
        if item.get("class") != "bar":
            continue
        if item.tag == SVG + "rect":
            found.append((float(item.get("x")), float(item.get("width"))))
        else:
            x, straight, corner = re.match(r"M([\d.]+) [\d.]+h([\d.-]+)q([\d.]+)", item.get("d")).groups()
            found.append((float(x), float(straight) + float(corner)))
    return found


class Graphs(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)
        self.sample = json.loads((BENCH / "bench-sample.json").read_text())

    def load(self, data):
        path = self.root / "bench.json"
        path.write_text(json.dumps(data))
        return chart.load(path)

    def words(self, name, data, theme="light"):
        """What a screen reader gets: every value the pictures show."""
        return " ".join(ET.fromstring(page).find(SVG + "desc").text
                        for page in chart.SETS[name](self.load(data), theme))

    def refuses(self, data, words):
        with self.assertRaises(SystemExit) as stop:
            for pages in chart.SETS.values():
                pages(self.load(data), "light")
        self.assertIn(words, str(stop.exception))

    def test_sample_file(self):
        """Eight systems, five sets, light and dark; each one marked and none too tall or wide."""
        self.assertEqual([s["system"] for s in self.sample["systems"]], list("ABCDEFGH"))
        written = chart.draw_all(self.load(self.sample), self.root / "graphs")
        names = {path.name for path in written}
        for name in chart.SETS:
            self.assertLessEqual({f"{name}-light.svg", f"{name}-dark.svg"}, names)
        for path in written:
            svg = path.read_text()
            page = ET.fromstring(svg)
            self.assertIn("SAMPLE: made-up numbers", svg)
            self.assertLessEqual(int(page.get("height")), chart.TALLEST + 40, path.name)
            for item in page.iter(SVG + "text"):
                self.assertGreaterEqual(float(item.get("font-size")), 30, "too small on a phone")
            for x, width in bars(svg):
                self.assertGreater(width, 0)
                self.assertGreaterEqual(x, chart.PAD)
                self.assertLessEqual(x + width, chart.RIGHT + 1)
            for system in "ABCDEFGH":
                self.assertRegex(page.find(SVG + "desc").text, rf"\b{system}\b")

    def test_few_words(self):
        """The write-up says which handheld and version; the pictures don't."""
        self.sample["systems"][0]["version"] = "9.8.7"
        for theme in chart.THEMES:
            for pages in chart.SETS.values():
                for svg in pages(self.load(self.sample), theme):
                    for words in ("RG34", "unit", "9.8.7", "made-up<"):
                        self.assertNotIn(words, svg)

    def test_real_numbers_are_not_marked(self):
        for pages in chart.SETS.values():
            for svg in pages(self.load(bench(A=start(100, 300, 900, 2000, 2100))), "dark"):
                self.assertNotIn("sample", svg.lower())

    def test_one_sample_marks_everything(self):
        data = bench(A=start(100, 300, 900, 2000, 2100), B=[])
        data["systems"][1]["sample"] = True
        for pages in chart.SETS.values():
            for svg in pages(self.load(data), "light"):
                self.assertIn("SAMPLE", svg)

    def test_start_stages_add_up(self):
        svg, = chart.SETS["start"](self.load(bench(A=start(100, 300, 900, 2000, 2500))), "light")
        found = bars(svg)
        whole = chart.RIGHT - chart.PAD
        for (x, width), (a, b) in zip(found, ((0, 100), (100, 300), (300, 900), (900, 2000), (2000, 2500))):
            self.assertAlmostEqual(x, chart.PAD + whole * a / 2500, delta=.2)
            self.assertAlmostEqual(width, whole * (b - a) / 2500 - 2, delta=.2)
        self.assertEqual(len(found), 5)
        self.assertIn("press to menu reacting 2.50 s", self.words("start", bench(A=start(100, 300, 900, 2000, 2500))))

    def test_start_takes_the_median(self):
        rows = start(100, 300, 900, 2000, 2500) + [row("start_usable", 2600), row("start_usable", 9000)]
        self.assertIn("reacting 2.60 s", self.words("start", bench(A=rows)))

    def test_part_of_a_start_is_not_a_fast_start(self):
        data = bench(Part=start(100, 300, 900, 1000, None), Slow=start(100, 300, 900, 8000, 9000), None_=[])
        words = self.words("start", data)
        self.assertIn("Part: press to menu reacting not measured", words)
        self.assertIn("None_: press to menu reacting not measured", words)
        self.assertLess(words.index("Slow"), words.index("Part"))
        svg, = chart.SETS["start"](self.load(data), "light")
        unknown = [item for item in ET.fromstring(svg).iter() if item.get("class") == "unknown"]
        self.assertEqual(len(unknown), 2)
        for item in unknown:  # open to the far edge, whatever the others took
            self.assertAlmostEqual(float(item.get("x")) + float(item.get("width")), chart.RIGHT, delta=.2)

    def test_longest_known_part_still_shows_its_gap(self):
        svg, = chart.SETS["start"](self.load(bench(Part=start(100, 300, 900, 50000, None),
                                                   Fast=start(100, 300, 900, 1000, 1100))), "light")
        gap, = [item for item in ET.fromstring(svg).iter() if item.get("class") == "unknown"]
        self.assertGreater(float(gap.get("width")), 150)

    def test_missing_mark_in_between(self):
        words = self.words("start", bench(A=start(100, None, 900, 2000, 2500)))
        self.assertIn("Not split: 0.80 s", words)
        self.assertNotIn("To first picture", words)

    def test_menu_that_reacts_before_it_is_full(self):
        data = bench(A=start(100, 300, 900, 2000, 1500))
        self.assertIn("reacting 1.50 s", self.words("start", data))
        svg, = chart.SETS["start"](self.load(data), "light")
        self.assertIn("Full menu: 2.00 s", svg)

    def test_boot_alone(self):
        """Loader, Linux and menu from the marks; the film's times stay out of it."""
        def marks(**more):
            return [row(f"start.stage.{name}", ms) for name, ms in more.items()]
        data = bench(
            Split=start(100, 300, 900, 8000, 9000)
            + marks(first_stage=400, uboot=1000, kernel_read=600, linux=3000, menu=1000),
            Whole=marks(before_linux=1500, linux=2000, menu=500),
            No_menu=marks(before_linux=100, linux=200),
            Half_loader=marks(uboot=100, linux=200, menu=300),
            Unread=marks(first_stage=1, uboot=1, kernel_read=None, linux=2, menu=3),
            None_=start(100, 300, 900, 8000, 9000))
        words = self.words("boot", data)
        self.assertIn("Split: chip reset to menu 6.00 s. Loader: 2.00 s. Linux: 3.00 s. Menu: 1.00 s. "
                      "First stage: 0.40 s. U-Boot: 1.00 s. Kernel read: 0.60 s.", words)
        self.assertIn("Whole: chip reset to menu 4.00 s. Loader: 1.50 s. Linux: 2.00 s. Menu: 0.50 s. "
                      "Loader not split.", words)
        self.assertEqual(words.count("U-Boot"), 1)
        self.assertIn("No_menu: chip reset to menu not measured. Loader: 0.10 s. Linux: 0.20 s. "
                      "Menu: not measured.", words)
        for name in ("Half_loader", "Unread"):
            self.assertRegex(words, f"{name}: chip reset to menu not measured. Linux: [^:]*Menu: [^:]*"
                                    "Loader: not measured.")
        self.assertIn("None_: chip reset to menu not measured.", words)
        self.assertLess(words.index("Split"), words.index("No_menu"))
        svg, = chart.SETS["boot"](self.load(data), "light")
        unknown = [item for item in ET.fromstring(svg).iter() if item.get("class") == "unknown"]
        self.assertEqual(len(unknown), 4)
        for item in unknown:
            self.assertAlmostEqual(float(item.get("x")) + float(item.get("width")), chart.RIGHT, delta=.2)
        self.refuses(bench(A=marks(firmware=5)), "unknown stage")

    def test_split_loader_is_as_long_as_a_whole_one(self):
        def pages(*loader):
            rows = [row(f"start.stage.{name}", ms) for name, ms in (*loader, ("linux", 3000), ("menu", 1000))]
            svg, = chart.SETS["boot"](self.load(bench(A=rows)), "light")
            self.assertIn(">5.50 s<", svg)
            return bars(svg)
        whole = pages(("before_linux", 1500))
        split = pages(("first_stage", 200), ("uboot", 900), ("dtb_early", 100), ("before_linux", 300))
        self.assertEqual((len(whole), len(split)), (3, 6))
        self.assertEqual(whole[1:], split[4:])  # Linux and menu stay where they were
        self.assertAlmostEqual(sum(width + 2 for _, width in split[:4]), whole[0][1] + 2, delta=.5)

    def test_missing_measure_has_words_and_no_bar(self):
        data = bench(A=[row("mem_in_use", 100, "MB")], B=[row("mem_in_use", None, "MB")], C=[])
        words = self.words("memory", data)
        self.assertIn("Memory in use, A: 100 MB.", words)
        for name in "BC":
            self.assertIn(f"Memory in use, {name}: not measured.", words)
        svg, = chart.SETS["memory"](self.load(data), "light")
        self.assertEqual(len(bars(svg)), 1)
        self.assertNotRegex(words, r"\b0(\.0+)? ")

    def test_nothing_measured_at_all(self):
        for name in chart.SETS:
            for svg in chart.SETS[name](self.load(bench(A=[], B=[])), "dark"):
                self.assertEqual(bars(svg), [])
                self.assertIn("not measured", svg)

    def test_very_long_beside_very_short(self):
        game = dict(console="GB", game="g", emulator="e")
        data = bench(Long=[row("game_first", 400000, **game)], Short=[row("game_first", 2, **game)])
        self.assertIn("Short: First time <0.01 s", self.words("games", data))
        svg = chart.SETS["games"](self.load(data), "light")[0]
        short, long = bars(svg)
        self.assertGreaterEqual(short[1], 4)
        self.assertGreater(long[1], 500)

    def test_processor_time_with_clock(self):
        gba = dict(console="GBA", game="g")
        data = bench(
            A=[row("emu_cpu_ms_per_picture", 4.2, emulator="one", **gba),
               row("cpu_khz_mean", 1512000, "kHz", emulator="one", **gba),
               row("emu_cpu_ms_per_picture", 3.1, emulator="two", **gba)],
            B=[row("emu_cpu_ms_per_picture", 5, console="PS", game="h", emulator="three")])
        words = self.words("cpu", data)
        self.assertIn("GBA · g, A with one: 4.2 ms for each picture, processor clock 1.51 GHz.", words)
        self.assertIn("GBA · g, A with two: 3.1 ms for each picture, processor clock not measured.", words)
        self.assertIn("GBA · g, B: not measured for each picture", words)
        self.assertIn("PS · h, B with three: 5.0 ms", words)

    def test_games_and_emulators_are_not_mixed(self):
        data = bench(A=[row("back", 100, console="GB", game="g", emulator="one"),
                        row("back", 300, console="GB", game="g", emulator="two"),
                        row("back", 900, console="GB", game="other", emulator="one")])
        words = self.words("games", data)
        for part in ("GB, g, A (one): 100 ms", "GB, g, A (two): 300 ms", "GB, other, A: 900 ms"):
            self.assertIn(part, words)

    def test_tall_sets_go_on_in_another_picture(self):
        rows = [row("emu_cpu_ms_per_picture", 5, console=f"C{i}", game="g", emulator="e") for i in range(40)]
        pages = chart.SETS["cpu"](self.load(bench(A=rows, B=rows)), "light")
        self.assertGreater(len(pages), 1)
        self.assertIn(f"1 of {len(pages)}<", pages[0])
        said = " ".join(pages)
        for i in range(40):
            self.assertIn(f"C{i} · g", said)

    def test_names_are_only_text(self):
        svg = chart.SETS["start"](self.load(bench(**{"<b> & co": start(1, 2, 3, 4, 5)})), "light")[0]
        self.assertIn("&lt;b&gt; &amp; co", svg)
        ET.fromstring(svg)

    def test_wrong_data_is_refused(self):
        good = bench(A=start(100, 300, 900, 2000, 2500))
        self.refuses(bench(A=[row("back", 0)]), "no row")
        self.refuses(bench(A=[row("back", -1)]), "no row")
        self.refuses(bench(A=[row("back", True)]), "no row")
        self.refuses(bench(A=[row("back", 1.5, "s")]), "not ms")
        self.refuses(bench(A=start(100, 900, 300, 2000, 2500)), "before the mark")
        self.refuses(dict(good, format=2), "format")
        self.refuses({k: v for k, v in good.items() if k != "sample"}, "made-up")
        self.refuses(good["systems"][0], "--join")
        twice = copy.deepcopy(good)
        twice["systems"] *= 2
        self.refuses(twice, "twice")
        mixed = bench(A=[], B=[])
        mixed["systems"][1]["unit"] = "Y"
        self.refuses(mixed, "more than one handheld")

    def test_two_versions_of_one_system(self):
        data = bench(A=[], B=[])
        data["systems"][1].update(system="A", version="2")
        self.assertIn("A 1", self.words("memory", data))
        self.assertIn("A 2", self.words("memory", data))

    def test_join_and_draw(self):
        real = bench(B=start(100, 300, 900, 2000, 2500) + [row("start_chime", 950)])["systems"][0]
        (self.root / "b.json").write_text(json.dumps(real))
        joined, out = self.root / "all.json", self.root / "out"
        chart.main(["--join", str(joined), str(BENCH / "results-example.json"), str(self.root / "b.json")])
        data = json.loads(joined.read_text())
        self.assertEqual([s["system"] for s in data["systems"]], ["Example", "B"])
        self.assertTrue(data["sample"])
        said = io.StringIO()
        with contextlib.redirect_stderr(said), contextlib.redirect_stdout(io.StringIO()):
            chart.main([str(joined), "-o", str(out)])
        self.assertIn("not on any graph: start_chime (B)", said.getvalue())
        self.assertEqual(len(list(out.glob("*.svg"))), 2 * len(chart.SETS))
        chart.main(["--join", str(joined), str(self.root / "b.json")])
        self.assertIs(json.loads(joined.read_text())["sample"], False)

    def test_png(self):
        if importlib.util.find_spec("playwright") is None and not shutil.which("rsvg-convert"):
            print("skip - pictures: neither Playwright nor rsvg-convert")
            return
        out = self.root / "out"
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                chart.main([str(BENCH / "bench-sample.json"), "-o", str(out), "--png"])
        except Exception as error:
            if not type(error).__module__.startswith("playwright"):
                raise
            print("skip - pictures: Playwright has no browser")
            return
        for svg in out.glob("*.svg"):
            head = svg.with_suffix(".png").read_bytes()[:24]
            self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n")
            size = struct.unpack(">II", head[16:])
            page = ET.parse(svg).getroot()
            self.assertEqual(size, (2 * int(page.get("width")), 2 * int(page.get("height"))))


if __name__ == "__main__":
    unittest.main()
