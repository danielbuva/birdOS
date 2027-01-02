/* SPDX-License-Identifier: GPL-2.0-or-later
 * Original ordinary keyboard and controller event transport; no device I/O. */
#include "bird-kit.c"
#include <assert.h>

/* Only the adapter knows today's queue and layout storage. It supplies
 * fictional, valid Linux input events, then observes the public kit_wait
 * event and kit_held state. A missing expected event must not poll a device. */
int __wrap_open(const char *path, int flags, ...)
{ (void)path; (void)flags; abort(); }
ssize_t __wrap_read(int fd, void *buf, size_t n)
{ (void)fd; (void)buf; (void)n; abort(); }
ssize_t __wrap_write(int fd, const void *buf, size_t n)
{ (void)fd; (void)buf; (void)n; abort(); }
int __wrap_access(const char *path, int mode)
{ (void)path; (void)mode; abort(); }
int __wrap_ioctl(int fd, unsigned long request, ...)
{ (void)fd; (void)request; abort(); }
int __wrap_poll(struct pollfd *fds, nfds_t n, int timeout)
{ (void)fds; (void)n; (void)timeout; abort(); }

static unsigned checked;
static void supply(int source, const struct input_event *events, size_t n)
{
    assert(queue_at == queued && pendings == 0);
    assert(n <= sizeof(queue)/sizeof(queue[0]));
    memcpy(queue, events, n * sizeof(*events));
    queued = (int)n;
    queue_at = 0;
    queue_source = source;
}

static void expect(int type, int code)
{
    struct kit_event e = kit_wait(0);
    if (e.type != type || e.code != code) {
        fprintf(stderr, "expected kit event %d/%d, observed %d/%d\n", type, code, e.type, e.code);
        abort();
    }
    checked++;
}

static void tap(int raw, int job)
{
    assert(kit_button_of(raw) == job);
    const struct input_event events[] = {
        {.type = EV_KEY, .code = raw, .value = 1},
        {.type = EV_KEY, .code = raw, .value = 0}
    };
    supply(0, events, 2);
    expect(KIT_PRESS, job);
    assert(kit_held(job));
    expect(KIT_RELEASE, job);
    assert(!kit_held(job));
}

static void select_controls(const char *type, const char *appearance, const char *color)
{
    char record[64];
    int n = snprintf(record, sizeof(record), "1 %s %s %s\n", type, appearance, color);
    assert(n > 0 && n < (int)sizeof(record));
    hint_layout = layout_controls(record, n);
    assert(hint_layout);
}

/* Keyboard modifier and release events have no public event by design.
 * Drain just those through the same adapter instead of probing a device. */
static void modifier(int raw, int value)
{
    const struct input_event event = {.type = EV_KEY, .code = raw, .value = value};
    keyboard_event(&event);
    assert(pendings == 0);
}

static void key(int raw, int result)
{
    const struct input_event event = {.type = EV_KEY, .code = raw, .value = 1};
    supply(1, &event, 1);
    expect(KIT_CHAR, result);
    modifier(raw, 0);
}

