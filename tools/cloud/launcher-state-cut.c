/* Guest-only entry point for task 50: exercise the actual launcher state
 * publishers without a framebuffer or physical device. The existing test
 * syscall seam forwards AArch64 Linux calls unchanged; only the selected
 * before/after mutation boundary pauses for the host's QEMU cut.
 *
 * Build with the freestanding launcher compiler flags, but never ship or
 * install this test binary. The runner owns the disposable mounted card.
 */
#define BIRD_HOST_TEST 1
#define PERSIST_UI_STATE 1
#include "../../launcher/bird-launcher.c"

static int tracing, step, stop_at = -1;

static long raw_call(long number, long a0, long a1, long a2,
                     long a3, long a4, long a5) {
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    register long x3 __asm__("x3") = a3;
    register long x4 __asm__("x4") = a4;
    register long x5 __asm__("x5") = a5;
    register long x8 __asm__("x8") = number;
    __asm__ volatile("svc 0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3),
                     "r"(x4), "r"(x5), "r"(x8) : "memory", "cc");
    return x0;
}

static void checkpoint(void) {
    static const char marker[] = "STATE_STEP\n", cut[] = "STATE_CUT\n";
    if (step++ == stop_at) {
        raw_call(64, 1, (long)cut, sizeof(cut)-1, 0, 0, 0);
        for (;;) raw_call(124, 0, 0, 0, 0, 0, 0);
    }
    raw_call(64, 1, (long)marker, sizeof(marker)-1, 0, 0, 0);
}

long bird_test_syscall6(long number, long a0, long a1, long a2,
                        long a3, long a4, long a5) {
    /* Only invoked while calling one specific publisher. Do not count
     * stdout diagnostic writes or ordinary catalog/favorites reads.
     * Include close on file descriptors to observe delayed errors. */
    int observed = tracing &&
        ((number == 56 && (a2 & (O_CREAT | O_TRUNC))) ||
         ((number == 64 || number == 68 || number == 82 ||
           number == 57) && a0 > 2) ||
         number == 35 || number == 38);
    if (observed) checkpoint();
    long result = raw_call(number, a0, a1, a2, a3, a4, a5);
    if (observed) checkpoint();
    return result;
}

/* Ordinary setting rows draw before publishing. Use only a private BSS
 * framebuffer as in the host menu test, never a device framebuffer. */
static u32 control_pixels[RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT];

static void controls_screen(void) {
    fb_var.xres = fb_var.xres_virtual = RG34XX_FB_WIDTH;
    fb_var.yres = fb_var.yres_virtual = RG34XX_FB_HEIGHT;
    fb_var.bits_per_pixel = 32;
    fb_var.red.offset = 16;
    fb_var.red.length = fb_var.green.length = fb_var.blue.length = 8;
    fb_var.green.offset = 8;
    fb_fix.type = FB_TYPE_PACKED_PIXELS;
    fb_fix.visual = FB_VISUAL_TRUECOLOR;
    fb_fix.line_length = RG34XX_FB_STRIDE;
    fb_fix.smem_len = sizeof(control_pixels);
    fb = (volatile u8 *)control_pixels;
    configure_framebuffer_path();
}

static void press_control(u32 node) {
    (void)go_to_menu_page(menu_node[node].parent, node);
    if (selected_node() != node) sys_exit(5);
    change_setting(1);
    if (setting_failed) sys_exit(5);
}

static u32 read_power_mode(void) { return read_setting(SETTING_POWER_MODE); }

