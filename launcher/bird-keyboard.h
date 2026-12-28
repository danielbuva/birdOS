/* The on-screen keyboard of Wi-Fi passwords and collection names: a line of
 * text over three pages of ten by four keys, and four wide ones below. */
#ifndef BIRD_KEYBOARD_H
#define BIRD_KEYBOARD_H

#define WIFI_COLOR_BACKGROUND 0x000a0e14U
#define WIFI_COLOR_BAR 0x00efe2d9U
#define WIFI_COLOR_BAR_TEXT 0x00240a12U
#define WIFI_COLOR_KEY 0x001b2530U

#define KEY_W 56
#define KEY_H 42
#define KEY_GAP 6
#define KEYS_X 53
#define KEYS_Y 160
#define ACTION_W 149
#define KEYBOARD_TEXT_MAX 64

struct keyboard {
    int page;
    int row;
    int column;
    int length;
    int stars;        /* the text shows as stars */
    const char *done; /* the last wide key */
    char text[KEYBOARD_TEXT_MAX + 1];
};

/* Three pages of ten by four. The symbol page holds every printable symbol;
 * the space is a key of its own in the bottom row. */
static const char keyboard_keys[3][41] = {
    "1234567890qwertyuiopasdfghjkl-zxcvbnm_.@",
    "1234567890QWERTYUIOPASDFGHJKL-ZXCVBNM_.@",
    "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~        ",
};
static const char *const keyboard_page_names[3] = {"ABC", "#+=", "abc"};

#include "bird-layout.h"

/* The person's button layout: a press is read as the job it has in it. */
static unsigned press_layout;

/* Select and Start together leave a game, and every screen here at once. */
static u8 leave_pair;
static int input_leaves(const struct input_event *event) {
    u8 bit = event->type != EV_KEY ? 0U : event->code == BTN_SELECT ? 1U : event->code == BTN_START ? 2U : 0U;
    leave_pair = event->value ? leave_pair | bit : leave_pair & (u8)~bit;
    return leave_pair == 3U;
}

/* Next key press, or 0 when the gamepad is gone or its two buttons to leave are down. */
static u16 input_next_press(int input) {
    struct pollfd poll;
    struct input_event event;
    long result;
    for (;;) {
        poll.fd = input;
        poll.events = POLLIN;
        poll.revents = 0;
        result = sys_ppoll(&poll, 1, 0);
        if (result == -EINTR) continue;
        if (result < 0 || !(poll.revents & POLLIN)) return 0;
        result = sys_read(input, &event, sizeof(event));
        if (result == -EINTR || result == -EAGAIN) continue;
        if (result != sizeof(event) || input_leaves(&event)) return 0;
        if (event.type == EV_KEY && event.value == 1)
            return (u16)layout_code(press_layout, event.code);
    }
}

static void screen_clear(void) {
    rectangle(0, 0, BIRD_DEVICE_FB_WIDTH, BIRD_DEVICE_FB_HEIGHT, WIFI_COLOR_BACKGROUND);
}

static void screen_line(int y, const char *text, int scale, u32 color) {
    rectangle(50, y, 620, 9 * scale, WIFI_COLOR_BACKGROUND);
    label_text(50, y, text, scale, color);
}

static void keyboard_start(struct keyboard *keys, const char *text) {
    keys->page = 0;
    keys->row = 0;
    keys->column = 0;
    keys->length = 0;
    while (*text && keys->length < KEYBOARD_TEXT_MAX) keys->text[keys->length++] = *text++;
    keys->text[keys->length] = '\0';
}

static void keyboard_key_box(int row, int column, int *x, int *y, int *width) {
    *y = KEYS_Y + row * (KEY_H + KEY_GAP);
    if (row < 4) {
        *x = KEYS_X + column * (KEY_W + KEY_GAP);
        *width = KEY_W;
    } else {
        *x = KEYS_X + column * (ACTION_W + KEY_GAP);
        *width = ACTION_W;
    }
}

static void keyboard_draw_key(const struct keyboard *keys, int row, int column) {
    static const char *const names[3] = {"", "SPACE", "DELETE"};
    int x;
    int y;
    int width;
    int selected = row == keys->row && column == keys->column;
    u32 text = selected ? WIFI_COLOR_BAR_TEXT : COLOR_TEXT;
    keyboard_key_box(row, column, &x, &y, &width);
    rectangle(x, y, width, KEY_H, selected ? COLOR_ACTIVE : WIFI_COLOR_KEY);
    if (row < 4) {
        char c = keyboard_keys[keys->page][row * 10 + column];
        if (c != ' ') label_character(x + (width - 15) / 2, y + 7, (u8)c, 3, text);
    } else {
        const char *name = column == 0 ? keyboard_page_names[keys->page]
            : column == 3 ? keys->done : names[column];
        label_text(x + (width - words_length(name) * 12) / 2, y + 14, name, 2, text);
    }
}

