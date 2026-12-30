/* The app store's screen (docs/APPS.md). It opens with what the card knows and
 * looks for news behind that, so nobody waits for Wi-Fi to see their apps. */
#include "bird-kit.h"
#include <spawn.h>

#ifndef STORE_PHONE
#define STORE_PHONE "/usr/bin/bird-phone"
#endif
#ifndef STORE_REQUEST
#define STORE_REQUEST "/run/bird/bird-launch-request"
#endif
#define STORE_OPENS 23      /* leave, and open the app in STORE_REQUEST */
#define ENTRIES 160

static struct entry {
    struct store_app app;           /* what A would add, or what is installed */
    char about[64], place[64], license[84], job[36], pick[64], file[256];
    unsigned long installed;        /* its number, or 0 */
    char version[16];               /* the installed one */
    const char *problem;            /* a copied file that can't be added */
    u64 bytes, least, most;         /* the package, and the downloads it needs */
    bool offered, wifi, incomplete, choice;
} entries[ENTRIES];
static int entry_count;
static char catalogue[STORE_CATALOGUE_TEXT + 1];
static bool quit;
static char catalogue_help[192];

/* ---- the connection ---- */
static struct {
    pid_t phone, lister;
    int hold;                       /* Wi-Fi stays on while this is open */
    struct pollfd from[2];          /* bird-phone's words, the lister's result */
    bool online, joining, listing, news;
    const char *language_url; /* the Language screen: its list, not the apps' */
    char say[64];
} net = { .hold = -1, .from = { { .fd = -1 }, { .fd = -1 } } };
extern char **environ;

static void net_drop(void)
{
    if (net.hold >= 0)
        close(net.hold);
    if (net.from[0].fd >= 0)
        close(net.from[0].fd);
    net.hold = net.from[0].fd = -1;
    net.online = net.joining = false;
}

static void net_join(void)
{
    int in[2], out[2];
    posix_spawn_file_actions_t files;
    if (net.online || net.joining || pipe2(in, O_CLOEXEC))
        return;
    if (pipe2(out, O_CLOEXEC)) {
        close(in[0]);
        close(in[1]);
        return;
    }
    posix_spawn_file_actions_init(&files);
    posix_spawn_file_actions_adddup2(&files, in[0], 0);
    posix_spawn_file_actions_adddup2(&files, out[1], 1);
    int bad = posix_spawn(&net.phone, STORE_PHONE, &files, NULL,
                          (char *const[]){ "bird-phone", "online", NULL }, environ);
    posix_spawn_file_actions_destroy(&files);
    close(in[0]);
    close(out[1]);
    net.hold = in[1];
    net.from[0] = (struct pollfd){ .fd = out[0], .events = POLLIN };
    net.joining = true;
    if (bad) {
        net.phone = 0;
        net_drop();
        strcpy(net.say, "NO WI-FI ON THIS CARD");
    }
}

/* The list comes in a process of its own, and the screen stays free. */
static void net_list(void)
{
    int out[2];
    if (net.listing || pipe2(out, O_CLOEXEC))
        return;
    if (!(net.lister = fork())) {
        store_tick = NULL;
        const char *why = net.language_url ? language_refresh(net.language_url) : store_refresh();
        if (why && write(out[1], why, strlen(why)) < 0)
            _exit(1);
        _exit(0);
    }
    close(out[1]);
    if (net.lister < 0) {
        close(out[0]);
        return;
    }
    net.from[1] = (struct pollfd){ .fd = out[0], .events = POLLIN };
    net.listing = true;
}

static void net_ready(void *data)
{
    char text[64];
    int status = 0;
    (void)data;
    if (net.from[0].fd >= 0 && net.from[0].revents) {
        ssize_t n = read(net.from[0].fd, text, sizeof(text) - 1);
        text[n > 0 ? n : 0] = 0;
        if (n > 0 && !strncmp(text, "ready ", 6)) {
            if (net.joining)
                net_list();
            net.online = true;
            net.joining = false;
            *net.say = 0;
        } else if (n <= 0) {
            net_drop();
            if (net.phone > 0 && waitpid(net.phone, &status, 0) == net.phone) {
                int code = WIFEXITED(status) ? WEXITSTATUS(status) : 0;
                strcpy(net.say, code == 69 || code == 127 ? "NO WI-FI ON THIS CARD" :
                                code == 78 ? "NO WI-FI SET UP YET" : "NO CONNECTION");
            }
            net.phone = 0;
        }
        kit_post();
    }
    if (net.from[1].fd >= 0 && net.from[1].revents) {
        ssize_t n = read(net.from[1].fd, text, sizeof(text) - 1);
        text[n > 0 ? n : 0] = 0;
        close(net.from[1].fd);
        net.from[1].fd = -1;
        waitpid(net.lister, NULL, 0);
        net.listing = false;
        net.news = !*text;
        snprintf(net.say, sizeof(net.say), "%s", text);
        kit_post();
    }
}

/* ---- small things ---- */
static const char *size_text(u64 bytes)
{
    static char text[4][16];
    static int turn;
    char *t = text[turn++ & 3];
    if (bytes >= 1000000000ull)
        snprintf(t, 16, kit_word("%.1f GB"), (double)bytes / 1e9);
    else if (!bytes || bytes >= 10000000)
        snprintf(t, 16, kit_word("%.0f MB"), (double)bytes / 1e6);
    else
        snprintf(t, 16, kit_word("%.1f MB"), bytes < 100000 ? 0.1 : (double)bytes / 1e6);
    return t;
}

