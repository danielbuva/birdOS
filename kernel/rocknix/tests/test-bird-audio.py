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
card = re.search(r'BIRD_CODEC_CARD "([^"]+)"', header)[1]
profile = re.search(r'BIRD_CODEC_PROFILE "([^"]+)"', header)[1]
assert f'device.name = "{card}"' in audio and f'"$sets/{profile}"' in audio

console = (SYSTEM / "console.sh").read_text()
assert "/recipe/bird-audio.c" in console and "/recipe/bird-pipewire.conf" in console
print("PASS bird-audio")
