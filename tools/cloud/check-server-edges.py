#!/usr/bin/env python3
"""Count the clicks of programs that use the sound server: PSP, DS, ports.

    python3 tools/cloud/check-server-edges.py PREFIX

PREFIX is a PipeWire 1.6.12 installed there for this computer, built with
tools/system/pipewire-soft-edge.patch or without it. A small PulseAudio program plays
an even tone. It is sometimes late, pauses twice, and closes its sound or ends
in the middle of it. In an even tone every step from one sample to the next is
small, so a larger one is a click. While it is paused its stream has to rest.
Needs libpulse-dev, wireplumber and dbus-run-session. Exits 1 for a click or a
stream that goes on.
"""
import array
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

PROGRAM = r"""
#include <math.h>
#include <pulse/pulseaudio.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static pa_threaded_mainloop *loop; static pa_sample_spec spec = {PA_SAMPLE_S16LE, 48000, 2};
static unsigned long at, turns; static int late;
static void wake(void *a, void *b) { pa_threaded_mainloop_signal(loop, 0); }
static void done(pa_stream *s, int ok, void *u) { pa_threaded_mainloop_signal(loop, 0); }
static void fill(pa_stream *s, size_t n, void *u) {
    static char b[1 << 20]; unsigned i, c, f = n / pa_frame_size(&spec);
    if (late && ++turns % 40 == 0) usleep(100000);
    for (i = 0; i < f; i++, at++) for (c = 0; c < spec.channels; c++) {
        double v = sin(2 * M_PI * 441 * at / spec.rate) * 16000 / 32768;
        if (spec.format == PA_SAMPLE_S16LE) ((short *)b)[i * spec.channels + c] = 32768 * v;
        else ((float *)b)[i * spec.channels + c] = v; }
    pa_stream_write(s, b, f * pa_frame_size(&spec), NULL, 0, PA_SEEK_RELATIVE); }
static void rest(int ms) { pa_threaded_mainloop_unlock(loop); usleep(ms * 1000); pa_threaded_mainloop_lock(loop); }
int main(int c, char **v) {
    int how = atoi(v[1]), i; pa_context *x; pa_stream *s; late = how & 1;
    if (how & 2) spec = (pa_sample_spec){PA_SAMPLE_FLOAT32LE, 44100, 1};
    loop = pa_threaded_mainloop_new(); x = pa_context_new(pa_threaded_mainloop_get_api(loop), "tone");
    pa_context_set_state_callback(x, (void *)wake, 0); pa_context_connect(x, 0, 0, 0);
    pa_threaded_mainloop_lock(loop); pa_threaded_mainloop_start(loop);
    while (pa_context_get_state(x) != PA_CONTEXT_READY) pa_threaded_mainloop_wait(loop);
    pa_buffer_attr want = {-1, pa_usec_to_bytes(32000, &spec), -1, pa_usec_to_bytes(10000, &spec), -1};
    s = pa_stream_new(x, "tone", &spec, 0); pa_stream_set_state_callback(s, (void *)wake, 0); pa_stream_set_write_callback(s, fill, 0);
    pa_stream_connect_playback(s, 0, &want, PA_STREAM_ADJUST_LATENCY, 0, 0);
    while (pa_stream_get_state(s) != PA_STREAM_READY) pa_threaded_mainloop_wait(loop);
    rest(1200);
    for (i = 0; i < 4; i++) { pa_operation *o = pa_stream_cork(s, !(i & 1), done, 0);
        while (pa_operation_get_state(o) == PA_OPERATION_RUNNING) pa_threaded_mainloop_wait(loop);
        printf(i & 1 ? "goes on\n" : "paused\n"); fflush(stdout); rest((i & 1 ? 300 : 900) + 13 * i + 7 * how); }
    rest(500 + 11 * how);
    if (how & 4) _exit(0);
    pa_stream_disconnect(s); while (pa_stream_get_state(s) != PA_STREAM_TERMINATED) pa_threaded_mainloop_wait(loop);
    pa_context_disconnect(x); return 0; }
"""
SINK = """context.objects = [ { factory = adapter args = { factory.name = support.null-audio-sink
  node.name = kept media.class = Audio/Sink audio.position = [ FL FR ] audio.rate = 48000
  monitor.passthrough = true object.linger = true } } ]
"""
WAYS = 8

