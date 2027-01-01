/* SPDX-License-Identifier: GPL-2.0-or-later */
/* "Download guide". Which guide is this game's is decided here, from the list
 * of titles that ships with birdOS: nothing is asked of a service until a
 * person says yes to a title. get.py fetches it. A part of guide.c. */

#define MATCHES 8

/* The sources get.py knows (docs: README.md, "Where guides come from"). */
static const char *const source_word[] = { "wikibooks", "strategywiki" };
static const char *const source_name[] = { "Wikibooks", "StrategyWiki" };
enum { WIKIBOOKS, STRATEGYWIKI };

/* What can be picked: a title and where it is, and a last row for the phone. */
struct titles { int count, exact; char name[MATCHES][128]; int from[MATCHES]; };

static const char *title_name(void *data, int row)
{
    static char text[160];
    struct titles *t = data;
    if (row == t->count)
        return "Search on your phone";
    snprintf(text, sizeof(text), "%.*s  (%s)", 100, t->name[row], source_name[t->from[row]]);
    return text;
}

/* A list of titles, one a line. The same title first. Then those that begin like
 * it, or it like them, by two words or more: a person picks, so a near one is
 * worth showing. */
static void matching(struct titles *out, const struct game *g, const char *list, int from)
{
    char line[256];
    struct words mine, other;
    FILE *f = fopen(list, "r");
    if (!f || !match_words(&mine, g->stem, (int)strlen(g->stem), 0)) {
        if (f)
            fclose(f);
        return;
    }
    while (fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\n")] = 0;
        if (strlen(line) >= sizeof(out->name[0]) || !match_words(&other, line, (int)strlen(line), 0))
            continue;
        char key[MATCH_KEY];
        match_key(key, &other);
        int same = !strcmp(key, g->key), shared = 0;
        while (!same && shared < mine.count && shared < other.count && !strcmp(mine.text[shared], other.text[shared]))
            shared++;
        if (!same && !(shared >= 2 && (shared == mine.count || shared == other.count)))
            continue;
        int at = same ? out->exact++ : out->count;
        if (at >= MATCHES)
            continue;
        if (out->count < MATCHES)
            out->count++;
        memmove(out->name[at + 1], out->name[at], (size_t)(out->count - 1 - at) * sizeof(out->name[0]));
        memmove(out->from + at + 1, out->from + at, (size_t)(out->count - 1 - at) * sizeof(out->from[0]));
        memcpy(out->name[at], line, strlen(line) + 1);
        out->from[at] = from;
    }
    fclose(f);
}

static void phone_heading(const char *title, const char *link)
{
    kit_page(title);
    kit_qr(50, 84 + (KIT_H - 480)/2, 280, link);
}

static void phone_instructions(const char *text)
{
    kit_text_wrap(354, 84 + (KIT_H - 480)/2, KIT_W - 370, 2, KIT_TEXT, text);
    kit_help("B BACK");
}

/* Nothing open to fetch: say so, and offer a search on the phone. */
static void no_guide(const struct game *g, const char *title)
{
    char link[512], text[400];
    int n = snprintf(link, sizeof(link), "https://duckduckgo.com/?q=");
    for (const char *s = g->stem; *s && *s != '(' && *s != '[' && n < (int)sizeof(link) - 24; s++)
        if (isalnum((unsigned char)*s))
            link[n++] = *s;
        else if (link[n - 1] != '+')
            link[n++] = '+';
    snprintf(link + n, sizeof(link) - (size_t)n, "%swalkthrough", link[n - 1] == '+' ? "" : "+");
    phone_heading(title, link);
    snprintf(text, sizeof(text), "Scan to search on your phone. Save a %s as \"%.60s\" in "
             "MEDIA/Read/Guides, with File sharing or a computer.",
             can_draw() ? "text, PDF or EPUB" : "text file", g->stem);
    phone_instructions(text);
}

static struct online guide_line;

static void line_ready(void *data)
{
    (void)data;
    online_read(&guide_line);
    kit_post();
}

/* Wi-Fi for get.py, until radio_off(). False: none, or B. */
static bool radio_on(void)
{
    struct pollfd watched[1];
    wifi_ask_on("Guide");
    if (!online_start(&guide_line)) {
        online_trouble("Guide", guide_line.status);
        return false;
    }
    watched[0] = (struct pollfd){.fd = guide_line.out, .events = POLLIN};
    kit_watch(watched, 1, line_ready, NULL);
    kit_page("Guide");
    kit_text_center(200, 3, KIT_TEXT, "Connecting to Wi-Fi...");
    kit_help("B CANCEL");
    while (!guide_line.ready) {
        if (!guide_line.pid) {
            kit_watch(NULL, 0, NULL, NULL);
            online_trouble("Guide", guide_line.status);
            return false;
        }
        struct kit_event e = kit_wait(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B)) {
            kit_watch(NULL, 0, NULL, NULL);
            return false;
        }
    }
    kit_watch(NULL, 0, NULL, NULL);
    return true;
}

static void radio_off(void)
{
    kit_watch(NULL, 0, NULL, NULL);
    if (guide_line.pid)
        online_end(&guide_line);
}

/* Wake the existing input loop when the child produces progress or closes. */
static void download_ready(void *data)
{
    (void)data;
    kit_post();
}

