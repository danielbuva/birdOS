#!/usr/bin/env python3
"""The sound of a film that film.py made: each theme's tune and sounds, as bird-chime
would make them (tools/look/listen.c), at the moments the menu asked for them.

usage: sound.py OUT [GAIN]    OUT is film.py's folder. Writes OUT/themes-sound.mp4

A handheld plays this with Menu sound: Both. GAIN (2) is applied to all of it alike,
so music and presses stand to each other as they do there. Needs clang and ffmpeg."""
import array
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "tools/look"), str(ROOT / "kernel/rocknix/provision")]
import sounds  # noqa: E402
import themes  # noqa: E402

RATE = 48000


def main():
    out = pathlib.Path(sys.argv[1]).resolve()
    gain = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
    parts = []  # theme, [(second, letter)]
    for line in (out / "chimes.txt").read_text().splitlines():
        second, theme, what = line.split()
        if not parts or parts[-1][0] != theme:
            parts.append((theme, []))
        parts[-1][1].append((float(second), what))
    length = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                   out / "themes.mp4"], check=True, capture_output=True, text=True).stdout)
    track = array.array("h", bytes(4 * int(length * RATE + 1)))
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        subprocess.run(["clang", "-std=gnu11", "-O2", "-o", tmp / "listen", ROOT / "tools/look/listen.c"], check=True)
        for theme, events in parts:
            bank = "-"
            if theme in sounds.LOOKS:
                sounds.write(theme, tmp / theme / "sounds")
                bank = tmp / "bank"
                bank.write_bytes(themes.sound_bank(tmp / theme, theme))
            first, last = events[0][0], events[-1][0]
            (tmp / "events").write_text("".join(f"{second - first:.3f} {what}\n" for second, what in events))
            made = array.array("h", subprocess.run([tmp / "listen", bank, f"{last - first:.3f}", tmp / "events"],
                                                   check=True, capture_output=True).stdout)
            at = 2 * int(first * RATE)
            made = made[:len(track) - at]
            track[at:at + len(made)] = array.array("h", (max(-32767, min(32767, int(v * gain))) for v in made))
            print(f"{theme}: {len(events)} asked, {'its own' if bank != '-' else 'our'} sounds")
        (tmp / "track.raw").write_bytes(track.tobytes())
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", out / "themes.mp4", "-f", "s16le", "-ar", str(RATE),
                        "-ac", "2", "-i", tmp / "track.raw", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
                        "-b:a", "192k", "-shortest", "-movflags", "+faststart", out / "themes-sound.mp4"], check=True)
    print(out / "themes-sound.mp4")


if __name__ == "__main__":
    main()
