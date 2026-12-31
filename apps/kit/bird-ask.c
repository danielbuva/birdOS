/* The kit's screens for an app that isn't C (apps/kit/README.md#from-a-script).
 *
 * One screen a line on standard input, fields between tabs; one answer a line
 * on standard output. Or one screen as arguments: the answer is printed and
 * the exit status is 0, or 1 for back. */
#include "bird-kit.h"
#include "bird-preview-words.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define FIELDS 2048
#define LINE 262144

static char input[LINE + 1];
static int have;
static bool ended, once, line_waits;
static struct pollfd in = { .fd = 0, .events = POLLIN };
static char *rows[FIELDS];
static bool paired;

static const char *label(void *data, int row) { (void)data; return rows[paired ? row * 2 : row]; }
static const char *value(void *data, int row) { (void)data; return paired ? rows[row * 2 + 1] : NULL; }

static void read_more(void *data)
{
    (void)data;
    ssize_t n = read(0, input + have, (size_t)(LINE - have));
    if (n < 0 && (errno == EAGAIN || errno == EINTR))
        return;
    if (n <= 0) {
        ended = true;
        in.fd = -1;             /* a closed pipe is always ready */
    } else {
        have += (int)n;
        input[have] = 0;
        if (memchr(input, '\n', (size_t)have)) {
            line_waits = true;
            in.fd = -1;         /* one at a time: the rest waits in the pipe */
        }
    }
    if (ended || line_waits)
        kit_post();
    if (have == LINE && !line_waits)
        ended = true;
}

static void answer(const char *word, const char *text)
{
    if (once)
        printf("%s\n", text ? text : word);
    else if (text)
        printf("%s\t%s\n", word, text);
    else
        puts(word);
    fflush(stdout);
}

static const char *field(int count, int n)
{
    return n < count ? rows[n] : "";
}

/* Returns 0 for an answer, 1 for back, 2 for a line that makes no sense and 3
 * when a new line or the end came first. The fields are in rows[]. */
static int screen(int count)
{
    static char shown[256];     /* a count that moves doesn't draw its page again */
    const char *kind = rows[0], *title = field(count, 1);
    char number[16];
    memmove(rows, rows + 1, (size_t)(FIELDS - 1) * sizeof(*rows)); /* title is now field 0 */
    count--;
    if (count < 1)
        return 2;
    if (!strcmp(kind, "preview")) {
        int which = !strcmp(title, "update") ? 0 : !strcmp(title, "background") ? 1 : -1;
        if (which < 0 || count != 1)
            return 2;
        kit_page(preview_words[which].title);
        int y = kit_text_wrap(50, 110, KIT_W - 100, 2, KIT_TEXT, preview_words[which].first);
        kit_text_wrap(50, y + 20, KIT_W - 100, 2, KIT_QUIET, preview_words[which].second);
        kit_help(preview_help);
        for (;;) {
            struct kit_event e = kit_wait_press(-1);
            /* Not Back: a signal or lost buttons must not close what comes next. */
            if (e.type == KIT_POSTED || e.type == KIT_QUIT)
                return 3;
            if (e.type == KIT_PRESS && (e.code == KIT_B || e.code == KIT_MENU)) {
                answer("no", NULL);
                return 1;
            }
            if (e.type == KIT_PRESS && e.code == KIT_A) {
                answer("yes", NULL);
                return 0;
            }
        }
    }
    if (!strcmp(kind, "confirm")) {
        bool yes = kit_confirm(title, field(count, 1), count > 2 ? rows[2] : "YES", count > 3 ? rows[3] : "NO");
        answer(yes ? "yes" : "no", NULL);
        return !yes;
    }
    if (!strcmp(kind, "message")) {
        kit_message(title, field(count, 1));
        answer("ok", NULL);
        return 0;
    }
    if (!strcmp(kind, "choose") && count > 1) {
        int n = kit_choose(title, (const char *const *)rows + 1, count - 1);
        snprintf(number, sizeof(number), "%d", n);
        answer(n < 0 ? "back" : "row", n < 0 ? NULL : number);
        return n < 0;
    }
    if (!strcmp(kind, "ask")) {
        char text[512];
        snprintf(text, sizeof(text), "%s", field(count, 2));
        if (!kit_ask(title, field(count, 1), text, sizeof(text), !strcmp(field(count, 3), "secret") ? KIT_SECRET : 0)) {
            answer("back", NULL);
            return 1;
        }
        answer("text", text);
        return 0;
    }
    if (!strcmp(kind, "list")) {
        struct kit_list list = { .label = label, .value = value, .selected = atoi(field(count, 2)) };
#if KIT_NARROW
        if (!strcmp(title, "ADD OR DELETE EMULATORS") || !strcmp(title, "BACKUP"))
            list.scale = 2;
#endif
        shown[0] = 0;
        kit_page(title);
        const char *help = *field(count, 1) ? field(count, 1) : "A SELECT   B BACK";
        /* Emulators has a count in its ordinary hint. Translate the template
         * once, then substitute only its decimal digits, not a format string. */
        char marked[128];
        static const char prefix[] = "A SELECT   X ADD ";
        if (!strncmp(help, prefix, sizeof(prefix) - 1)) {
            const char *digits = help + sizeof(prefix) - 1;
            size_t n = strspn(digits, "0123456789");
            if (n && n <= 3 && !strcmp(digits + n, "   B BACK")) {
                const char *word = kit_word("A SELECT   X ADD #   B BACK");
                const char *mark = strchr(word, '#');
                if (mark) {
                    snprintf(marked, sizeof(marked), "%.*s%.*s%s",
                             (int)(mark - word), word, (int)n, digits, mark + 1);
                    help = marked;
                }
            }
        }
        kit_help(help);
        if (count < 3)
            return 2;
        /* Only the active label/value fields belong to this list. */
        memmove(rows, rows + 3, (size_t)(count - 3) * sizeof(*rows));
        paired = true;
        list.count = (count - 3) / 2;
        kit_list_draw(&list);
        for (;;) {
            struct kit_event e = kit_wait_press(-1);
            if (e.type == KIT_QUIT && kit_left_by_pair()) {
                answer("back", NULL);
                return 1;
            }
            if (e.type == KIT_QUIT || e.type == KIT_POSTED)
                return 3;
            if (kit_list_event(&list, e) || e.type != KIT_PRESS)
                continue;
            snprintf(number, sizeof(number), "%d", list.selected);
            if (e.code == KIT_B)
                answer("back", NULL);
            else if (e.code == KIT_A && list.count)
                answer("row", number);
            else if ((e.code == KIT_X || e.code == KIT_Y) && !once)
                answer(e.code == KIT_X ? "x" : "y", number);
            else
                continue;
            return e.code == KIT_B;
        }
    }
    static bool said;           /* the way out, once for work that goes on */
    said |= kit_left_by_pair();
    if (!strcmp(kind, "progress")) {
        if (strcmp(shown, title)) {
            snprintf(shown, sizeof(shown), "%s", title);
            kit_page(title);
            /* A fifth field replaces the hint; an empty one offers nothing. */
            kit_help(count > 5 - 1 ? field(count, 4) : "B STOP");
        }
        kit_fill(0, 180, KIT_W, 40, KIT_BACK);
        kit_text_cut(50, 184, KIT_W - 100, 3, KIT_TEXT, field(count, 1));
        kit_progress(236, atoi(field(count, 2)), atoi(field(count, 3)));
    } else if (!strcmp(kind, "qr")) {
        kit_page(title);
        int side = KIT_W < 720 ? 20 : 50;
        int room = KIT_W - 2 * side - 330;
        if (!kit_qr(side, 84, 300, field(count, 1)))
            return 2;
        kit_text_cut(side + 330, 100, room, 3, KIT_ACTIVE, field(count, 2));
        kit_text_wrap(side + 330, 150, room, 2, KIT_TEXT, field(count, 3));
        kit_help("B BACK");
    } else
        return 2;
    for (;;) {
        struct kit_event e = kit_wait(-1);
        if (e.type == KIT_QUIT && kit_left_by_pair() && !said) {
            answer("back", NULL);
            return 1;
        }
        if (e.type == KIT_QUIT || e.type == KIT_POSTED)
            break;
        if (e.type == KIT_PRESS && e.code == KIT_B) {
            answer("back", NULL);
            shown[0] = 0;
            return 1;
        }
    }
    if (strcmp(kind, "progress"))
        shown[0] = 0;
    return 3;
}

