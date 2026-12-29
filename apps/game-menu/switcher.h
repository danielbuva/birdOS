// SPDX-License-Identifier: GPL-2.0-or-later
/* The quick switcher: a second tap on Menu turns the in-game menu into the games
 * played before this one, with the game it was made over and the music that
 * plays on as cards of their own, which the D-pad closes (docs/GAME_SWITCH.md,
 * A double tap). Part of game-menu.c. Which earlier games, and every reason to
 * offer none, are bird-scope's (tools/system/bird-switch.h); the switch itself
 * is the one Menu + Select makes. */
#include "../scraper/bird-art.h"
#include <drm/drm.h>
#include <math.h>
#include <sys/ioctl.h>
#include <sys/stat.h>

#define TWICE_MS 300 /* a tap on Menu this soon after it opened is the second one */
#define REST_MS 250  /* on a game this long, it starts to be read */
#define SWITCH_MAX 35
/* Cards side by side, as a phone's switcher has them. The middle one is this
 * big at most, its neighbours two thirds of it, half off the screen. */
#define CARD_W 336
#define CARD_H 272
#define APART 300     /* from one card's middle to the next */
#define SIDE_SCALE .66f
#define SETTLE_MS 45  /* the row covers two thirds of what is left in this long */
#define GIVE .16f     /* past an end, in cards */
#define ENTER_MS 130
#define AWAY_MS 140   /* a closed card leaves at the top */

#ifndef SCREEN_CARD
#define SCREEN_CARD "/dev/dri/card1" /* the display, as in tools/system/bird-screen.h; card0 is the GPU */
#endif
#ifndef GROW_MS
#define GROW_MS 150   /* the chosen card to the whole screen, while its game opens */
#endif
#define HOLD_MS 1000  /* the grown card waits this long for its game to be told to end */
#define RUN_DIR (getenv("KIT_RUN") ? getenv("KIT_RUN") : "/run/bird")
#define SCOPE (getenv("MENU_SCOPE") ? getenv("MENU_SCOPE") : "/usr/bin/bird-scope")
#define ART_DIR (getenv("MENU_ART") ? getenv("MENU_ART") : "/storage/bird-data/Bird/app-files/scraper")

/* The cards, from the left: what is open now, then the games played before. */
enum { CARD_MUSIC, CARD_NOW, CARD_PAST };
static struct other {
    int kind;
    const char *name, *path; /* music's name is its song */
    uint32_t *picture; /* decoded when it first comes near, NULL with looked: it has none */
    int w, h;
    bool looked;
} others[SWITCH_MAX + 2];
static char other_text[16384];
static int other_count, other_at;
static const char *front; /* the running game's invocation, as bird-scope named it */

/* The clock that can't be set, and counts sleep. */
static long long boot_time_ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return (long long)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

/* bird-fixed-controls heard the second tap before this program had the buttons.
 * An old word means nothing: that menu never opened. */
static bool told_twice(void)
{
    char path[256], text[32] = "";
    snprintf(path, sizeof(path), "%s/menu-twice", RUN_DIR);
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return false;
    ssize_t n = read(fd, text, sizeof(text) - 1);
    close(fd);
    unlink(path);
    long long age = boot_time_ms() - atoll(text);
    return n > 0 && age >= 0 && age <= 2000;
}

static pid_t run_scope(const char *what, const char *path, int out)
{
    extern char **environ;
    char *const arguments[] = { (char *)"bird-scope", (char *)what, (char *)path, NULL };
    posix_spawn_file_actions_t files;
    pid_t pid = -1;
    if (posix_spawn_file_actions_init(&files))
        return -1;
    if (out >= 0)
        posix_spawn_file_actions_adddup2(&files, out, 1);
    /* The host waits for its socket to close, so nobody else may hold it. */
    posix_spawn_file_actions_addclosefrom_np(&files, 3);
    if (posix_spawn(&pid, SCOPE, &files, NULL, arguments, environ))
        pid = -1;
    posix_spawn_file_actions_destroy(&files);
    return pid;
}

