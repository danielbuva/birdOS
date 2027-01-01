/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

struct tlb {
    uint32_t entries[32];
    uint32_t LUT_r[0x100000], LUT_w[0x100000];
};
struct cached_interp {
    char invalid_code[0x100000];
    void *blocks[0x100000];
};
struct machine {
    struct {
        struct { struct tlb tlb; } cp0;
        struct cached_interp cached_interp;
    } r4300;
};
static struct machine g_dev, other;
#include "tables.inc"

static void start(struct machine *m, bool dirty)
{
    struct tlb *t = &m->r4300.cp0.tlb;
    struct cached_interp *c = &m->r4300.cached_interp;
    if (dirty) {
        memset(t, 0xa5, sizeof(*t));
        for (size_t i = 0; i < 0x100000; i++)
            c->blocks[i] = t;
    }
    memset(c->invalid_code, 0, sizeof(c->invalid_code));
    poweron_tlb(t);
    init_blocks(c);
    for (size_t i = 0; i < 32; ++i)
        assert(t->entries[i] == 0);
    for (size_t i = 0; i < 0x100000; i++) {
        assert(!t->LUT_r[i] && !t->LUT_w[i]);
        assert(!c->blocks[i]);
        assert(c->invalid_code[i] == 1);
    }
}

int main(void)
{
    start(&other, true);
    start(&g_dev, false);
    start(&g_dev, true);
    start(&other, true);
    start(&g_dev, true);
    puts("first use, other machine and dirty resets passed");
    return 0;
}
