/* SPDX-License-Identifier: GPL-2.0-or-later
 * The two small files of the browser, its settings and the person's bookmarks. Part of browse.c, on
 * its own so that a host test can damage them (tools/damaged/apps/browser.c). One that the card can't
 * read is never written over. */
#ifndef BROWSER_KEPT_H
#define BROWSER_KEPT_H
#include <errno.h>
#include <sys/stat.h>

static bool settings_unread, pages_unread;
static bool keep_said;              /* whether to stay signed in: chosen, or there are no settings yet */

static bool save(const char *name, const char *text, gssize size)
{
    char *path = g_build_filename(g_getenv("HOME"), name, NULL);
    GError *error = NULL;
    bool ok = g_file_set_contents_full(path, text, size, G_FILE_SET_CONTENTS_CONSISTENT | G_FILE_SET_CONTENTS_DURABLE, 0600, &error);
    if (!ok)
        g_warning("%s", error->message);
    g_clear_error(&error);
    g_free(path);
    return ok;
}

/* NULL without unread: there is none. */
static char *load(const char *name, gsize *size, bool *unread)
{
    char *path = g_build_filename(g_getenv("HOME"), name, NULL), *text = NULL;
    GError *error = NULL;
    *unread = !g_file_get_contents(path, &text, size, &error) && !g_error_matches(error, G_FILE_ERROR, G_FILE_ERROR_NOENT);
    g_clear_error(&error);
    g_free(path);
    return text;
}

/* A block that never reached the card reads as zeros. The line it cut ends there. */
static bool zeros_out(char *text, gsize size)
{
    char *zero = text;
    bool any = false;
    while ((zero = memchr(zero, 0, size - (gsize)(zero - text))))
        *zero = '\n', any = true;
    return any;
}

static void save_settings(void)
{
    if (settings_unread)
        return;
    char *text = g_strdup_printf("size %d\nblock %d\n%sscripts %d\n", (int)(zoom * 100), block,
                                 !keep_said ? "" : keep ? "keep 1\n" : "keep 0\n", scripts);
    save("settings", text, -1);
    g_free(text);
}

static void load_settings(void)
{
    gsize size;
    char *text = load("settings", &size, &settings_unread), *line;
    int value;
    keep_said = !text && !settings_unread;
    if (text) {
        bool damaged = zeros_out(text, size);
        if ((line = strstr(text, "size ")) && sscanf(line, "size %d", &value) == 1 && value >= 75 && value <= 300)
            zoom = value / 100.;
        if ((line = strstr(text, "block ")) && sscanf(line, "block %d", &value) == 1)
            block = value;
        /* Off removes saved data. Accept only one whole line written by save_settings. */
        if (!damaged && (line = strstr(text, "keep ")) && (line == text || line[-1] == '\n') &&
            (line[5] == '0' || line[5] == '1') && line[6] == '\n' && !strstr(line + 7, "keep ")) {
            keep = line[5] == '1';
            keep_said = true;
        }
        if ((line = strstr(text, "scripts ")) && sscanf(line, "scripts %d", &value) == 1)
            scripts = value;
    }
    g_free(text);
}

static void save_pages(void)
{
    if (pages_unread)
        return;
    GString *text = g_string_new("");
    for (guint i = 0; i < kept->len; i++)
        g_string_append_printf(text, "%s\n", (char *)kept->pdata[i]);
    save("pages", text->str, -1);
    g_string_free(text, TRUE);
}

static void load_pages(void)
{
    gsize size;
    char *text = load("pages", &size, &pages_unread), *whole = text ? g_memdup2(text, size) : NULL;
    kept = g_ptr_array_new_with_free_func(g_free);
    bool damaged = text && zeros_out(text, size);
    char **lines = g_strsplit(text ? text : pages_unread ? "" : "https://itch.io/games/free\tItch.io, free games\n"
        "https://portmaster.games/games.html\tPortMaster, all ports\n"
        "https://en.wikipedia.org/\tWikipedia\n", "\n", -1);
    for (int i = 0; lines[i]; i++)
        if (strchr(lines[i], '\t'))
            g_ptr_array_add(kept, g_strdup(lines[i]));
        else
            damaged |= *lines[i];
    g_strfreev(lines);
    /* What is not a bookmark goes with the next change, so the file as it is stays beside it once. */
    if (damaged) {
        char *path = g_build_filename(g_getenv("HOME"), "pages.damaged", NULL);
        struct stat st;
        if (!lstat(path, &st))
            pages_unread = !S_ISREG(st.st_mode) || !st.st_size;
        else
            pages_unread = errno != ENOENT || !save("pages.damaged", whole, (gssize)size);
        g_free(path);
    }
    g_free(whole);
    g_free(text);
}
#endif
