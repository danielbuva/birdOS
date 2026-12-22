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
                log_number(recent_games[i]);
            }
            log_text("\n");
            result = 0;
        } else if (string_equal(mode, "menu-dim")) {
            tracing = 1;
            result = store_setting(MENU_DIM_TEMP, MENU_DIM_SETTING, "D11");
        } else if (string_equal(mode, "power-mode")) {
            tracing = 1;
            result = store_setting(POWER_MODE_TEMP, POWER_MODE_PATH, "saver");
        }
        /* Balanced's unlink is not this shared publisher. Cover that
         * separately in the actual menu action test. */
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
