#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The reader of a picture's jobs for the graphics chip (tools/a53/gpu-frame.c) counts what a program hands over."""
import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if platform.system() != "Linux":
    print("SKIP: the reader stands between a program and Linux's ioctl")
    sys.exit(77)
cc = os.environ.get("CC", "cc")
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    flags = ["-O2", "-Wall", "-Wextra", "-Werror"]
    subprocess.run([cc, *flags, "-shared", "-fPIC", str(ROOT / "tools/a53/gpu-frame.c"), "-o", str(d / "gpu-frame.so"), "-ldl"], check=True)
    subprocess.run([cc, *flags, str(ROOT / "kernel/rocknix/tests/gpu-frame-host.c"), "-o", str(d / "host"), "-ldl"], check=True)
    (d / "egl.c").write_text("unsigned eglSwapBuffers(void *a, void *b) { (void)a; (void)b; return 7; }\n")
    subprocess.run([cc, *flags, "-shared", "-fPIC", str(d / "egl.c"), "-o", str(d / "libegl.so")], check=True)
    for way, ends in ((["flip"], "page flip"), (["swap", str(d / "libegl.so")], "eglSwapBuffers")):
        out = d / "out.gf"
        env = dict(os.environ, LD_PRELOAD=str(d / "gpu-frame.so"), BIRD_GPU_FRAME=str(out), BIRD_GPU_FRAME_ANY="1")
        subprocess.run([str(d / "host"), *way], env=env, check=True)
        got = json.loads(subprocess.run([sys.executable, "-B", str(ROOT / "tools/a53/gpu_frame.py"), str(out), "--json"],
                                        check=True, capture_output=True, text=True).stdout)
        # Six ends make five whole pictures. What comes before the first end belongs to none.
        assert got["pictures"] == 5 and got["ends_at"] == ends and not got["full"], got
        assert got["geometry"] == {"median": 3, "p95": 3, "worst": 3}, got
        assert got["pixels"] == {"median": 2, "p95": 2, "worst": 2}, got
        assert got["threads"]["worst"] == 1 and got["wait_ms"]["worst"] < 5 and got["ms"]["median"] > 0, got
        assert "busy" in got, got          # /dev/null has no counters, and the summary says so
        out.unlink()
    # A program that hands over nothing leaves a record that is already there alone (seen on a handheld: a helper emptied a game's file).
    (d / "out.gf").write_bytes(b"kept")
    subprocess.run(["/bin/true"], env=dict(os.environ, LD_PRELOAD=str(d / "gpu-frame.so"), BIRD_GPU_FRAME=str(d / "out.gf")), check=True)
    assert (d / "out.gf").read_bytes() == b"kept"
    (d / "out.gf").unlink()
    # Without the variable it records nothing and writes nothing.
    subprocess.run([str(d / "host"), "flip"], env=dict(os.environ, LD_PRELOAD=str(d / "gpu-frame.so")), check=True)
    assert not (d / "out.gf").exists()
print("ok")
