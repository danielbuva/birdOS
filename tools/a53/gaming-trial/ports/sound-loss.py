#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Does SDL2 keep taking samples while its PipeWire server is gone?

Work on a private socket with a silent stereo sink. Only the server started
here is ever stopped. The session on the real output stays up throughout.
"""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile
from time import monotonic, sleep

HERE = Path(__file__).resolve().parent
NAME = "speed-audio"
OUTPUT = """{ direction: Output, mode: dsp, monitor: false,
  format: { mediaType: audio, mediaSubtype: raw, format: F32P,
            rate: 48000, channels: 2, position: [ FL FR ] } }"""


def check_unit():
    battery = Path("/sys/class/power_supply/battery")
    usb = battery.with_name("axp20x-usb")
    assert 20 <= int((battery / "capacity").read_text()) <= 70
    assert int((battery / "voltage_now").read_text()) > 3500000
    assert int((usb / "online").read_text()) and 4750000 <= int((usb / "voltage_now").read_text()) <= 5250000
    assert all((d / "health").read_text().strip() == "Good" for d in (battery, usb))
    assert max(int(p.read_text()) for p in Path("/sys/class/thermal").glob("thermal_zone*/temp")) < 68000
    assert Path("/run/bird-shadow/copies").is_file() and not Path("stop").exists()
    playing = Path("/run/bird/playing")
    assert not playing.exists() or not playing.read_bytes()


def mapped(pid, library):
    """A loader can ignore a failed preload and run with another copy."""
    st = Path(library).stat()
    for row in Path(f"/proc/{pid}/maps").read_text().splitlines():
        _, mode, _, device, inode, *_ = row.split()
        major, minor = (int(x, 16) for x in device.split(":"))
        if "x" in mode and os.makedev(major, minor) == st.st_dev and int(inode) == st.st_ino:
            return True
    return False


class Graph:
    def __init__(self, root):
        self.env = dict(PATH="/usr/bin:/bin", HOME=root, XDG_RUNTIME_DIR=root,
                        PIPEWIRE_RUNTIME_DIR=root, PIPEWIRE_REMOTE=NAME)
        self.root = root
        self.server = None

    def call(self, program, *args):
        return sp.check_output([program, "-r", NAME, *args], env=self.env, text=True, timeout=2)

    def snapshot(self):
        nodes, ports, links = {}, {}, []
        for obj in json.loads(self.call("pw-dump", "-N")):
            info = obj.get("info", {})
            props = info.get("props", {})
            kind = obj["type"].rsplit(":", 1)[-1]
            if kind == "Node":
                nodes[obj["id"]] = props
            elif kind == "Port" and props.get("audio.channel") in ("FL", "FR"):
                ports[int(props["node.id"]), props["port.direction"], props["audio.channel"]] = obj["id"]
            elif kind == "Link" and info.get("state") == "active":
                links.append((info["output-node-id"], info["input-node-id"]))
        sink, = (i for i, p in nodes.items() if p.get("node.name") == "speed-null")
        streams = [i for i, p in nodes.items() if p.get("media.class") == "Stream/Output/Audio"]
        assert len(streams) <= 1
        return sink, streams[0] if streams else None, ports, links

    def start(self):
        assert self.server is None
        self.server = sp.Popen(["pipewire", "-c", HERE / "silent.conf"], cwd=self.root,
                               env=dict(self.env, PIPEWIRE_CORE=NAME))
        end = monotonic() + 3
        while self.server.poll() is None and monotonic() < end:
            if (self.root / NAME).is_socket():
                try:
                    self.snapshot()
                    return
                except (sp.CalledProcessError, ValueError):
                    pass
            sleep(.02)
        raise RuntimeError("Private PipeWire server did not start")

    def stop(self):
        if self.server is not None:
            self.server.kill()
            self.server.wait(3)
            self.server = None

    def connect(self, client, timeout):
        """Do the session manager's part. Both links must reach active."""
        start = monotonic()
        configured = sent = False
        while client.poll() is None and monotonic() - start < timeout:
            sink, stream, ports, links = self.snapshot()
            if stream is not None:
                if links == [(stream, sink)] * 2:
                    return round((monotonic() - start) * 1000)
                if not configured and (stream, "out", "FL") not in ports:
                    self.call("pw-cli", "set-param", str(stream), "PortConfig", OUTPUT)
                    configured = True
                elif not sent and all((stream, "out", k) in ports and
                                      (sink, "in", k) in ports for k in ("FL", "FR")):
                    for k in ("FL", "FR"):
                        self.call("pw-link", str(ports[stream, "out", k]), str(ports[sink, "in", k]))
                    sent = True
            sleep(.025)
        raise RuntimeError(f"Stereo did not connect. Client exit {client.poll()}, graph {self.snapshot()}")

    @contextmanager
    def play(self, command, env, samples):
        try:
            self.start()
            client = sp.Popen(command, env=dict(self.env, **env), cwd=self.root, stdout=samples)
            try:
                yield client
            finally:
                if client.poll() is None:
                    client.kill()
                    client.wait(3)
        finally:
            self.stop()