/* "create.music" is CREATE > MUSIC. */
static const char *place_text(const char *page)
{
    static char text[80];
    size_t n = 0;
    for (; *page && n < sizeof(text) - 4; page++)
        if (*page == '.')
            n += (size_t)snprintf(text + n, 4, " > ");
        else
            text[n++] = *page >= 'a' && *page <= 'z' ? (char)(*page - 32) : *page;
    text[n] = 0;
    return text;
}

static void copy(char *to, size_t size, const char *from)
{
    snprintf(to, size, "%s", from ? from : "");
}

/* ---- progress ---- */
static struct { const char *title; char name[24]; int64_t began; int shown; bool open; } work;

static void work_start(const char *name)
{
    memset(&work, 0, sizeof(work));
    copy(work.name, sizeof(work.name), name);
    work.began = kit_now();
    work.shown = -1;
}

/* Between two pieces of work: draw what moved, and let B through. */
static bool work_tick(const char *what, u64 done, u64 total)
{
    char line[64];
    int part = total ? (int)(done * 310 / total) : 0;
    if (kit_now() - work.began > 250 && (work.title != what || part != work.shown)) {
        if (!work.open) {
            kit_page(work.name);
            kit_help("B STOP");
            work.open = true;
        }
        kit_fill(0, 170, KIT_W, 130, KIT_BACK);
        kit_text((KIT_W - 620) / 2, 180, 3, KIT_TEXT, what);
        if (total) {
            kit_progress(224, part, 310);
            snprintf(line, sizeof(line), kit_word("%s OF %s"), size_text(done), size_text(total));
            kit_text((KIT_W - 620) / 2, 260, 2, KIT_QUIET, line);
        }
        work.title = what;
        work.shown = part;
    }
    for (;;) {
        struct kit_event e = kit_wait(0);
        if (e.type == KIT_QUIT)
            quit = true;
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            return false;
        if (e.type == KIT_TIME)
            return true;
    }
}

/* NULL once there is a connection. */
static const char *connected(void)
{
    net_join();
    while (net.joining) {
        if (!work_tick("CONNECTING", 0, 0))
            return SAY_STOPPED;
        kit_wait(100);
    }
    return net.online ? NULL : net.say;
}

/* ---- what there is ---- */
static struct entry *entry_of(const char *id)
{
    for (int i = 0; i < entry_count; i++)
        if (!*entries[i].file && !strcmp(entries[i].app.id, id))
            return &entries[i];
    return NULL;
}

static struct entry *entry_new(void)
{
    if (entry_count == ENTRIES)
        return NULL;
    memset(&entries[entry_count], 0, sizeof(*entries));
    return &entries[entry_count++];
}

/* What a package's own text says beyond its name. id is NULL for a package,
 * and the second field for the catalogue, whose lines carry the id. */
static void entry_facts(struct entry *e, const char *text, const char *id)
{
    char line[1200], *f[APP_FIELDS];
    const char *at = text;
    int skip = id != NULL, n;
    while ((n = app_line(&at, "needs", line, sizeof(line), f)))
        if (n > 1 + skip && (!id || !strcmp(f[1], id)))
            e->wifi |= !strcmp(f[1 + skip], "wifi");
    /* Of each group one is needed: at least the smallest, at most the biggest. */
    struct { char name[36]; u64 least, most; bool there; int count; } group[8] = {0};
    int groups = 0;
    for (at = text; (n = app_line(&at, "get", line, sizeof(line), f)); ) {
        if (n != 7 + skip || (id && strcmp(f[1], id)))
            continue;
        u64 bytes = strtoull(f[4 + skip], NULL, 10);
        int g = 0;
        while (g < groups && strcmp(group[g].name, f[1 + skip]))
            g++;
        if (g == 8)
            continue;
        if (g == groups) {
            copy(group[groups++].name, sizeof(group->name), f[1 + skip]);
            group[g].least = bytes;
        }
        if (bytes < group[g].least)
            group[g].least = bytes;
        if (bytes > group[g].most)
            group[g].most = bytes;
        group[g].count++;
        group[g].there |= store_extra_there(e->app.id, f + skip);
    }
    for (int g = 0; g < groups; g++) {
        e->choice |= group[g].count > 1;
        if (group[g].there)
            continue;
        e->incomplete = e->installed != 0;
        e->least += group[g].least;
        e->most += group[g].most;
    }
}

static void entry_package(struct entry *e, const struct app_package *p)
{
    char line[1200], *f[APP_FIELDS];
    const char *at = p->text;
    app_value(p->text, "about", e->about, sizeof(e->about));
    app_value(p->text, "license", e->license, sizeof(e->license));
    if (app_line(&at, "row", line, sizeof(line), f) > 1)
        copy(e->place, sizeof(e->place), f[1]);
    entry_facts(e, p->text, NULL);
}

/* The group's name in the list: apps for the same job stand together. */
static const char *entry_key(const struct entry *e)
{
    const char *key = e->app.name;
    for (int i = 0; *e->job && i < entry_count; i++)
        if (!strcmp(entries[i].job, e->job) && strcasecmp(entries[i].app.name, key) < 0)
            key = entries[i].app.name;
    return key;
}

