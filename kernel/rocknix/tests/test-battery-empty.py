#!/usr/bin/env python3
"""When bird-powerstate is to call the battery empty (launcher/bird-battery-empty.h)."""
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CASES = r"""
#include <assert.h>
#include <stdio.h>
#include "bird-battery-empty.h"

static struct battery_empty e;
static long long t;
/* A reading 40 s after the last, on battery, no cable. */
static enum empty_say look(int percent, int mv) { return empty_look(&e, 1, 0, percent, mv, t += 40); }
static void fresh(void) { e = (struct battery_empty){0}; }

int main(void) {
    assert(EMPTY_PERCENT == 5 && EMPTY_WARN_PERCENT == 10);
    /* Run down: one warning, one switch-off, each said once. */
    assert(look(50, 3900) == EMPTY_NOTHING && !empty_soon(&e));
    assert(look(10, 3600) == EMPTY_NOTHING && empty_soon(&e));
    assert(look(10, 3600) == EMPTY_WARN && !empty_soon(&e));
    assert(look(9, 3600) == EMPTY_NOTHING);
    assert(look(5, 3500) == EMPTY_NOTHING && empty_soon(&e));
    assert(look(5, 3500) == EMPTY_NOTHING);
    assert(look(4, 3500) == EMPTY_NOW && !empty_soon(&e));
    for (int i = 0; i < 7; i++) assert(look(3, 3400) == EMPTY_NOTHING);
    /* Still on 5 minutes later: said again, on one reading. */
    assert(look(3, 3400) == EMPTY_NOW && look(3, 3400) == EMPTY_NOTHING);

    /* One wrong reading, or one dip, does nothing and starts the count again. */
    fresh();
    assert(look(50, 3900) == 0 && look(0, 3500) == 0 && look(50, 3900) == 0);
    assert(look(4, 3500) == 0 && look(4, 3500) == EMPTY_WARN && look(50, 3900) == 0);
    assert(look(4, 3500) == 0 && look(4, 3500) == 0);
    assert(look(4, 3500) == EMPTY_NOW);

    /* A gauge at 0 on a full cell is not believed; a low voltage is, up to 100%. */
    fresh();
    for (int i = 0; i < 6; i++) assert(look(0, 3900) != EMPTY_NOW);
    fresh();
    assert(look(19, 3300) == 0 && look(19, 3290) == EMPTY_WARN && look(19, 3290) == EMPTY_NOW);

    /* Events come in bursts: readings closer than EMPTY_APART count once. */
    fresh();
    for (int i = 0; i < 19; i++) assert(empty_look(&e, 1, 0, 3, 3400, 1000 + i) == EMPTY_NOTHING);
    assert(empty_look(&e, 1, 0, 3, 3400, 1020) == EMPTY_WARN);
    assert(empty_look(&e, 1, 0, 3, 3400, 1040) == EMPTY_NOW);

    /* Charging forgets everything, so the next time on battery says it again. */
    assert(empty_look(&e, 0, 1, 60, 4000, t += 40) == EMPTY_NOTHING && !e.sent && !e.warned);
    assert(look(3, 3400) == 0 && look(3, 3400) == EMPTY_WARN && look(3, 3400) == EMPTY_NOW);

    /* After the first call, one reading is enough: every cable eats into what is left. */
    assert(empty_look(&e, 0, 1, 3, 3400, t += 40) == EMPTY_NOTHING);
    assert(look(3, 3400) == EMPTY_NOW);
    /* bird-standby was cancelled and powerstate never saw the cable. */
    empty_cancelled(&e);
    assert(look(3, 3400) == EMPTY_NOW);
    /* Charged up again, three are needed again. */
    assert(empty_look(&e, 0, 1, 60, 4000, t += 40) == 0 && !e.again);

    /* Unread values never switch off, and break a run of readings. */
    fresh();
    assert(look(3, 3400) == 0 && look(3, 3400) == EMPTY_WARN && look(-1, 3400) == 0 && look(3, -1) == 0);
    assert(empty_look(&e, -1, 0, 3, 3400, t += 40) == 0);
    assert(look(3, 3400) == 0 && look(3, 3400) == 0 && look(3, 3400) == EMPTY_NOW);

    /* A cable that does not keep up: the status still says Discharging. */
    fresh();
    for (int i = 0; i < 6; i++) assert(empty_look(&e, 1, 1, 3, 3400, t += 40) != EMPTY_NOW);
    assert(empty_look(&e, 1, 1, 3, 3300, t += 40) == 0);
    assert(empty_look(&e, 1, 1, 3, 3300, t += 40) == 0);
    assert(empty_look(&e, 1, -1, 3, 3300, t += 40) == EMPTY_NOW);
    puts("PASS empty battery decision");
    return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp) / "cases.c"
    source.write_text(CASES)
    subprocess.run(["cc", "-O2", "-Wall", "-Wextra", "-Werror", f"-I{ROOT / 'launcher'}", source, "-o", f"{tmp}/cases"],
                   check=True)
    subprocess.run([f"{tmp}/cases"], check=True)
