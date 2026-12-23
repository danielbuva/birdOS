/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A game's picture beside the list (docs/MENU.md, Game pictures). Part of
 * bird-launcher.c, which includes it after its drawing functions.
 *
 * Once the highlight has rested on a game that has a picture, the list slides
 * to the left and a panel opens at its right side. It stays open, also for games
 * without a picture, until the list is left. The scraper app makes the files.
 * Without that app nothing here opens a file or waits for anything. */

#define PICTURE_REST_MS 120U  /* a list being scrolled loads nothing */
#define SLIDE_MS 180U
#define SLIDE_STEP_MS 16U

#define PICTURE_FOLDER "/storage/bird-data/Bird/app-files/scraper/"
#define PICTURE_MAX_WIDTH 288U
#define PICTURE_MAX_HEIGHT 272U
#define PICTURE_TOP (BESIDE_Y + 8)
#define PICTURE_TEXT 24U      /* letters in a line of the panel */
#define PICTURE_LINE_H 17

/* What the panel shows. ITEM_NONE is a row that is no game. */
#define PICTURE_NOT_READ 0xfffffffeU
static u32 picture_item = PICTURE_NOT_READ;
static u32 picture_rest_item = PICTURE_NOT_READ;
static u64 picture_due_ms;

/* The table of one system and its open .pix file. */
static u64 art_table[(512U * 1024U) / 8U];
static char art_system[32];
static int art_pix_fd = -1;
static u32 picture_width, picture_height; /* 0: the game has none */
static u8 picture_blocks[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT / 2U];
static struct art_about picture_about;
static int picture_has_about;

/* The open menu, composed out of sight. Whole rows, so every drawing function
 * works on it unchanged. */
#define CANVAS_ROWS (BESIDE_Y + BESIDE_H + MENU_SHADOW_H - MENU_TOP_BAR_Y)
static xrgb_quad canvas[(RG34XX_FB_STRIDE * CANVAS_ROWS + RETURN_PAGE - 1U) /
                        RETURN_PAGE * RETURN_PAGE / sizeof(xrgb_quad)]
    __attribute__((aligned(RETURN_PAGE)));

static u64 slide_started_ms;
static u64 slide_next_ms;

static __attribute__((noinline, minsize)) int view_takes_pictures(void) {
    return pictures_installed && pictures_mode != PICTURES_OFF &&
           (view == VIEW_GAMES || view == VIEW_FAVORITES || view == VIEW_RECENT);
}

static u32 selected_game(void) {
    u32 item = item_on_row(selection);
    return item < ITEM_MEDIA ? item : ITEM_NONE;
}

static __attribute__((noinline, minsize)) long read_exact(int fd, void *to, u64 bytes, u64 at) {
    u64 done = 0U;
    while (done < bytes) {
        long count = sys_pread(fd, (u8 *)to + done, bytes - done, at + done);
        if (count == -EINTR) continue;
        if (count <= 0) return -1;
        done += (u64)count;
    }
    return 0;
}

static __attribute__((noinline, minsize)) int open_art_file(const char *system, const char *ending) {
    char path[sizeof(PICTURE_FOLDER) + sizeof(art_system) + 5U];
    (void)append_text(path, append_text(path, append_text(path, 0U, PICTURE_FOLDER),
                                        system), ending);
    return (int)fixed_open(path, O_RDONLY | O_CLOEXEC);
}

/* The folder below the games' root that a path is in. */
static __attribute__((noinline, minsize)) int art_system_of(const char *path, char *system) {
    u32 length = 0U;
    path += sizeof(CATALOG_GAME_ROOT); /* and the slash after it */
    while (path[length] && path[length] != '/') {
        if (length + 1U == sizeof(art_system)) return 0;
        system[length] = path[length];
        length++;
    }
    system[length] = 0;
    return length && path[length] == '/';
}

static void close_art(void) {
    if (art_pix_fd >= 0) sys_close(art_pix_fd);
    art_pix_fd = -1;
    art_system[0] = 0;
}

/* Two files hold the table in turns. The newest whole one counts, so a power
 * cut while the scraper wrote costs its last step and no more. */
