/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A game's picture beside the list (docs/MENU.md, Game pictures). Part of
 * bird-launcher.c, which includes it after its drawing functions.
 *
 * Once the highlight has rested on a game that has a picture, the list slides
 * to the left and a panel opens at its right side. It stays open, also for games
 * without a picture, until the list is left. The scraper app makes the files.
 * Without that app nothing here opens a file or waits for anything.
 *
 * Two other choices of the setting: the picture dark behind the menu in place of
 * the wallpaper, and small ones in the rows. */

#define PICTURE_REST_MS 120U  /* a list being scrolled loads nothing */
#define SLIDE_MS 180U
#define SLIDE_STEP_MS 16U

#define PICTURE_FOLDER "/storage/bird-data/Bird/app-files/scraper/"
#define PICTURE_MAX_WIDTH ART_WIDTH
#define PICTURE_MAX_HEIGHT ART_HEIGHT
#define PICTURE_PANEL_WIDTH ((u32)BESIDE_WIDTH - 16U)
_Static_assert(PICTURE_PANEL_WIDTH == (SCREEN_W < 720 ? ART_NARROW_WIDTH : ART_WIDTH),
               "the pictures made by the scraper must fit beside the list");
#define PICTURE_TOP (BESIDE_Y + 8)
#define PICTURE_TEXT (PICTURE_PANEL_WIDTH / 12U)
#define PICTURE_LINE_H 17

/* What the panel shows. ITEM_NONE is a row that is no game. */
#define PICTURE_NOT_READ 0xfffffffeU
static u32 picture_item = PICTURE_NOT_READ;
static u32 picture_rest_item = PICTURE_NOT_READ;
static u64 picture_due_ms;

/* Up to one system per visible row and a screenshot table. They share
 * room for a full catalog of covers and screenshots, including headers.
 * Only the part read takes memory. Keep both ends on page boundaries. */
#define ART_SLOTS (MENU_PAGE_ROWS + 1U)
#define ART_SYSTEM_BYTES 32U
#define ART_TABLE_BYTES (ART_SLOTS * sizeof(struct art_head) + 2U * ART_MAX_ENTRIES * sizeof(struct art_entry))
static u64 art_tables[(ART_TABLE_BYTES + RETURN_PAGE - 1U) / RETURN_PAGE * RETURN_PAGE / sizeof(u64)]
    __attribute__((aligned(RETURN_PAGE)));
static struct art_store {
    char name[ART_SYSTEM_BYTES + 5U]; /* also SYSTEM.snap */
    int fd;
    u64 *table;
    u32 words;
} art_stores[ART_SLOTS], *current_art;
static u32 art_next, art_used;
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
    return pictures_installed && pictures_mode < PICTURES_OFF &&
           (view == VIEW_GAMES || view == VIEW_FAVORITES || view == VIEW_RECENT ||
            view == VIEW_COLLECTION);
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
    char path[sizeof(PICTURE_FOLDER) + sizeof(current_art->name) + 5U];
    (void)append_text(path, append_text(path, append_text(path, 0U, PICTURE_FOLDER),
                                        system), ending);
    return (int)fixed_open(path, O_RDONLY | O_CLOEXEC);
}

/* The folder below the games' root that a path is in. */
static __attribute__((noinline, minsize)) int art_system_of(const char *path, char *system) {
    u32 length = 0U;
    path += sizeof(CATALOG_GAME_ROOT); /* and the slash after it */
    while (path[length] && path[length] != '/') {
        if (length + 1U == ART_SYSTEM_BYTES) return 0;
        system[length] = path[length];
        length++;
    }
    system[length] = 0;
    return length && path[length] == '/';
}

static void drop_art(struct art_store *store) {
    if (store->name[0] && store->fd >= 0) sys_close(store->fd);
    store->name[0] = 0;
    store->fd = -1;
}

static void close_art(void) {
    if (!current_art) return;
    for (u32 i = 0; i < ART_SLOTS; i++) drop_art(&art_stores[i]);
    current_art = 0;
    art_pix_fd = -1;
    art_next = art_used = 0U;
    discard_pages(art_tables, sizeof(art_tables));
}

/* Write at the next free word. On wrapping, retire only tables whose
 * space is about to be reused. No pictures or tables need to move. */
static u64 *art_space(u32 words) {
    if (art_used + words > sizeof(art_tables) / sizeof(u64)) art_used = 0U;
    u64 *start = art_tables + art_used;
    for (u32 i = 0; i < ART_SLOTS; i++) {
        struct art_store *other = &art_stores[i];
        if (other->name[0] && other->fd >= 0 && other->table < start + words &&
            other->table + other->words > start) drop_art(other);
    }
    return start;
}

