#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Split boot faults must hit the right read in the right order. No kernel tree required."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import struct
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools/cloud'))
import split_card as card


def layout(offset, sizes, skip, copy):
    table = 32
    front = bytearray(2048)
    packed = sum(sizes) + copy
    struct.pack_into('<2I', front, table, packed, len(sizes))
    at = 0
    for block, size in enumerate(sizes):
        struct.pack_into('<2I', front, table + 16 + 16 * block, at, size)
        at += size
    return front, table, bytes(offset + packed), packed - sum(sizes[:skip]), copy


# The first part of a block can be one byte short, full, or just too long.
# The next block sometimes shares its sector. A copy for the other loader
# must not create a target. A link with no copy is valid too.
for copy in (0, 90000):
    for skip in (0, 1, 511):
        for over in (-1, 0, 1):
            first = card.LANDING - skip + over
            plan = layout(1024 + skip, (512, first, 40000), 1, copy)
            pieces = list(card.transfers(*plan))
            got = [piece[:3] for piece in pieces]
            assert pieces[0][3] == card.LANDING
            if over > 0:
                assert pieces[1][3] == 512
            expected = [(1, 0, 1536)]
            if over > 0:
                expected.append((1, 1, 1536 + card.LANDING))
            second = 1536 + card.LANDING - (512 if over < 0 else 0)
            expected.extend(((2, 0, second), (2, 1, second + card.LANDING)))
            assert got == expected, (skip, over, got)
front, at, archive, left, copy = plan
for bad in ((front, at, archive, left - 1, copy), (front, at, archive, left, copy + 1),
            (front, at, archive, 0, copy), (front, at, b'', left, copy)):
    try:
        list(card.transfers(*bad))
        raise AssertionError('bad boundaries accepted')
    except ValueError:
        pass


def verify(order, events, log=None):
    options = dict(tf1=1, blocks=3, order=order, target=0, spoiled=('timeout', card.ARCHIVE, 512, 2), plan=((1, 1024), (2, 2048)))
    if log is None:
        log = ready
    return card.check(options, log, events, {card.ARCHIVE: 41})


ready = """bird-late: all 3 blocks in place
bird-late: Linux read on from sector 0x2a, 2 parts, 2 errors
card test: read the selector
"""
absent = 'TF1: PF6 1 absent'
present = 'TF1: PF6 2 present'
faults = ['TF1: timeout CMD18 42 0x104', 'TF1: timeout CMD18 42 0x100']
for order, events in [('before', [*faults, absent, present]), ('between', [absent, *faults, present]),
                      ('after', [absent, present, *faults])]:
    events.insert(events.index(faults[0]), 'TF1: CMD18 42 1024')
    events += ['TF1: CMD18 42 1024'] * 2 + ['TF1: CMD18 43 2048']
    assert not verify(order, events)
    for i in range(len(events)):
        assert verify(order, events[:i] + events[i + 1:])
    for other in {'before', 'between', 'after'} - {order}:
        assert verify(other, events)
    for old, new in [(' 42 ', ' 43 '), ('0x100', '0x104'), ('absent', 'present'), ('CMD18', 'CMD17')]:
        assert verify(order, [event.replace(old, new) for event in events])
    assert verify(order, events, ready + 'test: TF1 power off before the last block\n')
    assert verify(order, events + ['TF1: CMD17 43 512'])
    for missing in ('2 parts', 'all 3', '2 errors', 'read the selector'):
        assert verify(order, events, ready.replace(missing, ''))
print('ok - target sectors, timeout counts, order of the switch and the read, and a working disk')

# The scan must occur with exactly this piece next, not after the whole block.
reads = ['TF1: CMD18 42 1024', 'TF1: CMD18 43 2048']
options = dict(tf1=1, blocks=3, plan=((1, 1024), (2, 2048)))
for target in (0, 1):
    for done in (0, 1, 2):
        events = reads[:done] + [absent, present] + reads[done:]
        assert bool(card.check(dict(options, prefix=target), ready.replace('2 errors', '0 errors'),
                               events, {card.ARCHIVE: 41})) == (done != target)

