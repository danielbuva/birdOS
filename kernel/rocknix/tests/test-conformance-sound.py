#!/usr/bin/env python3
"""Verify an original finite PCM diagnostic through a real ALSA file PCM."""
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import wave

ADAPTER = Path(__file__).resolve().parent / "conformance/sound/alsa.py"

# Distinct sample tags plus square waves make repeated, dropped, reordered
# and swapped samples distinguishable even across a flat portion of a tone.
# No recording or music. The absolute amplitude is at most 28011 and each
# individual channel has unique samples within a fixture.
CASES = ((32000, 1, 4093), (44100, 2, 10009), (48000, 2, 12011))


def fixture(rate, channels, frames, frequencies):
    raw = bytearray()
    for i in range(frames):
        tag = i - 6000
        # Sign changes at the square wave half-period, from time i/rate.
        left = tag + (12000 if (2 * i * frequencies[0] // rate) % 2 else -12000)
        right = -tag + (22000 if (2 * i * frequencies[1] // rate) % 2 else -22000)
        raw.extend(struct.pack("<h" if channels == 1 else "<hh",
                               *((left,) if channels == 1 else (left, right))))
    return bytes(raw)


def check_signal(label, actual, expected, channels):
    assert len(actual) == len(expected), f"{label}: sample count mismatch"
    if actual != expected:
        mismatch = next(i for i in range(0, len(actual), 2)
                        if actual[i:i + 2] != expected[i:i + 2])
        index = mismatch // 2
        raise AssertionError(
            f"{label}: frame {index // channels}, channel {index % channels}, "
            f"expected {struct.unpack_from('<h', expected, mismatch)[0]} "
            f"got {struct.unpack_from('<h', actual, mismatch)[0]}")


def run_adapter(work, direction, rate, channels, frames, filename):
    env = dict(os.environ, ALSA_CONFIG_PATH=str(work / "alsa.conf"))
    result = subprocess.run(
        [sys.executable, "-B", str(ADAPTER), direction, str(rate), str(channels),
         str(frames), filename],
        cwd=work, env=env, text=True, capture_output=True, timeout=30)
    if result.returncode == 77:
        print(result.stdout.strip())
        return 77
    if result.returncode:
        raise RuntimeError(f"{direction}: {result.stdout}{result.stderr}")
    report = json.loads(result.stdout)
    assert report["rate"] == rate and report["channels"] == channels
    assert report["frames"] == frames and report["format"] == "S16_LE"
    assert report["calls"] > 1
    return report


def main():
    with tempfile.TemporaryDirectory(prefix="bird-sound-conformance-") as temp:
        root = Path(temp)
        for rate, channels, frames in CASES:
            work = root / f"{rate}-{channels}"
            work.mkdir()
            (work / "alsa.conf").write_text(
                'pcm.silent { type null }\n'
                'pcm.bird_play { type file slave.pcm "silent" '
                'file "observed.wav" format "wav" }\n'
                'pcm.bird_capture { type file slave.pcm "silent" '
                'file "virtual-mic-observed.pcm" infile "virtual-mic.pcm" '
                'format "raw" }\n', encoding="ascii")
            playback = fixture(rate, channels, frames, (440, 997))
            microphone = fixture(rate, channels, frames, (313, 719))
            assert playback != microphone
            (work / "play.pcm").write_bytes(playback)
            (work / "virtual-mic.pcm").write_bytes(microphone)
            report = run_adapter(work, "play", rate, channels, frames, "play.pcm")
            if report == 77:
                return 77
            # WAV is the independent observation written by ALSA itself.
            with wave.open(str(work / "observed.wav"), "rb") as wav:
                assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth(),
                        wav.getnframes()) == (rate, channels, 2, frames)
                check_signal("playback", wav.readframes(frames), playback, channels)
                assert wav.readframes(1) == b""
            captured = run_adapter(work, "capture", rate, channels, frames, "capture.pcm")
            if captured == 77:
                return 77
            check_signal("capture", (work / "capture.pcm").read_bytes(), microphone, channels)
            assert (work / "virtual-mic.pcm").read_bytes() == microphone
            assert (work / "play.pcm").read_bytes() == playback
            print(f"PASS: S16_LE {rate} Hz {channels} channel(s), {frames} frames, "
                  f"write/read calls {report['calls']}/{captured['calls']}")
    print(f"PASS: {2 * sum(frames * channels for _, channels, frames in CASES)} "
          "exact signed samples through ALSA playback and virtual capture")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