/* False: there is no earlier game, or none may be asked for. */
static bool read_games(void)
{
    int ends[2], status;
    size_t used = 0;
    ssize_t n;
    if (pipe2(ends, O_CLOEXEC))
        return false;
    pid_t pid = run_scope("switch-list", NULL, ends[1]);
    close(ends[1]);
    while (pid > 0 && used + 1 < sizeof(other_text) &&
           ((n = read(ends[0], other_text + used, sizeof(other_text) - 1 - used)) > 0 || (n < 0 && errno == EINTR)))
        used += n > 0 ? (size_t)n : 0;
    close(ends[0]);
    if (pid <= 0 || waitpid(pid, &status, 0) != pid || status)
        return false;
    other_text[used] = 0;
    char *first = strchr(other_text, '\n');
    if (!first)
        return false;
    *first = 0;
    front = other_text;
    for (char *line = first + 1, *end; other_count < SWITCH_MAX + 2 && (end = strchr(line, '\n')); line = end + 1) {
        *end = 0;
        char *tab = strchr(line, '\t');
        if (!tab || tab[1] != '/')
            continue;
        *tab = 0;
        size_t cut = strcspn(line, "([");
        if (cut) /* "(USA)" and the like only take room, unless they are all there is */
            line[cut] = 0;
        for (size_t l = strlen(line); l && line[l - 1] == ' '; l--)
            line[l - 1] = 0;
        others[other_count++] = (struct other){ .kind = CARD_PAST, .name = line, .path = tab + 1 };
    }
    return other_count > 2;
}

/* The row of cards, resting on the last game played. Without one it rests on the
 * music, which only this switcher can close. False: neither, so the tap closes
 * the menu as it always did. */
static bool read_cards(void)
{
    char file[256];
    snprintf(file, sizeof(file), "%s/game-switch", RUN_DIR);
    music_read();
    other_count = 2; /* the places of the two open things */
    front = "";
    bool past = read_games();
    if (!past && !(music.on && !access(file, F_OK)))
        return false;
    if (!past)
        other_count = 2;
    int first = 2;
    if (*game)
        others[--first] = (struct other){ .kind = CARD_NOW, .name = name, .path = game };
    if (music.on)
        others[--first] = (struct other){ .kind = CARD_MUSIC, .name = music.title, .path = "" };
    other_count -= first;
    memmove(others, others + first, (size_t)other_count * sizeof(*others));
    other_at = past ? 2 - first : 0;
    return true;
}

/* The scraper's picture of a game, decoded once. Without that app these are two
 * files that aren't there. */
static void look_for_art(struct other *o)
{
    const char *path = o->path;
    if (o->looked)
        return;
    o->looked = true;
    char file[512], system[32];
    const char *root = getenv("MENU_ROMS") ? getenv("MENU_ROMS") : "/storage/roms";
    size_t skip = strlen(root), length;
    if (strncmp(path, root, skip) || path[skip] != '/')
        return;
    length = strcspn(path + skip + 1, "/");
    if (!length || length >= sizeof(system) || !path[skip + 1 + length])
        return;
    memcpy(system, path + skip + 1, length);
    system[length] = 0;

    /* Two tables in turns; the newest whole one counts. */
    void *table = NULL;
    uint64_t serial = 0;
    for (int i = 0; i < 2; i++) {
        snprintf(file, sizeof(file), "%s/%s%s", ART_DIR, system, i ? ".b" : ".a");
        int fd = open(file, O_RDONLY | O_CLOEXEC);
        struct stat st;
        void *one = NULL;
        if (fd >= 0 && !fstat(fd, &st) && st.st_size > 0 &&
            st.st_size <= (off_t)(sizeof(struct art_head) + ART_MAX_ENTRIES * sizeof(struct art_entry)) &&
            (one = malloc((size_t)st.st_size)) && read(fd, one, (size_t)st.st_size) == st.st_size &&
            art_check(one, (art_u64)st.st_size) > serial) {
            serial = art_check(one, (art_u64)st.st_size);
            free(table);
            table = one;
            one = NULL;
        }
        free(one);
        if (fd >= 0)
            close(fd);
    }
    const struct art_entry *entry = table ? art_find(table, art_hash(path)) : NULL;
    if (entry && entry->width && entry->height && entry->width <= ART_WIDTH && entry->height <= ART_HEIGHT) {
        art_u32 w = entry->width, h = entry->height;
        size_t bytes = art_bytes(w, h);
        void *blocks = malloc(bytes);
        uint32_t *picture = malloc((size_t)w * h * 4);
        snprintf(file, sizeof(file), "%s/%s.pix", ART_DIR, system);
        int fd = open(file, O_RDONLY | O_CLOEXEC);
        if (blocks && picture && fd >= 0 && pread(fd, blocks, bytes, (off_t)art_offset(entry, false)) == (ssize_t)bytes) {
            art_draw(picture, w, blocks, w, h);
            o->picture = picture;
            o->w = (int)w;
            o->h = (int)h;
            picture = NULL;
        }
        if (fd >= 0)
            close(fd);
        free(picture);
        free(blocks);
    }
    free(table);
}

