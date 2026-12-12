#!/usr/bin/env python3
"""Check the fixed-XOR prefix guards and canonical activation order."""
from pathlib import Path
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
ROOT = Path(__file__).resolve().parents[3]
source = (ROOT / 'build-and-deploy.sh').read_text()
updater = (ROOT / 'firmware/mac-update-rocknix-stock-root-v6.sh').read_text()
installer_name = 'mac-install-no-raid6-benchmark-pair.sh'
installer_source = (ROOT / 'firmware' / installer_name).read_text()
start = source.index('if [ "$KERNEL_AUTHORITY" = source-fixed-xor ] && [ "$DEVICE" -eq 0 ]; then', source.index('# The accepted decoder consumes'))
end = source.index('\nfi', start) + len('\nfi')
branch = source[start:end]
assert source.index('"$UPDATER"; then') < source.index("fail 'active selector does not name the deployed release'") < start < source.index('ROTATION_LOCKED_WHOLE=$WHOLE')
assert source.index('--verify-output "$ROOT/kernel/work/bird-fixed-xor-pair"') < source.index('"$UPDATER"; then')

def prefix_guard(script, condition, first_write):
    lock = script.index('\nbird_card_lock_acquire\n')
    boundary = script.index('\nreject_dev_current_production_state\n', lock)
    begin = script.index(f'if [ {condition} ]; then', boundary)
    end = script.index('\nfi', begin) + len('\nfi')
    assert lock < begin < end < script.index(first_write, lock)
    return script[begin:end]


preflight = prefix_guard(source, '"$KERNEL_AUTHORITY" = source-fixed-xor ] && [ "$DEVICE" -eq 0', '\nprobe_writable_volume "$BIRD"')
recheck = prefix_guard(updater, '"$FIXED_XOR_KERNEL" = 1', '\nmkdir -p "$RELEASES"')
assert source.index(preflight) < source.index('\n\t\tarchive_and_remove_retired_release "$PLANNED_ID"')
assert updater.index('elif grep -Fqx source-kernel-fixed-xor-lz4.tsv "$MANIFEST_INPUTS"; then\n\tFIXED_XOR_KERNEL=1') < updater.index('\nbird_card_lock_acquire\n')

# A device-written release replaces the sudo prefix read with one made by the
# device, before card mode and before any write; nothing else may skip it.
device_read = source.index('BIRD_DEVICE_PREFIX_SHA=$("$ROOT/bird-usb.sh" run')
assert source.index('\nunset BIRD_DEVICE_PREFIX_SHA\n') < device_read < source.index('"$ROOT/bird-usb.sh" card')
# Tier 1 captures the full prefix before card mode and checks it again
# against the actual candidate kernel before any updater writes.
verify_command = 'python3 "$ROOT/kernel/rocknix/trim/verify-boot-prefix.py"'
assert (source.index('unset BIRD_TRIM1_PREFIX') < source.index('>"$BIRD_TRIM1_PREFIX"')
        < source.index(verify_command) < source.index('export BIRD_TRIM1_PREFIX BIRD_DEVICE_PREFIX_SHA')
        < source.index('"$ROOT/bird-usb.sh" card'))
start = updater.index('\n', updater.index('elif grep -Fqx source-kernel-trim1-lz4.tsv'))
end = updater.index('\n\tprintf ', start)
assert start < updater.index(verify_command) < end < updater.index('\nbird_card_lock_acquire\n')
trim_guard = 'fail() { exit 23; }\n' + updater[start:end]
with tempfile.TemporaryDirectory(prefix='bird-trim1-proof-') as tmp:
    verifier = Path(tmp) / "kernel/rocknix/trim/verify-boot-prefix.py"
    verifier.parent.mkdir(parents=True)
    verifier.write_text('import os, sys\nassert sys.argv[1:] == ["proof", "release/KERNEL"]\n'
                        'print("valid")\nsys.exit(int(os.environ["CHECK"]))\n')
    env = dict(os.environ, ROOT=tmp, CANDIDATE="release", BIRD_TRIM1_PREFIX="proof",
               BIRD_CARD_MIRROR="1", BIRD_DEVICE_PREFIX_SHA="valid", CHECK="0")
    for override in ({}, {"BIRD_CARD_MIRROR": "0"}, {"BIRD_DEVICE_PREFIX_SHA": "changed"},
                     {"BIRD_TRIM1_PREFIX": ""}, {"CHECK": "1"}):
        result = subprocess.run(["sh", "-euc", trim_guard], env=env | override)
        assert result.returncode == (23 if override else 0), override