static __attribute__((noinline, minsize)) int open_art(const char *system) {
    struct art_head head[2];
    int fd[2], found = 0;
    if (art_system[0] && string_equal(system, art_system)) return art_pix_fd >= 0;
    close_art();
    (void)append_text(art_system, 0U, system);
    for (u32 i = 0U; i < 2U; i++) {
        fd[i] = open_art_file(system, i ? ".b" : ".a");
        if (fd[i] < 0 || read_exact(fd[i], &head[i], sizeof(head[i]), 0U) < 0 ||
            head[i].magic != ART_MAGIC)
            head[i].serial = 0U;
    }
    for (u32 turn = 0U; turn < 2U && !found; turn++) {
        u32 i = head[1].serial > head[0].serial;
        u64 bytes = sizeof(head[i]) +
                    (u64)head[i].count * sizeof(struct art_entry);
        found = head[i].serial && bytes <= sizeof(art_table) &&
                read_exact(fd[i], art_table, bytes, 0U) == 0 &&
                art_check(art_table, bytes) == head[i].serial;
        head[i].serial = 0U;
    }
    for (u32 i = 0U; i < 2U; i++)
        if (fd[i] >= 0) sys_close(fd[i]);
    if (found) art_pix_fd = open_art_file(system, ".pix");
    return art_pix_fd >= 0;
}

/* One read for the picture and one short one for the details. */
static __attribute__((noinline, minsize)) void read_picture(u32 item) {
    char system[sizeof(art_system)];
    const char *path;
    const struct art_entry *entry;
    picture_item = item;
    picture_width = picture_height = 0U;
    picture_has_about = 0;
    if (item == ITEM_NONE) return;
    path = catalog_entry_path(item);
    if (!string_starts_with(path, CATALOG_GAME_ROOT "/") ||
        !art_system_of(path, system) || !open_art(system))
        return;
    entry = art_find(art_table, art_hash(path));
    if (!entry) return;
    if (entry->width && entry->height && entry->width <= PICTURE_MAX_WIDTH &&
        entry->height <= PICTURE_MAX_HEIGHT &&
        read_exact(art_pix_fd, picture_blocks,
                   art_bytes(entry->width, entry->height),
                   art_offset(entry, 0)) == 0) {
        picture_width = entry->width;
        picture_height = entry->height;
    }
    picture_has_about = entry->about &&
        read_exact(art_pix_fd, &picture_about, sizeof(picture_about),
                   (u64)entry->about * ART_UNIT) == 0;
}

/* Small letters become large ones: the font has no others. */
static __attribute__((noinline, minsize)) u32 append_field(char *out, u32 length, const char *text,
                                                           u32 size) {
    for (u32 i = 0U; i < size && text[i] && length < PICTURE_TEXT; i++)
        out[length++] = text[i] >= 'a' && text[i] <= 'z' ? (char)(text[i] - 32) : text[i];
    out[length] = 0;
    return length;
}

static __attribute__((noinline, minsize)) u32 append_gap(char *out, u32 length) {
    return length ? append_field(out, length, "  ", 2U) : 0U;
}

static __attribute__((noinline, minsize)) int panel_line(int y, const char *text, u32 length, u32 value) {
    draw_text_limited(BESIDE_X + 8, y, text, MENU_LABEL_SCALE, value, length);
    return y + PICTURE_LINE_H;
}

/* The name without its region, in two lines at most and broken between words. */
static __attribute__((noinline, minsize)) int panel_name(int y, const char *name, u32 value) {
    u32 left = 0U;
    while (name[left] && !(left && name[left] == ' ' && name[left + 1U] == '(')) left++;
    for (u32 line = 0U; line < 2U && left; line++) {
        u32 length = left < PICTURE_TEXT ? left : PICTURE_TEXT, fits = length;
        if (left > length && !line) {
            while (fits && name[fits] != ' ') fits--;
            if (!fits) fits = length;
        }
        y = panel_line(y, name, fits, value);
        while (fits < left && name[fits] == ' ') fits++;
        name += fits;
        left -= fits;
    }
    return y;
}

static __attribute__((noinline, minsize)) void panel_details(int y, u32 value) {
    char line[PICTURE_TEXT + 1U];
    u32 length = 0U;
    line[0] = 0;
    if (picture_about.year) {
        char year[5];
        u32 left = picture_about.year % 10000U;
        for (u32 i = 4U; i--; left /= 10U) year[i] = (char)('0' + left % 10U);
        length = append_field(line, 0U, year, 4U);
    }
    if (picture_about.developer[0])
        length = append_field(line, append_gap(line, length), picture_about.developer,
                              sizeof(picture_about.developer));
    else if (picture_about.publisher[0])
        length = append_field(line, append_gap(line, length), picture_about.publisher,
                              sizeof(picture_about.publisher));
    if (length) y = panel_line(y, line, length, value);
    length = append_field(line, 0U, picture_about.genre, sizeof(picture_about.genre));
    if (picture_about.players) {
        char players[4];
        (void)append_number(players, 0U, picture_about.players);
        length = append_gap(line, length);
        length = append_field(line, length, players, sizeof(players));
        length = append_field(line, length, picture_about.players == 1U ? " PLAYER" : " PLAYERS", 8U);
    }
    if (length) (void)panel_line(y, line, length, value);
}

