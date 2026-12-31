/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual kit, initialized in memory instead of opening a real panel. */
#include "../../../apps/kit/bird-kit.c"

void fixture_kit_lazy(void)
{
    /* The canvas initialization from kit_open, without opening devices. */
    exposed = false;
    for (int x = 0; x < KIT_W; x++)
        background[x] = KIT_BACK;
    kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
}
