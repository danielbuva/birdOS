/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The app's screens. Whatever talks to the site is the same program started
 * again with a command, so a slow network never holds up a button. */
#define _GNU_SOURCE
#include <errno.h>
#include <rc_api_runtime.h>
#include <rc_error.h>
#include "bird-online.h"
#include "store.h"

int screen(const char *home);

#define TITLE "PLAY / ACHIEVEMENTS"
#define NOTICE 101000001u

/* name and hash are offsets into words, which is at most 16 MiB. */
struct played { unsigned name, hash, id, count; int done; };
struct mark { unsigned id; };

static struct { char user[64], score[16]; bool account, on; size_t waiting; } me;
static struct played *games;
static char *words;
static int game_count;
static bool sorted;

/* Missing is normal before sign-in or the first list. Once a file opens,
 * a failed read (including a directory or an oversized file) is an error. */
static bool read_index(const char *name, size_t max, char **text)
{
    char path[512];
    const char *file = bc_path(path, sizeof(path), name);
    int fd = open(file, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    *text = NULL;
    if (fd < 0)
        return *file && errno == ENOENT;
    size_t length = 0;
    *text = bc_read_fd(fd, max, &length);
    close(fd);
    for (size_t i = 0; *text && i < length; i++)
        if (!(*text)[i])
            (*text)[i] = '?';           /* as bc_read_lines */
    return *text != NULL;
}

static struct bc_queue load_queue(void)
{
    struct bc_queue q = {0};
    char path[512];
    int fd = open(bc_path(path, sizeof(path), "queue"), O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd >= 0) {
        q = bc_load_queue(fd);
        close(fd);
    } else
        q.failed = errno != ENOENT;
    return q;
}

static int by_name(const void *a, const void *b)
{
    const char *x = words + ((const struct played *)a)->name;
    const char *y = words + ((const struct played *)b)->name;
    return strcasecmp(*x == '/' ? x : "", *y == '/' ? y : "");
}

/* Keep just two columns in the space the line occupied. Each already had a
 * separator, so the packed text can never reach the next line. */
static unsigned keep(char *text, unsigned *used, const char *word, size_t n)
{
    unsigned at = *used;
    memmove(text + at, word, n);
    text[at + n] = 0;
    *used += (unsigned)n + 1;
    return at;
}

static void drop_games(void)
{
    free(games);
    free(words);
    games = NULL;
    words = NULL;
    game_count = 0;
    sorted = false;
}

static bool load(void)
{
    char path[512], *text;
    memset(&me, 0, sizeof(me));
    drop_games();
    if (!read_index("on", 256, &text))
        goto failed;
    if (text) {
        char *line = text;
        text[strcspn(text, "\n")] = 0;
        me.on = true;
        bc_clean(me.user, sizeof(me.user), bc_column(&line));
        bc_column(&line);
        bc_clean(me.score, sizeof(me.score), bc_column(&line));
    }
    free(text);
    me.account = !access(bc_path(path, sizeof(path), "account"), R_OK);
    if (!me.on && !me.account)
        return true;
    struct bc_queue q = load_queue();
    if (q.failed) {
        kit_page(TITLE);
        kit_message(TITLE, "Couldn't open it.");
    }
    for (size_t i = 0; i < q.count; i++)
        me.waiting += !strcasecmp(q.items[i].user, me.user);
    free(q.items);
    if (!me.on)
        return true;

    int room = 0;
    unsigned used = 0;
    if (!read_index("games", 16u << 20, &text))
        goto failed;
    for (char *line = text, *next; line && *line; line = next) {
        if ((next = strchr(line, '\n')))
            *next++ = 0;
        struct played g = { .done = -1 };
        const char *name = bc_column(&line);
        bc_column(&line);
        bc_column(&line);
        const char *hash = bc_column(&line);
        g.id = strtoul(bc_column(&line), NULL, 10);
        g.count = strtoul(bc_column(&line), NULL, 10);
        if (!g.id || !g.count)
            continue;
        if (game_count == room) {
            struct played *more = realloc(games, (room = room * 2 + 32) * sizeof(*games));
            if (!more) {
                free(text);
                drop_games();
                kit_message("MY GAMES", "Couldn't open it.");
                return false;
            }
            games = more;
        }
        const char *slash = strrchr(name, '/');
        if (slash)
            name = slash;
        g.name = keep(text, &used, name, strlen(name));
        g.hash = keep(text, &used, hash, strnlen(hash, 32));
        games[game_count++] = g;
    }
    if (!used)
        free(text);
    else {
        words = text;
        char *smaller = realloc(text, used);
        if (smaller)
            words = smaller;
    }
    return true;
failed:
    kit_page(TITLE);
    kit_message(TITLE, "Couldn't open it.");
    return false;
}

/* The numbers unlocked in a game: what the site has, and what waits here. */
static unsigned *unlocked(unsigned game, int *count)
{
    char name[32], path[512];
    snprintf(name, sizeof(name), "done/%u", game);
    char *text = bc_read_lines(bc_path(path, sizeof(path), name), 4u << 20);
    struct bc_queue q = load_queue();
    size_t room = q.count + 1;
    for (const char *p = text; p && *p; p++)
        room += *p == '\n';
    unsigned *ids = malloc(room * sizeof(*ids));
    *count = 0;
    for (char *line = text; ids && line && *line;) {
        unsigned id = strtoul(line, NULL, 10);
        if (id && id != NOTICE)
            ids[(*count)++] = id;
        line = strchr(line, '\n');
        line = line ? line + 1 : NULL;
    }
    int old = *count;
    for (size_t i = 0; ids && i < q.count; i++) {
        bool known = q.items[i].game != game || strcasecmp(q.items[i].user, me.user);
        for (int n = 0; n < old; n++)
            known |= ids[n] == q.items[i].id;
        if (!known)
            ids[(*count)++] = q.items[i].id;
    }
    free(q.items);
    free(text);
    return ids;
}

/* ---- Work with the network ---- */

enum { WIFI, WORK, WATCHED };
static struct pollfd watched[WATCHED];
static struct online wifi;
static struct { pid_t pid; int in, out; char line[256], problem[128]; size_t size; int sent, now, all; bool lists; } work;

static void ready(void *unused)
{
    (void)unused;
    if (watched[WIFI].fd >= 0 && watched[WIFI].revents && online_read(&wifi))
        kit_post();
    if (watched[WORK].fd >= 0 && watched[WORK].revents) {
        char c;
        ssize_t n;
        while ((n = read(work.out, &c, 1)) == 1) {
            if (c != '\n') {
                if (work.size < sizeof(work.line) - 1)
                    work.line[work.size++] = c;
                continue;
            }
            work.line[work.size] = 0;
            work.size = 0;
            char *line = work.line;
            const char *kind = bc_column(&line);
            if (!strcmp(kind, "error"))
                snprintf(work.problem, sizeof(work.problem), "%s", bc_column(&line));
            else if (!strcmp(kind, "handed"))
                work.sent = atoi(bc_column(&line));
            else if (!strcmp(kind, "game") || !strcmp(kind, "unlock")) {
                work.lists = *kind == 'g';
                work.now = atoi(bc_column(&line));
                work.all = atoi(bc_column(&line));
            }
            kit_post();
        }
        if (!n) {
            close(work.out);
            work.out = watched[WORK].fd = -1;
            kit_post();
        }
    }
    watched[WIFI].fd = wifi.pid > 0 ? wifi.out : -1;
}

static bool join_wifi(void)
{
    if (wifi.pid > 0 && wifi.ready)
        return true;
    if (wifi.pid <= 0)
        wifi_ask_on(TITLE);
    kit_page(TITLE);
    kit_text_center(220, 3, KIT_TEXT, "Joining Wi-Fi");
    kit_help("B CANCEL");
    kit_show();
    if (wifi.pid <= 0)
        online_start(&wifi);
    watched[WIFI] = (struct pollfd){ .fd = wifi.pid > 0 ? wifi.out : -1, .events = POLLIN };
    while (wifi.pid > 0 && !wifi.ready) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B)) {
            online_end(&wifi);
            watched[WIFI].fd = -1;
            return false;
        }
    }
    if (wifi.pid > 0)
        return true;
    online_trouble(TITLE, wifi.status);
    return false;
}

