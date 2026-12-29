#!/usr/bin/env python3
"""Plug a TV into the emulated RG34XX-SP while a program draws on the panel.

    check-tv.py QEMU DTB IMAGE MODULE_TREE [OLD_IMAGE]

QEMU is qemu-system-aarch64 8.2.2 with h700-qemu.patch and h700-tv.patch, DTB
the ordinary panel tree, IMAGE a kernel built with tv_out=1 and MODULE_TREE a
folder with its modules. The program (tv-guest.c) only knows the panel. It has to
keep drawing without a lost picture, and the HDMI supply be on only with the picture on the TV, through plugs, unplugs, a TV in standby and
a mode set, at the TV's pace while it is attached and at the panel's otherwise.
The model's TV blanks 50 times a second, not 60, so that the two differ.
With OLD_IMAGE, a kernel without the patch, both must also tell the display the
same words in the same order when no module is loaded.
This shows logic, not a picture: a real TV is still owed (docs/HDMI.md).
Needs aarch64-linux-gnu-gcc (or CC) and cpio.
"""
import gzip
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
CMDLINE = ('quiet fbcon=map:1 vt.global_cursor_default=0 panic=5 '
           'pty.legacy_count=0 8250.nr_uarts=2 video=HDMI-A-1:720x480@60')
# What modprobe would load for bird-tv, in order. The sound ones it asks for itself.
MODULES = ('drm_display_helper', 'dw-hdmi', 'sun8i-drm-hdmi', 'snd-soc-hdmi-codec', 'dw-hdmi-i2s-audio',
           'sun50i-h616-ahub', 'snd-soc-simple-card-utils', 'snd-soc-simple-card', 'bird-tv')
PANEL, TV = 60, 50
# name: (pace, on the TV, sound)
STATES = {
    'before': (PANEL, None, None), 'loaded': (PANEL, False, False), 'TV': (TV, True, True),
    'mode set on the TV': (TV, True, True), 'unplugged': (PANEL, False, False),
    'a short drop of the plug line': (TV, True, True),
    'TV lets go of the plug line only': (PANEL, False, False),
    'TV in standby': (TV, True, False), 'TV woke': (TV, True, True),
    'plugged with the screen off': (TV, True, True),
    'unplugged with the screen off': (PANEL, False, False), '25 more times': (PANEL, False, False),
}
EARLY = {'before': (PANEL, None, None), 'loaded with a TV': (TV, True, True), 'unplugged': (PANEL, False, False)}


def edid():
    """A 1080p TV with sound: a base block and one CEA block."""
    base = bytearray(128)
    base[0:8] = bytes([0, 255, 255, 255, 255, 255, 255, 0])
    base[8:20] = bytes([0x09, 0x52, 1, 0, 1, 0, 0, 0, 1, 30, 1, 3])
    base[20:24] = bytes([0x80, 100, 56, 120])
    base[24] = 0x0a
    base[38:54] = bytes([1] * 16)
    base[54:72] = bytes([0x02, 0x3a, 0x80, 0x18, 0x71, 0x38, 0x2d, 0x40, 0x58, 0x2c, 0x45, 0, 0xe8, 0x12, 0x11, 0, 0, 0x1e])
    base[72:90] = bytes([0, 0, 0, 0xfc, 0]) + b'bird TV\n     '
    base[90:108] = bytes([0, 0, 0, 0xfd, 0, 50, 60, 30, 70, 15, 0, 10, 32, 32, 32, 32, 32, 32])
    base[111] = 0x10
    base[126] = 1
    base[127] = -sum(base[:127]) & 255
    data = bytes([0x44, 16, 4, 2, 3]) + bytes([0x23, 0x09, 0x07, 0x07]) + bytes([0x83, 1, 0, 0]) + \
        bytes([0x65, 0x03, 0x0c, 0, 0x10, 0])
    cea = bytearray(128)
    cea[0:4] = bytes([2, 3, 4 + len(data), 0x40])
    cea[4:4 + len(data)] = data
    cea[127] = -sum(cea[:127]) & 255
    return bytes(base + cea)


def archive(work, files):
    root = work / 'root'
    subprocess.run(['rm', '-rf', root], check=True)
    root.mkdir()
    for name, data in files.items():
        (root / name).write_bytes(data)
        (root / name).chmod(0o755)
    names = ''.join(f'{name}\n' for name in files).encode()
    made = subprocess.run(['cpio', '--quiet', '-o', '-H', 'newc'], input=names, cwd=root,
                          stdout=subprocess.PIPE, check=True).stdout
    path = work / 'initrd'
    path.write_bytes(gzip.compress(made, 1))
    return path


