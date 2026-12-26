/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The sources that have to be asked game by game, one request at a time:
 * Arcade Database, IGDB and SteamGridDB. docs/SCRAPER.md#sources
 *
 * A wrong picture is worse than none, so an answer counts only when its title
 * is the game's, word for word as match.h compares them. Included by
 * bird-scraper.c, whose lock and queues it uses. */

#define ANSWER_MOST (1u << 20)

/* ---- JSON, only as much as these answers need ---- */

static const char *json_space(const char *p)
{
    while (*p == ' ' || *p == '\n' || *p == '\r' || *p == '\t' || *p == ',' || *p == ':')
        p++;
    return p;
}

/* Behind the value that starts at p. */
static const char *json_skip(const char *p)
{
    int depth = 0;
    p = json_space(p);
    while (*p) {
        if (*p == '"') {
            for (p++; *p && *p != '"'; p++)
                if (*p == '\\' && p[1])
                    p++;
            if (*p)
                p++;
        } else if (*p == '{' || *p == '[')
            depth++, p++;
        else if (*p == '}' || *p == ']')
            depth--, p++;
        else if (depth)
            p++;
        else {
            while (*p && !strchr(",}] \n\r\t", *p))
                p++;
        }
        if (depth <= 0)
            break;
    }
    return p;
}

static const char *json_key(const char *object, const char *key)
{
    size_t n = strlen(key);
    if (!object || *(object = json_space(object)) != '{')
        return NULL;
    for (const char *p = json_space(object + 1); *p == '"';) {
        const char *value = json_space(json_skip(p));
        if (!strncmp(p + 1, key, n) && p[n + 1] == '"')
            return value;
        p = json_space(json_skip(value));
    }
    return NULL;
}

static const char *json_item(const char *array, int at)
{
    if (!array || *(array = json_space(array)) != '[')
        return NULL;
    const char *p = json_space(array + 1);
    for (; *p && *p != ']'; p = json_space(json_skip(p)))
        if (!at--)
            return p;
    return NULL;
}

/* A string as plain ASCII: what the screen can show. */
static bool json_text(const char *value, char *to, size_t size)
{
    size_t n = 0;
    *to = 0;
    if (!value || *value != '"')
        return false;
    for (const unsigned char *p = (const unsigned char *)value + 1; *p && *p != '"' && n + 1 < size; p++) {
        unsigned c = *p;
        if (c == '\\' && p[1]) {
            c = *++p;
            if (c == 'u') {
                char hex[5] = "";
                for (int i = 0; i < 4 && p[1]; i++)
                    hex[i] = (char)*++p;
                c = (unsigned)strtoul(hex, NULL, 16);
            } else if (c == 'n' || c == 'r' || c == 't')
                c = ' ';
        } else if (c >= 0x80) {
            int more = c >= 0xf0 ? 3 : c >= 0xe0 ? 2 : 1;
            c &= 0x3f >> more;
            while (more-- && (p[1] & 0xc0) == 0x80)
                c = c << 6 | (*++p & 0x3f);
        }
        if (c >= 0x80) {
            if (c >= 0xc0 && c < 0x180) {
                unsigned char two[2] = { (unsigned char)(0xc0 | c >> 6), (unsigned char)(0x80 | (c & 0x3f)) };
                int used, plain = match_fold(two, &used);
                c = plain > 0 ? (unsigned)plain : ' ';
            } else
                c = c == 0x2018 || c == 0x2019 ? '\'' : c == 0x201c || c == 0x201d ? '"'
                    : c == 0x2013 || c == 0x2014 ? '-' : ' ';
        }
        if (c < 32)
            c = ' ';
        if (c != ' ' || (n && to[n - 1] != ' '))
            to[n++] = (char)c;
    }
    while (n && to[n - 1] == ' ')
        n--;
    to[n] = 0;
    return n > 0;
}

/* ---- asking ---- */

struct answer { char *data; size_t size, room; };

static size_t answer_take(char *data, size_t one, size_t n, void *context)
{
    struct answer *a = context;
    if (n > PNG_MOST - a->size - 1)
        return 0;
    if (a->size + n + 1 > a->room) {
        size_t room = a->room ? a->room * 2 : 64 << 10;
        while (room < a->size + n + 1)
            room *= 2;
        char *more = realloc(a->data, room);
        if (!more)
            return 0;
        a->data = more, a->room = room;
    }
    memcpy(a->data + a->size, data, n);
    a->data[a->size += n] = 0;
    return n * one;
}

