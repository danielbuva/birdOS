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
        } else if (!strcmp(word, "alarm")) {
            int sockets[2], old = play.socket;
            sound_end();
            if (!sound_hold())
                puts("chip unavailable");
            else if (!socketpair(AF_UNIX, SOCK_DGRAM | SOCK_NONBLOCK, 0, sockets)) {
                play.socket = sockets[0];
                if (send(sockets[1], "BIRD_SOUND_AWAY", 15, 0) == 15 && !menu_input(-1) &&
                    sound.lock < 0 && sound.away)
                    puts("alarm in menu");
                close(sockets[0]);
                close(sockets[1]);
                play.socket = old;
            }
        } else if (!strcmp(word, "save"))
            slot_save(play_settings.ints.state_slot);
        else if (!strcmp(word, "load"))
            slot_load();
        else if (!strcmp(word, "slot"))
            play_settings.ints.state_slot = a;
        else if (!strcmp(word, "unload"))
            slot_undo_load();
        else if (!strcmp(word, "unsave"))
            slot_undo_save();
        else if (!strcmp(word, "last"))         /* LAST POSITION */
            left_load();
        else if (!strcmp(word, "games")) {      /* the in-game saves, newest first, or one of them */
            struct bird_game_save saves[BIRD_GAME_SAVES];
            const int n = bird_game_saves(saves);
            if (a > 0 && a <= n)
                game_save_load(saves[a - 1].place);
            else
                printf("games %d\n", n);
        }
        else if (!strcmp(word, "reset"))
            restart();
        else if (!strcmp(word, "leave"))
            leave();
        else if (!strcmp(word, "over"))         /* as after a pad has come */
            go_on_there("no");
        else if (!strcmp(word, "written"))
            battery_join();
        else if (!strcmp(word, "pause")) {
            struct battery_pause pause = { .due = BATTERY_PAUSE * 1000000000LL };
            battery_join();
            for (int i = 0; i <= a; i++) {
                battery_menu(&pause, i * 1000000000LL);
                battery_join();
            }
        } else if (!strcmp(word, "tick")) {       /* the ten seconds are over, and the writer is through */
            battery_join();
            battery.next = 0;
            battery_step();
        } else if (!strcmp(word, "battery")) {  /* and a second later nothing has changed */
            for (int i = 0; i < 2; i++) {
                battery.next = 0;
                if (battery.pictures)
                    battery.pictures = 1;
                battery_step();
                battery_join();
            }
        } else if (!strcmp(word, "cut")) {      /* the power, with the writer through */
            battery_join();
            fflush(stdout);
            _exit(9);
        } else if (!strcmp(word, "rename")) {   /* rename FROM TO */
            char from[120] = "", to[120] = "";
            sscanf(line, "%*s %119s %119s", from, to);
            if (rename(from, to))
                printf("? %s", line);
        } else if (!strcmp(word, "zoom")) {     /* as "BIRD_ZOOM next" and so on */
            char how[16] = "";
            sscanf(line, "%*s %15s", how);
            bird_zoom_word(&screen.zoom, how);
        } else if (!strcmp(word, "plug")) {     /* something came half a second ago */
            play.look_at = 1;
        } else if (!strcmp(word, "shot")) {     /* the last picture as the panel gets it, in turn */
            static struct picture at[2];
            static unsigned turn;
            struct picture *p = at + turn++ % 2;
            char name[200] = "";
            sscanf(line, "%*s %199s", name);
            screen.width = 720;
            screen.height = 480;
            screen.pitch = 720 * 4;
            p->bytes = 720 * 480 * 4;
            if (!p->map)
                p->map = memset(malloc(p->bytes), 0x55, p->bytes);
            draw(p, play_frame.frame, play_frame.width, play_frame.height, play_frame.pitch, play_frame.format);
            FILE *to = fopen(name, "wb");
            fwrite(p->map, 1, p->bytes, to);
            fclose(to);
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
