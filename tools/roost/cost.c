/* SPDX-License-Identifier: GPL-2.0-or-later
 * The flock alone, for counting: cost.py calls these one by one. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long long u64;
#include "../../launcher/roost/flock-assets.generated.h"
#include "../../launcher/roost/scene.h"
#include "../../launcher/roost/flock.h"

static u32 base[720 * 480], canvas[720 * 480], screen[720 * 480] __attribute__((aligned(16)));

#define CALLED __attribute__((used, noinline, visibility("default")))

CALLED void cost_setup(u32 birds) {
    scene_build();
    scene_fill(base, 0, 480);
    for (u32 i = 0U; i < 720U * 480U; i++) canvas[i] = base[i];
    flock_prepare();
    flock_begin(birds, flock_shape[FLOCK_SHAPE_PLAY], 520, 215, 290);
    flock_draw(canvas);
}
CALLED void cost_form(void) { flock_form(flock_shape[FLOCK_SHAPE_LISTEN], 520, 215, 290, 0, 1); }
CALLED void cost_step(void) { (void)flock_step(); }
CALLED void cost_erase(void) { flock_erase(canvas, base); }
CALLED void cost_draw(void) { flock_draw(canvas); }
CALLED void cost_present(void) { flock_present(screen, canvas, 720U); }

void *memset(void *to, int c, unsigned long n) {
    u8 *p = to;
    while (n--) *p++ = (u8)c;
    return to;
}
void *memcpy(void *to, const void *from, unsigned long n) {
    u8 *p = to;
    const u8 *q = from;
    while (n--) *p++ = *q++;
    return to;
}
void _start(void) { for (;;) {} }
