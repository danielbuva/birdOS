#!/usr/bin/env python3
"""Count the clicks in a real RetroArch's sound: pauses, late pictures, the end.

    unshare -m python3 tools/cloud/check-sound-edges.py RETROARCH INCLUDE

RETROARCH is a host build with birdOS's patches and PipeWire, INCLUDE its
libretro-common/include. A core that plays one even tone runs on a real sound
server with an output that only keeps what arrives. In an even tone every step
from one sample to the next is small, so a larger one is a click. Needs
pipewire, wireplumber and dbus-run-session. Exits 1 when it hears one.
"""
import array
import math
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time

CORE = r"""
#include <libretro.h>
#include <math.h>
#include <string.h>
#include <time.h>
static retro_video_refresh_t video; static retro_audio_sample_batch_t sound;
static retro_input_poll_t poll_input; static unsigned long at, pictures;
void retro_set_environment(retro_environment_t e) {}
void retro_set_video_refresh(retro_video_refresh_t v) { video = v; }
void retro_set_audio_sample(retro_audio_sample_t a) {}
void retro_set_audio_sample_batch(retro_audio_sample_batch_t a) { sound = a; }
void retro_set_input_poll(retro_input_poll_t p) { poll_input = p; }
void retro_set_input_state(retro_input_state_t s) {}
void retro_init(void) {} void retro_deinit(void) {} void retro_reset(void) {}
unsigned retro_api_version(void) { return 1; } unsigned retro_get_region(void) { return 0; }
void retro_get_system_info(struct retro_system_info *i) {
    memset(i, 0, sizeof(*i)); i->library_name = "Tone"; i->library_version = "1"; i->valid_extensions = "bin"; }
void retro_get_system_av_info(struct retro_system_av_info *i) {
    memset(i, 0, sizeof(*i)); i->geometry.base_width = i->geometry.max_width = 160;
    i->geometry.base_height = i->geometry.max_height = 144; i->timing.fps = 60; i->timing.sample_rate = 48000; }
void retro_set_controller_port_device(unsigned a, unsigned b) {}
void retro_run(void) {
    static unsigned short picture[160 * 144]; short b[1600];
    poll_input();
    if (++pictures % 50 == 0) nanosleep(&(struct timespec){0, 100000000}, NULL);
    for (int i = 0; i < 800; i++, at++) b[2 * i] = b[2 * i + 1] = 16000 * sin(2 * M_PI * 441 * at / 48000);
    sound(b, 800); video(picture, 160, 144, 320); }
size_t retro_serialize_size(void) { return 8; }
bool retro_serialize(void *d, size_t s) { memcpy(d, &at, 8); return 1; }
bool retro_unserialize(const void *d, size_t s) { memcpy(&at, d, 8); return 1; }
void retro_cheat_reset(void) {} void retro_cheat_set(unsigned a, bool b, const char *c) {}
bool retro_load_game(const struct retro_game_info *g) { return 1; } void retro_unload_game(void) {}
bool retro_load_game_special(unsigned a, const struct retro_game_info *b, size_t c) { return 0; }
void *retro_get_memory_data(unsigned i) { return 0; } size_t retro_get_memory_size(unsigned i) { return 0; }
"""
SINK = """context.objects = [ { factory = adapter args = { factory.name = support.null-audio-sink
  node.name = kept media.class = Audio/Sink audio.position = [ FL FR ] audio.rate = 48000
  monitor.passthrough = true object.linger = true } } ]
"""
CONFIG = """video_driver = "null"
audio_driver = "pipewire"
audio_latency = "64"
input_driver = "null"
input_joypad_driver = "null"
menu_driver = "null"
network_cmd_enable = "true"
network_cmd_port = "55355"
savestate_auto_save = "true"
savestate_directory = "{0}"
savefile_directory = "{0}"
config_save_on_exit = "false"
pause_nonactive = "false"
"""
GAMES = 6

exe, include = sys.argv[1:]
Path("/run/bird").mkdir(exist_ok=True)
subprocess.run(["mount", "-t", "tmpfs", "none", "/run/bird"], check=True)
with tempfile.TemporaryDirectory(prefix="bird-edges.") as name:
    tmp = Path(name)
    for d in ("run", "home", "saves", "config/pipewire/pipewire.conf.d"):
        (tmp / d).mkdir(parents=True, mode=0o700)
    (tmp / "config/pipewire/pipewire.conf.d/sink.conf").write_text(SINK)
    (tmp / "ra.cfg").write_text(CONFIG.format(tmp / "saves"))
    (tmp / "core.c").write_text(CORE)
    (tmp / "game.bin").write_bytes(b"x")
    subprocess.run(["cc", "-shared", "-fPIC", "-w", "-I", include, tmp / "core.c", "-o",
                    tmp / "tone_libretro.so", "-lm"], check=True)
    env = dict(os.environ, XDG_RUNTIME_DIR=str(tmp / "run"), HOME=str(tmp / "home"),
               XDG_CONFIG_HOME=str(tmp / "config"))
    quiet = dict(env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    server = [subprocess.Popen(["pipewire"], **quiet)]
    time.sleep(1)
    server.append(subprocess.Popen(["dbus-run-session", "wireplumber"], start_new_session=True, **quiet))
    time.sleep(2)
    record = subprocess.Popen(["pw-record", "--target", "kept", "-P", "{ stream.capture.sink = true }",
                               "--rate", "48000", "--format", "f32", "--channels", "2", tmp / "kept.wav"], **quiet)
    time.sleep(1)
    try:
        for game in range(GAMES):
            run = subprocess.Popen([exe, "-c", tmp / "ra.cfg", "-L", tmp / "tone_libretro.so", tmp / "game.bin"], **quiet)
            time.sleep(1.5)
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as command:
                for press in range(4):  # two pauses
                    command.sendto(b"PAUSE_TOGGLE", ("127.0.0.1", 55355))
                    time.sleep(0.3 + 0.013 * press + 0.007 * game)
            time.sleep(0.5)
            run.send_signal(signal.SIGTERM)
            assert run.wait(20) == 0
            time.sleep(0.3)
    finally:
        record.send_signal(signal.SIGINT)
        record.wait(5)
        os.killpg(server[1].pid, signal.SIGTERM)
        server[0].terminate()
    data = (tmp / "kept.wav").read_bytes()
    data = data[data.index(b"data") + 8:]
    left = array.array("f", data[:len(data) // 8 * 8])[::2]
    step = 16000 / 32768 * 2 * math.pi * 441 / 48000
    clicks, last = [], -99
    for i in range(1, len(left)):
        jump = abs(left[i] - left[i - 1])
        if jump > 1.5 * step:
            if i - last > 48:
                clicks.append(0.0)
            clicks[-1], last = max(clicks[-1], jump), i
    heard = sum(abs(v) > 0.01 for v in left) / 48000
print(f"{GAMES} games, {heard:.1f} s of tone, {len(clicks)} clicks"
      + (f", the largest {max(clicks):.2f} of full scale" if clicks else ""))
if heard < GAMES * 1.5:
    sys.exit("The tone was hardly heard, so this says nothing")
sys.exit(bool(clicks))