/* Two files hold the table in turns. The newest whole one counts, so a power
 * cut while the scraper wrote costs its last step and no more. */
static __attribute__((noinline, minsize)) int read_art_table(const char *system) {
    struct art_head head[2];
    int fd[2], found = 0;
    for (u32 i = 0U; i < 2U; i++) {
        fd[i] = open_art_file(system, i ? ".b" : ".a");
        if (fd[i] < 0 || read_exact(fd[i], &head[i], sizeof(head[i]), 0U) < 0 ||
            head[i].magic != ART_MAGIC)
            head[i].serial = 0U;
    }
    for (u32 turn = 0U; turn < 2U && !found; turn++) {
        u32 i = head[1].serial > head[0].serial;
        if (!head[i].serial) break;
        if (head[i].count <= ART_MAX_ENTRIES) {
            u64 bytes = (u64)head[i].count * sizeof(struct art_entry);
            u32 words = (u32)((sizeof(head[i]) + bytes) / sizeof(u64));
            struct art_head *table = (struct art_head *)art_space(words);
            *table = head[i];
            found = read_exact(fd[i], table + 1, bytes, sizeof(*table)) == 0 &&
                    art_check(table, sizeof(*table) + bytes) == head[i].serial;
            if (found) {
                current_art->table = (u64 *)table;
                current_art->words = words;
                art_used += words;
            }
        }
        head[i].serial = 0U;
    }
    for (u32 i = 0U; i < 2U; i++)
        if (fd[i] >= 0) sys_close(fd[i]);
    return found ? open_art_file(system, ".pix") : -1;
}

static __attribute__((noinline, minsize)) int open_art(const char *system) {
    if (!storage_ready) return 0;
    if (current_art) {
        if (string_equal(system, current_art->name)) return art_pix_fd >= 0;
        for (u32 i = 0; i < ART_SLOTS; i++) {
            if (art_stores[i].name[0] && string_equal(system, art_stores[i].name)) {
                current_art = &art_stores[i];
                art_pix_fd = current_art->fd;
                return art_pix_fd >= 0;
            }
        }
    }
    current_art = &art_stores[art_next];
    art_next = (art_next + 1U) % ART_SLOTS;
    drop_art(current_art);
    art_pix_fd = current_art->fd = read_art_table(system);
    (void)append_text(current_art->name, 0U, system);
    return art_pix_fd >= 0;
}

/* What the scraper has on a game. */
static __attribute__((noinline, minsize)) const struct art_entry *entry_of_game(u32 item) {
    char system[ART_SYSTEM_BYTES];
    const char *path;
    const struct art_entry *entry;
    if (item >= ITEM_MEDIA) return 0;
    path = catalog_entry_path(item);
    if (!string_starts_with(path, CATALOG_GAME_ROOT "/") ||
        !art_system_of(path, system) || !open_art(system))
        return 0;
    entry = art_find(current_art->table, art_hash(path));
    return entry && entry->width <= PICTURE_MAX_WIDTH &&
           entry->height <= PICTURE_MAX_HEIGHT ? entry : 0;
}

static __attribute__((noinline, minsize)) void read_cover(u32 item, const struct art_entry *entry) {
    clip_stop();
    picture_item = item;
    picture_width = picture_height = 0U;
    picture_has_about = 0;
    if (!entry) return;
    if (entry->width && entry->height &&
        read_exact(art_pix_fd, picture_blocks,
                   art_bytes(entry->width, entry->height),
                   art_offset(entry, 0)) == 0) {
        picture_width = entry->width;
        picture_height = entry->height;
    }
}

/* One read for the picture and one short one for the details. */
static __attribute__((noinline, minsize)) void read_picture(u32 item) {
    const struct art_entry *entry = entry_of_game(item);
    read_cover(item, entry);
    picture_has_about = pictures_mode == PICTURES_BESIDE && entry && entry->about &&
        read_exact(art_pix_fd, &picture_about, sizeof(picture_about),
                   (u64)entry->about * ART_UNIT) == 0;
}

#ifdef BIRD_LOOK
/* The picture of any game, for a look that shows more than the selected one,
 * such as a row of covers. small: the quarter-sized one. blocks holds
 * PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT / 2 bytes, art_draw makes pixels of it.
 * 0: the game has none. */
static __attribute__((noinline, minsize)) int look_read_picture(u32 item, int small, u8 *blocks,
                                                                u32 *width, u32 *height) {
    const struct art_entry *entry = entry_of_game(item);
    if (!entry || !entry->width || !entry->height) return 0;
    *width = small ? art_small(entry->width) : entry->width;
    *height = small ? art_small(entry->height) : entry->height;
    return read_exact(art_pix_fd, blocks, art_bytes(*width, *height),
                      art_offset(entry, small ? 1 : 0)) == 0;
}
#endif