pin = re.search(r'^FIXED_XOR_PREFIX_SHA=([0-9a-f]{64})$', source, re.M)[1]
skip = updater[updater.index('# A device-written release had its raw prefix'):]
skip = skip[:skip.index('\nfi') + len('\nfi')]
assert f'TARGET_PREFIX_SHA={pin}' in installer_source[installer_source.index('\tfixed-xor)'):]
for mirror, digest, expected in (('1', pin, '0'), ('0', pin, '1'), ('1', 'a' * 64, '1'), ('1', '', '1')):
    result = subprocess.run(['sh', '-euc', skip + '\nprintf %s "$FIXED_XOR_KERNEL"'], capture_output=True, text=True,
                            env={'FIXED_XOR_KERNEL': '1', 'BIRD_CARD_MIRROR': mirror, 'BIRD_DEVICE_PREFIX_SHA': digest})
    assert (result.returncode, result.stdout) == (0, expected), result

with tempfile.TemporaryDirectory(prefix='bird-xor-deploy-order-') as temp:
    root = Path(temp)
    (root / 'firmware').mkdir()
    installer = root / 'firmware' / installer_name
    installer.write_text('#!/bin/sh\nprintf "%s\\n" "$BIRD_BOOT_PAIR_PROFILE" "$BIRD" "$DATA" "$@" > "$TRACE"\nexit "$RESULT"\n')
    for authority, result in [('source-fixed-xor','0'),('source-fixed-xor','1'),('source-deferred-wifi','0')]:
        trace = root / 'trace'
        trace.unlink(missing_ok=True)
        env = dict(os.environ, ROOT=str(root), KERNEL_AUTHORITY=authority, BIRD='/fixture/BIRD', DATA='/fixture/DATA', WHOLE='disk99', TRACE=str(trace), RESULT=result, DEVICE='0')
        execution = subprocess.run(['sh','-c','fail() { exit 23; };\n'+branch], env=env)
        if authority == 'source-fixed-xor':
            assert execution.returncode == (0 if result == '0' else 23)
            assert trace.read_text().splitlines() == ['fixed-xor','/fixture/BIRD','/fixture/DATA','/dev/disk99','--install',str(root/'kernel/work/bird-fixed-xor-pair')]
        else:
            assert execution.returncode == 0 and not trace.exists()
    for guard, enabled, disabled in (
        (preflight, {'KERNEL_AUTHORITY': 'source-fixed-xor'}, {'KERNEL_AUTHORITY': 'source-deferred-wifi'}),
        (preflight, {'KERNEL_AUTHORITY': 'source-fixed-xor'}, {'KERNEL_AUTHORITY': 'source-fixed-xor', 'DEVICE': '1'}),
        (recheck, {'FIXED_XOR_KERNEL': '1'}, {'FIXED_XOR_KERNEL': '0'}),
    ):
        guarded_script = 'fail() { exit 23; };\n' + guard + '\nprintf "next step\\n"'
        for variables, result, expected in ((enabled, '0', 0), (enabled, '1', 23), (disabled, '0', 0)):
            trace.unlink(missing_ok=True)
            execution = subprocess.run(['sh', '-c', guarded_script], env=env | variables | {'RESULT': result}, capture_output=True)
            assert execution.returncode == expected
            assert execution.stdout == (b'next step\n' if expected == 0 else b'')
            if variables == enabled:
                assert trace.read_text().splitlines() == ['fixed-xor', '/fixture/BIRD', '/fixture/DATA', '/dev/disk99', '--check-prefix']
            else:
                assert not trace.exists()


