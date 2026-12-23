#!/usr/bin/env python3
"""Build the original FrameDOS fixture; GNU as/ld, no external inputs."""
from pathlib import Path
import argparse
import subprocess
import tempfile
import zipfile


def build(path: Path):
    source = Path(__file__).with_name('FrameDOS.S').resolve()
    with tempfile.TemporaryDirectory(prefix='frame-dos-') as folder:
        work = Path(folder)
        subprocess.run(['as', '--32', '-o', str(work/'frame.o'), str(source)], check=True)
        subprocess.run(['ld', '-m', 'elf_i386', '--oformat', 'binary', '-Ttext', '0x100',
                        '-e', '_start', '-o', str(work/'FRAME.COM'), str(work/'frame.o')], check=True)
        code = (work/'FRAME.COM').read_bytes()
        assert len(code) < 0xff00
        entry = zipfile.ZipInfo('FRAME.COM', date_time=(1980,1,1,0,0,0))
        entry.compress_type = zipfile.ZIP_STORED
        entry.create_system = 3
        entry.external_attr = 0o100644 << 16
        with zipfile.ZipFile(path, 'x') as archive:
            archive.writestr(entry, code)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('zip', type=Path, help='new scratch ZIP path')
    build(p.parse_args().zip)
