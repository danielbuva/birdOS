/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The four-button code, for the settings and for asking for more time. */
#define CODE_LENGTH 4

/* Four buttons, any but SELECT and MENU, which leave. */
static bool read_code(const char *title, char *code)
{
    int n = 0;
    kit_page(title);
    kit_help("PRESS 4 BUTTONS   SELECT BACK");
    for (;;) {
        kit_fill(0, 200, KIT_W, 40, KIT_BACK);
        kit_text_center(210, 3, KIT_ACTIVE, n == 0 ? "- - - -" : n == 1 ? "* - - -" :
                        n == 2 ? "* * - -" : n == 3 ? "* * * -" : "* * * *");
        if (n == CODE_LENGTH) {
            code[n] = 0;
            return true;
        }
        struct kit_event e = kit_wait(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && (e.code == KIT_SELECT || e.code == KIT_MENU)))
            return false;
        if (e.type == KIT_PRESS && e.code >= KIT_UP && e.code <= KIT_R1)
            code[n++] = 'A' + e.code;
    }
}

/* One that four buttons make. A damaged one would keep everybody out. */
static bool is_code(const char *code)
{
    int n = 0;
    while (code[n] >= 'A' + KIT_UP && code[n] <= 'A' + KIT_R1)
        n++;
    return n == CODE_LENGTH && !code[n];
}

static bool right_code(const char *title, const char *code)
{
    char typed[CODE_LENGTH + 1];
    if (!is_code(code))
        return true;
    if (!read_code(title, typed))
        return false;
    if (!strcmp(typed, code))
        return true;
    kit_message("WRONG CODE", "NOTHING WAS CHANGED.");
    return false;
}

