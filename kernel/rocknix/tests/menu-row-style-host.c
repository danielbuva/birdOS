/* Real plain menu on a generated ordinary card, rendered in memory. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main

static void shot(const char *folder, const char *name) {
    char path[512];
    snprintf(path, sizeof(path), "%s/%s.raw", folder, name);
    FILE *out = fopen(path, "wb");
    if (!out || fwrite(film_screen, 1, sizeof(film_screen), out) != sizeof(film_screen) || fclose(out))
        exit(2);
}

int main(int argc, char **argv) {
    if (argc != 3 && argc != 4) return 2;
    film_root = argv[1]; fb = film_screen;
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    storage_ready = 1; battery_percent = 64;
    if (!use_language(0)) return 3;
    const u32 pages[] = {MENU_NODE_MANAGE, MENU_NODE_MANAGE_BATTERY, MENU_NODE_MANAGE_GAMES, MENU_NODE_MANAGE_SCREEN};
    const u32 rows[] = {MENU_NODE_MANAGE_PLAYERS, MENU_NODE_MANAGE_BATTERY_OFF, MENU_NODE_MANAGE_GAMES_POWER, MENU_NODE_MANAGE_SCREEN_PIP};
    const char *names[] = {"settings", "battery", "games", "screen-sound"};
    for (u32 i = 0; i < 4; i++) {
        (void)go_to_menu_page(pages[i], rows[i]);
        if (menu_page != pages[i] || menu_row[selection] != rows[i]) return 4;
        if (!i) read_player_name();
        draw_screen();
        shot(argv[2], names[i]);
        if (argc == 4) {
            /* Selected value uses different ink, and is compact in the row. */
            const u32 *pixels = (const u32 *)(const void *)film_screen;
            int top = MENU_CONTENT_Y + (int)(selection - viewport_first(view, selection)) * MENU_ROW_SPACING;
            u32 count = 0U;
            for (int y = top; y < top + MENU_ROW_H; y++)
                for (int x = MENU_TEXT_X; x < MENU_VALUE_RIGHT; x++)
                    count += (pixels[y * RG34XX_FB_WIDTH + x] & 0xffffffU) == 0x564043U;
            if (!count) return 5;
        }
        unsigned repeats = getenv("BIRD_STYLE_BENCH") ? 3000U : 0U;
        struct launcher_palette palette;
        load_launcher_palette(&palette);
        for (unsigned n = 0; n < repeats; n++) draw_content_rows(&palette, 0U, MENU_PAGE_ROWS);
    }
    if (argc == 4) {
        /* The actual Recent List choice keeps a chevron on each side of
         * its compact 18, not at the old 18-pixel letter geometry. */
        (void)go_to_menu_page(MENU_NODE_MANAGE_APPEARANCE,MENU_NODE_MANAGE_GAMES_RECENT);
        (void)set_setting_value(MENU_NODE_MANAGE_GAMES_RECENT,18U);
        draw_screen();
        int y=MENU_CONTENT_Y+(int)(selection-viewport_first(view,selection))*MENU_ROW_SPACING+15;
        const u32 *pixels=(const u32 *)(const void *)film_screen;
        u32 back=pixels[(y-9)*RG34XX_FB_WIDTH+MENU_ROW_LEFT+2];
        if(pixels[y*RG34XX_FB_WIDTH+MENU_VALUE_RIGHT-2*6*MENU_VALUE_SCALE-17]==back ||
           pixels[y*RG34XX_FB_WIDTH+MENU_VALUE_RIGHT+10]==back){
            fprintf(stderr,"recent node=%u selection=%u text=%s y=%d back=%x left=%x right=%x\n",
               selected_node(),selection,item_name(item_on_row(selection)),y,back,
               pixels[y*RG34XX_FB_WIDTH+MENU_VALUE_RIGHT-2*6*MENU_VALUE_SCALE-17],
               pixels[y*RG34XX_FB_WIDTH+MENU_VALUE_RIGHT+10]);return 8;
        }
        /* An ordinary long profile name should scroll just the right value,
         * and the incremental draw must equal the full redraw. */
        (void)go_to_menu_page(MENU_NODE_MANAGE, MENU_NODE_MANAGE_PLAYERS);
        strcpy(players_text, "PROFILES  A LONG ORIGINAL PROFILE NAME");
        reset_selected_text_scroll();
        draw_screen();
        (void)current_selected_text();
        if (selected_text_scroll.length <= scroll_letters) return 6;
        if(!selected_text_scroll.deadline_ms)return 6;
        film_ms=selected_text_scroll.deadline_ms;
        if(!service_selected_text_scroll()||selected_text_scroll.offset!=1U)return 6;
        static u8 before[sizeof(film_screen)];
        memcpy(before, film_screen, sizeof(before));
        draw_screen();
        if (memcmp(before, film_screen, sizeof(before))) return 7;
        puts("PASS four selected value shades, Recent List chevrons and incremental profile scroll");
    }
    return 0;
}
