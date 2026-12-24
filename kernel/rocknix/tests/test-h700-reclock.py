#!/usr/bin/env python3
"""h700-reclock.patch: 60 and 120 Hz from one PLL rate, and only that pair.

The divider choice and the check that allows the switch are built from the
patch text. The clock model in panel-timing.py says which parent each lower
bound leads to.
"""
from pathlib import Path
import os
import runpy
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
patch = (ROOT/"tools/system/h700-reclock.patch").read_text()
kernel = (ROOT/"tools/system/kernel.sh").read_text()
# Only the 120 Hz trial gets it, so the default kernel keeps its clocks.
assert '[ "$panel_rates" != 2 ] || recipe_patch "$recipe/h700-reclock.patch" -p1 --fuzz=0' in kernel
assert kernel.count('recipe_patch "$recipe/h700-reclock.patch"') == 1
assert "\npanel_rates=0\n" in kernel
# Doubled records are the trial's alone, and the revised panel gets none at all.
records = kernel.split('if [ "$panel_rates" != 0 ]; then', 1)[1].split("\nfi", 1)[0]
assert records.index('[ "$panel_rates" = 2 ] || continue') < records.index("--index 1 --times 2")
assert "v2" not in records and "$revised" not in records

added = [l[1:] for l in patch.splitlines() if l.startswith("+") and not l.startswith("+++")]
def function(first):
    start = added.index(first)
    return "\n".join(added[start:start + added[start:].index("}") + 1])
# A divider can only be changed by a task, so only a clock change waits there.
assert any("if (was->clock != crtc->state->adjusted_mode.clock) {" in l for l in added)
assert any("sun4i_tcon0_reclock(scrtc->tcon," in l for l in added)
code = "\n".join((
    next(l for l in added if l.startswith("#define BIRD_DCLK_PARENT_KHZ")),
    function("static unsigned int sun4i_tcon0_shared_div(int khz)"),
    function("bool sun4i_tcon0_can_reclock(struct sun4i_tcon *tcon,")))

HARNESS = r"""
#include <stdbool.h>
#include <stdio.h>
struct clk { unsigned long rate; struct clk *parent; };
struct sun4i_tcon { struct clk *dclk; };
struct drm_display_mode { int clock; };
static struct clk *clk_get_parent(struct clk *c) { return c->parent; }
static unsigned long clk_get_rate(struct clk *c) { return c->rate; }
CODE
#define CHECK(c) do { if (!(c)) { fprintf(stderr, "line %d: %s\n", __LINE__, #c); return 1; } } while (0)
int main(void)
{
    struct clk pll = { 156000000, 0 }, dot = { 26000000, &pll };
    struct sun4i_tcon tcon = { &dot };
    struct drm_display_mode slow = { 26000 }, fast = { 52000 }, other = { 26200 };
    CHECK(sun4i_tcon0_shared_div(26000) == 6 && sun4i_tcon0_shared_div(52000) == 3);
    CHECK(!sun4i_tcon0_shared_div(26200) && !sun4i_tcon0_shared_div(0) && !sun4i_tcon0_shared_div(27000));
    CHECK(sun4i_tcon0_can_reclock(&tcon, &slow, &fast) && sun4i_tcon0_can_reclock(&tcon, &fast, &slow));
    CHECK(!sun4i_tcon0_can_reclock(&tcon, &slow, &other) && !sun4i_tcon0_can_reclock(&tcon, &other, &fast));
    pll.rate = 78000000;    /* lit by someone else at another parent rate */
    CHECK(!sun4i_tcon0_can_reclock(&tcon, &slow, &fast));
    puts("ok");
    return 0;
}
"""
model = runpy.run_path(str(ROOT/"tools/system/panel-timing.py"))["dot_clock"]
for hz, bound in ((26_000_000, 6), (52_000_000, 3)):
    rate, _, parent, divider = model(hz, bound)
    assert (rate, parent, divider) == (hz, 156_000_000, bound)

cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang")
if not cc:
    print("SKIP: no C compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory() as tmp:
    source, program = Path(tmp)/"reclock.c", Path(tmp)/"reclock"
    source.write_text(HARNESS.replace("CODE", code))
    subprocess.run([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", str(source), "-o", str(program)], check=True)
    assert subprocess.check_output([str(program)], text=True) == "ok\n"
print("h700-reclock: one parent for 26 and 52 MHz ok")
