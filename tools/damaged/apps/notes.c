/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Notes of a game (apps/notes): a damaged file, a card that fails while notes
 * are added on the handheld or come from a phone, and the screens under any
 * buttons. */
#include "fingers.h"
#include "bird-online.h"
static int phone_starts(const char *const argv[], int *in, int *out);
#define online_spawn phone_starts
#include "../../../apps/notes/notes.c"
#undef online_spawn

#define GAME "/storage/roms/GBA/Cave Quest (Europe).gba"
#define FILE_OF "/storage/bird-data/Bird/notes/GBA/Cave Quest (Europe).txt"

/* A phone that sends two notes and leaves. */
static int phone_starts(const char *const argv[], int *in, int *out)
{
    static const char said[] = "page 10.0.0.5 AB12 open\nphone\nanswers\nnote\tFirst from the phone\nanswers\nnote\tSecond from the phone\n";
    int ends[2];
    if (pipe(ends) || write(ends[1], said, sizeof(said) - 1) < 0)
        return -1;
    __real_close(ends[1]);
    *out = ends[0];
    *in = __real_open("/dev/null", O_WRONLY);
    return 1 << 30;
}

static size_t make_notes(char *out, int count)
{
    size_t n = 0;
    for (int i = 0; i < count; i++)
        n += (size_t)sprintf(out + n, "%d: the key is behind the \xe6\xbb\x9d%.*s\n", i, (int)chance(60), "waterfall, then left and up again until the door in the wall opens");
    return n;
}

static bool with_phone, *was_saved;

static int adding(void *data)
{
    bool game = false;
    presses_left = 30;
    kit_open(0);
    if (!note_path(GAME, notes.path, sizeof(notes.path), notes.name, sizeof(notes.name)) || !load() || !notes.whole)
        return 3;
    if (notes.count == NOTES)
        return 3;
    if (with_phone)
        from_phone(&game);
    else
        add("A new one");
    *was_saved = notes.whole && notes.count && !strncmp(notes.text[notes.count - 1], with_phone ? "Second" : "A new", 5);
    return 0;
}

static void adding_case(void)
{
    static char text[20000];
    int count = 1 + (int)chance(60);
    size_t size, now = 0, n = make_notes(text, count);
    enum damage how = chance(2) ? chance(DAMAGES) : INTACT;
    uint8_t *bytes = damaged(text, n, how, &size);
    card_put(FILE_OF, bytes, size);
    card_put_folder("/run/bird");
    with_phone = chance(2);
    if (how == INTACT) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(card.fault < WRITE_FAILS ? 5 : 12);
        card.on = card.fault != POWER_CUT && chance(2);
    }
    if (card.fault == WRITE_FAILS && chance(2))
        card.next = READ_FAILS;     /* the card refuses to be written once, then to be read */
    doing("%s: %s, fault %d at call %d%s", with_phone ? "from a phone" : "added", damage_names[how], card.fault, card.at, card.on ? " and on" : "");
    *was_saved = false;
    in_child(adding, NULL);
    card.fault = card.next = NO_FAULT;
    char *after = card_get(FILE_OF, &now);
    /* Every word of the old file that no damage reached. */
    for (char *line = text, *end; (end = strchr(line, '\n')); line = end + 1) {
        size_t length = (size_t)(end - line);
        while (length && line[length - 1] == ' ')
            length--;
        if (memmem(bytes, size, line, length) && (!after || !memmem(after, now, line, length)))
            bad("a note is gone: %.*s", (int)length, line);
        /* Also the end of a line that begins with damage. */
        char *part = length > 12 ? line + length - 12 : line;
        if (length > 12 && memmem(bytes, size, part, 12) && (!after || !memmem(after, now, part, 12)))
            bad("the end of a note is gone: %.12s", part);
    }
    if (*was_saved && (!after || !memmem(after, now, with_phone ? "Second from the phone" : "A new one", 9)))
        bad("the new note is not on the card");
    free(after);
    free(bytes);
}

static int reading(void *data)
{
    presses_left = 80;
    kit_open(0);
    notes_has(GAME);
    notes_open(GAME);
    return 0;
}

static void reading_case(void)
{
    static char text[60000];
    size_t size, n = make_notes(text, 1 + (int)chance(80));
    enum damage how = chance(DAMAGES);
    uint8_t *bytes = damaged(text, n, how, &size);
    card_put(FILE_OF, bytes, size);
    free(bytes);
    if (!chance(3)) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(9);
        card.on = chance(2);
    }
    doing("screens: %s, fault %d at call %d", damage_names[how], card.fault, card.at);
    in_child(reading, NULL);
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { adding_case, reading_case };
    kinds[kind_of(2)]();
}

int main(int argc, char **argv)
{
    was_saved = mmap(NULL, 1, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    return run_cases(argc, argv);
}
