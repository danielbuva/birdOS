# SPDX-License-Identifier: GPL-2.0-or-later
"""Inputs for host tours. The runner owns one empty folder per invocation."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile


def once(name, inputs, create):
    """Build in private. Two tours starting together see only a finished copy."""
    shared = Path(os.environ["BIRD_TEST_FIXTURES"])
    key = hashlib.sha256(json.dumps(inputs).encode()).hexdigest()
    result = shared / f"{name}-{key}"
    if not result.exists():
        with result.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if not result.exists():
                with tempfile.TemporaryDirectory(dir=shared) as tmp:
                    new = Path(tmp) / "new"
                    create(new)
                    new.rename(result)
    return result


def copy_card(card, inputs, create):
    shutil.copytree(once("card", inputs, create), card, symlinks=True)

