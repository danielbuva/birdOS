#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Record a bounded cold, input-free software-core workload using core-accuracy."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'core-accuracy'))
from observe import observe


def replay(core, rom, frames):
    pictures = []
    audio = []

    def picture_checkpoint(frame, _state, _ram, picture):
        if picture is None:
            pictures.append(None)
            return
        w, h, fmt, pixels = picture
        pictures.append([w, h, fmt, hashlib.sha256(pixels).hexdigest()])

    def audio_checkpoint(frame, pcm):
        audio.append([len(pcm) // 4, bool(any(pcm)), hashlib.sha256(pcm).hexdigest()])

    # No oracle or pad-test mode: the shared frontend returns zero for every
    # input call. This is a workload witness, not an accuracy test. State
    # serialization is used by the existing checkpoint hook; timings from
    # this process must not be used as emulator performance measurements.
    with tempfile.TemporaryDirectory(prefix='workload-picture-') as d:
        marker = observe(core, {'rom': rom.name, 'oracle': 'workload', 'frames': frames},
                         rom.parent, Path(d) / 'last.png', checkpoint=picture_checkpoint,
                         audio_checkpoint=audio_checkpoint)
    if marker['detail'] != 'no author terminal marker within bounded run':
        raise RuntimeError(marker)
    if len(pictures) != frames or len(audio) != frames or not any(pictures):
        raise RuntimeError('incomplete replay')
    return {'frames': pictures, 'audio': audio}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('core', type=Path)
    p.add_argument('rom', type=Path)
    p.add_argument('--frames', type=int, default=4200)
    p.add_argument('report', type=Path)
    a = p.parse_args()
    if not 0 < a.frames <= 30000:
        p.error('frame count must be 1..30000')
    result = replay(a.core, a.rom.resolve(strict=True), a.frames)
    with a.report.open('x') as f:
        json.dump(result, f, separators=(',', ':'), sort_keys=True)
        f.write('\n')


if __name__ == '__main__':
    main()