static int entry_rank(const struct entry *e)
{
    return *e->file ? 0 : !e->installed ? 3 : e->offered || e->incomplete ? 1 : 2;
}

static int entry_after(const struct entry *a, const struct entry *b)
{
    int c = entry_rank(a) - entry_rank(b);
    if (!c)
        c = strcasecmp(entry_key(a), entry_key(b));
    return c ? c : strcasecmp(a->app.name, b->app.name);
}

static void load_entries(void)
{
    static char list[APP_LIST_TEXT + 1];
    static struct app_package p;
    char line[1200], path[512], *f[APP_FIELDS];
    const char *at = list;
    struct entry *e;
    int n;
    entry_count = 0;
    if (!app_list(list))
        *list = 0;
    while ((n = app_line(&at, "app", line, sizeof(line), f))) {
        if (n != 6 || !app_id_ok(f[1]) || !(e = entry_new()))
            continue;
        copy(e->app.id, sizeof(e->app.id), f[1]);
        e->app.number = e->installed = app_number(f[2]);
        copy(e->app.version, sizeof(e->app.version), f[3]);
        copy(e->version, sizeof(e->version), f[3]);
        copy(e->app.name, sizeof(e->app.name), f[5]);
        e->bytes = strtoull(f[4], NULL, 10);
        app_file(path, sizeof(path), e->app.id, e->installed);
        int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
        if (fd >= 0 && app_read(fd, &p))
            entry_package(e, &p);
        if (fd >= 0)
            close(fd);
    }
    if (app_load(STORE_CATALOGUE, catalogue, sizeof(catalogue)) <= 0 || !app_whole(catalogue, "bird-catalogue\t1\n"))
        *catalogue = 0;
    for (at = catalogue; (n = app_line(&at, "app", line, sizeof(line), f)); ) {
        struct store_offer o;
        if (n != 11 || !store_offered(catalogue, f[1], &o))
            continue;
        e = entry_of(o.app.id);
        if (!e) {
            if (!(e = entry_new()))
                break;
            copy(e->license, sizeof(e->license), f[9]);
            copy(e->place, sizeof(e->place), f[8]);
        } else if (o.app.number <= e->installed) {
            continue;
        }
        e->app = o.app;
        e->bytes = o.bytes;
        e->offered = true;
        copy(e->about, sizeof(e->about), f[7]);
        e->least = e->most = 0;
        entry_facts(e, catalogue, e->app.id);
    }
    for (at = catalogue; (n = app_line(&at, "job", line, sizeof(line), f)); )
        if (n == 4 && (e = entry_of(f[1]))) {
            copy(e->job, sizeof(e->job), f[2]);
            copy(e->pick, sizeof(e->pick), f[3]);
        }
    /* Somebody copied these to the card. */
    DIR *dir = opendir(DATA);
    struct dirent *d;
    while (dir && (d = readdir(dir))) {
        size_t length = strlen(d->d_name);
        if (length < 9 || length > 200 || *d->d_name == '.' || strcasecmp(d->d_name + length - 8, ".birdapp"))
            continue;
        snprintf(path, sizeof(path), DATA "/%s", d->d_name);
        int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
        if (fd >= 0 && (e = entry_new())) {
            if (!app_read(fd, &p) || !store_about(&p, &e->app)) {
                e->problem = SAY_DAMAGED;
                copy(e->app.name, sizeof(e->app.name), d->d_name);
            } else {
                e->problem = store_signed(&p) ? store_newer(&e->app) : SAY_UNTRUSTED;
                e->bytes = p.file_bytes;
                entry_package(e, &p);
            }
            copy(e->file, sizeof(e->file), path);
        }
        if (fd >= 0)
            close(fd);
    }
    if (dir)
        closedir(dir);
    for (int i = 0; i < entry_count; i++)
        for (char *c = entries[i].app.name; *c; c++)
            *c = *c >= 'a' && *c <= 'z' ? (char)(*c - 32) : *c;
    for (int i = 1; i < entry_count; i++)
        for (int j = i; j && entry_after(&entries[j - 1], &entries[j]) > 0; j--) {
            struct entry swap = entries[j];
            entries[j] = entries[j - 1];
            entries[j - 1] = swap;
        }
}

