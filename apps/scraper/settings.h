/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What the settings page keeps, in the app's own folder: "settings", one
 * choice a line, and "accounts", the person's own sign-ins, readable by
 * nobody else and never written to a log. docs/SCRAPER.md#settings */
#ifndef BIRD_SETTINGS_H
#define BIRD_SETTINGS_H

enum { S_LIBRETRO, S_SCREENSCRAPER, S_THEGAMESDB, S_ARCADE, S_IGDB, S_STEAMGRIDDB, SOURCES };
static const struct source {
    const char *word, *label;
    const char *key[2];         /* what the person signs in with, in "accounts" */
    bool not_yet;               /* needs a key for this program that we don't have */
} sources[SOURCES] = {
    { "libretro", "LIBRETRO", { 0 }, false },
    { "screenscraper", "SCREENSCRAPER", { 0 }, true },
    { "thegamesdb", "THEGAMESDB", { 0 }, true },
    { "arcade", "ARCADE DATABASE", { 0 }, false },
    { "igdb", "IGDB", { "igdb_id", "igdb_secret" }, false },
    { "steamgriddb", "STEAMGRIDDB", { "steamgriddb_key" }, false },
};
static const char *const regions[] = { "usa", "europe", "japan" };

static struct {
    bool boxart, about, replace;
    int region;
    char system[40];            /* a folder of the card, or empty: all */
    int order[SOURCES];
    bool on[SOURCES];
} chosen;

/* A file that is there could not be read: nothing may be written over it. */
static _Thread_local bool line_unread;
static bool settings_unread;

/* The value of "name value" or "name=value" lines. */
static bool line_of(const char *file, const char *name, char *to, size_t size)
{
    size_t length, n = strlen(name);
    char *data = store_read(home_file(file), &length), *rest = data, *line;
    bool found = false;
    *to = 0;
    line_unread |= !data && errno && errno != ENOENT;
    for (size_t i = 0; i < length; i++)         /* a block that never reached the card */
        if (!data[i])
            data[i] = '\n';
    while (!found && rest && (line = strsep(&rest, "\n")))
        if (!strncmp(line, name, n) && (line[n] == ' ' || line[n] == '=')) {
            snprintf(to, size, "%s", line + n + 1);
            found = true;
        }
    free(data);
    return found;
}

/* Before a file is written again: a damaged one stays once as NAME.damaged. */
static bool replaceable(const char *file)
{
    size_t length;
    char *data = store_read(home_file(file), &length);
    bool can = data || !errno || errno == ENOENT;
    if (data && memchr(data, 0, length))
        can = bird_keep_damaged(home_file(file));
    if (data)
        explicit_bzero(data, length);
    free(data);
    return can;
}

static void settings_load(void)
{
    /* Read all six choices from the same file. As in line_of, keep the first
     * occurrence of each key and accept either a space or an equals sign. */
    enum { BOXART, ABOUT, REPLACE, REGION, SYSTEM, ORDER, KEYS };
    static const char *const key[KEYS] = { "boxart", "about", "replace", "region", "system", "sources" };
    size_t size;
    char *text = store_read(home_file("settings"), &size), *rest = text, *word;
    settings_unread = !text && errno && errno != ENOENT;
    for (size_t i = 0; i < size; i++)
        if (!text[i])
            text[i] = '\n';
    const char *value[KEYS] = { 0 };
    while (rest && (word = strsep(&rest, "\n"))) {
        char *start = strpbrk(word, " =");
        if (!start)
            continue;
        *start++ = 0;
        for (int i = 0; i < KEYS; i++)
            if (!value[i] && !strcmp(word, key[i]))
                value[i] = start;
    }
    chosen.boxart = !value[BOXART] || strcmp(value[BOXART], "off");
    chosen.about = value[ABOUT] && !strcmp(value[ABOUT], "on");
    chosen.replace = value[REPLACE] && !strcmp(value[REPLACE], "on");
    const char *region = value[REGION] ? value[REGION] : "";
    chosen.region = !strcmp(region, "europe") ? 1 : !strcmp(region, "japan") ? 2 : 0;
    snprintf(chosen.system, sizeof(chosen.system), "%s", value[SYSTEM] ? value[SYSTEM] : "");
    char order[256];
    snprintf(order, sizeof(order), "%s", value[ORDER] ? value[ORDER] : "");
    free(text);
    rest = order;
    int n = 0;
    bool listed[SOURCES] = { 0 };
    while ((word = strsep(&rest, " ")))
        for (int s = 0; s < SOURCES; s++)
            if (!listed[s] && !strcmp(word + (*word == '-'), sources[s].word))
                listed[s] = true, chosen.order[n++] = s, chosen.on[s] = *word != '-';
    for (int s = 0; s < SOURCES; s++)
        if (!listed[s])
            chosen.order[n++] = s, chosen.on[s] = true;
}

static void settings_save(void)
{
    char text[512];
    int n = snprintf(text, sizeof(text), "boxart %s\nabout %s\nreplace %s\nregion %s\nsystem %s\nsources",
                     chosen.boxart ? "on" : "off", chosen.about ? "on" : "off", chosen.replace ? "on" : "off",
                     regions[chosen.region], chosen.system);
    for (int i = 0; i < SOURCES; i++)
        n += snprintf(text + n, sizeof(text) - (size_t)n, " %s%s", chosen.on[chosen.order[i]] ? "" : "-",
                      sources[chosen.order[i]].word);
    snprintf(text + n, sizeof(text) - (size_t)n, "\n");
    if (!settings_unread && replaceable("settings"))
        home_write("settings", text);
}

static bool account(const char *key, char *to, size_t size)
{
    return line_of("accounts", key, to, size) && *to;
}

static bool signed_in(int s)
{
    char text[200];
    for (int i = 0; i < 2 && sources[s].key[i]; i++)
        if (!account(sources[s].key[i], text, sizeof(text)))
            return false;
    return true;
}

/* Both values at once; NULL or empty signs out. False: nothing was changed. */
static bool account_save(int s, const char *first, const char *second)
{
    char text[2048] = "", kept[200];
    size_t n = 0;
    line_unread = false;
    for (int other = 0; other < SOURCES; other++)
        for (int i = 0; i < 2 && sources[other].key[i]; i++) {
            const char *value = other != s ? (account(sources[other].key[i], kept, sizeof(kept)) ? kept : NULL)
                                : i ? second : first;
            if (value && *value)
                n += (size_t)snprintf(text + n, sizeof(text) - n, "%s=%.190s\n", sources[other].key[i], value);
            if (n >= sizeof(text))
                return false;
        }
    bool saved = !line_unread && replaceable("accounts") && home_write("accounts", text);
    explicit_bzero(text, sizeof(text));
    return saved;
}

static bool usable(int s)
{
    return chosen.on[s] && !sources[s].not_yet && signed_in(s);
}

/* A service that turned a sign-in down, until it is typed again. */
static bool refused(int s)
{
    char name[48];
    snprintf(name, sizeof(name), "%s.refused", sources[s].word);
    return !access(home_file(name), F_OK);
}

static void set_refused(int s, bool is)
{
    char name[48];
    snprintf(name, sizeof(name), "%s.refused", sources[s].word);
    if (is)
        home_write(name, "1\n");
    else
        unlink(home_file(name));
}
#endif
