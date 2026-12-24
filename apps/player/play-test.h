// SPDX-License-Identifier: GPL-3.0-or-later
/* Only in test builds (-DPLAY_TEST): no display, no pad, no sound. The lines of the
 * file PLAY_SCRIPT are what a person does (test-app-player.py). */
static void print_sum(const char *what, const void *data, size_t size)
{
    printf("%s %zu %08lx\n", what, size, data ? crc32_z(0, data, size) : 0);
}

static void test_play(void)
{
    char line[256];
    FILE *script = fopen(getenv("PLAY_SCRIPT"), "r");
    unsigned long long pictures = 0;
    while (script && !ended && !play.leave && fgets(line, sizeof(line), script)) {
        int a = 0, b = 0;
        char word[32] = "";
        sscanf(line, "%31s %i %i", word, &a, &b);
        if (!strcmp(word, "run")) {             /* run TURNS [BUTTONS] */
            pad.buttons = (unsigned)b;
            for (int i = 0; i < a && !ended; i++) {
                loop();
                pictures += play.drew;
            }
            pad.buttons = 0;
        } else if (!strcmp(word, "save"))
            slot_save(play_settings.ints.state_slot);
        else if (!strcmp(word, "load"))
            slot_load(play_settings.ints.state_slot);
        else if (!strcmp(word, "slot"))
            play_settings.ints.state_slot = a;
        else if (!strcmp(word, "unload"))
            slot_undo_load();
        else if (!strcmp(word, "unsave"))
            slot_undo_save();
        else if (!strcmp(word, "reset"))
            restart();
        else if (!strcmp(word, "leave"))
            leave();
        else if (!strcmp(word, "battery")) {    /* now, not in ten seconds */
            battery.next = 0;
            battery_step();
            battery_join();
        } else if (!strcmp(word, "sum")) {
            size_t size;
            void *state = state_take(&size);
            slot_finish(true);
            print_sum("ram", core.get_memory_data(RETRO_MEMORY_SAVE_RAM), core.get_memory_size(RETRO_MEMORY_SAVE_RAM));
            print_sum("state", state, state ? size : 0);
            print_sum("picture", play_frame.frame, play_frame.frame ? play_frame.pitch * play_frame.height : 0);
            free(state);
        } else
            printf("? %s", line);
    }
    printf("pictures %llu of %u, resume %d, slot %d\n", pictures, play.turns, bird_resume, play_settings.ints.state_slot);
    fflush(stdout);
    if (script)
        fclose(script);
}
