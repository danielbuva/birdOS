#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fetch only reviewed workload artifacts outside the birdOS checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def checked(path, sha256, size):
    return (path.is_file() and not path.is_symlink() and path.stat().st_size == size
            and digest(path) == sha256)


def fetch(row, out):
    name, sha, size, url = (row[k] for k in ('filename', 'sha256', 'bytes', 'url'))
    if Path(name).name != name or name in ('', '.', '..') or not re.fullmatch('[0-9a-f]{64}', sha):
        raise ValueError('invalid locked workload identity')
    if not isinstance(size, int) or not 0 < size <= 512 << 20 or not url.startswith('https://'):
        raise ValueError('invalid locked size or URL')
    target = out / name
    if target.exists() or target.is_symlink():
        if not checked(target, sha, size):
            raise ValueError('existing file differs: ' + str(target))
        return target
    with tempfile.TemporaryDirectory(prefix='.workload-', dir=out) as d:
        download = Path(d) / 'download'
        subprocess.run(['curl', '--fail', '--silent', '--show-error', '--location',
                        '--proto', '=https', '--proto-redir', '=https', '--max-time', '180',
                        '--retry', '1', '--max-filesize', str(row.get('archive_bytes', size)), '--output', str(download), url], check=True)
        if 'member' in row:
            if not checked(download, row['archive_sha256'], row['archive_bytes']):
                raise ValueError('archive hash or size mismatch: ' + name)
            with zipfile.ZipFile(download) as z:
                entries = [i for i in z.infolist() if i.filename == row['member']]
                if len(entries) != 1 or entries[0].file_size != size:
                    raise ValueError('missing, ambiguous or wrong-size archive member')
                # Never extract arbitrary paths. Read only the exact locked member.
                rom = Path(d) / 'member'
                rom.write_bytes(z.read(entries[0]))
        else:
            rom = download
        if not checked(rom, sha, size):
            raise ValueError('workload hash or size mismatch: ' + name)
        # Exclusive creation: an existing file is never overwritten.
        target.hardlink_to(rom)
    return target


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    p.add_argument('--system', action='append', help='select a reviewed system; default: all')
    a = p.parse_args()
    out = a.output.resolve()
    if out == REPO or out.is_relative_to(REPO):
        p.error('output must be outside birdOS checkout')
    rows = json.loads((HERE / 'workloads.json').read_text())
    systems = {r['system'] for r in rows}
    if set(a.system or ()) - systems:
        p.error('unreviewed or unknown system (see README)')
    out.mkdir(parents=True, exist_ok=True)
    for row in rows:
        if not a.system or row['system'] in a.system:
            print(row['system'], fetch(row, out), row['sha256'])


if __name__ == '__main__':
    main()
