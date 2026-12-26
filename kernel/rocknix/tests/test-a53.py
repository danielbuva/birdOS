#!/usr/bin/env python3
"""Offline A53 search, correctness, final-code and evidence tests."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/a53"))
import first_stage
import layout
import journey
import tune

CLANG = os.getenv("CLANG", "/opt/homebrew/opt/llvm/bin/clang")
LLD = os.getenv("LLD", "/opt/homebrew/opt/lld/bin/ld.lld")
SOURCE = ROOT / "kernel/rocknix/stock-root/bird-sha256.c"


class Journey(unittest.TestCase):
    def setUp(self):
        self.boots = [dict(boot_id="abcde123-boot", metrics=dict(
            counter_minus_boottime=1450, input_ready=198, usable=200,
            storage_ready=650, application_ready=4000))]
        self.launch = dict(boot_id="abcde123-boot", session_token="abcde123-1-2", index=0,
            events=dict(zip(journey.EVENTS, (700, 4200, 4500, 4600, 4700, 4800, 5000,
                                            5100, 9000, 9500))),
            stages=list(zip(journey.STAGES, ("0.80", "0.95", "4.00", "4.01", "4.03",
                                              "4.09", "4.10", "9.30", "9.31", "9.39"))),
            frames=[["100", "1"]], gamepad=True, pcm=True, restored=True, loaded=True, saved=True)

    def test_single_runtime_anchor(self):
        seen = []
        bench = SimpleNamespace(validate_boot_samples=seen.append)
        out = io.StringIO()
        with redirect_stdout(out):
            journey.report(bench, self.boots, [dict(self.launch, settings=["direct"])])
        self.assertEqual(seen, [self.boots])
        self.assertIn("first observed, pending, settings=direct, n=1", out.getvalue())
        self.assertIn("selection to buffers", out.getvalue())

    def test_journey_comparison_checks_design_and_scope(self):
        rows = [self.launch]
        for i, name in enumerate("abba", start=1):
            events = {k: v + i * 10000 for k, v in self.launch["events"].items()}
            stages = [(k, str(float(v) + i * 10)) for k, v in self.launch["stages"]]
            if name == "b":
                events["buffers"] += i * 10
            totals = dict(Pss=100 if name == "a" else 90, Anonymous=50)
            rows.append(dict(self.launch, mode=name, settings=["direct"], index=i,
                             events=events, stages=stages, session_token=f"abcde123-{i+1}-2",
                             mem=dict(totals=totals, processes={"9": dict(totals)})))
        design = dict(boot_id="abcde123-boot", start=1,
                      control="a", blocks=[["a", "b"], ["b", "a"]])

        def report(capture, **kwargs):
            return journey.matched_report(SimpleNamespace(validate_boot_samples=lambda x: None),
                                          self.boots, capture, dict(design, **kwargs))

        data = report(rows)
        self.assertEqual(data["n_per_mode"], 2)
        trial = data["modes"]["b"]
        self.assertEqual(trial["paired"]["selection to buffers"],
                         dict(median=25, low=20, high=30))
        self.assertEqual(trial["paired"]["Pss KiB"]["median"], -10)
        self.assertEqual(trial["pushed"], 200)
        scoped = [rows[0]]
        for i, row in enumerate(rows[1:], 1):
            unit = f"bird-content-abcde123-{i+1}-40.scope"
            record = ("version=2\nboundary=systemd-scope\nstate=active\n"
                      f"session_token={row['session_token']}\nboot_id=abcde123-boot\n"
                      f"unit={unit}\ninvocation_id={i:032x}\ncontrol_group=/system.slice/{unit}\n")
            scope = dict(record=record, observed=row["events"]["core"] + (20 if i < 3 else -10))
            scoped.append(dict(row, scope=scope))
        observed = report(scoped)["modes"]["a"]["measured"]
        self.assertEqual(observed["active scope lead over core log"],
                         dict(median=-5, low=-20, high=10))
        self.assertEqual(observed["session record to active scope"]["median"], 305)
        with self.assertRaises(ValueError):
            report(scoped[:-1] + [rows[-1]])
        for change in (dict(observed=0), dict(observed=float("nan")),
                       dict(record=record[:-1]), dict(record=record+"state=active\n"),
                       dict(record=record.replace("active", "starting")),
                       dict(record=record.replace("123-boot", "123-other")),
                       dict(record=record.replace("123-5-2", "123-6-2")),
                       dict(record=record.replace("123-5-40", "123-1-40")),
                       dict(record=record.replace("system.slice", "other.slice")),
                       dict(record=record.replace(f"{4:032x}", f"{0:032x}")),
                       dict(record=record.replace(f"{4:032x}", f"{1:032x}"))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                report(scoped[:-1] + [dict(scoped[-1], scope=dict(scope, **change))])
        marked = [rows[0]]
        for row in rows[1:]:
            t = row["events"]["exit"]
            marked.append(dict(row, events=dict(row["events"], published=t+100,
                                                 thumbnail=t+150, reaped=t+280)))
        measured = report(marked)["modes"]["a"]["measured"]
        self.assertEqual([measured[k]["median"] for k in journey.RETURN_PATH],
                         [100, 50, 130, 220])
        with self.assertRaises(ValueError):
            report(marked[:-1] + [rows[-1]])
        for change in [dict(start=0), dict(control="x"), dict(boot_id="other"),
                       dict(blocks=[["a", "b"], ["a", "b"]]),
                       dict(blocks=[["b", "a"], ["a", "b"]]),
                       dict(blocks=[["a", "b"], ["b", "b"]])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                report(rows, **change)
        for change in [dict(restored=False), dict(mem={}), dict(mode="c"),
                       dict(settings=["computed"]), dict(mem=dict(totals={}, processes={}))]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                report(rows[:-1] + [dict(rows[-1], **change)])
        with self.assertRaises(ValueError):
            report([dict(rows[0], saved=False)] + rows[1:])

    def test_save_publication_and_return_observer(self):
        sample = dict(self.launch["events"], published=9110, thumbnail=9110, reaped=9230)

        def observe(events):
            return journey.intervals(self.boots[0]["metrics"], dict(self.launch, events=events))

        data = observe(sample)
        self.assertEqual(sum(data[k] for k in journey.RETURN_PATH), data["exit to menu"])
        for key in journey.EXIT_EVENTS:
            with self.assertRaises(ValueError):
                observe({k: v for k, v in sample.items() if k != key})
        for change in (dict(published=8900), dict(thumbnail=9100), dict(thumbnail=None),
                       dict(reaped=9501), dict(reaped=float("nan"))):
            with self.assertRaises(ValueError):
                observe(dict(sample, **change))

    def test_observe_only_new_log_and_require_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "exec.log"
            fb = b"[KMS] New FB:\n" * 3
            audio = b"Started synchronous audio driver"
            path.write_bytes(fb + audio)
            probe = journey.LogObserver(path)
            self.assertFalse(probe.poll(lambda: 1))
            path.write_bytes(b"[Core] Loading dynamic")
            self.assertFalse(probe.poll(lambda: 2))
            path.write_bytes(path.read_bytes() + fb)
            self.assertFalse(probe.poll(lambda: 3))
            path.write_bytes(path.read_bytes() + audio)
            self.assertTrue(probe.poll(lambda: 5))
            self.assertTrue(probe.poll(lambda: 6))
            self.assertEqual(probe.events, dict(core=2, kms=3, audio=5, buffers=5))
        log = ("Bird content stage=guard-ready uptime=3.48\n"
               "Bird RetroArch settings=computed\nFrames pushed: 20, Frames dropped: 1\n"
               "Auto-loading save state a succeeded\nAuto save state to a failed")
        self.assertEqual(journey.runner_evidence(log),
                         dict(stages=[("guard-ready", "3.48")], settings=["computed"],
                              frames=[("20", "1")], loaded=False, saved=False, load_proof=None))

    def test_late_reading_line(self):
        source = (ROOT/"tools/system/bird-pace.patch").read_text()
        self.assertIn('"Bird late reading: delay %d us, slowest frame %d us, lead %d us, late flips %u%s\\n"', source)
        line = "Bird late reading: delay 9800 us, slowest frame 5300 us, lead 1500 us, late flips 2"
        self.assertEqual(journey.runner_evidence(line + "\n")["late_reading"],
                         dict(delay_us=9800, slowest_us=5300, lead_us=1500, late_flips=2, blind=False))
        self.assertTrue(journey.runner_evidence(line + ", no GPU time")["late_reading"]["blind"])
        self.assertNotIn("late_reading", journey.runner_evidence(line + "\n" + line))

    def test_resume_request_is_not_completion(self):
        request = '[State] Auto-loading save state from "A & B.auto" succeeded.\n'
        queued = request.replace("succeeded", "queued")
        read = '[State] Loading state "A & B.auto", 26888 bytes.\n'
        applied = "[State] Resume applied.\n"
        saved = '[State] Auto save state to "A & B.auto" succeeded.\n'
        self.assertEqual(journey.runner_evidence(request + read + saved)["load_proof"], "legacy-read")
        self.assertEqual(journey.runner_evidence(queued + read + applied + saved)["load_proof"], "applied")
        for log in (request + saved, request + saved + read,
                    request + read.replace("26888", "0") + saved,
                    request + read + "Failed to load state\n" + saved,
                    request + read + saved.replace("A & B", "X"),
                    queued + read + saved, queued + applied + read + saved,
                    queued + read + saved + applied, queued + read + applied * 2 + saved,
                    queued + read + applied + "Resume rejected\n" + saved):
            with self.subTest(log=log):
                self.assertFalse(journey.runner_evidence(log)["loaded"])
        with self.assertRaises(ValueError):
            journey.join(self.boots, [dict(self.launch, load_proof=None)])

    def test_first_game_boot_work_overlap_bounds(self):
        # True origin lies in [399, 401.5] ms, including a possible half-ms
        # suspend. A completed coldplug may overlap part of the launch;
        # readahead that completed earlier has a real zero bound.
        metrics = dict(native_init_origin_lower_if_unsuspended=399.5,
                       native_init_origin_upper_if_unsuspended=401,
                       native_init_clock_observed_boottime=8000,
                       native_init_suspend_gap_upper=.5,
                       native_init_bird_coldplug_start_pid1_relative=4400,
                       native_init_bird_coldplug_exit_pid1_relative=5700,
                       native_init_bird_readahead_start_pid1_relative=1000,
                       native_init_bird_readahead_exit_pid1_relative=2000)
        result = journey.boot_work_overlap(metrics, 5000, 7000)
        self.assertEqual(result, {"coldplug log overlap lower": 1099,
                                  "coldplug log overlap upper": 1102.5,
                                  "readahead log overlap lower": 0,
                                  "readahead log overlap upper": 0})
        for key, value in (("native_init_suspend_gap_upper", 10),
                           ("native_init_clock_observed_boottime", 6999),
                           ("native_init_origin_upper_if_unsuspended", 300),
                           ("native_init_origin_lower_if_unsuspended", None),
                           ("native_init_suspend_gap_upper", float("nan"))):
            self.assertEqual(journey.boot_work_overlap(dict(metrics, **{key: value}), 5000, 7000), {})
        missing = dict(metrics)
        del missing["native_init_bird_coldplug_exit_pid1_relative"]
        self.assertEqual(journey.boot_work_overlap(missing, 5000, 7000),
                         {"readahead log overlap lower": 0, "readahead log overlap upper": 0})
        self.assertEqual(journey.boot_work_overlap({}, 5000, 7000), {})
        # Both log boundaries can be inside the uncertain edge. A zero
        # lower bound is not proof of no overlap when upper is positive.
        edge = journey.boot_work_overlap(metrics, 6100, 7000)
        self.assertEqual(edge["coldplug log overlap lower"], 0)
        self.assertGreater(edge["coldplug log overlap upper"], 0)
        boot_metrics = dict(self.boots[0]["metrics"], **metrics)
        joined = journey.join([dict(self.boots[0], metrics=boot_metrics)], [self.launch])
        first = next(iter(joined.values()))[0]
        self.assertIn("coldplug log overlap lower", first)
        old = journey.intervals(self.boots[0]["metrics"], self.launch)
        self.assertNotIn("coldplug log overlap lower", old)
        repeated = journey.intervals(boot_metrics, dict(self.launch, index=1))
        self.assertNotIn("coldplug log overlap lower", repeated)

    def test_display_dispatch_and_teardown(self):
        launch = dict(self.launch, buttons=[5032])
        data = "S 4300 A 5000 Q 5001 D 5016 Q 5017 D 5033 I 5035 Q 5040 D 5050 Q 8999 D 9100"
        fields = data.split()
        trace = "".join(f"{k} {t}000000\n" for k, t in zip(fields[::2], fields[1::2])) + "end 11\n"
        result = journey.pacing(trace, launch)
        self.assertEqual(result["select_to_both_ms"], 4316)
        self.assertIsNone(result["select_to_cadence_ms"])
        steady = "".join(f"Q {t}000000\nD {t+1}000000\n" for t in range(5700, 5900, 17))
        longer = trace.replace("Q 8999", steady + "Q 8999").replace("end 11", "end 35")
        self.assertEqual(journey.pacing(longer, launch)["select_to_cadence_ms"], 5001)
        self.assertEqual(result["injection_to_read_ms"], [3])
        self.assertEqual(result["injection_to_next_queued_dispatch_ms"], [18])
        self.assertEqual(result["interval_ms_p50_p95_p99_max"], [17]*4)
        self.assertEqual(result["drain_intervals_ms"], [4050])
        self.assertEqual(result["read_to_next_queued_dispatch_ms"], [15])
        # PipeWire's buffers count as sound, and 50 Hz pictures are not late.
        self.assertEqual(journey.pacing(trace.replace("A ", "W "), launch)["select_to_both_ms"], 4316)
        slow = "".join(f"Q {t}000000\nD {t+1}000000\n" for t in range(5100, 6100, 40) if t != 5500)
        slow = journey.pacing(trace.replace("Q 8999", slow + "Q 8999").replace("end 11", "end 59"), launch)
        self.assertEqual((slow["usual_interval_ms"], slow["late_intervals"]), (40, 1))
        for bad in [trace[:-2], trace.replace("Q ", "F "), trace.replace("I ", "A "),
                    trace.replace("A ", "X "), trace.replace("4300", "6000")]:
            with self.assertRaises(ValueError):
                journey.pacing(bad, launch)

    def test_lab_probe_syntax_on_linux(self):
        if not sys.platform.startswith("linux"):
            return
        subprocess.run(["clang", "-std=c11", "-Wall", "-Werror", "-fsyntax-only",
                        ROOT/"tools/a53/retroarch-probe.c"], check=True)

    def test_overlap_and_controlled_delay(self):
        row = self.launch
        result = journey.join(self.boots, [row])["first", "pending", "unknown"][0]
        self.assertEqual(result["modeled 2s gate"], 1800)
        self.assertEqual(result["outstanding at selection"], 3300)
        self.assertEqual(result["gate after runner start"], 3200)
        self.assertEqual(result["gate to provider"], 100)
        self.assertEqual(sum(result[k] for k in journey.PATH), 4400)
        self.assertEqual(result["selection to buffers"], 4400)
        self.assertEqual(result["counter to buffers"], 6550)
        self.assertEqual(result["exit to menu"], 500)
        for name in journey.EVENTS[2:]:
            row["events"][name] += 300
        delayed = journey.join(self.boots, [row])["first", "pending", "unknown"][0]
        self.assertEqual(delayed["provider to core log"] - result["provider to core log"], 300)
        self.assertEqual(delayed["selection to buffers"], 4700)
        self.assertEqual(delayed["exit to menu"], 500)

    def test_ready_and_queued_share_the_same_path(self):
        for ready, residual in ((500, 3400), (3500, 600), (4000, 100)):
            self.boots[0]["metrics"]["application_ready"] = ready
            row = journey.intervals(self.boots[0]["metrics"], self.launch)
            self.assertEqual(row["gate to provider"], residual)
            self.assertEqual(sum(row[k] for k in journey.PATH), row["selection to buffers"])

    def test_reject_ambiguous_or_failed_trace(self):
        row = self.launch
        for change in (dict(index=1), dict(session_token="00000000-1-2"), dict(boot_id="other"),
                       dict(stages=row["stages"][:-1]), dict(stages=row["stages"]*2),
                       dict(events=dict(row["events"], audio=4560)), dict(pcm=False),
                       dict(events=dict(row["events"], menu=float("nan"))), dict(restored=False)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                journey.join(self.boots, [dict(row, **change)])
        for rows in ([], [row, row], [row, dict(row, index=1, session_token="abcde123-3-4")]):
            with self.assertRaises(ValueError):
                journey.join(self.boots, rows)


    def test_power_cap_is_distinct_from_current_and_status(self):
        def sample(t, percent, mode="Charging", limit=100000, blank=4, cpus="0", health="Good"):
            fields = [t, percent, mode, 3716000, 454000, 1, 5210000, limit, "Good", health,
                      1024000, 4, blank, 250, "On", cpus, 480000, 42587, "12345678-abcd-4321-abcd-123456789abc"]
            return "\t".join(map(str, fields))

        def report(*samples):
            return journey.power_report("\n".join(("\t".join(journey.POWER_FIELDS), *samples)))

        rows = [sample(10, 46), sample(25, 45), sample(40, 45, limit=500000),
                sample(55, 46, limit=500000), sample(70, 46, limit=500000, blank=0, cpus="0-3"),
                sample(85, 46, "Not charging", limit=500000, blank=0, cpus="0-3"),
                sample(130, 45, limit=500000, blank=0, cpus="0-3"),
                sample(145, 44, limit=500000, blank=0, cpus="0-3", health="Unknown")]
        result = report(*rows)
        a, b, c, d, e = result["spans"]
        self.assertEqual([x["n"] for x in result["spans"]], [2, 2, 2, 1, 1])
        self.assertEqual(a["raw_bat_ua"]["median"], 454000)
        # FB blank can remain 4 and DSI On through a backlight-only resume.
        self.assertEqual((a["blank"], c["blank"], c["bl_power"], c["dpms"]), (4, 4, 0, "On"))
        self.assertEqual(len(report(rows[0], sample(25, 45, blank=0))["spans"]), 2)
        prior = ["\t".join(journey.POWER_FIELDS), *rows[:2]]
        prior = ["\t".join(line.split("\t")[:12] + line.split("\t")[15:]) for line in prior]
        self.assertIsNone(journey.power_report("\n".join(prior))["spans"][0]["bl_power"])
        self.assertTrue(a["charging_while_falling"])
        self.assertEqual((a["down"], b["up"], c["percentage_points"]), (1, 1, 0))
        self.assertEqual(c["modes"], ["Charging", "Not charging"])
        self.assertFalse(d["charging_while_falling"])
        self.assertEqual(e["usb_health"], "Unknown")
        for bad in (rows[0], sample(5, 45), sample(float("nan"), 45), sample(25, 101),
                    rows[1].replace("789abc", "789abd"), rows[1] + "\textra", rows[1][:-1],
                    sample(25, 45, limit=550001), sample(25, 45, cpus="0-4")):
            with self.assertRaises(ValueError):
                report(rows[0], bad)
        sampler = ROOT / "tools/a53/power.sh"
        subprocess.run(["sh", "-n", sampler], check=True)
        self.assertIn("\\t".join(journey.POWER_FIELDS), sampler.read_text())

    def test_reader_output_before_latency(self):
        row = dict(khz="480000", maxrss=32, minflt=7, majflt=0,
                   pixels="394bb24cae063e6bdc7f66fb62f97b9ad548021935a0aee50742afe4cfba790f")
        runs = [dict(row, app=app, ns=t * 1000000)
                for app, t in zip(("control", "src", "src", "control"), (3, 1, 50, 2))]
        def report(rows):
            return journey.reader_report("\n".join(map(json.dumps, rows)))
        self.assertEqual(report(runs)["src"]["elapsed_ms"], dict(median=25.5, low=1, high=50))
        for changes in (dict(app="control"), dict(pixels="0"*64), dict(khz=240000),
                        dict(ns=0), dict(majflt=-1), dict(maxrss=float("nan"))):
            with self.assertRaises(ValueError):
                report([runs[0], dict(runs[1], **changes), *runs[2:]])
        with self.assertRaises(ValueError):
            report(runs[:-1])

    def test_memory_returns_use_the_previous_idle(self):
        def row(label, anon):
            return dict(kind="mem", valid=True, label=label, boot_id="one", kernel_release="guest",
                        meminfo_kib=dict(Cached=900, Shmem=32), processes=[
                            dict(pid=2, comm="app", pss_kib=anon+20, pss_anon_kib=anon,
                                 pss_file_kib=17, pss_shmem_kib=2, uss_kib=anon)])
        rows = [row("menu-idle", 10), row("audio", 40), row("menu-idle", 12),
                row("book", 50), row("menu-idle", 12)]

        def report():
            return journey.memory_report("\n".join(map(json.dumps, rows)))

        self.assertEqual([s["process_change"]["pss_anon_kib"] for s in report()], [30, 2, 38, 0])
        self.assertEqual(report()[2]["pss_change_by_name_kib"], {"app": 38})
        rows[2]["boot_id"] = "two"
        with self.assertRaises(ValueError):
            report()
        rows[2]["boot_id"] = "one"
        del rows[3]["processes"][0]["pss_file_kib"]
        with self.assertRaises(ValueError):
            report()

    def test_standby_compares_confirmed_transitions_only(self):
        before = ["0-3", "ondemand", "simple_ondemand", 0, 250, False, [], 10]
        asleep = ["0", "powersave", "powersave", 4, 250, True, [1, 2, 4]]
        rows = [dict(arm=arm, sha256=arm*64, boot="00112233-4455-6677-8899-aabbccddeeff",
                     usb_ua=500000, online=True, khz=480000, before=before, after=before,
                     asleep=asleep + [10 if arm == "a" else 0],
                     boottime_ns=[(10_000*i+t)*1_000_000 for t in
                                  (1, 9, 41, 96, 3096, 3100, 3200 if arm == "a" else 3112, 3250)],
                     adc=[10, 910 if arm == "a" else 10], pss_kib=[190, 23],
                     survivors=0, settings_changed=False) for i, arm in enumerate("abba")]

        def report(records):
            return journey.standby_report("\n".join(map(json.dumps, records)))

        data = report(rows)
        self.assertEqual(data["pairs"], 2)
        self.assertEqual(data["metrics"]["lit_ms"]["paired_delta"]["median"], -88)
        self.assertEqual(data["metrics"]["adc_per_s"]["paired_delta"]["high"], -300)
        self.assertEqual(data["metrics"]["pss_kib"]["b"]["median"], 213)
        self.assertEqual(data["metrics"]["ready_ms"]["a"]["median"], 150)
        for bad in (dict(boot="1"*36), dict(arm="a"), dict(sha256="a"*64), dict(online=False),
                    dict(usb_ua=100000), dict(khz=720000), dict(after=before[:-1]+[0]),
                    dict(asleep=asleep[:-1]+[[2, 4], 10]), dict(adc=[7, 1]), dict(pss_kib=[]),
                    dict(before=before[:5]+[0, [], 10]), dict(arm=None), dict(khz=480000.0),
                    dict(after=before[:3]+[False]+before[4:]), dict(pss_kib=[True]),
                    dict(asleep=asleep[:-1]+[[True, 2, 4], 0]), dict(sha256=None),
                    dict(boottime_ns=rows[0]["boottime_ns"]), dict(settings_changed=0)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                report([rows[0], dict(rows[1], **bad), *rows[2:]])
        with self.assertRaises(ValueError):
            report(rows[:-1])
        with self.assertRaises(ValueError):
            report([{}, *rows[1:]])

    def test_pad_work_and_outlier(self):
        def report(rows):
            return journey.pad_report("\n".join(map(json.dumps, rows)))
        rows = [dict(arm=arm, khz=480000, end=480000, ns=ns * 1000000,
                     cpu=1000000, maxrss=3, minflt=0, majflt=0,
                     opens=int(arm == "a"), h700=int(arm == "a"))
                for arm, ns in zip("abbabaab", (2, 1, 1, 4, 3, 4, 4, 3))]
        result = report(rows)
        self.assertEqual(result["ns_delta_ms"], dict(median=-1.5, low=-2, high=-1))
        self.assertEqual(result["cpu_delta_ms"]["median"], 0)
        self.assertEqual(result["a"]["slowest"]["ns"], 4000000)
        for change in (dict(arm="b"), dict(opens=0), dict(h700=0), dict(cpu=-1),
                       dict(maxrss=True), dict(end=720000), dict(khz=0), dict(ns=0)):
            with self.assertRaises(ValueError):
                report([dict(rows[0], **change), *rows[1:]])
        with self.assertRaises(ValueError):
            report(rows[:-1])

    def test_settings_pairs(self):
        def report(rows):
            return journey.settings_report("\n".join(map(json.dumps, rows)))
        state = ["0", "480000", "4", "60"]
        digest = "6f22e5b7c5637310237f5563858c2633cb9f44565b791ecab9f0b719becdbd0a"
        rows = [dict(variant=name, phase=phase, before=state, after=state,
                     digest=digest, ms=12, minor=1, major=0,
                     ctx=['video_ctx_scaling = ""'] + ['video_ctx_scaling = "false"'] * (name == "old"))
                for name in ("old", "new", "new", "old") for phase in ("computed", "cached")]
        assert report(rows)["new"]["cached"]["n"] == 2
        exact = [dict(row, ctx=['video_ctx_scaling = ""'],
                      digest="abc0b7430f8dd56903ccd5ad64efdecb55ec9052c0ae8b70c3a98f2ec61cb5ed")
                 for row in rows]
        assert report(exact)["old"]["computed"]["n"] == 2
        with self.assertRaises(ValueError):
            report([*exact[:2], *rows[2:]])
        with self.assertRaises(ValueError):
            report([dict(r, digest=exact[0]["digest"]) for r in rows])
        for change in (dict(phase="computed"), dict(variant="new"), dict(ctx=[]),
                       dict(ms=float("nan")), dict(after=["0", "720000", "4"]),
                       dict(digest="x"), dict(major=-1)):
            with self.assertRaises(ValueError):
                report([rows[0], dict(rows[1], **change), *rows[2:]])
        with self.assertRaises(ValueError):
            report(rows[:-1])

    def test_core_fixtures(self):
        import hashlib
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "fixtures"
            command = [sys.executable, "-B", ROOT / "tools/a53/replay-fixtures.py", root]
            subprocess.run(command, check=True)
            # Preserve the eight exact programs used in the C/C comparison.
            files = sorted(root.iterdir())
            self.assertEqual(len(files), 8)
            self.assertEqual(hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest(),
                             "f2f0976c628eedb9f1ef79f76e51acb4b3ab72529e573de6603f2361bd63eed3")
            for name in ("Test.tic", "Test.saved.tic"):
                data = (root / name).read_bytes()
                self.assertEqual(struct.unpack_from("<BHB", data), (5, len(data) - 4, 0))
                self.assertEqual(b"pmem" in data, name == "Test.saved.tic")
            self.assertNotEqual(subprocess.run(command, stderr=subprocess.PIPE).returncode, 0)

    def test_core_active_fantasy_fixture(self):
        with tempfile.TemporaryDirectory() as folder:
            control = Path(folder) / "control"
            active = Path(folder) / "active"
            generator = [sys.executable, "-B", ROOT / "tools/a53/replay-fixtures.py"]
            subprocess.run([*generator, control], check=True)
            subprocess.run([*generator, active, "--active-fantasy"], check=True)
            self.assertEqual(sorted(f.name for f in active.iterdir()),
                             sorted([f.name for f in control.iterdir()] + ["Test.active.p8"]))
            for old in control.iterdir():
                self.assertEqual(old.read_bytes(), (active / old.name).read_bytes())
            lua, bank = (active / "Test.active.p8").read_bytes().split(b"__sfx__\n")
            self.assertIn(b"__lua__\n", lua)
            for public_api in (b"btn(0)", b"btn(1)", b"btn(4)", b"cartdata(",
                               b"dget(0)", b"dset(0,progress)", b"sfx(0,0)"):
                self.assertIn(public_api, lua)
            row, = bank.splitlines()
            self.assertEqual(len(row), 168)
            self.assertEqual(row[:8], b"00040000")
            notes = [row[i:i + 5] for i in range(8, 168, 5)]
            self.assertEqual(len(notes), 32)
            self.assertGreater(len({note[:2] for note in notes}), 1)
            for note in notes:
                self.assertLess(int(note[:2], 16), 64)
                self.assertEqual(note[2:], b"060")

    def test_core_active_tic80_fixture(self):
        import hashlib
        with tempfile.TemporaryDirectory() as folder:
            control = Path(folder) / "control"
            active = Path(folder) / "active"
            generator = [sys.executable, "-B", ROOT / "tools/a53/replay-fixtures.py"]
            subprocess.run([*generator, control, "--active-fantasy"], check=True)
            subprocess.run([*generator, active, "--active-fantasy", "--active-tic80"], check=True)
            self.assertEqual(sorted(f.name for f in active.iterdir()),
                             sorted([f.name for f in control.iterdir()] + ["Test.active.tic"]))
            for old in control.iterdir():
                self.assertEqual(old.read_bytes(), (active / old.name).read_bytes())
            data = (active / "Test.active.tic").read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(),
                             "257854c0b25eab83416cb65b9b1fbec36f3c894bba3bc694ae168ba118441525")
            # Verify four complete ordinary bank-zero chunks, in order.
            offset = 0
            chunks = {}
            for kind in (12, 10, 9, 5):
                tag, size, temp = struct.unpack_from("<BHB", data, offset)
                self.assertEqual((tag, temp), (kind, 0))
                offset += 4
                chunks[kind] = data[offset:offset + size]
                self.assertEqual(len(chunks[kind]), size)
                offset += size
            self.assertEqual(offset, len(data))
            palette, waves, samples, lua = [chunks[k] for k in (12, 10, 9, 5)]
            self.assertEqual(len(palette), 2 * 16 * 3)
            self.assertEqual(palette[:48], palette[48:])
            self.assertNotEqual(palette[:3], palette[11 * 3:12 * 3])
            self.assertEqual(len(waves), 16 * 16)
            self.assertEqual([n for packed in waves[:16] for n in (packed & 15, packed >> 4)],
                             list(range(16)) + list(range(15, -1, -1)))
            self.assertEqual(waves[16:], bytes(15 * 16))
            self.assertEqual(len(samples), 64 * 66)
            self.assertEqual(samples[:60], b"\x04\x00" * 30)
            self.assertEqual(samples[60:66], b"\x04\x00" + bytes(4))
            self.assertEqual(samples[66:], bytes(63 * 66))
            for public_api in (b"btn(4)", b"btn(5)", b"sfx(0,", b"rect(t%232,", b"progress+1"):
                self.assertIn(public_api, lua)
            self.assertNotIn(b"pmem(", lua)

    def test_core_registration_lifetime(self):
        source = (ROOT / "tools/a53/core-probe.c").read_text()
        start = source.index("static struct retro_frame_time_callback frame_time;")
        body = source[start:source.index("static bool environment(", start)]
        test = r"""
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <stdbool.h>
#include <string.h>
#include <stdlib.h>
#define CHECK assert
struct retro_variable { const char *key, *value; };
struct retro_frame_time_callback { void (*callback)(long); long reference; };
""" + body + r"""
static long elapsed, runs;
static void advance(long us) { elapsed += us; }
static void tick(void) { ++runs; assert(elapsed == runs * 16666); }
static void stopped(void) { assert(elapsed == 33332); }
int main(void) {
    struct retro_frame_time_callback registration = {advance, 16666};
    assert(register_frame_time(&registration));
    registration.reference = 0;
    assert(!register_frame_time(&registration));
    assert(!register_frame_time(NULL));
    run_frame(tick);
    run_frame(tick);
    registration.callback = NULL;
    assert(register_frame_time(&registration));
    run_frame(stopped);
    char key[] = "rate", values[] = "Rate; 48000|44100";
    struct retro_variable vars[] = {{key, values}, {"single", "Mode; first"}, {0}};
    assert(register_defaults(vars));
    key[0] = values[6] = 'x';
    assert(!strcmp(defaults[0].key, "rate") && !strcmp(defaults[0].value, "48000"));
    assert(!strcmp(defaults[1].value, "first") && !defaults[2].key);
    assert(register_defaults(vars + 1));
    assert(!strcmp(defaults[0].key, "single") && !defaults[1].key);
    clear_defaults();
    assert(!defaults);
}
"""
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "defaults"
            subprocess.run(["cc", "-std=c11", "-Werror", "-x", "c", "-", "-o", exe],
                           input=test, text=True, check=True)
            subprocess.run([exe], check=True)

    def test_core_memory_observer(self):
        trace = (ROOT / "tools/a53/core-observe.c").read_text()
        source = """\
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
""" + trace[trace.index("static const char *const memory_keys"):
            trace.index("static void observe_session_memory")] + r"""