#ifdef BIRD_LOOK
/* For a look that reads its own pictures (LOOK_PICTURES 2): the chosen game's
 * details, to be read when it has nothing else to do, never on a press. */
static __attribute__((unused)) int look_about_due(void) {
    /* Nothing is read or drawn under a screensaver, the panel or a game's page. */
    return !saver && !menu_dim_level && view_takes_pictures() && pictures_mode == PICTURES_BESIDE &&
           selected_game() != picture_item && selected_game() < ITEM_MEDIA;
}

static __attribute__((noinline, minsize, unused)) void look_read_about(void) {
    const struct art_entry *entry;
    if (!look_about_due()) return;
    picture_item = selected_game();
    entry = entry_of_game(picture_item);
    picture_has_about = entry && entry->about &&
        read_exact(art_pix_fd, &picture_about, sizeof(picture_about),
                   (u64)entry->about * ART_UNIT) == 0;
}

/* The chosen game's details in words, for a look to set as it likes. Each may
 * be empty. The names are as the list has them, players in the menu's language. */
struct game_facts {
    char year[5], maker[41], genre[29], players[20];
};

static __attribute__((noinline, minsize)) void copy_fact(char *to, const char *from, u32 size) {
    u32 i = 0U;
    while (i < size && from[i]) to[i] = from[i], i++;
    to[i] = 0;
}

/* One game's details as words, for a look that read them itself. 0: all empty. */
static __attribute__((noinline, minsize)) int facts_words(const struct art_about *about,
                                                          struct game_facts *facts) {
    facts->year[0] = facts->maker[0] = facts->genre[0] = facts->players[0] = 0;
    if (about->year) {
        u32 left = about->year % 10000U;
        for (u32 i = 4U; i--; left /= 10U) facts->year[i] = (char)('0' + left % 10U);
        facts->year[4] = 0;
    }
    if (about->developer[0])
        copy_fact(facts->maker, about->developer, sizeof(about->developer));
    else
        copy_fact(facts->maker, about->publisher, sizeof(about->publisher));
    copy_fact(facts->genre, about->genre, sizeof(about->genre));
    if (about->players) {
        u32 length = append_number(facts->players, 0U, about->players);
        const char *word = menu_word[about->players == 1U ? WORD_PLAYER : WORD_PLAYERS];
        facts->players[length++] = ' ';
        while (*word && length < sizeof(facts->players) - 1U) facts->players[length++] = *word++;
        facts->players[length] = 0;
    }
    return facts->year[0] || facts->maker[0] || facts->genre[0] || facts->players[0];
}

/* 0: nothing is known about the chosen row, or it has not been read yet. */
static __attribute__((noinline, minsize)) int look_facts(struct game_facts *facts) {
    facts->year[0] = facts->maker[0] = facts->genre[0] = facts->players[0] = 0;
    if (!view_takes_pictures() || !picture_has_about || picture_item != selected_game() ||
        picture_item >= ITEM_MEDIA)
        return 0;
    return facts_words(&picture_about, facts);
}

/* For a font or a style that has capitals only. */
static __attribute__((noinline, minsize)) void raise_facts(struct game_facts *facts) {
    char *const field[] = {facts->maker, facts->genre};
    for (u32 i = 0U; i < 2U; i++)
        for (char *at = field[i]; *at; at++)
            if (*at >= 'a' && *at <= 'z') *at = (char)(*at - 32);
}

/* Two of them on one line, with between only if both are there. */
static __attribute__((noinline, minsize)) const char *join_facts(char *out, u32 size, const char *a,
                                                                 const char *between, const char *b) {
    u32 length = 0U;
    while (*a && length < size - 1U) out[length++] = *a++;
    if (length && *b)
        while (*between && length < size - 1U) out[length++] = *between++;
    while (*b && length < size - 1U) out[length++] = *b++;
    out[length] = 0;
    return out;
}
/* The same as two lines: who made it and when, then what it is. cased is the
 * look's way of writing a word of the menu, 0 for capitals throughout. 0:
 * nothing to show. The second line may be empty, the first then isn't. */
struct look_lines { char who[56], what[56]; };

/* cased, for a look that writes words as they come: the players word, which the
 * menu holds in capitals, in small letters. */