def boot(qemu, dtb, image, work, files, seconds=170):
    initrd, out, told = archive(work, files), work / 'console', work / 'display'
    out.unlink(missing_ok=True)
    guest = subprocess.Popen(
        [qemu, '-M', 'h700', '-m', '2G', '-display', 'none', '-monitor', 'none',
         '-serial', f'file:{out}', '-kernel', image, '-dtb', dtb, '-initrd', initrd, '-append', CMDLINE,
         '-drive', f'if=sd,index=0,format=raw,file={work / "card"}'],
        env={**os.environ, 'H700_TV_EDID': str(work / 'edid'), 'H700_DISPLAY': str(told)}, stdin=subprocess.DEVNULL)
    text = ''
    try:
        end = time.monotonic() + seconds
        while time.monotonic() < end and guest.poll() is None:
            text = out.read_text(errors='replace').replace('\r', '') if out.exists() else ''
            if '\nEND' in text:
                return text, told.read_text().splitlines()
            time.sleep(0.1)
        sys.exit(f'{image}: no end within {seconds} s\n{text[-4000:]}')
    finally:
        guest.kill()
        guest.wait()


def judge(text, want):
    bad = re.findall(r'^.*BAD .*$', text, re.M)
    bad += re.findall(r'^.*(?:WARNING: (?!memory leak will occur if overlay)|BUG:|Oops|Call trace|bird-tv.*(?:no picture|no HDMI sound|stays on|clocks run)).*$', text, re.M)
    bad = list(dict.fromkeys(bad))
    seen = {name: dict(zip(rest.split()[::2], rest.split()[1::2]))
            for name, rest in re.findall(r'^STATE ([^:]*): (.*)$', text, re.M)}
    if list(seen) != list(want):
        bad.append(f'states {list(seen)}')
    clocks = {(s['pll'], s['lcd']) for s in seen.values()}
    if len(clocks) != 1:
        bad.append(f"the panel's clock moved: {clocks}")
    for name, (pace, on, sound) in want.items():
        s = seen.get(name)
        if not s:
            continue
        faults = []
        if abs(int(s['flips']) - pace) > 3:
            faults.append(f"{s['flips']} pictures a second, not {pace}")
        if s['lost'] != '0' or float(s['longest']) > 1000:
            faults.append(f"{s['lost']} lost, longest {s['longest']} ms")
        if int(s['ports'], 16) != (0x02 if on else 0x20):
            faults.append(f"engines wired {s['ports']}")
        if on is not None and (s['tv'] == '1') != on:
            faults.append(f"the TV's controller is {s['tv']}")
        for key, value in (('picture', on), ('sound', sound)):
            if value is not None and s[key] != ('connected' if value else 'disconnected'):
                faults.append(f'{key} {s[key]}')
        if on is not None and s['supply'] != ('1' if on else '0'):
            faults.append(f"the PHY's supply is {s['supply']}")
        if (int(s['light']) == 0) != bool(on):
            faults.append(f"panel light {s['light']}")
        bad += [f'{name}: {fault}' for fault in faults]
    heard = re.findall(r'^SOUND (\S+): ok, (pll \S+ pattern \S+)', text, re.M)
    if any('TV' == name for name in want):
        if [name for name, _ in heard] != ['pcmC0D0p', 'pcmC1D0p', 'pcmC0D0p'] or len({pll for _, pll in heard}) != 1:
            bad.append(f'sound {re.findall(r"^SOUND .*$", text, re.M)}')
    return seen, bad


def main():
    if len(sys.argv) not in (5, 6):
        sys.exit(__doc__)
    qemu, dtb, image, tree = sys.argv[1:5]
    modules = {}
    for name in MODULES:
        found = list(Path(tree).rglob(name + '.ko'))
        if len(found) != 1:
            sys.exit(f'{name}.ko: found {len(found)}')
        modules[name + '.ko'] = found[0].read_bytes()
    failed = False
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        subprocess.run([os.environ.get('CC', 'aarch64-linux-gnu-gcc'), '-O2', '-static', '-pthread',
                        '-o', work / 'init', HERE / 'tv-guest.c'], check=True)
        init = {'init': (work / 'init').read_bytes()}
        (work / 'edid').write_bytes(edid())
        with open(work / 'card', 'wb') as card:
            card.truncate(64 << 20)
        full = {**init, **modules, 'modules': ''.join(f'/{name}\n' for name in modules).encode()}
        for name, files, want in (('plugged later', full, STATES), ('plugged from the start', {**full, 'plugged': b''}, EARLY)):
            text, _ = boot(qemu, dtb, image, work, files)
            seen, bad = judge(text, want)
            for line in re.findall(r'^(?:STATE|SOUND|MODULE) .*$', text, re.M):
                print('  ' + line)
            if bad:
                failed = True
                print(text[-6000:])
                print(f'FAIL {name}:\n  ' + '\n  '.join(bad))
            else:
                print(f'ok {name}', flush=True)
        if len(sys.argv) == 6:
            told = {}
            for kernel in (sys.argv[5], image):
                _, words = boot(qemu, dtb, kernel, work, {**init, 'still': b''})
                # Acknowledged blanks come at any point between the others.
                told[kernel] = [w for w in words if not w.startswith('6511004')]
            old, new = told.values()
            if old != new or len(old) < 100:
                failed = True
                at = next((i for i, (a, b) in enumerate(zip(old, new)) if a != b), min(len(old), len(new)))
                print(f'FAIL the panel is told other words from {at} on: {old[at:at + 5]} {new[at:at + 5]}')
            else:
                print(f'ok without the module both kernels tell the display the same {len(new)} words')
    print('FAIL' if failed else 'PASS')
    return failed


if __name__ == '__main__':
    sys.exit(main())
