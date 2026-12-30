/* Every setting's row on every page of the menu, in every language: it says a value, and
 * each value has a bounded place beside its name, in the normal menu letters. Run by test-setting-values.py. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main

/* Real normal change: the value grows past its slot, scrolls, and shrinks.
 * No storage write: show_setting is the renderer before the writer. */
static int changing_value_scroll(void) {
    fb=film_screen;
    framebuffer_path=FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    if (!use_language(0)) return 0;
    const u32 node=MENU_NODE_MANAGE_BATTERY_OFF;
    (void)go_to_menu_page(MENU_NODE_MANAGE_BATTERY,node);
    if(menu_row[selection]!=node) return 0;
    (void)set_setting_value(node,2); /* 1 HOUR */
    draw_screen();
    if(selected_text_scroll.length!=6 || selected_text_scroll.deadline_ms) return 0;
    show_setting(node,3); /* 4 HOURS */
    if(selected_text_scroll.length!=7 || !selected_text_scroll.deadline_ms ||
       selected_text_scroll.offset || strcmp(selected_text_scroll.text,"4 HOURS")) {
        puts("selected value did not reset and arm scrolling");return 0;
    }
    static u8 before[RG34XX_FB_BYTES];
    memcpy(before,film_screen,sizeof(before));
    int y=MENU_CONTENT_Y+5+(int)(selection-viewport_first(view,selection))*MENU_ROW_SPACING;
    int x=scroll_x;
    film_ms=selected_text_scroll.deadline_ms;
    if(!service_selected_text_scroll()||selected_text_scroll.offset!=1) return 0;
    for(int row=y;row<y+MENU_TEXT_WINDOW_H;row++){
        size_t start=(size_t)row*RG34XX_FB_STRIDE+MENU_TEXT_X*4U;
        if(memcmp(before+start,film_screen+start,(size_t)(x-MENU_TEXT_X)*4U))return 0;
    }
    /* An unchanged refresh must not restart the active scroll. */
    if(set_setting_value(node,3)||selected_text_scroll.offset!=1)return 0;
    show_setting(node,4); /* 5 MIN */
    if(selected_text_scroll.length!=5 || selected_text_scroll.deadline_ms ||
       selected_text_scroll.offset || strcmp(selected_text_scroll.text,"5 MIN"))return 0;
    memcpy(before,film_screen,sizeof(before));
    draw_screen();
    for(int row=y;row<y+MENU_TEXT_WINDOW_H;row++){
        size_t start=(size_t)row*RG34XX_FB_STRIDE;
        if(memcmp(before+start,film_screen+start,RG34XX_FB_STRIDE))return 0;
    }
    return 1;
}

int main(int argc, char **argv) {
    u32 rows = 0U, bad = 0U;
    if (argc != 2) return 2;
    film_root = argv[1];
    storage_ready = 1;
    for (u32 tongue = 0U; tongue < menu_setting[SETTING_LANGUAGE].count; tongue++) {
        const char *code = tongue ? menu_setting[SETTING_LANGUAGE].choice[tongue].value : "en";
        if (!use_language(tongue)) {
            printf("%s: its words were not read\n", code);
            return 1;
        }
        for (u32 page = 1U; page < MENU_NODE_COUNT; page++) {
            if (menu_node[page].kind != MENU_KIND_PAGE) continue;
            view = VIEW_MENU;
            menu_page = page;
            menu_row_count = menu_page_rows(page, menu_row, &menu_row_muted);
            (void)read_page_settings();
            for (u32 row = 0U; row < menu_row_count; row++) {
                u32 node = menu_row[row], index = menu_node[node].target, start;
                u32 label = (u32)string_length(menu_node[node].label);
                struct row_value value;
                if (menu_node[node].kind != MENU_KIND_SETTING) continue;
                rows++;
                start = setting_value[index];
                if (!row_value_of(item_name(ITEM_NODE | node), &value) || !value.length) {
                    printf("%s: %s says no value\n", code, menu_node[node].label);
                    bad++;
                    continue;
                }
                /* Around once, as with the right button. */
                for (u32 at = start, turn = 0U; turn < 40U; turn++) {
                    (void)set_setting_value(node, at);
                    int left, right;
                    if (!menu_row_value(item_name(ITEM_NODE | node), &value, &left, &right) ||
                        !value.length || !value.room || value.room > value.length ||
                        !value.label || value.label > label || value.label + value.room >= MENU_LIST_TEXT_LIMIT ||
                        left != MENU_TEXT_X || right != MENU_VALUE_RIGHT || text_scale_x != MENU_ITEM_SCALE_X) {
                        printf("%s: does not fit: %s\n", code, item_name(ITEM_NODE | node));
                        bad++;
                    }
                    text_scale_x = MENU_ITEM_SCALE_X;
                    at = next_setting_value(index, at, 1);
                    if (at == start) break;
                }
            }
        }
    }
    if(!changing_value_scroll()) {puts("normal AUTO SHUTDOWN value-scroll transition failed");bad++;}
    else puts("PASS ordinary value change rebind, scroll, unchanged refresh and shrink");
    printf("%u rows, %u languages\n", rows, menu_setting[SETTING_LANGUAGE].count);
    return bad || rows < 200U;
}