def test(graph, env, kind, rate, period, delay):
    span = 8500 if delay == 2000 else 5100 if delay == 50 else 3300
    command = [HERE / "sound-clock", kind, str(rate), str(period), str(span)]
    with tempfile.TemporaryFile(mode="w+t", dir=graph.root) as out:
        with graph.play(command, env, out) as client:
            first = graph.connect(client, 2)
            if "LD_PRELOAD" in env:
                assert mapped(client.pid, env["LD_PRELOAD"]), "Wrong SDL library"
            sleep(.7)
            again = None
            if delay is not None:
                graph.stop()
                if delay > 0:
                    sleep(delay / 1000)
                    graph.start()
                    again = graph.connect(client, 4.5)
            client.wait(span / 1000 + 3)
        out.seek(0)
        rows = out.read().splitlines()
    assert not client.returncode and rows and rows[0].startswith("init pipewire "), rows[:3]
    assert rows[-1].startswith("done "), rows[-3:]
    counts = [tuple(map(int, row.split()[1:])) for row in rows if row.startswith("at ")]
    assert len(counts) >= span // 100 - 1, counts[-3:]
    ms, n, _ = counts[-1]
    ratio = 1000 * n / (rate * ms)
    t, frames, _ = counts[-9]
    last = 1000 * (n - frames) / (rate * (ms - t))
    longest = missing = 0
    for _, _, taken in counts:
        missing = 0 if taken else missing + 1
        longest = max(missing, longest)
    print(json.dumps(dict(kind=kind, rate=rate, period=period, delay=delay, first_ms=first, again_ms=again,
                          fraction=round(ratio, 4), last=round(last, 4), empty=longest)), flush=True)
    assert ms >= span and longest <= 1 and .90 < ratio < 1.12 and .87 < last < 1.13


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Checks require assertions")
    ask = argparse.ArgumentParser(description=__doc__)
    ask.add_argument("--sdl", type=Path, help="use this SDL2 library for the client")
    ask.add_argument("--unit", action="store_true", help="check power, temperature and covers on the handheld")
    opt = ask.parse_args()
    env = {"SDL_AUDIODRIVER": "pipewire"}
    if opt.sdl:
        env["LD_PRELOAD"] = str(opt.sdl.resolve(strict=True))
    if opt.unit:
        check_unit()
    with tempfile.TemporaryDirectory(prefix="audio-", dir="/run/bird-lab" if opt.unit else None) as folder:
        graph = Graph(Path(folder).resolve())
        test(graph, env, "queue", 48000, 512, None)
        for params in (("queue", 48000, 512), ("callback", 44100, 1024), ("queue", 32000, 256)):
            for ms in (50, 2000, -1):
                if opt.unit:
                    check_unit()
                test(graph, env, *params, ms)
