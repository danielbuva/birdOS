/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Emulator, power mode and how it opens for one game or one system (docs/MENU.md,
 * Emulator and power), opened with Start. Part of bird-launcher.c. The launch owner
 * reads the file (tools/system/bird-choice.h); nothing else does, and the menu
 * reads it only when this page opens. */
#include "emulators.generated.h"

#define CHOICES_DIR "/storage/bird-data/Bird/state/"
#define CHOICES_PATH CHOICES_DIR "play-choices"
#define CHOICES_TEMP CHOICES_DIR "play-choices.tmp"
#define CHOICES_BYTES 32768U
/* The switch the launch owner looks at too (small_player() in bird-run.h). */
#define SMALL_PLAYER_ON "/storage/bird-data/Bird/dev/small-player"
/* Where a game starts. The row and the setting wait for a try on a handheld. */
#define TITLE_START_ON "/storage/bird-data/Bird/dev/title-start"
#define CHOICES_ROWS 4U /* emulator, power, how it opens, where it starts */
#define CHOICES_POWERS 4U

static const char *const choices_powers[CHOICES_POWERS] = {
    "-", "balanced", "performance", "saver"};

static struct {
    struct play_system offered; /* the cores this card has */
    u32 view, selection; /* where B goes back to */
    u32 item;
    const struct play_system *emulators; /* 0: only one */
    u32 core;  /* a game: 0 the system's, then the cores; a system: the cores */
    u32 power; /* into choices_powers */
    /* Our small player (apps/player) opens the light consoles at once. The row
     * is there while that player is on, and never names a program. */
    int small;
    char folder[16]; /* of its games, "" for one with a longer name */
    u32 extras, system_extras; /* 1: a person wants everything, so not that player */
    int starts;                /* a game that can go on from a state, and the row is wanted */
    u32 title, system_title, every_title; /* 1: at its title screen (tools/system/bird-kept.h) */
    int failed;
    char address[CATALOG_PATH_MAX_BYTES + 1U];
    char text[CHOICES_BYTES];
} choices;

/* A core that isn't on the card is not offered. The first is the usual one,
 * which every card has, except DraStic: a person adds that themselves. */
static __attribute__((noinline, minsize)) void choices_offer(
    const struct play_system *system) {
    choices.offered = *system;
    choices.offered.count = 0U;
    for (u32 i = 0U; i < system->count; i++) {
        u32 core = system->cores[i];
        if (i || core == PLAY_CORE_DRASTIC) {
            char path[128];
            int program = core == PLAY_CORE_DSPERATE;
            u32 length = append_text(path, 0U, core == PLAY_CORE_DRASTIC
                ? "/storage/bird-data/DraStic" : program
                ? LIVE_ROOT "/usr/bin/" : LIVE_ROOT "/usr/lib/libretro/");
            int fd;
            if (core != PLAY_CORE_DRASTIC)
                length = append_text(path, length, play_cores[core]);
            if (core != PLAY_CORE_DRASTIC && !program)
                length = append_text(path, length, "_libretro.so");
            path[length] = 0;
            fd = (int)fixed_open(path, O_RDONLY | O_CLOEXEC);
            if (fd < 0) continue;
            sys_close(fd);
        }
        choices.offered.cores[choices.offered.count++] = system->cores[i];
    }
    choices.emulators = choices.offered.count > 1U ? &choices.offered : 0;
}

static int choices_of_game(void) { return choices.item < ITEM_MEDIA; }

/* The address of a line: a game's path, or "system:" and the games' folder. */
static __attribute__((noinline, minsize)) const struct play_system *choices_name(u32 item) {
    u32 index = item & ITEM_INDEX, length = 0U, size = 0U;
    const char *path, *folder, *light = PLAY_SMALL;
    path = item < ITEM_MEDIA ? catalog_entry_path(index)
           : catalog_system_entry_count(index)
               ? catalog_entry_path(catalog_system_first(index)) : 0;
    choices.address[0] = 0;
    choices.small = choices.starts = 0;
    choices.folder[0] = 0;
    if (!path || !catalog_path_supported(path)) return 0;
    folder = path + sizeof(CATALOG_GAME_ROOT); /* and the slash after it */
    while (folder[size] && folder[size] != '/') size++;
    if (item < ITEM_MEDIA) {
        while (path[length]) {
            choices.address[length] = path[length];
            length++;
        }
    } else {
        length = append_text(choices.address, 0U, item_prefix[ITEM_PREFIX_SYSTEM]);
        for (u32 i = 0U; i < size; i++) choices.address[length++] = folder[i];
    }
    choices.address[length] = 0;
    if (size < sizeof(choices.folder)) {
        for (u32 i = 0U; i < size; i++) choices.folder[i] = folder[i];
        choices.folder[size] = 0;
    }
    choices.starts = catalog_system_launch_kind(
        item < ITEM_MEDIA ? catalog_entry_system(index) : index) == CATALOG_LAUNCH_RETROARCH;
    while (*light) {
        u32 word = 0U;
        while (light[word] != ' ') word++;
        choices.small |= line_is(light, word, choices.folder);
        light += word + 1U;
    }
    for (u32 i = 0U; i < PLAY_SYSTEM_COUNT; i++)
        if (line_is(folder, size, play_systems[i].folder)) return &play_systems[i];
    return 0;
}