/* Our own program with a command. Its exit status, or -1 when B ended it. */
static int run(const char *command, const char *option, const char *input, const char *what)
{
    const char *const argv[] = { "/proc/self/exe", command, option, NULL };
    int status;
    memset(&work, 0, sizeof(work));
    signal(SIGPIPE, SIG_IGN);
    if ((work.pid = online_spawn(argv, &work.in, &work.out)) < 0)
        return 1;
    if (input && write(work.in, input, strlen(input)) < 0)
        work.problem[0] = 0;
    close(work.in);
    watched[WORK] = (struct pollfd){ .fd = work.out, .events = POLLIN };
    bool stopped = false;
    kit_page(TITLE);
    kit_text_center(200, 3, KIT_TEXT, what);
    kit_help("B STOP");
    while (work.out >= 0) {
        if (work.all) {
            char text[64];
            kit_fill(0, 190, KIT_W, 110, KIT_BACK);
            snprintf(text, sizeof(text), work.lists ? kit_word("Getting lists: game %d of %d") : kit_word("Sending result %d of %d"),
                     work.now, work.all);
            kit_text_center(200, 3, KIT_TEXT, text);
            kit_progress(260, work.now, work.all);
        }
        struct kit_event e = kit_wait_press(-1);
        if (!stopped && (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))) {
            kill(work.pid, SIGTERM);        /* what is done stays done */
            stopped = true;
        }
    }
    while (waitpid(work.pid, &status, 0) < 0 && errno == EINTR)
        ;
    return stopped ? -1 : WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}