static int answer_stop(void *unused, curl_off_t a, curl_off_t b, curl_off_t c, curl_off_t d)
{
    (void)unused, (void)a, (void)b, (void)c, (void)d;
    return stop;
}

/* An address at a service, or at the tests' own server. */
static void service(char *to, size_t size, const char *host, const char *path)
{
    const char *test = getenv("BIRD_SOURCE_HOST");
    if (test)
        snprintf(to, size, "%s/%s%s", test, host, path);
    else
        snprintf(to, size, "https://%s%s", host, path);
}

/* The status, or -1 when nobody answered. */
static long request(CURL *c, const char *url, struct curl_slist *headers, const char *post, struct answer *a)
{
    long status = 0;
    a->size = 0;
    if (a->data)
        *a->data = 0;
    curl_easy_reset(c);
    curl_easy_setopt(c, CURLOPT_URL, url);
    curl_easy_setopt(c, CURLOPT_HTTPHEADER, headers);
    if (post)
        curl_easy_setopt(c, CURLOPT_POSTFIELDS, post);
    curl_easy_setopt(c, CURLOPT_WRITEFUNCTION, answer_take);
    curl_easy_setopt(c, CURLOPT_WRITEDATA, a);
    curl_easy_setopt(c, CURLOPT_USERAGENT, "picture-scraper/1");
    curl_easy_setopt(c, CURLOPT_PROTOCOLS_STR, getenv("BIRD_SOURCE_HOST") ? "http,https" : "https");
    curl_easy_setopt(c, CURLOPT_NOSIGNAL, 1L);
    curl_easy_setopt(c, CURLOPT_CONNECTTIMEOUT, 15L);
    curl_easy_setopt(c, CURLOPT_LOW_SPEED_LIMIT, 500L);
    curl_easy_setopt(c, CURLOPT_LOW_SPEED_TIME, 20L);
    curl_easy_setopt(c, CURLOPT_NOPROGRESS, 0L);
    curl_easy_setopt(c, CURLOPT_XFERINFOFUNCTION, answer_stop);
    curl_easy_setopt(c, CURLOPT_CAINFO, env("BIRD_CERTIFICATES", "cacert.pem"));
    if (curl_easy_perform(c) != CURLE_OK)
        return -1;
    curl_easy_getinfo(c, CURLINFO_RESPONSE_CODE, &status);
    return status;
}

/* ---- the three services ---- */

struct found { char image[1024], text[400]; };

/* What one run knows about each service. */
static struct { bool out; int fails; int64_t next; } asked_of[SOURCES];
static char igdb_token[200];

static bool same_title(const char *a, const char *b)
{
    struct words x, y;
    char one[MATCH_KEY], two[MATCH_KEY];
    if (!match_words(&x, a, (int)strlen(a), 0) || !match_words(&y, b, (int)strlen(b), 0))
        return false;
    match_key(one, &x), match_key(two, &y);
    return !strcmp(one, two);
}

/* A file name without its tags, "Zelda, The" the right way round. */
static void title_of(char *to, size_t size, const char *stem)
{
    snprintf(to, size, "%s", stem);
    to[strcspn(to, "([")] = 0;
    char *the = strstr(to, ", The");
    if (the) {
        char turned[600];
        snprintf(turned, sizeof(turned), "The %.*s%s", (int)(the - to), to, the + 5);
        snprintf(to, size, "%s", turned);
    }
    for (char *p = to; *p; p++)
        if (*p == '"' || *p == '\\' || *p == ';' || *p == '_')
            *p = ' ';
    for (size_t n = strlen(to); n && to[n - 1] == ' ';)
        to[--n] = 0;
}

