/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual kit with an original in-memory canvas, never a panel. */
#include "../../../apps/kit/bird-kit.c"

void quail_fixture_background(bool lazy)
{
    exposed = !lazy;
    memset(plain, 0, sizeof(plain));
    for (int x = 0; x < KIT_W; x++) background[x] = KIT_BACK;
    kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
    /* Give transparency something other than the uniform background to keep. */
    kit_fill(2, 12, 100, 6, 0x352a74);
    kit_fill(KIT_W / 2 - 70, KIT_H / 2 - 22, 140, 44, 0x7a3240);
    kit_fill(KIT_W - 100, KIT_H - 20, 98, 7, 0x235867);
    int x, y, w, h;
    (void)kit_damage(&x, &y, &w, &h);
}

void quail_fixture_spans(short *from, short *to, bool *rows, bool *changed)
{
    memcpy(from, dirty_from, sizeof(dirty_from));
    memcpy(to, dirty_to, sizeof(dirty_to));
    memcpy(rows, plain, sizeof(plain));
    *changed = full_damage || dirty_bottom;
}
