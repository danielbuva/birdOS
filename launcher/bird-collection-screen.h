/* Naming, renaming and deleting a collection (docs/COLLECTIONS.md).
 *
 * The menu leaves what it wants in the launch request, "new" and an address or
 * "edit" and a name, and exits; this is the screen that does it. Included by
 * bird-input-tester.c behind the keyboard. */
#ifndef BIRD_COLLECTION_SCREEN_H
#define BIRD_COLLECTION_SCREEN_H

#define COLLECTION_DIRECTORY "/storage/bird-data/Bird/state/collections"
#define COLLECTION_REQUEST "/run/bird/bird-launch-request"
#define COLLECTION_NAME_LIMIT 63
#define COLLECTION_VALUE_MAX 511
#define COLLECTION_PATH_MAX (sizeof(COLLECTION_DIRECTORY) + PERSON_MAX + COLLECTION_NAME_LIMIT + 32U)

#define COLLECTION_ROWS 0    /* rename or delete */
#define COLLECTION_NAMING 1
#define COLLECTION_ASK 2     /* really delete? */
#define COLLECTION_FAILED 3

struct collection_screen {
    int view;
    int selected;
    int renaming; /* else a new one */
    char value[COLLECTION_VALUE_MAX + 1]; /* the address, or the old name */
    struct keyboard keys;
};

/* Whoever plays has their own (bird-person.h). */
static const char *collection_folder(void) {
    return person_path(COLLECTION_DIRECTORY);
}

static void collection_file_path(const char *name, const char *suffix, char *out) {
    const char *parts[5] = {collection_folder(), "/", name, suffix, 0};
    int at = 0;
    for (int part = 0; parts[part]; part++)
        for (const char *from = parts[part]; *from; from++) out[at++] = *from;
    out[at] = '\0';
}

static int collection_rename_file(const char *from, const char *to) {
    return syscall6(38, AT_FDCWD, (long)from, AT_FDCWD, (long)to, 0, 0) == 0;
}

/* Check and take a free name in the same call. An unsuccessful open tells
 * us neither that the name was free nor that it still is. */
static int collection_take_name(const char *from, const char *to) {
    long result = syscall6(276 /* renameat2 */, AT_FDCWD, (long)from, AT_FDCWD,
                           (long)to, 1 /* RENAME_NOREPLACE */, 0);
    return result == -17 /* EEXIST */ ? -1 : result == 0;
}

static int collection_unlink(const char *path) {
    long result = syscall6(35, AT_FDCWD, (long)path, 0, 0, 0, 0);
    return result == 0 || result == -ENOENT;
}

static void collection_sync_directory(void) {
    long fd = sys_open(collection_folder(), O_RDONLY | O_CLOEXEC);
    if (fd < 0) return;
    (void)syscall6(82, fd, 0, 0, 0, 0, 0);
    sys_close((int)fd);
}

static int collection_write(int fd, const char *bytes, long length) {
    while (length > 0) {
        long n = sys_write(fd, bytes, (u64)length);
        if (n == -EINTR) continue;
        if (n <= 0) return 0;
        bytes += n;
        length -= n;
    }
    return 1;
}

#define COLLECTION_MOST (8U << 20) /* as LIST_MOST in bird-launcher.c */

/* Puts the address in the collection of this name, making it if it is new.
 * The old lines are copied into a new file that replaces it. */