static __attribute__((unused)) const char *in_small(const char *word, char *out, u32 size) {
    u32 i = 0U;
    for (; word[i] && i + 1U < size; i++)
        out[i] = word[i] >= 'A' && word[i] <= 'Z' ? (char)(word[i] + 32) : word[i];
    out[i] = 0;
    return out;
}

static __attribute__((noinline, minsize)) int look_lines(
    struct look_lines *lines, const char *(*cased)(const char *, char *, u32)) {
    struct game_facts facts;
    char players[20];
    const char *count = "";
    if (!look_facts(&facts)) return 0;
    if (!cased) raise_facts(&facts);
    if (facts.players[0])
        count = cased ? cased(facts.players, players, sizeof(players)) : facts.players;
    (void)join_facts(lines->who, sizeof(lines->who), facts.maker, ", ", facts.year);
    (void)join_facts(lines->what, sizeof(lines->what), facts.genre, ", ", count);
    if (!lines->who[0]) {
        (void)join_facts(lines->who, sizeof(lines->who), lines->what, "", "");
        lines->what[0] = 0;
    }
    return 1;
}
#endif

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
        length = append_field(line, length, " ", 1U);
        length = append_field(line, length, menu_word[picture_about.players == 1U
                                                          ? WORD_PLAYER : WORD_PLAYERS], 12U);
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

#if BIRD_DEVICE_FB_WIDTH < 720U
/* Only for wider files already on the card. Keep their original dimensions
 * for the next frame's file offset, the game page and the other looks.
 * Decode four rows at a time, taking the centre of each destination pixel. */
static __attribute__((noinline)) u32 fit_panel_picture(void) {
    u32 rows[4U * ART_WIDTH];
    u32 height = (picture_height * PICTURE_PANEL_WIDTH + picture_width / 2U) / picture_width;
    u32 dx = (picture_width << 16) / PICTURE_PANEL_WIDTH;
    u32 dy = (picture_height << 16) / height;
    u32 *to = (u32 *)canvas + (PICTURE_TOP - MENU_TOP_BAR_Y) * RG34XX_FB_WIDTH + BESIDE_X + 8;
    u32 last = ART_HEIGHT;
    for (u32 y = 0U, v = dy / 2U; y < height; y++, v += dy, to += RG34XX_FB_WIDTH) {
        u32 source = v >> 16;
        if (source / 4U != last) {
            last = source / 4U;
            art_draw(rows, ART_WIDTH, picture_blocks + last * art_bytes(picture_width, 4U),
                     picture_width, 4U);
        }
        const u32 *line = rows + (source & 3U) * ART_WIDTH;
        UNROLLED(4)
        for (u32 x = 0U, u = dx / 2U; x < PICTURE_PANEL_WIDTH; x++, u += dx)
            to[x] = line[u >> 16];
    }
    return height;
}
#endif

/* Only between begin_canvas and end_canvas. */
static __attribute__((noinline, minsize)) void compose_panel(const struct launcher_palette *palette) {
    int y = PICTURE_TOP;
    draw_beside_background(palette);
    if (picture_item >= ITEM_MEDIA || picture_item >= catalog.entry_count) return;
#if BIRD_DEVICE_FB_WIDTH < 720U
    if (picture_width > PICTURE_PANEL_WIDTH) y += (int)fit_panel_picture();
    else
#endif
    if (picture_width) {
        u32 *to = (u32 *)canvas + (u32)(y - MENU_TOP_BAR_Y) * RG34XX_FB_WIDTH +
                  (u32)BESIDE_X + (BESIDE_WIDTH - picture_width) / 2U;
        art_draw(to, RG34XX_FB_WIDTH, picture_blocks, picture_width, picture_height);
        y += (int)picture_height;
    } else {
        const char *system = catalog_system_name(catalog_entry_system(picture_item));
        u32 length = (u32)string_length(system);
        if (length > PICTURE_TEXT) length = PICTURE_TEXT;
        rectangle(BESIDE_X + 8, y, PICTURE_PANEL_WIDTH, 200, palette->well);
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
    struct launcher_palette palette;
    int x = FRAME_HOME_X - (int)((u32)(FRAME_HOME_X - FRAME_ASIDE_X) * open >> 9) * 2;
    int width = (int)((u32)BESIDE_WIDTH * open >> 9) * 2;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
    load_launcher_palette(&palette);
    show_canvas(FRAME_ASIDE_X, MENU_TOP_BAR_Y, x, MENU_TOP_BAR_WIDTH, MENU_TOP_BAR_H);
    show_canvas(FRAME_ASIDE_X, MENU_CONTENT_Y, x, MENU_TOP_BAR_WIDTH, MENU_CONTENT_H);
    rectangle(x + 3, MENU_CONTENT_Y + MENU_CONTENT_H, MENU_TOP_BAR_WIDTH - 3,
              MENU_SHADOW_H, palette.menu_shadow);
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
}

/* ---- behind the menu ---- */

/* Everything the closed menu leaves free, row by row, in one packed run. */
#define WALLPAPER_PIXELS (RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT - \
    MENU_TOP_BAR_WIDTH * (MENU_TOP_BAR_H + MENU_CONTENT_H + MENU_SHADOW_H))
