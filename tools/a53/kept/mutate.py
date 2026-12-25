#!/usr/bin/env python3
"""Does the prover notice wrong kept code? Damage proven pieces on purpose and ask it again.

    mutate.py OUT.kept OUT.json COUNT [--seed N] [--save DIR]

Every changed piece is written as a complete, well-formed kept file (the sum over the code is
made to fit), as a faulty tool would write it: damage on the card is another matter, the sum
catches that. The prover has to refuse a changed piece unless the change makes no difference.
With --save the changed pieces it still accepts are kept as files, so that the real core can
run them and show that they indeed behave the same (README.md, "Wrong on purpose").
"""
import argparse
import collections
import copy
import json
import os
import random
import struct

import a64
import prove
import region

NOP = 0xd503201f


def words_of(code):
    return list(struct.unpack(f'<{len(code) // 4}I', code))


def mutate(rng, kept, hint):
    """One change to one piece. Returns (what was done, kept piece, hints), or None when the change is no change."""
    k = copy.deepcopy(kept)
    h = copy.deepcopy(hint)
    w = words_of(k['code'])
    kind = rng.choice(['bit', 'bit', 'bit', 'bit', 'swap', 'swap', 'nop', 'nop', 'copy', 'reloc', 'home', 'border', 'entry', 'field'])
    if kind == 'bit':
        at = rng.randrange(len(w))
        bit = rng.randrange(32)
        w[at] ^= 1 << bit
        what = f'bit {bit} of the instruction at {at * 4:#x}'
    elif kind == 'field':
        # another register in an instruction
        at = rng.randrange(len(w))
        pos = rng.choice([0, 5, 16])
        new = rng.randrange(32)
        if (w[at] >> pos & 31) == new:
            return None
        w[at] = (w[at] & ~(31 << pos)) | new << pos
        what = f'register field at bit {pos} of the instruction at {at * 4:#x}'
    elif kind == 'swap':
        at = rng.randrange(len(w) - 1)
        if w[at] == w[at + 1]:
            return None
        w[at], w[at + 1] = w[at + 1], w[at]
        what = f'instructions at {at * 4:#x} and {at * 4 + 4:#x} swapped'
    elif kind == 'nop':
        at = rng.randrange(len(w))
        if w[at] == NOP:
            return None
        w[at] = NOP
        what = f'instruction at {at * 4:#x} left out'
    elif kind == 'copy':
        at, frm = rng.randrange(len(w)), rng.randrange(len(w))
        if w[at] == w[frm]:
            return None
        w[at] = w[frm]
        what = f'instruction at {at * 4:#x} replaced by the one at {frm * 4:#x}'
    elif kind == 'reloc':
        if not k['relocs']:
            return None
        n = rng.randrange(len(k['relocs']))
        off, kd, arg = k['relocs'][n]
        choice = rng.choice(['arg', 'drop'])
        if choice == 'arg':
            k['relocs'][n] = (off, kd, {0: 12, 12: 0}.get(arg, 0))
        else:
            del k['relocs'][n]
        what = f'the jump out at {off:#x}: {choice}'
    elif kind == 'home':
        if not h['homes']:
            return None
        n = rng.randrange(len(h['homes']))
        choice = rng.choice(['written', 'reg', 'offset'])
        if choice == 'written':
            h['homes'][n]['written'] = not h['homes'][n]['written']
        elif choice == 'reg':
            h['homes'][n]['reg'] = (h['homes'][n]['reg'] + rng.randrange(1, 31)) % 32
        else:
            h['homes'][n]['offset'] += rng.choice([-4, 4])
        what = f'home {n}: {choice} said wrong'
    elif kind == 'border':
        if len(k['borders']) < 2:
            return None
        a, b = rng.sample(range(len(k['borders'])), 2)
        (s1, k1), (s2, k2) = k['borders'][a], k['borders'][b]
        k['borders'][a], k['borders'][b] = (s1, k2), (s2, k1)
        for m in h['members']:
            if m['seg'] == s1:
                m['kill'] = k2
            elif m['seg'] == s2:
                m['kill'] = k1
        what = 'two ways out for taking the piece out exchanged'
    else:
        if len(k['members']) < 2:
            return None
        a, b = rng.sample(range(len(k['members'])), 2)
        k['members'][a]['entry'], k['members'][b]['entry'] = k['members'][b]['entry'], k['members'][a]['entry']
        h['members'][a]['entry'], h['members'][b]['entry'] = h['members'][b]['entry'], h['members'][a]['entry']
        what = 'two ways in exchanged'
    k['code'] = struct.pack(f'<{len(w)}I', *w)
    h['code'] = k['code'].hex()
    return what, k, h