static u32 choices_line_field(const char *at, u32 length) {
    u32 size = 0U;
    while (size < length && at[size] != '\t' && at[size] != '\n') size++;
    return size;
}

/* The line of the system this game is in. */
static int choices_is_system(const char *line, u32 field) {
    const char *prefix = item_prefix[ITEM_PREFIX_SYSTEM];
    u32 length = (u32)string_length(prefix);
    return choices_of_game() && field > length && line_starts(line, field, prefix) &&
           line_is(line + length, field - length, choices.folder);
}

/* What a line's fourth or fifth field says, 1 or 0, or else what is given. */
static __attribute__((noinline, minsize)) u32 choices_word(
    const char *line, u32 size, u32 before, const char *yes, const char *no, u32 otherwise) {
    u32 at = 0U, tabs = 0U, field;
    while (at < size && tabs < before) tabs += line[at++] == '\t';
    if (tabs < before) return otherwise;
    field = choices_line_field(line + at, size - at);
    return line_is(line + at, field, yes) ? 1U : line_is(line + at, field, no) ? 0U : otherwise;
}
static u32 choices_extras(const char *line, u32 size, u32 otherwise) {
    return choices_word(line, size, 3U, "extras", "fastest", otherwise);
}
static u32 choices_title(const char *line, u32 size, u32 otherwise) {
    return choices_word(line, size, 4U, "title", "resume", otherwise);
}

/* Takes what the file says about this address, and copies every other line into
 * out (0: nowhere). Returns the bytes copied. */
static __attribute__((noinline, minsize)) u32 choices_scan(u32 length, char *out) {
    u32 kept = 0U, own = 2U, title = 2U;
    choices.system_extras = 0U;
    choices.system_title = choices.every_title;
    for (u32 at = 0U, end; at < length; at = end) {
        const char *line = choices.text + at;
        u32 size = 0U, field;
        while (at + size < length && line[size] != '\n') size++;
        end = at + size + 1U;
        field = choices_line_field(line, size);
        if (choices_is_system(line, field)) {
            choices.system_extras = choices_extras(line, size, 0U);
            choices.system_title = choices_title(line, size, choices.every_title);
        }
        if (field == size || !line_is(line, field, choices.address)) {
            if (out && size) {
                for (u32 i = 0U; i < size; i++) out[kept++] = line[i];
                out[kept++] = '\n';
            }
            continue;
        }
        own = choices_extras(line, size, own);
        title = choices_title(line, size, title);
        line += field + 1U;
        size -= field + 1U;
        field = choices_line_field(line, size);
        if (field == size) continue;
        if (choices.emulators)
            for (u32 i = 0U; i < choices.emulators->count; i++)
                if (line_is(line, field, play_cores[choices.emulators->cores[i]]))
                    choices.core = i + (u32)choices_of_game();
        line += field + 1U;
        field = choices_line_field(line, size - field - 1U);
        for (u32 i = 1U; i < CHOICES_POWERS; i++)
            if (line_is(line, field, choices_powers[i])) choices.power = i;
    }
    choices.extras = own < 2U ? own : choices.system_extras;
    choices.title = title < 2U ? title : choices.system_title;
    return kept;
}

/* Bytes of the file, 0 without one, or -1 when it can't be read whole. A card
 * that fails in the middle gives the first part without a word: only a read that
 * brings nothing says that this was all. */