events = [reads[1], absent, present, reads[0]]
assert card.check(dict(options, prefix=0), ready.replace('2 errors', '0 errors'), events, {card.ARCHIVE: 41})
options.update(again=True, cleared=True)
proof = "count=42534601\ncleared=00000000\nthe card can't be read\ncard test: refused a late clear\ncount=42534602\ncard test: read the selector\n"
assert not card.check(options, proof, [absent, present], {})
msg = "card test: refused a late clear\n"
assert not card.check(options, proof.replace(msg, '').replace("the card", msg + "the card"), [absent, present], {})
assert card.check(options, proof.replace(msg, '') + msg, [absent, present], {})
stale = proof.replace("card test: read the selector\n", "").replace("cleared=", "card test: read the selector\ncleared=")
assert card.check(options, stale, [absent, present], {})
for part in proof.splitlines():
    assert card.check(options, proof.replace(part, ''), [absent, present], {})
print('ok - partial reads at the switch and clearing the count before the restart')

# The recovery kernel cannot close the old kernel's file. Require the
# verified order across the two starts, even if the last one reads BIRD.
closed = ("count=42534601\ncleared=00000000\ncard test: DATA busy\ncard test: DATA closed\n"
          "the card can't be read in the background\ncount=42534602\ncard test: read the selector\n")
options = dict(tf1=1, again=True, close_data=True)
assert not card.check(options, closed, [absent, present], {})
for line in closed.splitlines():
    assert card.check(options, closed.replace(line, ''), [absent, present], {})
late = closed.replace('card test: DATA closed\n', '') + 'card test: DATA closed\n'
assert card.check(options, late, [absent, present], {})
# A direct UART write from the kernel once overtook the queued tty line.
# Keep the assertion strict even though the restarted disk can look clean.
reason = "the card can't be read in the background\n"
done = "card test: DATA closed\n"
assert card.check(options, closed.replace(done + reason, reason + done), [absent, present], {})
assert card.CLOSE_DATA.index('!umount("/data")') < card.CLOSE_DATA.index(done.strip()) < \
    card.CLOSE_DATA.index('tcdrain(') < card.CLOSE_DATA.index('reboot(')
print('ok - require the last close on the start that lost the card read')

# Each command has to be reachable by itself and on both sides of
# detection, even when the link has a different number of code blocks.
def rows(sizes):
    front, table, archive, left, _ = layout(256, (512, 512, *sizes), 2, 0)
    fast = bytearray(64)
    struct.pack_into('<Q2I', fast, 48, left + 1024, left, 0)

    def row(name, path, word, moved, change, **options):
        return name, path, dict(options, args=change)

    return list(card.cases(row, str, front, table, fast, archive, {}))


# Choose either of two reads beginning at sector 2, and prove we did.
shared = [t for name, _, t in rows((32, 8192)) if name.startswith('TF1 timeout block ')]
assert [(t['spoiled'][0], t['spoiled'][2]) for t in shared] == [('timeout:512', 1024), ('timeout:8704', 1024)]
for i, t in enumerate(shared):
    target, other = [f'TF1: CMD18 42 {size}' for _, size in (t['plan'][i], t['plan'][1-i])]
    log = ready.replace('2 errors', '1 errors').replace('all 3', 'all 4')
    sample = ['TF1: PF6 1 present']
    # The waiting core can reach the following block ahead of the background thread.
    for valid in ([target, faults[0], target, other], [other, target, faults[0], target]):
        assert not card.check(t, log, valid + sample, {card.ARCHIVE: 40})
    # Same requests, wrong fault. A multiset alone would accept it.
    wrong = [other, faults[0], target, target]
    assert card.check(t, log, wrong + sample, {card.ARCHIVE: 40})
    assert card.check(dict(t, again=True), log, wrong + sample, {card.ARCHIVE: 40})
try:
    rows((32, 32))
except ValueError as exc:
    assert 'same start sector and length' in str(exc)
else:
    raise AssertionError('identical transfers must not count as two distinct targets')
print('ok - two reads starting at the same sector get separate targets')

