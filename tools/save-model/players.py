#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Can a save reach the wrong person (docs/PLAYERS.md)?

Every order of playing, leaving, writing, a full card, changing the player step
by step, a supervisor that dies and power cuts, for two people and one game. A
save in RAM is known by its path alone, as in bird-scope: that is why a change
waits for it. The controls leave out one rule each, and each must be found.
Runs inside kernel/rocknix/tests/test-players.py."""
from collections import namedtuple

MOVES = 3       # saves made in one walk
# card: newest progress of each person there. claim: (whose, progress) only in RAM.
# seen: whose folder the usual path shows; choice: what the card says. ready: "enter"
# went through. step: how far a change to `to` is. game: (whose, progress) running.
S = namedtuple("S", "card claim seen choice ready step to game made")
RULES = ("wait", "refuse", "again")


def steps(s, rules):
    """(what happens, the next state, what broke or None)"""
    a = s._replace
    if s.game:
        who, ver = s.game
        if s.made < MOVES:
            yield "play", a(game=(who, s.made + 1), made=s.made + 1), None
        yield "leave", a(game=None, claim=(who, ver)), None
    elif not s.step and s.claim is None and s.ready:
        yield "start", a(game=(s.seen, s.card[s.seen])), None if s.seen == s.choice else "played as someone else"
    elif not s.step and s.ready:
        whose, ver = s.claim
        yield "start from RAM", a(game=(s.seen, ver)), None if whose == s.seen else "went on with another's save"
    if not s.ready and not s.game and "refuse" not in rules and not s.step:
        yield "start, not in place", a(game=(s.seen, s.card[s.seen])), \
            None if s.seen == s.choice else "played as someone else"
    if s.claim:
        whose, ver = s.claim
        card = tuple(max(v, ver) if i == s.seen else v for i, v in enumerate(s.card))
        yield "write", a(card=card, claim=None), None if whose == s.seen else "saved into another's folder"
    # Settings > Profiles: the choice is written last, so a cut in between keeps the old one.
    if not s.step and not s.game and (s.claim is None or "wait" not in rules):
        yield "change", a(step=1, to=1 - s.choice), None
    if s.step == 1:
        yield "uncovered", a(seen=0, ready=False, step=2), None
    if s.step == 2:
        yield "mounted", a(seen=s.to, step=3), None
        yield "mount failed", a(seen=0, step=4), None
    if s.step == 3:
        yield "chosen", a(choice=s.to, ready=True, step=0, to=0), None
        yield "card full", a(step=4), None
    if s.step == 4:     # back to what the card says, or nobody
        yield "back", a(seen=s.choice, ready=True, step=0, to=0), None
        yield "nobody", a(seen=0, ready=False, step=0, to=0), None
    if not s.ready and not s.step and not s.game:
        yield "enter", a(seen=s.choice, ready=True), None
    # The supervisor dies: the mounts stay, and it enters again or does not.
    if not s.game:
        yield "supervisor again", a(step=0, to=0, ready="again" not in rules), None
    yield "power cut", a(claim=None, game=None, seen=0, ready=False, step=0, to=0), None


def walk(rules):
    """None, or the shortest way to what broke."""
    first = S((0, 0), None, 0, 0, True, 0, 0, None, 0)
    seen, now = {first: None}, [first]
    while now:
        later = []
        for state in now:
            for name, to, broke in steps(state, rules):
                if broke:
                    way = [name, broke]
                    while seen[state]:
                        state, name = seen[state]
                        way.insert(0, name)
                    return way, len(seen)
                if to not in seen:
                    seen[to] = (state, name)
                    later.append(to)
        now = later
    return None, len(seen)


def main():
    way, states = walk(RULES)
    assert way is None, way
    print(f"ok - no order gives a save to the wrong person ({states} states)")
    for rule in RULES:
        way, _ = walk([r for r in RULES if r != rule])
        assert way, f"without {rule!r} nothing breaks"
        print(f"ok - without {rule!r}: {', '.join(way)}")


if __name__ == "__main__":
    main()