static __attribute__((noinline, minsize)) long choices_read(void) {
    u32 used = 0U;
    long count, fd = fixed_open(CHOICES_PATH, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return fd == -ENOENT ? 0 : -1;
    do {
        count = sys_read((int)fd, choices.text + used, sizeof(choices.text) - used);
        if (count > 0) used += (u32)count;
    } while (count == -EINTR || (count > 0 && used < sizeof(choices.text)));
    sys_close((int)fd);
    return count < 0 || used == sizeof(choices.text) ? -1 : (long)used;
}

static __attribute__((noinline, minsize)) int choices_write(void) {
    static char out[CHOICES_BYTES];
    long count = choices_read();
    u32 core = choices.core, power = choices.power, extras = choices.extras, length;
    u32 title = choices.title;
    const char *name = "-", *opens = 0, *starts = 0;
    if (count < 0) return -1;
    length = choices_scan((u32)count, out);
    choices.core = core;
    choices.power = power;
    choices.extras = extras;
    choices.title = title;
    /* What a game's system does anyway needs no word, nor what is usual. */
    if (extras != choices.system_extras) opens = extras ? "extras" : "fastest";
    if (title != choices.system_title) {
        starts = title ? "title" : "resume";
        if (!opens) opens = "-";
    }
    /* A system's first core is the usual one: no line says that. */
    if (choices.emulators && core)
        name = play_cores[choices.emulators->cores[core - (u32)choices_of_game()]];
    if (name[0] != '-' || power || opens) {
        if (length + string_length(choices.address) + string_length(name) +
                string_length(choices_powers[power]) + 18U > sizeof(out))
            return -1;
        length = append_text(out, length, choices.address);
        out[length++] = '\t';
        length = append_text(out, length, name);
        out[length++] = '\t';
        length = append_text(out, length, choices_powers[power]);
        if (opens) {
            out[length++] = '\t';
            length = append_text(out, length, opens);
        }
        if (starts) {
            out[length++] = '\t';
            length = append_text(out, length, starts);
        }
        out[length++] = '\n';
    }
    return store_setting_bytes(CHOICES_TEMP, CHOICES_PATH, out, length);
}

static const char *choices_core_text(void) {
    if (!choices.emulators) return menu_word[WORD_ONE_EMULATOR];
    if (choices_of_game() && !choices.core) return menu_word[WORD_AS_SYSTEM];
    return play_labels[choices.emulators->cores[choices.core - (u32)choices_of_game()]];
}

static const char *choices_power_text(void) {
    return choices.power
               ? menu_setting[SETTING_POWER_MODE].choice[choices.power - 1U].label
               : menu_word[WORD_DEFAULT];
}

/* The GBA page: two emulators, and what a person weighs between them. */
static int choices_pair(void) {
    return choices.emulators && choices.emulators->cores[1] == PLAY_CORE_ARQ_GBA;
}

/* How it opens: a matter of our small player, which can't run arqGBA. */
static int choices_opens(void) {
    u32 own = (u32)choices_of_game();
    return choices.small && !(choices_pair() && choices.core >= own &&
           choices.emulators->cores[choices.core - own] == PLAY_CORE_ARQ_GBA);
}

static int choices_row(u32 row) {
    return !row ? choices.emulators != 0 : row == 1U || (row == 2U ? choices_opens() : choices.starts);
}

static u32 choices_rows(void) { return choices.starts ? CHOICES_ROWS : 2U + (u32)choices_opens(); }

static const char *selected_choice_action(void) {
    return selection || choices.emulators ? menu_word[WORD_CHANGE] : 0;
}

/* What a resume opens again: the list under this page. */
static void choices_behind(u32 *under_view, u32 *under_selection) {
    *under_view = choices.view;
    *under_selection = choices.selection;
}

static u32 choices_item(void) { return choices.item; }

static const char *choices_note(void) {
    if (choices.failed) return menu_word[WORD_NOT_SAVED];
    if (!selection) {
        /* DraStic and DSperate play on one save, and the GBA page says more above. */
        if (!choices.emulators || choices.emulators->cores[0] == PLAY_CORE_DRASTIC ||
            choices_pair())
            return 0;
        return menu_word[choices.emulators->arcade ? WORD_ROM_SET_NOTE
                                                   : WORD_SAVES_NOTE];
    }
    if (selection >= 2U) return 0; /* two lines, on the page itself */
    return choices.power
               ? menu_setting[SETTING_POWER_MODE].choice[choices.power - 1U].note
               : menu_word[choices_of_game() ? WORD_AS_ITS_SYSTEM : WORD_AS_SETTINGS];
}

/* Under the one that is shown; nothing under a game's AS SYSTEM. Only what was measured. */
static __attribute__((noinline, minsize)) void choices_weigh(
    const struct launcher_palette *palette, int top) {
    u32 own = (u32)choices_of_game(), first, count;
    if (choices.core < own) return;
    count = choices_opens() || choices.starts ? 1U : 2U; /* no room for the second over three rows */
    first = WORD_MGBA_MOST;
    if (choices.emulators->cores[choices.core - own] == PLAY_CORE_ARQ_GBA) {
        count = 4U;
        first = WORD_ARQGBA_CPU;
    }
    for (u32 i = 0U; i < count; i++)
        draw_text(MENU_TEXT_X, top + 6 + (int)i * 20, menu_word[first + i],
                  MENU_LABEL_SCALE, palette->muted);
}

/* The name, then each choice under its own heading. */
static __attribute__((noinline, minsize)) void choices_draw(
    const struct launcher_palette *palette) {
    const char *name = item_name(choices.item);
    int y = MENU_CONTENT_Y + 5;
    if (name) draw_item_text_limited(MENU_TEXT_X, y, name, palette->primary,
                                     MENU_LIST_TEXT_LIMIT);
    for (u32 row = 0U, at = 0U, more = (u32)choices_opens() + (u32)choices.starts;
         row < CHOICES_ROWS; row++) {
        static const unsigned char heading[CHOICES_ROWS] = {
            WORD_EMULATOR, WORD_POWER, WORD_OPENS, WORD_STARTS};
        /* The GBA page makes room under its first row for the lines, and with
         * three rows closes up what is below them. */
        static const short pair[3][CHOICES_ROWS] = {
            {64, 234, 0, 0}, {64, 144, 206, 0}, {64, 128, 192, 256}};
        const char *value;
        int top, lit, fixed, end;
        u32 tone, note;
        if (row > 1U && !choices_row(row)) continue;
        value = !row ? choices_core_text()
            : row == 1U ? choices_power_text()
            : row == 2U ? menu_word[choices.extras ? WORD_ALL_EXTRAS : WORD_FASTEST]
                        : menu_word[choices.title ? WORD_TITLE_SCREEN : WORD_LAST_POSITION];
        top = MENU_CONTENT_Y +
              (choices_pair() ? pair[more][at]
               : MENU_ROW_SPACING * (int)(more ? 2U + at * 2U : 3U + at * 3U));
        at++;
        lit = row == selection;
        fixed = !row && !choices.emulators;
        tone = fixed ? palette->inert : lit ? palette->ink : palette->primary;
        end = MENU_TEXT_X + 18 + (int)string_length(value) * 6 * MENU_ITEM_SCALE_X;
        draw_text(MENU_TEXT_X, top - MENU_ROW_SPACING + 11,
                  menu_word[heading[row]], MENU_LABEL_SCALE,
                  palette->muted);
        if (lit)
            rectangle(MENU_ROW_LEFT, top, MENU_ROW_WIDTH, MENU_ROW_H,
                      palette->selected);
        draw_item_text(MENU_TEXT_X + 18, top + 5, value, tone);
        if (fixed) continue;
        if (!row && choices_pair()) choices_weigh(palette, top + MENU_ROW_H);
        for (int i = 0; i < 5; i++) {
            int in = 3 * (i < 3 ? i : 4 - i);
            rectangle(MENU_TEXT_X + 6 - in, top + 8 + i * 3, 3, 3, tone);
            rectangle(end + 3 + in, top + 8 + i * 3, 3, 3, tone);
        }
        if (row < 2U || !lit || more > 1U) continue; /* no room under four rows */
        note = row == 2U ? choices.extras ? WORD_ALL_EXTRAS_NOTE : WORD_FASTEST_NOTE
                         : choices.title ? WORD_TITLE_NOTE : WORD_LAST_NOTE;
        for (int i = 0; i < 2; i++) /* its second line is the next word */
            draw_text(MENU_TEXT_X, top + MENU_ROW_H + 9 + i * 12 * MENU_LABEL_SCALE,
                      menu_word[note + (u32)i], MENU_LABEL_SCALE, palette->muted);
    }
}

/* On the tall plain page, a selection move does not change which choices
 * exist. The last possible row starts eight row-spacings down; ten rows
 * also cover translated tall glyphs and two-line notes. The part below
 * is already blank from the complete page paint. Full value changes and
 * look-specific frames still use their existing path. */
static __attribute__((noinline, minsize)) void choices_redraw(
#if RG34XX_FB_HEIGHT >= 720U
    int selection_only
#else
    void
#endif
) {
    struct launcher_palette palette;
    LOOK(if (look_frame()) return;)
    load_launcher_palette(&palette);
    pending_render_invalid |= RENDER_INVALID_PENDING_STATUS | RENDER_INVALID_HELP;
#if RG34XX_FB_HEIGHT >= 720U
    if (selection_only) {
        const int height = MENU_ROW_SPACING * 10;
        rectangle(MENU_LEFT, MENU_CONTENT_Y, MENU_DIVIDER_WIDTH, height, palette.well);
        rectangle(MENU_ROW_LEFT, MENU_CONTENT_Y, MENU_ROW_WIDTH, height, palette.menu_panel);
        choices_draw(&palette);
    } else
#endif
        redraw_content_region(&palette);
    redraw_invalid_footer(&palette);
    pending_render_invalid = 0U;
    framebuffer_barrier();
}

#if RG34XX_FB_HEIGHT >= 720U
#define CHOICES_REDRAW(move) choices_redraw(move)
#else
#define CHOICES_REDRAW(move) choices_redraw()
#endif

/* Back to the list, without drawing: the caller does. */
static void choices_leave(void) {
    if (view != VIEW_CHOICES) return;
    view = choices.view;
    selection = choices.selection;
    pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
}

/* Start on a game or a system. A locked menu changes nothing. */
static __attribute__((noinline, minsize)) void choices_open(void) {
    u32 item = item_on_row(selection);
    const struct play_system *system;
    long count;
    if (menu_lock || !storage_ready || pending_launch.kind != PENDING_LAUNCH_NONE ||
        !item_exists(item) ||
        (item >= ITEM_MEDIA && (item < ITEM_SYSTEM || item >= ITEM_CATEGORY)))
        return;
    choices.item = item;
    system = choices_name(item);
    choices.emulators = 0;
    if (system) choices_offer(system);
    choices.core = choices.power = 0U;
    choices.failed = 0;
    if (!choices.address[0] || (count = choices_read()) < 0) return;
    if (choices.starts) {
        int fd = (int)fixed_open(TITLE_START_ON, O_RDONLY | O_CLOEXEC);
        choices.starts = fd >= 0;
        if (fd >= 0) sys_close(fd);
    }
    choices.every_title = choices.starts && read_setting(SETTING_GAME_START) == 1U;
    (void)choices_scan((u32)count, 0);
    if (choices.small) {
        int fd = (int)fixed_open(SMALL_PLAYER_ON, O_RDONLY | O_CLOEXEC);
        choices.small = fd >= 0;
        if (fd >= 0) sys_close(fd);
    }
    choices.view = view;
    choices.selection = selection;
    if (selected_note()) pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
    view = VIEW_CHOICES;
    selection = choices.emulators ? 0U : 1U;
    show_view();
}

static __attribute__((noinline, minsize)) void choices_change(int direction) {
    u32 count, *value, before;
    if (!selection) {
        if (!choices.emulators) return;
        count = choices.emulators->count + (u32)choices_of_game();
        value = &choices.core;
    } else if (selection >= 2U) {
        count = 2U;
        value = selection == 2U ? &choices.extras : &choices.title;
    } else {
        count = CHOICES_POWERS;
        value = &choices.power;
    }
    before = *value;
    *value = (before + (direction < 0 ? count - 1U : 1U)) % count;
    choices.failed = 0;
    CHOICES_REDRAW(0);
    if (choices_write() < 0) {
        *value = before;
        choices.failed = 1;
        CHOICES_REDRAW(0);
        log_text("play_choice result=save-failed\n");
    }
}

/* A press on this page. Returns 0 for Select, which may lock the menu. */
static void details_open(void);

static __attribute__((noinline, minsize)) int choices_input(u32 code) {
    if (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN) {
        u32 next = selection;
        do next = (next + (code == BTN_DPAD_DOWN ? 1U : CHOICES_ROWS - 1U)) % CHOICES_ROWS;
        while (!choices_row(next));
        if (next != selection) {
            selection = next;
            CHOICES_REDRAW(1);
        }
    } else if (code == BTN_DPAD_LEFT) {
        choices_change(-1);
    } else if (code == BTN_DPAD_RIGHT || code == BTN_EAST) {
        choices_change(1);
    } else if (code == BTN_WEST && choices_of_game()) {
        /* The game's page (docs/MENU.md). Here as well as on Select, so a
         * look may give Select to something else. */
        choices_leave();
        show_view();
        preserve_early_handoff_state();
        details_open();
    } else if (code == BTN_SOUTH || code == BTN_START || code == BTN_SELECT) {
        choices_leave();
        if (code == BTN_SELECT) {
            show_view();
            return 0;
        }
        show_view();
        preserve_early_handoff_state();
    }
    return 1;
}
