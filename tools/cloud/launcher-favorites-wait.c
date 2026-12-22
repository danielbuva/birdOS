/* Task 37 guest-only latency fixture. Not a shipped launcher.
 *
 * Use real AArch64 Linux syscalls through the existing launcher test seam,
 * a memory framebuffer and two synthetic input records on a guest FIFO.
 * The sender runs independently and releases the second record at the
 * first file fsync. No production code, card or device is changed.
 */
#define BIRD_HOST_TEST 1
#define PERSIST_UI_STATE 1
#include "../../launcher/bird-launcher.c"

#define EVENT_FIFO "/run/bird/favorites-input"
#define SYNC_FIFO "/run/bird/favorites-fsync"
_Alignas(8) static u8 fixture_fb[RG34XX_FB_BYTES];
static u8 fixture_before[RG34XX_FB_BYTES];

static int measure_save, sync_signal = -1, signaled, framebuffer_changed;
static long temp_fd = -1, file_sync_status, directory_sync_status, rename_status;
static unsigned file_sync_count, directory_sync_count, rename_count;
static u64 create_begin, frame_check_end, file_sync_begin, file_sync_end,
           rename_begin, rename_end, directory_sync_begin, directory_sync_end,
           signal_sent, create_ns, write_ns, close_ns;

/* Same raw AArch64 ABI as the task-50 launcher state cut helper. Timing
 * hooks only observe; don't substitute a successful filesystem result.
 */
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

static u64 stamp(void) {
    struct timespec ts;
    if (raw_call(113, CLOCK_BOOTTIME, (long)&ts, 0, 0, 0, 0) < 0)
        raw_call(93, 90, 0, 0, 0, 0, 0);
    return (u64)ts.sec * 1000000000UL + (u64)ts.nsec;
}

static void emit(const char *s) {
    raw_call(64, 2, (long)s, (long)string_length(s), 0, 0, 0);
}

static void metric(const char *name, u64 value) {
    char buf[24];
    unsigned n = sizeof(buf);
    emit(" ");
    emit(name);
    emit("=");
    do {
        buf[--n] = (char)('0' + value % 10U);
        value /= 10U;
    } while (value);
    raw_call(64, 2, (long)(buf + n), sizeof(buf) - n, 0, 0, 0);
}

__attribute__((noreturn)) static void fail(const char *where) {
    emit("FAVORITES_GUEST_FAIL ");
    emit(where);
    emit("\n");
    if (sync_signal >= 0)
        raw_call(57, sync_signal, 0, 0, 0, 0, 0);
    sys_exit(1);
}

long bird_test_syscall6(long number, long a0, long a1, long a2,
                        long a3, long a4, long a5) {
    long result;
    u64 before, after;
    if (!measure_save)
        return raw_call(number, a0, a1, a2, a3, a4, a5);
    if (number == 56 && a0 == config_dir_fd && (a2 & O_CREAT) &&
        string_equal((const char *)a1, "favorites.tmp")) {
        /* draw_favorite_change has returned; this is an upper bound on
         * first feedback, not a panel or vblank timestamp. Account for
         * the framebuffer check separately from filesystem timings. */
        create_begin = stamp();
        for (u64 i = 0; i < sizeof(fixture_fb); ++i)
            if (fixture_fb[i] != fixture_before[i]) {
                framebuffer_changed = 1;
                break;
            }
        frame_check_end = stamp();
        result = raw_call(number, a0, a1, a2, a3, a4, a5);
        create_ns = stamp() - frame_check_end;
        temp_fd = result;
        return result;
    }
    if (number == 82 && a0 == temp_fd && temp_fd >= 0) {
        if (!signaled) {
            static const char go = 's';
            signal_sent = stamp();
            if (raw_call(64, sync_signal, (long)&go, 1, 0, 0, 0) != 1)
                fail("could not notify the independent event sender");
            signaled = 1;
        }
        file_sync_begin = stamp();
        result = raw_call(number, a0, a1, a2, a3, a4, a5);
        file_sync_end = stamp();
        file_sync_status = result;
        file_sync_count++;
        return result;
    }
    if (number == 38 && a0 == config_dir_fd && a2 == config_dir_fd &&
        string_equal((const char *)a1, "favorites.tmp") &&
        string_equal((const char *)a3, "favorites.txt")) {
        rename_begin = stamp();
        result = raw_call(number, a0, a1, a2, a3, a4, a5);
        rename_end = stamp();
        rename_status = result;
        rename_count++;
        return result;
    }
    if (number == 82 && a0 == config_dir_fd) {
        directory_sync_begin = stamp();
        result = raw_call(number, a0, a1, a2, a3, a4, a5);
        directory_sync_end = stamp();
        directory_sync_status = result;
        directory_sync_count++;
        return result;
    }
    if ((number == 64 || number == 57) && a0 == temp_fd && temp_fd >= 0) {
        before = stamp();
        result = raw_call(number, a0, a1, a2, a3, a4, a5);
        after = stamp();
        if (number == 64) write_ns += after - before;
        else {
            close_ns += after - before;
            temp_fd = -1;
        }
        return result;
    }
    return raw_call(number, a0, a1, a2, a3, a4, a5);
}

