/* Original positive kit screens; no physical panel, files action or remote service. */
#include "bird-kit.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static FILE *out;
static int button;
static void frame(void) {
    if (fwrite(kit_canvas(), 4, (size_t)KIT_W * KIT_H, out) != (size_t)KIT_W * KIT_H) exit(3);
}
static struct kit_event wait_one(int limit, void *data) {
    (void)limit; (void)data;
    frame();
    return (struct kit_event){KIT_PRESS, button};
}
static const char *label(void *data, int row) {
    (void)data;
    static const char *names[] = {"CLOCK", "CALENDAR", "SETTINGS", "SCREEN & SOUND", "BATTERY", "NOTES", "FILES", "GAMES"};
    return names[row];
}
static const char *value(void *data, int row) { (void)data; return row & 1 ? "ON" : "OFF"; }
int main(int argc, char **argv) {
    if (argc != 3) return 2;
    int width = atoi(argv[1]);
    if (KIT_W != width || KIT_H != 480) return 4;
    out = fopen(argv[2], "wb");
    if (!out) return 2;
    kit_open_inside(wait_one, NULL);
    kit_page("SETTINGS");
    struct kit_list list = {.count=8, .selected=2, .label=label, .value=value};
    kit_list_draw(&list);
    kit_progress(380, 3, 5);
    kit_status("CHOOSE ONE");
    kit_help("A SELECT   B BACK");
    frame();
    button = KIT_A;
    if (!kit_confirm("SETTINGS", "SAVE THIS CHOICE?", "YES", "NO")) return 5;
    button = KIT_B;
    const char *const names[] = {"CLOCK", "CALENDAR", "SETTINGS", "SCREEN & SOUND"};
    if (kit_choose("CHOOSE ONE", names, 4) != -1) return 6;
    button = KIT_START;
    char text[128] = "ORIGINAL EXAMPLE";
    if (!kit_ask("NAME", "TYPE A NAME", text, sizeof(text), 0)) return 7;
    kit_page("QR CODE");
    if (!kit_qr((KIT_W - 300)/2, 84, 300, "BIRD TEST")) return 8;
    kit_help("B BACK");
    frame();
    const char *const long_help[] = {
        "DPADV YEAR   DPADH MONTH   A TODAY   Y WEEK   B BACK",
        "A CHANGE   X HIDE   L1 R1 ALARM, TIMER   B BACK",
        "A PLAY   X STOP   Y FAVORITE   L1 R1 NEXT   B BACK",
        "A CHANGE  X CLEAR  Y RESET DEFAULTS  B BACK"
    };
    for (unsigned i = 0; i < sizeof(long_help)/sizeof(*long_help); i++) {
        kit_page("CLOCK");
        kit_help(long_help[i]);
        frame();
    }
    return fclose(out) != 0;
}
