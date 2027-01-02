/* A pocket calculator (apps/calculator/README.md). */
#include "bird-kit.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

enum { COLUMNS = 5, ROWS = 4, ROOM = 64 };
static const char *const keys[ROWS][COLUMNS] = {
    { "7", "8", "9", "/", "(" },
    { "4", "5", "6", "X", ")" },
    { "1", "2", "3", "-", "%" },
    { "0", ".", "=", "+", "DEL" },
};

/* ---- The sum ---- */

static const char *at;
static const char *wrong;       /* why there is no result */

static double sum(void);

static double number(void)
{
    if (*at == '-') {
        at++;
        return -number();
    }
    if (*at == '(') {
        at++;
        double v = sum();
        if (*at == ')')
            at++;               /* open ones close at the end by themselves */
        return v;
    }
    double v = 0, unit = 1;
    int digits = 0;
    for (; *at >= '0' && *at <= '9'; at++, digits++)
        v = v * 10 + (*at - '0');
    if (*at == '.')
        for (at++; *at >= '0' && *at <= '9'; at++, digits++)
            v += (*at - '0') * (unit /= 10);
    if (!digits)
        wrong = "INCOMPLETE CALCULATION";
    return v;
}

/* A number, or a product or quotient of several. *percent: it is one number with %. */
static double term(bool *percent)
{
    double v = number();
    *percent = *at == '%';
    for (;;) {
        while (*at == '%')
            at++, v /= 100;
        if (*at != 'X' && *at != '/' && *at != '(')
            return v;
        char op = *at == '(' ? 'X' : *at++;     /* 2(3+4) */
        *percent = false;
        double next = number();
        while (*at == '%')
            at++, next /= 100;
        if (op == '/' && next == 0 && !wrong)
            wrong = "CAN'T DIVIDE BY ZERO";
        v = op == 'X' ? v * next : v / next;
    }
}

static double sum(void)
{
    bool percent;
    double v = term(&percent);
    while (*at == '+' || *at == '-') {
        char op = *at++;
        double next = term(&percent);
        if (percent)
            next *= v;          /* 200+10% is 220, as on a phone */
        v = op == '+' ? v + next : v - next;
    }
    return v;
}

/* NULL and the result in out, or why there is none. */
static const char *solve(const char *text, char *out, size_t size)
{
    at = text;
    wrong = NULL;
    double v = sum();
    if (*at && !wrong)
        wrong = "INCOMPLETE CALCULATION";
    if (!wrong && !isfinite(v))
        wrong = "TOO LARGE";
    if (!wrong)
        snprintf(out, size, "%.12g", v == 0 ? 0 : v);      /* no -0 */
    return wrong;
}

/* ---- The screen ---- */

#define BODY_Y ((KIT_H - 480) / 2)

static char line[ROOM], above[ROOM + 16];
static bool fresh;              /* the line is a result */
static int row, column;

static void display(void)
{
    int room = KIT_W - 112, right = KIT_W - 56;
    kit_fill(40, 70 + BODY_Y, KIT_W - 80, 100, KIT_PANEL);
    int above_scale = (KIT_NARROW || KIT_TALL) && kit_text_width(above, 2) > room ? 1 : 2;
    kit_text_right(right, 82 + BODY_Y, above_scale, KIT_QUIET, above);
    const char *text = *line ? line : "0";
    int scale = strlen(text) > 25 ? 2 : 4;
    const char *end = text + (strlen(text) > 50 ? strlen(text) - 50 : 0);
    if (KIT_NARROW || KIT_TALL) {
        scale = kit_text_width(text, 4) <= room ? 4 : kit_text_width(text, 2) <= room ? 2 : 1;
        end = text;
    }
    kit_text_right(right, 116 + BODY_Y, scale, KIT_TEXT, end);
}

static void key(int r, int c)
{
    int width = (KIT_W - 80 - (COLUMNS - 1) * 10) / COLUMNS;
    int x = 40 + c * (width + 10), y = 182 + BODY_Y + r * 58;
    bool chosen = r == row && c == column;
    kit_fill(x, y, width, 50, chosen ? KIT_ACTIVE : KIT_PANEL);
    kit_text(x + width / 2 - kit_text_width(keys[r][c], 3) / 2, y + 12, 3, chosen ? KIT_BACK : KIT_TEXT, keys[r][c]);
}

static void equals(void)
{
    char result[32];
    if (!*line)
        return;
    const char *why = solve(line, result, sizeof(result));
    if (why) {
        snprintf(above, sizeof(above), "%s", why);
        return;
    }
    snprintf(above, sizeof(above), "%s =", line);
    /* An exponent can't be typed on, so such a result starts over. */
    snprintf(line, sizeof(line), "%s", result);
    fresh = true;
}

static void erase(void)
{
    if (fresh)
        *line = 0;
    else if (*line)
        line[strlen(line) - 1] = 0;
    fresh = false;
    *above = 0;
}

/* Fixed keys are one character, except the uniquely initialled DEL label. */
static void type(char what)
{
    if (what == '=')
        equals();
    else if (what == 'D')
        erase();
    else {
        bool goes_on = strchr("+-X/%", what);
        if (fresh && (!goes_on || strchr(line, 'e')))
            *line = 0;
        fresh = false;
        size_t length = strlen(line);
        if (length + 1 < sizeof(line)) {
            line[length] = what;
            line[length + 1] = 0;
        }
    }
}

int main(void)
{
    if (!kit_open(0)) {
        fputs("calculator: no panel or no buttons\n", stderr);
        return 1;
    }
    kit_page("CALCULATOR");
    kit_help("A SELECT  X DELETE  Y =  SELECT AC  B BACK");
    for (int r = 0; r < ROWS; r++)
        for (int c = 0; c < COLUMNS; c++)
            key(r, c);
    display();
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT)
            break;
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        int was_row = row, was_column = column;
        if (e.code == KIT_UP)
            row = (row + ROWS - 1) % ROWS;
        else if (e.code == KIT_DOWN)
            row = (row + 1) % ROWS;
        else if (e.code == KIT_LEFT)
            column = (column + COLUMNS - 1) % COLUMNS;
        else if (e.code == KIT_RIGHT)
            column = (column + 1) % COLUMNS;
        else if (e.code == KIT_X)
            erase();
        else if (e.type != KIT_PRESS)
            continue;
        else if (e.code == KIT_B || e.code == KIT_MENU)
            break;
        else if (e.code == KIT_A)
            type(*keys[row][column]);
        else if (e.code == KIT_Y || e.code == KIT_START)
            equals();
        else if (e.code == KIT_SELECT) {
            *line = *above = 0;
            fresh = false;
        } else
            continue;
        if (row != was_row || column != was_column) {
            key(was_row, was_column);
            key(row, column);
        } else
            display();
    }
    kit_close();
    return 0;
}