static void ordinary_controls(const char *mode) {
    if (stop_at >= 0) sys_exit(2);
    storage_ready = 1;
    if (catalog_load_runtime_once() != CATALOG_LOAD_ADOPTED) sys_exit(3);
    load_favorites();
    if (!favorites_loaded || !catalog.entry_count) sys_exit(4);
    if (string_equal(mode, "controls-set")) {
        if (favorite_count || !menu_dim_allowed() || read_power_mode()) sys_exit(5);
        set_favorite(0, 1);
        if (save_favorites()) sys_exit(5);
        controls_screen();
        press_control(MENU_NODE_MANAGE_HARDWARE_DISPLAY_DIMMING);
        press_control(MENU_NODE_MANAGE_HARDWARE_BATTERY_POWER);
    } else if (string_equal(mode, "controls-clear")) {
        if (favorite_count != 1 || !is_favorite(0) || menu_dim_allowed() ||
            read_power_mode() != 1U) sys_exit(5);
        set_favorite(0, 0);
        if (save_favorites()) sys_exit(5);
        controls_screen();
        press_control(MENU_NODE_MANAGE_HARDWARE_DISPLAY_DIMMING);
        press_control(MENU_NODE_MANAGE_HARDWARE_BATTERY_POWER); /* performance -> saver */
        if (read_power_mode() != 2U) sys_exit(5);
        press_control(MENU_NODE_MANAGE_HARDWARE_BATTERY_POWER); /* saver -> balanced: real unlink */
    } else if (string_equal(mode, "controls-balanced")) {
        /* Already balanced: acknowledge the desired state without cycling
         * to performance. This is a read-only test-driver no-op, not a
         * second press in the actual menu. */
        if (read_power_mode() != 0U) sys_exit(5);
    }
    log_text("CONTROL_VIEW ");
    log_number(favorite_count);
    log_text(" ");
    log_number(is_favorite(0) != 0);
    log_text(" ");
    log_number(menu_dim_allowed() != 0);
    log_text(" ");
    log_number(read_power_mode());
    log_text("\n");
}

static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack) {
    int result = 2;
    if (stack[0] == 3) {
        const char *mode = (const char *)stack[2];
        const char *cut = (const char *)stack[3];
        if (!string_equal(cut, "-1")) {
            if (*cut < '0' || *cut > '9') sys_exit(2);
            stop_at = 0;
            while (*cut >= '0' && *cut <= '9') {
                if (stop_at > 100000) sys_exit(2);
                stop_at = stop_at * 10 + *cut++ - '0';
            }
            if (*cut) sys_exit(2);
        }
        if (string_equal(mode, "favorites")) {
            /* A synthetic runtime catalogue must be mounted; never use the
             * embedded development library as the guest's fixture data. */
            storage_ready = 1;
            if (catalog_load_runtime_once() != CATALOG_LOAD_ADOPTED)
                sys_exit(3);
            load_favorites();
            if (!favorites_loaded || !catalog.entry_count) sys_exit(4);
            /* Retry the same desired edit, not an unconditional toggle. */
            if (is_favorite(0)) result = 0;
            else {
                set_favorite(0, 1);
                tracing = 1;
                result = save_favorites();
            }
        } else if (string_equal(mode, "recent") || string_equal(mode, "recent-read")) {
            /* Ordinary launch and separate read-only reopen. Unlike the
             * strict state publishers, recent history is not durable on
             * launch; do not make it sync or count cut boundaries. */
            if (stop_at >= 0) sys_exit(2);
            storage_ready = 1;
            if (catalog_load_runtime_once() != CATALOG_LOAD_ADOPTED)
                sys_exit(3);
            load_recent();
            if (!recent_loaded || !catalog.entry_count) sys_exit(4);
            if (string_equal(mode, "recent")) save_recent(0);
            log_text("RECENT_VIEW");
            for (u32 i = 0; i < recent_shown(); i++) {
                log_text(" ");
                log_number(recent_items[i]);
            }
            log_text("\n");
            result = 0;
        } else if (string_equal(mode, "controls-read") ||
                   string_equal(mode, "controls-set") ||
                   string_equal(mode, "controls-clear") ||
                   string_equal(mode, "controls-balanced")) {
            ordinary_controls(mode);
            result = 0;
        } else if (string_equal(mode, "menu-dim")) {
            tracing = 1;
            result = store_setting(menu_setting[SETTING_MENU_DIM].temp,
                                   menu_setting[SETTING_MENU_DIM].path, "D11");
        } else if (string_equal(mode, "power-mode")) {
            tracing = 1;
            result = store_setting(menu_setting[SETTING_POWER_MODE].temp,
                                   menu_setting[SETTING_POWER_MODE].path, "saver");
        }
        /* Balanced's ordinary unlink is checked by controls-clear above;
         * it is still not part of the seeded strict cut publishers. */
    }
    tracing = 0;
    if (result == 0) {
        static const char ok[] = "STATE_OK\n";
        raw_call(64, 1, (long)ok, sizeof(ok)-1, 0, 0, 0);
    }
    sys_exit(result != 0);
}

__attribute__((naked, noreturn, visibility("default"))) void _start(void) {
    __asm__ volatile("mov x0, sp\nb start_c");
}
