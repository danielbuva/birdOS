// SPDX-License-Identifier: GPL-2.0-or-later
/* The quick switcher: a second tap on Menu turns the in-game menu into the games
 * played before this one (docs/GAME_SWITCH.md, A double tap). Part of
 * game-menu.c. Which games, and every reason to offer none, are bird-scope's
 * (tools/system/bird-switch.h); the switch itself is the one Menu + Select makes. */
#include "../scraper/bird-art.h"
#include <sys/stat.h>

#define TWICE_MS 300 /* a tap on Menu this soon after it opened is the second one */
#define REST_MS 250  /* on a game this long, it starts to be read */
#define SWITCH_MAX 35
#define SWITCHER_W 680
#define SIDE_W 72  /* the small picture of a neighbour */
#define SIDE_H 68
#define TILE_W 288 /* a game without a picture */
#define TILE_H 216

#define RUN_DIR (getenv("KIT_RUN") ? getenv("KIT_RUN") : "/run/bird")
#define SCOPE (getenv("MENU_SCOPE") ? getenv("MENU_SCOPE") : "/usr/bin/bird-scope")
#define ART_DIR (getenv("MENU_ART") ? getenv("MENU_ART") : "/storage/bird-data/Bird/app-files/scraper")

static struct other { char *name, *path; } others[SWITCH_MAX];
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

/* False: there is nothing to switch to, or it may not be asked. */
static bool read_others(void)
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
    other_count = 0;
    char *first = strchr(other_text, '\n');
    if (!first)
        return false;
    *first = 0;
    front = other_text;
    for (char *line = first + 1, *end; other_count < SWITCH_MAX && (end = strchr(line, '\n')); line = end + 1) {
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
        others[other_count++] = (struct other){ line, tab + 1 };
    }
    other_at = 0;
    return other_count > 0;
}

/* The scraper's picture of a game, decoded into the menu's own picture. False:
 * it has none. Without that app these are two files that aren't there. */
static bool draw_art(const char *path, bool small, int middle, int top_y)
{
    char file[512], system[32];
    const char *root = getenv("MENU_ROMS") ? getenv("MENU_ROMS") : "/storage/roms";
    size_t skip = strlen(root), length;
    if (strncmp(path, root, skip) || path[skip] != '/')
        return false;
    length = strcspn(path + skip + 1, "/");
    if (!length || length >= sizeof(system) || !path[skip + 1 + length])
        return false;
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
    bool drawn = false;
    if (entry && entry->width && entry->height && entry->width <= ART_WIDTH && entry->height <= ART_HEIGHT) {
        art_u32 w = small ? art_small(entry->width) : entry->width, h = small ? art_small(entry->height) : entry->height;
        size_t bytes = art_bytes(w, h);
        void *blocks = malloc(bytes);
        snprintf(file, sizeof(file), "%s/%s.pix", ART_DIR, system);
        int fd = open(file, O_RDONLY | O_CLOEXEC);
        if (blocks && fd >= 0 && pread(fd, blocks, bytes, (off_t)art_offset(entry, small)) == (ssize_t)bytes) {
            int x = middle - (int)w / 2, y = top_y - (int)h / 2;
            art_draw(kit_canvas() + y * KIT_W + x, KIT_W, blocks, w, h);
            kit_changed(x, y, (int)w, (int)h);
            drawn = true;
        }
        if (fd >= 0)
            close(fd);
        free(blocks);
    }
    free(table);
    return drawn;
}

