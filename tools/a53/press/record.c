/* SPDX-License-Identifier: GPL-3.0-or-later
 * Optional observer for bird-pace.patch. No files opened in the game loop.
 * Build as a shared object and preload only in the trial RetroArch. */
#define BIRD_PRESS_CAPTURE
static void bird_write_costs(void);
#include "../gaming-trial/probe2.c"
#include "../../system/bird-pace.h"
#include <inttypes.h>

struct cost {
    int64_t planned, wake, handed, gpu, due, flip, delay, sound;
};
static struct cost costs[32768];
static unsigned count;

void bird_pace_measure(const struct bird_pace *p, int64_t handed, int64_t gpu)
{
    unsigned i = count++;
    if (i < sizeof(costs) / sizeof(*costs))
        costs[i] = (struct cost){p->sent_read, p->sent_wake, handed, gpu, p->sent_due,
                                  p->flip, p->sent_delay, p->sent_sound};
}

/* The optional button game wrapper uses this same clock and trace. */
void bird_press_point(char kind, uint32_t arg)
{
    mark2(kind, arg);
}

/* Zero is positive evidence that a complete buffer was supplied. */
void bird_pace_pull(unsigned missing)
{
    mark2('B', missing);
}

static void bird_write_costs(void)
{
    int fd = open("/run/bird-lab/costs", O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (fd < 0)
        return;
    FILE *f = fdopen(fd, "w");
    if (!f) {
        close(fd);
        return;
    }
    fputs("planned wake handed gpu due flip delay sound\n", f);
    if (count <= sizeof(costs) / sizeof(*costs))
        for (unsigned i = 0; i < count; i++) {
            const struct cost *c = costs + i;
            fprintf(f, "%" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
                    " %" PRId64 " %" PRId64 " %" PRId64 "\n",
                    c->planned, c->wake, c->handed, c->gpu, c->due, c->flip, c->delay, c->sound);
        }
    fprintf(f, "end %u\n", count);
    fclose(f);
}
