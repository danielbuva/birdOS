#!/usr/bin/env python3
"""Verify the fixed-XOR source identity is admitted only with matching input."""
from pathlib import Path
import hashlib
import importlib.util
import sys
ROOT = Path(__file__).resolve().parents[3]
path = ROOT / 'kernel/rocknix/dev-release-tool.py'
spec = importlib.util.spec_from_file_location('xor_dev_provider', path)
m = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m
spec.loader.exec_module(m)
record = ROOT / 'kernel/rocknix/source-kernel-fixed-xor-lz4.tsv'
digest = hashlib.sha256(record.read_bytes()).hexdigest()
assert digest == m.SOURCE_FIXED_XOR_AUTHORITY_SHA256
assert record.name in m.OPTIONAL_SOURCE_KERNEL_INPUTS

def manifest(joypad, authority):
    rows = [f'input\trocknix-singleadc-joypad.ko\tfixture\t1\t{joypad}',
            f'input\t{record.name}\tfixture\t1\t{authority}']
    return m.Manifest('candidate', '0' * 40, 'clean', rows, [], [], {})

assert m.early_kernel_authority(manifest(m.SOURCE_PARITY_JOYPAD_SHA256, digest)) == 'source-fixed-xor'
for joypad, authority in [(m.STOCK_JOYPAD_SHA256, digest),
                          (m.SOURCE_PARITY_JOYPAD_SHA256, '0' * 64),
                          ('0' * 64, digest)]:
    try:
        m.early_kernel_authority(manifest(joypad, authority))
    except m.DevError:
        pass
    else:
        raise AssertionError('mismatched kernel/joypad authority admitted')
for consumer in ['build-and-deploy.sh', 'kernel/rocknix/build-stock-root-compat.sh']:
    assert digest in (ROOT / consumer).read_text()
for consumer in ['kernel/rocknix/stock-root/post-flash.sh',
                 'firmware/mac-update-rocknix-stock-root-v6.sh']:
    assert record.name in (ROOT / consumer).read_text()
print('Fixed-XOR provider identity and rejection tests: PASS')

record = ROOT / 'kernel/rocknix/source-kernel-trim1-lz4.tsv'
digest = hashlib.sha256(record.read_bytes()).hexdigest()
assert digest == m.SOURCE_TRIM1_AUTHORITY_SHA256
inputs = dict(row.split('\t') for row in record.read_text().splitlines())
assert inputs['joypad-module-sha256'] == m.SOURCE_TRIM1_JOYPAD_SHA256
assert int(inputs['kernel-bytes']) < int(inputs['fixed-xor-kernel-comp-size'])
assert record.name in m.OPTIONAL_SOURCE_KERNEL_INPUTS
assert m.early_kernel_authority(manifest(m.SOURCE_TRIM1_JOYPAD_SHA256, digest)) == 'source-trim1'
try:
    m.early_kernel_authority(manifest(m.SOURCE_PARITY_JOYPAD_SHA256, digest))
except m.DevError:
    pass
else:
    raise AssertionError('Tier 1 accepted the old joypad module')
print('Tier 1 provider identity and rejection tests: PASS')