static u32 wallpaper[WALLPAPER_PIXELS];
static int wallpaper_kept;
static u32 behind_width, behind_height; /* of the picture, decoded in canvas */

/* Between two colors, by 32nds. */
static inline u32 blend(u32 a, u32 b, u32 share) {
    u32 rb = ((a & 0xff00ffU) * (32U - share) + (b & 0xff00ffU) * share) >> 5;
    u32 g = ((a & 0xff00U) * (32U - share) + (b & 0xff00U) * share) >> 5;
    return (rb & 0xff00ffU) | (g & 0xff00U);
}

/* A row of the screen from the picture: it fills the screen, keeps its shape,
 * and is dark enough for the menu and the help line to stand out. */
static __attribute__((noinline)) void scale_behind(u32 *out, u32 y) {
    u32 line[PICTURE_MAX_WIDTH + 1U];
    const u32 *from;
    u32 across = (behind_width << 16) / RG34XX_FB_WIDTH;
    u32 step = (behind_height << 16) / RG34XX_FB_HEIGHT;
    u32 at, below;
    if (across < step) step = across;
    at = ((behind_height << 16) - step * RG34XX_FB_HEIGHT) / 2U + step * y;
    from = (const u32 *)canvas + (at >> 16) * behind_width;
    below = (at >> 16) + 1U < behind_height ? behind_width : 0U;
    UNROLLED(4)
    for (u32 x = 0U; x < behind_width; x++) {
        u32 c = blend(from[x], from[x + below], at >> 11 & 31U);
        line[x] = ((c & 0xff00ffU) * 3U >> 3 & 0xff00ffU) | ((c & 0xff00U) * 3U >> 3 & 0xff00U);
    }
    line[behind_width] = line[behind_width - 1U];
    at = ((behind_width << 16) - step * RG34XX_FB_WIDTH) / 2U;
    UNROLLED(4)
    for (u32 x = 0U; x < RG34XX_FB_WIDTH; x++, at += step)
        out[x] = blend(line[at >> 16], line[(at >> 16) + 1U], at >> 11 & 31U);
}

/* The two strips of the footer that are redrawn under changing text. */
static u64 *footer_strip(int y) {
    if ((y >= MENU_FOOTER_Y && y < MENU_NOTE2_TOP + MENU_STATUS_INK_H) ||
        (y >= MENU_HELP_TOP && y < MENU_HELP_TOP + MENU_STATUS_INK_H))
        return footer_background + (u32)(y - MENU_FOOTER_Y) * (MENU_TOP_BAR_WIDTH / 2U);
    return 0;
}

#define WALLPAPER_KEEP 0
#define WALLPAPER_RESTORE 1
#define WALLPAPER_PICTURE 2
static __attribute__((noinline)) void move_wallpaper(int what) {
    u64 line[RG34XX_FB_WIDTH / 2U];
    u64 *kept = (u64 *)wallpaper;
    for (int y = 0; y < (int)RG34XX_FB_HEIGHT; y++) {
        volatile u64 *row = (volatile u64 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE);
        u64 *strip = footer_strip(y);
        int covered = (y >= MENU_TOP_BAR_Y && y < MENU_TOP_BAR_Y + MENU_TOP_BAR_H) ||
                      (y >= MENU_CONTENT_Y && y < MENU_CONTENT_Y + MENU_CONTENT_H + MENU_SHADOW_H);
        if (what == WALLPAPER_PICTURE) scale_behind((u32 *)line, (u32)y);
        for (u32 x = 0U; x < RG34XX_FB_WIDTH / 2U; x++) {
            u32 middle = x - FRAME_HOME_X / 2U;
            if (middle < MENU_TOP_BAR_WIDTH / 2U) {
                if (covered) {
                    x += MENU_TOP_BAR_WIDTH / 2U - 1U;
                    continue;
                }
                if (strip) { /* there is text on the screen */
                    if (what == WALLPAPER_KEEP) *kept++ = strip[middle];
                    else strip[middle] = what == WALLPAPER_PICTURE ? line[x] : *kept++;
                    continue;
                }
            }
            if (what == WALLPAPER_KEEP) *kept++ = row[x];
            else row[x] = what == WALLPAPER_PICTURE ? line[x] : *kept++;
        }
    }
    if (what == WALLPAPER_KEEP) return;
    BIRD_PROFILE_RECTANGLE(0, 0, RG34XX_FB_WIDTH, MENU_TOP_BAR_Y);
}

