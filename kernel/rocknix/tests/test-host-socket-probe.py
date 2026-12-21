#!/usr/bin/env python3
"""Verify policy failures skip and fixture failures remain hard errors."""

import contextlib
import errno
import io
from pathlib import Path
import runpy
from unittest.mock import patch

probe = runpy.run_path(str(Path(__file__).with_name("probe-host-socket.py")))["probe"]

for error in (errno.EPERM, errno.EAFNOSUPPORT):
    with patch("socket.socket", side_effect=OSError(error, "control")):
        with contextlib.redirect_stdout(io.StringIO()) as report:
            assert probe("unix-stream", "unused") == 77
        assert report.getvalue().startswith("SKIP: ")

for error in (errno.EADDRINUSE, errno.ENAMETOOLONG, errno.EACCES):
    with patch("socket.socket") as factory:
        sock = factory.return_value.__enter__.return_value
        sock.bind.side_effect = OSError(error, "fixture failure")
        try:
            probe("unix-stream", "unused")
        except OSError as exc:
            assert exc.errno == error
        else:
            raise AssertionError(f"fixture error was swallowed: {error}")

print("host socket probe distinguishes capability and fixture errors")
