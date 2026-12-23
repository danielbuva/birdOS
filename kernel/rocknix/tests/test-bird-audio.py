#!/usr/bin/env python3
"""The birdOS audio session: names, priorities and saved volume on the host,
and the config, build recipe and codec profile it depends on. Its behaviour
runs in a guest: tools/cloud/audio_guest.py."""
import os
from pathlib import Path
import re
import subprocess
import tempfile

REPO = Path(__file__).resolve().parents[3]
SYSTEM = REPO / "tools/system"
HERE = Path(__file__).resolve().parent

with tempfile.TemporaryDirectory() as tmp:
    probe = Path(tmp) / "probe"
    subprocess.run([os.environ.get("CC", "clang"), "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-g",
                    "-fsanitize=undefined", "-fno-sanitize-recover=all", "-I", SYSTEM, "-o", probe,
                    HERE / "bird-audio-host.c", "-lm"], check=True)
    subprocess.run([probe], cwd=tmp, check=True)

conf = (SYSTEM / "bird-pipewire.conf").read_text()
modules = re.findall(r"name = (libpipewire-module-[a-z-]+)", conf)
# The session starts before the Pulse server, so its first client finds a
# speaker, and after everything that makes nodes, links and metadata.
assert modules[-2:] == ["libpipewire-module-bird-audio", "libpipewire-module-protocol-pulse"], modules
for name in ("rt", "protocol-native", "metadata", "client-node", "client-device", "access", "adapter"):
    assert "libpipewire-module-" + name in modules[:-2], name
assert "module-always-sink" in conf    # clients that come before the card
# Upstream raised these to 256, which doubles a Pulse client's least delay.
for key in ("req", "frag", "quantum"):
    assert re.search(rf"pulse\.min\.{key}\s*=\s*128/48000", conf), key
# The fixes no release has, and the smaller tables, must reach the build and its fingerprint.
compose = (SYSTEM / "compose.sh").read_text()
for name in ("pipewire-alloca.patch", "pipewire-midi.patch", "pipewire-tables.patch"):
    assert (SYSTEM / name).is_file() and compose.count(name) == 2, name
assert conf.count("{") == conf.count("}") and conf.count("[") == conf.count("]")

header = (SYSTEM / "bird-audio.h").read_text()
audio = (SYSTEM / "audio.sh").read_text()
profile = re.search(r'BIRD_CODEC_PROFILE "([^"]+)"', header)[1]
assert f'"$sets/{profile}"' in audio
assert 'spa_streq(card->name, BIRD_CODEC_CARD)' in (SYSTEM / "bird-audio.c").read_text()

console = (SYSTEM / "console.sh").read_text()
assert "/recipe/bird-audio.c" in console and "/recipe/bird-pipewire.conf" in console
assert "usr/share/pipewire/bird.conf" in console

# One audio process. bird-init starts the daemon with this config beside the
# job that powers the codec up, and calls it ready at the Pulse socket. The
# module waits for that job before it probes the card; nothing else does.
table = (SYSTEM / "bird-init.h").read_text()
services = {m[1]: m[2] for m in re.finditer(r'\{ \.name = "([^"]+)"(.*?)\},?\n(?=\s*(?:\{|/\*|#|\}))', table, re.S)}
assert len(services) == table.count('{ .name = "'), sorted(services)
pipewire = services["pipewire"]
assert "exec /usr/bin/pipewire -c bird.conf" in pipewire, pipewire
assert '.after = "bird-mounts bird-dev"' in pipewire, pipewire
command = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', pipewire[pipewire.index("ARGV("):pipewire.index(".restart")]))
assert re.search(r"/dev/null & export BIRD_CODEC_JOB=\$!; .*exec /usr/bin/pipewire", command), command
assert 'getenv("BIRD_CODEC_JOB")' in (SYSTEM / "bird-audio.c").read_text()
assert "bird-codec" not in services
# Applications are ready without sound.
assert "pipewire" not in re.search(r'\.after = "([^"]*)"', services["rocknix-autostart"])[1].split()
assert '.ready_path = "/var/run/0-runtime-dir/pulse/native"' in pipewire, pipewire
assert "wireplumber" not in services and "pipewire-pulse" not in services, sorted(services)
# Headset audio keeps its own WirePlumber, started with bluetoothd.
assert '"/usr/bin/wireplumber", "-p", "bluetooth"' in services["wireplumber-bluetooth"]
# Every service named in an order or requirement exists.
for name, body in services.items():
    for field in re.findall(r'\.(?:after|requires) = "([^"]*)"', body):
        for other in field.split():
            assert other in services, (name, other)