int main(void) {
    uint64_t values[MEMORY_KEYS] = {0};
    bool found[MEMORY_KEYS] = {0};
    memory_values(NULL, values, found);
    for (size_t i = 0; i < MEMORY_KEYS; ++i) assert(!found[i]);
    FILE *file = tmpfile();
    assert(file);
    fputs("Rss: 512 kB\nPss: 64 kB\nPss_Anon: 0 kB\n"
          "Pss_File: 48 kB\nPrivate_Dirty: 8 kB\nSwap: 16 kB\n", file);
    rewind(file);
    memory_values(file, values, found);
    fclose(file);
    assert(found[0] && values[0] == 512);
    assert(found[1] && values[1] == 64);
    assert(found[2] && values[2] == 0);
    assert(found[3] && values[3] == 48);
    assert(!found[4] && !found[5]);
    assert(found[6] && values[6] == 8);
    assert(found[7] && values[7] == 16);
}
"""
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "memory"
            subprocess.run(["cc", "-std=c11", "-Werror", "-x", "c", "-", "-o", exe],
                           input=source, text=True, check=True)
            subprocess.run([exe], check=True)

    def test_core_observer(self):
        lab = ROOT / "tools/a53"
        trace = (lab / "core-observe.c").read_text()
        probe = (lab / "core-probe.c").read_text()
        # Same data in one batch or split across the left delay boundary.
        source = """
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#define CHECK assert
#define RETRO_DEVICE_JOYPAD 1
static uint64_t samples, audio;
static bool digest = true;
""" + probe[probe.index("static uint64_t mix("):probe.index("// MAME 2003")] + \
            probe[probe.index("static size_t batch("):probe.index("#ifndef BIRD_CORE_CALLBACKS")] + \
            trace[trace.index("#define SEED"):trace.index("static bool setup")] + \
            trace[trace.index("static int16_t buttons("):trace.index("static unsigned number(")] + """