/* The console's name is its folder below the games, as the menu lists it. It
 * tells two games of one name apart. */
static void console_of(const char *path, char *name, size_t size)
{
    const char *root = getenv("MENU_ROMS") ? getenv("MENU_ROMS") : "/storage/roms";
    size_t skip = strlen(root);
    *name = 0;
    if (strncmp(path, root, skip) || path[skip] != '/')
        return;
    snprintf(name, size, "%.*s", (int)strcspn(path + skip + 1, "/"), path + skip + 1);
    capitals(name);
}

/* A picture stretched to a rectangle, cut to another. Blends the four pixels
 * around each point: a picture that only takes the nearest one crawls as it moves. */
static void stretch(const uint32_t *from, int fw, int fh, float x, float y, float w, float h,
                    const struct box *clip)
{
    int left = (int)lroundf(x), top_y = (int)lroundf(y), width = (int)lroundf(w), height = (int)lroundf(h);
    int x0 = left > clip->x ? left : clip->x, x1 = left + width < clip->x + clip->w ? left + width : clip->x + clip->w;
    int y0 = top_y > clip->y ? top_y : clip->y, y1 = top_y + height < clip->y + clip->h ? top_y + height : clip->y + clip->h;
    if (width < 2 || height < 2 || x0 >= x1 || y0 >= y1)
        return;
    uint32_t dx = (uint32_t)(((uint64_t)(fw - 1) << 16) / (uint32_t)(width - 1));
    uint32_t dy = (uint32_t)(((uint64_t)(fh - 1) << 16) / (uint32_t)(height - 1));
    for (int row = y0; row < y1; row++) {
        uint32_t v = (uint32_t)(row - top_y) * dy, down = v >> 8 & 0xff;
        const uint32_t *a = from + (v >> 16) * fw;
        const uint32_t *c = (int)(v >> 16) + 1 < fh ? a + fw : a;
        uint32_t *to = kit_canvas() + row * KIT_W + x0, u = (uint32_t)(x0 - left) * dx;
        for (int col = x0; col < x1; col++, u += dx) {
            uint32_t i = u >> 16, along = u >> 8 & 0xff, j = (int)i + 1 < fw ? i + 1 : i;
#define BLEND(p, q, t) ((((p & 0xff00ff) * (256 - t) + (q & 0xff00ff) * t) >> 8 & 0xff00ff) | \
                        (((p & 0xff00) * (256 - t) + (q & 0xff00) * t) >> 8 & 0xff00))
            uint32_t upper = BLEND(a[i], a[j], along), lower = BLEND(c[i], c[j], along);
            *to++ = 0xff000000u | BLEND(upper, lower, down);
#undef BLEND
        }
    }
}

/* One card around a point: the game's picture, or its name on a tile. */
static void card(struct other *o, float middle, float centre_y, float scale, const struct box *clip)
{
    float w = CARD_W * scale, h = CARD_H * scale;
    if (middle + w / 2 <= clip->x || middle - w / 2 >= clip->x + clip->w)
        return;
    look_for_art(o);
    if (o->picture) {
        float fit = w / o->w < h / o->h ? w / o->w : h / o->h;
        stretch(o->picture, o->w, o->h, middle - o->w * fit / 2, centre_y - o->h * fit / 2,
                o->w * fit, o->h * fit, clip);
        return;
    }
    uint32_t tile[4] = { KIT_PANEL, KIT_PANEL, KIT_PANEL, KIT_PANEL };
    const char *words = o->kind == CARD_MUSIC ? kit_word("MUSIC") : o->name;
    stretch(tile, 2, 2, middle - w / 2, centre_y - h / 2, w, h, clip);
    int size = scale > .85f ? 3 : 2, width = kit_text_width(words, size), room = (int)w - 24;
    if (width <= room)
        kit_text((int)middle - width / 2, (int)centre_y - 4 * size, size, KIT_TEXT, words);
    else if (middle - w / 2 >= clip->x && middle + w / 2 <= clip->x + clip->w)
        kit_text_wrap((int)(middle - w / 2) + 12, (int)centre_y - 40, room, size, KIT_TEXT, words);
}

