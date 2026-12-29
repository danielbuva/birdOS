/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * What the browser keeps (apps/browser/kept.h): bookmarks, and settings that
 * decide whether the person stays signed in. Damaged, or not readable at all.
 * GLib opens the files itself, so a card that fails is told to GLib's caller. */
#include "card.h"
#include <glib.h>
static double zoom = 1;
static bool block = true, keep, scripts = true;
static GPtrArray *kept;
#include "../../../apps/browser/kept.h"

static bool unreadable;
gboolean __real_g_file_get_contents(const char *, char **, gsize *, GError **);
gboolean __wrap_g_file_get_contents(const char *path, char **text, gsize *size, GError **error)
{
    if (!unreadable)
        return __real_g_file_get_contents(path, text, size, error);
    g_set_error_literal(error, G_FILE_ERROR, G_FILE_ERROR_IO, "Input/output error");
    return false;
}

#define HOME "/storage/.config/bird-apps/browser/web"
static bool *forgets;

static int running(void *data)
{
    load_settings();
    load_pages();
    *forgets = !keep && keep_said;
    /* A change of each. */
    zoom = 1.5;
    save_settings();
    g_ptr_array_add(kept, g_strdup("https://new.example/\tNew one"));
    save_pages();
    return 0;
}

static void one_case(void)
{
    static const char settings[] = "size 125\nblock 1\nkeep 1\nscripts 1\n";
    static char pages[4000];
    const char *line = pages;
    int count = 1 + (int)chance(30);
    size_t n = 0, size[2], now = 0;
    enum damage how = chance(DAMAGES);
    for (int i = 0; i < count; i++)
        n += (size_t)sprintf(pages + n, "https://site%d.example/a?b=%d\tSite %d \xc3\xa9\n", i, i * 7, i);
    uint8_t *bytes[2] = { damaged(settings, sizeof(settings) - 1, how, &size[0]), damaged(pages, n, how, &size[1]) };
    card_put(HOME "/settings", bytes[0], size[0]);
    card_put(HOME "/pages", bytes[1], size[1]);
    setenv("HOME", card_path(HOME), 1);
    unreadable = !chance(5);
    doing("%s%s", damage_names[how], unreadable ? ", not readable" : "");
    *forgets = false;
    in_child(running, NULL);
    if (*forgets && !memmem(bytes[0], size[0], "keep 0", 6) && !memmem(bytes[0], size[0], "keep -", 6) && how != ONE_BIT && how != SOME_BYTES && how != NUMBER)
        bad("the sign-ins would go");
    if (unreadable && (!card_is(HOME "/settings", bytes[0], size[0]) || !card_is(HOME "/pages", bytes[1], size[1])))
        bad("written over, though nobody could read it");
    char *after = card_get(HOME "/pages", &now);
    for (const char *end; (end = strchr(line, '\n')); line = end + 1) {
        const uint8_t *was = memmem(bytes[1], size[1], line, (size_t)(end - line) + 1);
        if (was && (was == bytes[1] || was[-1] == '\n') && (!after || !memmem(after, now, line, (size_t)(end - line) + 1)))
            bad("a bookmark is gone: %.*s", (int)(end - line), line);
    }
    if (memchr(bytes[1], 0, size[1]) && !unreadable && !card_is(HOME "/pages.damaged", bytes[1], size[1]))
        bad("no copy of the damaged bookmarks");
    after = (free(after), card_get(HOME "/settings", &now));
    /* What it writes is understood the next time. */
    if (!unreadable && (!after || memcmp(after, "size 150\n", 9)))
        bad("the settings were not kept");
    free(after);
    free(bytes[0]);
    free(bytes[1]);
}

int main(int argc, char **argv)
{
    forgets = mmap(NULL, 1, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    return run_cases(argc, argv);
}
