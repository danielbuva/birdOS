/* The production launcher's complete key path and settings row. Only the two
 * choice files in the test directory pass through to the host filesystem. */
#include <assert.h>

static unsigned choice_reads;
static long mode_io(long, long, long, long, long);
#define BIRD_DPAD_FIXTURE
#define main fixture_main
#include "launcher-runtime-host.c"
#undef main

static long mode_io(long nr, long fd, long a, long b, long c)
{
    static FILE *file;
    if (nr == 56) {
        const char *path = (const char *)a;
        if (!strcmp(path, BIRD_DPAD_MODE)) choice_reads++;
        if (!strcmp(path, BIRD_DPAD_DIR "/lock")) return -2;
        if (!strcmp(path, BIRD_DPAD_DIR)) return 701;
        if (!strcmp(path, BIRD_DPAD_MODE) || !strcmp(path, BIRD_DPAD_MODE ".new")) {
            assert(!file);
            file = fopen(path, b & O_CREAT ? "wb" : "rb");
            return file ? 700 : -2;
        }
    } else if (nr == 38 && !strcmp((const char *)a, BIRD_DPAD_MODE ".new")) {
        assert(!strcmp((const char *)c, BIRD_DPAD_MODE));
        return rename((const char *)a, (const char *)c);
    } else if (fd == 700) {
        if (nr == 63) return (long)fread((void *)a, 1, (size_t)b, file);
        if (nr == 64) return (long)fwrite((void *)a, 1, (size_t)b, file);
        if (nr == 82) return fflush(file);
        if (nr == 57) {
            int error = fclose(file);
            file = NULL;
            return error;
        }
    } else if (fd == 701 && (nr == 82 || nr == 57)) return 0;
    return -9999;
}

static void chord(struct navigation_batch *batch)
{
    const int code[] = {BTN_MODE, BTN_WEST, BTN_WEST, BTN_WEST, BTN_MODE};
    const int value[] = {1, 1, 2, 0, 0};
    for (int i = 0; i < 5; i++) {
        struct input_event e = {.type = EV_KEY, .value = value[i],
            .code = (u16)layout_code(button_layout, code[i])};
        assert(handle_batched_input_event(batch, &e) == ACTION_NONE);
    }
    assert(!menu_armed && !quick_screen);
}

int main(void)
{
    struct navigation_batch batch;
    setup_navigation_test(&batch, VIEW_MENU);
    storage_ready = menu_lock = 0;
    chord(&batch);
    assert(pad_choice() == PAD_PER_GAME);
    storage_ready = 1;
    menu_lock = MENU_LOCK_KIDS;
    chord(&batch);
    assert(pad_choice() == PAD_PER_GAME);
    menu_lock = 0;
    for (unsigned layout = 0; layout < 4; layout++) {
        button_layout = layout;
        choice_reads = 0;
        chord(&batch);
        assert(choice_reads == 1 && pad_choice() == PAD_STICK);
        choice_reads = 0;
        chord(&batch);
        assert(choice_reads == 1 && pad_choice() == PAD_BUTTONS);
    }
    button_layout = 0;
    storage_ready = 0;
    (void)go_to_menu_page(MENU_NODE_MANAGE_CONTROLS_KEYS, MENU_NODE_MANAGE_CONTROLS_KEYS_DPAD);
    assert(selected_node() == MENU_NODE_MANAGE_CONTROLS_KEYS_DPAD);
    draw_screen();
    assert(!selected_action());
    assert(selected_note() == menu_word[WORD_SHORTCUT_NOTE]);
    storage_ready = 1;
    refresh_page_info();
    const char *const labels[] = {"M", "M + X", "M + R1", "M + L1", "M + R2", "M + START", "M + VOLUME"};
    assert(sizeof menu_keys == sizeof labels);
    for (unsigned i = 0; i < sizeof(labels) / sizeof(*labels); i++)
        assert(!strcmp(menu_keys[i], labels[i]));
    assert(selected_note() == menu_keys[MENU_INFO_KEYS_DPAD - MENU_INFO_KEYS]);
    assert(selected_action() == menu_word[WORD_CHANGE]);
    assert(dirty_framebuffer_matches_full(1U, "D-pad hints after storage became ready"));
    setup_test_framebuffer(1U, fake_framebuffer);
    const int expect[] = {PAD_PER_GAME, PAD_STICK, PAD_BUTTONS, PAD_PER_GAME};
    for (unsigned i = 0; i < sizeof(expect) / sizeof(*expect); i++) {
        assert(select_current() == ACTION_NONE);
        assert(pad_choice() == expect[i]);
        assert(dirty_framebuffer_matches_full(1U, "D-pad setting changed"));
        setup_test_framebuffer(1U, fake_framebuffer);
    }
    assert(!remove(BIRD_DPAD_MODE));
    puts("PASS SP launcher chord, lock, storage, layouts and per-game setting");
    return 0;
}