static void sync_now(const char *option)
{
    if (!join_wifi())
        return;
    int status = run("sync", option, NULL, "Asking RetroAchievements");
    load();
    char text[320];
    if (status < 0)
        return;
    if (status == 77)
        /* Two whole sentences: not every language makes a plural with an s. */
        snprintf(text, sizeof(text), me.waiting == 1 ?
                 kit_word("Please sign in to RetroAchievements again. %zu unsent achievement is saved on the card.") :
                 kit_word("Please sign in to RetroAchievements again. %zu unsent achievements are saved on the card."), me.waiting);
    else if (status == 75)
        snprintf(text, sizeof(text), "Couldn't reach RetroAchievements. Your achievements are saved on the card and will be sent next time.");
    else if (status)
        snprintf(text, sizeof(text), "That didn't work. What you earned stays on the card.\n%s", work.problem);
    else if (work.sent)
        snprintf(text, sizeof(text), "%d handed in. %d game%s ready to play without Wi-Fi.", work.sent, game_count,
                 game_count == 1 ? " is" : "s are");
    else
        snprintf(text, sizeof(text), "%d game%s ready to play without Wi-Fi.", game_count, game_count == 1 ? " is" : "s are");
    kit_page(TITLE);
    kit_message(status ? "NOT YET" : "DONE", text);
}

/* ---- Signing in ---- */

/* The form on the phone draws its own screen, so ours goes away for it. */
static bool ask_phone(char *answers, size_t size)
{
    static const char form[] = "title\tSIGN IN\n"
        "text\tuser\tRetroAchievements user name\nsecret\tpassword\tPassword\n";
    const char *const argv[] = { BIRD_PHONE, "ask", "-", NULL };
    size_t used = 0;
    int in, out, status = 1;
    kit_close();
    pid_t pid = online_spawn(argv, &in, &out);
    if (pid > 0) {
        bool sent = write(in, form, sizeof(form) - 1) == sizeof(form) - 1;
        close(in);
        fcntl(out, F_SETFL, 0);
        for (ssize_t n; sent && used < size - 1 && (n = read(out, answers + used, size - 1 - used)) != 0;)
            if (n > 0)
                used += n;
            else if (errno != EINTR)
                break;
        close(out);
        while (waitpid(pid, &status, 0) < 0 && errno == EINTR)
            ;
    }
    answers[used] = 0;
    if (!kit_open(0))
        exit(1);
    kit_watch(watched, WATCHED, ready, NULL);
    return pid > 0 && WIFEXITED(status) && !WEXITSTATUS(status) && used;
}

static void sign_in(void)
{
    static const char *const ways[] = { "On my phone", "Type it on this handheld" };
    static char user[64];
    char password[256] = "", answers[512];
    int way = kit_choose("SIGN IN", ways, 2);
    if (way < 0)
        return;
    if (way == 0) {
        if (!ask_phone(answers, sizeof(answers)))
            return;
    } else {
        if (!kit_ask("USER NAME", "Your name on retroachievements.org", user, sizeof(user), 0) || !*user ||
            !kit_ask("PASSWORD", "Your password isn't saved", password, sizeof(password), KIT_SECRET) || !*password)
            return;
        snprintf(answers, sizeof(answers), "user\t%s\npassword\t%s\n", user, password);
        explicit_bzero(password, sizeof(password));
    }
    int status = join_wifi() ? run("signin", NULL, answers, "Signing in") : -1;
    explicit_bzero(answers, sizeof(answers));
    load();
    if (!status)
        sync_now(NULL);                     /* the games played last are ready at once */
    else if (status > 0)
        kit_message("SIGN IN", status == 75 ? "Couldn't reach RetroAchievements. Try again in a moment."
                               : *work.problem ? work.problem : "Couldn't sign in. Try again.");
}