/* ---- one app ---- */
/* The downloads of an installed app. again: let the person take another one. */
static const char *finish(const char *id, bool again)
{
    static struct app_package p;
    static char list[APP_LIST_TEXT + 1], lines[8][1200];
    char path[512], done[8][36], label[8][64], *f[8][APP_FIELDS];
    const char *items[8], *at;
    unsigned long number;
    uint64_t bytes;
    int groups = 0;
    if (!app_list(list) || !app_find(list, id, &number, &bytes))
        return SAY_DAMAGED;
    app_file(path, sizeof(path), id, number);
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    bool ok = fd >= 0 && app_read(fd, &p);
    if (fd >= 0)
        close(fd);
    if (!ok)
        return SAY_DAMAGED;
    for (;;) {
        /* The next group, and every file that would do for it. */
        int count = 0, there = -1;
        for (at = p.text; count < 8 && app_line(&at, "get", lines[count], sizeof(*lines), f[count]) == 7; ) {
            bool old = false;
            for (int g = 0; g < groups; g++)
                old |= !strcmp(done[g], f[count][1]);
            if (old || (count && strcmp(f[0][1], f[count][1])))
                continue;
            if (store_extra_there(id, f[count]))
                there = count;
            snprintf(label[count], sizeof(*label), "%s  %s", f[count][2], size_text(strtoull(f[count][4], NULL, 10)));
            items[count] = label[count];
            count++;
        }
        if (!count || groups == 8)
            return NULL;
        copy(done[groups++], sizeof(*done), f[0][1]);
        if (there >= 0 && (!again || count == 1))
            continue;
        int take = count == 1 ? 0 : kit_choose("CHOOSE ONE", items, count);
        if (take < 0)
            return SAY_STOPPED;
        const char *file = strrchr(f[take][3], '/'), *why = NULL;
        snprintf(path, sizeof(path), DATA "/%s", file ? file + 1 : f[take][3]);
        work_start(f[take][2]);
        if (access(path, F_OK) && !store_extra_there(id, f[take]))
            why = connected();
        if (!why)
            why = store_extra(id, f[take]);
        if (why)
            return why;
        for (int i = 0; i < count; i++)
            if (i != take && app_path_ok(f[i][3]) && strcmp(f[i][3], f[take][3])) {
                snprintf(path, sizeof(path), APP_FILES "/%s/%s", id, f[i][3]);
                store_drop(path);
            }
    }
}

/* The address of the first row, for the supervisor. */
static bool open_app(const char *id)
{
    static char list[APP_LIST_TEXT + 1];
    char line[600], *f[APP_FIELDS];
    const char *at = list;
    size_t n = strlen(id);
    if (!app_list(list))
        return false;
    while (app_line(&at, "row", line, sizeof(line), f))
        if (f[1] && !strncmp(f[1], id, n) && (!f[1][n] || f[1][n] == '/')) {
            FILE *out = fopen(STORE_REQUEST, "we");
            bool ok = out && fprintf(out, "%s\n", f[1]) > 0;
            return out ? !fclose(out) && ok : false;
        }
    return false;
}

static void say(const struct entry *e, const char *why)
{
    if (!why || !strcmp(why, SAY_STOPPED) || quit)
        return;
    kit_message(e->app.name, why);
}

/* The reserve is for writes. Opening an installed app only needs a request in RAM. */
static u64 short_by(const struct entry *e, u64 available)
{
    bool add = e->offered || *e->file;
    if (e->problem || (!add && !e->incomplete))
        return 0;
    u64 need;
    if (__builtin_add_overflow(e->least, STORE_MARGIN, &need) ||
        (add && __builtin_add_overflow(need, e->bytes, &need)))
        return ~0ull;
    if (need > available && e->offered) {
        /* A retry only needs the rest of this version's package. */
        char path[512];
        struct stat st;
        store_partial(path, sizeof(path), e->app.id, e->app.number);
        if (!lstat(path, &st) && S_ISREG(st.st_mode) && (u64)st.st_size <= e->bytes)
            need -= (u64)st.st_size;
    }
    return need > available ? need - available : 0;
}

static void draw_entry(const struct entry *e)
{
    char line[160];
    bool add = e->offered || *e->file;
    u64 available = store_free(), missing = short_by(e, available);
    int y;
    kit_page(e->app.name);
    y = kit_text_wrap((KIT_W - 620) / 2, 84, 620, 3, KIT_TEXT, *e->about ? e->about : e->app.name) + 14;
#define LINE(color, ...) (snprintf(line, sizeof(line), __VA_ARGS__), y = kit_text_wrap((KIT_W - 620) / 2, y, 620, 2, color, line) + 6)
    if (e->installed && add)
        LINE(KIT_GOOD, kit_word("NEW VERSION %s, YOU HAVE %s"), e->app.version, e->version);
    else if (!e->problem || *e->app.version)
        LINE(KIT_QUIET, kit_word("VERSION %s"), e->app.version);
    if (e->problem)
        LINE(KIT_BAD, "%s", e->problem);
    if (e->least)
        LINE(KIT_TEXT, e->least == e->most ? kit_word("%s, AND A DOWNLOAD OF %s") : kit_word("%s, AND A DOWNLOAD OF %s TO %s"),
             size_text(e->bytes), size_text(e->least), size_text(e->most));
    else
        LINE(KIT_TEXT, "%s", size_text(e->bytes));
    LINE(KIT_TEXT, kit_word("%s FREE ON THE CARD"), size_text(available));
    if (missing)
        LINE(KIT_BAD, kit_word("FREE UP %llu MB. %s IS RESERVED FOR SAVES."),
             1ull + (missing - 1) / 1000000, size_text(STORE_MARGIN));
    if (*e->place)
        LINE(KIT_QUIET, kit_word("IN THE MENU UNDER %s"), place_text(e->place));
    if (e->wifi)
        LINE(KIT_QUIET, "NEEDS WI-FI");
    if (*e->pick) {
        LINE(KIT_TEXT, kit_word("RECOMMENDED: %s"), e->pick);
        for (int i = 0; i < entry_count && y < 370; i++)
            if (&entries[i] != e && !strcmp(entries[i].job, e->job))
                LINE(KIT_QUIET, kit_word("OR %s: %s"), entries[i].app.name, entries[i].pick);
    }
    if (*e->license && y < 385)
        LINE(KIT_QUIET, kit_word("LICENSE %s"), e->license);
#undef LINE
    snprintf(line, sizeof(line), kit_word("%s%s%sB BACK"), e->problem || missing ? "" : !add && !e->incomplete ? kit_word("A OPEN   ") :
             add && !e->installed ? kit_word("A ADD   ") : add ? kit_word("A UPDATE   ") : kit_word("A FINISH   "),
             e->installed && !*e->file ? kit_word("X REMOVE   ") : "",
             e->installed && e->choice && !*e->file ? kit_word("Y DOWNLOADS   ") : "");
    kit_help(line);
}