def as_region_piece(k, h):
    """The piece in the shape region.write_kept takes."""
    out = dict(h)
    out['code'] = k['code'].hex()
    out['relocs'] = list(k['relocs'])
    out['borders'] = list(k['borders'])
    out['members'] = [dict(hm, guest_len=km['guest_len'], guest_hash=km['guest_hash'], body_len=km['body_len'], body_hash=km['body_hash'], entry=km['entry'])
                      for hm, km in zip(h['members'], k['members'])]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('kept')
    ap.add_argument('hints')
    ap.add_argument('count', type=int)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--save')
    ap.add_argument('--save-refused', type=int, default=0, help='with --save: also keep this many refused pieces, to see what they do in the core')
    args = ap.parse_args()
    kept = prove.read_kept(args.kept)
    hints = json.load(open(args.hints))['pieces']
    rng = random.Random(args.seed)
    tally = collections.Counter()
    why = collections.Counter()
    accepted = []
    refused = []
    crashes = []
    made = 0
    while made < args.count:
        n = rng.randrange(len(kept))
        m = mutate(rng, kept[n], hints[n])
        if m is None:
            continue
        what, k, h = m
        made += 1
        try:
            prove.Piece(k, h, collections.Counter(), timeout=5000).prove()
            tally['accepted'] += 1
            accepted.append((n, what, k, h))
        except prove.Refused as e:
            tally['refused'] += 1
            why[str(e).split(':')[-1].strip()[:60]] += 1
            refused.append((n, what, k, h))
        except Exception as e:      # the prover must not fall over; count it and show it
            tally['refused'] += 1
            tally['prover fell over'] += 1
            crashes.append((what, repr(e)[:200]))
    print(f'{made} changed pieces: {tally["refused"]} refused, {tally["accepted"]} accepted')
    for text, c in why.most_common(12):
        print(f'  {c:5} refused: {text}')
    for what, e in crashes[:10]:
        print(f'  PROVER FELL OVER on {what}: {e}')
    if args.save:
        os.makedirs(args.save, exist_ok=True)
        index = []
        for i, (n, what, k, h) in enumerate(accepted):
            pieces = [as_region_piece(k, h) if j == n else as_region_piece(kept[j], hints[j]) for j in range(len(kept))]
            region.write_kept(os.path.join(args.save, f'accepted-{i}.kept'), pieces)
            index.append(dict(file=f'accepted-{i}.kept', piece=n, change=what))
        for i, (n, what, k, h) in enumerate(refused[:args.save_refused]):
            pieces = [as_region_piece(k, h) if j == n else as_region_piece(kept[j], hints[j]) for j in range(len(kept))]
            region.write_kept(os.path.join(args.save, f'refused-{i}.kept'), pieces)
            index.append(dict(file=f'refused-{i}.kept', piece=n, change=what))
        json.dump(index, open(os.path.join(args.save, 'index.json'), 'w'), indent=1)
    else:
        for n, what, k, h in accepted[:40]:
            print(f'  accepted in piece {n}: {what}')


if __name__ == '__main__':
    main()