static void send_key(int fd, u16 code) {
    u64 sent = stamp();
    struct input_event ev = {
        .sec = (s64)(sent / 1000000000UL),
        .usec = (s64)((sent % 1000000000UL) / 1000U),
        .type = EV_KEY, .code = code, .value = 1,
    };
    if (sys_write(fd, (const char *)&ev, sizeof(ev)) != sizeof(ev))
        fail("synthetic event write");
}

static void sender(void) {
    long events = sys_open(EVENT_FIFO, O_WRONLY);
    long control = sys_open(SYNC_FIFO, O_RDONLY);
    char go;
    if (events < 0 || control < 0) fail("sender FIFO open");
    send_key((int)events, BTN_NORTH);
    if (sys_read((int)control, &go, 1) != 1 || go != 's')
        fail("favorite never reached file sync");
    send_key((int)events, BTN_DPAD_DOWN);
    sys_close((int)control);
    sys_close((int)events);
}

static struct input_event receive_key(u16 code) {
    struct input_event event;
    struct timespec timeout = { .sec = 5, .nsec = 0 };
    struct pollfd p = { .fd = input_fd, .events = POLLIN, .revents = 0 };
    if (sys_ppoll(&p, 1, &timeout) != 1 || !(p.revents & POLLIN))
        fail("synthetic event not ready");
    if (sys_read(input_fd, &event, sizeof(event)) != sizeof(event) ||
        event.type != EV_KEY || event.value != 1 || event.code != code)
        fail("synthetic event read");
    return event;
}

static u64 event_stamp(const struct input_event *event) {
    return (u64)event->sec * 1000000000UL + (u64)event->usec * 1000UL;
}

static void prepare_menu(void) {
    /* Mirror the existing launcher-runtime-host fixed-page fixture. The
     * framebuffer is memory, no display hardware. The runtime catalogue
     * and state files live on the mounted guest FAT volume. */
    fb_var.xres = fb_var.xres_virtual = RG34XX_FB_WIDTH;
    fb_var.yres = fb_var.yres_virtual = RG34XX_FB_HEIGHT;
    fb_var.bits_per_pixel = 32;
    fb_var.red.offset = 16; fb_var.red.length = 8;
    fb_var.green.offset = 8; fb_var.green.length = 8;
    fb_var.blue.offset = 0; fb_var.blue.length = 8;
    fb_fix.type = FB_TYPE_PACKED_PIXELS;
    fb_fix.visual = FB_VISUAL_TRUECOLOR;
    fb_fix.xpanstep = fb_fix.ypanstep = 1;
    fb_fix.line_length = RG34XX_FB_STRIDE;
    fb_fix.smem_len = RG34XX_FB_BYTES;
    fb = fixture_fb;
    configure_framebuffer_path();
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888)
        fail("framebuffer fixture geometry");
    runtime_dir_fd = (int)sys_open("/run/bird", O_RDONLY);
    acquire_storage_anchors_once();
    if (runtime_dir_fd < 0 || storage_dir_fd < 0 || config_dir_fd < 0)
        fail("missing guest mounted storage/anchors");
    storage_ready = 1;
    if (catalog_load_runtime_once() != CATALOG_LOAD_ADOPTED)
        fail("synthetic runtime catalogue not loaded");
    load_favorites();
    if (!favorites_loaded) fail("favorites not loaded");
    for (active_system = 0; active_system < catalog.system_count; ++active_system)
        if (catalog_system_entry_count(active_system) >= 2) break;
    if (active_system >= catalog.system_count) fail("need at least two catalogue rows");
    /* The launcher now unconditionally decodes the fixed H700 pad map. */
    view = VIEW_GAMES;
    selection = 0;
    selected_status = "ROM STORAGE READY";
    draw_screen();
    for (u64 i = 0; i < sizeof(fixture_fb); ++i)
        fixture_before[i] = fixture_fb[i];
}

