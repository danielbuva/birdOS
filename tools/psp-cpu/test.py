# SPDX-License-Identifier: GPL-2.0-or-later
"""Fast checks for the readers. The executable also injects faults into real captures."""
import copy
import configparser
from contextlib import redirect_stdout
from io import StringIO
import json
import runpy
import shlex
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib
from pathlib import Path
from audit import pixels, verify, verify_record
from compare import compare_bytes
from copy_report import read_sites, summarize
from footprint import counts as block_counts
from flow import PATHS, WORDS, compare_timeout, read as read_flow, summary as flow_summary
from interpret import forms, targets
from proof import reconcile
from report import GROUPS, INTERVALS, capture_digest, changes, exclude_renderer, threads, timing, totals
from screens import alpha_fault, check_faults, check_png, compare
from scopes import read as read_scopes, transfer_work
from streams import HEADER as STREAM_HEADER, access_intervals, access_pictures, accesses
from streams import check_decode, check_expansion, check_limits, check_routes, check_scratch
from streams import compare as compare_streams, read as read_streams
import strides
from traffic import COLUMNS, read as read_traffic, summarize as traffic_summary
from run import CONFIG, FIELDS, FRAMES, PARTS, SIZES, check_activity, differences, read_checks, read_counts, read_times, sha
from upstream import signature
from window import SITES, direct_site, order, read_manifest, read_window


def sample():
    sizes = dict(SIZES, ram=32 << 20, sound=704 * 8)
    return "\n".join(f"BIRD_HASH {i} {field} {sizes[field]} {i:032x}"
                     for i in FRAMES for field in FIELDS) + "\n" + "\n".join(
                         f"BIRD_PCM {i} 3 1" for i in FRAMES)


