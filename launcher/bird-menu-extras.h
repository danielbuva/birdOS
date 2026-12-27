/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The menu's optional extras (docs/MENU.md, Sounds, screensaver and clips).
 * Part of bird-launcher.c, which includes it after bird-pictures.h. All are off
 * until chosen; off, a press costs one test each and nothing is opened.
 *
 * Sounds are made by bird-chime, a program of its own. The menu only tells it
 * what happened, after drawing it, with one datagram that nobody waits for.
 * The screensaver draws on the screen while every other drawing goes to a copy,
 * which is put back when it ends. A clip is frames the scraper made ahead, in
 * the blocks of its pictures: the menu decodes no video. */

#define CHIME_MOVE 'm'
#define CHIME_SELECT 's'
#define CHIME_BACK 'b'
#define CHIME_VALUE 'v'  /* a setting changed: ours sounds as a move */
#define CHIME_HERE 'h'   /* the menu is on the screen */
#define CHIME_GONE 'g'   /* something else takes it: be silent at once */

struct unix_address { u16 family; char path[108]; };

/* Haptics (docs/MENU.md): the pad's motor, a force feedback device in Linux.
 * Off, nothing here is opened. On, one effect is uploaded once and a press
 * writes one event: the driver starts the motor from a worker and the kernel
 * stops it when the effect's time is up, so the menu waits for neither. The
 * effect belongs to this descriptor, so leaving for a game stops the motor. */
#define EVIOCSFF_RUMBLE 0x40304580UL
struct haptic_effect { /* struct ff_effect with its rumble member */
    u16 type;
    short id;
    u16 direction, button, interval, length, delay, pad;
    u16 strong, weak, rest[14];
};
_Static_assert(sizeof(struct haptic_effect) == 48U, "the kernel's ff_effect");
#define HAPTIC_STEPS 10U
static u16 haptic_id;

static __attribute__((noinline, minsize)) void haptic_set(u32 strength) {
    /* Steps 1 to 10: milliseconds and power. 1, 4 and 10 are what was Light,
     * Medium and Strong; past 4 the motor has full power and only runs longer. */
    static const u8 length[HAPTIC_STEPS] = {16, 18, 20, 22, 25, 28, 31, 34, 37, 40};
    static const u16 power[HAPTIC_STEPS] = {0xa000, 0xc000, 0xe000, 0xffff, 0xffff,
                                            0xffff, 0xffff, 0xffff, 0xffff, 0xffff};
    struct haptic_effect effect = {0};
    if (haptic_fd >= 0) sys_close(haptic_fd);
    haptic_fd = -1;
    if (!strength || strength > HAPTIC_STEPS) return;
    haptic_fd = (int)fixed_open(BIRD_DEVICE_INPUT_NODE, 1 /* O_WRONLY */ | O_NONBLOCK | O_CLOEXEC);
    if (haptic_fd < 0) return;
    effect.type = 0x50U; /* FF_RUMBLE */
    effect.id = -1;
    effect.length = length[strength - 1U];
    effect.strong = power[strength - 1U];
    if (sys_ioctl(haptic_fd, EVIOCSFF_RUMBLE, &effect) < 0) {
        sys_close(haptic_fd);
        haptic_fd = -1;
        return;
    }
    haptic_id = (u16)effect.id;
}

static __attribute__((noinline, minsize)) void haptic_tick(void) {
    struct input_event event = {0};
    event.type = 0x15U; /* EV_FF */
    event.code = haptic_id;
    event.value = 1;
    (void)sys_write(haptic_fd, &event, sizeof(event));
}

static __attribute__((noinline, minsize)) int extras_socket(void) {
    return (int)sys_socket(1, 2 | O_CLOEXEC | O_NONBLOCK, 0);
}

static __attribute__((noinline, minsize)) void extras_send(int fd, const struct unix_address *to, u32 path_bytes,
                        const char *text, u32 length) {
    (void)syscall6(206, fd, (long)text, length, 0x40 /* MSG_DONTWAIT */,
                   (long)to, 2U + path_bytes);
}