with tempfile.TemporaryDirectory(prefix='bird-xor-prefix-') as temp:
    root = Path(temp)
    firmware = root / 'firmware'
    firmware.mkdir()
    verifier_dir = root / 'kernel/rocknix'
    verifier_dir.mkdir(parents=True)
    verifier = verifier_dir / 'verify-fixed-xor-pair-build.py'
    shutil.copyfile(ROOT / 'kernel/rocknix' / verifier.name, verifier)

    # Seal synthetic card prefixes into a private copy of the installer.
    # Leave the verifier pin, raw reader and action dispatch unchanged.
    prefix_size = 16 * 1024 * 1024
    fixed_xor_start = installer_source.index('\tfixed-xor)')
    script = installer_source[:fixed_xor_start]
    fixed_xor_profile = installer_source[fixed_xor_start:]
    for name, marker in (('BASE', b'base'), ('TARGET', b'target'), ('UNKNOWN', b'unknown'), ('SHORT', b'short')):
        fixture = root / name
        size = prefix_size - 1 if name == 'SHORT' else prefix_size
        contents = marker.ljust(size, b'\0')
        fixture.write_bytes(contents)
        if name in ('BASE', 'TARGET'):
            digest = hashlib.sha256(contents).hexdigest()
            fixed_xor_profile, replacements = re.subn(rf'{name}_PREFIX_SHA=[0-9a-f]{{64}}', f'{name}_PREFIX_SHA={digest}', fixed_xor_profile)
            assert replacements == 1
    installer = firmware / installer_name
    installer.write_text(script + fixed_xor_profile)
    (firmware / 'mac-stock-root-card-identity.sh').write_text('validate_stock_root_card_identity() { WHOLE=disk99; }\n')
    (firmware / 'mac-removable-device.sh').write_text('bird_require_safe_removable_device() { [ "$1" = /dev/disk99 ]; }\n')
    (firmware / 'mac-bird-card-lock.sh').write_text('bird_card_lock_acquire() { exit 99; }\n')

    def stub(name, body):
        path = root / name
        path.write_text('#!/bin/sh\nset -eu\n' + body)
        path.chmod(0o700)

    stub('uname', 'printf "Darwin\\n"\n')
    stub('stat', '[ "$#" -eq 3 ] && [ "$1 $2" = "-f %z" ]\nwc -c <"$3" | tr -d " "\n')
    stub('gdd', 'exit 99\n')
    stub('diskutil', 'printf "unexpected diskutil: %s\\n" "$*" >>"$TRACE"\nexit 99\n')
    stub('sudo', '''
[ "$*" = "-n $GDD if=/dev/rdisk99 bs=4M count=16777216 iflag=count_bytes,fullblock status=none" ]
printf 'read\\n' >>"$TRACE"
[ "$RAW_ACCESS" = 1 ]
cat "$CARD_PREFIX"
''')
    stub('python3', '''
[ "$*" = "$TEST_VERIFIER --verify-card-target $BIRD --action install" ]
printf 'verify selected target\\n' >>"$TRACE"
[ "$SELECTED_TARGET" = 1 ]
''')
    trace = root / 'trace'
    env = dict(os.environ, PATH=f'{root}:{os.environ["PATH"]}', TMPDIR=str(root),
               TRACE=str(trace), GDD=str(root / 'gdd'), TEST_VERIFIER=str(verifier),
               BIRD_BOOT_PAIR_PROFILE='fixed-xor', BIRD_DEVICE_INFO='', BIRD='/fixture/BIRD')
    for name, access, selected, device, expected, diagnostic, operations in (
        ('BASE', '1', '0', '/dev/disk99', 0, 'accepted fixed-XOR predecessor', ['read']),
        ('TARGET', '1', '1', '/dev/disk99', 0, 'installed fixed-XOR prefix', ['read', 'verify selected target']),
        ('TARGET', '1', '0', '/dev/disk99', 1, 'requires a verified matching selected', ['read', 'verify selected target']),
        ('UNKNOWN', '1', '1', '/dev/disk99', 1, 'neither reviewed fixed-XOR prefix', ['read']),
        ('SHORT', '1', '1', '/dev/disk99', 1, 'could not read the complete', ['read']),
        ('BASE', '0', '1', '/dev/disk99', 1, 'could not read the complete', ['read']),
        ('BASE', '1', '1', '/dev/disk98', 1, 'requested disk differs', []),
    ):
        trace.write_text('')
        execution = subprocess.run(
            ['sh', str(installer), device, '--check-prefix'], capture_output=True, text=True,
            env=env | {'CARD_PREFIX': str(root / name), 'RAW_ACCESS': access, 'SELECTED_TARGET': selected},
        )
        assert execution.returncode == expected, execution
        assert diagnostic in execution.stdout + execution.stderr, execution
        assert trace.read_text().splitlines() == operations
        assert not list(root.glob('bird-boot-pair-check.*'))

print('Fixed-XOR raw prefix guards and activation-before-bound-shrink coordination: PASS')