/* True: leave the store and open it. */
static bool add_entry(struct entry e)
{
    char text[128];
    const char *why = NULL;
    work_start(e.app.name);
    if (*e.file)
        why = store_add(e.file);
    else if (e.offered) {
        struct store_offer o;
        why = !store_offered(catalogue, e.app.id, &o) ? SAY_DAMAGED : connected();
        if (!why)
            why = store_download(&o);
    }
    if (!why)
        why = finish(e.app.id, false);
    say(&e, why);
    if (why || quit)
        return false;
    snprintf(text, sizeof(text), kit_word("IT IS IN THE MENU UNDER %s."), place_text(e.place));
    return !e.installed && kit_confirm(e.app.name, text, "OPEN IT", "BACK") && open_app(e.app.id);
}

static bool remove_entry(const struct entry *e)
{
    static const char *const choices[] = { "KEEP SETTINGS", "DELETE SETTINGS" };
    char title[96], path[256];
    int settings = 0;
    snprintf(title, sizeof(title), kit_word("REMOVE %s?"), e->app.name);
    if (!kit_confirm(title, "Files you created with this app stay on the card.", "REMOVE", "KEEP IT"))
        return false;
    snprintf(path, sizeof(path), APP_HOMES "/%s", e->app.id);
    if (!access(path, F_OK) && (settings = kit_choose(title, choices, 2)) < 0)
        return false;
    say(e, store_remove(e->app.id, settings == 1));
    return true;
}

/* The page of one app. True: leave the store and open an app. */
static bool show_entry(const char *id, const char *file)
{
    for (bool draw = true; !quit; ) {
        struct entry *e = NULL;
        for (int i = 0; i < entry_count; i++)
            if (!strcmp(entries[i].app.id, id) && !strcmp(entries[i].file, file))
                e = &entries[i];
        if (!e)
            return false;
        if (draw)
            draw_entry(e);
        struct kit_event event = kit_wait_press(-1);
        draw = net.news;
        if (net.news) {
            net.news = false;
            load_entries();
            continue;
        }
        if (event.type == KIT_QUIT)
            quit = true;
        if (event.type != KIT_PRESS)
            continue;
        bool add = e->offered || *e->file;
        if (event.code == KIT_B)
            return false;
        if (event.code == KIT_A && !e->problem) {
            if (!add && !e->incomplete)
                return open_app(e->app.id);
            if (short_by(e, store_free())) {
                draw = true;
                continue;
            }
            if (add_entry(*e))
                return true;
            load_entries();
            if (*file)
                return false;
            draw = true;
        } else if (event.code == KIT_X && e->installed && !*e->file) {
            bool gone = remove_entry(e);
            load_entries();
            if (gone)
                return false;
        } else if (event.code == KIT_Y && e->installed && e->choice && !*e->file) {
            say(e, finish(e->app.id, true));
            load_entries();
            draw = true;
        }
    }
    return false;
}

/* ---- the list ---- */
static const char *row_label(void *data, int row)
{
    (void)data;
    return entries[row].app.name;
}

static const char *row_value(void *data, int row)
{
    static char text[40];
    const struct entry *e = &entries[row];
    (void)data;
    if (*e->file)
        return e->problem ? e->problem : "ADD FROM CARD";
    if (e->installed && e->offered)
        snprintf(text, sizeof(text), kit_word("UPDATE %s"), e->app.version);
    else
        snprintf(text, sizeof(text), "%s", e->incomplete ? "NOT COMPLETE" : e->installed ? "ADDED" :
                 size_text(e->bytes + e->least));
    return text;
}

static void draw_list(struct kit_list *list)
{
    char line[64];
    kit_page("APP STORE");
    snprintf(line, sizeof(line), kit_word("%s FREE"), size_text(store_free()));
    kit_text_right(KIT_W - 64, 33, 2, KIT_BAR_TEXT, net.joining || net.listing ? "LOOKING FOR NEW APPS" : line);
    list->count = entry_count;
    if (entry_count) {
        kit_list_draw(list);
        kit_status(entries[list->selected].about);
    } else {
        kit_text_center(150, 3, KIT_TEXT, net.joining || net.listing ? "LOOKING FOR APPS" : *net.say ? net.say : "NO APPS YET");
        if (!net.joining && !net.listing)
            kit_text_wrap((KIT_W - 620) / 2, 210, 620, 2, KIT_QUIET, !strcmp(net.say, "NO WI-FI SET UP YET") ?
                          "Set up Wi-Fi in Settings > Network > Wi-Fi. Without Wi-Fi, copy a .birdapp file to the card on a computer and open the app store again." :
                          "Without Wi-Fi, copy a .birdapp file to the card on a computer and open the app store again.");
    }
    kit_help(entry_count ? net.joining || net.listing || net.online ? "A SHOW   B BACK" : "A SHOW   Y REFRESH   B BACK" :
             net.joining || net.listing ? "B BACK" : "Y REFRESH   B BACK");
}