# The prefix and both blocks end within a sector. Both shared
# boundaries cost a second read. The backup copy is never fetched.
image = bytearray(513)
struct.pack_into('<I', image, 56, 80000 + 90000)
plan = rows((40000, 40000))[0][2]['plan']
assert card.payload_sectors(image, bytes(1280 + 80000 + 90000), plan) == (2, 3, 158)

for sizes in ((10000,), (40000,), (40000, 60123, 65000)):
    trials = rows(sizes)
    plan = trials[0][2]['plan']
    assert len(trials) == len({name for name, _, _ in trials}) == 9 * len(plan) + (24 if len(plan) > 1 else 18)
    power = {name: t for name, path, t in trials if path == 'fast' and 'bird.late_wait=' in t['args']}
    assert set(power) == {'TF1 Linux sleeps', 'TF1 Linux refuses sleep', 'TF1 Linux switches off'}
    assert all('test: code stays on the card' in t['lines'] for t in power.values())
    assert power['TF1 Linux refuses sleep']['spoiled'][2:] == (plan[-1][0] * 512, 14)
    assert 'slept=-1' in power['TF1 Linux refuses sleep']['lines']
    assert 'slept=6' in power['TF1 Linux sleeps']['lines']
    assert 'reboot: Power down' in power['TF1 Linux switches off']['lines']
    data = [(path, t) for _, path, t in trials if t.get('close_data')]
    assert len(data) == 1 and data[0][0] == 'U-Boot'
    assert data[0][1]['spoiled'][2:] == (plan[-1][0] * 512, 16)
    assert [t['prefix'] for _, _, t in trials if 'prefix' in t] == list(range(len(plan)))
    for sector, _ in plan:
        missed = sorted((t['spoiled'][3], t['tf1'], t['order']) for _, path, t in trials
                        if path == 'fast' and 'spoiled' in t and t['spoiled'][2] == 512 * sector
                        and t['tf1'] <= 1 and t['spoiled'][3] <= 6)
        assert missed == sorted([(1, 0, ''), (6, 0, 'before')] +
                                [(n, 1, order) for n in (1, 6) for order in ('before', 'between', 'after')])
    limits = {(t['spoiled'][2], t['order']) for _, path, t in trials
              if path == 'fast' and t['tf1'] == 3 and 'spoiled' in t and t['spoiled'][3] == 6}
    assert limits == {(sector * 512, when) for sector, _ in (plan[0], plan[-1])
                      for when in ('before', 'between', 'after')}
    assert {t['tf1'] for _, path, t in trials if path == 'fast' and 'spoiled' not in t} == {0, 1, 2, 3}
    assert all(t['again'] and t['restarts'] == 1 for _, path, t in trials if path == 'U-Boot')
print('ok - every late piece alone, before, during and after a negative sample')

# The optional plugin writes one counter per instruction, across cores.
symbols = """1000 08 t mmc_rescan
1008 04 t something_else
1010 04 T sunxi_mmc_request
1020 04 t bird_late_background.isra.0
1030 08 d bird_card_read
1040 08 t bird_card_read"""
functions = tuple(card.areas(symbols))
assert len(functions) == 4
with TemporaryDirectory() as folder:
    counts = Path(folder) / 'counts'
    for passing in (False, True, False):
        card.prepare_count(counts, functions)
        words = list(v for v, in struct.iter_unpack('=Q', counts.read_bytes()))
        assert words == [4, 0x1000, 0x1008, 0x1010, 0x1014, 0x1020, 0x1024, 0x1040, 0x1048] + [0] * 6
        if passing:
            with counts.open('r+b') as output:
                output.seek(9 * 8)
                output.write(struct.pack('=6Q', 3, 2, 14, 1, 79, 17))
            with redirect_stdout(StringIO()) as lines:
                card.report_count(counts, functions)
            assert 'guard mmc_rescan 2 3 5' in lines.getvalue()
            assert 'other bird_card_read 2 79 96' in lines.getvalue()
        else:
            try:
                card.report_count(counts, functions)
                raise AssertionError('no hits')
            except ValueError:
                pass
print('ok - count every instruction of the requested functions and start each guest at zero')
