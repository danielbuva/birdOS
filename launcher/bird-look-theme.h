/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The themes of a layout, for a look that names them (LOOK_THEMES). Part of
 * bird-launcher.c. */
#ifdef LOOK_THEMES
/* The colors of this layout the person chose (Settings > Appearance > Theme),
 * 0 being the first. The card keeps them in the file themes.py copies into the
 * start archive (theme-choice-<look>), and /run/bird keeps them for the menu
 * that comes back after a game, so no frame shows other colors first. */
#define LOOK_THEME_CARD LIVE_STORAGE_ROOT "/bird-data/Bird/state/theme-choice-" LOOK_NAME
#define LOOK_THEME_BUILT "/opt/bird/theme/choice"
#define LOOK_THEME_KEPT "/run/bird/theme-" LOOK_NAME
static const char *const look_theme_name[] = {LOOK_THEME_NAMES};
static u32 look_theme;
_Static_assert(sizeof(look_theme_name) / sizeof(*look_theme_name) == LOOK_THEMES, "a name each");

/* 1: the file named a theme, and look_theme is it. */
static __attribute__((noinline, minsize)) int look_read_theme(const char *path) {
    char text[4];
    if (read_small_file(path, text, sizeof(text)) <= 0 || (u32)(text[0] - '0') >= LOOK_THEMES)
        return 0;
    look_theme = (u32)(text[0] - '0');
    return 1;
}

static __attribute__((noinline, minsize)) void look_keep_theme(void) {
    char text[2] = {(char)('0' + look_theme), 0};
    (void)store_setting(LOOK_THEME_KEPT ".tmp", LOOK_THEME_KEPT, text);
}
#endif

#ifdef LOOK_VIEWS
/* The view the person chose with Select, one digit below LOOK_VIEWS whose
 * meaning is the look's own. It is kept like the theme, so it stays after a
 * game, a restart and another theme of the same layout. The card is written
 * after the frame that shows the new view, never before it. */
#define LOOK_VIEW_CARD LIVE_STORAGE_ROOT "/bird-data/Bird/state/view-" LOOK_NAME
#define LOOK_VIEW_KEPT "/run/bird/view-" LOOK_NAME
static u32 look_view;
static int look_view_unsaved;
_Static_assert(LOOK_VIEWS <= 10, "one digit");

static __attribute__((noinline, minsize)) int look_read_view(const char *path) {
    char text[4];
    if (read_small_file(path, text, sizeof(text)) <= 0 || (u32)(text[0] - '0') >= LOOK_VIEWS)
        return 0;
    look_view = (u32)(text[0] - '0');
    return 1;
}

static void look_choose_view(u32 value) { look_view = value, look_view_unsaved = 1; }

static __attribute__((noinline, minsize)) void look_save_view(void) {
    char text[2] = {(char)('0' + look_view), 0};
    look_view_unsaved = 0;
    (void)store_setting(LOOK_VIEW_KEPT ".tmp", LOOK_VIEW_KEPT, text);
    (void)store_setting(LOOK_VIEW_CARD ".tmp", LOOK_VIEW_CARD, text);
}
#endif