static struct kit_list store_rows(void)
{
    return (struct kit_list){ .label = row_label, .value = row_value,
                              .scale = KIT_NARROW ? 2 : 0 };
}

static int screen(void)
{
    struct kit_list list = store_rows();
    char id[APP_ID + 1], file[sizeof(entries->file)];
    bool open_it = false;
    if (!kit_open(0))
        return 1;
    signal(SIGPIPE, SIG_IGN);
    kit_watch(net.from, 2, net_ready, NULL);
    store_tick = work_tick;
    load_entries();
    net_join();
    draw_list(&list);
    kit_show();
    /* Only a power cut in the middle of a change leaves it anything to do. */
    work_start("APP STORE");
    store_index();
    load_entries();
    draw_list(&list);
    while (!quit) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
        if (e.type == KIT_POSTED) {
            /* What is selected stays selected when rows arrive above it. */
            copy(id, sizeof(id), entry_count ? entries[list.selected].app.id : "");
            copy(file, sizeof(file), entry_count ? entries[list.selected].file : "");
            if (net.news)
                load_entries();
            net.news = false;
            for (int i = 0; i < entry_count; i++)
                if (!strcmp(entries[i].app.id, id) && !strcmp(entries[i].file, file))
                    list.selected = i;
            draw_list(&list);
        } else if (entry_count && kit_list_event(&list, e)) {
            kit_status(entries[list.selected].about);
        } else if (e.type == KIT_PRESS && e.code == KIT_A && entry_count) {
            copy(id, sizeof(id), entries[list.selected].app.id);
            copy(file, sizeof(file), entries[list.selected].file);
            if ((open_it = show_entry(id, file)))
                break;
            if (list.selected >= entry_count)
                list.selected = entry_count ? entry_count - 1 : 0;
            for (int i = 0; i < entry_count; i++)
                if (!strcmp(entries[i].app.id, id) && !*entries[i].file)
                    list.selected = i;
            draw_list(&list);
        } else if (e.type == KIT_PRESS && e.code == KIT_Y && !net.listing) {
            if (net.online)
                net_list();
            else
                net_join();
            draw_list(&list);
        }
    }
    kit_close();
    if (net.listing)
        kill(net.lister, SIGKILL);
    net_drop();
    if (!access("/run/bird/network-request", F_OK)) {
        pid_t off;
        posix_spawn(&off, STORE_PHONE, NULL, NULL, (char *const[]){ "bird-phone", "off", NULL }, environ);
    }
    return open_it ? STORE_OPENS : 0;
}

/* ---- Language: Settings > System (docs/LANGUAGES.md) ---- */
#include "language-names.generated.h"
/* English, which the menu holds, and the released ones, as under `language` in
 * launcher/menu.tsv; a test holds the two together. A card can't choose a
 * language its menu doesn't know. */
static const struct { const char *code, *name; bool unread; } released[] = {
    { "", "ENGLISH", false }, { "es", "ESPAÑOL", false }, { "pt", "BRASIL", false },
    /* Offered before anybody who reads them has checked them, and marked so. */
    { "fr", "FRANÇAIS", true }, { "de", "DEUTSCH", true }, { "it", "ITALIANO", true }, { "ru", "RUSSIAN", true },
    { "zh", "CHINESE", true }, { "ja", "JAPANESE", true }, { "ko", "KOREAN", true },
};
#define RELEASED ((int)(sizeof(released) / sizeof(*released)))

static struct {
    struct store_language offer;
    bool offered, there, old;
} tongues[RELEASED];
static char tongue_chosen[8];
static const char *tongue_url; /* NULL: this build looks nowhere */

static void load_languages(void)
{
    static char list[LANGUAGE_LIST_BYTES];
    if (!language_list(LANGUAGE_LIST, list))
        *list = 0;
    language_chosen(tongue_chosen);
    for (int i = 0; i < RELEASED; i++) {
        char content[65];
        bool english = !*released[i].code;
        tongues[i].offered = !english && language_offered(list, released[i].code, &tongues[i].offer);
        tongues[i].there = english || language_content(released[i].code, content);
        tongues[i].old = !english && tongues[i].there && tongues[i].offered && strcmp(content, tongues[i].offer.hex);
    }
}

static const char *language_label(void *data, int row)
{
    (void)data;
    return released[row].name;
}

static const char *language_value(void *data, int row)
{
    (void)data;
    return tongues[row].old ? "NEW" : !strcmp(tongue_chosen, released[row].code) && tongues[row].there ? "IN USE" :
           tongues[row].there ? "ON CARD" : tongues[row].offered ? size_text(tongues[row].offer.bytes) : "NOT ON CARD";
}

/* Each row's name in its own letters, where ours don't have them: a small
 * picture, so no font of that language has to be on the card. */
static void draw_language_names(const struct kit_list *list)
{
    for (int i = list->top; i < list->top + list->rows && i < RELEASED; i++)
        for (size_t n = 0; n < sizeof(language_names) / sizeof(*language_names); n++) {
            if (strcmp(released[i].code, language_names[n].code))
                continue;
            for (int row = 0; row < LANGUAGE_NAME_ROWS; row++)
                for (int x = 0; x < 64; x++)
                    if (language_names[n].row[row] >> (63 - x) & 1)
                        kit_fill(320 + 2 * x, list->y + (i - list->top) * 32 + 2 + 2 * row, 2, 2,
                                 i == list->selected ? KIT_ACTIVE_TEXT : KIT_TEXT);
        }
}