int main(void)
{
    /* Public doc BUTTONS: type determines jobs, appearance/color never do. */
    const char *types[] = {"normal", "swap-ab", "swap-xy", "swap-both", "legacy-cube"};
    const char *appearances[] = {"nintendo", "xbox", "playstation", "dreamcast", "gamecube",
                                "neogeo", "nes", "famicom", "no-letters"};
    const char *colors[] = {"plain", "colour", "purple"};
    const int raw[] = {BTN_EAST, BTN_SOUTH, BTN_WEST, BTN_NORTH};
    const int jobs[][4] = {
        {KIT_A, KIT_B, KIT_X, KIT_Y},
        {KIT_B, KIT_A, KIT_X, KIT_Y},
        {KIT_A, KIT_B, KIT_Y, KIT_X},
        {KIT_B, KIT_A, KIT_Y, KIT_X},
        {KIT_Y, KIT_A, KIT_X, KIT_B}
    };
    const struct { int raw, job; } unaltered[] = {
        {BTN_DPAD_UP, KIT_UP}, {BTN_DPAD_DOWN, KIT_DOWN},
        {BTN_DPAD_LEFT, KIT_LEFT}, {BTN_DPAD_RIGHT, KIT_RIGHT},
        {BTN_TL, KIT_L1}, {BTN_TR, KIT_R1}, {BTN_TL2, KIT_L2}, {BTN_TR2, KIT_R2},
        {BTN_THUMBL, KIT_L3}, {BTN_THUMBR, KIT_R3}, {BTN_SELECT, KIT_SELECT}, {BTN_START, KIT_START}
    };
    unsigned layouts = 0;
    for (size_t t = 0; t < sizeof(types)/sizeof(types[0]); t++)
        for (size_t a = 0; a < sizeof(appearances)/sizeof(appearances[0]); a++)
            for (size_t c = 0; c < sizeof(colors)/sizeof(colors[0]); c++) {
                select_controls(types[t], appearances[a], colors[c]);
                layouts++;
                for (size_t j = 0; j < 4; j++) tap(raw[j], jobs[t][j]);
                for (size_t j = 0; j < sizeof(unaltered)/sizeof(unaltered[0]); j++)
                    tap(unaltered[j].raw, unaltered[j].job);
                /* Menu tap has separate time/volume semantics. Only its ordinary
                 * mapping (not its physical device path) belongs to this fixture. */
                assert(kit_button_of(BTN_MODE) == KIT_MENU);
            }
    unsigned pad_events = checked;
    const int letters[] = {KEY_A, KEY_B, KEY_C, KEY_D, KEY_E, KEY_F, KEY_G, KEY_H,
                           KEY_I, KEY_J, KEY_K, KEY_L, KEY_M, KEY_N, KEY_O, KEY_P,
                           KEY_Q, KEY_R, KEY_S, KEY_T, KEY_U, KEY_V, KEY_W, KEY_X, KEY_Y, KEY_Z};
    const struct { int raw, small, large; } punctuation[] = {
        {KEY_1,'1','!'}, {KEY_2,'2','@'}, {KEY_3,'3','#'}, {KEY_4,'4','$'},
        {KEY_5,'5','%'}, {KEY_6,'6','^'}, {KEY_7,'7','&'}, {KEY_8,'8','*'},
        {KEY_9,'9','('}, {KEY_0,'0',')'}, {KEY_MINUS,'-','_'}, {KEY_EQUAL,'=','+'},
        {KEY_LEFTBRACE,'[','{'}, {KEY_RIGHTBRACE,']','}'}, {KEY_SEMICOLON,';',':'},
        {KEY_APOSTROPHE,'\'','"'}, {KEY_GRAVE,'`','~'}, {KEY_BACKSLASH,'\\','|'},
        {KEY_COMMA,',','<'}, {KEY_DOT,'.','>'}, {KEY_SLASH,'/','?'}
    };
    const struct { int raw, job; } navigation[] = {
        {KEY_SPACE,' '}, {KEY_BACKSPACE,KIT_KEY_DELETE}, {KEY_ENTER,KIT_KEY_ENTER},
        {KEY_KPENTER,KIT_KEY_ENTER}, {KEY_TAB,KIT_KEY_TAB}, {KEY_ESC,KIT_KEY_ESCAPE},
        {KEY_UP,KIT_KEY_UP}, {KEY_DOWN,KIT_KEY_DOWN}, {KEY_LEFT,KIT_KEY_LEFT},
        {KEY_RIGHT,KIT_KEY_RIGHT}, {KEY_HOME,KIT_KEY_HOME}, {KEY_END,KIT_KEY_END},
        {KEY_PAGEUP,KIT_KEY_PAGE_UP}, {KEY_PAGEDOWN,KIT_KEY_PAGE_DOWN},
        {KEY_DELETE,KIT_KEY_FORWARD_DELETE}
    };
    for (size_t i = 0; i < 26; i++) key(letters[i], 'a' + (int)i);
    for (size_t i = 0; i < sizeof(punctuation)/sizeof(punctuation[0]); i++)
        key(punctuation[i].raw, punctuation[i].small);
    modifier(KEY_LEFTSHIFT, 1);
    for (size_t i = 0; i < 26; i++) key(letters[i], 'A' + (int)i);
    for (size_t i = 0; i < sizeof(punctuation)/sizeof(punctuation[0]); i++)
        key(punctuation[i].raw, punctuation[i].large);
    modifier(KEY_LEFTSHIFT, 0);
    modifier(KEY_CAPSLOCK, 1);
    modifier(KEY_CAPSLOCK, 0);
    for (size_t i = 0; i < 26; i++) key(letters[i], 'A' + (int)i);
    key(KEY_1, '1');
    modifier(KEY_RIGHTSHIFT, 1);
    for (size_t i = 0; i < 26; i++) key(letters[i], 'a' + (int)i);
    key(KEY_1, '!');
    modifier(KEY_RIGHTSHIFT, 0);
    modifier(KEY_CAPSLOCK, 1);
    modifier(KEY_CAPSLOCK, 0);
    modifier(KEY_LEFTCTRL, 1);
    for (size_t i = 0; i < 26; i++) key(letters[i], 1 + (int)i);
    key(KEY_LEFTBRACE, 27);
    key(KEY_BACKSLASH, 28);
    modifier(KEY_LEFTCTRL, 0);
    for (size_t i = 0; i < sizeof(navigation)/sizeof(navigation[0]); i++)
        key(navigation[i].raw, navigation[i].job);

    /* A normal Linux key-repeat notification (2) is not a second fresh
     * press. The next ordinary pressed key still reaches the app. */
    const struct input_event repeat[] = {
        {.type=EV_KEY, .code=KEY_R, .value=1},
        {.type=EV_KEY, .code=KEY_R, .value=2},
        {.type=EV_KEY, .code=KEY_R, .value=0},
        {.type=EV_KEY, .code=KEY_S, .value=1}
    };
    supply(1, repeat, 4);
    expect(KIT_CHAR, 'r');
    expect(KIT_CHAR, 's');
    modifier(KEY_S, 0);
    assert(queue_at == queued && !pendings);
    printf("PASS %u layout selections, %u controller press/release events, %u keyboard character events; no device I/O\n",
           layouts, pad_events, checked - pad_events);
    return 0;
}