/* The name is abstract, so it is the same for the early menu, whose paths are
 * gone after switch_root. Before the card has said whether sounds are on, a
 * press is sent anyway: bird-click may be listening (docs/MENU.md, The first
 * press), and if nobody is, the send fails and that is all. */
static __attribute__((noinline, minsize)) void chime(char what) {
    static const struct unix_address address = {1, "\0bird-chime"};
    static int fd = -1;
    if (chime_known) {
        if (!chime_mode) return;
        /* 'h', 'g' and '2' (a find in Magpie) are not presses. */
        if (haptic_fd >= 0 && what != CHIME_HERE && what != CHIME_GONE && what != '2') haptic_tick();
        if (!(chime_mode & CHIME_SOUND)) return;
    }
    if (fd < 0) fd = extras_socket();
    if (fd >= 0) extras_send(fd, &address, sizeof("\0bird-chime") - 1U, &what, 1U);
}

/* One command to bird-init, without waiting for an answer. */
static __attribute__((noinline, minsize)) void tell_init(const char *command, u32 length) {
    static const struct unix_address address = {1, "init.sock"};
    int fd;
    if (runtime_dir_fd < 0 || syscall6(50 /* fchdir */, runtime_dir_fd, 0, 0, 0, 0, 0) < 0)
        return;
    fd = extras_socket();
    if (fd < 0) return;
    extras_send(fd, &address, sizeof("init.sock"), command, length);
    sys_close(fd);
}

/* The setting changed. bird-init starts bird-chime again, which reads it, and
 * does not start it for off: the file is gone then. */
static void restart_chime(void) {
    tell_init("restart bird-chime", sizeof("restart bird-chime") - 1U);
}

/* ---- the screensaver ---- */

#define SAVER_STEP_MS 10000U
#define SAVER_TRIES 4U
_Static_assert(RG34XX_FB_STRIDE == RG34XX_FB_WIDTH * 4U, "the copy has the screen's shape");
static u32 saver_hold[RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT]
    __attribute__((aligned(RETURN_PAGE)));
static volatile u8 *saver_display;
#ifdef LOOK_PANEL_DRAWS
/* Where a look draws the quick panel: blending on the screen itself would read
 * it back, which is slow. Whole pages, so giving it back takes nothing else. */
static u32 quick_page[(RG34XX_FB_BYTES + RETURN_PAGE - 1U) / RETURN_PAGE * RETURN_PAGE / 4U]
    __attribute__((aligned(RETURN_PAGE)));
#endif
/* The quick panel, drawn out of sight while Menu is down and shown when it is
 * let go (bird-quick.h). quick_screen is set while it waits: the screen itself. */
static u32 quick_ready[(RG34XX_FB_BYTES + RETURN_PAGE - 1U) / RETURN_PAGE * RETURN_PAGE / 4U]
    __attribute__((aligned(RETURN_PAGE)));
static volatile u8 *quick_screen;
static u64 saver_due_ms;
static u32 saver_seed;

static __attribute__((noinline, minsize)) u32 saver_random(u32 below) {
    saver_seed = saver_seed * 1664525U + 1013904223U;
    return below ? (saver_seed >> 8) % below : 0U;
}

/* Eight pixels at a time. The screen's memory isn't cached, and a load from it takes as
 * long for 4 bytes as for the 32 of a pair: on C the whole screen took 71 ms with the
 * first, 18 ms with two loads of 16 and 9 ms with pairs. Volatile, or the compiler makes a
 * call to memcpy of it. */
typedef u32 four_pixels __attribute__((vector_size(16), aligned(4), may_alias));
static __attribute__((noinline)) void copy_pixels(volatile u32 *to, const volatile u32 *from, u32 count) {
    for (; count >= 8U; count -= 8U, to += 8, from += 8) {
        four_pixels first, second;
#ifdef __aarch64__
        __asm__ volatile("ldp %q0, %q1, [%2]\n\tstp %q0, %q1, [%3]"
                         : "=&w"(first), "=&w"(second) : "r"(from), "r"(to) : "memory");
#else
        first = *(const volatile four_pixels *)from;
        second = *(const volatile four_pixels *)(from + 4);
        *(volatile four_pixels *)to = first;
        *(volatile four_pixels *)(to + 4) = second;
#endif
    }
    for (u32 i = 0U; i < count; i++) to[i] = from[i];
}

