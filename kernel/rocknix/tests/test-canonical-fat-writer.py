#!/usr/bin/env python3
"""Exercise actual shared FAT mount gate without mounting or writing any card."""
from pathlib import Path
import subprocess
root = Path(__file__).resolve().parents[3]
helper = root / 'firmware/mac-stock-root-card-identity.sh'
prefix = '/dev/disk10s1 on /Volumes/BIRD ('
legacy = prefix + 'msdos, local, noowners)\n'
cases = {
    'legacy': (legacy, True),
    'fskit': (prefix + 'msdos, local, fskit)\n', False),
    'read-only': (prefix + 'msdos, read-only)\n', False),
    'wrong-device': (legacy.replace('disk10s1', 'disk11s1'), False),
    'wrong-path': (legacy.replace('/Volumes/BIRD (', '/Volumes/BIRD other ('), False),
    'wrong-filesystem': (legacy.replace('msdos', 'exfat'), False),
    'missing': ('', False),
    'duplicate': (legacy + legacy, False),
    'malformed': (legacy.rstrip()[:-1] + '\n', False),
    'other-mount': ('/dev/disk1s1 on / (apfs)\n' + legacy, True),
}
runs = [(name, listing, good, '0') for name, (listing, good) in cases.items()]
# macOS 27: FSKit is accepted, and nothing else is relaxed.
runs += [(name, listing, good or name == 'fskit', '1') for name, (listing, good) in cases.items()]
runs.append(('fskit-read-only', prefix + 'msdos, fskit, read-only)\n', False, '1'))
for name, listing, good, fskit_ok in runs:
    result = subprocess.run(['sh', '-ec', '''
fail() { echo "$*" >&2; exit 1; }
. "$1"
BIRD=/Volumes/BIRD
WHOLE=disk10
BIRD_FSKIT_WRITER_OK=$2
validate_bird_fat_writer_listing
''', 'test', str(helper), fskit_ok], input=listing, text=True, capture_output=True)
    assert (result.returncode == 0) == good, (name, fskit_ok, result.stderr)
for name, host_mode, first_write in [
    ('build-and-deploy.sh', 'HOST_TEST_MODE', 'probe_writable_volume()'),
    ('firmware/mac-update-rocknix-stock-root-v6.sh', 'BIRD_HOST_TEST_MODE', 'mkdir -p "$RELEASES"'),
]:
    source = (root / name).read_text()
    guard = source.index(f'[ "${host_mode}" = 1 ] || require_safe_bird_fat_writer')
    lock = source.index('bird_card_lock_acquire\n')
    identity = source.index('validate_stock_root_card_identity\n', lock)
    assert lock < identity < guard < source.index(first_write)
    if name == 'build-and-deploy.sh':
        dry = source.index('if [ "$DRY_RUN" -eq 1 ]; then')
        assert dry < source.index('exit 0', dry) < guard
print('PASS: canonical shared FAT writer guard; 21 mount cases and mutation/dry-run ordering')
