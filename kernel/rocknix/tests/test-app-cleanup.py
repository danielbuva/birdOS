#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A failed button test must not leave the app running or its panel on disk."""
import gc
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "apps/kit"))
from try_app import App

with tempfile.TemporaryDirectory() as folder:
    tempfile.tempdir = folder
    try:
        App([str(Path(folder) / "absent")])
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("missing app started")
    assert not list(Path(folder).iterdir()), "failed start left a panel"

    app = App([sys.executable, "-B", "-c", "import time; time.sleep(30)"])
    child, pad = app.process, app.pad
    try:
        assert child.poll() is None
        del app  # A failed assertion bypassed end().
        gc.collect()
        assert child.poll() is not None, "button test left its app running"
        assert not list(Path(folder).iterdir()), "button test left a panel"
        try:
            os.fstat(pad)
        except OSError:
            pass
        else:
            raise AssertionError("button test left its pipe open")
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()

    app = App([sys.executable, "-B", "-c", "raise SystemExit(7)"])
    assert app.end() == 7
    assert not list(Path(folder).iterdir())

print("ok - failed start, missed end and normal exit clean up the simulated app")
