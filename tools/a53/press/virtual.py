#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the generated button games on the offline Linux display in virtual.c."""
import argparse
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import time

LAB = Path("/run/bird-lab")
PERIOD = 813 * 533 * 1000000 // 26000
ARMS = {"two": (2, False), "three": (3, False), "late": (2, True),
        "shrink": (4, False), "both": (4, True), "tv": (4, True), "fence": (4, True)}


def sandbox():
    mounts = set()
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        fields = line.split()
        if fields[fields.index("-") + 1] == "tmpfs":
            mounts.add(fields[4])
    for directory in ("/run/bird", str(LAB), "/run/udev", "/dev/input", "/storage"):
        if directory not in mounts or any(Path(directory).iterdir()):
            raise SystemExit("Requires a disposable container and empty tmpfs on " + directory)


def inject(pad, child, start, pairs):
    edges = []
    time.sleep(start)
    for i in range(pairs * 2):
        if child.poll() is not None:
            raise RuntimeError("game ended before all edges")
        now = time.monotonic_ns()
        due = (now // PERIOD + 6) * PERIOD + (i * 17 % 41) * PERIOD // 41
        time.sleep((due - now) / 1e9)
        when = time.monotonic_ns()
        down = 1 - i % 2
        stamp = when // 10**9, when % 10**9 // 1000
        seq = struct.pack("<qqHHi", *stamp, 1, 305, down) + struct.pack("<qqHHi", *stamp, 0, 0, 0)
        before = time.monotonic_ns()
        if os.write(pad, seq) != len(seq):
            raise RuntimeError("short pad write")
        edges.append((down, before, time.monotonic_ns()))
    return edges


def run(args, pad, arm, out, home):
    out.mkdir()
    images, auto = ARMS[arm]
    env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home), XDG_RUNTIME_DIR=str(home),
               BIRD_PACE_BUDGET_US=str(args.budget_us), PAN_GPU_ID="7093", BIRD_LAB_PAD="/dev/input/event4",
               LIBGL_DRIVERS_PATH=str(args.lib / "dri"))
    env.pop("BIRD_TEST_TV", None)
    env.pop("BIRD_TEST_NO_FENCE", None)
    if arm == "tv":
        env["BIRD_TEST_TV"] = "1"
    if arm == "fence":
        env["BIRD_TEST_NO_FENCE"] = "1"
    settings = dict(video_driver="glcore", video_context_driver="kms", video_vsync=True, video_fullscreen=True,
                    video_swap_interval=1, video_max_swapchain_images=images, video_threaded=False,
                    video_frame_delay_auto=auto, video_frame_delay=0, audio_driver="pipewire", audio_enable=True,
                    audio_sync=True, audio_latency=args.ring_ms, audio_out_rate=48000, input_driver="null",
                    input_joypad_driver="udev", input_autodetect_enable=False, input_player1_joypad_index=0,
                    input_player1_a_btn=1, menu_driver="rgui",
                    rgui_show_start_screen=False, savestate_auto_save=False, savestate_auto_load=False,
                    history_list_enable=False, core_info_cache_enable=False, config_save_on_exit=False)
    if args.poll is not None:
        settings["input_poll_type_behavior"] = args.poll
    for name in ("savefile", "savestate", "system"):
        (home / name).mkdir()
        settings[name + "_directory"] = home / name
    config = home / "ra.cfg"
    config.write_text("".join(f'{k} = "{str(v).lower() if isinstance(v, bool) else v}"\n'
                              for k, v in settings.items()))
    with (LAB / "frame-clock").open("xb") as f:
        f.truncate(64 + 40 * 65536)
    preload = ":".join(str(args.kit / name) for name in ("record.so", "virtual.so", "mesa.so"))
    command = [args.lib / "ld-linux-aarch64.so.1", "--inhibit-cache", "--library-path",
               f"{args.lib}:{args.lib}/pulseaudio:{args.extra_libs}", "--preload", preload,
               args.exe, "-v", "-c", config, "-L", args.kit / "button.so", f"--max-frames={args.frames}", args.game]
    with (out / "log").open("xb") as log:
        child = subprocess.Popen(command, env=env, cwd=LAB, stdout=log, stderr=log)
        try:
            edges = inject(pad, child, args.settle, args.pairs)
            if child.wait(timeout=args.frames / 30 + 10):
                raise RuntimeError("nonzero exit")
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
    (out / "edges").write_text(json.dumps(edges) + "\n")
    for name in ("frame-clock", "trace", "costs"):
        shutil.move(LAB / name, out / name)
    print(arm, out, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("kit", "lib", "exe", "core", "game", "out"):
        p.add_argument("--" + name, type=lambda s: Path(s).resolve(), required=True)
    p.add_argument("--extra-libs", default="")
    p.add_argument("--poll", type=int, choices=(0, 1, 2), help="omit to use the default")
    p.add_argument("--ring-ms", type=int, choices=(40, 48, 64), default=64)
    p.add_argument("--pairs", type=int, default=20)
    p.add_argument("--settle", type=float, default=12.0)
    p.add_argument("--frames", type=int, default=1100)
    p.add_argument("--budget-us", type=int, required=True)
    p.add_argument("modes", choices=ARMS, nargs="+")
    a = p.parse_args()
    if a.game.name not in ("ZZTEST-button.gb", "ZZTEST-button.gba", "ZZTEST-button.sfc"):
        p.error("use a generated button game")
    if not (0 <= a.budget_us <= 100000 and 2 <= a.frames <= 6500 and 0 <= a.settle <= 100 and
            1 <= a.pairs <= 200 and a.settle + .24 * a.pairs + .2 < a.frames / 60):
        p.error("invalid allowance or too little time for the selected presses")
    sandbox()
    a.out.mkdir()
    (LAB / "frame-core.so").symlink_to(a.core)
    Path("/run/udev/data").mkdir()
    Path("/run/udev/data/c13:68").write_text("E:ID_INPUT_JOYSTICK=1\n")
    path = "/dev/input/event4"
    os.mkfifo(path, 0o600)
    pad = os.open(path, os.O_RDWR | os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        for arm in a.modes:
            with tempfile.TemporaryDirectory() as home:
                run(a, pad, arm, a.out / arm, Path(home))
    finally:
        os.close(pad)


if __name__ == "__main__":
    main()
