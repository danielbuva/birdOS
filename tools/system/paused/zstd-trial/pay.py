import sys
from pathlib import Path
S=Path('/private/tmp/claude-501/s/450336337023/scratchpad'); p=(S/'lab/lab/payload.bin').read_bytes()
for k in 'zl':
    q=p
    for a,b in ((b'bird_fat_lba=11111111',b'bird_fat_lba=%08x'%int(sys.argv[1])),(b'bird_lab_conf=/extlinux/arm_.conf',b'bird_lab_conf=//extlinux/arm'+k.encode()+b'.con')):
        assert q.count(a)==1 and len(a)==len(b); q=q.replace(a,b)
    assert b'bird-harness-watchdog-kept' in q; (S/f'z/pay-{k}.bin').write_bytes(q)
