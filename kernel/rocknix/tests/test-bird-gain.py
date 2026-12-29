#!/usr/bin/env python3
"""A wake and the output standby muted, and release (tools/system/bird-gain.c), against a real
PulseAudio with two null outputs. check-run.py holds the rest, in the guest."""
import os
import pathlib
import re
import shutil
import signal
import subprocess
from host_wait import process_wait
import sys
import tempfile
import time

# The codec's two switches, as the kernel answers for them. Empty: it has none.
SHIM = r'''
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <sound/asound.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
int ioctl(int fd, unsigned long request, ...)
{
    va_list list;
    va_start(list, request);
    void *data = va_arg(list, void *);
    va_end(list);
    if (request != SNDRV_CTL_IOCTL_ELEM_READ)
        return ((int (*)(int, unsigned long, ...))dlsym(RTLD_NEXT, "ioctl"))(fd, request, data);
    struct snd_ctl_elem_value *v = data;
    const char *name = (const char *)v->id.name, *value = NULL;
    if (v->id.iface == SNDRV_CTL_ELEM_IFACE_CARD && !strcmp(name, "Headphone Jack"))
        value = getenv("JACK");
    if (v->id.iface == SNDRV_CTL_ELEM_IFACE_MIXER && !strcmp(name, "Speaker Switch"))
        value = getenv("SPEAKER");
    if (!value || !*value) {
        errno = ENOENT;
        return -1;
    }
    v->value.integer.value[0] = atoi(value);
    return 0;
}
'''
ROOT = pathlib.Path(__file__).resolve().parents[3]
CC = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not CC or not shutil.which("pulseaudio") or not shutil.which("pactl"):
    print("SKIP: needs Linux, a compiler, pulseaudio and pactl")
    sys.exit(77)