static __attribute__((noinline, minsize)) void show_wallpaper(int what) {
    struct launcher_palette palette;
    load_launcher_palette(&palette);
    move_wallpaper(what);
    footer_background_captured = 1;
    note_above = 1U; /* both bands of a note are put back, long note or not */
    redraw_pending_status_region(&palette);
    redraw_help_region(&palette);
}

static void show_behind(void) { show_wallpaper(WALLPAPER_PICTURE); }

static void restore_wallpaper(void) {
    if (!behind) return;
    behind = 0;
    show_wallpaper(WALLPAPER_RESTORE);
}

static __attribute__((noinline, minsize)) void start_behind(void) {
    if (static_base_is_available()) return; /* its footer strips are not kept yet */
    if (!wallpaper_kept) {
        /* Without artwork the strips are filled with one color. */
        if (!footer_background_captured) {
            u32 fill = plain_footer_color();
            for (u32 i = 0U; i < sizeof(footer_background) / 8U; i++)
                footer_background[i] = (u64)fill << 32 | fill;
        }
        move_wallpaper(WALLPAPER_KEEP);
        wallpaper_kept = 1;
    }
    behind_width = picture_width;
    behind_height = picture_height;
    art_draw((u32 *)canvas, picture_width, picture_blocks, picture_width, picture_height);
    behind = 1;
    show_behind();
}

/* ---- small in the rows ---- */

static struct row_picture {
    u32 item; /* plus one, so that nothing read is 0 */
    u32 width, height;
    u32 pixel[ROW_PICTURE_WIDTH * ROW_PICTURE_HEIGHT];
} row_picture[MENU_PAGE_ROWS];

static void draw_row_picture(u32 item, u32 screen_row) {
    const struct row_picture *picture = &row_picture[screen_row];
    int y = MENU_CONTENT_Y + (int)screen_row * MENU_ROW_SPACING;
    int x, height = (int)picture->height, first;
    if (picture->item != item + 1U || !height) return;
    y += (MENU_ROW_H - height) / 2;
    x = MENU_ROW_LEFT + ROW_PICTURE_X + (ROW_PICTURE_WIDTH - (int)picture->width) / 2;
    BIRD_PROFILE_RECTANGLE(x, y, (int)picture->width, height);
    first = y;
    if (framebuffer_path == FRAMEBUFFER_PATH_RETURN) {
        if (!clip_return_rows(&y, &height)) return;
        first = first > return_y ? 0 : return_y - first;
    } else {
        first = 0;
    }
    for (int row = 0; row < height; row++) {
        const u32 *from = picture->pixel + (u32)(first + row) * picture->width;
        volatile u32 *to = (volatile u32 *)(fb + (u64)(u32)(y + row) * RG34XX_FB_STRIDE) + x;
        UNROLLED(8)
        for (u32 i = 0U; i < picture->width; i++) to[i] = from[i];
    }
}

/* The first row on the screen that still waits for its picture. */
static __attribute__((noinline, minsize)) u32 row_without_picture(void) {
    u32 first = viewport_first(view, selection), count = current_count();
    for (u32 row = 0U; row < MENU_PAGE_ROWS && first + row < count; row++)
        if (row_picture[row].item != item_on_row(first + row) + 1U) return row;
    return MENU_PAGE_ROWS;
}