# Nothing may ask bird-init for the services that no longer exist: its
# systemctl answers "unknown" and the caller fails.
STOCK = REPO / "kernel/rocknix/stock-root"
for path in [SYSTEM / "bird-run.h", SYSTEM / "check-run.py", SYSTEM / "check-system.py", SYSTEM / "trial.py",
             STOCK / "run-content.sh", STOCK / "bird-volume.sh", STOCK / "capture-boot-state.sh"]:
    for line in path.read_text().splitlines():
        if "/comm" in line:     # check-system.py: that neither process runs
            continue
        assert not re.search(r"\bwireplumber\b(?!-bluetooth)|pipewire-pulse", line), (path.name, line)
assert '{ "pipewire.service" }' in (SYSTEM / "bird-run.h").read_text()

# Boot reads the session, not the processes it replaced.
order = (SYSTEM / "system-boot-order.txt").read_text().split()
for name in ("usr/share/pipewire/bird.conf", "usr/lib/pipewire-0.3/libpipewire-module-bird-audio.so"):
    assert name in order, name
assert not [n for n in order if "wireplumber" in n or n in ("usr/share/pipewire/pipewire.conf", "usr/share/pipewire/pipewire-pulse.conf")]
# RetroArch's own buffer (bird-pipewire.patch): the sizes as built, taken from
# the patch. From 64 ms up nothing may differ from a quarter and the whole.
# Below, one graph cycle and one missed 60 Hz refresh fit in what rate control
# keeps, down to 40 ms, and a 50 Hz picture always finds room.
added = "\n".join(line[1:] for line in (SYSTEM / "bird-pipewire.patch").read_text().splitlines()
                  if line.startswith("+") and not line.startswith("+++"))
# The thread the whole graph waits for runs in real time, also on 1.2.8.
assert re.search(r'pw_context_new\([^;]*PW_KEY_CONFIG_NAME, "client-rt\.conf"', added)
sizes = re.search(r"^static void pwire_sizes\(.*?^\}", added, re.M | re.S)[0]
with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp) / "sizes.c"
    source.write_text("""#include <assert.h>
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
""" + sizes + """
int main(void)
{
    static const unsigned rates[] = {48000, 44100, 96000};
    for (unsigned i = 0; i < 3; i++)
        for (unsigned ms = 1; ms <= 512; ms++) {
            unsigned rate = rates[i], take, room, power = 1, half = ms * rate / 2000;
            pwire_sizes(ms, rate, &take, &room);
            while (power * 2 <= take)
                power *= 2;
            if (ms >= 64) {
                assert(take == ms * rate / 1000 / 4 && room == ms * rate / 1000);
                continue;
            }
            assert(take >= rate * 128 / 48000);
            assert(room >= half + rate / 50 + take && room >= ms * rate / 1000);
            if (ms >= 40)
                assert(half >= power + rate / 60);
            if (rate == 48000)
                assert(ms != 48 || power == 256), assert(ms != 40 || power == 128);
        }
    return 0;
}
""")
    probe = Path(tmp) / "sizes"
    subprocess.run([os.environ.get("CC", "clang"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-fsanitize=undefined", "-fno-sanitize-recover=all", "-o", probe, source], check=True)
    subprocess.run([probe], check=True)
print("PASS bird-audio")