static const struct { const char *directory; int platform; } igdb_platforms[] = {
    { "FC", 18 }, { "SNES", 19 }, { "N64", 4 }, { "GB", 33 }, { "SGB", 33 }, { "GBC", 22 }, { "GBA", 24 },
    { "NDS", 20 }, { "VB", 87 }, { "MD", 29 }, { "MS", 64 }, { "GG", 35 }, { "SEGACD", 78 }, { "32X", 30 },
    { "SATURN", 32 }, { "DREAMCAST", 23 }, { "PS", 7 }, { "PSP", 38 }, { "PCE", 86 }, { "A2600", 59 },
    { "A5200", 66 }, { "A7800", 60 }, { "LYNX", 61 }, { "NGP", 119 }, { "WS", 57 }, { "COLECO", 68 },
    { "INTV", 67 }, { "MSX", 27 }, { "C64", 15 }, { "AMIGA", 16 }, { "ZXS", 26 }, { "DOS", 13 },
    { "ARCADE", 52 }, { "MAME", 52 }, { "FBNEO", 52 }, { "NEOGEO", 80 }, { "CPS1", 52 }, { "CPS2", 52 },
    { "CPS3", 52 },
};

static int igdb_platform(const char *directory)
{
    for (unsigned i = 0; i < sizeof(igdb_platforms) / sizeof(*igdb_platforms); i++)
        if (!strcmp(directory, igdb_platforms[i].directory))
            return igdb_platforms[i].platform;
    return 0;
}

/* Whether a service can say anything about games of this system at all. */
static bool covers(int s, int system)
{
    const struct match_system *match = systems[system].match;
    return s == S_ARCADE ? match && match->arcade : s == S_IGDB ? igdb_platform(systems[system].directory) != 0
           : s == S_STEAMGRIDDB;
}

static void encoded(char *to, size_t size, const char *text)
{
    size_t n = 0;
    for (const unsigned char *c = (const unsigned char *)text; *c && n + 4 < size; c++)
        if ((*c >= '0' && *c <= '9') || (*c >= 'a' && *c <= 'z') || (*c >= 'A' && *c <= 'Z') || strchr("-._~", *c))
            to[n++] = (char)*c;
        else
            n += (size_t)snprintf(to + n, size - n, "%%%02X", *c);
    to[n] = 0;
}

/* One request, spaced as the service asks, with what it answers judged:
 * true with an answer to read. */
static bool asked(int s, CURL *c, const char *url, struct curl_slist *headers, const char *post, struct answer *a)
{
    for (int turn = 0; turn < 2 && !stop && !asked_of[s].out; turn++) {
        int64_t wait = asked_of[s].next - kit_now();
        if (wait > 0)
            usleep((useconds_t)wait * 1000);
        long status = request(c, url, headers, post, a);
        asked_of[s].next = kit_now() + 260;             /* IGDB takes four a second */
        if (status == 200) {
            asked_of[s].fails = 0;
            return a->size > 0;
        }
        if (stop)
            return false;
        fprintf(stderr, "%s says %ld\n", sources[s].word, status);
        if ((status == 401 || status == 403) && sources[s].key[0]) {
            set_refused(s, true);
            asked_of[s].out = true;
        } else if (status == 429 || status == 503)
            asked_of[s].next = kit_now() + 3000;
        else if (status >= 0)
            return false;                               /* it doesn't know this one */
        if (status != 401 && status != 403 && ++asked_of[s].fails >= 3)
            asked_of[s].out = true;
    }
    return false;
}

static bool ask_arcade(CURL *c, const char *stem, struct found *f, struct answer *a)
{
    char path[900], url[1100], name[600], plain[600], short_name[200];
    size_t n = 0;
    for (; stem[n] && n + 1 < sizeof(plain); n++)
        plain[n] = stem[n] >= 'A' && stem[n] <= 'Z' ? (char)(stem[n] + 32) : stem[n];
    plain[n] = 0;
    encoded(name, sizeof(name), plain);
    snprintf(path, sizeof(path), "/service_scraper.php?ajax=query_mame&lang=en&game_name=%s", name);
    service(url, sizeof(url), "adb.arcadeitalia.net", path);
    if (!asked(S_ARCADE, c, url, NULL, NULL, a))
        return false;
    const char *result = json_key(a->data, "result"), *game = json_item(result ? result : a->data, 0);
    if (!json_text(json_key(game, "game_name"), short_name, sizeof(short_name)) || strcmp(short_name, plain))
        return false;
    static const char *const pictures[] = { "url_image_flyer", "url_image_title", "url_image_ingame" };
    for (int i = 0; i < 3 && !*f->image; i++)
        json_text(json_key(game, pictures[i]), f->image, sizeof(f->image));
    char history[400], whose[80];
    if (json_text(json_key(game, "history"), history, sizeof(history))) {
        /* Its history may only be shown with its line about whose it is. */
        if (json_text(json_key(game, "history_copyright_short"), whose, sizeof(whose)))
            snprintf(f->text, sizeof(f->text), "%.*s %s", (int)(sizeof(f->text) - 2 - strlen(whose)), history, whose);
    }
    return true;
}