prefix = Path(sys.argv[1]).resolve()
lib = next(p.parent for p in prefix.rglob("libpipewire-0.3.so.0"))
with tempfile.TemporaryDirectory(prefix="bird-edges.") as name:
    tmp = Path(name)
    for d in ("run", "home", "config/pipewire/pipewire.conf.d"):
        (tmp / d).mkdir(parents=True, mode=0o700)
    (tmp / "config/pipewire/pipewire.conf.d/sink.conf").write_text(SINK)
    (tmp / "tone.c").write_text(PROGRAM)
    subprocess.run(["cc", "-w", tmp / "tone.c", "-o", tmp / "tone", "-lpulse", "-lm"], check=True)
    env = dict(os.environ, XDG_RUNTIME_DIR=str(tmp / "run"), HOME=str(tmp / "home"),
               XDG_CONFIG_HOME=str(tmp / "config"), PULSE_SERVER=f"unix:{tmp}/run/pulse/native",
               LD_LIBRARY_PATH=str(lib), PIPEWIRE_MODULE_DIR=str(lib / "pipewire-0.3"), SPA_PLUGIN_DIR=str(lib / "spa-0.2"))
    quiet = dict(env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tool = lambda n: str(prefix / "bin" / n)
    server = [subprocess.Popen([tool("pipewire")], **quiet)]
    time.sleep(1)
    server.append(subprocess.Popen(["dbus-run-session", "wireplumber"], start_new_session=True, **quiet))
    time.sleep(2)
    server.append(subprocess.Popen([tool("pipewire-pulse")], **quiet))
    time.sleep(1)
    record = subprocess.Popen([tool("pw-record"), "--target", "kept", "-P", "{ stream.capture.sink = true }",
                               "--rate", "48000", "--format", "f32", "--channels", "2", tmp / "kept.wav"], **quiet)
    time.sleep(1)
    awake = left = 0

    def nodes():
        dump = json.loads(subprocess.run([tool("pw-dump")], env=env, capture_output=True, check=True).stdout)
        return [o["info"]["state"] for o in dump if o["type"].endswith(":Node")
                and o["info"]["props"].get("application.name") == "tone"]
    try:
        for way in range(WAYS):
            run = subprocess.Popen([tmp / "tone", str(way)], env=env, stdout=subprocess.PIPE, text=True)
            for line in run.stdout:
                if line == "paused\n":
                    time.sleep(0.4)
                    awake += nodes() == ["running"]
            assert run.wait(20) == 0
            time.sleep(0.3)
            left += len(nodes())
        assert server[2].poll() is None, "the sound server ended"
        server[2].terminate()
        assert server[2].wait(5) == 0
    finally:
        record.send_signal(signal.SIGINT)
        record.wait(5)
        os.killpg(server[1].pid, signal.SIGTERM)
        for p in server:
            p.terminate()
    data = (tmp / "kept.wav").read_bytes()
data = data[data.index(b"data") + 8:]
sound = array.array("f", data[:len(data) // 8 * 8])[::2]
step = 16000 / 32768 * 2 * math.pi * 441 / 48000
clicks, last = [], -99
for i in range(1, len(sound)):
    jump = abs(sound[i] - sound[i - 1])
    if jump > 1.5 * step:
        if i - last > 48:
            clicks.append(0.0)
        clicks[-1], last = max(clicks[-1], jump), i
heard = sum(abs(v) > 0.01 for v in sound) / 48000
print(f"{WAYS} programs, {heard:.1f} s of tone, {len(clicks)} clicks"
      + (f", the largest {max(clicks):.2f} of full scale" if clicks else "")
      + f", {awake} paused streams still running, {left} left behind")
if heard < WAYS:
    sys.exit("The tone was hardly heard, so this says nothing")
sys.exit(bool(clicks or awake or left))
