#!/usr/bin/env python3
"""Check which ARM64 tools run before a fixture, without requiring a toolkit."""
import contextlib
import io
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
main = runpy.run_path(str(ROOT / "tools/cloud/run-arm64-budgets.py"))["main"]
FIXTURE = "test-vulkan-text-first-picture-budgets.py"


def trial(guest, version="10.0.13", failed_tool=None):
    checked = []

    def probe(args, *, env, text):
        tool = Path(args[0]).name
        checked.append(tool)
        assert args[1:] == ["--version"] and text
        if tool == failed_tool:
            raise subprocess.CalledProcessError(127, args)
        if tool == "clang":
            return "Debian clang version 19.1.7 (3+b1)\n"
        if tool == "qemu-aarch64":
            return "qemu-aarch64 version 10.0.13 (Debian)\n"
        assert guest and args[0] == env["BIRD_V4_QEMU"]
        return f"QEMU emulator version {version} (Debian)\n"

    with TemporaryDirectory() as tmp:
        logs = Path(tmp) / "logs"
        argv = ["budgets", tmp, "--logs", str(logs), "--only", FIXTURE]
        if guest:
            argv.append("--guest")
        with patch.object(sys, "argv", argv), patch.object(subprocess, "check_output", probe), \
                patch.object(subprocess, "run") as run, contextlib.redirect_stdout(io.StringIO()):
            run.return_value.returncode = 0
            if failed_tool or version != "10.0.13":
                try:
                    main()
                except (SystemExit, subprocess.CalledProcessError) as error:
                    if failed_tool:
                        assert isinstance(error, subprocess.CalledProcessError) and error.returncode == 127
                    else:
                        assert isinstance(error, SystemExit) and 'unmatched tool' in str(error)
                    assert not logs.exists()
                    run.assert_not_called()
                else:
                    raise AssertionError(f"ran a fixture with {version=} {failed_tool=}")
            else:
                assert not main()
                run.assert_called_once()
                assert ("--guest-memory" in run.call_args.args[0]) == guest
        assert checked == ["clang", "qemu-aarch64"] + (["qemu-system-aarch64"] if guest else [])


trial(False)
trial(True)
trial(True, failed_tool="qemu-system-aarch64")
trial(True, version="10.0.12")
trial(True, version="10.0.130")
