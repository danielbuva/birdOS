#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Is ext4's mark "needs recovery" always on the disk before anything on /storage changes?

    check-storage-mark.py IMAGE [ROUNDS [late|now]]

IMAGE is an AArch64 Linux with tools/system/ext4-late-super.patch (EXT4_FS, VIRTIO_BLK, VIRTIO_MMIO), best with HZ / 50 in
place of 2 * HZ, so that the mark comes by itself while the test runs, and once with PROVE_LOCKING. A volume is opened ROUNDS times.
Each time four programs change it at the same moment, or it is frozen, turned to read-only and back, or closed. After each
change the disk itself is read. "now" is for a Linux without the patch, where no opening may leave the mark for later.
What a power cut then leaves is check-storage-list.py's part.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

image, rounds = Path(sys.argv[1]).resolve(), int(sys.argv[2]) if len(sys.argv) > 2 else 400
late = sys.argv[3:] != ['now']
with tempfile.TemporaryDirectory(prefix='bird-mark.') as temp:
    work = Path(temp)
    (work/'root').mkdir()
    subprocess.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-Wall', '-Wextra', '-o', work/'root/init',
                    Path(__file__).with_suffix('.c'), '-lpthread'], check=True)
    with (work/'initrd').open('wb') as f:
        subprocess.run(['cpio', '-o', '-H', 'newc', '--quiet'], cwd=work/'root', input=b'init\n', stdout=f, check=True)
    disk = work/'disk'
    subprocess.run(['truncate', '-s', '24M', disk], check=True)
    subprocess.run(['mkfs.ext4', '-q', '-b', '4096', '-J', 'size=4', '-O', 'orphan_file,metadata_csum', disk], check=True)
    text = subprocess.run(
        ['qemu-system-aarch64', '-M', 'virt', '-cpu', 'cortex-a53', '-smp', '4', '-m', '512', '-nographic', '-no-reboot', '-net', 'none',
         '-kernel', image, '-initrd', work/'initrd', '-append', f'console=ttyAMA0 quiet panic=-1 rdinit=/init rounds={rounds}',
         '-blockdev', f'driver=raw,node-name=n,cache.direct=off,file.driver=file,file.filename={disk}', '-device', 'virtio-blk-device,drive=n'],
        capture_output=True, text=True, errors='replace', timeout=900, stdin=subprocess.DEVNULL).stdout
    print(*re.findall(r'^(?:WRONG|LOG|ROUNDS).*', text, re.M)[:20], sep='\n')
    found = re.search(r'^ROUNDS (\d+) late (\d+) alone (\d+) .* WRONG (\d+)', text, re.M)
    good = bool(found) and 'DONE' in text and int(found[1]) == rounds and found[4] == '0' and (int(found[2]) > 0) == late
    if not found:
        print(text[-3000:])
    checked = subprocess.run(['e2fsck', '-fn', disk], capture_output=True, text=True)
    if checked.returncode:
        print(checked.stdout[-1500:])
    print('PASS' if good and not checked.returncode else 'FAILED')
    sys.exit(not good or bool(checked.returncode))