int main(void) {
    mask = 1u << 9;
    assert(buttons(0, 1, 0, 9) && !buttons(0, 1, 0, 8));
    assert(!buttons(1, 1, 0, 9) && down == 1 && queries == 2);
    pulse = true;
    step = 8;
    assert(!buttons(0, 1, 0, 9));
    step = 60;
    assert(buttons(0, 1, 0, 9));
    int16_t pcm[132] = {0};
    pcm[126] = 9; pcm[128] = 10; pcm[129] = 11;
    audio = left_head = left_tail = right = SEED;
    assert(sound(pcm, 66) == 66 && nonzero == 2);
    uint64_t h = audio, l = left_head, t = left_tail, r = right;
    samples = nonzero = 0;
    audio = left_head = left_tail = right = SEED;
    sound(pcm, 63);
    single(9, 0);
    sound(pcm + 128, 2);
    assert(samples == 66 && nonzero == 2);
    assert(audio == h && l == left_head && t == left_tail && r == right);
    samples = 0;
    audio = left_head = left_tail = right = SEED;
    pcm[126] = 0;
    sound(pcm, 66);
    assert(h != audio && l != left_head && t == left_tail && r == right);
}
"""
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "observe"
            subprocess.run(["cc", "-std=c11", "-Werror", "-x", "c", "-", "-o", exe],
                           input=source, text=True, check=True)
            subprocess.run([exe], check=True)

    def test_core_cross_load(self):
        rows = []
        def add(core, mode, owner, value):
            data = dict(frames=240, state_bytes=12, pixels=100, samples=7, format=2)
            if mode == "time":
                data.update(run_ns=1000000, maxrss_kib=80)
            else:
                data.update(video=value * 16, audio="a" * 16)
            rows.append(f"{core}\t{mode}\t{owner}\t480000\t480000\t{json.dumps(data)}")
        for core in ("reference", "source"):
            add(core, "reset", "none", "1")
            add(core, "write", core, "2")
            for owner in ("source", "reference"):
                add(core, "read", owner, "3")
        for core in ("reference", "source", "source", "reference") * 3:
            add(core, "time", "reference", "")
        trace = "\n".join(rows)
        result = journey.core_report(trace)
        self.assertFalse(result["continuous_equals_reload"])
        self.assertEqual(result["silence_matches"], [])
        # A silent boot sequence can still have valid callbacks and a
        # distinct video state. Flag the weak audio control without failing.
        zero = 0xcbf29ce484222325
        for byte in bytes(7 * 2 * 2):
            zero = ((zero ^ byte) * 0x100000001b3) & 0xffffffffffffffff
        silent = "\n".join(row.replace("a"*16, f"{zero:016x}") if "\treset\t" in row else row
                           for row in rows)
        self.assertEqual(journey.core_report(silent)["silence_matches"], ["reset"])
        self.assertFalse(journey.matches_silence(8, f"{zero:016x}"))
        self.assertEqual(result["source"]["n"], 6)
        self.assertEqual(result["source"]["run_ms"]["median"], 1)
        for bad in (rows[1:], rows[:-1], rows + rows[:1],
                    [row.replace("3"*16, "1"*16) for row in rows],
                    [row.replace("1"*16, "3"*16).replace('"state_bytes": 12', '"state_bytes": 13')
                     if "\treset\t" in row else row for row in rows],
                    [row.replace("3"*16, "5"*16) if i == 2 else row for i, row in enumerate(rows)],
                    rows[:-1] + [rows[-1].replace('"samples": 7', '"samples": 8')]):
            with self.assertRaises(ValueError):
                journey.core_report("\n".join(bad))

    def test_runtime_mapping_closure(self):
        edges = {"bin/app": ["lib/a"], "lib/a": ["lib/b"], "lib/b": ["lib/a"],
                 "core": ["lib/a"], "optional": []}
        inv = dict(needed=edges, files={name: dict(size=17) for name in edges})
        paths = ["/lab/bin/app", "/lab/lib/a", "/lab/lib/b", "/lab/core"]
        row = dict(root="/lab", exe=paths[0], maps=paths)
        result = journey.runtime(inv, row)
        self.assertEqual((result["linked"], result["mapped_file_bytes"]), (3, 68))
        self.assertEqual(result["unobserved"], ["optional"])
        self.assertEqual(result["outside_link_graph"], ["core"])
        helper = dict(row, exe="/lab/optional", maps=paths[1:3] + ["/lab/optional"])
        combined = journey.runtime(inv, [row, helper])
        self.assertEqual(combined["shared"], ["lib/a", "lib/b"])
        self.assertEqual(combined["mapped_file_bytes"], 85)
        self.assertEqual(combined["double_counted_bytes"], 34)
        self.assertEqual(combined["unobserved"], [])
        self.assertEqual(combined["processes"][0], result)
        for bad in ([], [row, dict(helper, root="/elsewhere")], [row, dict(helper, maps=paths)]):
            with self.assertRaises(ValueError):
                journey.runtime(inv, bad)
        for bad in (paths[1:], paths + ["/lib/b"], paths + [paths[0]],
                    paths + ["/lab/unexpected"], paths[:2], paths + ["/lab2/core"]):
            with self.assertRaises(ValueError):
                journey.runtime(inv, dict(row, maps=bad))
        for mode in ("native", "direct"):
            self.launch["settings"] = [mode]
            self.assertIn(("first", "pending", mode), journey.join(self.boots, [self.launch]))


class Layout(unittest.TestCase):
    @staticmethod
    def linked(bits, end=4097):
        # Two mappings of one file page, an unmapped gap and zero-fill.
        b = bytearray(8192)
        header, stride = (64, 56) if bits == 64 else (52, 32)
        b[:7] = b"\x7fELF" + bytes([bits // 32, 1, 1])
        struct.pack_into("<HHI", b, 16, 3, 183 if bits == 64 else 40, 1)
        struct.pack_into("<Q" if bits == 64 else "<I", b, 32 if bits == 64 else 28, header)
        struct.pack_into("<HHH", b, header - 12, header, stride, 2)
        for i, (off, va, size, mem, flags) in enumerate((
                (0, 0x10000, end, end, 5), (4096, 0x13000, 15, 8193, 6))):
            pos = header + i * stride
            if bits == 64:
                struct.pack_into("<IIQQQQQQ", b, pos, 1, flags, off, va, 0, size, mem, 4096)
            else:
                struct.pack_into("<8I", b, pos, 1, off, va, 0, size, mem, flags, 4096)
        return b

    def test_load_pages(self):
        for bits in (32, 64):
            report = layout.page_comparison(self.linked(bits, 4096), self.linked(bits))
            self.assertEqual(report["before"]["file_pages"], 2)
            self.assertEqual(report["before"]["mapped_pages"], 5)
            self.assertEqual(report["before"]["loads"][0]["tail_bytes"], 4095)
            self.assertEqual(report["after"]["loads"][0]["tail_bytes"], 0)
            self.assertEqual(report["after"]["writable_pages"], 3)
            self.assertEqual(report["delta"], dict(file_bytes=0, file_pages=0,
                             mapped_pages=-1, executable_pages=-1, writable_pages=0))
        with self.assertRaises(ValueError):
            layout.page_comparison(self.linked(32), self.linked(64))

    def test_page_observations(self):
        for bits in (32, 64):
            plan = layout.load_pages(self.linked(bits))
            flags = {0x10: [5, 5], 0x13: [4, 4, 2]}
            def collect(pc, pages):
                self.assertEqual(len(flags[pc]), pages)
                return flags[pc]
            regions = layout.observed_loads(plan, collect)
            self.assertEqual([r["zerofill"] for r in regions], [0, 2])
            self.assertEqual(regions[1]["zerofill_present"], 1)
            self.assertEqual(layout.zero_pages(dict(address=1, file_bytes=0, pages=1)), 1)
            proc = dict(Pss=300, Rss=500, Anonymous=48, Private_Dirty=64, Swap=4)
            first = dict(stage="metadata", process=proc, regions=regions)
            last = dict(first, stage="defaults", process=dict(proc, Pss=340))
            a = dict(boot="same", core="probe", mode="observe", iteration=0,
                     text="answer", hash=plan["sha256"], stages=[first, last])
            b = dict(a, iteration=1, stages=[first, dict(last, process=proc)])
            data = layout.resident_stages(plan, [a, b])
            self.assertEqual(data["n"], 2)
            self.assertEqual(data["stages"]["defaults"]["Pss_KiB"], [320, 300, 340])
            for key, count in dict(present=4, zero_present=1, swapped=1, executable=2,
                                   writable=2, file_or_shared=2).items():
                self.assertEqual(data["stages"]["metadata"][key], [count] * 3)
            replay = dict(a, workload="a" * 64, stages=[first] + [
                dict(first, stage=stage) for stage in ("init", "loaded", "played")])
            self.assertIn("played", layout.resident_stages(plan, [replay])["stages"])
            for bad in (a, dict(b, hash=""), dict(b, mode="probe"), dict(b, ns=3),
                        dict(b, iteration=-1), dict(b, text="different"), dict(b, boot="other"),
                        dict(b, stages=[last, first]), dict(b, stages=[first]), dict(b, core="x")):
                with self.assertRaises(ValueError):
                    layout.resident_stages(plan, [a, bad])
            for bad in (dict(first, process=dict(proc, Pss=501)), dict(first, regions=[]),
                        dict(first, regions=regions[::-1]), *(
                            dict(first, regions=[regions[0], dict(regions[1], **bad)])
                            for bad in [dict(zerofill=3), dict(present=3), dict(pages=4),
                                        dict(file_present=4), dict(zerofill_present=0),
                                        dict(swap=True), dict(zerofill_present=-1)])):
                with self.assertRaises(ValueError):
                    layout.resident_stages(plan, [dict(a, stages=[bad, last])])
            for bad in ([], [4, 6], [4, 8], [4, -1]):
                with self.assertRaises(ValueError):
                    layout.observed_loads(plan, lambda pc, n: bad)
            with self.assertRaises(ValueError):
                layout.observed_loads(dict(plan, mapped_pages=4), collect)
            with self.assertRaises(ValueError):
                layout.resident_stages(plan, [dict(replay, workload="")])

    def test_invalid_loads(self):
        for cut in (0, 52, 63, 175, 4096):
            with self.assertRaises(ValueError):
                layout.load_pages(self.linked(64)[:cut])
        for offset, word in ((64 + 8, 1), (64 + 32, 5000), (64 + 48, 1023),
                             (64 + 16, (1 << 64) - 4096)):
            b = self.linked(64)
            struct.pack_into("<Q", b, offset, word)
            with self.assertRaises(ValueError):
                layout.load_pages(b)

    def test_signed_offsets_and_calls(self):
        # B +8, BL +4, CBNZ -8, B.eq -4, TBZ -8
        edges = layout.branches(struct.pack("<5I", 0x14000002, 0x94000001,
                                           0xb5ffffc0, 0x54ffffe0, 0x3607ffc0), 0x204)
        self.assertEqual(edges, dict(calls=[0x20c], backward=[0x204, 0x20c],
                                     targets=[0x204, 0x20c]))
        with self.assertRaises(ValueError):
            layout.elf(b"not an image")

    def test_uboot_split_text(self):
        clang = shutil.which(CLANG) or shutil.which("clang")
        lld = shutil.which(LLD) or shutil.which("ld.lld")
        if not clang or not lld:
            self.skipTest("need Clang and LLD")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "boot.S").write_text("""
                .text
                .global _start
            _start:
                bl reader
                ret
                .word 0x17ffffff
                .section .rodata, "a"
                .word 0x17ffffff
                .section .text_rest, "ax"
                .type reader, %function
            reader:
                subs w0, w0, #1
                b.ne reader
                b _start
                .size reader, . - reader
                .word 0x97ffffff
                b reader
            """)
            (path / "link.ld").write_text("""SECTIONS {
                .text 0x4000 : { *(.text) }
                .rodata 0x5000 : { *(.rodata) }
                .text_rest 0x6000 : { *(.text_rest) }
            }""")
            subprocess.run([clang, "--target=aarch64-linux-gnu", "-c", "boot.S", "-o", "boot.o"],
                           cwd=path, check=True)
            subprocess.run([lld, "-T", "link.ld", "boot.o", "-o", "boot"], cwd=path, check=True)
            report = layout.inspect(path / "boot")
            self.assertEqual(report["bytes"], 32)
            self.assertEqual(report["backward"], [0x4000, 0x6000])
            self.assertEqual(report["calls"], [0x6000])
            self.assertEqual(report["functions"]["reader"], [0x6000, 12])
            self.assertEqual(report["sections"][".text_rest"]["pc"], 0x6000)
            # The copy-loop builder still needs a contiguous .text slice.
            base, code, _ = layout.elf((path / "boot").read_bytes())
            self.assertEqual((base, len(code)), (0x4000, 12))

    def test_real_worker(self):
        clang = shutil.which(CLANG) or shutil.which("clang")
        lld = shutil.which(LLD) or shutil.which("ld.lld")
        if not clang or not lld:
            self.skipTest("need Clang and LLD")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            subprocess.run([clang, "--target=aarch64-linux-gnu", "-Os", "-ffreestanding",
                            "-c", SOURCE, "-o", path/"worker.o"], check=True)
            subprocess.run([lld, "-static", "-s", path/"worker.o", "-o", path/"worker"], check=True)
            report = layout.inspect(path/"worker")
            self.assertTrue(report["backward"])
            self.assertEqual(report["bytes"] % 4, 0)
            profile = {"worker": report.copy()}
            self.assertIn("reviewed bytes", layout.summary("worker", report, profile))
            # Surrounding bytes count even if the .text itself didn't move.
            with (path/"worker").open("ab") as dst:
                dst.write(b"x")
            self.assertIn("remeasure", layout.summary("worker", layout.inspect(path/"worker"), profile))

class Profile(unittest.TestCase):
    def test_spl_setup_command_response_and_data_clocks(self):
        clocks = first_stage.setup_clocks
        slow = 0x8000020e
        self.assertEqual(clocks(0x80008000, 512, 1, slow), 48)  # CMD0, stale byte count
        self.assertEqual(clocks(0x40 | 55, 0, 1, slow) + clocks(0x40 | 41, 0, 1, slow), 192)
        self.assertEqual(clocks(0xc0 | 2, 0, 1, slow), 184)
        self.assertEqual(clocks(0x240 | 51, 8, 1, slow), 178)
        self.assertEqual(clocks(0x240 | 6, 64, 1, slow), 626)
        self.assertEqual(clocks(0x240 | 6, 64, 4, slow), 242)
        for width, clock in ((8, slow), (4, 0x8100000b)):
            with self.assertRaises(ValueError):
                clocks(0x240 | 6, 64, width, clock)
        with self.assertRaises(ValueError):
            clocks(0x240 | 51, 512, 1, slow)

    def test_spl_image_writes_and_sd_frames(self):
        images = {"atf": (bytes(41065), 696), "uboot": (bytes(354360), 3),
                  "fdt-1": (bytes(35848), 777)}
        stores = {"atf": {}, "uboot": {}, "fdt-1": {8: 4481}}
        for mode, clocks in (("4x50", 1042), ("4x25", 1042), ("1x50", 4114), ("1x25", 4114)):
            work = first_stage.image_work(images, stores, 849, 35848, mode)
            self.assertEqual(work["sd_frame_clocks"], 849 * clocks)
            self.assertEqual(work["fit_payload_bytes"], 431273)
            self.assertEqual(work["fit_overhead_bytes"], 3415)
            self.assertEqual(work["image_copy_stores"], 4481)
            self.assertEqual(work["images"]["uboot"]["copy_bytes"], 0)
            self.assertEqual(work["images"]["fdt-1"]["stores_by_width"], {8: 4481})
            self.assertEqual([p["read_sectors"] for p in work["images"].values()], [81, 693, 71])
        for count in (0, 4480, 4482, 8962):
            with self.assertRaises(ValueError):
                first_stage.image_work(images, {**stores, "fdt-1": {8: count}}, 849, 35848, "4x50")
        with self.assertRaises(ValueError):
            first_stage.image_work(images, stores, 842, 35848, "4x50")

    def test_embedded_image_has_no_separate_request(self):
        images = {"atf": (bytes(41065), None)}
        work = first_stage.image_work(images, {"atf": {1: 41065}}, 82, 41065, "4x50")
        self.assertIsNone(work["images"]["atf"]["read_sectors"])
        self.assertEqual(work["image_copy_bytes"], 41065)
        with self.assertRaises(ValueError):
            first_stage.image_work(images, {"atf": {}}, 82, 0, "4x50")

    def test_first_read_splits_spl_visits_and_delay_arguments(self):
        waits = [2000, 1000, 10, 300, 1000, 2000, 17]
        result = first_stage.split_work(90, waits, (37, 6))
        self.assertEqual(result["before_read_visits"], 37)
        self.assertEqual(result["read_to_bl31_visits"], 53)
        self.assertEqual(result["before_read_waits_us"], waits[:6])
        self.assertEqual(result["before_read_delay_us"], 6310)
        self.assertEqual(result["read_to_bl31_delay_us"], 17)
        for bad in (None, (0, 0), (91, 0), (36, -1), (80, 8)):
            with self.assertRaisesRegex(ValueError, "first read"):
                first_stage.split_work(90, waits, bad)

    def test_barriers_that_ran_have_their_own_count(self):
        words = {0: 0xd5033fbf, 4: 0xd5033f9f, 8: 0xd5033fdf, 12: 0xd5033bbf, 16: 0xd503201f, 20: 0xb9400000, 24: 0xd5033f5f}
        self.assertEqual(first_stage.barriers({0: 9, 4: 2, 8: 3, 12: 1, 16: 7, 20: 50, 24: 4}, words.get),
                         {"dsb": 2, "dmb": 10, "isb": 3})    # NOP, a load and CLREX are none

    def test_flat_bl31_profiles_require_the_whole_digest(self):
        reference = "431009313966f9a6579ae5741976c15082071b387a3da82a8dee985383e97673"
        self.assertEqual(first_stage.profile_name(reference), "bl31-rocknix")
        self.assertEqual(first_stage.profile_name(reference[:-1]), "unreviewed")
        self.assertEqual(first_stage.profile_name(reference[:-1] + "4"), "unreviewed")

    def test_spl_hot_path_counts_ranges_once_and_bounds_fifo(self):
        hits = {0x100: 6, 0x104: 1, 0x108: 99, 0x10c: 1, 0x110: 5}
        symbols = {"outer": (0x100, 16), "inner": (0x108, 4), "same": (0x108, 4)}
        report = first_stage.summarize(hits, symbols, 3, 384, [1000, 2000])
        self.assertEqual(report["pc_visits"], 112)
        self.assertEqual(report["distinct_pcs"], 5)
        self.assertEqual(report["hottest"], {"outer": 8, "inner": 99, "other": 5})
        self.assertEqual(report["fit_fifo_words"], 384)
        self.assertEqual(report["requested_delays_us"], 3000)
        mixed = first_stage.summarize(hits, symbols, 849, 512, [], 432640, 15)
        self.assertEqual((mixed["descriptors"], mixed["fit_dma_bytes"]), (15, 432640))
        with self.assertRaisesRegex(ValueError, "FIFO"):
            first_stage.summarize(hits, symbols, 3, 385, [])
        with self.assertRaisesRegex(ValueError, "FIFO"):
            first_stage.summarize(hits, symbols, 849, 512, [], 432639, 15)
        for invalid in (0, 1, 13, 846):
            with self.assertRaisesRegex(ValueError, "descriptor"):
                first_stage.summarize(hits, symbols, 849, 512, [], 432640, invalid)

    @staticmethod
    def boots(prefix, first, read):
        def cells(*values):
            return struct.pack(f">{len(values)}Q", *values).hex()

        def ticks(*ms):
            return cells(*(x * 24000 for x in ms))

        rows = []
        for i in range(5):
            identity = dict(boot_id=f"{prefix}{i}", release_id="test", kernel_release="7",
                            manifest_sha256="c" * 64)
            clock = dict(identity, counter_minus_boottime_min_ns=1700000000,
                         counter_minus_boottime_max_ns=1700000100, cntfrq_hz=24000000)
            sizes = [300, 10209151, 445154, 49090]
            raw = {"bird,boot-ticks": cells(24000000) + ticks(
                first + i, 500, 550, 610, 640, 1130, 1160, 1168, 0, 1170, 1400, 1410, 1600),
                   "bird,boot-file-bytes": cells(*sizes, 0)}
            if read:
                raw["bird,spl-ticks"] = ticks(15, 32, 60, 75, read + i, read + i + 8)
            rows.append(dict(identity, kind="boot", valid=True, systemd_state="running",
                             failed_units=[], failed_autostart_steps=[], boot_clock=clock,
                             sysboot_sizes=sizes, uboot_ticks=raw,
                             metrics=dict(launcher_start=190, usable=200, storage_ready=450,
                                          input_ready=195, application_ready=550, boot_volume_applied=510,
                                          spl_entry=999, spl_card_to_read=999)))
        return rows

    def test_first_stage_uses_raw_marks_only_and_compares_whole_groups(self):
        with tempfile.TemporaryDirectory() as tmp:
            before, after = Path(tmp) / "before", Path(tmp) / "after"

            def compare(old, new):
                for path, group in ((before, old), (after, new)):
                    path.write_text("\n".join(map(json.dumps, group)))
                with redirect_stdout(io.StringIO()) as out:
                    order = tune.profile(before, after)
                self.assertIn("loader", order)
                return out.getvalue().split("Counter to proper's first marker, ms.")[-1]

            old, new = self.boots("a", 400, 250), self.boots("b", 200, 140)
            report = compare(old, new)
            self.assertIn("-200.000  earlier", report)
            self.assertIn("-110.000  earlier", report)
            self.assertIn("spl_card_to_read", report)
            self.assertIn("+0.000  overlap", report)
            self.assertNotIn("999.000", report)
            self.assertIn("+200.000  later", compare(new, old))
            self.assertIn("overlap", compare(old, self.boots("slow", 396, 250)))
            for control in (self.boots("c", 400, None), old):
                control[0]["uboot_ticks"]["bird,spl-ticks"] = "00" * 48
                report = compare(control, new)
                self.assertIn("-200.000  earlier", report)
                self.assertIn("SPL comparison unavailable", report)
                self.assertNotIn("spl_card_to_read", report)
            with self.assertRaisesRegex(ValueError, "reuses boot IDs"):
                compare(old, old)

    def test_profile_orders_measured_intervals(self):
        bench = SimpleNamespace(read_samples=lambda _: [dict(metrics=dict(
            counter_minus_boottime=1400, launcher_start=202, usable=204,
            storage_ready=190, application_ready=1740))], boot_stats=lambda _: {})
        with patch.object(tune, "import_module", return_value=bench), redirect_stdout(io.StringIO()):
            self.assertEqual(tune.profile(None), ["apps", "decode", "early", "render", "storage"])


if __name__ == "__main__":
    unittest.main()
