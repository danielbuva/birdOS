/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A start that goes into a game shows no menu first (docs/RECENT_GAMES.md, "A
 * start without the menu"). Not in any build: compiled with -DBIRD_STRAIGHT.
 *
 * bird-standby leaves one word in the clock chip at switch-off. A menu program
 * that finds it draws black, listens to the buttons and draws its menu into
 * memory instead of the screen, until one of these:
 *   - a button is pressed: the menu, and the queued game is dropped;
 *   - the card is not ready after a second: the menu;
 *   - the card is ready and no game is queued, or the game can't start: the menu;
 *   - the game is queued: its last picture, or its name, and the hand-over. */
#include "bird-straight-word.h"

#define STRAIGHT_CARD_MS 1000U
#define STRAIGHT_BLACK_MARKER "/run/bird/bird-black-ready"
#define STRAIGHT_PICTURE MENU_DIM_SETTING_DIRECTORY "/resume-picture"
#define STRAIGHT_WIDE 320U
#define STRAIGHT_HIGH 240U

/* bird-picture.h's header. */
struct straight_picture {
    u32 magic;
    u16 width, height, out_width, out_height;
    u32 state_size, state_time;
    char state[236];
};

static volatile u8 *straight_screen; /* the panel, while fb is straight_menu_image */
static int straight_began;           /* this start drew black */
static u64 straight_deadline_ms;
static u8 straight_menu_image[RG34XX_FB_STRIDE * RG34XX_FB_HEIGHT] __attribute__((aligned(16)));

/* The clock's words as a file: the first eight, 32 bytes. */
__attribute__((noinline, minsize)) static int straight_clock(void) {
    char path[] = BIRD_CLOCK_FILE;
    long fd = -1;
    for (char n = '0'; fd < 0 && n < '8'; n++) {
        path[BIRD_CLOCK_DIGIT] = n;
        fd = sys_open(path, O_RDWR | O_CLOEXEC);
    }
    return (int)fd;
}

/* The word is cleared before anything is drawn, so one word gives one black
 * start at most: a program that fails here meets a menu next. */
__attribute__((noinline, minsize)) static void straight_begin(void) {
    char text[2048];
    u32 words[8], word, cleared = 0U;
    int fd, clear;
    if (!STORAGE_READY_SIGNAL[0] || storage_ready ||
        framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888) return;
    fd = straight_clock();
    if (fd < 0) return;
    clear = sys_pread(fd, words, sizeof(words), 0U) == (long)sizeof(words);
    word = clear ? words[BIRD_STRAIGHT_AT / 4U] : 0U;
    clear = clear && word >> 16 == BIRD_STRAIGHT_HALF &&
            sys_pwrite(fd, &cleared, 4U, BIRD_STRAIGHT_AT) == 4 &&
            sys_pread(fd, &cleared, 4U, BIRD_STRAIGHT_AT) == 4 && !cleared;
    sys_close(fd);
    if (!clear || words[BIRD_TRIAL_AT / 4U]) return; /* or a new build's try */
    /* The loader's count of starts that did not finish. */
    if (read_small_file("/proc/device-tree/chosen/bird,boot-safe", text, sizeof(text)) >= 4 &&
        (text[0] | text[1] | text[2] | text[3])) return;
    if (read_small_file("/proc/cmdline", text, sizeof(text)) <= 0 ||
        word != bird_straight_word(text)) return;
    rectangle(0, 0, RG34XX_FB_WIDTH, RG34XX_FB_HEIGHT, 0xff000000U);
    straight_screen = fb;
    fb = straight_menu_image;
    straight_began = 1;
}

/* The last start's game ran into its starter's time limit (bird-run.h). Read once. */
__attribute__((noinline, minsize)) static int straight_timed_out(void) {
    return fixed_unlink("/run/bird/bird-black-timeout") >= 0;
}

__attribute__((noinline, minsize)) static void straight_mark_black(void) {
    long fd = fixed_create(STRAIGHT_BLACK_MARKER, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    straight_deadline_ms = boot_ms() + STRAIGHT_CARD_MS;
    if (fd >= 0) sys_close((int)fd);
}

__attribute__((noinline, minsize)) static void straight_menu(const char *why) {
    const volatile u32 *from = (const volatile u32 *)straight_menu_image;
    volatile u32 *to = (volatile u32 *)straight_screen;
    if (!straight_screen) return;
    for (u32 i = 0U; i < sizeof(straight_menu_image) / 4U; i++) to[i] = from[i];
    fb = straight_screen;
    straight_screen = 0;
    mark_first_frame();
    /* This start has its menu: no game from it gets the black start's limit (bird-owner.h). */
    fixed_unlink(STRAIGHT_BLACK_MARKER);
    log_text("first_frame_visible boot_ms=");
    log_number(boot_ms());
    log_text(" input_ready=1 render=after-black reason=");
    log_text(why);
    log_text("\n");
}

/* The picture is of this game, and its state is still the one it was made with. */
static int straight_state_matches(const struct straight_picture *head, const char *game) {
    u64 stat[16];
    const char *state = head->state, *name = head->state, *relative;
    const char *stem = game;
    u32 i, length = 0U;
    int dirfd;
    for (i = 0U; i < sizeof(head->state) && head->state[i]; i++)
        if (head->state[i] == '/') name = head->state + i + 1;
    if (i == sizeof(head->state)) return 0;
    for (i = 0U; game[i]; i++)
        if (game[i] == '/') stem = game + i + 1;
    for (i = 0U; stem[i]; i++)
        if (stem[i] == '.') length = i;
    if (!length) length = i;
    for (i = 0U; i < length; i++)
        if (name[i] != stem[i]) return 0;
    if (!line_starts(name + length, string_length(name + length), ".state")) return 0;
    dirfd = anchored_dirfd(state, &relative);
    if (syscall6(79, dirfd, (long)relative, (long)stat, 0, 0, 0)) return 0;
    /* arm64's struct stat: st_size at 48, st_mtime at 88. */
    return (u32)stat[6] == head->state_size && (u32)stat[11] == head->state_time;
}

/* The kept pixels, whole steps larger, centred, a little dimmed. */
__attribute__((noinline, minsize)) static int straight_draw_picture(const char *game) {
    static u16 pixels[STRAIGHT_WIDE * STRAIGHT_HIGH];
    static u32 row[RG34XX_FB_WIDTH];
    struct straight_picture head;
    long fd = fixed_open(STRAIGHT_PICTURE, O_RDONLY | O_CLOEXEC);
    u32 size, step, left, top;
    int whole;
    if (fd < 0) return 0;
    whole = sys_read((int)fd, &head, sizeof(head)) == (long)sizeof(head) &&
            head.magic == 0x32504742U && head.width && head.height &&
            head.width <= STRAIGHT_WIDE && head.height <= STRAIGHT_HIGH;
    size = whole ? (u32)head.width * head.height * 2U : 0U;
    whole = whole && sys_read((int)fd, pixels, size) == (long)size;
    sys_close((int)fd);
    if (!whole || !straight_state_matches(&head, game)) return 0;
    step = RG34XX_FB_WIDTH / head.width;
    if (step > RG34XX_FB_HEIGHT / head.height) step = RG34XX_FB_HEIGHT / head.height;
    left = (RG34XX_FB_WIDTH - head.width * step) / 2U;
    top = (RG34XX_FB_HEIGHT - head.height * step) / 2U;
    /* Whole rows, each made once and copied down: the game waits for this. */
    for (u32 y = 0U; y < head.height; y++) {
        for (u32 x = 0U; x < head.width; x++) {
            u32 p = pixels[y * head.width + x];
            u32 r = (p >> 11) << 3, g = (p >> 5 & 63U) << 2, b = (p & 31U) << 3;
            u32 value = 0xff000000U | (r * 3U / 4U) << 16 | (g * 3U / 4U) << 8 | b * 3U / 4U;
            for (u32 i = 0U; i < step; i++) row[x * step + i] = value;
        }
        for (u32 k = 0U; k < step; k++) {
            volatile u32 *to = (volatile u32 *)(fb + (top + y * step + k) * RG34XX_FB_STRIDE) + left;
            for (u32 i = 0U; i < head.width * step; i++) to[i] = row[i];
        }
    }
    return 1;
}

/* The card is ready and the game is queued: show which one, on the panel. */
__attribute__((noinline, minsize)) static void straight_show_game(void) {
    volatile u8 *image = fb;
    const char *name;
    u32 length;
    if (!straight_screen || pending_launch.kind != PENDING_LAUNCH_GAME) return;
    fb = straight_screen;
    if (!straight_draw_picture(catalog_entry_path(pending_launch.index))) {
        name = catalog_entry_name(pending_launch.index);
        length = string_length(name);
        if (length > 36U) length = 36U;
        draw_text_limited((int)(RG34XX_FB_WIDTH - length * 18U) / 2, RG34XX_FB_HEIGHT / 2 - 12,
                          name, 3, 0xffffffffU, length);
    }
    fb = image;
}

/* Top of every turn of the event loop, while black. */
__attribute__((noinline, minsize)) static void straight_check(void) {
    if (!straight_screen) return;
    if (storage_ready) {
        if (pending_launch.kind == PENDING_LAUNCH_NONE) straight_menu("no-game");
    } else if (boot_ms() >= straight_deadline_ms) {
        straight_menu("card-slow");
    }
}

static u64 straight_timeout(u64 timeout_ms) {
    u64 now, left;
    if (!straight_screen || storage_ready) return timeout_ms;
    now = boot_ms();
    left = now < straight_deadline_ms ? straight_deadline_ms - now : 0U;
    return left < timeout_ms ? left : timeout_ms;
}

/* Any press brings the menu and drops the queued game; the press does no more. */
__attribute__((noinline, minsize)) static int straight_press(const struct input_event *event) {
    if (!straight_screen || event->type != EV_KEY || event->value != 1) return 0;
    straight_menu("button");
    visibly_cancel_pending_launch("button");
    return 1;
}
