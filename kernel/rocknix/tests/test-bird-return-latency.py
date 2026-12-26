#!/usr/bin/env python3
"""Offline tests for the exit-to-menu latency probe's host side."""

import io
import json
import os
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import runpy
import shlex
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
RETURN = runpy.run_path(str(ROOT / "bird-return-latency.py"))
LINES = [
    dict(kind="ready", auto=8.0),
    dict(kind="session", index=0),
    dict(kind="return", index=0, helper=12.0, provider=180.0, cleanup=240.0, supervisor=250.0,
         menu=320.0, session_log="a.log", auto=True),
    dict(kind="session", index=1),
    dict(kind="return", index=1, helper=10.0, provider=None, cleanup=230.0, supervisor=245.0,
         menu=300.0, session_log="b.log", auto=True),
    dict(kind="done"),
]


class ReturnTests(unittest.TestCase):
    def test_device_probe_compiles(self):
        compile(RETURN["DEVICE_PROBE"], "probe", "exec")

    def test_opens_by_itself_and_counts_what_is_left(self):
        device = {}
        with patch.object(sys, "argv", ["probe", "2", "8", "a,down", "12"]):
            exec(RETURN["DEVICE_PROBE"].split('emit(kind="ready"')[0], device)
        self.assertEqual((device["OPEN"], device["REST"]), (["a", "down"], 12))
        sent = []
        device["open_input"] = lambda write: 99
        with patch("os.write", lambda fd, data: sent.append(data)), patch("os.close"), patch("time.sleep"):
            device["press"](["a", "down"])
        keys = [device["EVENT"].unpack_from(data)[2:] for data in sent]
        self.assertEqual(keys, [(1, 305, 1), (1, 305, 0), (1, 545, 1), (1, 545, 0)])

        files = {
            "/proc/self/mountinfo": (
                "1 0 8:1 / / rw - ext4 /dev/root rw\n"
                "2 1 7:0 / /run/bird/apps/one ro - squashfs /dev/loop0 ro\n"
                "3 1 7:2 / /run/bird/apps-old ro - squashfs /dev/loop2 ro\n"
            ),
            "/proc/meminfo": "MemFree: 125 kB\nMemAvailable: 300 kB\nCached: 90 kB\nSlab: 12 kB\n",
        }
        directories = {
            "/sys/block": ["loop0", "loop1", "loop2", "sda"],
            "/proc": ["1", "52", "52abc", "self"],
            "/sys/fs/cgroup/system.slice": ["bird-hook-after-game.scope", "bird-hooks.scope", "x.scope"],
        }
        backing = {"/sys/block/loop0/loop/backing_file", "/sys/block/loop2/loop/backing_file"}
        with patch.dict(device, open=lambda path: io.StringIO(files[path])), \
                patch("os.listdir", directories.__getitem__), patch("os.path.exists", backing.__contains__):
            self.assertEqual(device["left"](), dict(mounts=3, apps=1, loops=2, processes=2, hooks=1,
                                                    memfree=125, memavailable=300, cached=90, slab=12))

        # Also read the host's real process and memory counts on Linux.
        if sys.platform != "linux":
            print("skip - the host's live process and memory counts need Linux")
            return
        groups = ["bird-hook-after-game.scope", "x.scope"]
        real = os.listdir
        with patch("os.listdir", lambda path: groups if "cgroup" in path else real(path) if Path(path).is_dir() else []):
            left = device["left"]()
        self.assertEqual((left["hooks"], left["apps"]), (1, 0))
        self.assertTrue(left["mounts"] and left["processes"] and left["memavailable"])

    def test_trial_takes_lines_away_and_puts_them_back(self):
        path = ROOT / "tools/apps/after-game-trial.py"
        trial = runpy.run_path(str(path))
        self.assertEqual(trial["order"](5), ["with", "without", "without", "with", "with"])
        text = "bird-apps 1\napp\ta1\t1\t1\t9\tA\non\ta1\tafter-game\tauto\tx\napp\tb1\t1\t1\t9\tB\nend\t3\n"
        with tempfile.TemporaryDirectory() as tmp:
            card, kept = Path(tmp, "list"), Path(tmp, "kept")
            card.write_text(text)
            device = {"__name__": "device"}
            exec(trial["LIST"], device)
            device.update(LIST=str(card), KEPT=str(kept), HOMES=tmp + "/")
            device["main"]("without", ["a1"])
            self.assertEqual(card.read_text(), "bird-apps 1\napp\tb1\t1\t1\t9\tB\nend\t1\n")
            device["main"]("with", ["a1"])
            self.assertEqual(card.read_text(), text)
            device["main"]("without", ["a1"])
            Path(tmp, "a1").mkdir()
            Path(tmp, "a1/auto").touch()
            for apps in (["a1"], ["gone"]):
                with self.assertRaises(SystemExit):
                    device["main"]("without", apps)
            device["main"]("restore", ["x"])
            self.assertEqual((card.read_text(), kept.exists()), (text, False))
            out = Path(tmp, "out/00-with")
            out.mkdir(parents=True)
            row = dict(kind="return", index=1, provider=111.0, cleanup=112.0, supervisor=117.0, menu=122.0, left=dict(mounts=40))
            (out / "return.jsonl").write_text(json.dumps(row) + "\n")
            with patch("builtins.print") as said:
                trial["report"](Path(tmp, "out"))
            self.assertIn("mounts", str(said.call_args_list))

    def test_session_identity_and_automatic_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            current = root / "content-session.pid"
            token = "ae8a7942-210-3500"
            log = root / "stock-root-content-ae8a7942-13113-kind1.log"
            state = root / f"content-runner-{token}.state"
            device = {}
            with patch.object(sys, "argv", ["probe", "1", "8"]):
                exec(RETURN["DEVICE_PROBE"].split('emit(kind="ready"')[0], device)
            device.update(RUN=tmp, LOG=tmp, SESSION=str(current))
            current.write_text(f"session_token={token}\n")
            self.assertIsNone(device["current_session"]())
            state.write_text(f"session_log={log}\n")
            self.assertEqual(device["current_session"](), (token, str(log)))
            with patch("subprocess.Popen") as spawn:
                device["auto_exit"](token)
                env = spawn.call_args.kwargs["env"]
                self.assertEqual(env["BIRD_EXPECTED_SESSION_TOKEN"], token)
                self.assertEqual(env["BIRD_REQUIRE_SESSION_RECORD"], "1")
                current.write_text("session_token=ae8a7942-211-3600\n")
                with self.assertRaises(SystemExit):
                    device["auto_exit"](token)
                spawn.assert_called_once()
            log.write_text("stage uptime=1.00\nstage uptime=3.25\nstage uptime=8.00\n")
            self.assertEqual(device["uptime_after"](log, "stage", 3.0, 4.0), 3.25)
            self.assertIsNone(device["uptime_after"](log, "stage", 2.0, 2.5))
            self.assertIsNone(device["uptime_after"](log, "stage", 0.5, 4.0))
            self.assertEqual(device["uptime_after"](log, "stage", 3.253, 4.0), 3.253)
            self.assertIsNone(device["uptime_after"](log, "stage", 3.261, 4.0))
            self.assertIsNone(device["uptime_after"](log, "stage", 3.253, 8.5))

    def test_native_log_matches_live_lease_and_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            device = {}
            with patch.object(sys, "argv", ["probe", "1", "8"]):
                exec(RETURN["DEVICE_PROBE"].split('emit(kind="ready"')[0], device)
            current = Path(tmp) / "content-session.pid"
            device.update(RUN=tmp, LOG=tmp, SESSION=str(current))
            token = "ae8a7942-210-3500"
            lease = Path(tmp) / f"content-runner-{token}.state"
            record = f"session_token={token}\nunit=bird-content-ae8a7942-210-3501.scope\n"
            current.write_text(record)
            lease.write_text(f"version=3\nsession_token={token}\n")
            path = tmp + "/stock-root-content-ae8a7942-3501-kind1.log"
            with patch("os.readlink", return_value=path) as link:
                self.assertEqual(device["current_session"](), (token, path))
                link.assert_called_once_with("/proc/210/fd/1")
                for wrong in [path.replace("3501", "3500"), path + " (deleted)",
                              path.replace("kind1", "portmaster"), tmp + "/latest.log"]:
                    link.return_value = wrong
                    self.assertIsNone(device["current_session"]())
                link.side_effect = FileNotFoundError
                self.assertIsNone(device["current_session"]())
                link.side_effect = None
                link.return_value = path
                current.write_text(record.replace("-210-3501", "-211-3501"))
                self.assertIsNone(device["current_session"]())
                current.write_text(record)
                lease.write_text(f"version=3\nsession_token={token}0\nsession_log={path}\n")
                self.assertIsNone(device["current_session"]())
                lease.write_text(f"version=3\nsession_token={token}\n")

                def changed(_):
                    current.write_text(record.replace(token, token + "0"))
                    return path

                link.side_effect = changed
                self.assertIsNone(device["current_session"]())

    def test_run_summarizes_each_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            canned = root / "canned.jsonl"
            canned.write_text("".join(json.dumps(line) + "\n" for line in LINES))
            fake = root / "bird-usb.sh"
            fake.write_text(f"#!/bin/sh\ncat >/dev/null\nexec cat {shlex.quote(str(canned))}\n")
            fake.chmod(0o755)
            with patch.dict("os.environ", BIRD_BENCH_USB=str(fake)), \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                status = RETURN["main"](["-n", "2", "--auto-exit", "8", "--out", str(root)])
            self.assertEqual(status, 0)
            summary = json.loads((root / "return-summary.json").read_text())
            self.assertEqual(summary["menu"]["median"], 310.0)
            self.assertEqual(summary["provider"]["n"], 1)
            self.assertEqual(summary["returns"], 2)
            partial = [dict(row, menu=None) if row.get("index") == 1 else row for row in LINES]
            canned.write_text("".join(json.dumps(line) + "\n" for line in partial))
            with patch.dict("os.environ", BIRD_BENCH_USB=str(fake)), redirect_stdout(io.StringIO()):
                self.assertEqual(RETURN["main"](["-n", "2", "--out", str(root)]), 1)


if __name__ == "__main__":
    unittest.main()