static __attribute__((noinline)) void copy_screen(volatile u32 *to, const volatile u32 *from) {
    copy_pixels(to, from, RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT);
}

/* A game's picture at a new place, or a small square. */
static __attribute__((noinline, minsize)) void draw_saver(void) {
    volatile u8 *hold = fb;
    fb = saver_display;
    rectangle(0, 0, RG34XX_FB_WIDTH, RG34XX_FB_HEIGHT, 0U);
    picture_width = 0U;
    /* Kids see the square only: a random game could be any on the card. */
    if (pictures_installed && storage_ready && catalog.entry_count && menu_lock != MENU_LOCK_KIDS)
        for (u32 i = 0U; i < SAVER_TRIES && !picture_width; i++)
            read_picture(saver_random(catalog.entry_count));
    if (picture_width) {
        const char *name = catalog_entry_name(picture_item);
        u32 length = (u32)string_length(name);
        u32 x = 16U + saver_random(RG34XX_FB_WIDTH - 32U - PICTURE_MAX_WIDTH);
        u32 y = 16U + saver_random(RG34XX_FB_HEIGHT - 64U - picture_height);
        art_draw((u32 *)fb + y * RG34XX_FB_WIDTH + x, RG34XX_FB_WIDTH,
                 picture_blocks, picture_width, picture_height);
        if (length > PICTURE_TEXT) length = PICTURE_TEXT;
        draw_text_limited((int)x, (int)(y + picture_height) + 10, name,
                          MENU_LABEL_SCALE, color(150, 150, 150), length);
    } else {
        /* Still something that moves, so it doesn't look switched off. */
        rectangle(16 + (int)saver_random(RG34XX_FB_WIDTH - 44U),
                  16 + (int)saver_random(RG34XX_FB_HEIGHT - 44U), 12, 12, color(150, 150, 150));
    }
    framebuffer_barrier();
    fb = hold;
    picture_item = PICTURE_NOT_READ;
    saver_due_ms = boot_ms() + SAVER_STEP_MS;
}

/* A minute without a press. 0: the person did not ask for one. */
static __attribute__((noinline, minsize)) int start_saver(void) {
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888 ||
        !storage_ready || read_setting(SETTING_SCREENSAVER) != 1U)
        return 0;
    level_clear();
    finish_slide();
    clip_stop();
    copy_screen(saver_hold, (volatile u32 *)fb);
    saver_display = fb;
    fb = (volatile u8 *)saver_hold;
    saver = SAVER_PICTURE;
    saver_seed = (u32)boot_ms();
    draw_saver();
    return 1;
}

static __attribute__((noinline, minsize)) void stop_saver(void) {
    if (!saver) return;
    saver = 0;
    level_up = 0; /* the whole screen comes back, a bar over a panel too */
    if (quick_screen) { /* a panel that was never shown */
        saver_display = quick_screen;
        quick_screen = 0;
        discard_pages(quick_ready, sizeof(quick_ready));
    }
    fb = saver_display;
    copy_screen((volatile u32 *)fb, saver_hold);
    framebuffer_barrier();
    discard_pages(saver_hold, sizeof(saver_hold));
#ifdef LOOK_PANEL_DRAWS
    discard_pages(quick_page, sizeof(quick_page));
#endif
    /* A game page can read covers even when the list does not. */
    if (current_art && !view_takes_pictures()) close_art();
    forget_pictures();
    menu_dim_deadline_ms = 0U;
}

static __attribute__((noinline, minsize)) u64 saver_poll_timeout(u64 timeout_ms) {
    u64 now, wait;
    if (saver != SAVER_PICTURE || menu_dim_level) return timeout_ms;
    now = boot_ms();
    wait = saver_due_ms > now ? saver_due_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static __attribute__((noinline, minsize)) int service_saver(long poll_result) {
    if (poll_result != 0 || saver != SAVER_PICTURE || menu_dim_level || boot_ms() < saver_due_ms)
        return 0;
    draw_saver();
    return 1;
}