/* One row for each turn of the loop, so a press never waits for a page. */
static __attribute__((noinline, minsize)) void read_row_picture(u32 row) {
    u32 small[(PICTURE_MAX_WIDTH / 4U) * (PICTURE_MAX_HEIGHT / 4U)];
    struct row_picture *picture = &row_picture[row];
    const struct art_entry *entry;
    u32 item, from_width, from_height;
    if (row >= MENU_PAGE_ROWS) return;
    item = item_on_row(viewport_first(view, selection) + row);
    picture->item = item + 1U;
    picture->width = picture->height = 0U;
    entry = entry_of_game(item);
    if (!entry || !entry->width || !entry->height) return;
    from_width = art_small(entry->width);
    from_height = art_small(entry->height);
    if (read_exact(art_pix_fd, picture_blocks, art_bytes(from_width, from_height),
                   art_offset(entry, 1)) < 0)
        return;
    art_draw(small, from_width, picture_blocks, from_width, from_height);
    picture->width = ROW_PICTURE_WIDTH;
    picture->height = (ROW_PICTURE_WIDTH * from_height + from_width / 2U) / from_width;
    if (picture->height > ROW_PICTURE_HEIGHT) {
        picture->height = ROW_PICTURE_HEIGHT;
        picture->width = (ROW_PICTURE_HEIGHT * from_width + from_height / 2U) / from_height;
    }
    if (!picture->width) picture->width = 1U;
    if (!picture->height) picture->height = 1U;
    /* Each pixel is the mean of what it covers. */
    for (u32 y = 0U; y < picture->height; y++)
        for (u32 x = 0U; x < picture->width; x++) {
            u32 y0 = y * from_height / picture->height, y1 = (y + 1U) * from_height / picture->height;
            u32 x0 = x * from_width / picture->width, x1 = (x + 1U) * from_width / picture->width;
            u32 red = 0U, green = 0U, blue = 0U, count;
            if (y1 == y0) y1++;
            if (x1 == x0) x1++;
            count = (y1 - y0) * (x1 - x0);
            for (u32 v = y0; v < y1; v++)
                for (u32 u = x0; u < x1; u++) {
                    u32 c = small[v * from_width + u];
                    red += c >> 16 & 255U;
                    green += c >> 8 & 255U;
                    blue += c & 255U;
                }
            picture->pixel[y * picture->width + x] =
                red / count << 16 | green / count << 8 | blue / count;
        }
    draw_row_picture(item, row);
}

/* ---- a short clip in the panel ---- */

#define CLIP_REST_MS 1000U  /* the highlight rests this long on a game first */
#define CLIP_MAGIC 0x31504c4344524942ULL /* "BIRDCLP1" */
struct clip_head { u64 magic; u16 width, height, fps, frames; };
static int clip_fd = -1;
static u32 clip_item = PICTURE_NOT_READ; /* the game last looked at */
static u32 clip_frame, clip_frames, clip_frame_ms;
static u64 clip_due_ms;

static __attribute__((noinline, minsize)) void clip_stop(void) {
    if (clip_fd >= 0) sys_close(clip_fd);
    clip_fd = -1;
    clip_item = PICTURE_NOT_READ;
    clip_due_ms = 0U;
}

/* Only beside the list, and only for the game whose picture is up. */
static __attribute__((noinline, minsize)) int clip_wanted(void) {
    if (!clips_on || pictures_mode != PICTURES_BESIDE || beside != BESIDE_OPEN ||
        !storage_ready || !view_takes_pictures() || picture_item >= ITEM_MEDIA ||
        picture_item >= catalog.entry_count || selected_game() != picture_item) {
        if (clip_item != PICTURE_NOT_READ) clip_stop();
        return 0;
    }
    if (clip_item != PICTURE_NOT_READ && clip_item != picture_item) clip_stop();
    return clip_item != picture_item || clip_fd >= 0 || clip_due_ms != 0U;
}

static __attribute__((noinline, minsize)) int read_clip_frame(u32 width, u32 height) {
    u32 bytes = art_bytes(width, height);
    return read_exact(clip_fd, picture_blocks, bytes, ART_UNIT + (u64)clip_frame * bytes) == 0;
}

/* The first frame takes the picture's place, with the name below it. */
static __attribute__((noinline, minsize)) void open_clip(void) {
    static const char digits[] = "0123456789abcdef";
    struct clip_head head;
    char name[sizeof("clips/") + 16U + sizeof(".clp")], *at = name;
    u64 game = art_hash(catalog_entry_path(picture_item));
    clip_item = picture_item;
    clip_due_ms = 0U;
    for (const char *from = "clips/"; *from;) *at++ = *from++;
    for (int shift = 60; shift >= 0; shift -= 4) *at++ = digits[game >> shift & 15U];
    for (const char *from = ".clp"; (*at = *from++);) at++;
    clip_fd = open_art_file("", name);
    if (clip_fd < 0) return;
    clip_frame = 0U;
    if (read_exact(clip_fd, &head, sizeof(head), 0U) < 0 || head.magic != CLIP_MAGIC ||
        !head.width || head.width > PICTURE_MAX_WIDTH || (head.width & 3U) ||
        !head.height || head.height > PICTURE_MAX_HEIGHT || (head.height & 3U) ||
        !head.fps || head.fps > 30U || head.frames < 2U ||
        !read_clip_frame(head.width, head.height)) {
        sys_close(clip_fd);
        clip_fd = -1;
        return;
    }
    clip_frames = head.frames;
    clip_frame_ms = 1000U / head.fps;
    picture_width = head.width;
    picture_height = head.height;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    show_panel();
    framebuffer_barrier();
    clip_due_ms = boot_ms() + clip_frame_ms;
}