/* ---- Lists ---- */

static struct { rc_api_fetch_game_sets_response_t sets; const rc_api_achievement_definition_t **rows; unsigned *ids; int count; } one;

static bool has(unsigned id)
{
    for (int i = 0; i < one.count; i++)
        if (one.ids[i] == id)
            return true;
    return false;
}

static const char *cheevo_label(void *data, int row)
{
    (void)data;
    return one.rows[row]->title;
}

static const char *cheevo_value(void *data, int row)
{
    static char text[16];
    (void)data;
    if (has(one.rows[row]->id))
        return "EARNED";
    snprintf(text, sizeof(text), "%u", one.rows[row]->points);
    return text;
}

static const char *title_of(const struct played *g)
{
    static char name[128];
    const char *file = words + g->name;
    snprintf(name, sizeof(name), "%s", *file == '/' ? file + 1 : file);
    char *dot = strrchr(name, '.');
    if (dot && dot != name)
        *dot = 0;
    return name;
}

static void show_game(struct played *g)
{
    char name[64], text[600];
    size_t size = 0;
    int rows = 0;
    struct kit_list list = { .label = cheevo_label, .value = cheevo_value, .scale = 2 };
    rc_api_server_response_t answer = {0};
    char path[512];
    snprintf(name, sizeof(name), "sets/%s.json", words + g->hash);
    char *json = bc_read(bc_path(path, sizeof(path), name), 32u << 20, &size);
    answer.body = json ? json : "";
    answer.body_length = size;
    answer.http_status_code = 200;
    memset(&one, 0, sizeof(one));
    if (!json || rc_api_process_fetch_game_sets_server_response(&one.sets, &answer) != RC_OK) {
        kit_message(title_of(g), "This list is damaged. Update your games to download it again.");
        if (json)
            rc_api_destroy_fetch_game_sets_response(&one.sets);
        free(json);
        return;
    }
    one.ids = unlocked(g->id, &one.count);
    for (uint32_t s = 0; s < one.sets.num_sets; s++)
        rows += one.sets.sets[s].num_achievements;
    one.rows = calloc(rows + 1, sizeof(*one.rows));
    rows = 0;
    for (uint32_t s = 0; one.rows && s < one.sets.num_sets; s++)
        for (uint32_t i = 0; i < one.sets.sets[s].num_achievements; i++) {
            const rc_api_achievement_definition_t *a = &one.sets.sets[s].achievements[i];
            if (a->category == RC_ACHIEVEMENT_CATEGORY_CORE && a->id != NOTICE)
                one.rows[rows++] = a;
        }
    list.count = rows;
    bool draw = true;
    for (;;) {
        if (draw) {
            kit_page(title_of(g));
            kit_list_draw(&list);
            snprintf(text, sizeof(text), "%d of %d", one.count < rows ? one.count : rows, rows);
            kit_status(text);
            kit_help("A DETAILS   B BACK");
        }
        draw = false;
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
        if (kit_list_event(&list, e) || e.type != KIT_PRESS || e.code != KIT_A || !rows)
            continue;
        const rc_api_achievement_definition_t *a = one.rows[list.selected];
        snprintf(text, sizeof(text), "%.400s\n%u points%s", a->description, a->points,
                 has(a->id) ? ", earned" : "");
        kit_message(a->title, text);
        draw = true;
    }
    free(one.rows);
    free(one.ids);
    rc_api_destroy_fetch_game_sets_response(&one.sets);
    free(json);
}

static const char *game_label(void *data, int row)
{
    (void)data;
    return title_of(&games[row]);
}

static const char *game_value(void *data, int row)
{
    static char text[32];
    struct played *g = &games[row];
    (void)data;
    if (g->done < 0)
        free(unlocked(g->id, &g->done));
    snprintf(text, sizeof(text), "%d/%u", g->done, g->count);
    return text;
}

static void show_games(void)
{
    struct kit_list list = { .count = game_count, .label = game_label, .value = game_value };
    if (!game_count) {
        kit_message("MY GAMES", "No achievement lists yet. Play a game and then update, or download the lists for all your games now.");
        return;
    }
    if (!sorted) {
        qsort(games, game_count, sizeof(*games), by_name);
        sorted = true;
    }
    for (bool draw = true;;) {
        if (draw) {
            kit_page("ACHIEVEMENTS / MY GAMES");
            kit_list_draw(&list);
            kit_help("A OPEN   B BACK");
        }
        draw = false;
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            return;
        if (!kit_list_event(&list, e) && e.type == KIT_PRESS && e.code == KIT_A) {
            show_game(&games[list.selected]);
            draw = true;
        }
    }
}

