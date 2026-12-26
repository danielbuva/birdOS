/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * A game's box art, from the files the scraper app made (docs/SCRAPER.md).
 * Without that app, or without a picture of the game, there is none. */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wparentheses" /* sums before shifts, as the header means */
#include "../scraper/bird-art.h"
#pragma GCC diagnostic pop

#define ART_DIR "/storage/bird-data/Bird/app-files/scraper"

static void *read_part(const char *path, long at, size_t size)
{
    FILE *f = bird_read(path);
    if (!f && errno != ENOENT)
        kit_message("PLAYTIME", "Couldn't open it.");
    void *data = f ? malloc(size) : NULL;
    if (data && (fseek(f, at, SEEK_SET) || fread(data, 1, size, f) != size)) {
        free(data);
        data = NULL;
    }
    if (f)
        fclose(f);
    return data;
}

/* XRGB pixels of the game's picture, to be freed, or NULL. */
static uint32_t *cover(const char *game, int *width, int *height)
{
    const char *folder = getenv("BIRD_PLAYTIME_ART");
    char name[512], system[32];
    struct art_entry entry = {0};
    art_u64 newest = 0;
    if (!folder)
        folder = ART_DIR;
    system_of(system, sizeof(system), game);
    /* Two files hold the table in turns: the newest whole one counts. */
    for (int i = 0; i < 2; i++) {
        struct stat st;
        snprintf(name, sizeof(name), "%s/%s.%c", folder, system, "ab"[i]);
        if (stat(name, &st) || st.st_size < (long)sizeof(struct art_head) || st.st_size > (4 << 20))
            continue;
        void *table = read_part(name, 0, st.st_size);
        art_u64 serial = table ? art_check(table, st.st_size) : 0;
        if (serial > newest) {
            const struct art_entry *found = art_find(table, art_hash(game));
            newest = serial;
            entry = found ? *found : (struct art_entry){0};
        }
        free(table);
    }
    if (!entry.width || !entry.height || entry.width > ART_WIDTH || entry.height > ART_HEIGHT)
        return NULL;
    snprintf(name, sizeof(name), "%s/%s.pix", folder, system);
    void *blocks = read_part(name, art_offset(&entry, 0), art_bytes(entry.width, entry.height));
    uint32_t *pixels = blocks ? malloc(entry.width * entry.height * sizeof(*pixels)) : NULL;
    if (pixels) {
        art_draw(pixels, entry.width, blocks, entry.width, entry.height);
        *width = entry.width;
        *height = entry.height;
    }
    free(blocks);
    return pixels;
}
