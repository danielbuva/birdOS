/* The birdOS app store (docs/APPS.md): Settings > Applications.
 *
 * Without arguments it is the screen. With them it does one thing, for tests
 * and the developer link. Nothing of it runs while it is closed. */
#define _GNU_SOURCE
#include "bird-store.h"
#include "bird-store-screen.h"

#ifndef STORE_CMDLINE
#define STORE_CMDLINE "/proc/cmdline"
#endif
#ifndef STORE_RELEASES
#define STORE_RELEASES "/flash/bird-releases"
#endif

/* A file of the running build: its keys, and where it looks for news. */
static bool release_file(char *path, size_t size, const char *name)
{
    char line[4096], *next = line, *word;
    int fd = open(STORE_CMDLINE, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, line, sizeof(line) - 1);
    if (fd >= 0)
        close(fd);
    if (n <= 0)
        return false;
    line[n] = 0;
    while ((word = strsep(&next, " \n")))
        if (!strncmp(word, "bird_release=v", 14) && !strchr(word + 13, '/') && strlen(word) < 80) {
            snprintf(path, size, STORE_RELEASES "/%s/update/%s", word + 13, name);
            return true;
        }
    return false;
}

/* Apps are signed with the apps key; languages with the build's own, as its
 * updates are (docs/LANGUAGES.md). */
static bool own_trust(const char *name)
{
    char path[256];
    return release_file(path, sizeof(path), name) && store_trust(path);
}

/* A release build names where its newest update is; the language list is the
 * file beside it. A development build names no place and never asks. */
static const char *language_url(void)
{
    static char url[400];
    char path[256];
    if (!release_file(path, sizeof(path), "newest") || app_load(path, url, sizeof(url) - 16) <= 0)
        return NULL;
    url[strcspn(url, "\r\n")] = 0;
    char *slash = strrchr(url, '/');
    if (!slash || strcmp(slash + 1, "newest"))
        return NULL;
    strcpy(slash + 1, "languages");
    return url;
}

static bool print_progress(const char *what, u64 done, u64 total)
{
    static const char *last;
    static u64 step;
    if (last != what || done >> 24 != step)
        fprintf(stderr, "%s %llu of %llu\n", what, done, total);
    last = what;
    step = done >> 24;
#ifdef STORE_TEST
    const char *stop = getenv("STORE_STOP");
    if (stop && !strcmp(what, stop) && done)
        return false;
#endif
    return true;
}

/* Every group of extra files an installed app still lacks, or one by its label. */
static const char *extras(const char *id, const char *wanted)
{
    static struct app_package p;
    static char list[APP_LIST_TEXT + 1];
    char path[512], line[1200], *f[APP_FIELDS];
    unsigned long number;
    uint64_t bytes;
    const char *at = p.text, *why = NULL;
    if (!app_list(list) || !app_find(list, id, &number, &bytes))
        return "NOT INSTALLED";
    app_file(path, sizeof(path), id, number);
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    bool ok = fd >= 0 && app_read(fd, &p);
    if (fd >= 0)
        close(fd);
    if (!ok)
        return SAY_DAMAGED;
    while (!why && app_line(&at, "get", line, sizeof(line), f) == 7)
        if (!wanted || !strcmp(wanted, f[2]))
            why = store_extra(id, f);
    return why;
}

int main(int argc, char **argv)
{
    static char text[STORE_CATALOGUE_TEXT + 1];
    struct store_offer offer;
    const char *why = "USE: index, list, add FILE, remove ID [settings], refresh, get ID, extra ID [LABEL], languages, language refresh|get CODE|remove CODE, folders";
    const char *verb = argc > 1 ? argv[1] : "";
    store_tick = print_progress;
    bool words = !strncmp(verb, "language", 8);
    if (!own_trust(words ? "trust.pubs" : "apps.pubs"))
        fputs("no key for this in the build\n", stderr);
    if (argc == 1)
        return screen();
    if (argc == 2 && !strcmp(verb, "languages"))
        return languages_screen(language_url());
    if (argc == 2 && !strcmp(verb, "folders"))
        return folders_screen();
    if (argc == 2 && !strcmp(verb, "index"))
        why = store_index();
    else if (argc == 2 && !strcmp(verb, "list"))
        why = app_list(text) ? (fputs(text, stdout), NULL) : "NO LIST";
    else if (argc == 3 && !strcmp(verb, "add"))
        why = store_add(argv[2]);
    else if ((argc == 3 || argc == 4) && !strcmp(verb, "remove"))
        why = store_remove(argv[2], argc == 4 && !strcmp(argv[3], "settings"));
    else if (argc == 2 && !strcmp(verb, "refresh"))
        why = store_refresh();
    else if (argc == 3 && !strcmp(verb, "get"))
        why = app_load(STORE_CATALOGUE, text, sizeof(text)) <= 0 || !store_offered(text, argv[2], &offer) ?
              "NOT IN THE CATALOG" : store_download(&offer);
    else if (argc == 3 && !strcmp(verb, "language") && !strcmp(argv[2], "refresh")) {
        const char *url = language_url();
        why = url ? language_refresh(url) : "THIS BUILD LOOKS NOWHERE";
    } else if (argc == 4 && !strcmp(verb, "language") && !strcmp(argv[2], "get")) {
        struct store_language l;
        why = !language_list(LANGUAGE_LIST, text) || !language_offered(text, argv[3], &l) ?
              "NOT IN THE LIST" : language_download(argv[3], &l);
    } else if (argc == 4 && !strcmp(verb, "language") && !strcmp(argv[2], "remove"))
        why = language_remove(argv[3]);
    else if ((argc == 3 || argc == 4) && !strcmp(verb, "extra"))
        why = extras(argv[2], argc == 4 ? argv[3] : NULL);
    if (why)
        fprintf(stderr, "%s\n", why);
    return why != NULL;
}