static int collection_add(const char *name, const char *address) {
    char path[COLLECTION_PATH_MAX];
    char temp[COLLECTION_PATH_MAX];
    char chunk[512];
    long in;
    long out;
    int held = 0;
    int at = 0;      /* how much of the address the line matches, or -1 */
    u32 all = 0U;
    char last = '\n';
    int failed = 0;
    int length = string_length(address);
    (void)syscall6(34, AT_FDCWD, (long)collection_folder(), 0700, 0, 0, 0);
    collection_file_path(name, ".txt", path);
    collection_file_path(name, ".tmp", temp);
    out = sys_open_mode(temp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (out < 0) return 0;
    in = sys_open(path, O_RDONLY | O_CLOEXEC);
    if (in < 0 && in != -ENOENT) failed = 1;
    while (in >= 0 && !failed) {
        long n = sys_read((int)in, chunk, sizeof(chunk));
        if (n == -EINTR) continue;
        if (n <= 0) {
            failed = n < 0;
            break;
        }
        if ((all += (u32)n) > COLLECTION_MOST) {
            failed = 1;
            break;
        }
        for (long i = 0; i < n; i++) {
            last = chunk[i];
            if (last == '\n') {
                held |= at == length;
                at = 0;
            } else if (at >= 0 && at < length && last == address[at]) {
                at++;
            } else if (!(last == '\r' && at == length)) {
                at = -1;
            }
        }
        failed = !collection_write((int)out, chunk, n);
    }
    held |= at == length;
    if (in >= 0) sys_close((int)in);
    if (!failed && last != '\n') failed = !collection_write((int)out, "\n", 1);
    if (!failed && !held)
        failed = !collection_write((int)out, address, length) ||
                 !collection_write((int)out, "\n", 1);
    failed = failed || syscall6(82, out, 0, 0, 0, 0, 0) < 0;
    failed = sys_close((int)out) < 0 || failed;
    if (!failed) failed = !collection_rename_file(temp, path);
    if (failed) {
        collection_unlink(temp);
        return 0;
    }
    collection_sync_directory();
    return 1;
}

static int collection_same_name(const char *a, const char *b) {
    for (;; a++, b++) {
        char x = *a >= 'A' && *a <= 'Z' ? (char)(*a + 32) : *a;
        char y = *b >= 'A' && *b <= 'Z' ? (char)(*b + 32) : *b;
        if (x != y) return 0;
        if (!x) return 1;
    }
}

/* 1: renamed. 0: it failed. -1: another collection has that name. */
static int collection_rename(const char *old, const char *name) {
    char from[COLLECTION_PATH_MAX];
    char to[COLLECTION_PATH_MAX];
    char temp[COLLECTION_PATH_MAX];
    collection_file_path(old, ".txt", from);
    collection_file_path(name, ".txt", to);
    if (!collection_same_name(old, name)) {
        int taken = collection_take_name(from, to);
        if (taken != 1) return taken;
    } else {
        /* The card takes "rpg" and "RPG" for one file, so a change of capitals
         * goes by way of a third name. Keep it short enough to show in the
         * menu if the power goes between the moves. */
        char held[COLLECTION_NAME_LIMIT + 1];
        int i = 0;
        while (name[i] && i < COLLECTION_NAME_LIMIT - 1) {
            held[i] = name[i];
            i++;
        }
        while (i && (name[i] & 0xc0) == 0x80) i--;
        held[i] = name[i] == '~' ? '_' : '~';
        held[i + 1] = 0;
        collection_file_path(held, ".txt", temp);
        if (collection_take_name(from, temp) != 1) return 0;
        int taken = collection_take_name(temp, to);
        if (taken != 1) {
            /* Someone may have used either name in the meantime. */
            (void)collection_take_name(temp, from);
            collection_sync_directory();
            return taken;
        }
    }
    collection_sync_directory();
    return 1;
}

/* Spaces off both ends. Returns what is wrong with the name, or 0. */
static const char *collection_name_fault(char *name) {
    int start = 0;
    int length = 0;
    while (name[start] == ' ') start++;
    while (name[start + length]) {
        name[length] = name[start + length];
        length++;
    }
    while (length && name[length - 1] == ' ') length--;
    name[length] = '\0';
    if (!length) return "TYPE A NAME";
    if (name[0] == '.') return "A NAME CAN'T START WITH A DOT";
    for (int i = 0; i < length; i++)
        for (const char *no = "\"*/:<>?\\|"; *no; no++)
            if (name[i] == *no) return "A NAME CAN'T HOLD \" * / : < > ? \\ |";
    return 0;
}

static void collection_draw_rows(const struct collection_screen *screen) {
    static const char *const names[2] = {"RENAME", "DELETE"};
    for (int row = 0; row < 2; row++) {
        int selected = row == screen->selected;
        rectangle(50, 140 + row * 56, 620, 46, selected ? WIFI_COLOR_BAR : WIFI_COLOR_KEY);
        label_text(66, 150 + row * 56, names[row], 3,
                   selected ? WIFI_COLOR_BAR_TEXT : COLOR_TEXT);
    }
}

/* The narrow crop leaves 620 logical pixels between the list margins.
 * A complete name still fits on two ordinary 2x lines before the next row. */
static void collection_draw_title(int y, const char *name) {
#if BIRD_DEVICE_FB_WIDTH < 720
    if (words_length(name) * 18 > 620) {
        int column = 0;
        for (const char *at = words_of(name); *at;) {
            u32 c = words_decode(&at);
            int cells = words_columns(c);
            if (column + cells > 51) {
                column = 0;
                y += 24;
            }
            words_character(50 + column * 12, y, c, 2, COLOR_TEXT);
            column += cells;
        }
        return;
    }
#endif
    label_text(50, y, name, 3, COLOR_TEXT);
}

static void collection_show(struct collection_screen *screen, int view) {
    screen->view = view;
    screen_clear();
    if (view == COLLECTION_NAMING) {
        label_text(50, 76, screen->renaming ? "RENAME COLLECTION"
                                            : "ENTER COLLECTION NAME", 2, COLOR_MUTED);
        screen->keys.done = "SAVE";
        keyboard_draw(&screen->keys);
        label_text((LAYOUT_W - 12 * words_length("A TYPE  B BACKSPACE  Y KEYBOARD PAGE")) / 2, 428,
                   "A TYPE  B BACKSPACE  Y KEYBOARD PAGE", 2, WIFI_COLOR_BAR);
        label_text((LAYOUT_W - 12 * words_length("SELECT CANCEL  START SAVE")) / 2, 454,
                   "SELECT CANCEL  START SAVE", 2, WIFI_COLOR_BAR);
    } else if (view == COLLECTION_ROWS) {
        collection_draw_title(76, screen->value);
        collection_draw_rows(screen);
        label_text(50, 440, "A SELECT   B BACK", 2, WIFI_COLOR_BAR);
    } else if (view == COLLECTION_ASK) {
        label_text(50, 150, "DELETE COLLECTION", 3, COLOR_TEXT);
        collection_draw_title(200, screen->value);
        label_text(50, 260, "ITS GAMES STAY ON THE CARD", 2, COLOR_MUTED);
        label_text(50, 440, "A DELETE   B CANCEL", 2, WIFI_COLOR_BAR);
    } else {
        label_text(50, 150, "COULD NOT SAVE COLLECTION", 3, COLOR_DANGER);
        label_text(50, 440, "A OR B BACK", 2, WIFI_COLOR_BAR);
    }
}

/* One press. 0 when the screen is done. */
static int collection_press(struct collection_screen *screen, u16 code) {
    if (screen->view == COLLECTION_FAILED)
        return code != BIRD_BUTTON_A && code != BIRD_BUTTON_B;
    if (screen->view == COLLECTION_ROWS) {
        if (code == BIRD_BUTTON_B) return 0;
        if (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN) {
            screen->selected ^= 1;
            collection_draw_rows(screen);
        } else if (code == BIRD_BUTTON_A && screen->selected) {
            collection_show(screen, COLLECTION_ASK);
        } else if (code == BIRD_BUTTON_A) {
            keyboard_start(&screen->keys, screen->value);
            collection_show(screen, COLLECTION_NAMING);
        }
    } else if (screen->view == COLLECTION_ASK) {
        if (code == BIRD_BUTTON_B) {
            collection_show(screen, COLLECTION_ROWS);
        } else if (code == BIRD_BUTTON_A) {
            char path[COLLECTION_PATH_MAX];
            collection_file_path(screen->value, ".txt", path);
            if (!collection_unlink(path)) {
                collection_show(screen, COLLECTION_FAILED);
                return 1;
            }
            collection_sync_directory();
            return 0;
        }
    } else {
        int result;
        if (code == BTN_SELECT) result = KEYBOARD_LEAVE;
        else result = keyboard_press(&screen->keys, code, COLLECTION_NAME_LIMIT);
        if (result == KEYBOARD_LEAVE) {
            if (!screen->renaming) return 0;
            collection_show(screen, COLLECTION_ROWS);
        } else if (result == KEYBOARD_TYPED) {
            keyboard_status(&screen->keys, 0);
        } else if (result == KEYBOARD_FULL) {
            keyboard_status(&screen->keys, "MAXIMUM NAME LENGTH REACHED");
        } else if (result == KEYBOARD_DONE) {
            char name[KEYBOARD_TEXT_MAX + 1];
            const char *fault;
            int saved;
            for (int i = 0; i <= screen->keys.length; i++) name[i] = screen->keys.text[i];
            fault = collection_name_fault(name);
            if (fault) {
                keyboard_status(&screen->keys, fault);
                return 1;
            }
            saved = screen->renaming ? collection_rename(screen->value, name)
                                     : collection_add(name, screen->value);
            if (saved < 0) keyboard_status(&screen->keys, "ANOTHER COLLECTION HAS THAT NAME");
            else if (!saved) collection_show(screen, COLLECTION_FAILED);
            else return 0;
        }
    }
    return 1;
}

/* "new\nADDRESS\n" or "edit\nNAME\n", read once and removed. */
static int collection_take_request(struct collection_screen *screen) {
    char text[COLLECTION_VALUE_MAX + 8];
    long fd = sys_open(COLLECTION_REQUEST, O_RDONLY | O_CLOEXEC);
    long length = 0;
    int at = 0;
    int out = 0;
    if (fd < 0) return 0;
    for (;;) {
        long n = sys_read((int)fd, text + length, sizeof(text) - 1U - (u64)length);
        if (n == -EINTR) continue;
        if (n <= 0) break;
        length += n;
    }
    sys_close((int)fd);
    collection_unlink(COLLECTION_REQUEST);
    text[length] = '\0';
    while (text[at] && text[at] != '\n') at++;
    if (!text[at]) return 0;
    text[at++] = '\0';
    while (text[at] && text[at] != '\n' && out < COLLECTION_VALUE_MAX)
        screen->value[out++] = text[at++];
    screen->value[out] = '\0';
    if (!out || text[at] != '\n') return 0;
    screen->renaming = strings_equal(text, "edit");
    if (screen->renaming)
        return out <= COLLECTION_NAME_LIMIT && screen->value[0] != '.';
    return strings_equal(text, "new");
}

static void collection_application(void) {
    static struct collection_screen screen;
    int input;
    if (!collection_take_request(&screen)) return;
    read_person();
    input = open_gamepad();
    if (input < 0) return;
    framebuffer_fd = (int)sys_open(BIRD_DEVICE_FRAMEBUFFER_NODE, O_RDWR | O_CLOEXEC);
    if (framebuffer_fd < 0) {
        sys_close(input);
        return;
    }
    framebuffer = sys_mmap(framebuffer_fd, BIRD_DEVICE_FB_MAPPING_BYTES);
    if ((long)framebuffer >= 0) {
        screen.selected = 0;
        keyboard_start(&screen.keys, "");
        collection_show(&screen, screen.renaming ? COLLECTION_ROWS : COLLECTION_NAMING);
        for (;;) {
            u16 code = input_next_press(input);
            if (!code || !collection_press(&screen, code)) break;
        }
        (void)sys_munmap((void *)framebuffer, BIRD_DEVICE_FB_MAPPING_BYTES);
    }
    sys_close(framebuffer_fd);
    sys_close(input);
}

#endif