static struct box switcher_box(void)
{
    struct box b = { 0, 0, KIT_W, 2 * kit_look.border + 4 * GAP + CARD_H + 52 + FOOT };
    b.y = (KIT_H - b.h) / 2;
    return b;
}

static struct other away; /* a card that was closed, on its way out */

/* The row at a position counted in cards, with `zoom` for its arrival, and how
 * far a closed card has gone, 1 or more: there is none. */
static void draw_switcher(float position, float zoom, float gone_up)
{
    struct box b = switcher_box(), inside = b;
    int edge = kit_look.border;
    inside.y += edge;
    inside.h -= 2 * edge;
    float centre_y = inside.y + GAP + CARD_H / 2.f;
    struct box cards = { 0, inside.y, KIT_W, GAP + CARD_H };
    seen = b;
    kit_fill(b.x, b.y, b.w, b.h, kit_look.edge);
    kit_fill(inside.x, inside.y, inside.w, inside.h, KIT_BACK);
    /* The far ones first: the middle one lies over its neighbours. */
    int near = (int)lroundf(position);
    for (int away = 2; away >= 0; away--)
        for (int side = -1; side <= 1; side += 2) {
            int i = near + side * away;
            if (i < 0 || i >= other_count || (!away && side > 0))
                continue;
            float from = i - position, part = fabsf(from) > 1 ? 1 : fabsf(from);
            card(others + i, KIT_W / 2.f + from * APART * zoom, centre_y,
                 (1 - (1 - SIDE_SCALE) * part) * zoom, &cards);
        }
    if (gone_up < 1) /* it gathers speed and leaves over the top edge */
        card(&away, KIT_W / 2.f, centre_y - gone_up * gone_up * (CARD_H + GAP), 1, &cards);
    char under[32];
    const struct other *o = others + other_at;
    int words = (int)centre_y + CARD_H / 2 + GAP, width = kit_text_width(o->name, 3), room = KIT_W - 40;
    kit_text_cut(width < room ? KIT_W / 2 - width / 2 : 20, words, room, 3, KIT_TEXT, o->name);
    if (o->kind == CARD_PAST)
        console_of(o->path, under, sizeof(under));
    else
        snprintf(under, sizeof(under), "%s", kit_word(o->kind == CARD_NOW ? "THIS GAME" :
                                                      music.paused ? "PAUSED" : "NOW PLAYING"));
    kit_text(KIT_W / 2 - kit_text_width(under, 2) / 2, words + 32, 2, KIT_QUIET, under);
    /* What is open now can be closed. The D-pad's mark is two letters wide, its name four. */
    const char *help = kit_word("A SELECT   B BACK"), *close_help = o->kind == CARD_PAST ? "" : kit_word("DPAD UP CLOSE");
    int help_width = kit_hint_width(help), close_width = kit_hint_width(close_help);
    int more = *close_help ? 36 + close_width : 0;
    int x = (KIT_W - help_width - more) / 2, y = b.y + b.h - edge - FOOT + 5;
    kit_hint_center(x, help_width, y, KIT_QUIET, KIT_BACK, help);
    if (more)
        kit_hint_center(x + help_width + 36, close_width, y, KIT_QUIET, KIT_BACK, close_help);
    kit_changed(b.x, b.y, b.w, b.h);
}

/* Copying begins as the panel begins a picture and is quicker than the panel, so
 * no line of it is seen half moved. Where that can't be asked, the clock paces. */
static int screen_card = -1;

static bool next_picture(void)
{
    union drm_wait_vblank wait = { .request = { .type = _DRM_VBLANK_RELATIVE, .sequence = 1 } };
    return screen_card >= 0 && !ioctl(screen_card, DRM_IOCTL_WAIT_VBLANK, &wait);
}

/* The choice goes where the chord's own program looks for it, and that program is
 * started the one way it has: Menu held and Select tapped, which bird-fixed-controls
 * hears outside the game's group of programs. A choice whose keys could not be
 * written is taken back. True: it is on its way. */