/* The end of the text, with the cursor behind it. */
static void keyboard_draw_field(const struct keyboard *keys) {
    int visible = keys->length < 33 ? keys->length : 33;
    int first = keys->length - visible;
    int index;
    rectangle(50, 104, 620, 46, WIFI_COLOR_KEY);
    for (index = 0; index < visible; index++)
        label_character(62 + index * 18, 112,
                        keys->stars ? (u8)'*' : (u8)keys->text[first + index], 3, COLOR_TEXT);
    rectangle(62 + visible * 18, 112, 3, 27, COLOR_ACTIVE);
}

static void keyboard_draw(const struct keyboard *keys) {
    int row;
    int column;
    keyboard_draw_field(keys);
    for (row = 0; row < 5; row++)
        for (column = 0; column < (row < 4 ? 10 : 4); column++)
            keyboard_draw_key(keys, row, column);
}

/* The line under the keys: a note, or with none how long the text is. */
static void keyboard_status(const struct keyboard *keys, const char *text) {
    char count[24];
    if (!text) {
        int digits = decimal_text(count, keys->length);
        const char *suffix = keys->length == 1 ? " CHARACTER" : " CHARACTERS";
        int index = 0;
        while (suffix[index]) {
            count[digits + index] = suffix[index];
            index++;
        }
        count[digits + index] = '\0';
        text = count;
    }
    screen_line(404, text, 2, COLOR_MUTED);
}

static void keyboard_move(struct keyboard *keys, u16 code) {
    int row = keys->row;
    int column = keys->column;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        int width = row < 4 ? 10 : 4;
        keys->column = (column + (code == BTN_DPAD_LEFT ? width - 1 : 1)) % width;
    } else {
        int next = (row + (code == BTN_DPAD_UP ? 4 : 1)) % 5;
        if (row == 4) keys->column = column * 5 / 2 + 1;
        else if (next == 4) keys->column = column * 4 / 10;
        keys->row = next;
    }
    keyboard_draw_key(keys, row, column);
    keyboard_draw_key(keys, keys->row, keys->column);
}

#define KEYBOARD_IDLE 0    /* nothing for the caller to do */
#define KEYBOARD_TYPED 1   /* the text changed */
#define KEYBOARD_FULL 2    /* no room for another character */
#define KEYBOARD_DONE 3    /* START or the last wide key */
#define KEYBOARD_LEAVE 4   /* B with nothing left to delete */

static int keyboard_type(struct keyboard *keys, char c, int limit) {
    if (keys->length >= limit) return KEYBOARD_FULL;
    keys->text[keys->length++] = c;
    keys->text[keys->length] = '\0';
    keyboard_draw_field(keys);
    return KEYBOARD_TYPED;
}

static int keyboard_delete(struct keyboard *keys) {
    if (!keys->length) return KEYBOARD_IDLE;
    keys->text[--keys->length] = '\0';
    keyboard_draw_field(keys);
    return KEYBOARD_TYPED;
}

/* The D-pad, A, B, Y (next page) and START. */
static int keyboard_press(struct keyboard *keys, u16 code, int limit) {
    int row;
    int column;
    if (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN || code == BTN_DPAD_LEFT ||
        code == BTN_DPAD_RIGHT) {
        keyboard_move(keys, code);
    } else if (code == BIRD_BUTTON_Y ||
               (code == BIRD_BUTTON_A && keys->row == 4 && keys->column == 0)) {
        keys->page = (keys->page + 1) % 3;
        for (row = 0; row < 5; row++)
            for (column = 0; column < (row < 4 ? 10 : 4); column++)
                if (row < 4 || column == 0) keyboard_draw_key(keys, row, column);
    } else if (code == BIRD_BUTTON_B) {
        return keys->length ? keyboard_delete(keys) : KEYBOARD_LEAVE;
    } else if (code == BIRD_BUTTON_A && keys->row < 4) {
        char c = keyboard_keys[keys->page][keys->row * 10 + keys->column];
        if (c != ' ') return keyboard_type(keys, c, limit);
    } else if (code == BIRD_BUTTON_A && keys->column == 1) {
        return keyboard_type(keys, ' ', limit);
    } else if (code == BIRD_BUTTON_A && keys->column == 2) {
        return keyboard_delete(keys);
    } else if (code == BTN_START || (code == BIRD_BUTTON_A && keys->column == 3)) {
        return KEYBOARD_DONE;
    }
    return KEYBOARD_IDLE;
}

#endif