static __attribute__((noinline, minsize)) void next_clip_frame(void) {
#if BIRD_DEVICE_FB_WIDTH < 720U
    u32 width = picture_width > PICTURE_PANEL_WIDTH ? PICTURE_PANEL_WIDTH : picture_width;
    u32 x = (u32)BESIDE_X + (BESIDE_WIDTH - width) / 2U, height = picture_height;
#else
    u32 x = (u32)BESIDE_X + (BESIDE_WIDTH - picture_width) / 2U;
#endif
    if (++clip_frame == clip_frames) clip_frame = 0U;
    if (!read_clip_frame(picture_width, picture_height)) {
        sys_close(clip_fd);
        clip_fd = -1;
        clip_due_ms = 0U;
        return;
    }
#if BIRD_DEVICE_FB_WIDTH < 720U
    if (width < picture_width)
        height = fit_panel_picture();
    else
#endif
        art_draw((u32 *)canvas + (u32)(PICTURE_TOP - MENU_TOP_BAR_Y) * RG34XX_FB_WIDTH + x,
                 RG34XX_FB_WIDTH, picture_blocks, picture_width, picture_height);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
#if BIRD_DEVICE_FB_WIDTH < 720U
    show_canvas((int)x, PICTURE_TOP, (int)x, (int)width, (int)height);
#else
    show_canvas((int)x, PICTURE_TOP, (int)x, (int)picture_width, (int)picture_height);
#endif
    framebuffer_barrier();
    clip_due_ms += clip_frame_ms;
}

static __attribute__((noinline, minsize)) u64 clip_poll_timeout(u64 timeout_ms) {
    u64 now, wait;
    if (!clip_wanted()) return timeout_ms;
    now = boot_ms();
    if (clip_item != picture_item && !clip_due_ms) clip_due_ms = now + CLIP_REST_MS;
    wait = clip_due_ms > now ? clip_due_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static __attribute__((noinline, minsize)) int service_clip(long poll_result) {
    u64 now;
    if (poll_result != 0 || !clip_wanted()) return 0;
    now = boot_ms();
    if (!clip_due_ms || now < clip_due_ms) return 0;
    if (clip_fd < 0) open_clip();
    else {
        /* Never catch up: a late frame moves the ones after it. */
        if (now > clip_due_ms + clip_frame_ms) clip_due_ms = now;
        next_clip_frame();
    }
    return 1;
}

/* ---- together ---- */

static __attribute__((noinline, minsize)) void forget_pictures(void) {
    picture_item = picture_rest_item = PICTURE_NOT_READ;
    for (u32 row = 0U; row < MENU_PAGE_ROWS; row++) row_picture[row].item = 0U;
}

static __attribute__((noinline, minsize)) void leave_pictures(void) {
    clip_stop();
    if (!beside && !behind && !current_art) return;
    close_beside();
    restore_wallpaper();
    picture_item = PICTURE_NOT_READ;
    close_art();
    discard_pages(canvas, sizeof(canvas));
}


static int picture_wanted(void) {
    LOOK(if (LOOK_PICTURES) return LOOK_PICTURES == 1 && selected_game() != picture_item;)
    return pictures_mode == PICTURES_ROWS ? row_without_picture() < MENU_PAGE_ROWS
                                          : selected_game() != picture_item;
}

/* After a game or an app the menu comes back with the panel open, as it was.
 * Pictures follow as soon as the start-up work is done. */
static __attribute__((noinline, minsize)) void restore_pictures(void) {
    if (!view_takes_pictures()) return;
    if (!LOOK_PICTURES && pictures_mode == PICTURES_BESIDE) {
        beside = BESIDE_OPEN;
        frame_x = FRAME_ASIDE_X;
    }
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
        if (!picture_wanted()) {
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
        !picture_wanted() || selected_game() != picture_rest_item ||
        boot_ms() < picture_due_ms)
        return 0;
#ifdef BIRD_LOOK
    if (LOOK_DRAWS) {
        read_picture(picture_rest_item);
        (void)look_frame();
        return 1;
    }
#endif
    if (pictures_mode == PICTURES_ROWS) {
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
        read_row_picture(row_without_picture());
        framebuffer_barrier();
        return 1;
    }
    read_picture(picture_rest_item);
    if (pictures_mode == PICTURES_BEHIND) {
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
        if (picture_width) start_behind();
        else restore_wallpaper();
        framebuffer_barrier();
    } else if (beside) {
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
        show_panel();
        framebuffer_barrier();
    } else if (picture_width) {
        start_slide();
    }
    return 1;
}