static bool switch_to(const char *path)
{
    static const struct { int code, value; } keys[] = {
        { BTN_MODE, 0 }, { BTN_SELECT, 0 },
        { BTN_MODE, 1 }, { BTN_SELECT, 1 }, { BTN_SELECT, 0 }, { BTN_MODE, 0 },
    };
    char file[256], temp[264];
    snprintf(file, sizeof(file), "%s/switch-pick", RUN_DIR);
    snprintf(temp, sizeof(temp), "%s.new", file);
    FILE *f = fopen(temp, "we");
    if (!f)
        return false;
    bool ok = fprintf(f, "%s\n%lld\n%s\n", front, boot_time_ms(), path) > 0;
    if (fclose(f) || !ok || rename(temp, file)) {
        unlink(temp);
        return false;
    }
    const char *test = getenv("MENU_KEYS");
    int fd = open(test ? test : "/dev/input/event4", O_WRONLY | O_CLOEXEC);
    ok = fd >= 0;
    for (size_t i = 0; ok && i < sizeof(keys) / sizeof(*keys); i++) {
        struct input_event e[2] = {
            { .type = EV_KEY, .code = (uint16_t)keys[i].code, .value = keys[i].value },
            { .type = EV_SYN, .code = SYN_REPORT },
        };
        ok = write(fd, e, sizeof(e)) == sizeof(e);
    }
    if (fd >= 0)
        close(fd);
    if (!ok)
        unlink(file);
    return ok;
}

/* While the card grows, the word to end ends this program where it stands: the
 * host waits for it, and there is nothing left to put away. */
static void leave(int number)
{
    (void)number;
    go_on(); /* a game that was stopped for this menu */
    _exit(0);
}

/* The chosen card fills the screen while its game opens. The host waits for this
 * program when the game is told to end, so that word stops the movement at once. */
static void grow(void)
{
    struct other *o = others + other_at;
    struct box b = switcher_box(), screen = whole;
    float from_y = b.y + kit_look.border + GAP + CARD_H / 2.f;
    float fw = o->picture ? o->w : CARD_W, fh = o->picture ? o->h : CARD_H;
    float small = CARD_W / fw < CARD_H / fh ? CARD_W / fw : CARD_H / fh;
    float large = KIT_W / fw < KIT_H / fh ? KIT_W / fw : KIT_H / fh;
    int64_t start = kit_now();
    seen = screen;
    signal(SIGTERM, leave);
    signal(SIGINT, leave);
    signal(SIGHUP, leave);
    for (float t = 0; GROW_MS > 0 && t < 1 && !gone;) {
        t = (kit_now() - start) / (float)(GROW_MS ? GROW_MS : 1);
        t = t > 1 ? 1 : t;
        float eased = t * (2 - t), scale = small + (large - small) * eased;
        float centre_y = from_y + (KIT_H / 2.f - from_y) * eased;
        kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
        if (o->picture)
            stretch(o->picture, o->w, o->h, KIT_W / 2.f - fw * scale / 2, centre_y - fh * scale / 2,
                    fw * scale, fh * scale, &screen);
        else
            card(o, KIT_W / 2.f, centre_y, scale, &screen);
        kit_changed(0, 0, KIT_W, KIT_H);
        bool paced = next_picture();
        kit_show();
        alarm(10);
        /* Buttons mean nothing now; only a host that is gone does. */
        struct kit_event e;
        while ((e = kit_wait(paced ? 0 : 16)).type != KIT_TIME && e.type != KIT_QUIT && !gone)
            paced = true;
    }
    /* Closing before the game is told to end would show the old game again. So
     * the last picture stays until that word ends this program. One that never
     * comes is a switch that didn't happen: the game then goes on. */
    for (int64_t until = kit_now() + HOLD_MS, left; GROW_MS > 0 && !gone && (left = until - kit_now()) > 0;) {
        alarm(10);
        if (kit_wait((int)left).type == KIT_QUIT)
            break;
    }
}

/* The choice, asked for at once: the card grows while the game ends, so nothing
 * waits for the movement. False: it could not be asked, and the game goes on. */
static bool go_to(const char *path)
{
    int codes[KIT_BUTTONS], held_down = kit_ungrab(codes, KIT_BUTTONS); /* so the keys are heard */
    if (!switch_to(path)) {
        press_again(codes, held_down); /* what is held is the game's */
        return false;
    }
    say("leaving", ""); /* a host that looks only now and then looks often */
    grow();
    return true;
}

