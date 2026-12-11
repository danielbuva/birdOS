#!/usr/bin/env python3
"""Exercise full immutable release verification before any paired raw write."""
from pathlib import Path
import importlib.util
import hashlib
import os
import shutil
import sys
import tempfile
ROOT = Path(__file__).resolve().parents[3]
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m
v = load('xor_pair_gate', ROOT / 'kernel/rocknix/verify-fixed-xor-pair-build.py')
d = load('xor_dev_gate', ROOT / 'kernel/rocknix/dev-release-tool.py')
sha = lambda b: hashlib.sha256(b).hexdigest()
frame_path = Path(os.environ.get('BIRD_FIXED_XOR_FRAME', str(ROOT / 'kernel/work/bird-fixed-xor-pair/KERNEL.lz4')))
if not frame_path.is_file():
    print('Fixed-XOR card target tests: SKIP (exact frame unavailable)')
    raise SystemExit(0)
frame = frame_path.read_bytes()
assert sha(frame) == v.LZ4_SHA256

def fixture(root):
    release = root / 'bird-releases/candidate'
    (release / 'bird').mkdir(parents=True)
    (root / 'extlinux').mkdir()
    files = {'KERNEL':frame, 'bird-initramfs.cpio.gz':b'fixture-initramfs',
             'dtb.img':b'fixture-dtb', 'bird/bird-device-contract.tsv':b'fixture-device'}
    rows = [f'schema\t{d.MANIFEST_SCHEMA}', 'release\tcandidate',
            'target-mode-policy\tfat-capability', 'source-commit\t' + '0'*40 + '\tclean',
            'artifact\tdevice-contract\tbird/bird-device-contract.tsv\t'+sha(files['bird/bird-device-contract.tsv']),
            'artifact\tcatalog\tlauncher/catalog.generated.h\t'+'0'*64]
    for name in sorted(d.EXPECTED_INPUTS | {v.SOURCE_AUTHORITY.name}):
        digest = v.SOURCE_AUTHORITY_SHA256 if name == v.SOURCE_AUTHORITY.name else '0'*64
        rows.append(f'input\t{name}\t644\t1\t{digest}\tfixture')
    for name, data in files.items():
        (release / name).write_bytes(data)
        rows.append(f'file\t{name}\t644\t{len(data)}\t{sha(data)}')
    manifest = ('\n'.join(rows)+'\n').encode()
    (release / 'deploy-manifest.tsv').write_bytes(manifest)
    (release / '.complete').write_text(sha(manifest)+'\n')
    (root / 'extlinux/extlinux.conf').write_text('DEFAULT bird\nLABEL bird\nLINUX /bird-releases/candidate/KERNEL\nINITRD /bird-releases/candidate/bird-initramfs.cpio.gz\nFDT /bird-releases/candidate/dtb.img\nAPPEND bird_release=candidate\n')
    return release

def reject(root):
    try:
        v.verify_card_target(root, '--install')
    except (SystemExit, Exception) as e:
        # Core imports its own DevError class; all rejection paths are errors.
        return str(e)
    raise AssertionError('unsafe paired raw-write target accepted')

with tempfile.TemporaryDirectory(prefix='bird-xor-card-gate-') as temp:
    root = Path(temp)
    release = fixture(root)
    v.verify_card_target(root, '--install')
    try:
        v.verify_card_target(root, '--restore-deferred-wifi')
    except SystemExit as error:
        assert 'kernel does not match' in str(error)
    else:
        raise AssertionError('wrong reverse pairing accepted')
    for name in ['bird-dev', 'BIRD-DEV', 'bird-dev-cleanup.tsv', '.bird-dev-cleanup.tsv.dev-new.123', 'bird-releases/dev-current', 'bird-releases/.dev-current.new.123']:
        path = root / name
        path.mkdir()
        assert 'development' in reject(root)
        path.rmdir()
    (release / 'bird-initramfs.cpio.gz').write_bytes(b'corrupt')
    assert 'release file changed' in reject(root)
    (release / 'bird-initramfs.cpio.gz').write_bytes(b'fixture-initramfs')
    (release / '.complete').write_text('0'*64+'\n')
    assert 'completion marker changed' in reject(root)
    (release / '.complete').write_text(sha((release/'deploy-manifest.tsv').read_bytes())+'\n')
    manifest = (release/'deploy-manifest.tsv').read_text()
    changed_frame = bytes([frame[0] ^ 1]) + frame[1:]
    (release/'KERNEL').write_bytes(changed_frame)
    changed_manifest = manifest.replace(sha(frame), sha(changed_frame))
    (release/'deploy-manifest.tsv').write_text(changed_manifest)
    (release/'.complete').write_text(sha(changed_manifest.encode())+'\n')
    assert 'kernel does not match' in reject(root)
    (release/'KERNEL').write_bytes(frame)
    altered = manifest.replace(v.SOURCE_AUTHORITY_SHA256, '0'*64)
    (release/'deploy-manifest.tsv').write_text(altered)
    (release/'.complete').write_text(sha(altered.encode())+'\n')
    assert 'kernel does not match' in reject(root)
    # Published source authority cannot be redefined along with its checksum.
    saved = v.SOURCE_AUTHORITY
    altered_source = root / 'altered-source.tsv'
    altered_source.write_bytes(saved.read_bytes()+b'unsafe\tyes\n')
    v.SOURCE_AUTHORITY = altered_source
    try:
        v.verify_source_authority()
    except SystemExit as error:
        assert 'authority identity changed' in str(error)
    else:
        raise AssertionError('redefined source authority accepted')
    finally:
        v.SOURCE_AUTHORITY = saved
print('Fixed-XOR immutable selected-kernel/no-dev/raw-write gate: PASS')