static bool igdb_sign_in(CURL *c, struct answer *a)
{
    char id[200], secret[200], both[2][610], body[1400], url[300], token[180];
    if (*igdb_token)
        return true;
    if (!account("igdb_id", id, sizeof(id)) || !account("igdb_secret", secret, sizeof(secret)))
        return false;
    encoded(both[0], sizeof(both[0]), id), encoded(both[1], sizeof(both[1]), secret);
    snprintf(body, sizeof(body), "client_id=%s&client_secret=%s&grant_type=client_credentials", both[0], both[1]);
    service(url, sizeof(url), "id.twitch.tv", "/oauth2/token");
    long status = request(c, url, NULL, body, a);
    explicit_bzero(body, sizeof(body)), explicit_bzero(secret, sizeof(secret)), explicit_bzero(both, sizeof(both));
    if (status == 200 && json_text(json_key(a->data, "access_token"), token, sizeof(token))) {
        snprintf(igdb_token, sizeof(igdb_token), "%s", token);
        return true;
    }
    if (status == 400 || status == 401 || status == 403)
        set_refused(S_IGDB, true);
    fprintf(stderr, "igdb sign-in says %ld\n", status);
    asked_of[S_IGDB].out = true;
    return false;
}

static bool ask_igdb(CURL *c, const char *stem, const char *directory, struct found *f, struct answer *a)
{
    char id[200], title[600], body[800], url[300], line[2][300], name[300], image[80];
    struct curl_slist *headers = NULL;
    bool good = false;
    if (!account("igdb_id", id, sizeof(id)) || !igdb_sign_in(c, a))
        return false;
    title_of(title, sizeof(title), stem);
    snprintf(body, sizeof(body), "search \"%.200s\"; fields name,summary,cover.image_id; where platforms = (%d); limit 10;",
             title, igdb_platform(directory));
    snprintf(line[0], sizeof(line[0]), "Client-ID: %s", id);
    snprintf(line[1], sizeof(line[1]), "Authorization: Bearer %s", igdb_token);
    headers = curl_slist_append(curl_slist_append(NULL, line[0]), line[1]);
    service(url, sizeof(url), "api.igdb.com", "/v4/games");
    if (asked(S_IGDB, c, url, headers, body, a)) {
        const char *game;
        for (int i = 0; !good && (game = json_item(a->data, i)); i++)
            good = json_text(json_key(game, "name"), name, sizeof(name)) && same_title(name, title);
        if (good) {
            game = json_item(a->data, 0);
            for (int i = 0; (game = json_item(a->data, i)); i++)
                if (json_text(json_key(game, "name"), name, sizeof(name)) && same_title(name, title))
                    break;
            json_text(json_key(game, "summary"), f->text, sizeof(f->text));
            if (json_text(json_key(json_key(game, "cover"), "image_id"), image, sizeof(image))) {
                char path[200];
                snprintf(path, sizeof(path), "/igdb/image/upload/t_cover_big/%s.jpg", image);
                service(f->image, sizeof(f->image), "images.igdb.com", path);
            }
        }
    }
    curl_slist_free_all(headers);
    return good;
}

static bool ask_steamgriddb(CURL *c, const char *stem, struct found *f, struct answer *a)
{
    char key[200], title[600], name[700], path[800], url[1000], line[300], called[300];
    struct curl_slist *headers;
    long id = 0;
    if (!account("steamgriddb_key", key, sizeof(key)))
        return false;
    title_of(title, sizeof(title), stem);
    encoded(name, sizeof(name), title);
    snprintf(line, sizeof(line), "Authorization: Bearer %s", key);
    headers = curl_slist_append(NULL, line);
    snprintf(path, sizeof(path), "/api/v2/search/autocomplete/%s", name);
    service(url, sizeof(url), "www.steamgriddb.com", path);
    if (asked(S_STEAMGRIDDB, c, url, headers, NULL, a)) {
        const char *game;
        for (int i = 0; !id && (game = json_item(json_key(a->data, "data"), i)); i++) {
            const char *number = json_key(game, "id");
            if (number && json_text(json_key(game, "name"), called, sizeof(called)) && same_title(called, title))
                id = strtol(number, NULL, 10);
        }
    }
    if (id > 0) {
        snprintf(path, sizeof(path), "/api/v2/grids/game/%ld?dimensions=600x900,342x482,660x930"
                 "&mimes=image/png,image/jpeg&types=static&nsfw=false&humor=false", id);
        service(url, sizeof(url), "www.steamgriddb.com", path);
        if (asked(S_STEAMGRIDDB, c, url, headers, NULL, a))
            json_text(json_key(json_item(json_key(a->data, "data"), 0), "url"), f->image, sizeof(f->image));
    }
    curl_slist_free_all(headers);
    explicit_bzero(line, sizeof(line)), explicit_bzero(key, sizeof(key));
    return *f->image != 0;
}