static void measure(void) {
    struct navigation_batch batch;
    struct input_event favorite, next;
    u64 first_read, returned, next_read, next_draw, next_sent;
    u32 favorite_index;
    int initial;
    prepare_menu();
    favorite_index = current_catalog_index();
    initial = is_favorite(favorite_index);
    input_fd = (int)sys_open(EVENT_FIFO, O_RDONLY);
    sync_signal = (int)sys_open(SYNC_FIFO, O_WRONLY);
    if (input_fd < 0 || sync_signal < 0) fail("measure FIFO open");

    reset_navigation_batch(&batch);
    favorite = receive_key(BTN_NORTH);
    first_read = stamp();
    measure_save = 1;
    note_menu_input(&favorite);
    if (handle_batched_input_event(&batch, &favorite) != ACTION_NONE)
        fail("unexpected favorite action");
    returned = stamp();
    measure_save = 0;
    if (!signaled || file_sync_count != 1 || rename_count != 1 ||
        directory_sync_count != 1 || !framebuffer_changed ||
        file_sync_status || rename_status || directory_sync_status ||
        is_favorite(favorite_index) == initial)
        fail("favorite save did not finish with confirmed successful stages");

    next = receive_key(BTN_DPAD_DOWN);
    next_read = stamp();
    note_menu_input(&next);
    if (handle_batched_input_event(&batch, &next) != ACTION_NONE)
        fail("unexpected second event action");
    /* Exactly one movement record remains in this fixture. The production
     * drain commits this batch on EAGAIN (launcher input loop). */
    finish_navigation_batch(&batch);
    next_draw = stamp();
    next_sent = event_stamp(&next);
    if (selection != 1 || next_sent + 999U < signal_sent || next_read < next_sent ||
        first_read < event_stamp(&favorite) || create_begin < first_read ||
        directory_sync_end > returned)
        fail("next selection or timestamp ordering");

    /* Print only after the timed interval, on stderr. Run the measure
     * process with stdout redirected to /dev/null, not UART/card logs. */
    emit("FAVORITES_GUEST_SAMPLE");
    metric("entries", catalog.entry_count);
    metric("favorites", favorite_count);
    metric("unresolved", (u64)favorites_unresolved);
    metric("first_send_to_read_ns", first_read - event_stamp(&favorite));
    metric("feedback_before_create_ns", create_begin - first_read);
    metric("framebuffer_probe_ns", frame_check_end - create_begin);
    metric("temp_create_ns", create_ns);
    metric("temp_writes_ns", write_ns);
    metric("file_sync_ns", file_sync_end - file_sync_begin);
    metric("file_close_ns", close_ns);
    metric("rename_ns", rename_end - rename_begin);
    metric("dir_sync_ns", directory_sync_end - directory_sync_begin);
    metric("create_to_dir_sync_ns", directory_sync_end - create_begin);
    metric("favorite_handle_ns", returned - first_read);
    /* The synthetic input timestamp is rounded down to a microsecond;
     * count only overlap beyond that quantization uncertainty. */
    metric("next_queued_before_return", next_sent + 999U < returned);
    metric("next_queued_during_file_sync", next_sent >= file_sync_begin &&
           next_sent + 999U < file_sync_end);
    metric("next_send_to_read_ns", next_read - next_sent);
    metric("next_send_to_batch_return_ns", next_draw - next_sent);
    emit("\n");
    sys_close(input_fd);
    sys_close(sync_signal);
    close_storage_anchors();
}

static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack) {
    if (stack[0] != 2) fail("usage: favorites-wait send|measure");
    const char *arg = (const char *)stack[2];
    if (string_equal(arg, "send")) sender();
    else if (string_equal(arg, "measure")) measure();
    else fail("usage: favorites-wait send|measure");
    sys_exit(0);
}

__attribute__((naked, noreturn, visibility("default"))) void _start(void) {
    __asm__ volatile("mov x0, sp\nb start_c");
}
