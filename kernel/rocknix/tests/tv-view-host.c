/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Actual channel view and row labels over an original in-memory list. */
#define main tv_program_main
#include "../../../apps/tv/app.c"
#undef main
#include <assert.h>

enum { COUNT = 4096, STRIDE = 40 };
static struct tv_channel channels[COUNT];
static struct tv_group groups[5];
static char names[COUNT * STRIDE];

static void check(int group, const char *word, bool amber)
{
    struct kit_list rows = {0};
    assert(select_rows(&rows, group, word));
    uint32_t *view = rows.data;
    /* A full view already has the requested order. A filter owns its
     * own indices, valid through playback and freed on Back. */
    assert((view == NULL) == (group < 0 && !word));
    int row = 0;
    for (int i = 0; i < list.channels; ++i) {
        if ((group >= 0 && i % 5 != group) || (amber && i % 3 != 0))
            continue;
        assert(row < rows.count && (view ? view[row] : (uint32_t)row) == (uint32_t)i);
        assert(!strcmp(channel_label(view, row), names + i * STRIDE));
        ++row;
    }
    assert(row == rows.count);
    free(view);
}

int main(void)
{
    for (int i = 0; i < COUNT; ++i) {
        int n = snprintf(names + i * STRIDE, STRIDE, "Original %s %04d",
                         i % 3 == 0 ? "Amber" : "Cedar", i);
        assert(n > 0 && n < STRIDE);
        channels[i].name = (struct tv_text){ .at = i * STRIDE, .n = n };
        channels[i].group = i % 5;
        groups[i % 5].channels++;
    }
    list.group = groups;
    list.text = names;
    list.size = sizeof(names);
    list.channel = channels;
    list.channels = 7;
    check(-1, NULL, false);
    list.channels = COUNT;
    check(-1, NULL, false);
    for (int repeat = 0; repeat < 4; ++repeat) {
        for (int group = 0; group < 5; ++group) {
            check(group, NULL, false);
            check(group, "amBER", true);
        }
        check(-1, "amBER", true);
        check(-1, "oRiGiNaL", false);
        check(-1, NULL, false);
    }
    puts("TV view: 54 ordinary selections with exact index order and channel labels");
    return 0;
}