/* The music stops at once. Its card flies out and the row closes over the gap.
 * False: no card is left. */
static bool close_music(float *position)
{
    int at = other_at;
    bird_music_tell("stop");
    away = others[at];
    other_count--;
    memmove(others + at, others + at + 1, (size_t)(other_count - at) * sizeof(*others));
    if (at < other_count)
        *position = at - 1; /* the one on the right comes to the middle */
    else {
        other_at = at - 1;
        *position = at;
    }
    return other_count > 0;
}

/* From the second tap until a choice. True: another game is on its way. */
static bool switcher(bool *quit)
{
    bool chosen = false;
    bool warm = true;
    float position = 0, give = 0;
    int64_t entered = kit_now(), last = entered, closed = entered - AWAY_MS;
    const char *test = getenv("MENU_CARD");
    screen_card = open(test ? test : SCREEN_CARD, O_RDWR | O_CLOEXEC);
    while (!gone) {
        int64_t now = kit_now();
        float passed = (float)(now - last), in = (now - entered) / (float)ENTER_MS;
        float up = (now - closed) / (float)AWAY_MS;
        float keep = expf(-(passed < 1 ? 16 : passed > 50 ? 50 : passed) / SETTLE_MS);
        float target = other_at + give;
        last = now;
        position = target + (position - target) * keep;
        give *= keep;
        in = in > 1 ? 1 : in;
        bool moving = in < 1 || up < 1 || fabsf(position - other_at) > .004f || fabsf(give) > .004f;
        if (!moving) {
            position = other_at;
            give = 0;
        }
        /* It arrives from a little too large, as if the game stepped back. */
        draw_switcher(position, 1 + .25f * (1 - in) * (1 - in), up);
        bool paced = moving && next_picture();
        kit_show();
        alarm(0);
        struct kit_event e = kit_wait(moving ? paced ? 0 : 16 : warm ? REST_MS : -1);
        alarm(10);
        if (!moving)
            last = kit_now(); /* the wait was rest, not movement */
        if (e.type == KIT_QUIT)
            break;
        if (e.type == KIT_TIME && !moving && warm && others[other_at].kind != CARD_PAST)
            warm = false;
        if (e.type == KIT_TIME && !moving && warm) { /* rested on it: it starts to arrive */
            pid_t pid = run_scope("switch-warm", others[other_at].path, -1);
            int status;
            if (pid > 0)
                waitpid(pid, &status, 0);
            warm = false;
        }
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        if (kit_held(KIT_SELECT) && kit_held(KIT_START)) {
            *quit = true;
            break;
        }
        int by = e.code == KIT_LEFT || e.code == KIT_STICK_LEFT ? -1 :
                 e.code == KIT_RIGHT || e.code == KIT_STICK_RIGHT ? 1 : 0;
        if (by) {
            if (other_at + by >= 0 && other_at + by < other_count) {
                other_at += by;
                warm = true;
            } else if (e.type == KIT_PRESS)
                give = by * GIVE; /* it gives, and settles back */
        } else if (e.type == KIT_PRESS && e.code == KIT_A && others[other_at].kind == CARD_MUSIC) {
            bird_music_tell("toggle");
            music.paused = !music.paused;
        } else if (e.type == KIT_PRESS && e.code == KIT_A) {
            /* The game under this menu is only gone back to. */
            chosen = others[other_at].kind == CARD_PAST && go_to(others[other_at].path);
            break;
        } else if (e.type == KIT_PRESS && (e.code == KIT_UP || e.code == KIT_STICK_UP) &&
                   others[other_at].kind == CARD_NOW) {
            *quit = true; /* as QUIT GAME leaves it, save and all */
            break;
        } else if (e.type == KIT_PRESS && (e.code == KIT_UP || e.code == KIT_STICK_UP) &&
                   others[other_at].kind == CARD_MUSIC) {
            if (!close_music(&position))
                break;
            closed = last = kit_now();
            warm = true;
        } else if (e.type == KIT_PRESS && (e.code == KIT_B || e.code == KIT_MENU))
            break;
    }
    if (screen_card >= 0)
        close(screen_card);
    return chosen;
}
