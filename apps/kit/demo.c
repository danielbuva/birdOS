/* Every piece of the kit on one card, for a look and for the test. */
#include "bird-kit.h"
#include <stdio.h>
#include <string.h>

static const char *const names[] = { "Pick from a box", "Yes or no", "Type a name", "Show a QR code",
    "Text that grows", "Progress", "A very long name that does not fit in one row at all",
    "Über Größe naïve", "日本 and 한국", "Row ten", "Row eleven", "Row twelve" };
static char answer[32] = "Mario";

static const char *label(void *data, int row) { (void)data; return names[row]; }
static const char *value(void *data, int row) { (void)data; return row == 2 ? answer : row == 9 ? "10" : NULL; }

static void page(struct kit_list *list)
{
    kit_page("APP KIT / DEMO");
    kit_list_draw(list);
    kit_help("A OPEN   B BACK");
}

int main(void)
{
    static const char *const box[] = { "Rename", "Move", "Delete" };
    static const char *const words = "One word after the other arrives here, and only the lines that change are drawn again. ";
    struct kit_list list = { .count = 12, .label = label, .value = value };
    if (!kit_open(0)) {
        fputs("no panel or no buttons\n", stderr);
        return 1;
    }
    page(&list);
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
        if (kit_list_event(&list, e) || e.type != KIT_PRESS || e.code != KIT_A)
            continue;
        if (list.selected == 0) {
            int n = kit_choose("Mario.gb", box, 3);
            kit_status(n < 0 ? "Nothing chosen" : box[n]);
        } else if (list.selected == 1)
            kit_status(kit_confirm("Delete Mario.gb?", "Its save stays. This can't be undone.",
                                   "DELETE", "KEEP IT") ? "Deleted" : "Kept");
        else if (list.selected == 2) {
            kit_ask("RENAME", "THE NAME IN THE MENU", answer, sizeof(answer), 0);
            page(&list);
        } else if (list.selected == 3) {
            kit_page("FILE TRANSFER");
            kit_qr(210, 80, 300, "http://192.168.1.23/#K7QD-2M9X");
            kit_help("B BACK");
            kit_wait_press(-1);
            page(&list);
        } else if (list.selected == 4) {
            struct kit_log log = { .x = 50, .y = 80, .w = 620, .h = 330 };
            const char *at = words;
            kit_page("TEXT");
            for (int n = 0; n < 400; n++) {
                char word[32];
                int size = (int)strcspn(at, " ") + 1;
                snprintf(word, sizeof(word), "%.*s", size, at);
                at += size;
                if (!*at)
                    at = words;
                kit_log_add(&log, word);
                if (n % 90 == 89)
                    kit_log_add(&log, "\n\n");
                kit_show();
            }
            do
                e = kit_wait_press(-1);
            while (kit_log_event(&log, e));
            kit_log_free(&log);
            page(&list);
        } else if (list.selected == 5)
            kit_progress(400, 2, 3);
    }
    kit_close();
    return 0;
}
