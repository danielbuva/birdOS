/* Every setting's row on every page of the menu, in every language: it says a value, and
 * each value it can have fits beside its name, as the menu draws it: a long pair in narrower
 * letters. Run by test-setting-values.py. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main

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
                        !value.length || value.room != value.length || value.label != label) {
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
    printf("%u rows, %u languages\n", rows, menu_setting[SETTING_LANGUAGE].count);
    return bad || rows < 200U;
}