/* ---- the games still to ask about ---- */

struct wish {
    struct wish *next;
    struct job *libretro;       /* libretro's picture for it, held until its turn */
    int game;
    bool box, text;
};
static struct wish *wishes, **last_wish = &wishes;

/* Games that no service had, so that they are asked once and not at every run.
 * Forgotten when the settings or the card's sign-ins change. */
static art_u64 *missed;
static size_t missed_count;

static int u64_order(const void *a, const void *b)
{
    art_u64 x = *(const art_u64 *)a, y = *(const art_u64 *)b;
    return x < y ? -1 : x > y;
}

static void missed_load(void)
{
    size_t size;
    missed = store_read(home_file("asked"), &size);
    missed_count = missed ? size / sizeof(*missed) : 0;
    if (missed_count)
        qsort(missed, missed_count, sizeof(*missed), u64_order);
}

static bool was_missed(art_u64 game)
{
    return missed_count && bsearch(&game, missed, missed_count, sizeof(*missed), u64_order);
}

static void miss(art_u64 game)
{
    int fd = open(home_file("asked"), O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC, 0600);
    if (fd < 0)
        return;
    if (write(fd, &game, sizeof(game)) != (ssize_t)sizeof(game)) {}
    close(fd);
}

/* Which service is asked before libretro, and which after, for this system. */
static bool any_source(int system, bool before, bool text)
{
    bool seen_libretro = false;
    for (int i = 0; i < SOURCES; i++) {
        int s = chosen.order[i];
        if (s == S_LIBRETRO)
            seen_libretro = chosen.on[s];
        else if (usable(s) && covers(s, system) && seen_libretro != before && (!text || s != S_STEAMGRIDDB))
            return true;
    }
    return false;
}

/* With the lock held. The job's place in line is counted as one to fetch. */
static void wish_for(int game, const struct job *libretro, bool box, bool text)
{
    struct wish *w = calloc(1, sizeof(*w));
    if (!w || (libretro && !(w->libretro = malloc(sizeof(*libretro))))) {
        free(w);
        box ? given_up++ : extras_failed++;
        return;
    }
    if (libretro)
        *w->libretro = *libretro;
    w->game = game, w->box = box, w->text = text;
    *last_wish = w, last_wish = &w->next;
    open_jobs++, network_jobs++, wishes_left++;
    pthread_cond_signal(&asker_wake);
    if (network_jobs == 1)
        tell_screen();
}

/* The game's entry as it is now, also one made in this run. s->lock held. */
static struct art_entry entry_now(struct store *s, int g)
{
    const struct art_entry *e = games[g].place >= 0 ? &s->entry[games[g].place] : store_find(s, games[g].hash);
    return e ? *e : (struct art_entry){ .game = games[g].hash };
}

static void describe_text(int g, const char *text)
{
    struct store *s = &systems[games[g].system].store;
    struct art_about about = { 0 };
    struct art_entry at = { 0 };
    pthread_mutex_lock(&s->lock);
    struct art_entry e = entry_now(s, g);
    pthread_mutex_unlock(&s->lock);
    if (e.about && pread(s->pix, &about, sizeof(about), (off_t)e.about * ART_UNIT) != (ssize_t)sizeof(about))
        memset(&about, 0, sizeof(about));
    snprintf(about.text, sizeof(about.text), "%s", text);
    if (!store_add(s, &about, sizeof(about), &at)) {
        pthread_mutex_lock(&lock);
        card_full();
        pthread_mutex_unlock(&lock);
        return;
    }
    pthread_mutex_lock(&s->lock);
    e = entry_now(s, g);                            /* its picture may have arrived */
    e.about = at.at;
    memset(e.about_sum, 0, sizeof(e.about_sum));    /* describe() writes it again, with the text */
    store_set(s, &e, &games[g].place);
    pthread_mutex_unlock(&s->lock);
}

