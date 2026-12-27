/* bird-bluetooth.h on the host. Run by test-bird-bluetooth.py. */
#define _GNU_SOURCE
#include <sys/stat.h>
#include "bird-bluetooth.h"
#undef NDEBUG
#include <assert.h>

static const char *file(const char *text)
{
    FILE *f = fopen("file", "w");
    assert(f && fputs(text, f) >= 0 && !fclose(f));
    return "file";
}

int main(void)
{
    char out[8];
    bird_clean(out, sizeof(out), "a\tb\n\x1b[");
    assert(!strcmp(out, "a b  ["));
    bird_clean(out, sizeof(out), "1234567");
    assert(!strcmp(out, "1234567"));
    bird_clean(out, sizeof(out), "12345678");
    assert(!strcmp(out, "1234567"));
    bird_clean(out, sizeof(out), "12345\xe2\x82\xac");    /* a euro sign that does not fit */
    assert(!strcmp(out, "12345"));
    bird_clean(out, sizeof(out), "1234\xe2\x82\xac" "5");
    assert(!strcmp(out, "1234\xe2\x82\xac"));
    bird_clean(out, sizeof(out), "\x82\x82\x82\x82\x82\x82\x82\x82\x82");
    assert(!*out);

    assert(bird_address("00:aa:BB:01:99:Ff"));
    const char *bad[] = { "", "00", "00:aa:BB:01:99:F", "00:aa:BB:01:99:Fff", "00-aa-BB-01-99-Ff",
                          "00:aa:BB:01:99:Fg", "../../../etc/pass", "audio" };
    for (unsigned i = 0; i < sizeof(bad) / sizeof(*bad); i++)
        assert(!bird_address(bad[i]));

    struct bird_device pad = { .path = "/p", .address = "00:AA:01:01:00:07", .icon = "input-gaming", .seen = true };
    struct bird_device sink = { .path = "/s", .address = "00:AA:01:01:00:08", .icon = "audio-headset", .seen = true };
    struct bird_device phone = { .path = "/t", .address = "00:AA:01:01:00:09", .icon = "phone", .seen = true };
    assert(bird_wanted(&pad, NULL) && !bird_wanted(&sink, NULL) && !bird_wanted(&phone, NULL));
    assert(bird_wanted(&sink, "audio") && !bird_wanted(&pad, "audio"));
    assert(bird_wanted(&phone, "00:aa:01:01:00:09") && !bird_wanted(&phone, pad.address));
    pad.seen = false;       /* known, but not in pairing mode now */
    assert(!bird_wanted(&pad, NULL) && !bird_wanted(&pad, pad.address));
    strcpy(pad.icon, "input-keyboard");
    assert(bird_device_kind(&pad) == BIRD_INPUT && !strcmp(bird_kind_name(bird_device_kind(&sink)), "audio"));

    assert(!bird_enabled("missing"));
    assert(!bird_enabled(file("audio.volume=70\n")));
    assert(bird_enabled(file("a=b\ncontrollers.bluetooth.enabled=1\n")));
    assert(bird_enabled(file("controllers.bluetooth.enabled=1")));
    assert(!bird_enabled(file("controllers.bluetooth.enabled=1\ncontrollers.bluetooth.enabled=0\n")));
    assert(!bird_enabled(file("#controllers.bluetooth.enabled=1\ncontrollers.bluetooth.enabled=10\n")));

    assert(!bird_bond_audio("missing"));
    assert(bird_bond_audio(file("[General]\nServices=00001108-0000-1000-8000-00805f9b34fb;"
                                "0000110B-0000-1000-8000-00805f9b34fb;\n")));
    assert(!bird_bond_audio(file("Name=0000110b-\nServices=00001124-0000-1000-8000-00805f9b34fb;\n")));

    /* Tools > Bluetooth: names in the face's capitals, one ? per character it lacks. */
    char text[16];
    bird_screen_text(text, sizeof(text), "8BitDo Pro 2");
    assert(!strcmp(text, "8BITDO PRO 2"));
    bird_screen_text(text, sizeof(text), "Jos\xc3\xa9's pad_1");
    assert(!strcmp(text, "JOS?'S PAD?1"));
    bird_screen_text(text, 6, "abcdefgh");
    assert(!strcmp(text, "ABCDE"));
    bird_screen_text(text, sizeof(text), "[x]{}~\x7f");
    assert(!strcmp(text, "?X?????"));

    char line[BIRD_SCREEN_COLUMNS + 1];
    bird_screen_line(line, "BLUETOOTH", "ON");
    assert(strlen(line) == BIRD_SCREEN_COLUMNS && !strncmp(line, "BLUETOOTH ", 10) &&
           !strcmp(line + BIRD_SCREEN_COLUMNS - 3, " ON"));
    bird_screen_line(line, "A VERY LONG CONTROLLER NAME THAT RUNS ON", "CONNECTED");
    assert(!strcmp(line, "A VERY LONG CONTRO CONNECTED"));
    bird_screen_line(line, "PAIR A CONTROLLER", "");
    assert(!strncmp(line, "PAIR A CONTROLLER ", 18) && line[BIRD_SCREEN_COLUMNS - 1] == ' ');
    bird_screen_line(line, "X", "A VALUE LONGER THAN THE TWENTY EIGHT COLUMNS");
    assert(strlen(line) == BIRD_SCREEN_COLUMNS && line[0] == 'A');

    /* Drawing: the A glyph's top row at three times its size, and nothing outside. */
    static unsigned fb[40 * 30];
    bird_screen_fill(fb, 40, 0, 0, 40, 30, 1);
    bird_screen_draw(fb, 40, 2, 2, "A", 3, 7);
    assert(fb[2 * 40 + 2] == 1 && fb[2 * 40 + 5] == 7 && fb[4 * 40 + 13] == 7 && fb[2 * 40 + 14] == 1);
    assert(fb[(2 + 9) * 40 + 2] == 7 && fb[29 * 40 + 39] == 1);
    bird_screen_draw(fb, 40, 20, 2, "a\x01", 3, 9);  /* outside the face: blank */
    for (unsigned i = 0; i < sizeof(fb) / sizeof(*fb); i++)
        assert(fb[i] != 9);

    /* The page: the switch, what is connected, the other paired devices under
     * their heading, then what a search has heard. Each part by address. */
    static struct bird_device list[BIRD_DEVICES] = {
        { .path = "/c", .address = "CC:00:00:00:00:03", .paired = true, .connected = true },
        { .path = "/n", .address = "00:00:00:00:00:01", .name = "New pad", .icon = "input-gaming",
          .seen = true },
        { .path = "/a", .address = "aa:00:00:00:00:01", .paired = true },
        { .address = "00:00:00:00:00:00", .paired = true },             /* an empty slot */
        { .path = "/b", .address = "BB:00:00:00:00:02", .paired = true },
        { .path = "/p", .address = "00:00:00:00:00:02", .name = "A phone", .icon = "phone",
          .seen = true },                                               /* of no use here */
        { .path = "/u", .address = "00:00:00:00:00:03", .icon = "input-gaming", .seen = true },
    };
    struct bird_row rows[BIRD_ROWS];
    /* Off: the switch and the paired devices that are not connected. */
    int n = bird_page_rows(list, false, rows);
    assert(n == 4 && rows[0].kind == BIRD_ROW_SWITCH && rows[1].kind == BIRD_ROW_KNOWN &&
           rows[2].device == 2 && rows[3].device == 4);
    n = bird_page_rows(list, true, rows);
    assert(n == 7 && rows[1].device == 0 && rows[2].kind == BIRD_ROW_KNOWN && rows[3].device == 2 &&
           rows[4].device == 4 && rows[5].kind == BIRD_ROW_OTHER && rows[6].device == 1);
    list[1].seen = false;
    list[2].connected = list[4].connected = true;
    n = bird_page_rows(list, true, rows);
    /* No other known device, no section; nothing heard, a note. */
    assert(n == 6 && rows[1].device == 2 && rows[2].device == 4 && rows[3].device == 0 &&
           rows[4].kind == BIRD_ROW_OTHER && rows[5].kind == BIRD_ROW_NOTE);

    /* A bond on the card, read while the daemon is stopped. */
    struct bird_device known;
    assert(!mkdir("00:AA:01:01:00:07", 0700));
    FILE *f = fopen("00:AA:01:01:00:07/info", "w");
    assert(f && fputs("[General]\nName=Pad\nServices=00001124-0000-1000-8000-00805f9b34fb;\n"
                      "[LinkKey]\nKey=00\n", f) >= 0 && !fclose(f));
    assert(bird_read_bond("./00:AA:01:01:00:07/info", &known) && known.paired &&
           !strcmp(known.name, "Pad") && !strcmp(known.address, "00:AA:01:01:00:07") &&
           !strcmp(known.path, "./00:AA:01:01:00:07") && bird_device_kind(&known) == BIRD_OTHER);
    f = fopen("00:AA:01:01:00:07/info", "w");
    assert(f && fputs("[General]\nName=Heard once\n", f) >= 0 && !fclose(f));
    assert(!bird_read_bond("./00:AA:01:01:00:07/info", &known) && !known.path[0]);
    assert(!bird_read_bond("./cache/info", &known) && !bird_read_bond("info", &known));

    /* The selected row stays on the panel, with its heading. */
    assert(bird_first_shown(rows, 0, 3, 260) == 0);
    assert(bird_first_shown(rows, 0, 3, 100) == 2 && bird_first_shown(rows, 3, 1, 40) == 1);
    return 0;
}