int main(int argc, char **argv)
{
    if (!kit_open(KIT_KEYBOARD)) {
        fputs("bird-ask: no panel or no buttons\n", stderr);
        return 3;
    }
    if (argc > 1) {
        once = true;
        for (int i = 1; i < argc && i <= FIELDS; i++)
            rows[i - 1] = argv[i];
        int result = screen(argc - 1 < FIELDS ? argc - 1 : FIELDS);
        kit_close();
        if (result == 2)
            fputs("bird-ask: list|choose|confirm|message|ask|qr|preview TITLE ... (apps/kit/README.md)\n", stderr);
        return result;
    }
    fcntl(0, F_SETFL, fcntl(0, F_GETFL) | O_NONBLOCK);
    kit_watch(&in, 1, read_more, NULL);
    while (!ended || line_waits) {
        if (!line_waits) {
            struct kit_event e = kit_wait(-1);
            if (e.type != KIT_QUIT)
                continue;
            if (!kit_left_by_pair())
                break;
            /* Left with Select and Start: the script hears "back" to each question it
             * still has, and ends by itself. */
            if (in.fd >= 0 && poll(&in, 1, -1) > 0)
                read_more(NULL);
            continue;
        }
        static char line[LINE + 1];
        char *end = memchr(input, '\n', (size_t)have);
        int size = (int)(end - input), count = 0;
        memcpy(line, input, (size_t)size);
        line[size] = 0;
        have -= size + 1;
        memmove(input, end + 1, (size_t)have + 1);
        line_waits = memchr(input, '\n', (size_t)have) != NULL;
        for (char *at = line; at && count < FIELDS; count++) {
            rows[count] = at;
            at = strchr(at, '\t');
            if (at)
                *at++ = 0;
        }
        if (line_waits)
            kit_post();         /* a newer screen replaces this one at once */
        else if (!ended)
            in.fd = 0;
        if (screen(count) == 2)
            answer("error", NULL);
    }
    kit_close();
    return 0;
}
