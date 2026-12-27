# SPDX-License-Identifier: GPL-2.0-or-later
"""Fast checks for the readers. The executable also injects faults into real captures."""
import copy
import tempfile
import unittest
from pathlib import Path
from report import exclude_renderer, timing, totals
from run import FIELDS, FRAMES, read_checks, read_counts, read_times, differences


def sample():
    sizes = dict(picture=480 * 272 * 4, ram=32 << 20, vram=2 << 20, sound=704 * 8)
    return "\n".join(f"BIRD_HASH {i} {field} {sizes.get(field, 64)} {i:032x}"
                     for i in FRAMES for field in FIELDS) + "\n" + "\n".join(
                         f"BIRD_PCM {i} 3 1" for i in FRAMES)


class Readers(unittest.TestCase):
    def test_corruption(self):
        original = read_checks(sample())
        for field in FIELDS:
            with self.subTest(field=field):
                changed = copy.deepcopy(original)
                changed[10][field][1] = "a" * 32
                self.assertEqual(differences(original, changed), [(11, field)])

    def test_missing_duplicate_empty(self):
        data = sample()
        for broken in [data.rsplit("\n", 1)[0], data + "\n" + data,
                       data.replace(" 3 1", " 3 0"), data.replace("5632", "0"),
                       data.replace("ram ", "unknown ")]:
            with self.assertRaises(ValueError):
                read_checks(broken)

    def test_timings(self):
        trace = "\n".join(f"BIRD_TIME {i} {1000000 * i} 9" for i in FRAMES)
        rows = read_times(trace)
        self.assertEqual(timing([rows], 0), "8.50 / 16.00 (#16)")
        rows[0][0] = 1000000000
        self.assertEqual(timing([rows], 0, (1,)), "1000.00 / 1000.00 (#1)")
        self.assertEqual(timing([rows], 0, range(2, 17)), "9.00 / 16.00 (#16)")
        with self.assertRaises(ValueError):
            read_times(trace.replace("TIME 15 ", "TIME 16 "))

    def test_thread_totals(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "counts.csv"
            raw = "picture,thread,tid,emu,part,insns,mem_ops,cpu_ns,calls\n"
            for i in FRAMES:
                for part in ("block", "compile", "draw", "vertex", "mix"):
                    raw += f"{i},1,17,1,{part},20,8,100,1\n"
                raw += f"{i},2,23,0,render,60,4,80,1\n"
                raw += f"{i},2,23,0,other,70,6,70,1\n"
                raw += f"{i},3,25,0,voice,15,2,3,1\n"
            path.write_text(raw)
            rows = read_counts(path)
            self.assertEqual(totals(rows, "insns"), [100] * 16)
            self.assertEqual(totals(exclude_renderer(rows, "software"), "insns", False), [245] * 16)
            filtered = exclude_renderer(rows, "gles")
            self.assertEqual(totals(filtered, "insns", False), [115] * 16)
            self.assertEqual(totals(filtered, "insns"), [100] * 16)
            with self.assertRaises(ValueError):
                exclude_renderer(filtered, "gles")
            for broken in (raw.replace("block", "other"), raw + raw.splitlines()[-1] + "\n"):
                path.write_text(broken)
                with self.assertRaises(ValueError):
                    read_counts(path)


if __name__ == "__main__":
    unittest.main()
