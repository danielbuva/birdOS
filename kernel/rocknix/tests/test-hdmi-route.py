#!/usr/bin/env python3
"""HDMI: the TV mode in the selector, and where the sound route lives.

See docs/HDMI.md. The selector names one CEA mode for the HDMI connector so
the fbdev page stays one 720x480 page whether or not a TV is attached. The
panel tree has no HDMI connector, so the argument has no consumer there.
The audio session routes HDMI sound (its rules run in test-bird-audio.py and
its behaviour in tools/cloud/audio_guest.py), so nothing else may.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT / "tools/system"

args, = (line.split()[1:] for line in (ROOT / "kernel/rocknix/stock-root/extlinux.conf").read_text().splitlines()
         if line.strip().startswith("APPEND "))
video = [arg for arg in args if arg.startswith("video=")]
assert video == ["video=HDMI-A-1:720x480@60"], video
print("ok - selector pins HDMI-A-1 to 720x480 at 60 Hz and leaves the panel alone")

for path in (SYSTEM / "console.sh", SYSTEM / "image.sh", SYSTEM / "card.py",
             ROOT / "kernel/rocknix/stock-root/bird-volume.sh"):
    text = path.read_text()
    for word in ("hdmi_sense", "bird-hdmi", "BIRD_HDMI_ROUTE"):
        assert word not in text, (path.name, word)
assert not (SYSTEM / "bird-hdmi.c").exists()
audio = (SYSTEM / "bird-audio.c").read_text()
assert "BIRD_HDMI_PRIORITY" in audio and "NETLINK_KOBJECT_UEVENT" in audio
assert "bird.hdmi-status" in audio and "BIRD_HDMI_STATUS" in audio
print("ok - one SYSTEM and one volume script for both trees; the audio session routes HDMI")
