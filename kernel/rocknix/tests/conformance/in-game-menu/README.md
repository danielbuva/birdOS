# BB2 conformance: in-game menu and game switcher

The press scripts and visible outcomes in `cases.json` come from
[the in-game menu](../../../../../docs/GAME_MENU.md) and
[game switching](../../../../../docs/GAME_SWITCH.md), rather than source
line numbers, private functions, instruction counts or golden binary
layouts. The game's name and earlier card names are fictional.
They do not point to ROMs, saves or states.

Run:

```sh
python3 -B kernel/rocknix/tests/test-conformance-in-game-menu.py
```

**Host, 2027-01-02:** the eight ordinary outside-menu cases ran through
the complete current standalone `apps/game-menu/game-menu.c` program,
built as its own executable with its real app libraries. It was
started as a child and supplied a synthetic framebuffer, input FIFO and
documented host socket protocol; every assertion reads the rendered
picture, host answer or synthetic outward request. The adapter at
`adapter.py` owns those current process-boundary details, and the
test holds no assumption about a private menu implementation.
All eight passed in the cloud from the current merged tree. Cases:
A/B/later Menu close without an action; All Settings is visibly
selected, requested and selected again on an acknowledged host return;
an ordinary second tap with fictional previous games shows the
switcher, changes the selected card visibly and then allows B or
the current-game card to return without launching anything; the
second tap without earlier games closes as before.

The synthetic scope responds only to a list or an ordinary warm hint.
It never starts a game. No power, save, teardown, actual device,
runtime owner, live service or real user data was used. The checker
refuses to run where installation directories or a real display node
are present. The protocol-specific adapter does not assert exact
screen coordinates, font, theme, timing performance or executable
layout.

The four remaining scripts are **held integrated behavior, not passed**:
a real switch after choosing another game, the Menu+Select chord,
eligibility under a kids' lock (the scope supplies the eligible list),
and an actual emulator settings round trip. They require the approved
external owner/game environment; merely substituting the host
response would not verify those responsibilities. The scripted
All Settings return is the menu's half, not that full round trip.
