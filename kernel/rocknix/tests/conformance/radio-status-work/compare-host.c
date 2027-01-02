/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Ordinary fictional Radio home/list frames: no player, network, or service. */
#define main radio_program_main
#include RADIO_SOURCE
#undef main
#include <assert.h>
#include <stdarg.h>

static unsigned formats;
static bool measuring;
int __wrap_snprintf(char *dst, size_t size, const char *fmt, ...)
{
    va_list args;
    va_start(args, fmt);
    int result = vsnprintf(dst, size, fmt, args);
    va_end(args);
    if (measuring) formats++;
    return result;
}
static struct kit_event wait_one(int limit, void *data)
{
    (void)limit; (void)data;
    return (struct kit_event){KIT_QUIT, 0};
}
static void frame(FILE *out)
{
    measuring = false;
    printf("%u\n", formats);
    formats = 0;
    assert(fwrite(kit_canvas(), 4, (size_t)KIT_W * KIT_H, out) == (size_t)KIT_W * KIT_H);
}
int main(int argc, char **argv)
{
    assert(argc == 2);
    FILE *out = fopen(argv[1], "wb");
    assert(out);
    kit_open_inside(wait_one, NULL);
    strcpy(current.name, "Original Station");
    count = 24;
    for (int i = 0; i < count; ++i)
        snprintf(choices[i].name, sizeof(choices[i].name), "Original genre %02d", i+1);
    for (int case_id = 0; case_id < 10; ++case_id) {
        struct kit_list rows = {.label = home_label, .value = home_value};
        player.state = RADIO_STOPPED;
        net = case_id < 7 ? (enum net)case_id : NET_UP;
        player_failed = case_id == 7;
        note = case_id == 8 ? "Pick a station" : NULL;
        if (case_id == 9) player.state = RADIO_PAUSED;
        measuring = true;
        home_picture(&rows);
        frame(out);
        assert(kit_list_event(&rows, (struct kit_event){KIT_PRESS, KIT_DOWN}));
        measuring = true;
        home_picture(&rows);
        frame(out);
        assert(rows.selected == 1);
        rows = (struct kit_list){.label = choice_label};
        measuring = true;
        choice_picture("GENRE", &rows);
        frame(out);
        assert(kit_list_event(&rows, (struct kit_event){KIT_PRESS, KIT_DOWN}));
        measuring = true;
        choice_picture("GENRE", &rows);
        frame(out);
        assert(rows.selected == 1);
    }
    assert(!strcmp(current.name, "Original Station"));
    assert(!fclose(out));
    return 0;
}
