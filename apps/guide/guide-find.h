/* SPDX-License-Identifier: GPL-2.0-or-later */
/* "Download guide". Which guide is this game's is decided here, from the list
 * of titles that ships with birdOS: nothing is asked of a service until a
 * person says yes to a title. get.py fetches it. A part of guide.c. */

#define MATCHES 8

struct titles { int count; char name[MATCHES][128]; };

static const char *title_name(void *data, int row) { return ((struct titles *)data)->name[row]; }

/* The same title first. Then those that begin like it, or it like them, by two
 * words or more: a person picks, so a near one is worth showing. */
static void matching(struct titles *out, const struct game *g)
{
    char path[PATH], line[256];
    struct words mine, other;
    out->count = 0;
    snprintf(path, sizeof(path), "%s/titles.txt", env("BIRD_GUIDE_SHARE", GUIDE_SHARE));
    FILE *f = fopen(path, "r");
    if (!f || !match_words(&mine, g->stem, (int)strlen(g->stem), 0)) {
        if (f)
            fclose(f);
        return;
    }
    int exact = 0;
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
        int at = same ? exact++ : out->count;
        if (at >= MATCHES)
            continue;
        if (out->count < MATCHES)
            out->count++;
        memmove(out->name[at + 1], out->name[at], (size_t)(out->count - 1 - at) * sizeof(out->name[0]));
        memcpy(out->name[at], line, strlen(line) + 1);
    }
    fclose(f);
}

/* Nothing open to fetch: say so, and offer a search on the phone. */
static void no_guide(const struct game *g)
{
    char link[512], text[400];
    int n = snprintf(link, sizeof(link), "https://duckduckgo.com/?q=");
    for (const char *s = g->stem; *s && *s != '(' && *s != '[' && n < (int)sizeof(link) - 24; s++)
        if (isalnum((unsigned char)*s))
            link[n++] = *s;
        else if (link[n - 1] != '+')
            link[n++] = '+';
    snprintf(link + n, sizeof(link) - (size_t)n, "%swalkthrough", link[n - 1] == '+' ? "" : "+");
    kit_page("No guide to download");
    kit_qr(50, 84, 280, link);
    snprintf(text, sizeof(text), "Scan to search on your phone. Save a %s as \"%.60s\" in "
             "MEDIA/Read/Guides, with File sharing or a computer.",
             can_draw() ? "text, PDF or EPUB" : "text file", g->stem);
    kit_text_wrap(354, 84, 350, 2, KIT_TEXT, text);
    kit_help("B BACK");
}

static struct online guide_line;

static void line_ready(void *data)
{
    (void)data;
    online_read(&guide_line);
    kit_post();
}

/* Runs get.py with the radio on. True: the file is there. */
static bool fetch(const char *title, const char *to)
{
    static char script[PATH], said[256];
    struct pollfd watched[1];
    bool done = false;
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
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            goto out;
    }

    snprintf(script, sizeof(script), "%s/get.py", env("BIRD_GUIDE_SHARE", GUIDE_SHARE));
    const char *const argv[] = {env("BIRD_PYTHON", "/usr/bin/python3"), "-I", script, title, to, NULL};
    int in, out;
    pid_t pid = online_spawn(argv, &in, &out);
    if (pid < 0)
        goto out;
    close(in);
    watched[0] = (struct pollfd){.fd = out, .events = POLLIN};
    kit_watch(watched, 1, NULL, NULL);
    snprintf(said, sizeof(said), "error Couldn't start the download.");
    kit_page("Guide");
    kit_text_wrap(40, 120, 640, 3, KIT_TEXT, title);
    kit_text_center(220, 2, KIT_QUIET, "Downloading from StrategyWiki...");
    kit_help("B CANCEL");
    char line[256];
    size_t size = 0;
    bool cancelled = false;
    for (;;) {
        struct kit_event e = kit_wait(150);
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
    done = !cancelled && WIFEXITED(status) && !WEXITSTATUS(status);
    if (!done && !cancelled)
        kit_message("Guide", strncmp(said, "error ", 6) ? "The download stopped." : said + 6);
out:
    kit_watch(NULL, 0, NULL, NULL);
    if (guide_line.pid)
        online_end(&guide_line);
    return done;
}

int guide_find(const char *path)
{
    static struct titles t;
    struct game g;
    char to[PATH], folder[PATH];
    if (!game_of(&g, path))
        return GUIDE_TO_MENU;
    menu_down = leaving = false;
    matching(&t, &g);
    if (!t.count) {
        no_guide(&g);
        for (;;) {
            enum action a = next_action(false);
            if (a == LEAVE_GAME)
                return GUIDE_TO_GAME;
            if (a == LEAVE_MENU)
                return GUIDE_TO_MENU;
        }
    }
    int row = pick("Download which guide?", t.count, 0, title_name, &t);
    if (row < 0)
        return leaving ? GUIDE_TO_GAME : GUIDE_TO_MENU;
    snprintf(folder, sizeof(folder), "%s/READ", media());
    mkdir(folder, 0775);
    snprintf(folder, sizeof(folder), "%s/READ/Guides", media());
    mkdir(folder, 0775);
    if (snprintf(folder, sizeof(folder), "%s/READ/Guides/%s", media(), g.system) >= (int)sizeof(folder))
        return GUIDE_TO_MENU;
    mkdir(folder, 0775);
    /* "(...)" is left out of a title, so the person's own "Game.pdf" stays beside it */
    if (snprintf(to, sizeof(to), "%s/%s (StrategyWiki).txt", folder, g.stem) >= (int)sizeof(to) || !fetch(t.name[row], to))
        return GUIDE_TO_MENU;
    remember('G', path, to);
    return guide_open(path);
}
