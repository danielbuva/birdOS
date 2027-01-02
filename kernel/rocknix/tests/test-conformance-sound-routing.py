#!/usr/bin/env python3
"""Ordinary ALSA route/volume conversions through the existing PCM adapter."""
from pathlib import Path
import runpy
import struct
import tempfile
import wave

SHARED = runpy.run_path(str(Path(__file__).with_name("test-conformance-sound.py")))
run_adapter = SHARED["run_adapter"]
check_signal = SHARED["check_signal"]

RATE = 48000
FRAMES = 4093


def signal(channels):
    # The tags and both square-wave amplitudes are even integers, so all
    # half-gain and averaging operations below are exact without rounding.
    return tuple(tuple(
        2 * (i - 2046 + (4500 if channel == 0 else 3500) *
             (1 if (2 * i * (331 + channel * 173) // RATE) % 2 else -1))
        for channel in range(channels)) for i in range(FRAMES))


def pcm(samples):
    return b"".join(struct.pack("<" + "h" * len(frame), *frame) for frame in samples)


# Expected frame equations stated independently of the transfer table.
# Each row is (name, app channels, slave channels, table, playback oracle).
# ALSA route uses CCHANNEL->SCHANNEL on playback. No resampler or hardware.
CASES = (
    ("mono-duplicate", 1, 2, "ttable.0.0 1 ttable.0.1 1",
     lambda f: (f[0], f[0])),
    ("stereo-average", 2, 1, "ttable.0.0 0.5 ttable.1.0 0.5",
     lambda f: ((f[0] + f[1]) // 2,)),
    ("stereo-swap", 2, 2, "ttable.0.1 1 ttable.1.0 1",
     lambda f: (f[1], f[0])),
    ("left-half-right-silent", 2, 2, "ttable.0.0 0.5 ttable.1.1 0",
     lambda f: (f[0] // 2, 0)),
)


def main():
    samples_checked = 0
    with tempfile.TemporaryDirectory(prefix="bird-sound-routing-") as temp:
        root = Path(temp)
        for name, app_channels, slave_channels, table, output in CASES:
            work = root / name
            work.mkdir()
            (work / "alsa.conf").write_text(
                'pcm.silent { type null }\n'
                'pcm.output { type file slave.pcm "silent" '
                'file "observed.wav" format "wav" }\n'
                f'pcm.bird_play {{ type route slave {{ pcm "output" '
                f'channels {slave_channels} format S16_LE }} {table} }}\n',
                encoding="ascii")
            play = signal(app_channels)
            play_bytes = pcm(play)
            (work / "play.pcm").write_bytes(play_bytes)
            report = run_adapter(work, "play", RATE, app_channels, FRAMES, "play.pcm")
            if report == 77:
                return 77
            expected = pcm(tuple(output(frame) for frame in play))
            with wave.open(str(work / "observed.wav"), "rb") as wav:
                assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth(),
                        wav.getnframes()) == (RATE, slave_channels, 2, FRAMES)
                check_signal(name + " playback", wav.readframes(FRAMES), expected,
                             slave_channels)
                assert wav.readframes(1) == b""
            assert (work / "play.pcm").read_bytes() == play_bytes
            samples_checked += FRAMES * slave_channels
            print(f"PASS: {name}, {FRAMES} frames, {report['calls']} write calls")
    print(f"PASS: {samples_checked} exact routed signed samples")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