static void begin_canvas(volatile u8 **display) {
    *display = fb;
    fb = (volatile u8 *)canvas;
    framebuffer_path = FRAMEBUFFER_PATH_RETURN;
    return_y = MENU_TOP_BAR_Y;
    return_rows = (int)CANVAS_ROWS;
}

static void end_canvas(volatile u8 *display) {
    fb = display;
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    return_rows = RETURN_ROWS;
}

/* Only between begin_canvas and end_canvas. */
static __attribute__((noinline, minsize)) void compose_panel(const struct launcher_palette *palette) {
    int y = PICTURE_TOP;
    draw_beside_background(palette);
    if (picture_item >= ITEM_MEDIA || picture_item >= catalog.entry_count) return;
    if (picture_width) {
        u32 *to = (u32 *)canvas + (u32)(y - MENU_TOP_BAR_Y) * RG34XX_FB_WIDTH +
                  (u32)BESIDE_X + (BESIDE_WIDTH - picture_width) / 2U;
        art_draw(to, RG34XX_FB_WIDTH, picture_blocks, picture_width, picture_height);
        y += (int)picture_height;
    } else {
        const char *system = catalog_system_name(catalog_entry_system(picture_item));
        u32 length = (u32)string_length(system);
        if (length > PICTURE_TEXT) length = PICTURE_TEXT;
        rectangle(BESIDE_X + 8, y, PICTURE_MAX_WIDTH, 200, color(55, 18, 29));
        draw_text_limited(BESIDE_X + (int)(BESIDE_WIDTH - length * 12U) / 2, y + 93,
                          system, MENU_LABEL_SCALE, palette->inert, length);
        y += 200;
    }
    y = panel_name(y + 8, catalog_entry_name(picture_item), palette->primary);
    if (picture_has_about) panel_details(y, palette->muted);
}

/* Both sides start on an even pixel, so whole pairs can move. */
static __attribute__((noinline)) void show_canvas(int from_x, int y, int to_x,
                                                  int width, int height) {
    BIRD_PROFILE_RECTANGLE(to_x, y, width, height);
    for (; height > 0; y++, height--) {
        const u64 *from = (const u64 *)((const u32 *)canvas +
            (u32)(y - MENU_TOP_BAR_Y) * RG34XX_FB_WIDTH + (u32)from_x);
        volatile u64 *to = (volatile u64 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE +
                                            (u64)(u32)to_x * 4U);
        u32 pairs = (u32)width / 2U;
        BIRD_PROFILE_DEEP_FAST_U64_STORES(pairs);
        for (; pairs >= 4U; pairs -= 4U, from += 4, to += 4) {
            xrgb_quad a = ((const xrgb_quad *)from)[0], b = ((const xrgb_quad *)from)[1];
            ((volatile xrgb_quad *)to)[0] = a;
            ((volatile xrgb_quad *)to)[1] = b;
        }
        while (pairs--) *to++ = *from++;
    }
}

static __attribute__((noinline, minsize)) void show_panel(void) {
    struct launcher_palette palette;
    volatile u8 *display;
    load_launcher_palette(&palette);
    begin_canvas(&display);
    compose_panel(&palette);
    end_canvas(display);
    show_canvas(BESIDE_X, BESIDE_Y, BESIDE_X, BESIDE_WIDTH, BESIDE_H + MENU_SHADOW_H);
}

/* One picture of the movement, from 0 (closed) to 256 (open). The list goes
 * left and pulls the panel out from behind itself, so nothing that was covered
 * has to be drawn again. */
