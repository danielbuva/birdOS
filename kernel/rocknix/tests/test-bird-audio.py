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
print("PASS bird-audio")
