"""Optional independent Stella SDL-dummy snapshot adapter for original ROMs."""
import hashlib
import os
from pathlib import Path
import subprocess
import time

EXE_SHA256 = '251afb191f453a1b4272a0c6d37c5ca74e0c28c11cb687e31c18a906032a4131'


def stella_capture(exe, rom, folder):
    from PIL import Image, UnidentifiedImageError
    assert hashlib.sha256(exe.read_bytes()).hexdigest() == EXE_SHA256, 'wrong Stella executable'
    folder.mkdir()
    home = folder / 'home'
    conf = home / '.config' / 'stella'
    conf.mkdir(parents=True)
    (conf / 'autoexec.script').write_text('frame #8\nsaveSnap\n', encoding='ascii')
    snaps = folder / 'snapshots'; snaps.mkdir()
    env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / '.config'),
               XDG_DATA_HOME=str(home / '.local' / 'share'), XDG_CACHE_HOME=str(home / '.cache'),
               SDL_AUDIODRIVER='dummy', SDL_VIDEODRIVER='dummy')
    command = [str(exe), '-video', 'software', '-debug', '-dbg.fontsize', 'small',
               '-format', 'NTSC', '-snapsavedir', str(snaps), '-ss1x', '1',
               '-uimessages', '0', '-saveonexit', 'none', str(rom)]
    with (folder / 'stella.log').open('wb') as log:
        proc = subprocess.Popen(command, env=env, cwd=folder, stdout=log, stderr=log)
        try:
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                for png in sorted(snaps.glob('*.png')):
                    try:
                        with Image.open(png) as image:
                            rgb = image.convert('RGB')
                            rgb.load()
                        return rgb
                    except (OSError, UnidentifiedImageError):
                        # SaveSnap may still be writing this ordinary generated PNG.
                        pass
                if proc.poll() is not None:
                    break
                time.sleep(.05)
            raise AssertionError('no complete Stella debugger snapshot; see stella.log')
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(2)
                except subprocess.TimeoutExpired:
                    proc.kill(); proc.wait(2)


def compare(image, expected, palette):
    """Compare all visible pixels and border, with common color classes."""
    assert image.size == (320, 228), image.size
    pixels = image.load()
    # Stella 7.0's 1x debugger capture has a doubled horizontal pixel and
    # the standard 192 NTSC visible scanlines at captured rows 14..205.
    border = pixels[0, 0]
    assert all(pixels[x, y] == border for y in (*range(14), *range(206, 228))
               for x in range(320)), 'border not blank'
    before = palette.setdefault(0, border)
    assert before == border
    rgb = bytearray()
    for i, logical in enumerate(expected):
        x, y = (i % 160) * 2, i // 160 + 14
        first = pixels[x, y]
        assert pixels[x+1, y] == first, ('horizontal doubling', x, y)
        match = palette.setdefault(logical, first)
        assert match == first, ('color position', x, y, logical, match, first)
        rgb.extend(first)
    assert len(set(palette.values())) == len(palette), 'logical colors collapsed'
    return bytes(rgb)