static __attribute__((noinline, minsize)) void draw_slide(u32 open) {
    int x = FRAME_HOME_X - (int)((u32)(FRAME_HOME_X - FRAME_ASIDE_X) * open >> 9) * 2;
    int width = (int)((u32)BESIDE_WIDTH * open >> 9) * 2;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
    show_canvas(FRAME_ASIDE_X, MENU_TOP_BAR_Y, x, MENU_TOP_BAR_WIDTH, MENU_TOP_BAR_H);
    show_canvas(FRAME_ASIDE_X, MENU_CONTENT_Y, x, MENU_TOP_BAR_WIDTH, MENU_CONTENT_H);
    rectangle(x + 3, MENU_CONTENT_Y + MENU_CONTENT_H, MENU_TOP_BAR_WIDTH - 3,
              MENU_SHADOW_H, color(15, 8, 12));
    show_canvas(BESIDE_X + BESIDE_WIDTH - width, BESIDE_Y, x + MENU_TOP_BAR_WIDTH,
                width, BESIDE_H + MENU_SHADOW_H);
    framebuffer_barrier();
}

/* Anything else that wants to draw finds the menu at its place. */
static void finish_slide(void) {
    if (beside != BESIDE_SLIDING) return;
    draw_slide(256U);
    beside = BESIDE_OPEN;
}

static __attribute__((noinline, minsize)) void start_slide(void) {
    struct launcher_palette palette;
    volatile u8 *display;
    capture_beside_background();
    frame_x = FRAME_ASIDE_X;
    beside = BESIDE_SLIDING;
    load_launcher_palette(&palette);
    begin_canvas(&display);
    draw_static_chrome(&palette);
    draw_header(&palette);
    draw_content(&palette);
    draw_battery_status(palette.charging, palette.ink, palette.panel);
    compose_panel(&palette);
    end_canvas(display);
    slide_started_ms = boot_ms();
    slide_next_ms = slide_started_ms;
}

/* Leaving the list closes the panel at once: the next page must not wait. */
static __attribute__((noinline, minsize)) void close_beside(void) {
    if (!beside) return;
    restore_beside_background();
    beside = BESIDE_CLOSED;
    frame_x = FRAME_HOME_X;
    picture_item = PICTURE_NOT_READ;
    close_art();
    discard_pages(canvas, sizeof(canvas));
    discard_pages(art_table, sizeof(art_table));
}

/* After a game or an app the menu comes back with the panel open, as it was,
 * and its picture follows as soon as the start-up work is done. */
static __attribute__((noinline, minsize)) void restore_beside(void) {
    if (!view_takes_pictures()) return;
    beside = BESIDE_OPEN;
    frame_x = FRAME_ASIDE_X;
    picture_rest_item = selected_game();
    picture_due_ms = 0U;
}

static __attribute__((noinline, minsize)) u64 picture_poll_timeout(u64 timeout_ms) {
    u64 now, due;
    u32 item;
    if (beside == BESIDE_SLIDING) {
        due = slide_next_ms;
    } else {
        if (!storage_ready || !view_takes_pictures()) return timeout_ms;
        item = selected_game();
        if (item == picture_item) {
            picture_rest_item = item;
            return timeout_ms;
        }
        if (item != picture_rest_item) {
            picture_rest_item = item;
            picture_due_ms = boot_ms() + PICTURE_REST_MS;
        }
        due = picture_due_ms;
    }
    now = boot_ms();
    due = due > now ? due - now : 0U;
    return due < timeout_ms ? due : timeout_ms;
}

/* One unit of work after a wait that brought no input. */
static __attribute__((noinline, minsize)) int service_pictures(long poll_result) {
    u64 now;
    if (beside == BESIDE_SLIDING) {
        u32 left;
        now = boot_ms();
        if (now < slide_next_ms) return 1;
        if (now - slide_started_ms >= SLIDE_MS) {
            finish_slide();
            return 1;
        }
        /* Quick at first, then settling. */
        left = 256U - (u32)(now - slide_started_ms) * 256U / SLIDE_MS;
        draw_slide(256U - left * left / 256U);
        slide_next_ms = now + SLIDE_STEP_MS;
        return 1;
    }
    if (poll_result != 0 || !storage_ready || !view_takes_pictures() ||
        selected_game() == picture_item || selected_game() != picture_rest_item ||
        boot_ms() < picture_due_ms)
        return 0;
    if (pictures_mode == SETTING_UNKNOWN) {
        pictures_mode = read_setting(SETTING_PICTURES);
        if (pictures_mode == PICTURES_OFF) return 1;
    }
    read_picture(picture_rest_item);
    if (beside) {
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
        show_panel();
        framebuffer_barrier();
    } else if (picture_width) {
        start_slide();
    }
    return 1;
}