static void draw_languages(struct kit_list *list, const char *said)
{
    int i = list->selected < 0 || list->selected >= RELEASED ? 0 : list->selected;
    bool fetch = tongues[i].offered && (!tongues[i].there || tongues[i].old);
    kit_page("LANGUAGE");
    list->count = RELEASED;
    kit_list_draw(list);
    draw_language_names(list);
    /* What a press did, or else how looking for the others goes. */
    if (!said && tongue_url)
        said = net.joining ? "CONNECTING" : net.listing ? "CHECKING" :
               !net.online ? *net.say ? net.say : "NO CONNECTION" : net.say;
    kit_status(said ? said : "");
    /* One line under the list: where it comes from, or else that nobody has checked it. */
    if (!tongues[i].there && !tongues[i].offered)
        kit_text_center(388, 2, KIT_QUIET, tongue_url && !net.online && !net.joining ?
                        "CONNECT TO WI-FI, OR COPY A FILE TO BIRD/LANGUAGES" : "COPY A FILE TO BIRD/LANGUAGES");
    else if (released[i].unread)
        kit_text_center(388, 2, KIT_QUIET, "NOT CHECKED BY A NATIVE SPEAKER YET");
    char select_help[64];
    snprintf(select_help, sizeof(select_help), "%s   ", kit_word("A SELECT"));
    snprintf(catalogue_help, sizeof(catalogue_help), kit_word("%s%s%sB BACK"),
             fetch ? kit_word("A ADD   ") : tongues[i].there ? select_help : "",
             *released[i].code && tongues[i].there ? kit_word("X REMOVE   ") : "",
             tongue_url && !net.online && !net.joining ? kit_word("Y REFRESH   ") : "");
    kit_help(catalogue_help);
    kit_show();
}

/* url names the signed list, or is NULL. */
static int languages_screen(const char *url)
{
    struct kit_list list = { .label = language_label, .value = language_value,
                             .y = 70, .rows = 10, .scale = 2 }; /* all of them on one page */
    const char *said = NULL;
    if (!kit_open(0))
        return 1;
    signal(SIGPIPE, SIG_IGN);
    kit_watch(net.from, 2, net_ready, NULL);
    store_tick = work_tick;
    tongue_url = url;
    load_languages();
    for (int i = 0; i < RELEASED; i++)
        if (!strcmp(tongue_chosen, released[i].code))
            list.selected = i;
    if (url) {
        net.language_url = url;
        net_join();
    }
    draw_languages(&list, NULL);
    while (!quit) {
        struct kit_event e = kit_wait_press(-1);
        int i = list.selected;
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
        if (e.type == KIT_POSTED) {
            net.news = false;
            load_languages();
        } else if (kit_list_event(&list, e)) {
            said = NULL;
        } else if (e.type == KIT_PRESS && e.code == KIT_A && tongues[i].offered &&
                   (!tongues[i].there || tongues[i].old)) {
            if (!net.online) {
                net_join();
                said = NULL;
            } else {
                work_start(released[i].name);
                said = language_download(released[i].code, &tongues[i].offer);
                /* Added: it is the choice, and the menu comes back in it. */
                if (!said && !(said = language_choose(released[i].code)))
                    break;
                load_languages();
            }
        } else if (e.type == KIT_PRESS && e.code == KIT_A && tongues[i].there) {
            if (!(said = language_choose(released[i].code)))
                break;
        } else if (e.type == KIT_PRESS && e.code == KIT_X && *released[i].code && tongues[i].there) {
            char title[96];
            snprintf(title, sizeof(title), kit_word("REMOVE %s?"), released[i].name);
            if (kit_confirm(title, "You can add it again later.", "REMOVE", "KEEP IT")) {
                said = language_remove(released[i].code);
                load_languages();
            }
        } else if (e.type == KIT_PRESS && e.code == KIT_Y && url && !net.listing) {
            said = NULL;
            if (net.online)
                net_list();
            else
                net_join();
        } else {
            continue;
        }
        draw_languages(&list, said);
    }
    kit_close();
    if (net.listing)
        kill(net.lister, SIGKILL);
    if (url)
        net_drop();
    if (url && !access("/run/bird/network-request", F_OK)) {
        pid_t off;
        posix_spawn(&off, STORE_PHONE, NULL, NULL, (char *const[]){ "bird-phone", "off", NULL }, environ);
    }
    return 0;
}

/* Settings > Games > Unknown folders (docs/LIBRARY_INDEX.md): a folder whose
 * name and files do not say which console it is for. The list is the index's,
 * one "name, choice, SYSTEM=Name;..." a line; the choices are ours. */
#ifndef FOLDER_DATA
#define FOLDER_DATA STORAGE "/bird-data/Bird/"
#endif
#define FOLDER_LIST FOLDER_DATA "library/unknown-folders"
#define FOLDER_CHOICES FOLDER_DATA "state/folder-consoles"
#ifndef FOLDER_CHANGED
#define FOLDER_CHANGED "/run/bird/library-changed"
#endif
enum { FOLDERS = 64, FOLDER_CONSOLES = 96 };
static struct folder {
    char *name, *choice, *consoles; /* into the list's text */
    char chosen[24];
} folders[FOLDERS];