/* The picture's bytes go the same way as libretro's: to the makers. */
static bool fetch_picture(CURL *c, int s, const char *url, int g, struct answer *a, bool *broke)
{
    bool ours = !strncmp(url, "https://", 8) || getenv("BIRD_SOURCE_HOST");
    if (!ours || !asked(s, c, url, NULL, NULL, a))
        return false;
    struct job *j = calloc(1, sizeof(*j));
    if (!j) {
        *broke = true;                 /* try again instead of remembering a miss */
        return false;
    }
    j->system = games[g].system, j->set = -1, j->game = g, j->kind = 'B';
    j->picture = art_hash(url);
    j->data = (uint8_t *)a->data, j->size = a->size;
    a->data = NULL, a->room = a->size = 0;
    pthread_mutex_lock(&lock);
    queue_ready(j);
    open_jobs++, network_jobs++;
    pthread_mutex_unlock(&lock);
    return true;
}

static void answer_wish(CURL *c, struct wish *w, struct answer *a)
{
    int g = w->game, system = games[g].system;
    const char *path = games[g].path, *name = strrchr(path, '/') + 1, *dot = strrchr(name, '.');
    char stem[512];
    bool box = w->box, text = w->text, broke = false;
    snprintf(stem, sizeof(stem), "%.*s", (int)(dot && dot - name < 500 ? dot - name : 500), name);
    for (int i = 0; i < SOURCES && (box || text) && !stop; i++) {
        int s = chosen.order[i];
        struct found f = { 0 };
        if (s == S_LIBRETRO) {
            if (box && w->libretro && chosen.on[s]) {
                pthread_mutex_lock(&lock);
                if (push(&jobs, &job_count, &job_room, w->libretro)) {
                    open_jobs++, network_jobs++;
                    w->libretro = NULL, box = false;
                    pthread_cond_signal(&network_wake);
                    curl_multi_wakeup(multi);
                } else
                    broke = true;
                pthread_mutex_unlock(&lock);
            }
            continue;
        }
        if (!usable(s) || !covers(s, system) || (!box && (s == S_STEAMGRIDDB)))
            continue;
        if (asked_of[s].out) {
            broke = true;
            continue;
        }
        if (s == S_ARCADE)
            ask_arcade(c, stem, &f, a);
        else if (s == S_IGDB)
            ask_igdb(c, stem, systems[system].directory, &f, a);
        else
            ask_steamgriddb(c, stem, &f, a);
        if (text && *f.text)
            describe_text(g, f.text), text = false;
        if (box && *f.image && fetch_picture(c, s, f.image, g, a, &broke))
            box = false;
        broke = broke || asked_of[s].out || asked_of[s].fails;
    }
    pthread_mutex_lock(&lock);
    if (!stop) {
        if (w->box && box) {
            if (broke)
                given_up++, games[g].settled = true;    /* not looked at: tried again next time */
            else {
                miss(games[g].hash);
                settle(g, false);
            }
        } else if (w->text && text && !w->box && !broke)
            miss(games[g].hash);
    }
    open_jobs--, network_done++, wishes_left--;
    pthread_cond_signal(&network_wake);
    curl_multi_wakeup(multi);
    pthread_mutex_unlock(&lock);
    free(w->libretro);
    tell_screen();
}

static void *asker(void *unused)
{
    CURL *c = curl_easy_init();
    struct answer a = { 0 };
    (void)unused;
    while (c) {
        pthread_mutex_lock(&lock);
        while (!stop && (!wishes || !online || lost || full || ready_count > WAITING))
            pthread_cond_wait(&asker_wake, &lock);
        struct wish *w = stop ? NULL : wishes;
        if (w && !(wishes = w->next))
            last_wish = &wishes;
        pthread_mutex_unlock(&lock);
        if (!w)
            break;
        answer_wish(c, w, &a);
        free(w);
    }
    free(a.data);
    curl_easy_cleanup(c);
    explicit_bzero(igdb_token, sizeof(igdb_token));
    return NULL;
}