class Readers(unittest.TestCase):
    def test_decoder_guard(self):
        data = b"\x12" * 64
        strides.compare(data, data)
        with self.assertRaisesRegex(ValueError, "mismatch at 63"):
            strides.compare(data, data[:-1])
        with self.assertRaisesRegex(ValueError, "short record"):
            strides.validate(data[:12])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "counts"
            rows = ["picture,emu,part,insns,mem_ops,calls"]
            for i, count in enumerate(strides.CALLS * 4):
                rows.append(f"{i+1},1,vertex,1000000,250000,{count}")
            path.write_text("\n".join(rows))
            base = strides.read_counts(path)
            with redirect_stdout(StringIO()):
                saved = 2 * 32 * strides.CALLS[3]
                strides.report(base, base[:-1] + [(1000000 - saved, 250000)], True)
                with self.assertRaisesRegex(ValueError, "unexpected loop delta"):
                    strides.report(base, base, True)
                with self.assertRaisesRegex(ValueError, "memory operation count changed"):
                    strides.report(base, base[:-1] + [(1000000 - saved, 250001)], True)
            for change in (rows[:-1], rows + rows[-1:], rows[:-1] + [rows[-1].replace("250000", "250001")],
                           rows[:-1] + [rows[-1].replace(",1,vertex", ",0,vertex")]):
                path.write_text("\n".join(change))
                with self.assertRaises(ValueError):
                    strides.read_counts(path)

    def test_access_requires_streams(self):
        enable = Path(__file__).resolve().with_name("enable.sh")
        with tempfile.TemporaryDirectory() as directory:
            tree = Path(directory)
            for name in ("bird-cheevos.h", "bird-psp.h"):
                (tree / name).touch()
            for options, required in ((["--access", "--probe"], "--streams"),
                                      (["--streams", "--access"], "--probe")):
                result = subprocess.run([enable, tree, *options], text=True, capture_output=True)
                self.assertEqual(result.returncode, 2)
                self.assertIn(required, result.stderr)
            self.assertEqual({f.name for f in tree.iterdir()}, {"bird-cheevos.h", "bird-psp.h"})

    def test_driver_sizes(self):
        script = Path(__file__).parent / "profile" / "check-pan.py"
        sizes = runpy.run_path(str(script))["capacities"]
        trial = dict(vertex=[dict(mapped=1, bytes=1120), dict(mapped=0, bytes=2621760)],
                     access=[dict(chunk=1, mapped=1, used=1120, capacity=2 << 20),
                             dict(chunk=2, mapped=0, used=2621760, capacity=4 << 20)])
        self.assertEqual(sizes(trial, True), [2 << 20, 4 << 20])
        old = dict(vertex=trial["vertex"][:1])
        self.assertEqual(sizes(old, False), [2 << 20])
        for data, measured in ((old, True), (trial, False), (dict(vertex=trial["vertex"]), False)):
            with self.assertRaises(ValueError):
                sizes(data, measured)
        for key, n in (("chunk", 1), ("mapped", 1), ("used", 2621761), ("capacity", 2 << 20),
                       ("capacity", (4 << 20) - 1), ("capacity", 1 << 30)):
            changed = copy.deepcopy(trial)
            changed["access"][1][key] = n
            with self.assertRaises(ValueError):
                sizes(changed, True)

    def test_vertex_access(self):
        vertices = [dict(bytes=32, mapped=0, sync=0), dict(bytes=24, mapped=1, sync=0)]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "writes.csv"
            first = ("chunk,mapped,capacity,used,reads,stores,store_bytes,written,tail,"
                     "scratch_reads,scratch_read_bytes,scratch_stores,scratch_store_bytes\n1,0,64,32,1,3,36,32,0,1,8,2,32\n")
            last = "2,1,64,24,0,3,32,24,4,1,4,2,32\n"
            path.write_text(first + last)
            events = accesses(path, vertices)
            self.assertEqual(events[1]["tail"], 4)
            routes = dict(scratch_bytes=64, clear_bytes=52)
            check_scratch(events, routes)
            for key in ("read", "store"):
                field = f"scratch_{key}_bytes"
                bad = [events[0], {**events[1], field: events[1][field] - 1}]
                with self.assertRaisesRegex(ValueError, f"missing scratch {key}s"):
                    check_scratch(bad, routes)
            with self.assertRaises(ValueError):
                accesses(path, [vertices[0], dict(vertices[1], sync=1)])
            for bad in ("", last + last, last.replace("24,0,", "24,1,"), last.replace("24,4", "23,4"),
                        last.replace("24,4", "24,17"), last.replace("64", "27"), last.replace("3,32", "1,32"),
                        last.replace("2,1,64", "2,0,64"), last.replace("24,4", "24"), last.replace("2,1,", "3,1,"),
                        last.replace("1,4,2,32", "1,4,1,32"), last.replace("1,4,2,32", "0,4,2,32")):
                path.write_text(first + bad)
                with self.assertRaises(ValueError):
                    accesses(path, vertices)

    def test_access_pictures(self):
        vertices, rows, writes = [], [], []
        log = ""
        for i in FRAMES:
            for _ in range(2 if i == 12 else 1):
                vertices.append(dict(slot=i % 2))
                rows.append(dict(used=36, scratch_store_bytes=16, scratch_read_bytes=12))
                writes.append(24)
                log += "BIRD_DECODE 24 0\nBIRD_DECODE 16 1\nBIRD_CLEAR 4\n"
            log += f"BIRD_TIME {i} 1 1\n"
        decoder = dict(push_per_chunk=writes)
        result = access_pictures(log, vertices, rows, decoder)
        self.assertEqual([len(group) for group in result], [1] * 11 + [2] + [1] * 4)
        # Keep global totals unchanged. The first two pictures must fail individually.
        for key, message in (("used", "wrong vertex bytes"), ("scratch_read_bytes", "missing scratch reads"),
                             ("scratch_store_bytes", "missing scratch stores")):
            wrong = copy.deepcopy(rows)
            wrong[0][key] -= 1
            wrong[1][key] += 1
            with self.assertRaisesRegex(ValueError, message):
                access_pictures(log, vertices, wrong, decoder)
        wrong = dict(push_per_chunk=[23, 25] + writes[2:])
        with self.assertRaisesRegex(ValueError, "wrong direct writes"):
            access_pictures(log, vertices, rows, wrong)
        with self.assertRaisesRegex(ValueError, "missing vertex slot changes"):
            access_pictures(log, vertices[1:], rows[1:], decoder)
        for bad in (log.replace("BIRD_TIME 1 ", "BIRD_TIME 2 "), log + "BIRD_DECODE 4 1\n",
                    log.split("BIRD_TIME 16 ")[0]):
            with self.assertRaises(ValueError):
                access_pictures(bad, vertices, rows, decoder)

    def test_transformed_intervals(self):
        log = ""
        rows, vertices, writes = [], [], []
        for i in FRAMES:
            for _ in range(2 if i == 12 else 1):
                vertices.append(dict(slot=i % 3))
                writes.append(8 if i == 1 else 4)
                rows.append(dict(used=36, mapped=i != 2, store_bytes=40, scratch_store_bytes=16,
                                 scratch_read_bytes=8))
                log += f"BIRD_DECODE {writes[-1]} 0\nBIRD_DECODE 16 1\nBIRD_CLEAR 4\n"
            log += f"BIRD_TIME {i} 1 1\n"
        decoder = dict(push_per_chunk=writes)
        with self.assertRaisesRegex(ValueError, "wrong vertex bytes"):
            access_pictures(log, vertices, rows, decoder)
        pics = access_pictures(log, vertices, rows, decoder, weighted=False)
        stats = dict(access_intervals(pics, decoder))
        self.assertEqual(stats["1"], dict(used=36, store_bytes=40, scratch_store_bytes=16,
                                         scratch_read_bytes=8, mapped=36, direct_mapped=8))
        self.assertEqual(stats["2-16"], dict(used=576, store_bytes=640, scratch_store_bytes=256,
                                            scratch_read_bytes=128, mapped=540, direct_mapped=60))
        with self.assertRaisesRegex(ValueError, "wrong direct writes"):
            access_pictures(log, vertices, rows, dict(push_per_chunk=[7, 5] + writes[2:]), weighted=False)
        with self.assertRaisesRegex(ValueError, "excess clear"):
            access_pictures(log.replace("CLEAR 4", "CLEAR 17", 1), vertices, rows, decoder, weighted=False)

    def test_decoder_ranges(self):
        packets = [dict(bytes=12, mapped=1), dict(bytes=8, mapped=0)]
        log = ("BIRD_DECODE 4 1\nBIRD_DECODE 8 0\nBIRD_DECODE 8 0\n"
               "BIRD_VERTEX 12 1 8\nBIRD_VERTEX 8 0 8\n")
        self.assertEqual(check_routes(log, packets, True),
                         dict(push_calls=2, scratch_calls=1, scratch_bytes=4, push_bytes=16,
                              clear_calls=0, clear_bytes=0, mapped_bytes=8, push_per_chunk=[8, 8]))
        cleared = "BIRD_DECODE 32 1\nBIRD_CLEAR 32\n" + log
        self.assertEqual(check_routes(cleared, packets, True)["clear_bytes"], 32)
        off = "BIRD_DECODE 20 1\nBIRD_VERTEX 12 1 0\nBIRD_VERTEX 8 0 0\n"
        self.assertEqual(check_routes(off, packets, True)["push_bytes"], 0)
        direct = check_routes(log, packets, True)
        local = dict(direct, mapped_bytes=0)
        check_decode(check_routes(off, packets, True), "off", None, True)
        check_decode(direct, "on", None, True)
        check_decode(local, "on", None, False)
        check_decode(local, "failed", direct, True)
        check_decode(direct, "alternate", direct, True)
        for trial, label in [(direct, "off"), (local, "on"), (direct, "failed"),
                             (dict(direct, push_bytes=0), "on"), (local, "alternate"),
                             (dict(local, push_per_chunk=[6, 10]), "failed")]:
            with self.assertRaises(ValueError):
                check_decode(trial, label, direct, True)
        for bad in ("", log + "BIRD_DECODE 8 0", log + "BIRD_VERTEX 8 0 0",
                    log + "BIRD_CLEAR 5", log + "BIRD_CLEAR 2", log + "BIRD_CLEAR 0",
                    log.replace("12 1 8", "12 0 8"), log.replace("12 1 8", "12 1 13"),
                    log.replace("4 1", "5 1"), log.replace("8 0", "8 2"), log.replace("8 0 8", "8 0 7")):
            with self.assertRaises(ValueError):
                check_routes(bad, packets, True)

    def test_streams(self):
        vertex = STREAM_HEADER.pack(0x8892, 0, 0, 0, 4) + b"abcd"
        mapped = STREAM_HEADER.pack(0x8892, 0, 0, 1, 4) + b"abcd"
        indices = STREAM_HEADER.pack(0x8893, 0, 0, 0, 6) + b"123456"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "uploads"

            def read(payload):
                path.write_bytes(payload)
                return read_streams(path)

            ref = read(vertex + indices)
            match = compare_streams(ref, read(indices + mapped))
            self.assertEqual(match["vertex"][0]["bytes"], 4)
            self.assertEqual(match["vertex"][0]["mapped"], 1)
            self.assertEqual(match["index"][0]["bytes"], 6)
            for bad in (indices, vertex[:-1], b"x", vertex + indices[:-1],
                        STREAM_HEADER.pack(0x8892, 0, 2, 1, 4) + b"abcd",
                        STREAM_HEADER.pack(0x8892, 0, 0, 2, 4) + b"abcd",
                        STREAM_HEADER.pack(0x8892, 0, 0, 1, 0),
                        STREAM_HEADER.pack(0x8891, 0, 0, 0, 4) + b"abcd"):
                with self.assertRaises(ValueError):
                    read(bad)
            for bad in (vertex, vertex + indices + vertex, mapped[:-1] + b"e" + indices,
                        vertex + indices[:-1] + b"7", STREAM_HEADER.pack(0x8892, 1, 0, 1, 4) + b"abcd" + indices,
                        STREAM_HEADER.pack(0x8892, 0, 1, 1, 4) + b"abcd" + indices):
                with self.assertRaises(ValueError):
                    compare_streams(ref, read(bad))

    def test_flow(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "flow.csv"
            raw = ",".join(PATHS + WORDS) + "\n" + "".join(
                f"{i},12,4,3,1,2,0,1,3,1,2,2,1,1,0,1,2," + ",".join(["0"] * 63) + "\n" for i in FRAMES)
            path.write_text(raw)
            rows = read_flow(path)
            self.assertEqual(flow_summary(rows, INTERVALS[1])["middle"], 30)
            self.assertEqual(flow_summary(rows, INTERVALS[1])["c16_stub"], 15)
            self.assertEqual(flow_summary(rows, INTERVALS[0])["load0"], 2)
            for change in (raw.replace("12,4", "8,4"), raw.replace("3,1,2,0", "3,1,3,0"),
                           raw.replace("3,1,2,2", "3,2,2,2"), raw.replace("12,4", "12,2"),
                           raw.replace("2,1,1,0,1,2", "2,1,1,0,1,5"),
                           raw.replace("2,1,1,0,1,2", "2,1,1,1,1,2"), raw + raw.splitlines()[1] + "\n"):
                path.write_text(change)
                with self.assertRaises(ValueError):
                    read_flow(path)

    def test_timeout(self):
        # Three linked checks, two lookups, one expired indirect exit.
        before = dict(t25=6, checked=3, t25_jump=4, t25_next=2,
                      c16=2, c16_jump=1, c16_next=1, store1=2)
        after = dict(before, t25_jump=3, t25_next=3)
        self.assertEqual(compare_timeout([before], [after]), [1])
        for bad in (dict(after, t25_jump=4, t25_next=2), dict(after, t25_jump=2),
                    dict(after, store1=1), dict(after, c16_next=0), dict(after, checked=4)):
            with self.assertRaises(ValueError):
                compare_timeout([before], [bad])
        for change in (dict(checked=5), dict(t25_jump=6, t25_next=0), dict(c16_next=0)):
            with self.assertRaises(ValueError):
                compare_timeout([dict(before, **change)], [dict(after, **change)])
        with self.assertRaises(ValueError):
            compare_timeout([before], [])

    def test_scopes(self):
        header = "picture,part,parent,calls,bytes,instructions,memory,cpu_ns"
        records = [f"{i},{part},other,1,0,6,3,5" for i in FRAMES for part in ("vs", "fs", "run", "state")]
        child = "1,xxh3,vs,2,16,4,2,3"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scopes.csv"

            def read(lines, load="draws"):
                path.write_text("\n".join([header, *lines]))
                return read_scopes(path, load)

            self.assertEqual(read(records + [child])[-1]["bytes"], 16)
            for malformed in (records[1:], records + [child, child], records + [child.replace(",16,", ",12,")],
                              records + [child.replace(",vs,", ",swap,")], records + ["1,run,vs,1,0,1,2,3"]):
                with self.assertRaises(ValueError):
                    read(malformed)
            for load in ("textures", "geometry", "transfer"):
                with self.assertRaises(ValueError):
                    read(records, load)
            copies = [f"{i},transfer,run,8,0,75,16,10" for i in FRAMES]
            flush = [f"{i},flush,run,1,0,8,4,6" for i in FRAMES]
            read(records + copies + flush, "transfer")
            with self.assertRaises(ValueError):
                read(records + copies[:-1] + flush, "transfer")

    def test_transfer_stack(self):
        # The two immediate children consume 35 and 10 instructions.
        # Pending notifications and map updates are already in the 35.
        events = [("run", "other", 1, 95), ("vs", "run", 1, 2), ("fs", "run", 1, 2),
                  ("state", "run", 1, 2), ("flush", "run", 1, 2),
                  ("transfer", "run", 8, 75), ("tag", "transfer", 2, 35),
                  ("notify", "transfer", 6, 10), ("pending", "tag", 2, 30),
                  ("mark", "pending", 4, 17), ("heads", "mark", 2, 9)]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scopes.csv"
            header = "picture,part,parent,calls,bytes,instructions,memory,cpu_ns\n"
            data = "".join(f"{i},{k},{parent},{n},0,{work},{work // 2},12\n"
                           for i in FRAMES for k, parent, n, work in events)
            path.write_text(header + data)
            rows = read_scopes(path, "transfer", True)
            self.assertEqual(transfer_work(rows), [dict(instructions=30, memory=15)] * 16)
            for a, b in (("tag,transfer,2", "tag,transfer,1"), ("notify,transfer,6", "notify,transfer,7"),
                         ("heads,mark,", "heads,pending,"), ("0,30,15", "0,36,15"),
                         ("0,9,4", "0,9,9"), ("0,75,37", "0,44,37")):
                path.write_text(header + data.replace(a, b, 1))
                with self.assertRaises(ValueError):
                    read_scopes(path, "transfer", True)

    def test_external_state(self):
        original = read_checks(sample())
        rows = [f"{i} {k} {original[i-1][k][0]} {i:032x}" + (f" {i+1:032x}" if i == 3 else "")
                for i in FRAMES for k in FIELDS]
        raw = "\n".join(rows)
        self.assertEqual(set(verify(raw, original)), set(FIELDS))
        for bad in (raw + "\n" + rows[0], "\n".join(rows[1:]), raw.replace(f"{1:032x}", f"{2:032x}", 1),
                    raw.replace(f"{3:032x} {4:032x}", f"{3:032x} {3:032x}", 1),
                    raw.replace("3 ram", "3 picture", 1), raw.replace("scratch 16384", "scratch 16383", 1)):
            with self.assertRaises(ValueError):
                verify(bad, original)

    def test_headless_bitmap(self):
        data = bytearray(54 + 512 * 272 * 4)
        data[:2] = b"BM"
        struct.pack_into("<IIiiHHI", data, 10, 54, 40, 512, 272, 1, 32, 0)
        data[54:58] = b"abcd"
        data[-132:-128] = b"efgh"
        data[-128:] = b"x" * 128
        visible = pixels(data)
        self.assertEqual(len(visible), 480 * 272 * 4)
        self.assertNotIn(b"x", visible)
        self.assertEqual(visible[479*4:480*4], b"gfeh")
        self.assertEqual(visible[-480*4:-479*4], b"cbad")
        for bad in (data[:-1], b"ZZ" + data[2:], data + b"x"):
            with self.assertRaises(ValueError):
                pixels(bad)

    def test_audit_binding(self):
        samples = read_checks(sample())
        results = {"skin": {"ref": (dict(check=samples, inputs=dict(graphics="gles")), [])}}
        fields = [f"{i} {k} {samples[i-1][k][0]} {i:032x}" + (f" {i+1:032x}" if i == 3 else "")
                  for i in FRAMES for k in FIELDS]
        raw = "\n".join(fields)
        record = dict(binary="test", graphics="gles", reference=capture_digest(results),
                      faults={"skin": verify(raw, samples)})
        with tempfile.TemporaryDirectory() as tmp, patch("audit.collect", return_value=results):
            folder = Path(tmp)
            path = folder / "audit.json"
            (folder / "skin.txt").write_text(raw)
            path.write_text(json.dumps(record))
            self.assertEqual(len(verify_record(folder, "test", Path("ref"), ["skin"])), 64)
            for changes in (dict(binary="another"), dict(graphics="software"), dict(reference="changed"),
                            dict(faults={}), dict(faults={"skin": {}})):
                path.write_text(json.dumps({**record, **changes}))
                with self.assertRaises(ValueError):
                    verify_record(folder, "test", Path("ref"), ["skin"])

    def test_comparison_totals(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            data = sample()
            frames = read_checks(data)
            total = sum(r[k][0] for r in frames for k in FIELDS)
            elf = folder / "integer.elf"
            elf.write_bytes(b"one")
            inputs = dict(elf=sha(elf), graphics="gles", config=sha(CONFIG))
            results = {"integer": {"ref": (dict(inputs=inputs, check=frames), [])}}
            raw = "\n".join(f"{i} {k} {frames[i-1][k][0]} {i:032x}" + (f" {99:032x}" if i == 3 else "")
                            for i in FRAMES for k in FIELDS)
            audits = [folder / name for name in ("a", "b")]
            for path in audits:
                path.mkdir()
                record = dict(binary=path.name, plugin="plugin", graphics="gles",
                              reference=capture_digest(results), faults={"integer": verify(raw, frames)})
                (path / "audit.json").write_text(json.dumps(record))
                (path / "integer.txt").write_text(raw)
            for label in ("off", "on", *FIELDS):
                line = f"BIRD_HASH 3 {label} "
                log = "\n".join(s.replace(f"{3:032x}", f"{99:032x}") if s.startswith(line) else s
                                for s in data.splitlines())
                (folder / f"integer-{label}.log").write_text(log)
            match = dict(binaries=["x", "y"], graphics="gles", faults=list(FIELDS), bytes={"integer": total})
            group = (folder, Path("ref"), folder, *audits)

            def check(groups=(group,), **changes):
                (folder / "matched.json").write_text(json.dumps({**match, **changes}))
                with patch("proof.collect", return_value=results), patch("audit.collect", return_value=results):
                    return reconcile(groups, ["x", "y"], ["a", "b"], "plugin")

            keys, lengths, faults = check()
            self.assertEqual((keys, sum(lengths.values()), faults), ({("gles", sha(elf))}, total, 10))
            with self.assertRaisesRegex(ValueError, "duplicate ELF"):
                check([group, group])
            for changes in (dict(binaries=["y", "x"]), dict(graphics="software"), dict(faults=[]),
                            dict(bytes={"integer": total - 1})):
                with self.assertRaises(ValueError):
                    check(**changes)
            (folder / "integer-ram.log").write_text(data)
            with self.assertRaisesRegex(ValueError, "wrong injected fault"):
                check()
            (folder / "integer-on.log").write_text(data.replace(f"{1:032x}", f"{17:032x}", 1))
            with self.assertRaisesRegex(ValueError, "wrong capture"):
                check()
            elf.write_bytes(b"two")
            with self.assertRaisesRegex(ValueError, "different inputs"):
                check()

    def test_code_regions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trace.csv"
            header = "region,offset,count,first,later,b,tbz,br,mov\n"
            # Split a translated path at a 64-byte boundary. Revisiting
            # the suffix must not count the same instruction bytes twice.
            raw = "0,60,2,1,15,1,0,0,1\n0,64,1,8,0,1,0,0,0\n1,64,1,0,2,0,0,1,0\n"
            path.write_text(header + raw)
            self.assertEqual(list(block_counts(path)), [(10, 8, 2, 1, 9, 0, 0, 1),
                                                        (32, 12, 3, 2, 15, 0, 2, 15)])
            for bad in ("", raw.replace("60,", "61,"), raw.replace("2,1,15", "1,1,15")):
                path.write_text(header + bad)
                with self.assertRaises(ValueError):
                    list(block_counts(path))

    def test_fixed_helpers(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixed.csv"
            trace = ("fixed,offset,count,first,later,b,tbz,br,mov,context,wide,relative,call\n"
                     "0,0,4,1,15,1,0,0,0,1,0,0,1\n")
            path.write_text(trace)
            self.assertEqual(list(block_counts(path, fixed=True))[1], (60, 16, 1, 1, 15, 0, 0, 0))
            self.assertEqual(list(block_counts(path, arguments=True, fixed=True))[0], (4, 16, 1, 1, 1, 0, 0, 1))
            with self.assertRaises(ValueError):
                list(block_counts(path))
            path.write_text(trace.replace("fixed", "region"))
            with self.assertRaises(ValueError):
                list(block_counts(path, fixed=True))

    def test_call_sites(self):
        for site, (parent, target, calls, _) in SITES.items():
            line = f"  123abc:\t9405173f \tbl\t321980 <{target}>\n"
            with patch("window.subprocess.check_output", return_value=line) as listing:
                self.assertEqual(direct_site("exe", "test-", site), f",site=123abc:{calls}")
                self.assertIn("--disassemble=" + parent, listing.call_args.args[0])
                for wrong in ("", line + line, line.replace(target, parent), line.replace("bl\t", "b\t")):
                    listing.return_value = wrong
                    with self.assertRaises(ValueError):
                        direct_site("exe", "test-", site)

    def test_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "frames.csv"
            header = "picture,instructions,memory,cpu_ns,wall_ns\n"
            for mode, sample, expected in (("count", "4,1,0,0", [4, 1]), ("time", "0,0,10,20", [10, 20])):
                raw = header + "".join(f"{i},{sample}\n" for i in FRAMES)
                path.write_text(raw)
                self.assertEqual(read_window(path, mode), [expected] * 16)
                for broken in (raw.replace("16,", "15,"), raw.replace(sample, "4,1,10,20"),
                               raw.replace(sample, "0,0,0,0"), raw + f"17,{sample}\n"):
                    path.write_text(broken)
                    with self.assertRaises(ValueError):
                        read_window(path, mode)

    def test_interpreter_calls(self):
        counts = [(100000, 1000)] * 16
        rows = [f"BIRD_INTERPRET {i} 0 0 {28672 if i == 12 else 14336} 0" for i in FRAMES]
        log = "\n".join(rows)
        self.assertEqual(forms(log, counts, False, "vector")[11], (0, 0, 28672, 0))
        page = log.replace(" 0 0 14336", " 0 14336 0")
        self.assertEqual(forms(page, counts, True, "vector")[0], (0, 14336, 0, 0))
        mixed = log.replace(" 0 0 14336 0", " 4 0 14331 1")
        self.assertEqual(forms(mixed, counts, False, "vector")[0], (4, 0, 14331, 1))
        with self.assertRaisesRegex(ValueError, "unaligned"):
            forms(page, counts, False, "vector")
        for bad in (log.replace("28672", "28673"), log.replace("14336", "-1"),
                    log.replace(" 12 ", " 11 "), "\n".join(rows[:-1]), log + "\n" + rows[-1]):
            with self.assertRaises(ValueError):
                forms(bad, counts, False, "vector")
        with self.assertRaisesRegex(ValueError, "impossible"):
            forms(log, [(85999, 1000)] * 16, False, "vector")

    def test_interpreter_symbols(self):
        listing = ("100 8 T _start\n200 4 T _Z21sceDisplaySetFramebufP9MIPSStatejiii\n"
                   "1000 8 T _Z23MIPSInterpretTrampolinejP9MIPSState\n")
        with patch("interpret.subprocess.check_output", return_value=listing) as symbols:
            self.assertEqual(targets("binary", "", True), [256, 512, 4096])
            for wrong in (listing * 2, listing.replace("1000 8 T", "1000 8 D"), listing + "birdSamples"):
                symbols.return_value = wrong
                with self.assertRaises(ValueError):
                    targets("binary", "", True)

    def test_window_pairs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            info = dict(repeat=2, loads={"calls": {}}, traces={})
            record = root / "window.json"
            for label in ("off", "on"):
                for tag in ("count", "time0", "time1"):
                    sample = "4,1,0,0" if tag == "count" else "0,0,10,20"
                    path = root / f"calls-{label}-{tag}.csv"
                    path.write_text("picture,instructions,memory,cpu_ns,wall_ns\n" +
                                    "".join(f"{i},{sample}\n" for i in FRAMES))
                    info["traces"][path.name] = sha(path)
            record.write_text(json.dumps(info))
            self.assertEqual(read_manifest(root), info)
            for tag, old, new in (("count", ",4,", ",5,"), ("time1", ",20", ",21")):
                path = root / f"calls-on-{tag}.csv"
                raw = path.read_text()
                path.write_text(raw.replace(old, new, 1))
                read_window(path, "count" if tag == "count" else "time")
                with self.assertRaisesRegex(ValueError, "changed window trace " + path.name):
                    read_manifest(root)
                path.write_text(raw)
            del info["traces"]["calls-on-time1.csv"]
            record.write_text(json.dumps(info))
            with self.assertRaisesRegex(ValueError, "wrong set of window traces"):
                read_manifest(root)

    def test_window_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            ab, ba = Path(tmp) / "first", Path(tmp) / "second"
            for folder, flip in ((ab, False), (ba, True)):
                folder.mkdir()
                info = dict(repeat=2, plugin="same", loads={"calls": dict(inputs={"elf": "input"}, captures=[])},
                            binaries={}, audits={}, traces={})
                for label in ("off", "on"):
                    candidate = (label == "on") != flip
                    build = "candidate" if candidate else "control"
                    info["binaries"][label] = "binary-" + build
                    info["audits"][label] = "audit-" + build
                    info["loads"]["calls"]["captures"].append("capture-" + build)
                    # Same CPU costs in each order, distinct wall times.
                    for tag, later in (("count", 0), ("time0", 2), ("time1", 5)):
                        if tag == "count":
                            samples = ["4,1,0,0"] * 16
                        else:
                            times = [7] + [later] * 15 if candidate else [4] * 16
                            samples = [f"0,0,{ms * 1000000},{10000000 + flip}" for ms in times]
                        path = folder / f"calls-{label}-{tag}.csv"
                        path.write_text("picture,instructions,memory,cpu_ns,wall_ns\n" +
                                        "".join(f"{i},{row}\n" for i, row in zip(FRAMES, samples)))
                        info["traces"][path.name] = sha(path)
                (folder / "window.json").write_text(json.dumps(info))
            text = StringIO()
            with redirect_stdout(text):
                order(ab, ba)
            for sequence in ("ABBA", "BAAB"):
                self.assertIn(f"| {sequence} | 1 | 4.00 → 7.00 | 0/2 | 0/2 | +3.00 / +3.00 |", text.getvalue())
                self.assertIn(f"| {sequence} | 2–16 | 4.00 → 3.50 | 1/2 | 15/30 | -2.00 / +1.00 |", text.getvalue())
            with self.assertRaisesRegex(ValueError, "second measurement"):
                order(ab, ab)
            for key, message in (("binaries", "binaries"), ("audits", "audits"), ("captures", "captures"),
                                 ("inputs", "inputs"), ("plugin", "protocol"), ("traces", "audited"),
                                 ("copy", "reused timing")):
                bad = copy.deepcopy(info)
                if key in ("binaries", "audits"):
                    bad[key]["on"] = bad[key]["off"]
                elif key == "captures":
                    bad["loads"]["calls"][key].reverse()
                elif key == "inputs":
                    bad["loads"]["calls"][key]["elf"] = "other"
                elif key == "plugin":
                    bad[key] = "other"
                elif key == "copy":
                    path = ba / "calls-on-time1.csv"
                    path.write_bytes((ab / "calls-off-time1.csv").read_bytes())
                    bad["traces"][path.name] = sha(path)
                else:
                    del bad[key]
                (ba / "window.json").write_text(json.dumps(bad))
                with self.assertRaisesRegex(ValueError, message):
                    order(ab, ba)

    def test_build_flags(self):
        source = "Arm64IRJit.cpp"
        flags = "c++ -O2 -mcpu=cortex-a53 -DNDEBUG -DUSING_GLES2 -ffp-contract=off"
        with tempfile.TemporaryDirectory() as directory:
            for bad, failure in (("", "missing translation units"), (" -mcpu=other", "unexpected provider"),
                                 (" -O3", "unexpected provider"), (" -ffast-math", "unsafe FP"),
                                 (" -ffp-contract=fast", "disable FP contraction")):
                path = Path(directory) / "compile_commands.json"
                path.write_text(json.dumps([{"file": source, "command": flags + bad}]))
                check = subprocess.run([sys.executable, "-B", CONFIG.with_name("check-build.py"), directory],
                                       text=True, capture_output=True)
                self.assertNotEqual(check.returncode, 0)
                self.assertIn(failure, check.stderr)

    def test_provider_recipe(self):
        # Keep the order of every patch and copied header in the provider.
        # Only the lab reverses the joined patch to form its off control.
        lab = CONFIG.parent
        recipe = (lab.parent / "system/providers.sh").read_text().splitlines()
        steps = []
        for line in recipe[recipe.index("    cd ppsspp") + 1:]:
            if not line.strip().startswith(("cp ", "git apply ")):
                break
            steps.append(shlex.split(line.replace("/recipe/", "$recipe/").replace("$CHEEVOS", "$ach")))
        prepare = (lab / "prepare.sh").read_text().splitlines()
        actual = [shlex.split(line) for line in prepare if line.startswith(("cp ", "git apply "))]
        self.assertEqual(actual, steps + [["git", "apply", "--reverse", "$recipe/psp-speed.patch"]])

    def test_build_headers(self):
        verify = runpy.run_path(str(CONFIG.with_name("check-build.py")))["check_headers"]
        root = CONFIG.resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            build = Path(directory).resolve()
            tree = build / "prepared source"
            tree.mkdir()
            cache = build / "CMakeCache.txt"
            cache.write_text("CMAKE_HOME_DIRECTORY:INTERNAL=" + str(tree) + "\n")
            for name in ("save", "close", "psp", "psp-job", "psp-frames", "psp-write", "psp-resume", "pick"):
                path = tree / f"bird-{name}.h"
                path.write_bytes((root / "tools/system" / path.name).read_bytes())
            ach = root / "apps/achievements"
            (tree / "bird-cheevos.h").write_bytes((ach / "emulator/bird-cheevos.h").read_bytes())
            (tree / "bird-cheevos-store.h").write_bytes((ach / "store.h").read_bytes())
            verify(build)
            for path in tree.iterdir():
                original = path.read_bytes()
                path.write_bytes(bytes([original[0] ^ 1]) + original[1:])
                with self.assertRaisesRegex(SystemExit, path.name):
                    verify(build)
                path.write_bytes(original)
            (tree / "bird-save.h").unlink()
            with self.assertRaisesRegex(SystemExit, "missing provider header bird-save.h"):
                verify(build)
            cache.write_text("")
            with self.assertRaisesRegex(SystemExit, "source directory"):
                verify(build)

    def test_screenshots(self):
        def chunk(name, data):
            return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

        def screenshot(alpha):
            rows = bytearray((512 * 4 + 1) * 272)
            rows[4] = alpha
            header = bytes.fromhex("00000200 00000110 08 06 00 00 00")
            return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
                    chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))

        before, after = screenshot(255), screenshot(254)
        check_png(before)
        check_png(after)
        compare({"case": before}, {"case": before})
        encoded, changed = alpha_fault(before)
        raw = check_png(before)
        self.assertEqual(check_png(encoded), raw)
        self.assertEqual(check_png(changed), raw[:-1] + bytes([raw[-1] ^ 128]))
        check_faults({"case": before})
        with self.assertRaises(ValueError):
            compare({"case": before}, {"case": after})
        for bad in (before[:-1], before.replace(b"IDAT", b"IEND"), before[:16]):
            with self.assertRaises(ValueError):
                check_png(bad)

    def test_copies(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "calls.csv"
            raw = "picture,site,function,calls,bytes,largest\n" + "".join(
                f"{i},a0,memcpy,2,96,64\n{i},a4,memcpy,1,32,32\n" for i in FRAMES)
            path.write_text(raw)
            rows = read_sites(path)
            symbols = dict(a0="draw", a4="draw")
            for interval in INTERVALS:
                n = len(interval)
                self.assertEqual(summarize(rows, symbols, interval), [(("memcpy", "draw"), [3*n, 128*n, 64])])
            for change in (raw.replace("96,64", "96,16"), raw.replace("a4", "a0"),
                           raw.replace("a4", "a5"), raw.replace("memcpy", "other")):
                path.write_text(change)
                with self.assertRaises(ValueError):
                    read_sites(path)

    def test_libc_traffic(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "traffic.csv"
            raw = ",".join(COLUMNS) + "\n" + "".join(
                f"{i},8,emu,1,a0,10,2,20000,17000,1,17000,5000\n"
                f"{i},0,render,1,a0,0,1,80,80,0,0,10\n" for i in FRAMES)
            path.write_text(raw)
            rows = read_traffic(path)
            result = dict(traffic_summary(rows, {"0": "outside", "10": "draw"}, INTERVALS[1]))
            self.assertEqual(result[8, "emu", "memcpy", "draw"], [30, 300000, 17000, 15, 255000, 75000])
            self.assertEqual(result[0, "render", "memcpy", "outside"], [15, 1200, 80, 0, 0, 150])
            for invalid in (raw.replace("80,0,0", "80,1,80"), raw.replace("a0,10", "a4,10", 1),
                            raw.replace(",0,render", ",8,render"), raw.replace("1,a0,0", "3,a0,0"),
                            raw.replace("20000", "16000"), raw + raw.splitlines()[1] + "\n",
                            raw.replace(",a0,10", ",a0,11"), "\n".join(raw.splitlines()[:-2])):
                path.write_text(invalid)
                with self.assertRaises(ValueError):
                    read_traffic(path)

    def test_switches_default_off(self):
        enable = CONFIG.with_name("enable.sh")
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder)
            for marker in ("bird-cheevos.h", "bird-psp.h"):
                (src / marker).touch()
            before = sorted(src.iterdir())
            for options, expected in [((), 0), (("--callouts",), 2), (("--work",), 2),
                                      (("--bytes",), 2), (("--traffic",), 2), (("--streams",), 2),
                                      (("--routes",), 2), (("--probe", "--routes"), 2), (("--unknown",), 2)]:
                outcome = subprocess.run([enable, src, *options], capture_output=True, text=True)
                self.assertEqual(outcome.returncode, expected, outcome.stderr)
                self.assertEqual(sorted(src.iterdir()), before)

    def test_readback_only(self):
        config = configparser.ConfigParser()
        config.optionxform = str
        config.read(CONFIG)
        self.assertEqual(config.sections(), ["Graphics"])
        self.assertEqual(dict(config["Graphics"]), {"SkipGPUReadbackMode": "1"})

    def test_mixed_voices(self):
        calls = dict(sas=1, voice=32, vag=16, flush=1)
        rows = [dict(picture=i, part=k, calls=n) for i in FRAMES for k, n in calls.items()]
        check_activity(rows, "sas", "gles", 16)
        with self.assertRaises(ValueError):
            check_activity(rows, "sas", "gles")
        for wrong in (0, 15, 17, 32):
            rows[-2]["calls"] = wrong
            with self.assertRaises(ValueError):
                check_activity(rows, "sas", "gles", 16)
        basic = [row for row in rows if row["part"] in ("sas", "voice")]
        check_activity(basic, "sas", "software", 16)
        with self.assertRaises(ValueError):
            check_activity(basic, "sas", "software", 16, expect_decoder=True)

    def test_weighted_strips(self):
        rows = [dict(picture=i, part=k, calls=36 if i == 12 else 24)
                for k in ("vertex", "submit") for i in FRAMES]
        check_activity(rows, "upload", "gles")
        for row in rows:
            row["calls"] -= 1
            with self.assertRaises(ValueError):
                check_activity(rows, "upload", "gles")
            row["calls"] += 1

    def test_expansion(self):
        log = "BIRD_EXPANDED\n"
        old = dict(used=160, scratch_reads=12, scratch_stores=20,
                   scratch_read_bytes=160, scratch_store_bytes=220)
        new = dict(used=160, reads=0, store_bytes=160, tail=0, scratch_reads=0, scratch_stores=0,
                   scratch_read_bytes=0, scratch_store_bytes=0)
        check_expansion(log, [old], False)
        check_expansion(log, [new], True)
        for rows, direct in (([old, new], False), ([new, old], True), ([], True)):
            with self.assertRaises(ValueError):
                check_expansion(log, rows, direct)
        with self.assertRaisesRegex(ValueError, "missing expansion probe"):
            check_expansion("", [new], True)
        for field, value, why in (("reads", 1, "reading expanded output"), ("tail", 4, "extra rectangle store"),
                                  ("store_bytes", 164, "extra rectangle store")):
            with self.assertRaisesRegex(ValueError, why):
                check_expansion(log, [{**new, field: value}, new], True)

    def test_sprite_batches(self):
        rows = []
        for i in FRAMES:
            batches = 16 if i == 12 else 8
            kinds = dict(project=batches, through=batches + 1, submit=batches + 1, software=batches + 1)
            rows.extend(dict(picture=i, part=k, calls=n) for k, n in kinds.items())
        check_activity(rows, "sprites", "gles")
        for k in ("through", "project", "submit"):
            changed = copy.deepcopy(rows)
            # Keep the total while changing the two batch sizes.
            shifted = [r for r in changed if r["part"] == k]
            shifted[11]["calls"] -= 8
            shifted[0]["calls"] += 8
            with self.assertRaises(ValueError):
                check_activity(changed, "sprites", "gles")

    def test_rectangle_limits(self):
        log = "BIRD_EXPANDED\n"
        events, indices, counts = [], [], []
        for i in FRAMES:
            n = {4: 16392, 8: 16392, 11: 16393, 12: 16393}.get(i, 16)
            counts.append(n)
            indices.append(dict(slot=i % 2, bytes=n * 12))
            divided = int(i in (11, 12))
            for key, calls in dict(software=6 + divided, through=5 + divided, simple=1,
                                   submit=6 + 2 * divided, project=5 + divided).items():
                events.append(dict(picture=i, part=key, calls=calls))
        check_activity(events, "limits", "gles")
        for key in ("submit", "project", "through"):
            broken = copy.deepcopy(events)
            same = [r for r in broken if r["part"] == key]
            same[10]["calls"] -= 1
            same[7]["calls"] += 1
            with self.assertRaises(ValueError):
                check_activity(broken, "limits", "gles")
        for direct in (False, True):
            frames = []
            for n in counts:
                # Store scratch before rollover. Copy from it after rollover.
                staged = 320 if direct else n * 160
                frames.append([dict(used=1120, scratch_store_bytes=staged, scratch_read_bytes=0),
                               dict(used=n * 160 - 1120, scratch_store_bytes=0, scratch_read_bytes=staged)])
            check_limits(log, frames, indices, direct)
            for key, part in (("used", 1), ("scratch_store_bytes", 0), ("scratch_read_bytes", 1)):
                change = copy.deepcopy(frames)
                change[10][part][key] -= 1
                change[11][part][key] += 1
                with self.assertRaisesRegex(ValueError, "at 11"):
                    check_limits(log, change, indices, direct)
            wrong = copy.deepcopy(indices)
            wrong[3]["bytes"] -= 12
            wrong[4]["bytes"] += 12
            with self.assertRaisesRegex(ValueError, "indices at 4"):
                check_limits(log, frames, wrong, direct)
            with self.assertRaisesRegex(ValueError, "wrong expansion scratch"):
                check_limits(log, frames, indices, not direct)
            # Every count still exceeds the minimum when a byte moves
            # between otherwise identical, overlapping copy operations.
            for rows in frames:
                rows[1]["scratch_read_bytes"] += 16
            check_limits(log, frames, indices, direct)
            frames[10][1]["scratch_read_bytes"] -= 1
            frames[11][1]["scratch_read_bytes"] += 1
            with self.assertRaisesRegex(ValueError, "different repeated expansion"):
                check_limits(log, frames, indices, direct)

    def test_activity(self):
        cases = {"sas": dict(sas=1, voice=32), "vag": dict(sas=1, voice=32, vag=32),
                 "geometry": dict(bounds=1, submit=1, software=1, flat=1),
                 "textures": dict(texture=256, palette=256),
                 "calls": dict(syscall=2048)}
        for name, calls in cases.items():
            rows = [dict(picture=i, part=k, calls=n) for i in FRAMES for k, n in calls.items()]
            check_activity(rows, name, "gles")
            for row in rows[-len(calls):]:
                row["calls"] -= 1
                with self.assertRaises(ValueError):
                    check_activity(rows, name, "gles")
                row["calls"] += 1

    def test_capture_digest(self):
        inputs = dict(elf="a" * 64, config="b" * 64, graphics="gles")
        data = dict(inputs=inputs, check=read_checks(sample()), times=[1])
        reference = capture_digest({"calls": {"off": (data, [])}})
        data["times"] = [2]
        run = {"calls": {"trial": (data, [])}}
        self.assertEqual(capture_digest(run), reference)
        for key in inputs:
            changed = copy.deepcopy(run)
            changed["calls"]["trial"][0]["inputs"][key] += "x"
            self.assertNotEqual(capture_digest(changed), reference)
        for field in FIELDS:
            changed = copy.deepcopy(run)
            changed["calls"]["trial"][0]["check"][-1][field][1] = "f" * 32
            self.assertNotEqual(capture_digest(changed), reference)

    def test_changes(self):
        def run(cold, later):
            rows = [dict(picture=p, emu=True, insns=(cold if p == 1 else later)) for p in FRAMES]
            rows.append(dict(picture=2, emu=False, insns=cold * 10000))
            return {}, rows
        results = {"calls": {"off": run(1000, 20), "on": run(998, 21)},
                   "draws": {"off": run(20, 3), "on": run(20, 2)}}
        text = changes(results)
        self.assertIn("| off | 1,000 | 20 |\n| on | -2 | 0 |", text)
        self.assertIn("| off | 300 | 45 |\n| on | +15 | -15 |", text)
        with self.assertRaises(ValueError):
            changes({"calls": {"off": run(1, 7)}})

    def test_summary_partitions(self):
        self.assertCountEqual([p for parts in GROUPS.values() for p in parts], PARTS)
        self.assertEqual([i for interval in INTERVALS for i in interval], list(FRAMES))

    def test_corruption(self):
        original = read_checks(sample())
        for field in FIELDS:
            with self.subTest(field=field):
                changed = copy.deepcopy(original)
                changed[10][field][1] = "a" * 32
                self.assertEqual(differences(original, changed), [(11, field)])

    def test_byte_comparison(self):
        with tempfile.TemporaryDirectory() as folder:
            ref, new = (Path(folder) / f for f in ("ref", "new"))
            sizes = {field: (7, "") for field in FIELDS}
            # Exercise the chunk boundary without a large fixture.
            samples = [{**sizes, "ram": ((2 << 20) if i == 3 else 9, "")} for i in FRAMES]
            with ref.open("wb") as f:
                for i in FRAMES:
                    for name in FIELDS:
                        size = samples[i-1][name][0]
                        f.write(f"{i} {name} {size}\n".encode())
                        if i == 3 and name == "ram":
                            pos = f.tell() + size // 2
                        f.write(bytes(size))
            raw = ref.read_bytes()
            new.write_bytes(raw)
            total = sum(sample[field][0] for sample in samples for field in FIELDS)
            self.assertEqual(compare_bytes(ref, new, samples), total)
            with self.assertRaises(ValueError):
                compare_bytes(ref, new, samples, "ram")
            for bad in (raw[:-1], raw + b"x", b"0" + raw[1:]):
                new.write_bytes(bad)
                with self.assertRaises(ValueError):
                    compare_bytes(ref, new, samples)
            for mask in (1, 2):
                new.write_bytes(raw[:pos] + bytes([mask]) + raw[pos+1:])
                with self.assertRaises(ValueError):
                    compare_bytes(ref, new, samples)
                if mask == 1:
                    self.assertEqual(compare_bytes(ref, new, samples, "ram"), total)
                else:
                    with self.assertRaises(ValueError):
                        compare_bytes(ref, new, samples, "ram")

    def test_missing_duplicate_empty(self):
        data = sample()
        for broken in [data.rsplit("\n", 1)[0], data + "\n" + data,
                       data.replace(" 3 1", " 3 0"), data.replace("5632", "0"),
                       data.replace("ram ", "unknown "), data.replace("vfpu 512", "vfpu 508"),
                       data.replace(f"picture 522240 {1:032x}", f"picture 522240 {2:032x}"),
                       data.replace(f"sound 5632 {1:032x}", f"sound 5632 {2:032x}")]:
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
            output = StringIO()
            for row in filtered:
                if row["emu"]:
                    row["cpu_ns"] = 100000
                if row["part"] == "draw":
                    row["cpu_ns"] += {1: 99000000, 4: 15000000}.get(row["picture"], 0)
                    row["insns"] += {1: 9000, 8: 50}.get(row["picture"], 0)
            with redirect_stdout(output):
                threads(filtered, range(2, 17))
            self.assertIn("| emu 1 | Total | – | 1,550 | 150 (#8) | 600 | 22.500 | 1.500 | 15.500 (#4) |",
                          output.getvalue())
            self.assertIn("| worker 3 | Total | – | 225 | 15 (#2) |", output.getvalue())
            self.assertNotIn("worker 2", output.getvalue())
            with self.assertRaises(ValueError):
                exclude_renderer(filtered, "gles")
            for broken in (raw.replace("block", "other"), raw + raw.splitlines()[-1] + "\n",
                           raw.replace("2,23,0", "2,23,1"), raw.replace("17,1,compile", "17,1,other", 1)):
                path.write_text(broken)
                with self.assertRaises(ValueError):
                    read_counts(path)

    def test_reference_output(self):
        with tempfile.TemporaryDirectory() as folder:
            def result(tree, elapsed, actual=b"x", status="failed", config=b"1"):
                root = Path(folder) / tree
                root.mkdir(exist_ok=True)
                case = root / "sample.prx"
                case.write_bytes(b"test")
                case.with_suffix(".expected").write_bytes(b"y")
                ini = root / "bird.ini"
                ini.write_bytes(config)
                log = root / "tests.log"
                log.write_bytes(bytes(case) + b"\nO " + actual + b"\nE y\n")
                return signature(root, [case], ini, [[str(case), status, elapsed, "0"]], log)

            original = result("a", "100")
            self.assertEqual(original, result("b", "200"))
            for change in (dict(actual=b"z"), dict(status="ok"), dict(config=b"0")):
                self.assertNotEqual(original, result("b", "200", **change))


if __name__ == "__main__":
    unittest.main()