static void neighbour(int at, int middle, int y)
{
    if (!draw_art(others[at].path, true, middle, y))
        kit_fill(middle - SIDE_W / 2, y - SIDE_H / 2, SIDE_W, SIDE_H, KIT_PANEL);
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

/* The chosen game large in the middle, the ones beside it small. Drawn in the
 * look's colours, always at this size. */
static void draw_switcher(void)
{
    int edge = kit_look.border, inside = edge + GAP;
    struct box b = { (KIT_W - SWITCHER_W) / 2, 0, SWITCHER_W,
                     2 * edge + 4 * GAP + BAR + ART_HEIGHT + 52 + FOOT };
    b.y = (KIT_H - b.h) / 2;
    int l = b.x + inside, r = b.x + b.w - inside, pictures = b.y + inside + BAR + GAP;
    int middle = pictures + ART_HEIGHT / 2;
    char count[24], console[32];
    const struct other *o = others + other_at;
    seen = b;
    kit_fill(b.x, b.y, b.w, b.h, kit_look.edge);
    kit_fill(b.x + edge, b.y + edge, b.w - 2 * edge, b.h - 2 * edge, KIT_BACK);
    kit_fill(l, b.y + inside, r - l, BAR, KIT_BAR);
    kit_text(l + 12, b.y + inside + 8, 3, KIT_BAR_TEXT, "RECENT");
    snprintf(count, sizeof(count), "%d / %d", other_at + 1, other_count);
    kit_text_right(r - 12, b.y + inside + 13, 2, KIT_BAR_TEXT, count);
    if (other_count > 1) {
        neighbour((other_at + other_count - 1) % other_count, l + 16 + SIDE_W / 2, middle);
        neighbour((other_at + 1) % other_count, r - 16 - SIDE_W / 2, middle);
        kit_text(l + 16 + SIDE_W + 14, middle - 13, 3, KIT_QUIET, "<");
        kit_text(r - 16 - SIDE_W - 32, middle - 13, 3, KIT_QUIET, ">");
    }
    int width = kit_text_width(o->name, 3);
    if (draw_art(o->path, false, KIT_W / 2, middle))
        kit_text_cut(width < r - l ? KIT_W / 2 - width / 2 : l, pictures + ART_HEIGHT + GAP, r - l, 3,
                     KIT_TEXT, o->name);
    else {
        kit_fill(KIT_W / 2 - TILE_W / 2, middle - TILE_H / 2, TILE_W, TILE_H, KIT_PANEL);
        if (width <= TILE_W - 24)
            kit_text(KIT_W / 2 - width / 2, middle - 13, 3, KIT_TEXT, o->name);
        else
            kit_text_wrap(KIT_W / 2 - TILE_W / 2 + 12, middle - 40, TILE_W - 24, 3, KIT_TEXT, o->name);
    }
    console_of(o->path, console, sizeof(console));
    kit_text(KIT_W / 2 - kit_text_width(console, 2) / 2, pictures + ART_HEIGHT + GAP + 32, 2, KIT_QUIET, console);
    const char *help = kit_word("A CHOOSE   B BACK");
    kit_hint(b.x + (b.w - kit_text_width(help, 2)) / 2, b.y + b.h - edge - FOOT + 5, KIT_QUIET, KIT_BACK, help);
}

/* The choice goes where the chord's own program looks for it, and that program is
 * started the one way it has: Menu held and Select tapped, which bird-fixed-controls
 * hears outside the game's group of programs. A choice whose keys could not be
 * written is taken back. */
static void switch_to(const char *path)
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
        return;
    bool ok = fprintf(f, "%s\n%lld\n%s\n", front, boot_time_ms(), path) > 0;
    if (fclose(f) || !ok || rename(temp, file)) {
        unlink(temp);
        return;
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
}

/* From the second tap until a choice. The path to go to, or NULL to stay. */
static const char *switcher(bool *quit)
{
    bool warm = true;
    draw_switcher();
    while (!gone) {
        alarm(0);
        struct kit_event e = kit_wait(warm ? REST_MS : -1);
        alarm(10);
        if (e.type == KIT_QUIT)
            break;
        if (e.type == KIT_TIME && warm) { /* rested on it: it starts to arrive */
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
        if (by && other_count > 1) {
            other_at = (other_at + by + other_count) % other_count;
            warm = true;
            draw_switcher();
        } else if (e.type == KIT_PRESS && e.code == KIT_A)
            return others[other_at].path;
        else if (e.type == KIT_PRESS && (e.code == KIT_B || e.code == KIT_MENU))
            break;
    }
    return NULL;
}
