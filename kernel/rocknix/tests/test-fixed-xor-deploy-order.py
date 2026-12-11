#!/usr/bin/env python3
"""Run the actual canonical pair-install branch against a non-writing stub."""
from pathlib import Path
import os
import subprocess
import tempfile
ROOT = Path(__file__).resolve().parents[3]
source = (ROOT / 'build-and-deploy.sh').read_text()
start = source.index('if [ "$KERNEL_AUTHORITY" = source-fixed-xor ]; then', source.index('# The accepted decoder consumes'))
end = source.index('\nfi', start) + len('\nfi')
branch = source[start:end]
assert source.index('"$UPDATER"; then') < source.index("fail 'active selector does not name the deployed release'") < start < source.index('ROTATION_LOCKED_WHOLE=$WHOLE')
assert source.index('--verify-output "$ROOT/kernel/work/bird-fixed-xor-pair"') < source.index('"$UPDATER"; then')
with tempfile.TemporaryDirectory(prefix='bird-xor-deploy-order-') as temp:
    root = Path(temp)
    (root / 'firmware').mkdir()
    installer = root / 'firmware/mac-install-no-raid6-benchmark-pair.sh'
    installer.write_text('#!/bin/sh\nprintf "%s\\n" "$BIRD_BOOT_PAIR_PROFILE" "$BIRD" "$DATA" "$@" > "$TRACE"\nexit "$RESULT"\n')
    for authority, result in [('source-fixed-xor','0'),('source-fixed-xor','1'),('source-deferred-wifi','0')]:
        trace = root / 'trace'
        trace.unlink(missing_ok=True)
        env = dict(os.environ, ROOT=str(root), KERNEL_AUTHORITY=authority, BIRD='/fixture/BIRD', DATA='/fixture/DATA', WHOLE='disk99', TRACE=str(trace), RESULT=result)
        execution = subprocess.run(['sh','-c','fail() { exit 23; };\n'+branch], env=env)
        if authority == 'source-fixed-xor':
            assert execution.returncode == (0 if result == '0' else 23)
            assert trace.read_text().splitlines() == ['fixed-xor','/fixture/BIRD','/fixture/DATA','/dev/disk99','--install',str(root/'kernel/work/bird-fixed-xor-pair')]
        else:
            assert execution.returncode == 0 and not trace.exists()
print('Fixed-XOR canonical activation-before-bound-shrink coordination: PASS')
