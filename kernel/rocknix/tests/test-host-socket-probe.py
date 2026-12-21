#!/usr/bin/env python3
"""Verify policy failures skip and fixture failures remain hard errors."""

import contextlib
import errno
import io
from pathlib import Path
import runpy
import socket
from unittest.mock import call, patch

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

# Confirm that the pathname probe uses the actual listener and client type.
with patch("socket.socket") as factory, patch("os.unlink") as unlink:
    sock = factory.return_value.__enter__.return_value
    assert probe("unix-seqpacket", "control") == 0
    assert factory.call_args_list == [call(socket.AF_UNIX, socket.SOCK_SEQPACKET)] * 2
    assert sock.method_calls == [call.bind("control"), call.listen(1), call.connect("control")]
    unlink.assert_called_once_with("control")

for error, expected in ((errno.EPERM, 77), (errno.EACCES, None), (errno.ECONNREFUSED, None)):
    with patch("socket.socket") as factory, patch("os.unlink") as unlink:
        sock = factory.return_value.__enter__.return_value
        sock.connect.side_effect = OSError(error, "connect control")
        with contextlib.redirect_stdout(io.StringIO()) as report:
            try:
                assert probe("unix-seqpacket", "control") == expected == 77
            except OSError as exc:
                assert expected is None and exc.errno == error
        if expected == 77:
            assert "SKIP: host cannot connect unix-seqpacket socket" in report.getvalue()
        unlink.assert_called_once_with("control")

print("host socket probe distinguishes capability and fixture errors")
