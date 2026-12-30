/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Valid generated language packs, every ordered pair in the actual reader. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main
#include <assert.h>

#define LANGS 10
static const char **slots[MENU_TEXT_COUNT];
static char *baseline[LANGS][MENU_TEXT_COUNT];
static u8 *glyphs[LANGS];
static size_t glyph_bytes[LANGS];
static u8 *pictures[LANGS];

/* The ordinary row names and parents are from the selected built-in manifests;
 * only their catalog text is present, never executable applications. */
static const struct { const char *address, *label; u32 parent; } apps[] = {
    {"app:clock", "CLOCK", MENU_NODE_TOOLS},
    {"app:clock/calendar", "CALENDAR", MENU_NODE_TOOLS},
    {"app:calculator", "CALCULATOR", MENU_NODE_TOOLS},
    {"app:battery", "HISTORY", MENU_NODE_MANAGE_BATTERY},
    {"app:photos", "PHOTOS", MENU_NODE_WATCH},
    {"app:radio", "RADIO", MENU_NODE_LISTEN},
    {"app:tv", "TV", MENU_NODE_WATCH},
    {"app:patches", "TRANSLATIONS", MENU_NODE_MANAGE_GAMES},
    {"app:screen", "SCREEN COLORS", MENU_NODE_MANAGE_SCREEN},
};
static unsigned tag;
static void compare_apps(void)
{
    assert(menu_node_count == MENU_NODE_COUNT + sizeof(apps)/sizeof(apps[0]));
    assert(app_rows_tag == tag);
    for (unsigned i = 0; i < sizeof(apps)/sizeof(apps[0]); i++) {
        u32 node = find_menu_node(apps[i].address, (u32)strlen(apps[i].address));
        assert(node == MENU_NODE_COUNT + i);
        assert(!strcmp(menu_node[node].label, apps[i].label));
        assert(!strcmp(menu_node[node].app, apps[i].address));
        assert(menu_node[node].parent == apps[i].parent);
    }
}


static size_t glyph_size(void)
{
    return menu_glyphs ? 1U + 8U * menu_glyphs[0] + 24U * menu_wide_glyphs : 0;
}

static void render(void)
{
    rectangle(0, 0, 720, 480, 0);
    draw_text(36, 30, menu_node[MENU_NODE_PLAY].label, 2, 0xffffff);
    draw_text(36, 70, menu_node[MENU_NODE_MANAGE].label, 2, 0xffffff);
    draw_text(36, 110, menu_node[MENU_NODE_FAVORITES].label, 2, 0xffffff);
    draw_text(36, 150, menu_word[WORD_BACK], 2, 0xffffff);
}

static void remember(unsigned lang)
{
    assert(use_language(lang));
    for (unsigned i = 0; i < MENU_TEXT_COUNT; i++) {
        baseline[lang][i] = strdup(*slots[i]);
        assert(baseline[lang][i]);
    }
    glyph_bytes[lang] = glyph_size();
    if (glyph_bytes[lang]) {
        glyphs[lang] = malloc(glyph_bytes[lang]);
        assert(glyphs[lang]);
        memcpy(glyphs[lang], menu_glyphs, glyph_bytes[lang]);
    }
    render();
    pictures[lang] = malloc(sizeof(film_screen));
    assert(pictures[lang]);
    memcpy(pictures[lang], film_screen, sizeof(film_screen));
}

static void compare(unsigned lang)
{
    assert(use_language(lang) && language == lang);
    compare_apps();
    for (unsigned i = 0; i < MENU_TEXT_COUNT; i++)
        assert(!strcmp(baseline[lang][i], *slots[i]));
    assert(glyph_size() == glyph_bytes[lang]);
    if (glyph_bytes[lang]) assert(!memcmp(glyphs[lang], menu_glyphs, glyph_bytes[lang]));
    else assert(!menu_glyphs);
    render();
    assert(!memcmp(pictures[lang], film_screen, sizeof(film_screen)));
}

int main(int argc, char **argv)
{
    assert(argc == 2 && menu_setting[SETTING_LANGUAGE].count == LANGS);
    film_root = argv[1];
    fb = film_screen;
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    read_app_rows();
    tag = app_rows_tag;
    compare_apps();
    menu_text_slots(slots);
    for (unsigned a = 0; a < LANGS; a++) remember(a);
    for (unsigned a = 0; a < LANGS; a++) {
        for (unsigned b = 0; b < LANGS; b++) {
            compare(a);
            compare(b);
        }
    }
    for (unsigned a = 0; a < LANGS; a++) {
        free(pictures[a]);
        free(glyphs[a]);
        for (unsigned i = 0; i < MENU_TEXT_COUNT; i++) free(baseline[a][i]);
    }
    printf("%u ordered pairs; %u exact text comparisons; %u glyph/frame checks; %u app-row checks\n",
           LANGS*LANGS, 2*LANGS*LANGS*MENU_TEXT_COUNT, 2*LANGS*LANGS, 2*LANGS*LANGS*(unsigned)(sizeof(apps)/sizeof(apps[0])));
    return 0;
}