static void what_counts(void)
{
    kit_page("ACHIEVEMENTS / HOW IT WORKS");
    int y = kit_text_wrap(50, 80, 620, 2, KIT_TEXT,
        "Achievements you earn offline are saved on the card and sent the next time you're online.");
    y = kit_text_wrap(50, y + 14, 620, 2, KIT_TEXT,
        "Send them within 14 days. After that they still count, but they're dated the day you send them.");
    y = kit_text_wrap(50, y + 14, 620, 2, KIT_TEXT,
        "All achievements count as casual (softcore). Hardcore mode, leaderboards and play time don't work offline, because RetroAchievements can't check them without a connection.");
    y = kit_text_wrap(50, y + 14, 620, 2, KIT_TEXT,
        "Each game needs its achievement list first. Lists for recently played games download when you're online.");
    kit_text_wrap(50, y + 14, 620, 2, KIT_QUIET,
        "Not supported for DS games, games in the MAME folder, or .7z files.");
    kit_help("B BACK");
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || e.type == KIT_PRESS)
            return;
    }
}

/* ---- The first page ---- */

enum { SIGN_IN_ROW, SYNC_ROW, GAMES_ROW, ALL_ROW, COUNTS_ROW, OUT_ROW };
static int rows[6];

static const char *home_label(void *data, int row)
{
    static const char *const names[] = { "Sign in", "Send and update", "My games", "Download all lists",
                                         "How it works", "Sign out" };
    (void)data;
    return rows[row] == SIGN_IN_ROW && me.on ? "Sign in again" : names[rows[row]];
}

static const char *home_value(void *data, int row)
{
    static char text[32];
    (void)data;
    if (rows[row] == SYNC_ROW && me.waiting)
        snprintf(text, sizeof(text), "%zu waiting", me.waiting);
    else if (rows[row] == GAMES_ROW)
        snprintf(text, sizeof(text), "%d", game_count);
    else
        return NULL;
    return text;
}

int screen(const char *home)
{
    bc_home = home;
    struct kit_list list = { .label = home_label, .value = home_value, .y = 160 };
    if (!kit_open(0)) {
        fputs("no panel or no buttons\n", stderr);
        return 1;
    }
    watched[WIFI].fd = watched[WORK].fd = -1;
    kit_watch(watched, WATCHED, ready, NULL);
    if (!load())
        goto out;
    for (bool draw = true;;) {
        if (draw) {
            char text[160];
            int n = 0;
            if (!me.account)
                rows[n++] = SIGN_IN_ROW;
            else
                rows[n++] = SYNC_ROW;
            if (me.on)
                rows[n++] = GAMES_ROW;
            if (me.account)
                rows[n++] = ALL_ROW;
            rows[n++] = COUNTS_ROW;
            if (me.on)
                rows[n++] = OUT_ROW;
            list.count = n;
            if (list.selected >= n)
                list.selected = 0;
            kit_page(TITLE);
            if (!me.on)
                snprintf(text, sizeof(text), "Earn RetroAchievements online or offline.");
            else if (!me.account)
                snprintf(text, sizeof(text), "%s, please sign in again. %zu wait on the card.", me.user, me.waiting);
            else
                snprintf(text, sizeof(text), "%s, %s points", me.user, me.score);
            kit_text_wrap(50, 84, 620, 2, KIT_QUIET, text);
            kit_list_draw(&list);
            kit_help("A OPEN   B EXIT");
        }
        draw = false;
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
        if (kit_list_event(&list, e) || e.type != KIT_PRESS || e.code != KIT_A)
            continue;
        draw = true;
        switch (rows[list.selected]) {
        case SIGN_IN_ROW: sign_in(); break;
        case SYNC_ROW: sync_now(NULL); break;
        case GAMES_ROW: show_games(); break;
        case ALL_ROW:
            if (kit_confirm("Download lists for all games?", "This reads each game once, which takes longer for large disc games. You can stop and finish later.", "DOWNLOAD", "NOT NOW"))
                sync_now("all");
            break;
        case COUNTS_ROW: what_counts(); break;
        case OUT_ROW:
            if (kit_confirm("Sign out?", "Achievements aren't earned while signed out. Unsent ones are saved on the card and sent after you sign in again.",
                            "SIGN OUT", "CANCEL")) {
                run("signout", NULL, NULL, "Signing out");
                load();
            }
        }
    }
out:
    online_end(&wifi);
    drop_games();
    kit_close();
    return 0;
}
