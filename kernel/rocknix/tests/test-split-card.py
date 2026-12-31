#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Split boot faults must hit the right read in the right order. No kernel tree required."""
from pathlib import Path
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
    options = dict(tf1=1, blocks=3, order=order, spoiled=('timeout', card.ARCHIVE, 512, 2), plan=((1, 1024), (2, 2048)))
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
    events = events + ['TF1: CMD18 42 1024'] * 3 + ['TF1: CMD18 43 2048']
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

# Each command has to be reachable by itself and on both sides of
# detection, even when the link has a different number of code blocks.
def rows(sizes):
    front, table, archive, left, _ = layout(256, (512, 512, *sizes), 2, 0)
    fast = bytearray(64)
    struct.pack_into('<Q2I', fast, 48, left + 1024, left, 0)

    def row(name, path, word, moved, change, **options):
        return name, path, options

    return list(card.cases(row, str, front, table, fast, archive, {}))


# The prefix and both blocks end within a sector. Both shared
# boundaries cost a second read. The backup copy is never fetched.
image = bytearray(513)
struct.pack_into('<I', image, 56, 80000 + 90000)
plan = rows((40000, 40000))[0][2]['plan']
assert card.payload_sectors(image, bytes(1280 + 80000 + 90000), plan) == (2, 3, 158)

for sizes in ((10000,), (40000,), (40000, 60123, 65000)):
    trials = rows(sizes)
    plan = trials[0][2]['plan']
    assert len(trials) == len({name for name, _, _ in trials}) == 9 * len(plan) + (20 if len(plan) > 1 else 14)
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