/* get.py with up to three words, under a title and a line. True: it did it. */
static bool get(const char *first, const char *second, const char *third, const char *title, const char *doing)
{
    static char script[PATH], said[256];
    struct pollfd watched[1];
    snprintf(script, sizeof(script), "%s/get.py", env("BIRD_GUIDE_SHARE", GUIDE_SHARE));
    const char *const argv[] = {env("BIRD_PYTHON", "/usr/bin/python3"), "-I", script, first, second, third, NULL};
    int in, out;
    pid_t pid = online_spawn(argv, &in, &out);
    if (pid < 0)
        return false;
    close(in);
    watched[0] = (struct pollfd){.fd = out, .events = POLLIN};
    snprintf(said, sizeof(said), "error Couldn't start the download.");
    kit_page("Guide");
    kit_text_wrap((KIT_W - 640) / 2, 120, 640, 3, KIT_TEXT, title);
    kit_text_center(220, 2, KIT_QUIET, doing);
    kit_help("B CANCEL");
    char line[256];
    size_t size = 0;
    bool cancelled = false;
    for (;;) {
        kit_watch(watched, 1, download_ready, NULL);
        struct kit_event e = kit_wait(-1);
        if (e.type == KIT_POSTED) {
            /* Keep input priority and the kit's standby gate. Unwatch first
             * so a still-readable pipe can't post again during this check. */
            kit_watch(NULL, 0, NULL, NULL);
            e = kit_wait(0);
        }
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B)) {
            cancelled = true;
            kill(pid, SIGKILL);
            break;
        }
        char c;
        ssize_t n;
        while ((n = read(out, &c, 1)) == 1) {
            if (c != '\n') {
                if (size < sizeof(line) - 1)
                    line[size++] = c;
                continue;
            }
            line[size] = 0;
            size = 0;
            int at, all;
            if (sscanf(line, "pages %d %d", &at, &all) == 2 && all > 0)
                kit_progress(260, at, all);
            else
                snprintf(said, sizeof(said), "%s", line);
        }
        if (!n)
            break;
    }
    kit_watch(NULL, 0, NULL, NULL);
    close(out);
    int status = 0;
    waitpid(pid, &status, 0);
    bool done = !cancelled && WIFEXITED(status) && !WEXITSTATUS(status);
    if (!done && !cancelled)
        kit_message("Guide", strncmp(said, "error ", 6) ? "The download stopped." : said + 6);
    return done;
}

/* Until B, or on to the game. */
static int wait_out(void)
{
    for (;;) {
        enum action a = next_action(false);
        if (a == LEAVE_GAME)
            return GUIDE_TO_GAME;
        if (a == LEAVE_MENU)
            return GUIDE_TO_MENU;
    }
}

int guide_find(const char *path)
{
    static struct titles t;
    struct game g;
    char to[PATH], folder[PATH], list[PATH];
    if (!game_of(&g, path))
        return GUIDE_TO_MENU;
    menu_down = leaving = false;
    memset(&t, 0, sizeof(t));
    /* The list that came with the system, if any, and what the shelves hold now. */
    snprintf(list, sizeof(list), "%s/titles.txt", env("BIRD_GUIDE_SHARE", GUIDE_SHARE));
    matching(&t, &g, list, STRATEGYWIKI);
    snprintf(folder, sizeof(folder), "%s/get.py", env("BIRD_GUIDE_SHARE", GUIDE_SHARE));
    bool can_fetch = !access(folder, R_OK), looked = false;
    if (can_fetch && radio_on()) {
        snprintf(list, sizeof(list), "%s/guide-titles", env("BIRD_GUIDE_RUN", "/run/bird"));
        if (get("list", source_word[WIKIBOOKS], list, g.stem, "Looking for a guide...")) {
            matching(&t, &g, list, WIKIBOOKS);
            looked = true;
        }
        unlink(list);
    }
    if (!t.count) {
        radio_off();    /* the phone uses its own */
        no_guide(&g, looked ? "No open guide found" : "No guide to download");
        return wait_out();
    }
    kit_page("Guide");
    int row = pick("Which guide?", t.count + 1, 0, title_name, &t);
    if (row < 0 || row == t.count) {
        radio_off();
        if (row < 0)
            return leaving ? GUIDE_TO_GAME : GUIDE_TO_MENU;
        no_guide(&g, "Search on your phone");
        return wait_out();
    }
    snprintf(folder, sizeof(folder), "%s/READ", media());
    mkdir(folder, 0775);
    snprintf(folder, sizeof(folder), "%s/READ/Guides", media());
    mkdir(folder, 0775);
    if (snprintf(folder, sizeof(folder), "%s/READ/Guides/%s", media(), g.system) >= (int)sizeof(folder)) {
        radio_off();
        return GUIDE_TO_MENU;
    }
    mkdir(folder, 0775);
    /* "(...)" is left out of a title, so the person's own "Game.pdf" stays beside it */
    char doing[48];
    snprintf(doing, sizeof(doing), "Downloading from %s...", source_name[t.from[row]]);
    bool got = snprintf(to, sizeof(to), "%s/%s (%s).txt", folder, g.stem, source_name[t.from[row]]) < (int)sizeof(to) &&
               (guide_line.pid || radio_on()) && get(source_word[t.from[row]], t.name[row], to, t.name[row], doing);
    radio_off();
    if (!got)
        return GUIDE_TO_MENU;
    remember('G', path, to);
    return guide_open(path);
}
