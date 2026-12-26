#!/usr/bin/env python3
"""An original laserdisc test: python3 laserdisc.py OUTPUT_DIR (needs ffmpeg).

A Singe game of our own over a video and tone that ffmpeg draws here. The menu
opens scripts/bird.bat; the picture says PRESS A, then A RECEIVED. No arcade
ROM, video or sound is used.
"""
from pathlib import Path
import subprocess
import sys

SCRIPT = """-- birdOS laserdisc test: our own script over a generated test video.
pressed, playing = false, false
function onOverlayUpdate()
  if not playing then discSetFPS(29.97) discPlay() playing = true end
  overlayClear()
  overlayPrint(20, 20, "BIRD LASERDISC TEST")
  overlayPrint(20, 60, pressed and "A RECEIVED" or "PRESS A")
  return 1
end
function onInputPressed(n) pressed = true end
function onInputReleased(n) end
function onSoundCompleted(s) end
function onShutdown() end
"""


def generate(out):
    out = Path(out)
    for folder in ("framefile", "scripts", "singe/bird", "vldp"):
        (out / folder).mkdir(parents=True, exist_ok=True)
    ffmpeg = ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i"]
    subprocess.run(ffmpeg + ["testsrc=size=640x480:rate=30000/1001:duration=60", "-c:v", "mpeg2video",
                             "-q:v", "6", "-bf", "0", "-g", "12", "-f", "mpeg2video", str(out / "vldp/bird.m2v")], check=True)
    subprocess.run(ffmpeg + ["sine=frequency=440:duration=60:sample_rate=44100", "-ac", "2",
                             "-c:a", "libvorbis", "-q:a", "2", str(out / "vldp/bird.ogg")], check=True)
    (out / "framefile/bird.txt").write_text("../vldp/\n0 bird.m2v\n")
    (out / "singe/bird/bird.singe").write_text(SCRIPT)
    (out / "scripts/bird.bat").write_bytes(
        b"daphne.exe singe vldp -framefile ../framefile/bird.txt -script ../singe/bird/bird.singe\r\n")
    return out / "scripts/bird.bat"


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        sys.exit(__doc__)
    print(generate(sys.argv[1]))