static int folder_consoles(char *list, const char **code, const char **name)
{
    int count = 0;
    for (char *next = list, *one; count < FOLDER_CONSOLES - 1 && (one = strsep(&next, ";"));) {
        char *plain = strchr(one, '=');
        if (!plain)
            continue;
        *plain = 0;
        code[count] = one;
        name[count++] = plain + 1;
    }
    return count;
}

static const char *folder_label(void *data, int row)
{
    (void)data;
    return folders[row].name;
}

static const char *folder_value(void *data, int row)
{
    (void)data;
    const char *chosen = folders[row].chosen, *at = folders[row].consoles;
    static char value[64];
    if (!*chosen)
        return kit_word("NOT SET");
    if (!strcmp(chosen, "-"))
        return kit_word("NOT GAMES");
    for (size_t length = strlen(chosen); at && *at; at = strchr(at, ';'), at += at != NULL)
        if (!strncmp(at, chosen, length) && at[length] == '=') {
            snprintf(value, sizeof(value), "%.*s", (int)strcspn(at + length + 1, ";"), at + length + 1);
            return value;
        }
    return chosen;
}

/* Whole file, then rename. Lines for folders that are not on the list now are kept. */
static bool folder_save(int count)
{
    static char old[16384], text[24576];
    size_t length = 0;
    errno = 0;
    if (app_load(FOLDER_CHOICES, old, sizeof(old)) < 0) {
        if (errno != ENOENT)
            return false; /* choices that can't be read are not written over */
        old[0] = 0;
    }
    for (char *next = old, *line; (line = strsep(&next, "\n"));) {
        size_t name = strcspn(line, "\t");
        bool listed = !line[name];
        for (int i = 0; i < count; i++)
            listed |= strlen(folders[i].name) == name && !memcmp(folders[i].name, line, name);
        if (!listed && length + strlen(line) + 2 < sizeof(text))
            length += (size_t)sprintf(text + length, "%s\n", line);
    }
    for (int i = 0; i < count; i++)
        if (*folders[i].chosen && length + strlen(folders[i].name) + 27 < sizeof(text))
            length += (size_t)sprintf(text + length, "%s\t%s\n", folders[i].name, folders[i].chosen);
    int fd = open(FOLDER_CHOICES ".new", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0)
        return false;
    bool ok = write(fd, text, length) == (ssize_t)length && !fsync(fd);
    ok = !close(fd) && ok && !rename(FOLDER_CHOICES ".new", FOLDER_CHOICES);
    /* The new name reaches the card only with its folder. */
    if (ok && (fd = open(FOLDER_DATA "state", O_RDONLY | O_DIRECTORY | O_CLOEXEC)) >= 0) {
        ok = !fsync(fd);
        close(fd);
    } else {
        ok = false;
    }
    if (ok && (fd = open(FOLDER_CHANGED, O_WRONLY | O_CREAT | O_CLOEXEC, 0644)) >= 0)
        close(fd);
    return ok;
}

static void draw_folders(struct kit_list *list, const char *said)
{
    kit_page("UNKNOWN FOLDERS");
    kit_list_draw(list);
    kit_status(said ? said : "");
    kit_text_center(388, 2, KIT_QUIET, "THE FOLDER AND ITS FILES STAY AS THEY ARE");
    kit_help(list->count ? "A SELECT CONSOLE   B BACK" : "B BACK");
    kit_show();
}

static int folders_screen(void)
{
    static char text[32768];
    static char consoles[2048];
    struct kit_list list = { .label = folder_label, .value = folder_value, .y = 70, .rows = 9, .scale = 2 };
    const char *said = NULL;
    int count = 0;
    if (app_load(FOLDER_LIST, text, sizeof(text)) < 0)
        text[0] = 0;
    for (char *next = text, *line; count < FOLDERS && (line = strsep(&next, "\n"));) {
        struct folder *f = &folders[count];
        f->name = strsep(&line, "\t");
        f->choice = strsep(&line, "\t");
        f->consoles = strsep(&line, "\t");
        if (!f->consoles)
            continue;
        snprintf(f->chosen, sizeof(f->chosen), "%s", f->choice);
        count++;
    }
    if (!kit_open(0))
        return 1;
    list.count = count;
    draw_folders(&list, NULL);
    while (!quit) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
        if (kit_list_event(&list, e)) {
            said = NULL;
        } else if (e.type == KIT_PRESS && e.code == KIT_A && count) {
            struct folder *f = &folders[list.selected];
            const char *code[FOLDER_CONSOLES], *name[FOLDER_CONSOLES];
            char title[96];
            snprintf(consoles, sizeof(consoles), "%s", f->consoles);
            int offered = folder_consoles(consoles, code, name);
            name[offered] = kit_word("NOT GAMES");
            code[offered] = "-";
            snprintf(title, sizeof(title), kit_word("WHICH CONSOLE IS %.20s?"), f->name);
            int picked = kit_choose(title, name, offered + 1);
            if (picked >= 0) {
                snprintf(f->chosen, sizeof(f->chosen), "%s", code[picked]);
                said = folder_save(count) ? NULL : "COULD NOT SAVE";
            }
        } else {
            continue;
        }
        draw_folders(&list, said);
    }
    kit_close();
    return 0;
}