with tempfile.TemporaryDirectory() as temporary:
    tmp = pathlib.Path(temporary)
    tool, root = tmp / "bird-gain", tmp / "root"
    state = root / "run/bird/standby.state"
    settings = root / "storage/.config/system/configs/system.cfg"
    for directory in (state.parent, settings.parent, tmp / "pulse"):
        directory.mkdir(parents=True)
    built = subprocess.run([CC, "-Wall", "-Wextra", "-Werror", "-O2", "-std=gnu11", f'-DROOT="{root}"', "-o", tool,
                            ROOT / "tools/system/bird-gain.c", "-lpulse"], capture_output=True, text=True)
    if built.returncode:
        if "pulse/pulseaudio.h" in built.stderr:
            print("SKIP: needs libpulse-dev")
            sys.exit(77)
        sys.exit(built.stderr)
    env = {**os.environ, "XDG_RUNTIME_DIR": str(tmp / "pulse"), "HOME": str(tmp)}
    server = subprocess.Popen(["pulseaudio", "-n", "--daemonize=no", "--exit-idle-time=-1", "--disable-shm=true",
                               "-L", "module-null-sink sink_name=codec channels=2",
                               "-L", "module-null-sink sink_name=headset channels=2",
                               "-L", f"module-native-protocol-unix socket={tmp}/pulse/native auth-anonymous=1"],
                              env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    env["PULSE_SERVER"] = f"unix:{tmp}/pulse/native"
    try:
        def pactl(*args):
            return subprocess.run(["pactl", *args], env=env, capture_output=True, text=True).stdout.strip()

        def gain(*args):
            with state.open("rb") as lease:
                done = subprocess.run([tool, *args], env=env, stdin=lease, capture_output=True, text=True, timeout=5)
            return done.returncode, done.stdout

        def muted(name):
            return pactl("get-sink-mute", name) == "Mute: yes"

        for _ in range(100):
            if "headset" in pactl("list", "short", "sinks"):
                break
            time.sleep(0.05)
        settings.write_text("audio.volume=40\n")
        for came in (False, True):
            pactl("set-default-sink", "codec")
            state.write_text("")
            status, codec = gain("audible")
            assert not status and not gain("mute", codec)[0] and muted("codec")
            if came:
                pactl("set-default-sink", "headset")
                pactl("set-sink-mute", "headset", "1")  # not standby's: it stays
            assert not gain("wake", codec)[0], "the wake failed"
            assert not muted("codec"), "the output that standby muted stays silent"
            assert "40%" in pactl("get-sink-volume", "codec")
            assert muted("headset") == came
        assert gain("wake", codec)[0], "an audible output was changed"
        assert gain("wake", "77:gone:")[0], "an output that is gone was found"
        pactl("set-sink-mute", "codec", "1")
        with state.open("rb") as old:
            state.unlink()
            state.write_text("")
            assert subprocess.run([tool, "wake", codec], env=env, stdin=old, timeout=5).returncode
        assert muted("codec"), "a wake that is over changed the output"
        print("ok - a wake releases the output that standby muted, in use or not, and no other")

        # A port that closes behind the menu: its streams end, those of others don't.
        players = [subprocess.Popen(["pacat", "/dev/zero"], env=env, stderr=subprocess.DEVNULL) for _ in range(3)]
        try:
            def streams():
                heard = {}
                for part in pactl("list", "sink-inputs").split("Sink Input #")[1:]:
                    heard[int(part.split('application.process.id = "')[1].split('"')[0])] = "Mute: yes" in part
                return heard
            for _ in range(100):
                if len(streams()) == 3:
                    break
                time.sleep(0.05)
            programs = tmp / "cgroup.procs"
            programs.write_text(f"1\n{players[0].pid}\n{players[2].pid}\n")
            assert not gain("silence", programs)[0], "the port's streams were not muted"
            assert streams() == {players[0].pid: True, players[1].pid: False, players[2].pid: True}, streams()
            programs.write_text("")
            assert gain("silence", programs)[0] and gain("silence", tmp / "nothing")[0]
        finally:
            for player in players:
                player.kill()
                process_wait(player, "a player's end")
        print("ok - the streams of a port that closes behind the menu are silent, and no others")

        # The small player (apps/player) plays straight to the chip the service lets go of.
        def state_of(name):
            return next(line.split()[-1] for line in pactl("list", "short", "sinks").splitlines() if name in line)
        pactl("set-default-sink", "codec")
        before = state_of("headset")
        assert state_of("codec") != "SUSPENDED"
        assert not gain("release")[0]
        assert state_of("codec") == "SUSPENDED" and state_of("headset") == before
        assert not gain("release")[0], "a second time does no harm"
        print("ok - release closes the output in use and no other")

        # Beside a game that opens: a look, and the script only when something has to change.
        shim = tmp / "shim.so"
        (tmp / "shim.c").write_text(SHIM)
        subprocess.run([CC, "-shared", "-fPIC", "-o", shim, tmp / "shim.c"], check=True)
        card, script = root / "dev/snd/controlC0", root / "usr/bin/timeout"
        for path in (card, script):
            path.parent.mkdir(parents=True)
        card.write_text("")
        script.write_text('#!/bin/sh\necho "script $*"\nexit 7\n')
        script.chmod(0o755)
        handed = (7, f"script --signal=TERM --kill-after=1s 3s {root}/flash/bird/bird-volume.sh restore token\n")

        def restore(jack, speaker):
            done = subprocess.run([tool, "restore", "token"], capture_output=True, text=True, timeout=5,
                                  env={**env, "LD_PRELOAD": str(shim), "JACK": jack, "SPEAKER": speaker})
            return done.returncode, done.stdout

        line = re.search(r"printf '(Bird audio restore .*)\\n'", (ROOT / "kernel/rocknix/stock-root/bird-volume.sh").read_text())[1]

        def fine(jack, speaker, level):
            return 0, line % (jack, speaker, "unchanged", level, level, "unchanged", "no", "unchanged") + "\n"

        pactl("suspend-sink", "codec", "0")
        pactl("set-sink-mute", "codec", "0")
        pactl("set-sink-volume", "codec", "40%")
        assert restore("0", "1") == fine("off", "on", 40)
        assert restore("1", "0") == fine("on", "off", 40)
        for switches in (("1", "1"), ("0", "0"), ("", "1"), ("0", ""), ("", "")):
            assert restore(*switches) == handed, switches
        for saved, level in (("audio.volume=41\n", None), ("", None), ("audio.volume=loud\n", None),
                             ("audio.volume=101\n", None), ("audio.volume=40\nsystem.audio.volume=7\n", None),
                             ("audio.volume=9\nglobal.audio.volume=7\naudio.volume=040\n", 40)):
            settings.write_text(saved)
            assert restore("0", "1") == (handed if level is None else fine("off", "on", level)), saved
        settings.unlink()
        assert restore("0", "1") == handed
        settings.write_text("audio.volume=40\n")
        pactl("set-sink-volume", "codec", "40%", "55%")
        assert restore("0", "1") == handed, "one louder channel"
        pactl("set-sink-volume", "codec", "40%")
        pactl("set-sink-mute", "codec", "1")
        assert restore("0", "1") == handed and muted("codec"), "a muted output"
        pactl("set-sink-mute", "codec", "0")
        assert restore("0", "1") == fine("off", "on", 40)
        card.unlink()
        assert restore("0", "1") == handed, "no codec"
        card.write_text("")
        server.send_signal(signal.SIGSTOP)
        started = time.monotonic()
        assert restore("0", "1") == (-signal.SIGALRM, "") and time.monotonic() - started < 3, "a server that hangs"
        server.send_signal(signal.SIGCONT)
        server.kill()
        server.wait()
        assert restore("0", "1") == handed, "no server"
        print("ok - a game's sound that is in order costs one look, anything else goes to the script")
    finally:
        server.kill()
        process_wait(server, "killed gain server exit")
