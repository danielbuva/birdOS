/* Host fault-injection harness. It includes the production launcher so every
 * assertion below executes the exact favorites and poll decision code shipped
 * in the freestanding AArch64 binary. */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define BIRD_HOST_TEST 1
#define PERSIST_UI_STATE 1
#define BIRD_TILE_WORD 1 /* in no build yet, but it stays tested */
#define STORAGE_ANCHOR_MARKER "/run/bird/bird-storage-anchor-ready"
#define STORAGE_READY_SIGNAL "/run/bird/bird-storage-ready"
#define HANDOFF_ACTION_PATH "/run/bird/bird-launch-action"
#include "../../../launcher/bird-launcher.c"

#define FAKE_FD 41
#define EIO_LINUX 5
#define EBADF_LINUX 9

static unsigned fake_drop_calls;
static unsigned fake_populate_calls;
static long fake_populate_result;
static int fake_drop_invalid;
static long fake_now_ms;
static long fake_now_sub_ms_ns;
static long fake_open_result;
#define FAKE_OPEN_SCRIPT_MAX 64U
static long fake_open_script[FAKE_OPEN_SCRIPT_MAX];
static unsigned fake_open_script_count;
static unsigned fake_open_script_index;
#define FAKE_OPEN_PATH_BYTES 128U
static char fake_open_path[FAKE_OPEN_SCRIPT_MAX][FAKE_OPEN_PATH_BYTES];
static unsigned fake_open_path_count;
static unsigned fake_open_calls;
static unsigned fake_create_calls;
static unsigned fake_rename_calls;
static unsigned fake_checkpoint_calls;
static long fake_checkpoint_result;
static long fake_rename_result;
static char fake_rename_old_path[FAKE_OPEN_PATH_BYTES];
static char fake_rename_new_path[FAKE_OPEN_PATH_BYTES];
static unsigned fake_unlink_calls;
static char fake_unlink_path[FAKE_OPEN_PATH_BYTES];
static int fake_unlinked_launch_request;
static unsigned fake_close_calls;
static long fake_inotify_init_result;
static long fake_inotify_add_result;
static unsigned fake_inotify_init_calls;
static unsigned fake_inotify_add_calls;
static long fake_ppoll_result;
static short fake_ppoll_revents;
static unsigned fake_ppoll_calls;
#define FAKE_PPOLL_SCRIPT_MAX 16U
static long fake_ppoll_result_script[FAKE_PPOLL_SCRIPT_MAX];
static short fake_ppoll_revents_script[FAKE_PPOLL_SCRIPT_MAX];
static unsigned fake_ppoll_script_count;
static unsigned fake_ppoll_script_index;
#define FAKE_SYSCALL_TRACE_MAX 128U
static long fake_syscall_trace[FAKE_SYSCALL_TRACE_MAX];
static unsigned fake_syscall_trace_count;
static long fake_ioctl_result;
static u64 fake_held_keys[12];
static unsigned fake_ioctl_calls;
static long fake_write_result;
static unsigned fake_file_writes;
static int fake_close_error, fake_directory_error;
static int watch_favorite_create, favorite_visible_at_create;
static char fake_stdout_capture[256];
static unsigned fake_stdout_bytes;
static unsigned fake_stdout_calls;
#define FAKE_WRITE_CAPTURE_BYTES 16384U
static char fake_write_capture[FAKE_WRITE_CAPTURE_BYTES];
static u64 fake_write_capture_bytes;
static int fake_capture_file_writes;
static const char *fake_payload;
static u64 fake_payload_bytes;
static u64 fake_payload_offset;
static long fake_terminal_read;
#define FAKE_READ_SCRIPT_MAX 64U
struct fake_read_step {
    long result;
    const char *payload;
};
static struct fake_read_step fake_read_script[FAKE_READ_SCRIPT_MAX];
static unsigned fake_read_script_count;
static unsigned fake_read_script_index;
static int fake_read_fd[FAKE_READ_SCRIPT_MAX * 2U];
static unsigned fake_read_fd_count;
static unsigned fake_sleep_calls;
static unsigned fake_clock_calls;
static s64 fake_last_sleep_ns;
#define TEST_FB_WIDTH RG34XX_FB_WIDTH
#define TEST_FB_HEIGHT RG34XX_FB_HEIGHT
#define TEST_FB_BYTES_PER_PIXEL RG34XX_FB_BYTES_PER_PIXEL
_Alignas(8) static u8 fake_framebuffer[TEST_FB_WIDTH * TEST_FB_HEIGHT *
                                       TEST_FB_BYTES_PER_PIXEL * 2U];
_Alignas(8) static u8 fake_framebuffer_reference[
    TEST_FB_WIDTH * TEST_FB_HEIGHT * TEST_FB_BYTES_PER_PIXEL * 2U];
#ifdef BIRD_TEST_STATIC_BASE_XRGB
_Alignas(RETURN_PAGE) static u8 fake_static_base[STATIC_BASE_BYTES];
#endif
#ifdef BIRD_PROFILE
#define PROFILE_LOG_BYTES 16384U
static char fake_profile_log[PROFILE_LOG_BYTES];
static u64 fake_profile_log_bytes;
static int fake_capture_diagnostics;
#endif

static int check(int condition, const char *message) {
    if (condition) return 1;
    fprintf(stderr, "launcher runtime test failure: %s\n", message);
    return 0;
}

/* The selected row's whole text. What the launcher itself scrolls is a value alone. */
static const char *row_text(void) { return item_name(item_on_row(selection)); }

/* The clock's battery-backed word that holds the home tiles. */
#define FAKE_WORD_FD 77
static u32 fake_tile_word;
static int fake_tile_word_there;
static unsigned fake_tile_word_reads, fake_tile_word_writes;

enum { TEST_ART_A = 80, TEST_ART_B, TEST_PIX };
static struct test_art_file {
    const void *data;
    u64 size, bytes;
} test_art[3];

/* What goes out on a socket: bird-init's commands and a page's presses. */
#define FAKE_SOCKET 97
static int fake_sockets, fake_said_count;
static char fake_said[8][64], fake_said_to[8][40];

long bird_test_syscall6(long number, long a0, long a1, long a2, long a3,
                        long a4, long a5) {
    (void)a0;
    (void)a3;
#ifdef BIRD_DPAD_FIXTURE
    long result = mode_io(number, a0, a1, a2, a3);
    if (result != -9999) return result;
#endif
    if (fake_sockets && (number == 198 || number == 50)) return number == 198 ? FAKE_SOCKET : 0;
    if (fake_sockets && number == 57 && a0 == FAKE_SOCKET) return 0;
    if (fake_sockets && number == 206) {
        const char *to = (const char *)a4;   /* a name of its own, after a zero */
        int named = to && !to[2] ? (int)a5 - 3 : 0;
        snprintf(fake_said_to[fake_said_count % 8], sizeof(fake_said_to[0]), "%.*s", named, named ? to + 3 : "");
        snprintf(fake_said[fake_said_count++ % 8], sizeof(fake_said[0]), "%.*s", (int)a2, (const char *)a1);
        return a2;
    }
    if (number == 56 && !strcmp((const char *)a1, TILE_WORD_PATH))
        return fake_tile_word_there ? FAKE_WORD_FD : -EIO_LINUX;
    if (number == 67 && a0 >= TEST_ART_A && a0 <= TEST_PIX) {
        struct test_art_file *f = &test_art[a0 - TEST_ART_A];
        if ((u64)a3 >= f->size) return 0;
        u64 bytes = f->size - (u64)a3;
        if (bytes > (u64)a2) bytes = (u64)a2;
        memcpy((void *)a1, (const u8 *)f->data + a3, bytes);
        f->bytes += bytes;
        return (long)bytes;
    }
    if ((number == 67 || number == 68) && a0 == FAKE_WORD_FD) {
        if (a2 != 4 || a3) return -EIO_LINUX;
        if (number == 67) memcpy((void *)a1, &fake_tile_word, 4U);
        else memcpy(&fake_tile_word, (const void *)a1, 4U);
        if (number == 67) fake_tile_word_reads++;
        else fake_tile_word_writes++;
        return 4;
    }
    if (fake_syscall_trace_count < FAKE_SYSCALL_TRACE_MAX)
        fake_syscall_trace[fake_syscall_trace_count++] = number;
    if (number == 233 && a2 == MADV_POPULATE_READ) {
        if ((u64)a0 & 4095U) return -EIO_LINUX;
        fake_populate_calls++;
        return fake_populate_result;
    }
    if (number == 233) {
        int safe = (a0 == (long)return_strip && a1 == sizeof(return_strip)) ||
                   /* the copy behind the screensaver and the quick panel */
                   (a0 == (long)saver_hold && a1 == sizeof(saver_hold)) ||
                   (a0 == (long)quick_ready && a1 == sizeof(quick_ready)) ||
                   (a0 == (long)art_tables && a1 == sizeof(art_tables)) ||
                   ((a0 == (long)catalog_runtime_storage[0] ||
                     a0 == (long)catalog_runtime_storage[1]) &&
                    a0 != (long)catalog_runtime_storage[catalog_runtime_slot] &&
                    a1 == sizeof(catalog_runtime_storage[0]));
        if (!safe || ((u64)a0 & (RETURN_PAGE - 1U)) || a1 <= 0 ||
            a2 != MADV_DONTNEED) fake_drop_invalid = 1;
        fake_drop_calls++;
        return -EIO_LINUX; /* Advice is optional. */
    }
    if (number == 26) {
        fake_inotify_init_calls++;
        return fake_inotify_init_result;
    }
    if (number == 27) {
        fake_inotify_add_calls++;
        return fake_inotify_add_result;
    }
    /* The top bar's own looks at the card and at Bluetooth: none of them there,
     * and none counted among the opens that a test scripts. */
    if (number == 56 && (strstr((const char *)a1, "bar-") || strstr((const char *)a1, "bluetooth") || strstr((const char *)a1, "operstate") || strstr((const char *)a1, "/run/bird/jobs")))
        return -2;
    if (number == 56) {
        long result = fake_open_result;
        if (fake_open_path_count < FAKE_OPEN_SCRIPT_MAX) {
            snprintf(fake_open_path[fake_open_path_count],
                     FAKE_OPEN_PATH_BYTES, "%s", (const char *)a1);
            fake_open_path_count++;
        }
        if ((int)a2 & O_CREAT) {
            if (watch_favorite_create && !fake_create_calls)
                favorite_visible_at_create = memcmp(fake_framebuffer,
                    fake_framebuffer_reference, RG34XX_FB_BYTES) != 0;
            fake_create_calls++;
        }
        fake_open_calls++;
        if (fake_open_script_index < fake_open_script_count)
            result = fake_open_script[fake_open_script_index++];
        return result;
    }
    if (number == 57) {
        fake_close_calls++;
        return fake_close_error && a0 == FAKE_FD ? -EIO_LINUX : 0;
    }
    if (number == 73) {
        long result = fake_ppoll_result;
        short revents = fake_ppoll_revents;

        fake_ppoll_calls++;
        if (fake_ppoll_script_index < fake_ppoll_script_count) {
            result = fake_ppoll_result_script[fake_ppoll_script_index];
            revents = fake_ppoll_revents_script[fake_ppoll_script_index];
            fake_ppoll_script_index++;
        }
        if (result > 0 && a0 && a1)
            ((struct pollfd *)a0)[0].revents = revents;
        return result;
    }
    if (number == 29) {
        fake_ioctl_calls++;
        if ((u64)a1 == EVIOCGKEY_HELD) {
            memcpy((void *)a2, fake_held_keys, sizeof(fake_held_keys));
            return 0;
        }
        return fake_ioctl_result;
    }
    if (number == 82)
        return fake_directory_error && a0 == config_dir_fd ? -EIO_LINUX : 0;
    if (number == 35) {
        fake_unlink_calls++;
        snprintf(fake_unlink_path, FAKE_OPEN_PATH_BYTES, "%s",
                 (const char *)a1);
        if (strcmp((const char *)a1, "bird-launch-request") == 0 ||
            strcmp((const char *)a1, LAUNCH_REQUEST) == 0)
            fake_unlinked_launch_request = 1;
        return 0;
    }
    if (number == 38) {
        fake_rename_calls++;
        snprintf(fake_rename_old_path, FAKE_OPEN_PATH_BYTES, "%s",
                 (const char *)a1);
        snprintf(fake_rename_new_path, FAKE_OPEN_PATH_BYTES, "%s",
                 (const char *)a3);
        return fake_rename_result;
    }
    if (number == 63) {
        u64 available;
        u64 bytes;
        if (fake_read_fd_count < sizeof(fake_read_fd) / sizeof(fake_read_fd[0]))
            fake_read_fd[fake_read_fd_count++] = (int)a0;
        if (fake_read_script_index < fake_read_script_count) {
            struct fake_read_step *step =
                &fake_read_script[fake_read_script_index++];
            if (step->result <= 0) return step->result;
            bytes = (u64)step->result < (u64)a2
                        ? (u64)step->result : (u64)a2;
            if (step->payload)
                memcpy((void *)a1, step->payload, (size_t)bytes);
            else
                memset((void *)a1, 0, (size_t)bytes);
            return (long)bytes;
        }
        if (fake_payload_offset >= fake_payload_bytes)
            return fake_terminal_read;
        available = fake_payload_bytes - fake_payload_offset;
        bytes = available < (u64)a2 ? available : (u64)a2;
        memcpy((void *)a1, fake_payload + fake_payload_offset, (size_t)bytes);
        fake_payload_offset += bytes;
        return (long)bytes;
    }
    /* pwrite: only the menu checkpoint, always the whole record at zero. */
    if (number == 68 && a3 != 0) return -EBADF_LINUX;
    if (number == 68) {
        fake_checkpoint_calls++;
        if (fake_checkpoint_result) return fake_checkpoint_result;
    }
    if (number == 64 || number == 68) {
        if (a0 == FAKE_FD) fake_file_writes++;
        if (a0 == 1) {
            unsigned available = sizeof(fake_stdout_capture) - 1U -
                                 fake_stdout_bytes;
            unsigned bytes = (u64)a2 < available ? (unsigned)a2 : available;
            memcpy(fake_stdout_capture + fake_stdout_bytes, (const void *)a1,
                   bytes);
            fake_stdout_bytes += bytes;
            fake_stdout_capture[fake_stdout_bytes] = 0;
            fake_stdout_calls++;
        }
#ifdef BIRD_PROFILE
        if ((bird_profile.emitting || fake_capture_diagnostics) &&
            fake_profile_log_bytes < PROFILE_LOG_BYTES) {
            u64 available = PROFILE_LOG_BYTES - fake_profile_log_bytes;
            u64 bytes = (u64)a2 < available ? (u64)a2 : available;
            memcpy(fake_profile_log + fake_profile_log_bytes, (const void *)a1,
                   (size_t)bytes);
            fake_profile_log_bytes += bytes;
        }
#endif
        if (fake_write_result) return fake_write_result;
        if (fake_capture_file_writes && a0 == FAKE_FD &&
            fake_write_capture_bytes < FAKE_WRITE_CAPTURE_BYTES) {
            u64 available = FAKE_WRITE_CAPTURE_BYTES -
                            fake_write_capture_bytes;
            u64 bytes = (u64)a2 < available ? (u64)a2 : available;
            memcpy(fake_write_capture + fake_write_capture_bytes,
                   (const void *)a1, (size_t)bytes);
            fake_write_capture_bytes += bytes;
        }
        return a2; /* discard production diagnostics */
    }
    if (number == 101) {
        const struct timespec *request = (const struct timespec *)a0;
        fake_sleep_calls++;
        fake_last_sleep_ns = request->sec * 1000000000L + request->nsec;
        return 0;
    }
    if (number == 113) {
        struct timespec *value = (struct timespec *)a1;
        fake_clock_calls++;
        value->sec = fake_now_ms / 1000;
        value->nsec = (fake_now_ms % 1000) * 1000000L +
                      fake_now_sub_ms_ns;
        return 0;
    }
    return -EBADF_LINUX;
}

static void reset_fake_file(long open_result, const char *payload,
                            long terminal_read) {
    fake_open_result = open_result;
    fake_open_script_count = 0;
    fake_open_script_index = 0;
    fake_open_path_count = 0;
    fake_open_calls = 0;
    fake_create_calls = 0;
    fake_rename_calls = 0;
    fake_checkpoint_calls = 0;
    fake_checkpoint_result = 0;
    fake_rename_result = 0;
    fake_rename_old_path[0] = 0;
    fake_rename_new_path[0] = 0;
    fake_unlink_calls = 0;
    fake_unlink_path[0] = 0;
    fake_unlinked_launch_request = 0;
    fake_ioctl_result = -EBADF_LINUX;
    fake_ioctl_calls = 0;
    fake_write_result = 0;
    fake_file_writes = 0;
    fake_close_error = fake_directory_error = 0;
    watch_favorite_create = favorite_visible_at_create = 0;
    fake_stdout_bytes = 0;
    fake_stdout_calls = 0;
    fake_stdout_capture[0] = 0;
    log_line_used = 0U;
    ui_resume_fd = -1;
    fake_payload = payload ? payload : "";
    fake_payload_bytes = payload ? (u64)strlen(payload) : 0;
    fake_payload_offset = 0;
    fake_terminal_read = terminal_read;
    fake_read_script_count = 0U;
    fake_read_script_index = 0U;
    fake_read_fd_count = 0U;
    fake_clock_calls = 0;
    fake_inotify_init_result = -EBADF_LINUX;
    fake_inotify_add_result = -EBADF_LINUX;
    fake_inotify_init_calls = 0;
    fake_inotify_add_calls = 0;
    fake_ppoll_result = -EBADF_LINUX;
    fake_ppoll_revents = 0;
    fake_ppoll_calls = 0;
    fake_ppoll_script_count = 0U;
    fake_ppoll_script_index = 0U;
    fake_syscall_trace_count = 0;
    fake_write_capture_bytes = 0U;
    fake_capture_file_writes = 0;
}

static void begin_fake_file_write_capture(void) {
    fake_write_capture_bytes = 0U;
    fake_capture_file_writes = 1;
}

static void end_fake_file_write_capture(void) {
    fake_capture_file_writes = 0;
}

static void set_fake_read_script(const struct fake_read_step *steps,
                                 unsigned count) {
    unsigned index;
    if (count > FAKE_READ_SCRIPT_MAX) count = FAKE_READ_SCRIPT_MAX;
    for (index = 0; index < count; index++)
        fake_read_script[index] = steps[index];
    fake_read_script_count = count;
    fake_read_script_index = 0U;
}

static void set_fake_ppoll_script(const long *results, const short *revents,
                                  unsigned count) {
    unsigned index;

    if (count > FAKE_PPOLL_SCRIPT_MAX) count = FAKE_PPOLL_SCRIPT_MAX;
    for (index = 0; index < count; index++) {
        fake_ppoll_result_script[index] = results[index];
        fake_ppoll_revents_script[index] = revents[index];
    }
    fake_ppoll_script_count = count;
    fake_ppoll_script_index = 0U;
}

static unsigned fake_read_count_for_fd(int fd) {
    unsigned count = 0U;
    unsigned index;
    for (index = 0; index < fake_read_fd_count; index++)
        if (fake_read_fd[index] == fd) count++;
    return count;
}

static int fake_opened_path(const char *path) {
    unsigned index;
    for (index = 0U; index < fake_open_path_count; index++)
        if (strcmp(fake_open_path[index], path) == 0) return 1;
    return 0;
}

static void set_fake_open_script(const long *results, unsigned count) {
    unsigned index;
    if (count > FAKE_OPEN_SCRIPT_MAX) count = FAKE_OPEN_SCRIPT_MAX;
    for (index = 0; index < count; index++)
        fake_open_script[index] = results[index];
    fake_open_script_count = count;
    fake_open_script_index = 0;
}

static void reset_favorites(void) {
    clear_favorites();
    favorites_loaded = 0;
    favorites_retry_count = 0;
    favorites_retry_ms = FAVORITES_RETRY_INITIAL_MS;
    next_favorites_retry = 0;
    storage_ready = 1;
}

static void setup_test_framebuffer(u32 pages, u8 *memory) {
    memset(&fb_var, 0, sizeof(fb_var));
    memset(&fb_fix, 0, sizeof(fb_fix));
    fb_var.xres = TEST_FB_WIDTH;
    fb_var.yres = TEST_FB_HEIGHT;
    fb_var.xres_virtual = TEST_FB_WIDTH;
    fb_var.yres_virtual = TEST_FB_HEIGHT * pages;
    fb_var.bits_per_pixel = 32U;
    fb_var.red.offset = 16U;
    fb_var.red.length = 8U;
    fb_var.green.offset = 8U;
    fb_var.green.length = 8U;
    fb_var.blue.length = 8U;
    fb_var.transp.offset = 0U;
    fb_var.transp.length = 0U;
    fb_fix.type = FB_TYPE_PACKED_PIXELS;
    fb_fix.visual = FB_VISUAL_TRUECOLOR;
    fb_fix.xpanstep = 1U;
    fb_fix.ypanstep = 1U;
    fb_fix.line_length = TEST_FB_WIDTH * TEST_FB_BYTES_PER_PIXEL;
    fb_fix.smem_len = fb_fix.line_length * TEST_FB_HEIGHT * pages;
    fb = memory;
    configure_framebuffer_path();
}

static u64 host_catalog_string_hash(const char *value) {
    u64 hash = 1469598103934665603UL;
    while (*value) {
        hash ^= (u8)*value++;
        hash *= 1099511628211UL;
    }
    return hash;
}

static int run_phase7_catalog_and_favorites_tests(void) {
    char favorites_file[1024];
    char expected_file[8192];
    char expected_request[8192];
    static const char utf8_e_acute[] = {(char)0xc3, (char)0xa9, 0};
    static const char utf8_e_grave[] = {(char)0xc3, (char)0xa8, 0};
    struct frame_resume_state snapshot;
    u32 index;
    u32 system_index;
    u32 media_index;
    u64 compact_record_bytes;
    const char *retained_name;
    const char *retained_path;
    u64 retained_name_hash;
    u64 retained_path_hash;
    int ok = 1;

    compact_record_bytes =
        sizeof(catalog_system_name_offsets) +
        sizeof(catalog_system_core_offsets) + sizeof(catalog_system_firsts) +
        sizeof(catalog_system_counts) + sizeof(catalog_system_launch_kinds) +
        sizeof(catalog_entry_name_offsets) + sizeof(catalog_entry_path_offsets) +
        sizeof(catalog_entry_systems) +
        sizeof(catalog_media_category_name_offsets) +
        sizeof(catalog_media_category_core_offsets) +
        sizeof(catalog_media_category_firsts) +
        sizeof(catalog_media_category_counts) +
        sizeof(catalog_media_category_sections) +
        sizeof(catalog_media_category_launch_kinds) +
        sizeof(catalog_media_entry_name_offsets) +
        sizeof(catalog_media_entry_path_offsets) +
        sizeof(catalog_media_entry_categories);
    ok &= check(sizeof(catalog_string_pool) == CATALOG_STRING_POOL_BYTES &&
                    catalog_string_pool[CATALOG_STRING_POOL_BYTES - 1U] == 0 &&
                    compact_record_bytes == CATALOG_RECORD_BYTES &&
                    sizeof(catalog_entry_path_order_xor) ==
                        CATALOG_PATH_ORDER_BYTES &&
                    CATALOG_METADATA_BYTES ==
                        CATALOG_RECORD_BYTES + CATALOG_PATH_ORDER_BYTES &&
                    CATALOG_STATIC_BYTES ==
                        CATALOG_STRING_POOL_BYTES + CATALOG_METADATA_BYTES,
                "compact catalog byte accounting does not match its arrays");
    ok &= check(CATALOG_STRING_POOL_BYTES <= 460000U &&
                    CATALOG_RECORD_BYTES <= 56U * 1024U &&
                    CATALOG_PATH_ORDER_BYTES <= 16U * 1024U,
                "compact catalog exceeded its explicit static-data budget");

    retained_name = catalog_entry_name(0U);
    retained_path = catalog_entry_path(CATALOG_ENTRY_COUNT - 1U);
    retained_name_hash = host_catalog_string_hash(retained_name);
    retained_path_hash = host_catalog_string_hash(retained_path);

    /* The generated representation is private to the accessor block. Verify
     * its stable logical contract before Favorites depends on it. */
    for (system_index = 0U; system_index < CATALOG_SYSTEM_COUNT;
         system_index++) {
        u32 first = catalog_system_first(system_index);
        u32 count = catalog_system_entry_count(system_index);
        ok &= check(catalog_system_name(system_index)[0] &&
                        catalog_system_core(system_index)[0] &&
                        first <= CATALOG_ENTRY_COUNT &&
                        count <= CATALOG_ENTRY_COUNT - first,
                    "catalog system accessor returned an invalid range");
        for (index = first; index < first + count; index++)
            ok &= check(catalog_entry_system(index) == system_index,
                        "catalog entry accessor lost its system identity");
    }
    for (index = 0U; index < CATALOG_ENTRY_COUNT; index++) {
        u32 catalog_index = catalog_entry_path_order_index(index);
        const char *path = catalog_entry_path(catalog_index);
        ok &= check(catalog_index < CATALOG_ENTRY_COUNT &&
                        catalog_entry_name(catalog_index)[0] && path[0] == '/' &&
                        catalog_find_entry_by_path(path, (u32)strlen(path)) ==
                            catalog_index,
                    "catalog path index failed an accessor round trip");
        if (index) {
            u32 previous = catalog_entry_path_order_index(index - 1U);
            ok &= check(strcmp(catalog_entry_path(previous), path) < 0,
                        "catalog path index is not strictly ordered");
        }
    }
    {
        const char *missing = "/storage/roms/not-in-catalog.bird";
        ok &= check(catalog_find_entry_by_path(
                        missing, (u32)strlen(missing)) == CATALOG_ENTRY_COUNT,
                    "catalog path index returned a false match");
    }
    ok &= check(compare_catalog_path("abc", 3U, "abc") == 0 &&
                    compare_catalog_path("abc", 3U, "abcd") < 0 &&
                    compare_catalog_path("abcd", 4U, "abc") > 0 &&
                    compare_catalog_path(utf8_e_grave, 2U,
                                         utf8_e_acute) < 0 &&
                    compare_catalog_path(utf8_e_acute, 2U,
                                         utf8_e_grave) > 0,
                "catalog path comparator lost prefix or unsigned-byte order");

    for (media_index = 0U; media_index < CATALOG_MEDIA_CATEGORY_COUNT;
         media_index++) {
        u32 first = catalog_media_category_first(media_index);
        u32 count = catalog_media_category_entry_count(media_index);
        ok &= check(catalog_media_category_name(media_index)[0] &&
                        catalog_media_category_core(media_index)[0] &&
                        first <= CATALOG_MEDIA_ENTRY_COUNT &&
                        count <= CATALOG_MEDIA_ENTRY_COUNT - first,
                    "media category accessor returned an invalid range");
        for (index = first; index < first + count; index++)
            ok &= check(catalog_media_entry_category(index) == media_index &&
                            catalog_media_entry_name(index)[0] &&
                            catalog_media_entry_path(index)[0] == '/',
                        "media entry accessor lost its category identity");
    }
    ok &= check(host_catalog_string_hash(retained_name) == retained_name_hash &&
                    host_catalog_string_hash(retained_path) ==
                        retained_path_hash &&
                    retained_name == catalog_entry_name(0U) &&
                    retained_path ==
                        catalog_entry_path(CATALOG_ENTRY_COUNT - 1U),
                "catalog accessors did not return stable pooled pointers");

    /* Favorites remain in catalog order regardless of toggle order. Ordinal
     * mapping is O(1), duplicate mutations are idempotent, and a removal
     * shifts only the fixed index suffix while retaining bitmap membership. */
    clear_favorites();
    set_favorite(CATALOG_ENTRY_COUNT - 1U, 1);
    set_favorite(2U, 1);
    set_favorite(100U, 1);
    set_favorite(2U, 1);
    ok &= check(favorite_count == 3U && favorite_catalog_index(0U) == 2U &&
                    favorite_catalog_index(1U) == 100U &&
                    favorite_catalog_index(2U) == CATALOG_ENTRY_COUNT - 1U &&
                    favorite_catalog_index(3U) == CATALOG_ENTRY_COUNT,
                "Favorites index did not preserve catalog ordering");
    set_favorite(100U, 0);
    set_favorite(100U, 0);
    ok &= check(favorite_count == 2U && is_favorite(2U) &&
                    !is_favorite(100U) &&
                    is_favorite(CATALOG_ENTRY_COUNT - 1U) &&
                    favorite_catalog_index(0U) == 2U &&
                    favorite_catalog_index(1U) == CATALOG_ENTRY_COUNT - 1U,
                "Favorites removal left its fixed index inconsistent");

    /* Persistence remains exact-path based and may arrive in any order with
     * duplicates. Publication sorts only the in-memory ordinal index; it does
     * not change membership or the on-disk compatibility contract. */
    {
        const char *first_path = catalog_entry_path(0U);
        const char *middle_path =
            catalog_entry_path(CATALOG_ENTRY_COUNT / 2U);
        const char *last_path = catalog_entry_path(CATALOG_ENTRY_COUNT - 1U);
        int bytes = snprintf(favorites_file, sizeof(favorites_file),
                             "%s\n%s\n%s\n%s\n", last_path, first_path,
                             middle_path, first_path);
        ok &= check(bytes > 0 && (u32)bytes < sizeof(favorites_file),
                    "Favorites path-order fixture exceeded its host buffer");
        reset_favorites();
        reset_fake_file(FAKE_FD, favorites_file, 0);
        load_favorites();
        ok &= check(fake_opened_path(FAVORITES_PATH),
                    "the first person's Favorites are not where they were");
        {
            /* Whoever plays has lists of their own (docs/PLAYERS.md), and
             * a file that says anything but an ID is the first person. */
            static const struct { const char *text; int own; } choices[] = {
                {"2\n", 1}, {"guest\n", 1}, {"1\n", 0}, {"2", 0}, {"", 0},
                {"../2\n", 0}, {"12345678901234567\n", 0}, {"2\n3\n", 0}};
            for (u32 i = 0U; i < sizeof(choices) / sizeof(choices[0]); i++) {
                reset_fake_file(FAKE_FD, choices[i].text, 0);
                read_person();
                ok &= check(!!person_id[0] == choices[i].own &&
                                fake_opened_path(CARD_PERSON_PATH),
                            "who is playing was misread");
            }
            reset_fake_file(FAKE_FD, "2\n", 0);
            read_person();
            ok &= check(!strcmp(person_path(FAVORITES_PATH), PERSON_FOLDERS "2/favorites.txt") &&
                            !strcmp(person_path(RECENT_PATH), PERSON_FOLDERS "2/recent.txt"),
                        "someone else's lists have another place");
            reset_favorites();
            reset_fake_file(FAKE_FD, favorites_file, 0);
            load_favorites();
            ok &= check(fake_opened_path(PERSON_FOLDERS "2/favorites.txt") &&
                            !fake_opened_path(FAVORITES_PATH) && favorite_count == 3U,
                        "someone else got the first person's Favorites");
            person_id[0] = 0;
            reset_favorites();
            reset_fake_file(FAKE_FD, favorites_file, 0);
            load_favorites();
        }
        ok &= check(favorites_loaded && favorite_count == 3U &&
                        favorite_catalog_index(0U) == 0U &&
                        favorite_catalog_index(1U) ==
                            CATALOG_ENTRY_COUNT / 2U &&
                        favorite_catalog_index(2U) ==
                            CATALOG_ENTRY_COUNT - 1U,
                    "Favorites path load did not publish catalog order");

        bytes = snprintf(expected_file, sizeof(expected_file), "%s\n%s\n%s\n",
                         first_path, middle_path, last_path);
        ok &= check(bytes > 0 && (u32)bytes < sizeof(expected_file),
                    "Favorites save fixture exceeded its host buffer");
        reset_fake_file(FAKE_FD, 0, 0);
        begin_fake_file_write_capture();
        ok &= check(save_favorites() == 0,
                    "indexed Favorites failed its exact-byte save");
        end_fake_file_write_capture();
        ok &= check(fake_write_capture_bytes == (u64)bytes &&
                        memcmp(fake_write_capture, expected_file,
                               (size_t)bytes) == 0,
                    "Favorites save changed exact path order or bytes");
        ok &= check(fake_file_writes == 1, "three favorites should use one write");
        reset_fake_file(FAKE_FD, 0, 0);
        fake_close_error = 1;
        ok &= check(save_favorites() < 0 && !fake_rename_calls,
                    "failed close replaced favorites");
    }

    {
        char expected[FAKE_WRITE_CAPTURE_BYTES];
        u32 n = 0, entry = 0;
        clear_favorites();
        while (n < 8192U && entry < CATALOG_ENTRY_COUNT) {
            const char *path = catalog_entry_path(entry);
            size_t length = strlen(path);
            memcpy(expected + n, path, length);
            n += (u32)length;
            expected[n++] = '\n';
            set_favorite(entry++, 1);
        }
        reset_fake_file(FAKE_FD, 0, 0);
        begin_fake_file_write_capture();
        ok &= check(save_favorites() == 0 && fake_file_writes >= 2 &&
                    fake_write_capture_bytes == n && !memcmp(fake_write_capture, expected, n),
                    "multi-page favorite edit lost a line at a batch boundary");
        end_fake_file_write_capture();
    }

    /* Editing visible favorites while a folder is unavailable must not erase
     * its paths, including CRLF input and an unterminated last line. */
    {
        const char *absent = "/storage/roms/GB/Missing [A].gb\n/storage/roms/GBA/Missing [A].gb\n";
        snprintf(favorites_file, sizeof(favorites_file),
                 "/storage/roms/GB/Missing [A].gb\r\n%s\n/storage/roms/GBA/Missing [A].gb",
                 catalog_entry_path(0U));
        reset_favorites();
        reset_fake_file(FAKE_FD, favorites_file, 0);
        load_favorites();
        ok &= check(favorite_count == 1U && favorites_unresolved,
                    "missing favorites did not mark the partial catalog");
        set_favorite(0U, 0);
        reset_fake_file(FAKE_FD, favorites_file, 0);
        begin_fake_file_write_capture();
        ok &= check(save_favorites() == 0, "unresolved favorites save failed");
        end_fake_file_write_capture();
        ok &= check(fake_write_capture_bytes == strlen(absent) &&
                    !memcmp(fake_write_capture, absent, strlen(absent)),
                    "removed visible game survived or missing favorites were lost");
        reset_fake_file(FAKE_FD, favorites_file, -EIO_LINUX);
        ok &= check(save_favorites() < 0 && !fake_rename_calls,
                    "incomplete favorites merge replaced the original");
        reset_favorites();
        reset_fake_file(-ENOENT, 0, 0);
        load_favorites();
    }

    /* Accessor wiring must preserve the exact content-handoff protocol and
     * recent-file path, not merely return nonempty fields. */
    runtime_dir_fd = FAKE_FD;
    storage_dir_fd = FAKE_FD;
    config_dir_fd = FAKE_FD;
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    reset_fake_file(FAKE_FD, 0, 0);
    begin_fake_file_write_capture();
    index = (u32)snprintf(
        expected_request, sizeof(expected_request), "%u\n%s\n%s\n%s\n",
        catalog_system_launch_kind(0U), catalog_system_core(0U),
        catalog_entry_name(0U), catalog_entry_path(0U));
    ok &= check(index < sizeof(expected_request) &&
                    launch_catalog_entry(0U) == ACTION_LAUNCH,
                "game accessor handoff did not launch");
    end_fake_file_write_capture();
    ok &= check(
        fake_write_capture_bytes ==
                (u64)index + sizeof(struct ui_resume_state) +
                    strlen(catalog_entry_path(0U)) + 2U &&
            memcmp(fake_write_capture, expected_request, index) == 0 &&
            memcmp(fake_write_capture + fake_write_capture_bytes -
                       strlen(catalog_entry_path(0U)) - 1U,
                   catalog_entry_path(0U),
                   strlen(catalog_entry_path(0U))) == 0 &&
            fake_write_capture[(u64)index + sizeof(struct ui_resume_state)] ==
                '\n' &&
            fake_write_capture[fake_write_capture_bytes - 1U] == '\n' &&
            fake_rename_calls == 0U,
        "game request or recent path changed through catalog accessors");

    view = VIEW_MEDIA_ENTRIES;
    active_media_category = 0U;
    media_section = CATALOG_MEDIA_SECTION_LISTEN;
    selection = 0U;
    reset_fake_file(FAKE_FD, 0, 0);
    begin_fake_file_write_capture();
    index = (u32)snprintf(
        expected_request, sizeof(expected_request), "%u\n%s\n%s\n%s\n",
        catalog_media_category_launch_kind(0U),
        catalog_media_category_core(0U), catalog_media_entry_name(0U),
        catalog_media_entry_path(0U));
    ok &= check(index < sizeof(expected_request) &&
                    launch_media_entry(0U, 0U) == ACTION_LAUNCH,
                "media accessor handoff did not launch");
    end_fake_file_write_capture();
    /* The request, the return record, and one line for Recent. */
    ok &= check(fake_write_capture_bytes ==
                        (u64)index + sizeof(struct ui_resume_state) +
                            strlen(catalog_media_entry_path(0U)) + 2U &&
                    memcmp(fake_write_capture, expected_request, index) == 0 &&
                    memcmp(fake_write_capture + index + sizeof(struct ui_resume_state) + 1U,
                           catalog_media_entry_path(0U),
                           strlen(catalog_media_entry_path(0U))) == 0,
                "media request changed through catalog accessors");
    runtime_dir_fd = -1;
    storage_dir_fd = -1;
    config_dir_fd = -1;

    memset(&snapshot, 0, sizeof(snapshot));
    snapshot.favorites_loaded = 1U;
    snapshot.favorite_count = 2U;
    snapshot.favorites_bytes = (CATALOG_ENTRY_COUNT + 7U) / 8U;
    bitmap_set_favorite(snapshot.favorites, 3U, 1);
    bitmap_set_favorite(snapshot.favorites, CATALOG_ENTRY_COUNT - 2U, 1);
    restore_frame_resume_snapshot(&snapshot);
    ok &= check(favorites_loaded && favorite_count == 2U &&
                    favorite_catalog_index(0U) == 3U &&
                    favorite_catalog_index(1U) ==
                        CATALOG_ENTRY_COUNT - 2U,
                "retained Favorites bitmap did not rebuild ordinal order");
    clear_favorites();
    favorites_loaded = 0;
    charging_state = -1;
    battery_percent = -1;
    displayed_charging_state = -1;
    displayed_battery_percent = -1;
    frame_recovery_snapshot_restored = 0;
    return ok;
}

static void draw_phase2_primitive_pattern(void) {
    rectangle(0, 0, (int)TEST_FB_WIDTH, (int)TEST_FB_HEIGHT,
              color(3U, 9U, 17U));
    rectangle(-2, -1, 7, 4, color(0x12U, 0x34U, 0x56U));
    rectangle(1, 3, 719, 2, color(0x80U, 0x40U, 0x20U));
    rectangle(32, 86, 656, 3, color(0xf1U, 0xe2U, 0xd3U));
    rectangle(719, 479, 4, 4, color(0xaaU, 0xbbU, 0xccU));
    /* All four pixel alignments, including the single-pixel prologue and
     * the tails on both sides of an eight-pixel fill. */
    for (int x = 0; x < 4; x++)
        for (int width = 1; width <= 17; width++)
            rectangle(4 + x, 100 + 20 * x + width, width, 1,
                      color(0x12U, (u8)width, (u8)x));
}

static int run_glyph_tests(void) {
    /* All 256 inputs against the 5x7 font, including holes in the
     * printable range, control characters and high bytes. */
    u64 glyph_hash = 1469598103934665603UL;
    const u32 ink = 0x00123456U;
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    memset(fake_framebuffer_reference, 0x5a, RG34XX_FB_BYTES);
    setup_test_framebuffer(1U, fake_framebuffer);
    for (u32 byte = 0; byte < 256U; byte++) {
        int x = (int)(byte % 16U) * 40;
        int y = (int)(byte / 16U) * 30;
        draw_character_scaled(x, y, (char)byte, 2, 3, ink);
        draw_character_rotated_ccw(x + 14, y, (char)byte, 3, ink);
    }
    /* Reference the old cell-by-cell geometry in both orientations. */
    setup_test_framebuffer(1U, fake_framebuffer_reference);
    for (u32 byte = 0; byte < 256U; byte++) {
        int x = (int)(byte % 16U) * 40;
        int y = (int)(byte / 16U) * 30;
        const struct glyph *glyph = find_glyph((char)byte);
        for (int row = 0; row < 7; row++) {
            glyph_hash = (glyph_hash ^ glyph->row[row]) * 1099511628211UL;
            for (int column = 0; column < 5; column++) {
                if (!(glyph->row[row] & (1U << (4 - column)))) continue;
                rectangle(x + column * 2, y + row * 3, 2, 3, ink);
                rectangle(x + 14 + row * 3, y + (4 - column) * 3, 3, 3, ink);
            }
        }
        /* The letters with a mark have one row more, above the others. */
        for (int column = 0; byte - 'a' < sizeof(font_mark) && column < 5; column++) {
            if (!(font_mark[byte - 'a'] & (1U << (4 - column)))) continue;
            rectangle(x + column * 2, y - 3, 2, 3, ink);
            rectangle(x + 14 - 3, y + (4 - column) * 3, 3, 3, ink);
        }
    }
    return check(glyph_hash == 0x8f56c8fbac1fc6daUL,
                 "launcher font pixels or blank fallback changed") &&
           check(!memcmp(fake_framebuffer, fake_framebuffer_reference, RG34XX_FB_BYTES),
                 "scaled or rotated glyph runs changed pixels");
}

/* Letters that came with a language file (docs/LANGUAGES.md). */
static u32 lit_pixels(const char *text) {
    u32 lit = 0U;
    memset(fake_framebuffer, 0, RG34XX_FB_BYTES);
    for (int x = 100; *text; x += 18) draw_character_scaled(x, 100, *text++, 3, 3, 1U);
    for (u32 i = 0U; i < RG34XX_FB_BYTES; i += 4U) lit += fake_framebuffer[i] != 0;
    return lit;
}

static int run_language_glyph_tests(void) {
    /* One narrow glyph of one dot, one wide glyph of one dot. */
    static const u8 table[1 + 8 + 24] = {1, 0, 0x10, [9] = 0x00, 0x08};
    setup_test_framebuffer(1U, fake_framebuffer);
    menu_glyphs = table;
    menu_wide_glyphs = 1U;
    int ok = check(lit_pixels("\x01") == 9U, "a narrow letter of the language");
    ok &= check(lit_pixels("\x02\x80") == 4U, "a wide letter of the language");
    ok &= check(!lit_pixels("\x80") && !lit_pixels("\x02"),
                "half a wide letter drew something");
    ok &= check(!lit_pixels("\x02\x81"), "a wide letter past the table");
    u32 plain = lit_pixels(" A");
    ok &= check(lit_pixels("\x02" "A") == plain, "a letter after half a wide one");
    menu_glyphs = 0;
    ok &= check(!lit_pixels("\x01\x02\x80"), "English draws nothing for other bytes");
    return ok;
}

static int run_framebuffer_primitive_tests(void) {
    u32 expected;
    int ok = run_glyph_tests() & run_language_glyph_tests();

    setup_test_framebuffer(1U, fake_framebuffer);
    ok &= check(framebuffer_path == FRAMEBUFFER_PATH_RG34XX_XRGB8888 &&
                    framebuffer_mismatch_mask == 0U &&
                    fb_var.xoffset == 0U && fb_var.yoffset == 0U &&
                    fb_var.yres_virtual == fb_var.yres &&
                    fb_fix.line_length == RG34XX_FB_STRIDE &&
                    fb_fix.smem_len == RG34XX_FB_BYTES,
                "accepted RG34XX-SP fixed-page framebuffer missed fast path");
    ok &= check(color(0x12U, 0x34U, 0x56U) == 0x00123456U,
                "RG34XX-SP XRGB8888 fast color packing changed");

    memset(fake_framebuffer, 0, RG34XX_FB_BYTES);
    draw_phase2_primitive_pattern();
    setup_test_framebuffer(1U, fake_framebuffer_reference);
    framebuffer_path = FRAMEBUFFER_PATH_DIAGNOSTIC;
    memset(fake_framebuffer_reference, 0, RG34XX_FB_BYTES);
    draw_phase2_primitive_pattern();
    ok &= check(memcmp(fake_framebuffer, fake_framebuffer_reference,
                       RG34XX_FB_BYTES) == 0,
                "fast rectangles differ from checked recovery rendering");

    setup_test_framebuffer(2U, fake_framebuffer);
    ok &= check(framebuffer_path == FRAMEBUFFER_PATH_DIAGNOSTIC &&
                    framebuffer_mismatch_mask ==
                        (FB_MISMATCH_YRES_VIRTUAL | FB_MISMATCH_SMEM_LEN),
                "multi-page framebuffer entered the fixed-page fast path");
    memset(fake_framebuffer, 0, sizeof(fake_framebuffer));
    expected = color(0x12U, 0x34U, 0x56U);
    rectangle(0, 0, 1, 1, expected);
    ok &= check(memcmp(fake_framebuffer, &expected, sizeof(expected)) == 0 &&
                    memcmp(fake_framebuffer + RG34XX_FB_BYTES, &expected,
                           sizeof(expected)) == 0,
                "diagnostic renderer no longer preserves both-page writes");

    setup_test_framebuffer(2U, fake_framebuffer);
    fb_var.yoffset = TEST_FB_HEIGHT;
    configure_framebuffer_path();
    memset(fake_framebuffer, 0, sizeof(fake_framebuffer));
    expected = color(0x21U, 0x43U, 0x65U);
    rectangle(3, 2, 1, 1, expected);
    ok &= check(memcmp(fake_framebuffer + 2U * RG34XX_FB_STRIDE + 12U,
                       &expected, sizeof(expected)) == 0 &&
                    memcmp(fake_framebuffer + RG34XX_FB_BYTES +
                               2U * RG34XX_FB_STRIDE + 12U,
                           &expected, sizeof(expected)) == 0,
                "diagnostic renderer changed selected-page recovery behavior");

    setup_test_framebuffer(1U, fake_framebuffer);
    fb_fix.line_length += 4U;
    configure_framebuffer_path();
    ok &= check(framebuffer_path == FRAMEBUFFER_PATH_DIAGNOSTIC &&
                    framebuffer_mismatch_mask == FB_MISMATCH_STRIDE,
                "noncanonical stride entered the RG34XX-SP fast path");
    setup_test_framebuffer(1U, fake_framebuffer);
    fb_var.red.offset = 0U;
    configure_framebuffer_path();
    ok &= check(framebuffer_path == FRAMEBUFFER_PATH_DIAGNOSTIC &&
                    framebuffer_mismatch_mask == FB_MISMATCH_RED,
                "noncanonical channel offsets entered the RG34XX-SP fast path");
    setup_test_framebuffer(1U, fake_framebuffer);
    fb_var.xoffset = 1U;
    configure_framebuffer_path();
    ok &= check(framebuffer_path == FRAMEBUFFER_PATH_DIAGNOSTIC &&
                    framebuffer_mismatch_mask == FB_MISMATCH_XOFFSET,
                "nonzero page offset entered the RG34XX-SP fast path");
    setup_test_framebuffer(1U, fake_framebuffer);
    fb_fix.smem_len += 4U;
    configure_framebuffer_path();
    ok &= check(framebuffer_path == FRAMEBUFFER_PATH_DIAGNOSTIC &&
                    framebuffer_mismatch_mask == FB_MISMATCH_SMEM_LEN,
                "noncanonical mapping size entered the RG34XX-SP fast path");

    setup_test_framebuffer(1U, fake_framebuffer);
    fb_var.bits_per_pixel = 24U;
    fb_var.transp.offset = 0U;
    fb_var.transp.length = 0U;
    fb_fix.line_length = TEST_FB_WIDTH * 3U;
    fb_fix.smem_len = fb_fix.line_length * TEST_FB_HEIGHT;
    configure_framebuffer_path();
    memset(fake_framebuffer, 0, 4U);
    rectangle(0, 0, 1, 1, color(0x12U, 0x34U, 0x56U));
    ok &= check(framebuffer_path == FRAMEBUFFER_PATH_DIAGNOSTIC &&
                    fake_framebuffer[0] == 0x56U &&
                    fake_framebuffer[1] == 0x34U &&
                    fake_framebuffer[2] == 0x12U,
                "24-bit diagnostic framebuffer fallback changed");

    setup_test_framebuffer(1U, fake_framebuffer);
    fb_var.bits_per_pixel = 16U;
    fb_var.red.offset = 11U;
    fb_var.red.length = 5U;
    fb_var.green.offset = 5U;
    fb_var.green.length = 6U;
    fb_var.blue.offset = 0U;
    fb_var.blue.length = 5U;
    fb_var.transp.offset = 0U;
    fb_var.transp.length = 0U;
    fb_fix.line_length = TEST_FB_WIDTH * 2U;
    fb_fix.smem_len = fb_fix.line_length * TEST_FB_HEIGHT;
    configure_framebuffer_path();
    memset(fake_framebuffer, 0, 4U);
    rectangle(0, 0, 1, 1, color(0xffU, 0U, 0U));
    ok &= check(framebuffer_path == FRAMEBUFFER_PATH_DIAGNOSTIC &&
                    fake_framebuffer[0] == 0U && fake_framebuffer[1] == 0xf8U,
                "16-bit diagnostic framebuffer fallback changed");

    return ok;
}

/* A page of the menu, laid out before the card is read. */
static void open_test_page(u32 page, u32 node) {
    int ready = storage_ready;
    storage_ready = 0;
    (void)go_to_menu_page(page, node);
    storage_ready = ready;
}

/* A view, with the page of the menu in the bits above it. */
#define TEST_PAGE(node) (VIEW_MENU | (node) << 8)
static void open_test_view(u32 test_view) {
    if ((test_view & 0xffU) == VIEW_MENU)
        open_test_page(test_view >> 8, 0U);
    else
        view = test_view;
    selection = 0U;
}

static int on_node(u32 page, u32 node) {
    return view == VIEW_MENU && menu_page == page && selected_node() == node;
}

static void setup_main_view(void) {
    open_test_page(MENU_NODE_HOME, 0U);
    active_system = 0U;
    active_media_category = 0U;
    media_section = CATALOG_MEDIA_SECTION_LISTEN;
    selected_status = "DIRECT FRAMEBUFFER READY";
    battery_percent = -1;
    charging_state = -1;
    pending_launch.kind = PENDING_LAUNCH_NONE;
    pending_replacement = PENDING_REPLACEMENT_NONE;
    pending_render_invalid = 0U;
    reset_selected_text_scroll();
}

static void reset_storage_handoff_state(void) {
    runtime_dir_fd = FAKE_FD;
    input_dir_fd = FAKE_FD;
    power_dir_fd = FAKE_FD;
    storage_dir_fd = -1;
    config_dir_fd = -1;
    storage_signal_fd = -1;
    storage_signal_disabled = 0;
    storage_handoff_signaled = 0;
    storage_probe_attempted = 0;
    storage_ready = 0;
    favorites_loaded = 1;
    next_favorites_retry = 0;
#ifdef BIRD_PROFILE
    bird_profile_storage_dir_source = PROFILE_STORAGE_SOURCE_NONE;
    bird_profile_config_dir_source = PROFILE_STORAGE_SOURCE_NONE;
    bird_profile_storage_open_result = 0;
    bird_profile_config_open_result = 0;
    bird_profile_storage_signal_seen = 0;
    bird_profile_storage_after_signal_attempt = 0U;
#endif
}

static int run_storage_handoff_tests(void) {
    unsigned opens;
    unsigned closes;
    long open_script[7];
    int ok = 1;

    /* The pending-selection queue covers the whole pre-signal interval. The
     * early launcher must not open either covered storage mountpoint. */
    reset_storage_handoff_state();
    reset_fake_file(FAKE_FD, 0, 0);
    probe_storage();
    ok &= check(fake_open_calls == 0 && !storage_probe_attempted &&
                    !storage_ready,
                "storage was probed before the handoff signal");

    /* Reproduce the original covered-directory failure defensively: even if
     * stale descriptors exist, the edge discards them and acquires only the
     * complete storage tree once. */
    reset_storage_handoff_state();
    storage_dir_fd = 70;
    config_dir_fd = 71;
    reset_fake_file(FAKE_FD, 0, 0);
    fake_close_calls = 0;
    open_script[0] = FAKE_FD;
    open_script[1] = FAKE_FD;
    open_script[2] = FAKE_FD;
    open_script[3] = FAKE_FD;
    open_script[4] = -ENOENT;
    open_script[5] = -ENOENT;
    open_script[6] = -ENOENT;
    set_fake_open_script(open_script, 7U);
    receive_storage_handoff_signal();
    ok &= check(storage_ready && storage_probe_attempted,
                "post-signal storage acquisition did not become ready");
    /* The last three look for a game to go on with (the note, then RESUME
     * GAME) and for a new card's welcome mark, which is all it costs any other. */
    ok &= check(fake_open_calls == 7,
                "post-signal storage acquisition did not perform seven exact opens");
    ok &= check(fake_close_calls == 4,
                "post-signal storage acquisition did not close stale and validation descriptors");
    ok &= check(fake_open_path_count == 7 &&
                    strcmp(fake_open_path[0],
                           "/storage") == 0 &&
                    strcmp(fake_open_path[4], "resume") == 0 &&
                    strcmp(fake_open_path[5], "resume-game") == 0 &&
                    strcmp(fake_open_path[6], "welcome") == 0 &&
                    strcmp(fake_open_path[1],
                           "/storage/bird-data/Bird/state") == 0 &&
                    strcmp(fake_open_path[2], "roms") == 0,
                "early handoff did not acquire the exact storage paths");
    opens = fake_open_calls;
    closes = fake_close_calls;
    receive_storage_handoff_signal();
    probe_storage();
    ok &= check(fake_open_calls == opens && fake_close_calls == closes,
                "duplicate storage signal caused a second acquisition");

    reset_storage_handoff_state();
    reset_fake_file(FAKE_FD, 0, 0);
    set_fake_open_script(open_script, 4U);
    fake_write_result = -EIO_LINUX;
    receive_storage_handoff_signal();
    ok &= check(!storage_ready && storage_probe_attempted && fake_open_calls == 4,
                "failed anchor acknowledgement allowed premature dispatch");

    /* A broken readiness contract is reported once. It must not turn into a
     * 50-ms filesystem polling loop or an input-triggered retry. */
    reset_storage_handoff_state();
    reset_fake_file(FAKE_FD, 0, 0);
    fake_close_calls = 0;
    open_script[0] = -ENOENT;
    open_script[1] = FAKE_FD;
    set_fake_open_script(open_script, 2U);
    receive_storage_handoff_signal();
    opens = fake_open_calls;
    closes = fake_close_calls;
    receive_storage_handoff_signal();
    probe_storage();
    ok &= check(!storage_ready && storage_probe_attempted && opens == 2 &&
                    fake_open_calls == opens && fake_close_calls == closes,
                "failed storage handoff retried filesystem acquisition");

    return ok;
}

static int input_path_is(unsigned position, int event_index) {
    char expected[32];
    snprintf(expected, sizeof(expected), "/dev/input/event%d", event_index);
    return position < fake_open_path_count &&
           strcmp(fake_open_path[position], expected) == 0;
}

/* Every open went to the built-in gamepad's node and nothing was asked. */
static int only_fixed_input_opened(unsigned opens) {
    unsigned index;
    for (index = 0U; index < fake_open_path_count; index++)
        if (strcmp(fake_open_path[index], "event4") != 0 &&
            !input_path_is(index, 4))
            return 0;
    return fake_open_calls == opens && fake_open_path_count == opens &&
           fake_ioctl_calls == 0U;
}

static int run_fixed_input_open_tests(void) {
    long open_results[1];
    int ok = 1;

    /* One open and no other question. */
    reset_fake_file(-ENOENT, 0, 0);
    fake_close_calls = 0U;
    open_results[0] = 70;
    set_fake_open_script(open_results, 1U);
    input_fd = -1;
    ok &= check(try_fixed_input() == 0 && input_fd == 70 &&
                    only_fixed_input_opened(1U) && fake_close_calls == 0U,
                "the built-in gamepad took more than one open");
    abandon_input();

    /* A missing node is a miss. No other event number is tried. */
    reset_fake_file(71, 0, 0);
    fake_close_calls = 0U;
    open_results[0] = -ENOENT;
    set_fake_open_script(open_results, 1U);
    input_fd = -1;
    ok &= check(try_fixed_input() < 0 && input_fd == -1 &&
                    only_fixed_input_opened(1U) && fake_close_calls == 0U,
                "a missing gamepad node fell back to another device");

    /* Reconnect closes the broken descriptor first. */
    reset_fake_file(-ENOENT, 0, 0);
    fake_close_calls = 0U;
    open_results[0] = 80;
    set_fake_open_script(open_results, 1U);
    fake_now_ms = 1000;
    input_fd = 79;
    ok &= check(reconnect_input("host-reconnect") == 0 && input_fd == 80 &&
                    only_fixed_input_opened(1U) && fake_close_calls == 1U &&
                    strstr(fake_stdout_capture,
                           "input /dev/input/event4 name=H700 Gamepad "
                           "map=mainline-h700 ready_boot_ms=1000\n") != 0,
                "reconnect leaked its old fd or changed its log line");
    abandon_input();
    fake_close_calls = 0U;
#ifdef BIRD_PROFILE
    bird_profile_reset();
#endif
    return ok;
}

static int run_event_driven_input_discovery_tests(void) {
    struct inotify_fixture {
        s32 wd;
        u32 mask;
        u32 cookie;
        u32 len;
        char name[16];
    } events[3];
    struct fake_read_step read_steps[2];
    long open_results[4];
    unsigned index;
    int ok = 1;

    ok &= check(input_event_name_matches("event4", 7U) &&
                    !input_event_name_matches("event4", 6U) &&
                    !input_event_name_matches("event40", 8U) &&
                    !input_event_name_matches("event5", 7U) &&
                    !input_event_name_matches("mouse0", 7U) &&
                    !input_event_name_matches("event4-extra", 13U) &&
                    !input_event_name_matches("", 0U),
                "input creation-name validation accepted another node");

    input_dir_fd = FAKE_FD;
    /* Ready: exactly one syscall that isn't the clock. */
    reset_fake_file(-ENOENT, 0, 0);
    fake_close_calls = 0U;
    fake_sleep_calls = 0U;
    fake_inotify_init_result = 90;
    fake_inotify_add_result = 1;
    open_results[0] = 70;
    set_fake_open_script(open_results, 1U);
    input_fd = -1;
    ok &= check(open_fixed_input() == 0 && input_fd == 70 &&
                    fake_syscall_trace_count >= 1U && fake_syscall_trace[0] == 56 &&
                    fake_syscall_trace_count == 1U + fake_clock_calls &&
                    fake_inotify_init_calls == 0U && fake_inotify_add_calls == 0U &&
                    only_fixed_input_opened(1U) &&
                    fake_close_calls == 0U && fake_ppoll_calls == 0U &&
                    fake_sleep_calls == 0U,
                "ready gamepad required more than one open");
    abandon_input();

    /* The node can arrive after the speculative probe but before the watch. */
    reset_fake_file(-ENOENT, 0, 0);
    fake_close_calls = 0U;
    fake_inotify_init_result = 90;
    fake_inotify_add_result = 1;
    open_results[0] = -ENOENT;
    open_results[1] = 72;
    set_fake_open_script(open_results, 2U);
    ok &= check(open_fixed_input() == 0 && input_fd == 72 &&
                    fake_syscall_trace_count >= 4U && fake_syscall_trace[0] == 56 &&
                    fake_syscall_trace[1] == 26 && fake_syscall_trace[2] == 27 &&
                    fake_syscall_trace[3] == 56 && only_fixed_input_opened(2U) &&
                    fake_close_calls == 1U && fake_ppoll_calls == 0U,
                "gamepad creation before watch registration was lost");
    abandon_input();

    /* If the node does not exist, block on the creation edge. Another
     * device's node, before or with ours, is never opened: a USB pad that
     * arrives first must not become the menu's gamepad. No 1-ms sleep. */
    for (index = 0U; index < 3U; index++) {
        memset(&events[index], 0, sizeof(events[index]));
        events[index].wd = 1;
        events[index].mask = IN_CREATE;
        events[index].len = sizeof(events[index].name);
    }
    snprintf(events[0].name, sizeof(events[0].name), "event3");
    snprintf(events[1].name, sizeof(events[1].name), "event7");
    snprintf(events[2].name, sizeof(events[2].name), "event4");
    open_results[0] = -ENOENT;
    open_results[1] = -ENOENT;
    open_results[2] = 71;
    read_steps[0].result = sizeof(events);
    read_steps[0].payload = (const char *)events;
    read_steps[1].result = -EAGAIN;
    read_steps[1].payload = 0;
    reset_fake_file(-ENOENT, 0, 0);
    fake_close_calls = 0U;
    fake_sleep_calls = 0U;
    fake_inotify_init_result = 90;
    fake_inotify_add_result = 1;
    fake_ppoll_result = 1;
    fake_ppoll_revents = POLLIN;
    set_fake_open_script(open_results, 3U);
    set_fake_read_script(read_steps, 2U);
    input_fd = -1;
    fake_now_ms = 1000;
    ok &= check(open_fixed_input() == 0 && input_fd == 71 &&
                    only_fixed_input_opened(3U) && fake_ppoll_calls == 1U &&
                    fake_sleep_calls == 0U && fake_close_calls == 1U,
                "creation edge opened another device's node or slept");
    abandon_input();

    /* Only other devices appear: the wait ends at its poll result with an
     * error line, and their nodes stay closed. */
    {
        const long ready[2] = {1, 0};
        const short edges[2] = {POLLIN, 0};
        read_steps[0].result = 2 * (long)sizeof(events[0]);
        reset_fake_file(71, 0, 0);
        fake_close_calls = 0U;
        fake_inotify_init_result = 90;
        fake_inotify_add_result = 1;
        set_fake_ppoll_script(ready, edges, 2U);
        set_fake_open_script(open_results, 2U);
        set_fake_read_script(read_steps, 2U);
        input_fd = -1;
        ok &= check(open_fixed_input() < 0 && input_fd == -1 &&
                        only_fixed_input_opened(2U) &&
                        fake_ppoll_calls == 2U && fake_close_calls == 1U &&
                        strstr(fake_stdout_capture,
                               "error wait fixed RG34XX-SP input\n") != 0,
                    "a foreign pad was taken for the built-in gamepad");
    }

    /* A lost record could have been ours. */
    events[0].mask = IN_Q_OVERFLOW;
    events[0].len = 0U;
    read_steps[0].result = (long)sizeof(events[0]) - 16L;
    reset_fake_file(-ENOENT, 0, 0);
    fake_inotify_init_result = 90;
    fake_inotify_add_result = 1;
    fake_ppoll_result = 1;
    fake_ppoll_revents = POLLIN;
    set_fake_open_script(open_results, 3U);
    set_fake_read_script(read_steps, 2U);
    ok &= check(open_fixed_input() == 0 && input_fd == 71 &&
                    only_fixed_input_opened(3U),
                "inotify overflow lost the gamepad");
    abandon_input();

    /* Without inotify, retry the one node each millisecond. */
    reset_fake_file(-ENOENT, 0, 0);
    fake_sleep_calls = 0U;
    open_results[2] = -ENOENT;
    open_results[3] = 73;
    set_fake_open_script(open_results, 4U);
    ok &= check(open_fixed_input() == 0 && input_fd == 73 &&
                    only_fixed_input_opened(4U) && fake_sleep_calls == 1U &&
                    fake_last_sleep_ns == 1000000L && fake_ppoll_calls == 0U,
                "inotify failure lost the polling fallback");
    abandon_input();
    fake_close_calls = 0U;
    return ok;
}

static int run_event_driven_framebuffer_discovery_tests(void) {
    struct inotify_fixture {
        s32 wd;
        u32 mask;
        u32 cookie;
        u32 len;
        char name[16];
    } events[2];
    struct fake_read_step read_steps[3];
    long open_results[3];
    long ppoll_results[3];
    short ppoll_revents[3];
    unsigned index;
    int ok = 1;

    ok &= check(framebuffer_event_name_matches("fb0", 4U) &&
                    !framebuffer_event_name_matches("fb1", 4U) &&
                    !framebuffer_event_name_matches("fb00", 5U) &&
                    !framebuffer_event_name_matches("fb0-extra", 10U) &&
                    !framebuffer_event_name_matches("fb", 3U),
                "framebuffer creation-name validation accepted another node");

    /* An already-present fb0 needs only one open. */
    reset_fake_file(-ENOENT, 0, 0);
    fake_close_calls = 0U;
    fake_sleep_calls = 0U;
    fake_inotify_init_result = 90;
    fake_inotify_add_result = 1;
    open_results[0] = 70;
    set_fake_open_script(open_results, 1U);
    fb_fd = -1;
    ok &= check(open_fixed_framebuffer() == 0 && fb_fd == 70 &&
                    fake_syscall_trace_count == 1U && fake_syscall_trace[0] == 56 &&
                    fake_inotify_init_calls == 0U && fake_inotify_add_calls == 0U &&
                    fake_open_calls == 1U && fake_opened_path(BIRD_DEVICE_FRAMEBUFFER_NODE) &&
                    fake_ppoll_calls == 0U && fake_sleep_calls == 0U &&
                    fake_close_calls == 0U && fake_clock_calls == 0U,
                "ready framebuffer used more than one open");
    fb_fd = -1;

    reset_fake_file(-ENOENT, 0, 0);
    fake_close_calls = 0U;
    fake_inotify_init_result = 90;
    fake_inotify_add_result = 1;
    open_results[0] = -ENOENT;
    open_results[1] = 75;
    set_fake_open_script(open_results, 2U);
    ok &= check(open_fixed_framebuffer() == 0 && fb_fd == 75 &&
                    fake_syscall_trace_count == 5U && fake_syscall_trace[0] == 56 &&
                    fake_syscall_trace[1] == 26 && fake_syscall_trace[2] == 27 &&
                    fake_syscall_trace[3] == 56 && fake_syscall_trace[4] == 57 &&
                    fake_ppoll_calls == 0U && fake_close_calls == 1U,
                "framebuffer creation before watch registration was lost");
    fb_fd = -1;

    /* A delayed fb0 edge must replace the old repeated 1-ms open/sleep loop.
     * Ignore fb1, tolerate an interrupted poll, then open only exact fb0. */
    memset(events, 0, sizeof(events));
    events[0].wd = 1;
    events[0].mask = IN_CREATE;
    events[0].len = sizeof(events[0].name);
    snprintf(events[0].name, sizeof(events[0].name), "fb1");
    events[1].wd = 1;
    events[1].mask = IN_MOVED_TO;
    events[1].len = sizeof(events[1].name);
    snprintf(events[1].name, sizeof(events[1].name), "fb0");
    read_steps[0].result = sizeof(events[0]);
    read_steps[0].payload = (const char *)&events[0];
    read_steps[1].result = -EAGAIN;
    read_steps[1].payload = 0;
    read_steps[2].result = sizeof(events[1]);
    read_steps[2].payload = (const char *)&events[1];
    ppoll_results[0] = 1;
    ppoll_revents[0] = POLLIN;
    ppoll_results[1] = -EINTR;
    ppoll_revents[1] = 0;
    ppoll_results[2] = 1;
    ppoll_revents[2] = POLLIN;
    open_results[0] = -ENOENT;
    open_results[1] = -ENOENT;
    open_results[2] = 71;
    reset_fake_file(-ENOENT, 0, 0);
    fake_close_calls = 0U;
    fake_sleep_calls = 0U;
    fake_inotify_init_result = 90;
    fake_inotify_add_result = 1;
    set_fake_open_script(open_results, 3U);
    set_fake_read_script(read_steps, 3U);
    set_fake_ppoll_script(ppoll_results, ppoll_revents, 3U);
    fake_now_ms = 1000;
    fb_fd = -1;
    ok &= check(open_fixed_framebuffer() == 0 && fb_fd == 71 &&
                    fake_open_calls == 3U &&
                    fake_open_path_count == 3U &&
                    fake_opened_path(BIRD_DEVICE_FRAMEBUFFER_NODE) &&
                    fake_ppoll_calls == 3U && fake_sleep_calls == 0U &&
                    fake_read_count_for_fd(90) == 3U &&
                    fake_close_calls == 1U && fake_clock_calls == 4U,
                "framebuffer creation edge repeated probes or slept");
    for (index = 0U; index < fake_open_path_count; index++)
        ok &= check(strcmp(fake_open_path[index],
                           BIRD_DEVICE_FRAMEBUFFER_NODE) == 0,
                    "framebuffer discovery opened a non-fixed node");
    fb_fd = -1;

    /* Queue overflow permits one recovery probe of the only supported node. */
    memset(events, 0, sizeof(events));
    events[0].wd = -1;
    events[0].mask = IN_Q_OVERFLOW;
    events[0].len = 0U;
    read_steps[0].result = sizeof(struct inotify_event);
    read_steps[0].payload = (const char *)&events[0];
    open_results[0] = -ENOENT;
    open_results[1] = -ENOENT;
    open_results[2] = 72;
    reset_fake_file(-ENOENT, 0, 0);
    fake_close_calls = 0U;
    fake_sleep_calls = 0U;
    fake_inotify_init_result = 90;
    fake_inotify_add_result = 1;
    fake_ppoll_result = 1;
    fake_ppoll_revents = POLLIN;
    set_fake_open_script(open_results, 3U);
    set_fake_read_script(read_steps, 1U);
    fake_now_ms = 1000;
    fb_fd = -1;
    ok &= check(open_fixed_framebuffer() == 0 && fb_fd == 72 &&
                    fake_open_calls == 3U && fake_ppoll_calls == 1U &&
                    fake_sleep_calls == 0U && fake_close_calls == 1U &&
                    fake_clock_calls == 2U,
                "framebuffer overflow did not perform one recovery probe");
    fb_fd = -1;

    /* Truncated event records and a bounded timeout fail closed and release
     * the watch rather than falling into repeated namespace probes. */
    read_steps[0].result = 1;
    read_steps[0].payload = (const char *)events;
    open_results[0] = -ENOENT;
    reset_fake_file(-ENOENT, 0, 0);
    fake_close_calls = 0U;
    fake_sleep_calls = 0U;
    fake_inotify_init_result = 90;
    fake_inotify_add_result = 1;
    fake_ppoll_result = 1;
    fake_ppoll_revents = POLLIN;
    set_fake_open_script(open_results, 1U);
    set_fake_read_script(read_steps, 1U);
    fake_now_ms = 1000;
    fb_fd = -1;
    ok &= check(open_fixed_framebuffer() < 0 && fb_fd == -1 &&
                    fake_open_calls == 2U && fake_ppoll_calls == 1U &&
                    fake_sleep_calls == 0U && fake_close_calls == 1U &&
                    fake_clock_calls == 2U,
                "truncated framebuffer event did not fail closed");

    reset_fake_file(-ENOENT, 0, 0);
    fake_close_calls = 0U;
    fake_sleep_calls = 0U;
    fake_inotify_init_result = 90;
    fake_inotify_add_result = 1;
    fake_ppoll_result = 0;
    open_results[0] = -ENOENT;
    set_fake_open_script(open_results, 1U);
    fake_now_ms = 1000;
    fb_fd = -1;
    ok &= check(open_fixed_framebuffer() < 0 && fb_fd == -1 &&
                    fake_open_calls == 2U && fake_ppoll_calls == 1U &&
                    fake_sleep_calls == 0U && fake_close_calls == 1U &&
                    fake_clock_calls == 2U,
                "framebuffer watch timeout leaked or polled the node");

    /* Keep the old bounded 1-ms retry only when inotify cannot be established.
     * The fallback remains capable of recovering a node that appears later. */
    reset_fake_file(-ENOENT, 0, 0);
    fake_close_calls = 0U;
    fake_sleep_calls = 0U;
    fake_inotify_init_result = -EBADF_LINUX;
    open_results[0] = -ENOENT;
    open_results[1] = -ENOENT;
    open_results[2] = 73;
    set_fake_open_script(open_results, 3U);
    fake_now_ms = 1000;
    fb_fd = -1;
    ok &= check(open_fixed_framebuffer() == 0 && fb_fd == 73 &&
                    fake_inotify_init_calls == 1U &&
                    fake_inotify_add_calls == 0U &&
                    fake_open_calls == 3U && fake_ppoll_calls == 0U &&
                    fake_sleep_calls == 1U && fake_close_calls == 0U,
                "framebuffer inotify failure lost the bounded polling fallback");
    fb_fd = -1;

    reset_fake_file(74, 0, 0);
    open_results[0] = -ENOENT;
    set_fake_open_script(open_results, 1U);
    fake_close_calls = 0U;
    fake_sleep_calls = 0U;
    fake_inotify_init_result = 90;
    fake_inotify_add_result = -EIO_LINUX;
    fake_now_ms = 1000;
    fb_fd = -1;
    ok &= check(open_fixed_framebuffer() == 0 && fb_fd == 74 &&
                    fake_inotify_init_calls == 1U &&
                    fake_inotify_add_calls == 1U &&
                    fake_open_calls == 2U && fake_ppoll_calls == 0U &&
                    fake_sleep_calls == 0U && fake_close_calls == 1U,
                "failed framebuffer watch was not closed before fallback");
    fb_fd = -1;
    return ok;
}

static u64 framebuffer_hash(void) {
    u64 value = 1469598103934665603UL;
    u64 i;
    for (i = 0; i < RG34XX_FB_BYTES; i++) {
        value ^= fake_framebuffer[i];
        value *= 1099511628211UL;
    }
    return value;
}

static u32 framebuffer_pixel(u32 x, u32 y) {
    u32 value;
    memcpy(&value, fake_framebuffer +
                       ((u64)y * RG34XX_FB_STRIDE + (u64)x * 4U),
           sizeof(value));
    return value;
}

static int framebuffer_region_is_color(u32 x, u32 y, u32 width,
                                       u32 height, u32 expected) {
    u32 row;
    u32 column;
    for (row = 0U; row < height; row++) {
        for (column = 0U; column < width; column++) {
            if (framebuffer_pixel(x + column, y + row) != expected)
                return 0;
        }
    }
    return 1;
}

static int framebuffer_regions_equal(const u8 *left, const u8 *right,
                                     u32 x, u32 y, u32 width, u32 height) {
    u32 row;
    for (row = 0U; row < height; row++) {
        u64 offset = (u64)(y + row) * RG34XX_FB_STRIDE + (u64)x * 4U;
        if (memcmp(left + offset, right + offset,
                   (size_t)width * 4U) != 0)
            return 0;
    }
    return 1;
}

static int buffer_region_is_color(const u8 *buffer, u32 x, u32 y,
                                  u32 width, u32 height, u32 expected) {
    u32 row;
    u32 column;
    for (row = 0U; row < height; row++) {
        const u32 *pixels = (const u32 *)(buffer +
            (u64)(y + row) * RG34XX_FB_STRIDE + (u64)x * 4U);
        for (column = 0U; column < width; column++) {
            if (pixels[column] != expected)
                return 0;
        }
    }
    return 1;
}

static int framebuffer_visible_rgb_equal(const u8 *left, const u8 *right) {
    u64 offset;
    for (offset = 0; offset < RG34XX_FB_BYTES; offset += 4U) {
        if (left[offset] != right[offset] ||
            left[offset + 1U] != right[offset + 1U] ||
            left[offset + 2U] != right[offset + 2U])
            return 0;
    }
    return 1;
}

#ifdef BIRD_TEST_BOOT_FRAME_XRGB
static int load_boot_frame_fixture(u8 *target) {
    FILE *asset = fopen(BIRD_TEST_BOOT_FRAME_XRGB, "rb");
    int ok = asset != NULL &&
             fread(target, 1U, RG34XX_FB_BYTES, asset) == RG34XX_FB_BYTES &&
             fgetc(asset) == EOF;
    if (asset) fclose(asset);
    return ok;
}
#endif

#ifdef BIRD_TEST_STATIC_BASE_XRGB
static int load_static_base_fixture(void) {
    FILE *asset = fopen(BIRD_TEST_STATIC_BASE_XRGB, "rb");
    int ok = asset != NULL &&
             fread(fake_static_base, 1U, STATIC_BASE_BYTES, asset) ==
                 STATIC_BASE_BYTES &&
             fgetc(asset) == EOF;
    if (asset) fclose(asset);
    return ok;
}
#endif

static int run_phase5_startup_tests(void) {
    struct frame_resume_state state;
    struct frame_resume_state fallback_state;
    struct startup_work_state work;
    u32 candidate;
    int ok = 1;

    memset(&work, 0, sizeof(work));
    work.task = STARTUP_TASK_PROFILE;
    ok &= check(startup_input_timeout(&work, 500U) == 0U,
                "deferred startup work blocked the immediate input sample");
    work.task = STARTUP_TASK_DONE;
    ok &= check(startup_input_timeout(&work, 500U) == 500U,
                "completed startup work changed the ordinary poll timeout");
    input_fd = -1;
    ok &= check(!can_rebuild_menu(FRAME_RECOVERY_CANDIDATE),
                "menu rebuilt without an open input descriptor");
    input_fd = FAKE_FD;
    ok &= check(can_rebuild_menu(FRAME_RECOVERY_CANDIDATE) &&
                    !can_rebuild_menu(FRAME_RECOVERY_REBUILT),
                "menu rebuild did not require a candidate and working input");

    /* The production helper is called only after an input drain. A failed or
     * reconnecting drain cannot run background work, and one clean sample
     * advances exactly one bounded task before input is sampled again. */
    memset(&work, 0, sizeof(work));
    work.task = STARTUP_TASK_STORAGE_LOG;
    storage_signal_fd = -1;
    storage_signal_disabled = 0;
    reset_fake_file(FAKE_FD, 0, 0);
    ok &= check(!service_startup_work_after_input_sample(
                        &work, ACTION_LAUNCH, -EAGAIN, 0) &&
                    !service_startup_work_after_input_sample(
                        &work, ACTION_NONE, -EIO_LINUX, 0) &&
                    !service_startup_work_after_input_sample(
                        &work, ACTION_NONE, -EAGAIN, 1) &&
                    work.task == STARTUP_TASK_STORAGE_LOG &&
                    fake_unlink_calls == 0U,
                "deferred work crossed an input/action interruption");
    ok &= check(service_startup_work_after_input_sample(
                        &work, ACTION_NONE, -EAGAIN, 0) &&
                    work.task == STARTUP_TASK_FRAME_CLEANUP &&
                    fake_unlink_calls == 0U,
                "one input sample did not advance exactly one deferred task");
    ok &= check(service_startup_work_after_input_sample(
                        &work, ACTION_NONE, -EAGAIN, 0) &&
                    work.task == STARTUP_TASK_DONE &&
                    fake_unlink_calls == 2U,
                "the next input sample did not advance the next task");

    /* A validated resume descriptor is already the authoritative state.
     * Missing or malformed state still receives one deferred atomic repair. */
    memset(&work, 0, sizeof(work));
    work.task = STARTUP_TASK_CHECKPOINT;
    work.resume_loaded = 1;
    reset_fake_file(FAKE_FD, 0, 0);
#ifdef BIRD_PROFILE
    bird_profile_reset();
#endif
    service_startup_work_step(&work);
    ok &= check(work.task == STARTUP_TASK_POWER_ANCHOR &&
                    fake_create_calls == 0U && fake_rename_calls == 0U &&
                    fake_unlink_calls == 0U,
                "valid startup resume state was rewritten");
#ifdef BIRD_PROFILE
    ok &= check(bird_profile.syscalls == 0U &&
                    bird_profile.filesystem_ops == 0U &&
                    bird_profile.diagnostic_writes == 0U,
                "valid startup resume state retained hidden work");
    printf("launcher profile benchmark scenario=valid-resume-checkpoint "
           "syscalls=%lu filesystem_ops=%lu diagnostic_writes=%lu\n",
           (unsigned long)bird_profile.syscalls,
           (unsigned long)bird_profile.filesystem_ops,
           (unsigned long)bird_profile.diagnostic_writes);
#endif

    memset(&work, 0, sizeof(work));
    work.task = STARTUP_TASK_CHECKPOINT;
    work.resume_loaded = 0;
    reset_fake_file(FAKE_FD, 0, 0);
#ifdef BIRD_PROFILE
    bird_profile_reset();
#endif
    service_startup_work_step(&work);
    ok &= check(work.task == STARTUP_TASK_POWER_ANCHOR &&
                    fake_create_calls == 1U && fake_checkpoint_calls == 1U &&
                    fake_unlink_calls == 0U,
                "invalid startup resume state lost its deferred repair");
#ifdef BIRD_PROFILE
    ok &= check(bird_profile.syscalls > 0U &&
                    bird_profile.filesystem_ops == 1U &&
                    bird_profile.diagnostic_writes == 0U,
                "invalid startup resume repair lost measurable work");
    printf("launcher profile benchmark scenario=invalid-resume-repair "
           "syscalls=%lu filesystem_ops=%lu diagnostic_writes=%lu\n",
           (unsigned long)bird_profile.syscalls,
           (unsigned long)bird_profile.filesystem_ops,
           (unsigned long)bird_profile.diagnostic_writes);
#endif

    setup_test_framebuffer(1U, fake_framebuffer);
    reset_fake_file(-ENOENT, 0, 0);
    work.resume_loaded = 1;
    work.frame_recovery = FRAME_RECOVERY_CANDIDATE;
    prepare_startup_resume(&work, &state, STORAGE_READY_SIGNAL[0]);
    ok &= check(!work.resume_loaded && work.frame_recovery == FRAME_RECOVERY_NONE &&
                    /* One open: the start archive's note of Home. */
                    fake_open_calls == (STORAGE_READY_SIGNAL[0] ? 1U : 0U),
                "fresh boot probed a previous launcher's checkpoints");
    prepare_startup_resume(&work, &state, 0);
    ok &= check(!work.resume_loaded && work.frame_recovery == FRAME_RECOVERY_NONE &&
                    fake_open_calls == (STORAGE_READY_SIGNAL[0] ? 2U : 1U),
                "missing authoritative checkpoint did not skip the snapshot");
    setup_main_view();
    clear_favorites();
    favorites_loaded = 1;
    set_favorite(0U, 1);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_startup_base();
    ok &= check(framebuffer_pixel(10U, 10U) == color(10U, 14U, 20U) &&
                    framebuffer_pixel(MENU_TOP_BAR_X, MENU_TOP_BAR_Y) ==
                        color(239U, 226U, 217U) &&
                    framebuffer_pixel(SIDEBAR_X, SIDEBAR_Y) ==
                        color(239U, 226U, 217U) &&
                    framebuffer_pixel(MENU_ROW_LEFT,
                                      MENU_MAIN_ROW_START_Y) ==
                        color(36U, 10U, 18U) &&
                    framebuffer_pixel(MENU_FRAME_X, MENU_FOOTER_Y) ==
                        color(10U, 14U, 20U),
                "Phase 5A fallback exposed interactive menu pixels");
#if defined(BIRD_STATIC_BASE_PATH) && defined(BIRD_TEST_BOOT_FRAME_XRGB) && \
    defined(BIRD_TEST_STATIC_BASE_XRGB)
    ok &= check(load_boot_frame_fixture(fake_framebuffer_reference),
                "full-frame XRGB fixture was unavailable");
    ok &= check(load_static_base_fixture(),
                "packed static-base XRGB fixture was unavailable");
    ok &= check(
        buffer_region_is_color(fake_framebuffer_reference,
                               MENU_TOP_BAR_X, MENU_TOP_BAR_Y,
                               MENU_TOP_BAR_WIDTH, MENU_TOP_BAR_H, 0U) &&
            buffer_region_is_color(fake_framebuffer_reference,
                                   SIDEBAR_X, SIDEBAR_Y,
                                   MENU_CONTENT_RIGHT - SIDEBAR_X,
                                   MENU_CONTENT_H, 0U) &&
            buffer_region_is_color(fake_framebuffer_reference,
                                   SIDEBAR_X + 3,
                                   MENU_CONTENT_Y + MENU_CONTENT_H,
                                   MENU_FRAME_RIGHT - (SIDEBAR_X + 3),
                                   3U, 0U),
        "native XRGB base retained pixels hidden by opaque launcher chrome");
    static_base = fake_static_base;
    /* Rows alternate between 8- and 16-byte source alignment. Check both
     * sides of the block boundary and every destination alignment. */
    for (u32 x = 4U; x < 8U; x++) {
        static const u32 widths[] = {79U, 80U, 81U, 159U, 160U, 163U};
        for (u32 i = 0; i < sizeof(widths) / sizeof(widths[0]); i++) {
            u8 expected[4U * RG34XX_FB_STRIDE];
            const u32 stride = 664U;
            memset(expected, 0x5a, sizeof(expected));
            memset(fake_framebuffer, 0x5a, sizeof(expected));
            for (u32 row = 0; row < 2U; row++)
                memcpy(expected + (row + 1U) * RG34XX_FB_STRIDE + x * 4U,
                       fake_static_base + 8U + row * stride, widths[i] * 4U);
            copy_static_base_region(x, 1U, widths[i], 2U, 8U, stride);
            ok &= check(memcmp(fake_framebuffer, expected, sizeof(expected)) == 0,
                        "packed background copy crossed a row or included padding");
        }
    }
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_RECOVERY);
    draw_startup_base();
#ifdef BIRD_PROFILE
    printf("launcher profile benchmark scenario=native-startup-base "
           "physical_bytes=%lu\n",
           (unsigned long)bird_profile.current_physical_bytes);
    ok &= check(bird_profile.current_physical_bytes == RG34XX_FB_BYTES,
                "native startup base must write exactly one page");
#endif
    ok &= check(
        framebuffer_regions_equal(fake_framebuffer,
                                  fake_framebuffer_reference,
                                  0U, 0U, RG34XX_FB_WIDTH, 36U) &&
            framebuffer_regions_equal(fake_framebuffer,
                                      fake_framebuffer_reference,
                                      0U, 395U, RG34XX_FB_WIDTH,
                                      RG34XX_FB_HEIGHT - 395U) &&
            framebuffer_region_is_color(MENU_TOP_BAR_X, MENU_TOP_BAR_Y,
                                        MENU_TOP_BAR_WIDTH, MENU_TOP_BAR_H,
                                        color(239U, 226U, 217U)) &&
            framebuffer_region_is_color(SIDEBAR_X, SIDEBAR_Y,
                                        SIDEBAR_WIDTH, MENU_CONTENT_H,
                                        color(239U, 226U, 217U)) &&
            framebuffer_region_is_color(MENU_LEFT, MENU_CONTENT_Y,
                                        MENU_DIVIDER_WIDTH, MENU_CONTENT_H,
                                        color(55U, 18U, 29U)) &&
            framebuffer_region_is_color(MENU_LEFT + MENU_DIVIDER_WIDTH,
                                        MENU_CONTENT_Y,
                                        MENU_CONTENT_WIDTH - MENU_DIVIDER_WIDTH,
                                        MENU_CONTENT_H,
                                        color(36U, 10U, 18U)),
        "final-root recovery did not compose packed native base and chrome");
    static_base = 0;
    memcpy(fake_framebuffer_reference, fake_framebuffer, RG34XX_FB_BYTES);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_startup_base();
    ok &= check(
        framebuffer_regions_equal(fake_framebuffer,
                                  fake_framebuffer_reference,
                                  MENU_TOP_BAR_X, MENU_TOP_BAR_Y,
                                  MENU_TOP_BAR_WIDTH, MENU_TOP_BAR_H) &&
            framebuffer_regions_equal(fake_framebuffer,
                                      fake_framebuffer_reference,
                                      SIDEBAR_X, SIDEBAR_Y,
                                      SIDEBAR_WIDTH, MENU_CONTENT_H) &&
            framebuffer_regions_equal(fake_framebuffer,
                                      fake_framebuffer_reference,
                                      MENU_LEFT, MENU_CONTENT_Y,
                                      MENU_DIVIDER_WIDTH, MENU_CONTENT_H) &&
            framebuffer_regions_equal(fake_framebuffer,
                                      fake_framebuffer_reference,
                                      MENU_ROW_LEFT, MENU_CONTENT_Y,
                                      MENU_ROW_WIDTH, MENU_CONTENT_H) &&
            framebuffer_regions_equal(fake_framebuffer,
                                      fake_framebuffer_reference,
                                      SIDEBAR_X + 3,
                                      MENU_CONTENT_Y + MENU_CONTENT_H,
                                      MENU_FRAME_RIGHT - (SIDEBAR_X + 3),
                                      3U),
        "fallback and generated static chrome are not byte-identical");
#endif
#ifdef BIRD_REUSE_UBOOT_FRAME
#ifdef BIRD_TEST_BOOT_FRAME_XRGB
    ok &= check(load_boot_frame_fixture(fake_framebuffer_reference),
                "generated U-Boot XRGB fixture was unavailable");
#ifdef BIRD_TEST_STATIC_BASE_XRGB
    ok &= check(load_static_base_fixture(),
                "generated packed static-base fixture was unavailable");
    static_base = fake_static_base;
    draw_startup_base();
    static_base = 0;
#else
#error "boot-frame host test requires the packed static-base fixture"
#endif
#endif
    ok &= check(inherited_boot_frame_matches(),
                "manifest-matched generated boot frame was not reusable");
    fake_framebuffer[3U] ^= 0xffU;
    ok &= check(inherited_boot_frame_matches(),
                "unused X byte rejected a visibly identical boot frame");
    fake_framebuffer[3U] ^= 0xffU;
    fake_framebuffer[0U] ^= 1U;
    ok &= check(!inherited_boot_frame_matches(),
                "changed visible boot pixel passed inherited-frame matching");
    fake_framebuffer[0U] ^= 1U;

    /* A verified-reuse production build intentionally has no early static
     * asset. Known-good view changes must preserve the inherited backdrop
     * outside the fixed opaque launcher chrome. */
    {
        u32 inherited_backdrop = framebuffer_pixel(10U, 10U);
        setup_main_view();
        selected_status = "DIRECT FRAMEBUFFER READY";
        draw_startup_menu_overlay(1);
        ok &= check(footer_background_captured,
                    "inherited footer was lost before the overlay");
        open_test_page(MENU_NODE_PLAY, 0U);
        selected_status = "PLAY SYSTEMS READY";
        draw_interactive_screen();
        ok &= check(inherited_backdrop != color(10U, 14U, 20U) &&
                        framebuffer_pixel(10U, 10U) == inherited_backdrop,
                    "verified-reuse view change erased the inherited backdrop");
    }
#endif

    selected_status = "STARTING GAME";
    charging_state = 0;
    battery_percent = 77;
    setup_test_framebuffer(1U, fake_framebuffer_reference);
    memset(fake_framebuffer_reference, 0x5a, RG34XX_FB_BYTES);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_startup_base();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_startup_menu_overlay(0);
    ok &= check(!footer_background_captured,
                "a freshly drawn base was read back from the display");
    ok &= check(framebuffer_visible_rgb_equal(fake_framebuffer,
                                               fake_framebuffer_reference),
                "startup-base overlay diverged from the full interactive frame");
    view = VIEW_SYSTEMS;
    selection = 0U;
    selected_status = "CATALOG READY FROM FIRMWARE";
    setup_test_framebuffer(1U, fake_framebuffer_reference);
    memset(fake_framebuffer_reference, 0x5a, RG34XX_FB_BYTES);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_startup_base();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_startup_menu_overlay(0);
    ok &= check(framebuffer_visible_rgb_equal(fake_framebuffer,
                                               fake_framebuffer_reference),
                "non-main startup overlay left stale U-Boot header pixels");
    setup_main_view();
    selected_status = "STARTING GAME";
    charging_state = 0;
    battery_percent = 77;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    charging_state = 1;
    battery_percent = 88;
    ok &= check(capture_frame_resume_state(&state) == 0 &&
                    state.charging_state == 0 &&
                    state.battery_percent == 77 &&
                    state.favorite_count == 1U &&
                    bitmap_is_favorite(state.favorites, 0U) &&
                    qualify_frame_resume(&state) == FRAME_RECOVERY_CANDIDATE,
                "consistent displayed state did not qualify for recovery");
    pending_render_invalid = RENDER_INVALID_CONTENT;
    ok &= check(capture_frame_resume_state(&state) < 0,
                "unfinished content redraw qualified for a snapshot");
    pending_render_invalid = 0U;

    /* Neither an identical display nor an unrelated page can qualify
     * a damaged snapshot. Pixel equality is checked after reconstruction. */
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    state.scroll_offset++;
    ok &= check(qualify_frame_resume(&state) != FRAME_RECOVERY_CANDIDATE,
                "changed text position passed snapshot validation");
    state.scroll_offset--;
    state.battery_percent = 78;
    ok &= check(qualify_frame_resume(&state) != FRAME_RECOVERY_CANDIDATE,
                "changed recovery metadata passed frame verification");
    state.battery_percent = 77;
    state.favorites[0] ^= 1U;
    ok &= check(qualify_frame_resume(&state) != FRAME_RECOVERY_CANDIDATE,
                "changed Favorites snapshot passed frame verification");
    state.favorites[0] ^= 1U;
    selection = 1U;
    ok &= check(qualify_frame_resume(&state) != FRAME_RECOVERY_CANDIDATE,
                "changed UI state passed snapshot validation");
    selection = 0U;
    ok &= check(qualify_frame_resume(&state) == FRAME_RECOVERY_CANDIDATE,
                "restored snapshot no longer verified");
    state.catalog_id_b ^= 1U;
    seal_frame_resume_descriptor(&state);
    ok &= check(qualify_frame_resume(&state) == FRAME_RECOVERY_MISMATCH,
                "different catalogue with the same UI tag qualified");
    state.catalog_id_b ^= 1U;
    state.favorite_count++;
    seal_frame_resume_descriptor(&state);
    ok &= check(qualify_frame_resume(&state) == FRAME_RECOVERY_MISMATCH,
                "inconsistent Favorites count qualified");
    state.favorite_count--;
    seal_frame_resume_descriptor(&state);
    state.descriptor_hash_a ^= 1U;
#ifdef BIRD_PROFILE
    bird_profile_reset();
#endif
    reset_fake_file(FAKE_FD, 0, -EAGAIN);
    fake_payload = (const char *)&state;
    fake_payload_bytes = frame_resume_bytes();
    ok &= check(read_frame_resume_candidate(&state) ==
                        FRAME_RECOVERY_INVALID &&
                    !frame_recovery_snapshot_restored,
                "corrupt frame descriptor digest passed the read boundary");
#ifdef BIRD_PROFILE
    ok &= check(
        bird_profile.frame_fingerprint_physical_bytes_read == 0U &&
            bird_profile.frame_fingerprint_visible_bytes_compared == 0U &&
            bird_profile.frame_fingerprint_pages_read == 0U,
        "corrupt frame descriptor scanned the framebuffer");
#endif
    state.descriptor_hash_a ^= 1U;
    state.version--;
    ok &= check(qualify_frame_resume(&state) != FRAME_RECOVERY_CANDIDATE,
                "old frame descriptor version qualified for recovery");
#ifdef BIRD_PROFILE
    bird_profile_reset();
#endif
    reset_fake_file(FAKE_FD, 0, -EAGAIN);
    fake_payload = (const char *)&state;
    fake_payload_bytes = frame_resume_bytes();
    ok &= check(read_frame_resume_candidate(&state) ==
                        FRAME_RECOVERY_INVALID,
                "old frame descriptor version passed the read boundary");
    state.version = FRAME_RESUME_VERSION;
    reset_fake_file(FAKE_FD, 0, -EAGAIN);
    fake_payload = (const char *)&state;
    fake_payload_bytes = frame_resume_bytes() - 1U;
    ok &= check(read_frame_resume_candidate(&state) ==
                        FRAME_RECOVERY_INVALID,
                "truncated frame descriptor passed the read boundary");
    fake_payload_offset = 0U;
    fake_payload_bytes = frame_resume_bytes() + 1U;
    ok &= check(read_frame_resume_candidate(&state) == FRAME_RECOVERY_INVALID,
                "extended frame descriptor passed the read boundary");
#ifdef BIRD_PROFILE
    ok &= check(
        bird_profile.frame_fingerprint_physical_bytes_read == 0U &&
            bird_profile.frame_fingerprint_visible_bytes_compared == 0U &&
            bird_profile.frame_fingerprint_pages_read == 0U,
        "invalid frame descriptor scanned the framebuffer");
#endif

    reset_fake_file(FAKE_FD, 0, -EAGAIN);
    fake_payload = (const char *)&state;
    fake_payload_bytes = frame_resume_bytes();
    input_fd = -1;
#ifdef BIRD_PROFILE
    bird_profile_reset();
#endif
    candidate = read_frame_resume_candidate(&state);
    ok &= check(candidate == FRAME_RECOVERY_CANDIDATE &&
                    restore_frame_resume_candidate(&state) ==
                        FRAME_RECOVERY_MISMATCH,
                "return state was applied before input opened");
#ifdef BIRD_PROFILE
    ok &= check(bird_profile.frame_fingerprint_physical_bytes_read == 0U &&
                    bird_profile.frame_fingerprint_visible_bytes_compared ==
                        0U &&
                    bird_profile.frame_fingerprint_pages_read == 0U,
                "pre-input return path scanned framebuffer bytes");
#endif
    input_fd = FAKE_FD;
    charging_state = -1;
    battery_percent = -1;
    displayed_charging_state = -1;
    displayed_battery_percent = -1;
    clear_favorites();
    favorites_loaded = 0;
    fake_payload_offset = 0U;
    ok &= check(inspect_frame_resume() == FRAME_RECOVERY_REBUILT &&
                    charging_state == 0 && battery_percent == 77 &&
                    displayed_charging_state == 0 &&
                    displayed_battery_percent == 77 &&
                    favorites_loaded && favorite_count == 1U &&
                    is_favorite(0U),
                "published frame descriptor did not restore volatile display state");
#ifdef BIRD_PROFILE
    ok &= check(bird_profile.frame_fingerprint_physical_bytes_read == 0U &&
                    bird_profile.frame_fingerprint_visible_bytes_compared == 0U &&
                    bird_profile.frame_fingerprint_pages_read == 0U,
                "return read the previous framebuffer");
    bird_profile_reset();
    load_favorites_and_update_view();
    ok &= check(bird_profile.render[
                        PROFILE_RENDER_FAVORITES_COMPLETION].commits == 0U,
                "matched recovery redundantly completed Favorites");
#endif

    reset_fake_file(FAKE_FD, 0, 0);
    begin_fake_file_write_capture();
    ok &= check(publish_frame_resume() == 0 &&
                    fake_write_capture_bytes == frame_resume_bytes() &&
                    fake_write_capture_bytes < sizeof(state) &&
                    fake_create_calls == 1U && fake_rename_calls == 1U &&
                    (strcmp(fake_rename_old_path, FRAME_RESUME_TEMP) == 0 ||
                     strcmp(fake_rename_old_path,
                            "bird-launcher-frame-resume.tmp") == 0) &&
                    (strcmp(fake_rename_new_path, FRAME_RESUME_PATH) == 0 ||
                     strcmp(fake_rename_new_path,
                            "bird-launcher-frame-resume") == 0),
                "frame recovery descriptor was not atomically published");
    end_fake_file_write_capture();
    memset(&state, 0xa5, sizeof(state));
    reset_fake_file(FAKE_FD, 0, -EAGAIN);
    fake_payload = fake_write_capture;
    fake_payload_bytes = frame_resume_bytes();
    ok &= check(read_frame_resume_candidate(&state) == FRAME_RECOVERY_CANDIDATE,
                "published snapshot did not round trip");

    /* The entire prior display, including every X byte, can be damaged.
     * Use an unrelated scratch fill to catch gaps in the composition. */
    memset(fake_framebuffer, 0x3c, RG34XX_FB_BYTES);
    memset(return_strip, 0x5a, sizeof(return_strip));
    selected_status = "RETURNED TO PREVIOUS SCREEN";
    setup_test_framebuffer(1U, fake_framebuffer);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_RECOVERY);
    draw_recovery_update();
    ok &= check(fb == fake_framebuffer,
                "rebuild retained ownership of scratch instead of the display");
    setup_test_framebuffer(1U, fake_framebuffer_reference);
    setup_main_view();
    selected_status = "RETURNED TO PREVIOUS SCREEN";
    charging_state = 0;
    battery_percent = 77;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    ok &= check(memcmp(fake_framebuffer, fake_framebuffer_reference,
                       RG34XX_FB_BYTES) == 0,
                "reconstructed menu differs from a full render");

    setup_test_framebuffer(2U, fake_framebuffer);
#ifdef BIRD_PROFILE
    bird_profile_reset();
#endif
    ok &= check(capture_frame_resume_state(&state) < 0 &&
                    inspect_frame_resume() == FRAME_RECOVERY_UNSUPPORTED,
                "diagnostic framebuffer entered strip recovery");
#ifdef BIRD_PROFILE
    ok &= check(
        bird_profile.frame_fingerprint_physical_bytes_read == 0U &&
            bird_profile.frame_fingerprint_visible_bytes_compared == 0U &&
            bird_profile.frame_fingerprint_pages_read == 0U,
        "diagnostic framebuffer scanned the exact-path fingerprint");
#endif

    /* Restore the exact Favorites and power snapshot before publishing.
     * A long selected row must keep its displayed scroll position. */
    setup_test_framebuffer(1U, fake_framebuffer);
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    selected_status = "STARTING GAME";
    clear_favorites();
    favorites_loaded = 1;
    set_favorite(catalog_system_first(0U), 1);
    charging_state = 0;
    battery_percent = 77;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    ok &= check(capture_frame_resume_state(&fallback_state) == 0,
                "favorite fallback descriptor was not captured");
    fake_framebuffer[10U * RG34XX_FB_STRIDE + 10U * 4U] ^= 1U;
    fake_framebuffer[120U * RG34XX_FB_STRIDE + 10U * 4U] ^= 1U;
    fake_framebuffer[450U * RG34XX_FB_STRIDE + 10U * 4U] ^= 1U;
    clear_favorites();
    favorites_loaded = 0;
    charging_state = -1;
    battery_percent = -1;
    displayed_charging_state = -1;
    displayed_battery_percent = -1;
    frame_recovery_snapshot_restored = 0;
    input_fd = FAKE_FD;
    ok &= check(qualify_frame_resume(&fallback_state) == FRAME_RECOVERY_CANDIDATE &&
                    restore_frame_resume_candidate(&fallback_state) ==
                        FRAME_RECOVERY_REBUILT &&
                    frame_recovery_snapshot_restored && favorites_loaded &&
                    favorite_count == 1U &&
                    is_favorite(catalog_system_first(0U)) &&
                    charging_state == 0 && battery_percent == 77,
                "rebuild discarded the sealed display snapshot");
    BIRD_PROFILE_RENDER(PROFILE_RENDER_RECOVERY);
    draw_recovery_update();
    memcpy(fake_framebuffer_reference, fake_framebuffer, RG34XX_FB_BYTES);
    clear_favorites();
    favorites_loaded = 0;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    ok &= check(memcmp(fake_framebuffer, fake_framebuffer_reference,
                       RG34XX_FB_BYTES) != 0,
                "favorite snapshot did not affect fallback pixels");
    favorites_loaded = 1;
    set_favorite(catalog_system_first(0U), 1);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    ok &= check(memcmp(fake_framebuffer, fake_framebuffer_reference,
                       RG34XX_FB_BYTES) == 0,
                "snapshot fallback differs from canonical favorite render");

    reset_selected_text_scroll();
    bind_selected_text_scroll(current_selected_text());
    ok &= check(selected_text_scroll.length > MENU_LIST_TEXT_LIMIT,
                "selected row fixture is too short to scroll");
    selected_text_scroll.offset = 2U;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    memcpy(fake_framebuffer_reference, fake_framebuffer, RG34XX_FB_BYTES);
    ok &= check(capture_frame_resume_state(&state) == 0 &&
                    state.scroll_offset == 2U, "scroll position was not captured");
    reset_selected_text_scroll();
    memset(fake_framebuffer, 0, RG34XX_FB_BYTES);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_RECOVERY);
    restore_frame_resume_snapshot(&state);
    draw_recovery_update();
    ok &= check(selected_text_scroll.offset == 2U &&
                    memcmp(fake_framebuffer, fake_framebuffer_reference,
                           RG34XX_FB_BYTES) == 0,
                "scrolled selection moved during menu reconstruction");
    reset_selected_text_scroll();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_RECOVERY);
    restore_selected_text_scroll(~0U);
    draw_recovery_update();
    ok &= check(!selected_text_scroll.offset, "oversize scroll offset was used");
    ok &= check(!fake_drop_calls, "discarded pages before deferred cleanup");
    work.task = STARTUP_TASK_FRAME_CLEANUP;
    work.frame_recovery = FRAME_RECOVERY_REBUILT;
#ifdef BIRD_TEST_STATIC_BASE_XRGB
    static_base = fake_static_base;
#endif
    service_startup_work_step(&work);
    ok &= check(!fake_drop_invalid && fake_drop_calls > 0U &&
                    work.task == STARTUP_TASK_DONE && fb == fake_framebuffer,
                "return cleanup lost the menu or touched live pages");
#ifdef BIRD_TEST_STATIC_BASE_XRGB
    /* The mapping is gone. Later full view changes and footer restores
     * must match a launcher that still has the artwork. */
    ok &= check(fake_drop_calls == 1U && !static_base &&
                    footer_background_captured,
                "the wallpaper stayed mapped after startup");
    footer_background_captured = 0;
    static_base = fake_static_base;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    open_test_page(MENU_NODE_HOME, 0U);
    draw_screen();
    release_static_base();
    ok &= check(!static_base, "the wallpaper was not released");
    for (u32 step = 0; step < 3U; step++) {
        open_test_view(step == 1U ? VIEW_GAMES : VIEW_MENU);
        pending_launch.kind = step == 1U ? PENDING_LAUNCH_GAME
                                         : PENDING_LAUNCH_NONE;
        pending_launch.index = 0U;
        pending_render_invalid = RENDER_INVALID_PENDING_STATUS;
        BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
        draw_interactive_screen();
        memcpy(fake_framebuffer_reference, fake_framebuffer, RG34XX_FB_BYTES);
        static_base = fake_static_base;
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
        draw_screen();
        static_base = 0;
        ok &= check(memcmp(fake_framebuffer, fake_framebuffer_reference,
                           RG34XX_FB_BYTES) == 0,
                    "a view change lost backdrop after the release");
    }
    /* A card that can't read the artwork: the same menu as without the file,
     * and no access to the mapping. */
    open_test_page(MENU_NODE_HOME, 0U);
    footer_background_captured = 0;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    memcpy(fake_framebuffer_reference, fake_framebuffer, RG34XX_FB_BYTES);
    fake_populate_result = -EIO_LINUX;
    for (u32 step = 0; step < 2U; step++) {
        footer_background_captured = 0;
        static_base = fake_static_base;
        static_base_read = 0U;
        fake_populate_calls = 0U;
        if (step) release_static_base();
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
        draw_screen();
        ok &= check(!static_base && fake_populate_calls == 1U &&
                        memcmp(fake_framebuffer, fake_framebuffer_reference,
                               RG34XX_FB_BYTES) == 0,
                    "an unreadable wallpaper was used");
    }
    fake_populate_result = 0;
    footer_background_captured = 0;
#endif
    reset_selected_text_scroll();
    input_fd = -1;
    return ok;
}

static int run_phase6_background_tests(void) {
    static const char unrelated_event[] =
        "change@/devices/virtual/input/input0\0SUBSYSTEM=input\0";
    static const char relevant_event_a[] =
        "change@/devices/platform/battery\0ACTION=change\0"
        "SUBSYSTEM=power_supply\0";
    static const char relevant_event_b[] =
        "change@/devices/platform/charger\0ACTION=change\0"
        "SUBSYSTEM=power_supply\0";
    static const char charging_value[] = "Charging\n";
    static const char percent_value[] = "75\n";
    struct navigation_batch cancel_batch;
    struct input_event cancel_event;
    struct fake_read_step read_steps[16];
    long storage_opens[4];
    char oversized_unrelated[2048];
    unsigned reads_before;
    unsigned index;
    int post_action;
    int ok = 1;

    /* No-op work does not read the clock. Unfinished startup and an initial
     * acquisition request an immediate input sample without reading it either. */
    fake_now_ms = 0;
    fake_clock_calls = 0;
    storage_ready = 1;
    favorites_loaded = 1;
    recent_loaded = 1;
    finished_read = 1;
    shelf_known = 1U;
    storage_signal_fd = -1;
    storage_signal_disabled = 0;
    storage_probe_attempted = 1;
    power_event_fd = -1;
    power_event_disabled = 1;
    next_power_event_retry = 0;
    ok &= check(idle_background_poll_timeout(1U, 77U) == 77U &&
                    fake_clock_calls == 0U,
                "idle background timeout caused a clock read unnecessarily");
    ok &= check(idle_background_poll_timeout(0U, 77U) == 0U &&
                    fake_clock_calls == 0U,
                "unfinished startup did not request an immediate input sample");
    shelf_known = 0U;
    beside = BESIDE_SLIDING;
    ok &= check(idle_background_poll_timeout(1U, (u64)-1) == (u64)-1,
                "waiting background work spun the menu during a slide");
    beside = BESIDE_OPEN;
    ok &= check(idle_background_poll_timeout(1U, (u64)-1) == 0U,
                "background work that waited for a slide was not taken up");
    beside = BESIDE_CLOSED;
    shelf_known = 1U;
    power_event_disabled = 0;
    next_power_event_retry = 0;
    ok &= check(idle_background_poll_timeout(1U, (u64)-1) == 0U &&
                    fake_clock_calls == 0U,
                "initial background acquisition read the clock");

    /* Power retry deadline is deferred until interactive startup and should
     * convert to a minimum timeout via the shared background timeout helper. */
    fake_now_ms = 1000;
    fake_clock_calls = 0;
    power_event_fd = -1;
    power_event_disabled = 0;
    next_power_event_retry = 2200;
    power_event_retry_count = 0;
    ok &= check(idle_background_poll_timeout(1U, (u64)-1) == 1200U &&
                    fake_clock_calls == 1U,
                "idle background timeout did not use the bounded power retry");
    fake_clock_calls = 0;
    ok &= check(idle_background_poll_timeout(1U, 0U) == 0U &&
                    fake_clock_calls == 0U,
                "already-immediate input sample read a retry clock");

    /* Favorites and power share one current-time sample when both retry
     * deadlines are still in the future. */
    storage_ready = 1;
    favorites_loaded = 0;
    next_favorites_retry = 2000U;
    power_event_fd = -1;
    power_event_disabled = 0;
    next_power_event_retry = 2200U;
    fake_clock_calls = 0;
    ok &= check(!service_idle_background_after_input(1, 0, 0, 0, 0) &&
                    fake_clock_calls == 1U,
                "background retry checks did not share one clock sample");

    /* Simultaneous storage and power failures consume only the storage slot.
     * Power remains untouched until a new input sample. */
    reset_storage_handoff_state();
    storage_ready = 1;
    favorites_loaded = 1;
    storage_signal_fd = FAKE_FD;
    storage_signal_disabled = 0;
    storage_probe_attempted = 1;
    power_event_fd = 42;
    power_event_disabled = 0;
    power_event_retry_count = 0;
    next_power_event_retry = 0;
    pending_launch.kind = PENDING_LAUNCH_NONE;
    reset_fake_file(FAKE_FD, 0, -EAGAIN);
    fake_close_calls = 0U;
    post_action = ACTION_NONE;
    ok &= check(service_post_input_work(
                    1, POLLHUP, 1, POLLHUP, 1,
                    &post_action, -EAGAIN, 0) &&
                storage_signal_disabled && storage_signal_fd == -1 &&
                power_event_fd == 42 && fake_close_calls == 1U &&
                post_action == ACTION_NONE,
                "one background slot handled more than storage");
    ok &= check(service_post_input_work(
                    1, 0, 0, POLLHUP, 1,
                    &post_action, -EAGAIN, 0) &&
                power_event_fd == -1 && fake_close_calls == 2U &&
                post_action == ACTION_NONE,
                "next clean sample did not advance exactly one power unit");

    /* Exit, failed drains and reconnects suppress post-input background work. */
    storage_ready = 1;
    favorites_loaded = 1;
    storage_signal_fd = FAKE_FD;
    storage_signal_disabled = 0;
    power_event_fd = 42;
    power_event_disabled = 0;
    reset_fake_file(FAKE_FD, 0, 0);
    fake_close_calls = 0U;
    post_action = ACTION_SHUTDOWN;
    ok &= check(!service_post_input_work(
                    1, POLLHUP, 1, POLLHUP, 1,
                    &post_action, -EAGAIN, 0),
                "post-input background crossed an exit action");
    post_action = ACTION_NONE;
    ok &= check(!service_post_input_work(
                    1, POLLHUP, 1, POLLHUP, 1,
                    &post_action, -EIO_LINUX, 0),
                "post-input background crossed a failed input drain");
    ok &= check(!service_post_input_work(
                    1, POLLHUP, 1, POLLHUP, 1,
                    &post_action, -EAGAIN, 1) &&
                    storage_signal_fd == FAKE_FD &&
                    !storage_signal_disabled && power_event_fd == 42 &&
                    fake_close_calls == 0U,
                "post-input background crossed an exit or invalid input drain");
    pending_launch.kind = PENDING_LAUNCH_NONE;

    /* A storage-ready pending intent is foreground work. It dispatches after
     * the clean input drain and before a simultaneously readable power fd can
     * consume any event or open either power-supply attribute. */
    runtime_dir_fd = FAKE_FD;
    input_dir_fd = FAKE_FD;
    power_dir_fd = FAKE_FD;
    storage_dir_fd = FAKE_FD;
    config_dir_fd = FAKE_FD;
    storage_ready = 1;
    favorites_loaded = 1;
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    pending_launch.kind = PENDING_LAUNCH_GAME;
    pending_launch.index = 0U;
    pending_launch.active_index = 0U;
    power_event_fd = 42;
    power_event_disabled = 0;
    reset_fake_file(FAKE_FD, 0, -EAGAIN);
    post_action = ACTION_NONE;
    ok &= check(service_post_input_work(
                    1, 0, 0, POLLIN, 1, &post_action, -EAGAIN, 0) &&
                    post_action == ACTION_LAUNCH &&
                    pending_launch.kind == PENDING_LAUNCH_NONE &&
                    fake_read_count_for_fd(42) == 0U &&
                    !fake_opened_path("status") &&
                    !fake_opened_path("capacity") &&
                    fake_opened_path("bird-launch-request"),
                "ready pending launch was starved by a readable power fd");

    /* Browsing is independent of the queued identity. The just-finished
     * movement retains the exact request, and the same post-input scheduler
     * dispatches it before the readable power descriptor. */
    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    clear_favorites();
    favorites_loaded = 1;
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    selected_status = "GAME QUEUED // STORAGE MOUNTING";
    charging_state = 0;
    battery_percent = 50;
    storage_ready = 1;
    pending_launch.kind = PENDING_LAUNCH_GAME;
    pending_launch.index = 0U;
    pending_launch.active_index = 0U;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    reset_navigation_batch(&cancel_batch);
    cancel_event.sec = 0;
    cancel_event.usec = 0;
    cancel_event.type = EV_KEY;
    cancel_event.code = BTN_DPAD_DOWN;
    cancel_event.value = 1;
    (void)handle_batched_input_event(&cancel_batch, &cancel_event);
    finish_navigation_batch(&cancel_batch);
    read_steps[0].result = (long)sizeof(unrelated_event) - 1L;
    read_steps[0].payload = unrelated_event;
    read_steps[1].result = -EAGAIN;
    read_steps[1].payload = 0;
    power_event_fd = 42;
    reset_fake_file(FAKE_FD, 0, -EAGAIN);
    set_fake_read_script(read_steps, 2U);
    post_action = ACTION_NONE;
    ok &= check(pending_launch.kind == PENDING_LAUNCH_GAME &&
                    pending_launch.index == 0U &&
                    service_post_input_work(
                        1, 0, 0, POLLIN, 1, &post_action, -EAGAIN, 0) &&
                    post_action == ACTION_LAUNCH &&
                    pending_launch.kind == PENDING_LAUNCH_NONE &&
                    fake_read_count_for_fd(42) == 0U &&
                    fake_opened_path("bird-launch-request"),
                "completed navigation did not retain and dispatch its queue");

    /* The one-shot storage FIFO consumes no more than one read attempt in a
     * background slot. A positive edge still enters the existing exact
     * acquisition path immediately. */
    reset_storage_handoff_state();
    storage_signal_fd = 42;
    reset_fake_file(FAKE_FD, "ready\n", -EAGAIN);
    storage_opens[0] = FAKE_FD;
    storage_opens[1] = FAKE_FD;
    storage_opens[2] = FAKE_FD;
    storage_opens[3] = FAKE_FD;
    set_fake_open_script(storage_opens, 4U);
    ok &= check(service_storage_poll_event(POLLIN, 1) && storage_ready &&
                    storage_handoff_signaled &&
                    fake_read_count_for_fd(42) <= 1U,
                "storage FIFO read was unbounded or missed its positive edge");

    reset_storage_handoff_state();
    storage_signal_fd = 42;
    reset_fake_file(FAKE_FD, 0, -EINTR);
    ok &= check(service_storage_poll_event(POLLIN, 1) &&
                    fake_read_count_for_fd(42) <= 1U &&
                    storage_signal_fd == 42 && !storage_handoff_signaled &&
                    !storage_signal_disabled,
                "interrupted storage FIFO read retried within one slot");

    /* A large unrelated record followed by an unrelated storm yields after
     * the fixed read budget without touching sysfs. The unread tail advances
     * when a later clean input sample grants another background slot. */
    storage_ready = 1;
    favorites_loaded = 1;
    memset(oversized_unrelated, 'x', sizeof(oversized_unrelated));
    for (index = 0U; index < 10U; index++) {
        read_steps[index].result = index == 0U
                                       ? (long)sizeof(oversized_unrelated)
                                       : (long)sizeof(unrelated_event) - 1L;
        read_steps[index].payload = index == 0U
                                        ? oversized_unrelated
                                        : unrelated_event;
    }
    power_event_fd = 42;
    power_event_disabled = 0;
    reset_fake_file(FAKE_FD, 0, -EAGAIN);
    set_fake_read_script(read_steps, 10U);
    ok &= check(service_power_poll_event(POLLIN, 1) &&
                    fake_read_count_for_fd(42) <= POWER_EVENT_READ_BUDGET &&
                    fake_read_script_index == POWER_EVENT_READ_BUDGET &&
                    fake_open_calls == 0U && power_event_fd == 42,
                "unrelated power storm exceeded its slot or read sysfs");
    reads_before = fake_read_count_for_fd(42);
    ok &= check(service_power_poll_event(POLLIN, 1) &&
                    fake_read_script_index == 10U &&
                    fake_read_count_for_fd(42) > reads_before &&
                    fake_read_count_for_fd(42) - reads_before <=
                        POWER_EVENT_READ_BUDGET &&
                    fake_open_calls == 0U,
                "later power slot did not advance the unread storm tail");

    /* EINTR consumes the same finite budget. A signal storm therefore cannot
     * keep input from being sampled again. */
    for (index = 0U; index < 12U; index++) {
        read_steps[index].result = -EINTR;
        read_steps[index].payload = 0;
    }
    power_event_fd = 42;
    reset_fake_file(FAKE_FD, 0, -EAGAIN);
    set_fake_read_script(read_steps, 12U);
    ok &= check(service_power_poll_event(POLLIN, 1) &&
                    fake_read_count_for_fd(42) <= POWER_EVENT_READ_BUDGET &&
                    fake_read_script_index == POWER_EVENT_READ_BUDGET &&
                    fake_open_calls == 0U,
                "power EINTR storm was not bounded by the read budget");
    reads_before = fake_read_count_for_fd(42);
    ok &= check(service_power_poll_event(POLLIN, 1) &&
                    fake_read_script_index == 12U &&
                    fake_read_count_for_fd(42) > reads_before &&
                    fake_read_count_for_fd(42) - reads_before <=
                        POWER_EVENT_READ_BUDGET,
                "power EINTR tail did not progress in a later slot");

    /* Multiple relevant records in one slot are coalesced into one status and
     * capacity snapshot, followed by at most one battery render. */
    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    setup_main_view();
    charging_state = 0;
    battery_percent = 50;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
#ifdef BIRD_PROFILE
    bird_profile_reset();
#endif
    read_steps[0].result = (long)sizeof(relevant_event_a) - 1L;
    read_steps[0].payload = relevant_event_a;
    read_steps[1].result = (long)sizeof(relevant_event_b) - 1L;
    read_steps[1].payload = relevant_event_b;
    read_steps[2].result = -EAGAIN;
    read_steps[2].payload = 0;
    read_steps[3].result = (long)sizeof(charging_value) - 1L;
    read_steps[3].payload = charging_value;
    read_steps[4].result = (long)sizeof(percent_value) - 1L;
    read_steps[4].payload = percent_value;
    power_event_fd = 42;
    power_event_disabled = 0;
    reset_fake_file(FAKE_FD, 0, -EAGAIN);
    set_fake_read_script(read_steps, 5U);
    ok &= check(service_power_poll_event(POLLIN, 1) &&
                    fake_read_count_for_fd(42) <= POWER_EVENT_READ_BUDGET &&
                    /* charging, percent and the Wi-Fi mark */
                    fake_open_calls <= 3U && charging_state == 1 &&
                    battery_percent == 75 && displayed_charging_state == 1 &&
                    displayed_battery_percent == 75,
                "relevant power burst did not coalesce one sysfs snapshot");
#ifdef BIRD_PROFILE
    ok &= check(bird_profile.render[PROFILE_RENDER_BATTERY].commits <= 1U &&
                    bird_profile.render[PROFILE_RENDER_BATTERY].commits == 1U,
                "relevant power burst committed more than one battery render");
#endif
    power_event_fd = -1;
    power_event_disabled = 1;

    return ok;
}

static void setup_full_render_golden(void) {
    /* The storage tests can leave a read error and hence kiosk mode. */
    menu_lock = 0U;
    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    clear_favorites();
    favorites_loaded = 0;
    favorite_count = 0U;
    active_system = 0U;
    active_media_category = 0U;
    media_section = CATALOG_MEDIA_SECTION_LISTEN;
    selection = 0U;
    battery_percent = -1;
    charging_state = -1;
    pending_launch.kind = PENDING_LAUNCH_NONE;
    pending_replacement = PENDING_REPLACEMENT_NONE;
    pending_render_invalid = 0U;
    reset_selected_text_scroll();
}

static int check_full_render_golden(u64 expected, const char *message) {
    u64 actual;
    draw_screen();
    actual = framebuffer_hash();
    if (actual != expected)
        fprintf(stderr, "%s: expected=0x%016llx actual=0x%016llx\n",
                message, (unsigned long long)expected,
                (unsigned long long)actual);
    if (!check(actual == expected, message)) return 0;
    /* Repeat every golden scene after arbitrary damage, with and without
     * the real packed backdrop. Compare all bytes, including strip seams. */
    memcpy(fake_framebuffer_reference, fake_framebuffer, RG34XX_FB_BYTES);
    memset(fake_framebuffer, 0xa5, RG34XX_FB_BYTES);
    draw_recovery_update();
    if (!check(memcmp(fake_framebuffer, fake_framebuffer_reference,
                      RG34XX_FB_BYTES) == 0, message)) return 0;
#ifdef BIRD_TEST_STATIC_BASE_XRGB
    static_base = fake_static_base;
    draw_screen();
    memcpy(fake_framebuffer_reference, fake_framebuffer, RG34XX_FB_BYTES);
    memset(fake_framebuffer, 0x3c, RG34XX_FB_BYTES);
    draw_recovery_update();
    static_base = 0;
    if (!check(memcmp(fake_framebuffer, fake_framebuffer_reference,
                      RG34XX_FB_BYTES) == 0, message)) return 0;
#endif
    return 1;
}

static int run_full_render_golden_tests(void) {
    char breadcrumb[64];
    u32 psp_system = CATALOG_SYSTEM_COUNT;
    u32 index;
    int ok = 1;

    ok &= check(MENU_FRAME_X == (int)RG34XX_FB_WIDTH - MENU_FRAME_RIGHT &&
                    MENU_TOP_BAR_WIDTH == 400 &&
                    MENU_CONTENT_H == 288 &&
                    MENU_TOP_BAR_WIDTH * 100U / MENU_CONTENT_H == 138U,
                "launcher chrome lost its centered MiSTer proportions");
    ok &= check(MENU_LABEL_SCALE == 2 && MENU_ITEM_SCALE_X == 3 &&
                    MENU_ITEM_SCALE_Y == 3,
                "launcher visual contract no longer has exactly two scales");
    ok &= check(MENU_PAGE_ROWS == 9U &&
                    SYSTEM_ROWS == MENU_PAGE_ROWS &&
                    GAME_ROWS == MENU_PAGE_ROWS &&
                    MENU_CONTENT_H == MENU_PAGE_ROWS * MENU_ROW_SPACING &&
                    MENU_ROW_H == MENU_ROW_SPACING,
                "fixed page no longer exactly tiles nine complete rows");
    ok &= check(MENU_MAIN_ROW_START_Y == MENU_CONTENT_Y &&
                    MENU_MAIN_ROW_SPACING == MENU_ROW_SPACING &&
                    MENU_MAIN_ROW_H == MENU_ROW_H &&
                    MENU_MAIN_TEXT_Y_OFFSET == 5,
                "main menu rows are no longer top-justified on the list grid");
    ok &= check(MENU_ROW_LEFT == MENU_LEFT + MENU_DIVIDER_WIDTH &&
                    MENU_ROW_LEFT + MENU_ROW_WIDTH == MENU_FRAME_RIGHT &&
                    MENU_DIVIDER_WIDTH == 10,
                "selection no longer preserves its dark divider and flush right edge");
    ok &= check(MENU_HELP_X_OFFSET == 2 && MENU_HELP_Y == 453 &&
                    MENU_NOTE2_Y == MENU_STATUS_Y + MENU_STATUS_H &&
                    MENU_HELP_Y + MENU_STATUS_H < RG34XX_FB_HEIGHT,
                "two note lines and the legend do not fit below the menu");
    ok &= check(MENU_SIDEBAR_SCALE == 3 &&
                    MENU_SIDEBAR_LETTER_ADVANCE == 20,
                "sidebar label lost its larger, letter-spaced type");
    ok &= check(MENU_BATTERY_TEXT_RIGHT == 552 &&
                    MENU_BATTERY_ICON_MIN_X == 489,
                "battery group lost its balanced top-bar inset");

    setup_full_render_golden();
    open_test_page(MENU_NODE_HOME, 0U);
    selected_status = "DIRECT FRAMEBUFFER READY";
    draw_screen();
    ok &= check(framebuffer_region_is_color(
                        MENU_ROW_LEFT, MENU_CONTENT_Y,
                        MENU_TEXT_X - MENU_ROW_LEFT,
                        MENU_MAIN_ROW_H, color(239U, 226U, 217U)) &&
                    framebuffer_pixel(MENU_FRAME_RIGHT - 1U,
                                      MENU_CONTENT_Y) ==
                        color(239U, 226U, 217U) &&
                    framebuffer_region_is_color(
                        MENU_LEFT, MENU_CONTENT_Y,
                        MENU_DIVIDER_WIDTH, MENU_MAIN_ROW_H,
                        color(55U, 18U, 29U)),
                "main selection gained an arrow, top margin, right margin, or lost its divider");
    ok &= check(framebuffer_pixel(MENU_FRAME_RIGHT - 1U,
                                  MENU_TOP_BAR_Y + 4U) ==
                        color(239U, 226U, 217U) &&
                    framebuffer_pixel(MENU_FRAME_RIGHT,
                                      MENU_TOP_BAR_Y + 4U) ==
                        color(10U, 14U, 20U) &&
                    framebuffer_pixel(MENU_FRAME_X + 4U,
                                      MENU_TOP_BAR_Y + MENU_TOP_BAR_H) ==
                        color(10U, 14U, 20U),
                "top bar regained a right or bottom shadow");
    {
        u64 without_log = framebuffer_hash();
        selected_status = "THIS DIAGNOSTIC MUST NOT BE VISIBLE";
        draw_screen();
        ok &= check(framebuffer_hash() == without_log,
                    "diagnostic status text remained visible in the footer");
    }

    setup_full_render_golden();
    view = VIEW_SYSTEMS;
    selection = MENU_PAGE_ROWS - 1U;
    selected_status = "CATALOG READY FROM FIRMWARE";
    draw_screen();
    ok &= check(framebuffer_region_is_color(
                        MENU_ROW_LEFT,
                        MENU_CONTENT_Y +
                            (MENU_PAGE_ROWS - 1U) * MENU_ROW_SPACING,
                        MENU_TEXT_X - MENU_ROW_LEFT,
                        MENU_ROW_H, color(239U, 226U, 217U)) &&
                    framebuffer_pixel(
                        MENU_FRAME_RIGHT - 1U,
                        MENU_CONTENT_Y + MENU_CONTENT_H - 1U) ==
                        color(239U, 226U, 217U),
                "list selection gained an arrow or left a partial bottom row");

    open_test_page(MENU_NODE_HOME, 0U);
    ok &= check(strcmp(current_sidebar_label(), "HOME") == 0 &&
                    current_breadcrumb(breadcrumb, sizeof(breadcrumb)) == 0U &&
                    breadcrumb[0] == 0,
                "home chrome exposed top text or lost its HOME rail");
    view = VIEW_SYSTEMS;
    ok &= check(strcmp(current_sidebar_label(), "SYSTEMS") == 0 &&
                    current_breadcrumb(breadcrumb, sizeof(breadcrumb)) > 0U &&
                    strcmp(breadcrumb, "PLAY / SYSTEMS") == 0,
                "systems breadcrumb contract changed");
    for (index = 0U; index < CATALOG_SYSTEM_COUNT; index++) {
        if (strcmp(catalog_system_name(index), "PSP") == 0) {
            psp_system = index;
            break;
        }
    }
    view = VIEW_GAMES;
    active_system = psp_system < CATALOG_SYSTEM_COUNT ? psp_system : 0U;
    ok &= check(psp_system < CATALOG_SYSTEM_COUNT &&
                    strcmp(current_sidebar_label(), "PSP") == 0 &&
                    current_breadcrumb(breadcrumb, sizeof(breadcrumb)) > 0U &&
                    strcmp(breadcrumb, "PLAY / SYSTEMS / PSP") == 0,
                "PSP breadcrumb contract changed");

    /* These hashes pin the deliberate Phase 9 fixed-device visual contract
     * with the hardware-measured XRGB8888 unused byte stored as zero. Dirty-
     * versus-full tests separately protect renderer coherence. */
    setup_full_render_golden();
    open_test_page(MENU_NODE_HOME, 0U);
    selected_status = "DIRECT FRAMEBUFFER READY";
    ok &= check_full_render_golden(0x3ad21f9fbb878cccUL,
                                   "Phase 9 main-view pixels changed");

    setup_full_render_golden();
    open_test_page(MENU_NODE_PLAY, 0U);
    selected_status = "PLAY SYSTEMS READY";
    ok &= check_full_render_golden(0xc822867ec20056f4UL,
                                   "Phase 9 Play-view pixels changed");

    setup_full_render_golden();
    view = VIEW_SYSTEMS;
    selected_status = "CATALOG READY FROM FIRMWARE";
    ok &= check_full_render_golden(0x4464a2cdf5d6e1b0UL,
                                   "Phase 9 Systems pixels changed");

    setup_full_render_golden();
    view = VIEW_SYSTEMS;
    selection = SYSTEM_ROWS;
    selected_status = "DIRECT EVDEV INPUT READY";
    ok &= check_full_render_golden(0x5d486107c72207a8UL,
                                   "Phase 9 fixed-page Systems pixels changed");

    setup_full_render_golden();
    view = VIEW_GAMES;
    set_favorite(0U, 1);
    favorites_loaded = 1;
    selected_status = "ROM STORAGE READY";
    ok &= check_full_render_golden(0x8d9516fc4b7d4278UL,
                                   "Phase 9 Games pixels changed");

    setup_full_render_golden();
    view = VIEW_FAVORITES;
    selected_status = "FAVORITES LOAD WITH STORAGE";
    ok &= check_full_render_golden(0xa6c36e81081338b4UL,
                                   "Phase 9 loading-Favorites pixels changed");

    setup_full_render_golden();
    view = VIEW_FAVORITES;
    set_favorite(0U, 1);
    set_favorite(1U, 1);
    favorites_loaded = 1;
    selected_status = "FAVORITES READY";
    ok &= check_full_render_golden(0xe8294c98b3712b5cUL,
                                   "Phase 9 Favorites pixels changed");

    setup_full_render_golden();
    view = VIEW_MEDIA_CATEGORIES;
    selected_status = "AUDIO CATALOG READY FROM FIRMWARE";
    ok &= check_full_render_golden(0x2a454c854d9c04e8UL,
                                   "Phase 9 media-category pixels changed");

    setup_full_render_golden();
    view = VIEW_MEDIA_CATEGORIES;
    media_section = CATALOG_MEDIA_SECTION_READ;
    selected_status = "READING LIBRARY READY FROM FIRMWARE";
    ok &= check(CATALOG_READ_CATEGORY_COUNT == 1U &&
                    catalog_media_category_entry_count(
                        CATALOG_READ_CATEGORY_FIRST) == 5U &&
                    catalog_media_category_launch_kind(
                        CATALOG_READ_CATEGORY_FIRST) ==
                        CATALOG_LAUNCH_KOREADER,
                "embedded Read catalog did not retain five KOReader entries");
    ok &= check_full_render_golden(0xf5e1e873a6e49fa4UL,
                                   "Phase 9 Read-category pixels changed");

    setup_full_render_golden();
    view = VIEW_MEDIA_ENTRIES;
    selected_status = "MEDIA STORAGE READY";
    ok &= check_full_render_golden(0xff4280a7a48274c0UL,
                                   "Phase 9 media-entry pixels changed");

    setup_full_render_golden();
    open_test_page(MENU_NODE_HOME, 0U);
    battery_percent = 100;
    charging_state = 1;
    selected_status = "DIRECT FRAMEBUFFER READY";
    ok &= check_full_render_golden(0x72369ff2f663fbecUL,
                                   "Phase 9 charging pixels changed");

    return ok;
}

static int run_selected_text_scroll_tests(void) {
    const char *long_name;
    u64 cycle_end;
    int ok = 1;

    setup_test_framebuffer(1U, fake_framebuffer);
    setup_main_view();
    fake_now_ms = 1000;
    draw_screen();
    ok &= check(!selected_text_scroll.deadline_ms &&
                    selected_text_scroll_poll_timeout((u64)-1) == (u64)-1,
                "short selection introduced an idle wakeup");

    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    reset_selected_text_scroll();
    long_name = current_selected_text();
    ok &= check(long_name && string_length(long_name) > MENU_LIST_TEXT_LIMIT,
                "scroll fixture no longer overflows the selected row");
    draw_screen();
    memcpy(fake_framebuffer_reference, fake_framebuffer, RG34XX_FB_BYTES);
    {
        struct launcher_palette palette;
        int x = scroll_x + ((int)scroll_letters - 2) * 6 * MENU_ITEM_SCALE_X;
        int y = MENU_CONTENT_Y + 5;
        load_launcher_palette(&palette);
        rectangle(x, y, 12 * MENU_ITEM_SCALE_X, MENU_TEXT_WINDOW_H, palette.selected);
        draw_item_text(x, y, "..", palette.ink);
        ok &= check(framebuffer_regions_equal(
                        fake_framebuffer_reference, fake_framebuffer,
                        x, y, 12 * MENU_ITEM_SCALE_X, MENU_TEXT_WINDOW_H),
                    "a long name did not start with two dots at the right");
    }
    ok &= check(selected_text_scroll.offset == 0U &&
                    selected_text_scroll.deadline_ms == 2800U &&
                    selected_text_scroll_poll_timeout((u64)-1) == 1800U,
                "overflow selection did not arm the 1.8-second delay");
    fake_now_ms = 2799;
    ok &= check(!service_selected_text_scroll() &&
                    selected_text_scroll.offset == 0U,
                "selected text scrolled before its initial delay");
    fake_now_ms = 2800;
    ok &= check(service_selected_text_scroll() &&
                    selected_text_scroll.offset == 1U &&
                    selected_text_scroll.deadline_ms == 2950U,
                "selected text did not advance at its deadline");

    cycle_end = selected_text_scroll.length + MENU_SCROLL_GAP - 1U;
    selected_text_scroll.offset = (u32)cycle_end;
    selected_text_scroll.deadline_ms = 4000U;
    fake_now_ms = 4000;
    ok &= check(service_selected_text_scroll() &&
                    selected_text_scroll.offset == 0U &&
                    selected_text_scroll.deadline_ms == 5800U,
                "wrapped text did not pause for 1.8 seconds at its origin");
    ok &= check(framebuffer_regions_equal(
                    fake_framebuffer_reference, fake_framebuffer,
                    scroll_x, MENU_CONTENT_Y + 5,
                    (int)scroll_letters * 6 * MENU_ITEM_SCALE_X,
                    MENU_TEXT_WINDOW_H),
                "wrapped name lost the two dots during its next pause");

    selection = 1U;
    reset_selected_text_scroll();
    draw_selection_update(0U, 0U);
    ok &= check(selected_text_scroll.offset == 0U,
                "leaving a selected row retained its scroll offset");
    return ok;
}

static int dirty_framebuffer_matches_full(u32 pages, const char *message) {
    u64 bytes = (u64)RG34XX_FB_BYTES * pages;
    u64 offset;
    setup_test_framebuffer(pages, fake_framebuffer_reference);
    memset(fake_framebuffer_reference, 0xa5, (size_t)bytes);
    draw_screen();
    if (memcmp(fake_framebuffer, fake_framebuffer_reference,
               (size_t)bytes) != 0) {
        for (offset = 0; offset < bytes; offset++) {
            if (fake_framebuffer[offset] != fake_framebuffer_reference[offset]) {
                fprintf(stderr,
                        "%s: first_difference=%llu x=%llu y=%llu "
                        "dirty=0x%02x full=0x%02x\n",
                        message, (unsigned long long)offset,
                        (unsigned long long)((offset % RG34XX_FB_STRIDE) / 4U),
                        (unsigned long long)(offset / RG34XX_FB_STRIDE),
                        fake_framebuffer[offset],
                        fake_framebuffer_reference[offset]);
                break;
            }
        }
        return check(0, message);
    }
    return 1;
}

/* The recent list: opened, moved in, filled in behind the menu and closed.
 * Every step must leave the same pixels as drawing the whole screen. */
/* Search (bird-search.h): every letter filters, the best matches come first,
 * and each step draws what a full redraw would. */
static int search_press(u16 code) {
    struct input_event event = {0};
    event.type = EV_KEY;
    event.code = code;
    event.value = 1;
    return handle_event(&event);
}

static void search_shot(const char *name) {
    const char *folder = getenv("BIRD_SHOTS");
    char path[512];
    FILE *file;
    if (!folder) return;
    snprintf(path, sizeof(path), "%s/%s.raw", folder, name);
    file = fopen(path, "wb");
    if (!file) return;
    fwrite(fake_framebuffer, 1, RG34XX_FB_BYTES, file);
    fclose(file);
}

/* A press on a screen that is whole, checked against a full redraw. */
static int search_step(u16 code, const char *message) {
    setup_test_framebuffer(1U, fake_framebuffer);
    draw_screen();
    search_press(code);
    return dirty_framebuffer_matches_full(1U, message);
}

/* A deliberately plain answer. Fold the entire name, find each word with
 * strstr and compare all three groups in library order. */
static u32 reference_rank(const char *name) {
    char folded[4096], word[SEARCH_MAX + 1U];
    int gap = 1;
    u8 starts[sizeof(folded)];
    u32 n = 0U, rank = 3U;
    for (; *name; name++) {
        char c = *name;
        if (c == ' ') gap = 1;
        if (c >= 'a' && c <= 'z') c -= 32;
        if ((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9')) {
            if (n + 1U == sizeof(folded)) abort();
            starts[n] = (u8)gap;
            folded[n++] = c;
            gap = 0;
        }
    }
    folded[n] = 0;
    for (u32 at = 0; at < search_length;) {
        u32 length = 0;
        while (at < search_length && search_query[at] != ' ')
            word[length++] = search_query[at++];
        word[length] = 0;
        const char *hit = strstr(folded, word);
        if (!hit) return 3U;
        if (rank == 3U) {
            rank = hit == folded ? 0U : 2U;
            while (rank == 2U && hit) {
                if (starts[hit - folded]) rank = 1U;
                hit = strstr(hit + 1, word);
            }
        }
        at++;
    }
    return rank;
}

static int check_search_order(void) {
    u32 row = 0U;
    for (u32 rank = 0U; rank < 3U; rank++)
        for (u32 i = 0U; i < catalog.entry_count; i++) {
            if (!kid_may_play(i) || reference_rank(catalog_entry_name(i)) != rank)
                continue;
            if (!check(row < search_count && search_result[row] == i,
                       "Search omitted a game or put it in the wrong group")) return 0;
            row++;
        }
    return check(row == search_count, "Search included an extra game");
}

/* Compare each possible random draw and both search passes with asking
 * about every game individually, including games starred both ways. */
static int run_kid_lists(void) {
    struct catalog_view saved = catalog;
    static u32 offsets[CATALOG_ENTRY_CAPACITY];
    static u8 systems[CATALOG_ENTRY_CAPACITY];
    u32 firsts[CATALOG_SYSTEM_CAPACITY], counts[CATALOG_SYSTEM_CAPACITY];
    u32 lock = menu_lock, seed = 271U;
    int ok = 1;
    catalog.pool = "AB\0BA\0XA\0";
    catalog.entry_name_offsets = offsets;
    catalog.entry_systems = systems;
    catalog.system_firsts = firsts;
    catalog.system_counts = counts;
    menu_lock = MENU_LOCK_KIDS;
    for (u32 trial = 0; trial <= 32U && ok; trial++) {
        clear_favorites();
        catalog.system_count = trial == 32U ? 256U : trial * 8U + 1U;
        catalog.entry_count = 0U;
        for (u32 s = 0; s < catalog.system_count; s++) {
            seed = seed * 1664525U + 1013904223U;
            firsts[s] = catalog.entry_count;
            counts[s] = trial == 32U ? 256U : (seed >> 27) % 7U;
            for (u32 i = 0; i < counts[s]; i++) {
                u32 game = catalog.entry_count++;
                offsets[game] = (game % 3U) * 3U;
                systems[game] = (u8)s;
                seed = seed * 1664525U + 1013904223U;
                if (trial && (trial == 32U ? game % 257U == 0U : (seed >> 29) < 3U))
                    set_favorite(game, 1);
            }
        }
        set_item_favorite(ITEM_NODE | MENU_NODE_FAVORITES, 1);
        for (u32 s = catalog.system_count; s--;) {
            seed = seed * 1664525U + 1013904223U;
            if (trial == 32U ? s == 255U : trial % 3U && seed >> 31)
                set_item_favorite(ITEM_SYSTEM | s, 1);
        }
        u32 expected = 0U;
        for (u32 i = 0U; i < catalog.entry_count && ok; i++)
            if (kid_may_play(i))
                ok &= check(kid_game_at(expected++) == i, "Kids random draw changed catalog order");
        ok &= check(kid_game_at(ITEM_NONE) == expected && kid_game_at(expected) == ITEM_NONE,
                    "Kids random draw repeated a star or included an extra game");
        search_open();
        search_type(0U);
        ok &= check(search_count == expected, "Kids search and random draw disagree");
        ok &= check_search_order();
        search_type(1U);
        ok &= check_search_order();
    }
    menu_lock = lock;
    catalog = saved;
    clear_favorites();
    search_open();
    return ok;
}

static int run_search_libraries(void) {
    struct catalog_view saved = catalog;
    static u32 offsets[CATALOG_ENTRY_CAPACITY];
    static char names[81][320];
    const char letters[] = "AAAABBCD-ab . ? 49";
    u32 seed = 173U;
    int ok = 1;
    catalog.pool = &names[0][0];
    catalog.entry_name_offsets = offsets;
    for (u32 trial = 0; trial < 36U && ok; trial++) {
        catalog.entry_count = 7U + trial * 2U;
        for (u32 i = 0; i < catalog.entry_count; i++) {
            offsets[i] = i * sizeof(names[0]);
            seed = seed * 1664525U + 1013904223U;
            u32 length = seed % 277U;
            for (u32 j = 0; j < length; j++) {
                seed = seed * 1664525U + 1013904223U;
                names[i][j] = letters[seed % (sizeof(letters) - 1U)];
            }
            names[i][length] = 0;
        }
        /* A word beyond the previous cutoff, one across it, and one
         * which changes rank as the first word gets longer. */
        snprintf(names[0], sizeof(names[0]), "%0200u A.-BA 49", trial);
        snprintf(names[1], sizeof(names[1]), "%095uA-B-A49", trial);
        strcpy(names[2], "AB XXABA 49");
        strcpy(names[3], "BAABA ABA 49");
        strcpy(names[4], "ABA");
        search_open();
        for (const char *p = trial % 2U ? "ABA 49 ABA" : "B A AB 4"; *p && ok; p++) {
            search_type(*p == ' ' ? SEARCH_KEY_SPACE :
                        *p < 'A' ? 26U + (u32)(*p - '0') : (u32)(*p - 'A'));
            ok &= check_search_order();
        }
        while (search_length && ok) {
            search_type(SEARCH_KEY_ERASE);
            ok &= check_search_order();
        }
    }
    memset(offsets, 0, sizeof(offsets));
    catalog.entry_count = CATALOG_ENTRY_CAPACITY;
    search_open();
    search_type(0U);
    search_type(1U);
    ok &= check(search_count == catalog.entry_count && search_result[search_count - 1U] == 65535U,
                "Search lost the last game in a full catalog");
    catalog = saved;
    search_open();
    return ok;
}

static int run_search_tests(void) {
    int ok = run_kid_lists();
    ok &= run_search_libraries();
    setup_main_view();
    setup_test_framebuffer(1U, fake_framebuffer);
    pending_launch.kind = PENDING_LAUNCH_NONE;
    pending_replacement = PENDING_REPLACEMENT_NONE;
    storage_ready = 0;
    open_test_page(MENU_NODE_PLAY, MENU_NODE_PLAY_SYSTEMS);
    for (u32 row = 0U; row < menu_row_count; row++)
        ok &= check(menu_row[row] != MENU_NODE_PLAY_SEARCH, "Search is still on the Play page");
    open_place(ITEM_NODE | MENU_NODE_PLAY_SEARCH);
    show_view();
    ok &= check(view == VIEW_SEARCH && selection == SEARCH_KEYS && !search_count,
                "Search did not open on its keyboard");
    draw_screen();
    search_shot("search-empty");

    /* D-pad to a letter and type it. */
    search_press(BTN_DPAD_RIGHT);
    search_press(BTN_DPAD_DOWN);
    ok &= check(search_key == 11U, "the keyboard did not move by rows and columns");
    ok &= dirty_framebuffer_matches_full(1U, "moving on the keyboard differs");
    search_press(BTN_DPAD_UP);
    search_press(BTN_DPAD_LEFT);
    search_key = 12U; /* M */
    ok &= search_step(BTN_EAST, "typing a letter differs");
    ok &= check(search_length == 1U && search_query[0] == 'M' &&
                    selection == SEARCH_KEYS && search_count,
                "A did not type the lit letter");
    search_key = 0U;
    search_press(BTN_EAST);
    search_key = 17U; /* R */
    search_press(BTN_EAST);
    ok &= check(search_length == 3U && !memcmp(search_query, "MAR", 3U),
                "the query is not what was typed");
    ok &= check_search_order();
    setup_test_framebuffer(1U, fake_framebuffer);
    draw_screen();
    search_shot("search-typed");

    /* Down from the last keys row is the first result; paging and back. */
    search_key = SEARCH_KEY_SPACE;
    ok &= search_step(BTN_DPAD_DOWN, "entering the results differs");
    ok &= check(selection == 0U, "down from the keyboard is not the first result");
    setup_test_framebuffer(1U, fake_framebuffer);
    draw_screen();
    search_shot("search-results");
    for (u32 step = 0U; step < 9U && step + 1U < search_count; step++) {
        ok &= search_step(BTN_DPAD_DOWN, "moving in the results differs");
    }
    ok &= search_step(H700_BTN_TL, "paging the results differs");
    ok &= search_step(BTN_SOUTH, "leaving the results differs");
    ok &= check(selection == SEARCH_KEYS && view == VIEW_SEARCH,
                "B in the results did not return to the keyboard");

    /* A result is a game like any other: before storage it waits. */
    search_press(BTN_DPAD_DOWN);
    ok &= check(selection == 0U || selection == SEARCH_KEYS, "unexpected row");
    selection = 0U;
    ok &= search_step(BTN_EAST, "queueing from a result differs");
    ok &= check(pending_launch.kind == PENDING_LAUNCH_GAME &&
                    pending_launch.index == search_result[0],
                "A on a result did not queue that game");
    (void)search_press(BTN_EAST);
    ok &= check(pending_launch.kind == PENDING_LAUNCH_NONE, "A did not cancel");

    /* Coming back from a game keeps the query and the row. */
    {
        struct ui_resume_state resume;
        u32 count = search_count;
        u16 first = search_result[0];
        capture_ui_resume_state(&resume);
        view = VIEW_MENU;
        search_length = 0U;
        search_count = 0U;
        selection = 0U;
        reset_fake_file(FAKE_FD, 0, 0);
        fake_payload = (const char *)&resume;
        fake_payload_bytes = sizeof(resume);
        ok &= check(load_ui_resume() == 1 && view == VIEW_SEARCH &&
                        selection == 0U && search_length == 3U &&
                        search_count == count && search_result[0] == first,
                    "the search did not come back");
    }

    /* The Menu button opens the quick panel over the keyboard and closes it. */
    selection = SEARCH_KEYS;
    draw_screen();
    (void)search_press(BTN_MODE);
    ok &= check(saver == SAVER_PANEL && view == VIEW_SEARCH, "Menu did not open the panel over Search");
    (void)quick_press(BTN_MODE);
    ok &= check(!saver && view == VIEW_SEARCH && selection == SEARCH_KEYS && search_length == 3U,
                "closing the panel lost the search");

    /* Menu acts when it is let go. Its panel is drawn at the press, out of
     * sight, and a brightness step or another button drops it. */
    {
        struct navigation_batch menu_batch = {0};
        struct input_event key = {0};
        u32 was = view, row = selection;
        key.type = EV_KEY;
        view = VIEW_MENU;
        selection = 0U;
        draw_screen();
        key.code = BTN_MODE;
        key.value = 1;
        (void)handle_batched_input_event(&menu_batch, &key);
        ok &= check(saver == SAVER_PANEL && quick_screen, "Menu's panel was not drawn at the press");
        key.value = 0;
        (void)handle_batched_input_event(&menu_batch, &key);
        ok &= check(saver == SAVER_PANEL && !quick_screen, "letting go did not show the panel");
        key.value = 1;
        (void)handle_batched_input_event(&menu_batch, &key);
        ok &= check(saver == SAVER_PANEL, "Menu closed the panel at the press");
        menu_cancel(); /* a brightness step while held */
        key.value = 0;
        (void)handle_batched_input_event(&menu_batch, &key);
        ok &= check(saver == SAVER_PANEL, "Menu closed the panel after a brightness step");
        stop_saver();
        key.value = 1;
        (void)handle_batched_input_event(&menu_batch, &key);
        menu_cancel();
        ok &= check(!saver && !quick_screen, "a brightness step left the hidden panel");
        key.value = 0;
        (void)handle_batched_input_event(&menu_batch, &key);
        ok &= check(!saver, "Menu opened the panel after a brightness step");
        key.value = 1;
        (void)handle_batched_input_event(&menu_batch, &key);
        key.value = 0;
        key.usec = (MENU_TAP_MS + 1U) * 1000; /* held too long */
        (void)handle_batched_input_event(&menu_batch, &key);
        key.usec = 0;
        ok &= check(!saver && !quick_screen, "a long hold opened the panel");
        view = was;
        selection = row;
        draw_screen();
    }

    /* B erases, and leaves once nothing is left. */
    ok &= search_step(BTN_SOUTH, "erasing differs");
    ok &= check(search_length == 2U, "B did not erase a letter");
    search_press(BTN_SOUTH);
    search_press(BTN_SOUTH);
    ok &= check(!search_length && !search_count, "the query did not empty");
    search_press(BTN_SOUTH);
    ok &= check(view == VIEW_MENU && menu_page == MENU_NODE_PLAY,
                "B on an empty search did not return to Play");
    view = VIEW_SEARCH;
    search_open();
    search_key = 25U; /* Z */
    for (u32 i = 0U; i < SEARCH_MAX + 2U; i++) search_type(search_key);
    ok &= check(search_length == SEARCH_MAX && !search_count,
                "a long query was not held to its limit");
    draw_screen();
    search_shot("search-none");
    search_length = 0U;
    search_count = 0U;
    open_test_page(MENU_NODE_HOME, 0U);
    return ok;
}

/* DS: DraStic is the usual one where a person added it, DSperate where a build has it. */
static int run_ds_choice_tests(void) {
    const struct play_system *ds = 0;
    int ok = 1;
    for (u32 i = 0U; i < PLAY_SYSTEM_COUNT; i++)
        if (!strcmp(play_systems[i].folder, "NDS")) ds = &play_systems[i];
    ok &= check(ds && ds->cores[0] == PLAY_CORE_DRASTIC && ds->cores[1] == PLAY_CORE_DSPERATE,
                "DS does not offer DraStic and DSperate");
    if (!ds) return 0;
    for (u32 there = 0U; there < 4U; there++) {
        reset_fake_file(FAKE_FD, "", 0);
        fake_open_script[0] = there & 1U ? FAKE_FD : -ENOENT;
        fake_open_script[1] = there & 2U ? FAKE_FD : -ENOENT;
        fake_open_script_count = 2U;
        choices_offer(ds);
        ok &= check(!strcmp(fake_open_path[0], "/storage/bird-data/DraStic") &&
                        strstr(fake_open_path[1], "/usr/bin/dsperate") && fake_open_calls == 2U,
                    "the DS programs were looked for elsewhere");
        ok &= check((there == 3U) == (choices.emulators != 0),
                    "DS offers a choice without both programs");
    }
    selection = 0U;
    ok &= check(!choices_note(), "one shared save was called two");
    choices.emulators = 0;
    return ok;
}

/* A press on the choices page, with the file as it is on the card. */
static void choices_step(u16 code, const char *file) {
    fake_payload = file;
    fake_payload_bytes = (u64)strlen(file);
    fake_payload_offset = 0U;
    fake_write_capture_bytes = 0U;
    memset(fake_write_capture, 0, FAKE_WRITE_CAPTURE_BYTES);
    fake_capture_file_writes = 1;
    search_press(code);
    fake_capture_file_writes = 0;
}

/* How a game opens: there only while our small player is on, for its systems. */
static int run_opens_tests(void) {
    int ok = 1;
    u32 row, rows;
    char line[256], file[512], system[64];
    /* Without the player's file: two rows, and what the card says stays. */
    for (u32 on = 0U; on < 2U; on++) {
        view = VIEW_SYSTEMS;
        rows = current_count();
        for (row = 0U; row < rows; row++) {
            (void)choices_name(item_on_row(row));
            if (choices.small) break;
        }
        ok &= check(row < rows, "no system here is one of the small player's");
        if (row >= rows) return 0;
        selection = row;
        snprintf(system, sizeof(system), "%s", choices.address);
        fake_open_calls = 0U;
        fake_open_script_count = 0U;
        choices_step(BTN_START, "");
        ok &= check(view == VIEW_CHOICES && choices.small, "the row is not there");
        if (!on) {
            u32 last = fake_open_calls - 1U;
            ok &= check(!strcmp(fake_open_path[last], SMALL_PLAYER_ON), "its switch is not looked at last");
            choices_step(BTN_SOUTH, "");
            for (u32 i = 0U; i < last; i++) fake_open_script[i] = FAKE_FD;
            fake_open_script[last] = -ENOENT;
            fake_open_script_count = last + 1U;
            fake_open_calls = 0U;
            choices_step(BTN_START, "");
            fake_open_script_count = 0U;
            ok &= check(view == VIEW_CHOICES && !choices.small, "the row is there without the player");
            for (u32 i = 0U; i < 3U; i++) {
                choices_step(BTN_DPAD_DOWN, "");
                ok &= check(selection != 2U, "a row that is not there was reached");
            }
            choices_step(BTN_SOUTH, "");
            continue;
        }
        while (selection != 2U) choices_step(BTN_DPAD_DOWN, "");
        draw_screen();
        search_shot("choices-opens-system");
        ok &= check(!choices.extras, "it does not open the fastest way by itself");
        choices_step(BTN_DPAD_RIGHT, "");
        snprintf(file, sizeof(file), "%s\t-\t-\textras\n", system);
        ok &= check(choices.extras && !strcmp(fake_write_capture, file), "with all extras was not saved");
        draw_screen();
        search_shot("choices-opens-extras");
        choices_step(BTN_DPAD_RIGHT, file);
        ok &= check(!choices.extras && !fake_write_capture_bytes, "the usual way left a line");
        choices_step(BTN_SOUTH, "");

        /* A game of this system follows it, until it is told otherwise. */
        active_system = system_on_row(&catalog, row);
        view = VIEW_GAMES;
        selection = 0U;
        choices_step(BTN_START, file);
        ok &= check(choices.small && choices.extras, "a game does not follow its system");
        while (selection != 2U) choices_step(BTN_DPAD_UP, file);
        choices_step(BTN_DPAD_LEFT, file);
        snprintf(line, sizeof(line), "%s%s\t-\t-\tfastest\n", file, choices.address);
        ok &= check(!choices.extras && !strcmp(fake_write_capture, line), "a game's own way was not saved");
        /* The power mode beside it changes nothing about it, and it nothing about the mode. */
        snprintf(line, sizeof(line), "%s\t-\tsaver\tfastest\n%s", choices.address, file);
        choices_step(BTN_SOUTH, "");
        choices_step(BTN_START, line);
        ok &= check(!choices.extras && choices.power == 3U, "power and way were not both read");
        while (selection != 1U) choices_step(BTN_DPAD_DOWN, line);
        choices_step(BTN_DPAD_LEFT, line);
        snprintf(line, sizeof(line), "%s%s\t-\tperformance\tfastest\n", file, choices.address);
        ok &= check(!strcmp(fake_write_capture, line), "a new power mode lost the way it opens");
        choices_step(BTN_DPAD_DOWN, line);
        choices_step(BTN_DPAD_RIGHT, line);
        snprintf(line, sizeof(line), "%s%s\t-\tperformance\n", file, choices.address);
        ok &= check(choices.extras && !strcmp(fake_write_capture, line), "a game says what its system does anyway");
        choices_step(BTN_SOUTH, "");
    }
    /* X on a game's Start page: its own page, said in the footer. */
    view = VIEW_GAMES;
    selection = 0U;
    (void)random_scope();
    const char *x = menu_word[WORD_RANDOM];
    choices_step(BTN_START, "");
    ok &= check(random_scope() != RANDOM_NONE && menu_word[WORD_RANDOM] == menu_word[WORD_DETAILS],
                "a game's Start page does not say Details");
    choices_step(BTN_WEST, "");
    ok &= check(view == VIEW_GAMES && selection == 0U, "X did not leave the Start page");
    ok &= check(framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888 || saver == SAVER_DETAILS,
                "X did not open the game's page");
    if (saver == SAVER_DETAILS) stop_saver();
    (void)random_scope();
    ok &= check(menu_word[WORD_RANDOM] == x, "the word for X was not put back");
    return ok;
}

/* Where a game starts: a row of its own on the same page, behind its switch. */
static int run_starts_tests(void) {
    int ok = 1;
    u32 row, rows;
    char line[256], file[512], system[64];
    setup_main_view();
    setup_test_framebuffer(1U, fake_framebuffer);
    reset_fake_file(FAKE_FD, "", 0);
    storage_ready = 1;
    menu_lock = 0U;
    view = VIEW_SYSTEMS;
    rows = current_count();
    for (row = 0U; row < rows; row++) {
        (void)choices_name(item_on_row(row));
        ok &= check(choices.starts == (catalog_system_launch_kind(item_on_row(row) & ITEM_INDEX) ==
                                       CATALOG_LAUNCH_RETROARCH), "a system without states starts elsewhere");
    }
    for (row = 0U; row < rows; row++) {
        (void)choices_name(item_on_row(row));
        if (choices.starts && !choices.small) break;
    }
    ok &= check(row < rows, "no system here starts from a state");
    if (row >= rows) return 0;
    selection = row;
    snprintf(system, sizeof(system), "%s", choices.address);
    choices_step(BTN_START, "");
    ok &= check(choices.starts && !choices.title && current_count() == CHOICES_ROWS, "the row is not there");
    while (selection != 3U) choices_step(BTN_DPAD_DOWN, "");
    draw_screen();
    search_shot("choices-starts");
    choices_step(BTN_DPAD_RIGHT, "");
    snprintf(file, sizeof(file), "%s\t-\t-\t-\ttitle\n", system);
    ok &= check(choices.title && !strcmp(fake_write_capture, file), "the title screen was not saved");
    setup_test_framebuffer(1U, fake_framebuffer);
    draw_screen();
    search_shot("choices-starts-title");
    choices_step(BTN_DPAD_RIGHT, file);
    ok &= check(!choices.title && !fake_write_capture_bytes, "the usual start left a line");
    ok &= dirty_framebuffer_matches_full(1U, "changing where it starts differs");
    choices_step(BTN_SOUTH, "");

    /* A game follows its system, and its own word stays beside its other choices. */
    active_system = system_on_row(&catalog, row);
    view = VIEW_GAMES;
    selection = 0U;
    choices_step(BTN_START, file);
    ok &= check(choices.title && choices.system_title, "a game does not start as its system does");
    while (selection != 3U) choices_step(BTN_DPAD_DOWN, file);
    choices_step(BTN_DPAD_LEFT, file);
    snprintf(line, sizeof(line), "%s%s\t-\t-\t-\tresume\n", file, choices.address);
    ok &= check(!choices.title && !strcmp(fake_write_capture, line), "a game's own start was not saved");
    snprintf(line, sizeof(line), "%s\t-\tsaver\textras\ttitle\n", choices.address);
    choices_step(BTN_SOUTH, "");
    choices_step(BTN_START, line);
    ok &= check(choices.title && choices.extras && choices.power == 3U, "the four words were not read");
    while (selection != 1U) choices_step(BTN_DPAD_UP, line);
    choices_step(BTN_DPAD_LEFT, line);
    snprintf(line, sizeof(line), "%s\t-\tperformance\textras\ttitle\n", choices.address);
    ok &= check(!strcmp(fake_write_capture, line), "a new power mode lost where it starts");
    choices_step(BTN_SOUTH, "");
    /* Without the switch: no row, and what the card says stays. */
    fake_open_script[0] = FAKE_FD;
    fake_open_script[1] = -ENOENT;
    fake_open_script_count = 2U;
    fake_open_calls = 0U;
    selection = 0U;
    (void)choices_name(item_on_row(selection));
    if (!choices.emulators) {
        choices_step(BTN_START, line);
        ok &= check(!strcmp(fake_open_path[1], TITLE_START_ON) && !choices.starts && current_count() == 2U,
                    "the row is there without its switch");
        choices_step(BTN_SOUTH, "");
    }
    fake_open_script_count = 0U;
    return ok;
}

static int run_choices_tests(void) {
    int ok = 1;
    u32 row = 0U, rows;
    char line[256], file[512];
    const char *usual, *other;
    setup_main_view();
    setup_test_framebuffer(1U, fake_framebuffer);
    reset_fake_file(FAKE_FD, "", 0);
    storage_ready = 1;
    menu_lock = 0U;
    view = VIEW_SYSTEMS;
    rows = current_count();
    for (selection = 0U; selection < rows; selection++) {
        const struct play_system *system = choices_name(item_on_row(selection));
        if (system && !system->arcade) break;
    }
    ok &= check(selection < rows, "no system here has a second emulator");
    if (selection >= rows) return 0;
    row = selection;
    ok &= check(selected_note() == menu_word[WORD_OPTIONS_HINT],
                "a system does not say what Start does");

    draw_screen();
    choices_step(BTN_START, "");
    ok &= check(view == VIEW_CHOICES && selection == 0U && choices.emulators &&
                    !choices.core && !choices.power,
                "Start did not open the system's choices");
    draw_screen();
    search_shot("choices-system");
    usual = play_cores[choices.emulators->cores[0]];
    other = play_cores[choices.emulators->cores[1]];

    setup_test_framebuffer(1U, fake_framebuffer);
    draw_screen();
    choices_step(BTN_DPAD_RIGHT, "");
    snprintf(line, sizeof(line), "%s\t%s\t-\n", choices.address, other);
    ok &= check(choices.core == 1U && !strcmp(fake_write_capture, line),
                "the other emulator was not saved");
    ok &= check(strstr(fake_rename_new_path, "play-choices") != 0,
                "the choice was not put in place");
    ok &= dirty_framebuffer_matches_full(1U, "changing the emulator differs");

    /* Back to the usual one with no power mode: the line goes. */
    snprintf(file, sizeof(file), "x\t-\tsaver\n%s", line);
    choices_step(BTN_DPAD_LEFT, file);
    ok &= check(!choices.core && !strcmp(fake_write_capture, "x\t-\tsaver\n"),
                "choosing the usual emulator left a line");
    ok &= check(strcmp(usual, other), "both emulators are the same");

    /* What is on the card is what the page shows. */
    choices_step(BTN_SOUTH, "");
    ok &= check(view == VIEW_SYSTEMS && selection == row,
                "B did not return to the system");
    snprintf(file, sizeof(file), "%s\t%s\tsaver\n", choices.address, other);
    choices_step(BTN_START, file);
    ok &= check(choices.core == 1U && choices.power == 3U,
                "the saved choices were not read");
    choices_step(BTN_DPAD_DOWN, file);
    setup_test_framebuffer(1U, fake_framebuffer);
    draw_screen();
    search_shot("choices-power");
    choices_step(BTN_DPAD_LEFT, file);
    snprintf(line, sizeof(line), "%s\t%s\tperformance\n", choices.address, other);
    ok &= check(choices.power == 2U && !strcmp(fake_write_capture, line),
                "the power mode was not saved");

    /* A card that can't be written keeps what it had, and says so. */
    fake_write_result = -EIO_LINUX;
    choices_step(BTN_DPAD_RIGHT, file);
    fake_write_result = 0;
    ok &= check(choices.failed && choices.power == 2U &&
                    selected_note() == menu_word[WORD_NOT_SAVED],
                "a failed save was not said");
    choices_step(BTN_SOUTH, "");

    /* The GBA page weighs its two emulators, more under arqGBA. */
    for (selection = 0U; selection < rows; selection++) {
        const struct play_system *system = choices_name(item_on_row(selection));
        if (system && system->cores[1] == PLAY_CORE_ARQ_GBA) break;
    }
    ok &= check(selection < rows, "no GBA system here");
    if (selection < rows) {
        choices_step(BTN_START, "");
        ok &= check(choices_pair() && !choices.core && !choices_note(),
                    "the GBA page does not open on mGBA");
        setup_test_framebuffer(1U, fake_framebuffer);
        draw_screen();
        search_shot("choices-gba-mgba");
        choices_step(BTN_DPAD_RIGHT, "");
        ok &= check(choices.core == 1U, "arqGBA was not chosen");
        ok &= dirty_framebuffer_matches_full(1U, "the lines under arqGBA differ");
        search_shot("choices-gba-arqgba");
        /* With the small player on, mGBA has a third row; arqGBA, which it can't run, doesn't. */
        choices.small = 1;
        setup_test_framebuffer(1U, fake_framebuffer);
        draw_screen();
        ok &= check(!choices_opens(), "arqGBA is offered how it opens");
        choices_step(BTN_DPAD_LEFT, "");
        ok &= check(!choices.core && choices_opens(), "the row is not there under mGBA");
        ok &= dirty_framebuffer_matches_full(1U, "three rows on the GBA page differ");
        search_shot("choices-gba-opens");
        choices_step(BTN_SOUTH, "");
    }

    /* A game starts from "as its system". */
    active_system = system_on_row(&catalog, row);
    view = VIEW_GAMES;
    selection = 0U;
    choices_step(BTN_START, "");
    ok &= check(view == VIEW_CHOICES && !choices.core &&
                    choices_core_text() == menu_word[WORD_AS_SYSTEM],
                "a game's choices did not open");
    draw_screen();
    search_shot("choices-game");
    choices_step(BTN_DPAD_LEFT, "");
    ok &= check(choices.core == choices.emulators->count,
                "a game's emulators do not go round");
    choices_step(BTN_SOUTH, "");
    ok &= check(view == VIEW_GAMES && selection == 0U,
                "B did not return to the game");

    menu_lock = MENU_LOCK_KIOSK;
    choices_step(BTN_START, "");
    ok &= check(view == VIEW_GAMES, "a locked menu opened choices");
    menu_lock = 0U;
    ok &= run_opens_tests();
    ok &= run_starts_tests();
    menu_lock = 0U;
    storage_ready = 0;
    open_test_page(MENU_NODE_HOME, 0U);
    return ok;
}

static int run_recent_render_tests(void) {
    struct navigation_batch batch;
    int ok = 1;
    setup_main_view();
    pending_launch.kind = PENDING_LAUNCH_NONE;
    storage_ready = 1;
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 3U;
    recent_limit = 18U;
    recent_count = 0U;
    recent_loaded = 0;
    setup_test_framebuffer(1U, fake_framebuffer);
    draw_screen();
    reset_fake_file(-ENOENT, 0, 0);
    open_recent();
    show_view();
    ok &= check(view == VIEW_RECENT, "a list that is still being read did not open");
    ok &= dirty_framebuffer_matches_full(1U, "the unread recent list differs");
    /* What load_recent() leaves behind, on more than one page. */
    setup_test_framebuffer(1U, fake_framebuffer);
    draw_screen();
    recent_loaded = 1;
    for (recent_count = 0U; recent_count < 20U; recent_count++)
        recent_items[recent_count] = 20U - recent_count;
    pending_render_invalid |= RENDER_INVALID_HELP;
    draw_content_and_status_update();
    ok &= dirty_framebuffer_matches_full(1U, "the loaded recent list differs");
    ok &= check(current_count() == 18U, "the list ignored its limit");
    for (u32 step = 0U; step < 19U; step++) {
        setup_test_framebuffer(1U, fake_framebuffer);
        draw_screen();
        reset_navigation_batch(&batch);
        stage_selection_move(&batch, 1, 1U);
        commit_navigation_batch(&batch);
        ok &= dirty_framebuffer_matches_full(1U, "moving in the recent list differs");
    }
    setup_test_framebuffer(1U, fake_framebuffer);
    draw_screen();
    (void)handle_back();
    ok &= check(view == VIEW_GAMES && selection == 3U && active_system == 0U,
                "closing the recent list lost the row it was opened on");
    ok &= dirty_framebuffer_matches_full(1U, "closing the recent list differs");
    /* A list that turns out empty is left again, and then stays shut. */
    recent_loaded = 0;
    recent_count = 0U;
    open_recent();
    show_view();
    recent_loaded = 1;
    setup_test_framebuffer(1U, fake_framebuffer);
    refresh_menu();
    ok &= check(view == VIEW_GAMES && selection == 3U &&
                    view == VIEW_GAMES,
                "an empty recent list stayed open or opened");
    ok &= dirty_framebuffer_matches_full(1U, "leaving the empty list differs");
    recent_limit = RECENT_DEFAULT;
    return ok;
}

static int run_dirty_region_render_tests(void) {
    u8 published_favorites[CATALOG_FAVORITES_BYTES];
    u32 old_first;
    u32 old_selection;
    int action;
    int ok = 1;

    ok &= check(viewport_first(VIEW_SYSTEMS, SYSTEM_ROWS - 1U) == 0U &&
                    viewport_first(VIEW_SYSTEMS, SYSTEM_ROWS) == SYSTEM_ROWS &&
                    viewport_first(VIEW_SYSTEMS, SYSTEM_ROWS + 1U) == SYSTEM_ROWS &&
                    viewport_first(VIEW_SYSTEMS, SYSTEM_ROWS * 2U) ==
                        SYSTEM_ROWS * 2U &&
                    viewport_first(VIEW_GAMES, GAME_ROWS + 3U) == GAME_ROWS &&
                    viewport_first(VIEW_FAVORITES, GAME_ROWS * 2U + 1U) ==
                        GAME_ROWS * 2U &&
                    viewport_first(VIEW_MEDIA_CATEGORIES, SYSTEM_ROWS + 2U) ==
                        SYSTEM_ROWS &&
                    viewport_first(VIEW_MEDIA_ENTRIES, GAME_ROWS + 2U) ==
                        GAME_ROWS &&
                    viewport_first(VIEW_MENU, 3U) == 0U,
                "fixed-page viewport boundaries changed");

    /* Ordinary fixed-page movement changes only the old row, new row, and
     * status line, but must produce the exact same final pixels as a full
     * render of the new state. */
    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    setup_main_view();
    draw_screen();
    old_selection = selection;
    old_first = viewport_first(view, selection);
    selection = 1U;
    selected_status = "DIRECT EVDEV INPUT READY";
    draw_selection_update(old_selection, old_first);
    ok &= dirty_framebuffer_matches_full(
        1U, "main-menu dirty movement differs from a full render");

    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    setup_main_view();
    open_test_page(MENU_NODE_PLAY, 0U);
    selected_status = "PLAY SYSTEMS READY";
    draw_screen();
    old_selection = selection;
    old_first = viewport_first(view, selection);
    selection = 1U;
    selected_status = "DIRECT EVDEV INPUT READY";
    pending_render_invalid |= RENDER_INVALID_HELP; /* X left the help line */
    draw_selection_update(old_selection, old_first);
    ok &= dirty_framebuffer_matches_full(
        1U, "Play-menu dirty movement differs from a full render");

    /* A list movement inside the current viewport also repaints exactly two
     * rows without changing the accepted viewport origin. */
    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    view = VIEW_SYSTEMS;
    selection = 0U;
    selected_status = "CATALOG READY FROM FIRMWARE";
    battery_percent = -1;
    charging_state = -1;
    draw_screen();
    old_selection = selection;
    old_first = viewport_first(view, selection);
    selection = 1U;
    selected_status = "DIRECT EVDEV INPUT READY";
    draw_selection_update(old_selection, old_first);
    ok &= dirty_framebuffer_matches_full(
        1U, "list-row dirty movement differs from a full render");

    /* Movement within a later fixed page remains a two-row dirty update. */
    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    view = VIEW_SYSTEMS;
    selection = SYSTEM_ROWS;
    selected_status = "CATALOG READY FROM FIRMWARE";
    draw_screen();
    old_selection = selection;
    old_first = viewport_first(view, selection);
    selection = SYSTEM_ROWS + 1U;
    selected_status = "DIRECT EVDEV INPUT READY";
    draw_selection_update(old_selection, old_first);
    ok &= dirty_framebuffer_matches_full(
        1U, "second-page dirty movement differs from a full render");

    /* Crossing row seven changes to the next fixed page and repaints the
     * bounded content band rather than the header/footer or whole screen. */
    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    view = VIEW_SYSTEMS;
    selection = SYSTEM_ROWS - 1U;
    selected_status = "CATALOG READY FROM FIRMWARE";
    draw_screen();
    old_selection = selection;
    old_first = viewport_first(view, selection);
    selection = SYSTEM_ROWS;
    selected_status = "DIRECT EVDEV INPUT READY";
    draw_selection_update(old_selection, old_first);
    ok &= dirty_framebuffer_matches_full(
        1U, "viewport-band dirty render differs from a full render");

    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    view = VIEW_SYSTEMS;
    selection = current_count() - 1U;
    selected_status = "CATALOG READY FROM FIRMWARE";
    draw_screen();
    old_selection = selection;
    old_first = viewport_first(view, selection);
    selection = 0U;
    selected_status = "DIRECT EVDEV INPUT READY";
    draw_selection_update(old_selection, old_first);
    ok &= dirty_framebuffer_matches_full(
        1U, "wrapped viewport dirty render differs from a full render");

    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    view = VIEW_MEDIA_CATEGORIES;
    media_section = CATALOG_MEDIA_SECTION_LISTEN;
    selection = 0U;
    selected_status = "AUDIO CATALOG READY FROM FIRMWARE";
    battery_percent = -1;
    charging_state = -1;
    draw_screen();
    old_selection = selection;
    old_first = viewport_first(view, selection);
    selected_status = "DIRECT EVDEV INPUT READY";
    draw_selection_update(old_selection, old_first);
    ok &= dirty_framebuffer_matches_full(
        1U, "one-item media wrap differs from a full render");

    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    setup_main_view();
    battery_percent = 100;
    charging_state = 1;
    draw_screen();
    battery_percent = 9;
    charging_state = 0;
    draw_battery_update();
    ok &= dirty_framebuffer_matches_full(
        1U, "battery dirty render differs from a full render");

    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    setup_main_view();
    draw_screen();
    selected_status = "WAITING FOR FAVORITES STORAGE";
    draw_status_update();
    ok &= dirty_framebuffer_matches_full(
        1U, "status dirty render differs from a full render");

    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    clear_favorites();
    view = VIEW_FAVORITES;
    selection = 0U;
    selected_status = "FAVORITES LOAD WITH STORAGE";
    favorites_loaded = 0;
    battery_percent = -1;
    charging_state = -1;
    draw_screen();
    favorites_loaded = 1;
    draw_content_and_status_update();
    ok &= dirty_framebuffer_matches_full(
        1U, "Favorites completion dirty render differs from a full render");

    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    clear_favorites();
    set_favorite(0U, 1);
    favorites_loaded = 1;
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    selected_status = "ROM STORAGE READY";
    draw_screen();
    old_selection = selection;
    old_first = viewport_first(view, selection);
    selection = 1U;
    selected_status = "DIRECT EVDEV INPUT READY";
    draw_selection_update(old_selection, old_first);
    ok &= dirty_framebuffer_matches_full(
        1U, "game-row dirty movement differs from a full render");

    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    clear_favorites();
    set_favorite(0U, 1);
    set_favorite(1U, 1);
    favorites_loaded = 1;
    view = VIEW_FAVORITES;
    selection = 0U;
    selected_status = "FAVORITES READY";
    draw_screen();
    old_selection = selection;
    old_first = viewport_first(view, selection);
    selection = 1U;
    selected_status = "DIRECT EVDEV INPUT READY";
    draw_selection_update(old_selection, old_first);
    ok &= dirty_framebuffer_matches_full(
        1U, "Favorites-row dirty movement differs from a full render");

    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    clear_favorites();
    favorite_count = 0U;
    favorites_loaded = 1;
    storage_ready = 1;
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    selected_status = "ROM STORAGE READY";
    draw_screen();
    reset_fake_file(FAKE_FD, 0, 0);
    memcpy(fake_framebuffer_reference, fake_framebuffer, RG34XX_FB_BYTES);
    watch_favorite_create = 1;
    toggle_current_favorite();
    watch_favorite_create = 0;
    ok &= check(favorite_visible_at_create, "favorite storage preceded visible change");
    ok &= check(is_favorite(0U) && favorite_count == 1U,
                "successful game favorite add did not publish state");
    ok &= dirty_framebuffer_matches_full(
        1U, "successful game favorite dirty render differs from full");
    {
        int prior = config_dir_fd;
        setup_test_framebuffer(1U, fake_framebuffer);
        config_dir_fd = 45;
        reset_fake_file(FAKE_FD, 0, 0);
        fake_directory_error = 1;
        toggle_current_favorite();
        ok &= check(!is_favorite(0U) && fake_rename_calls &&
                    !strcmp(selected_status, "FAVORITES SYNC FAILED"),
                    "unconfirmed rename rolled back or claimed durable success");
        config_dir_fd = prior;
        fake_directory_error = 0;
        ok &= dirty_framebuffer_matches_full(
            1U, "unconfirmed favorite removal differs from full");
    }

    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    clear_favorites();
    set_favorite(0U, 1);
    set_favorite(1U, 1);
    favorites_loaded = 1;
    storage_ready = 1;
    view = VIEW_FAVORITES;
    selection = 0U;
    selected_status = "FAVORITES READY";
    draw_screen();
    reset_fake_file(FAKE_FD, 0, 0);
    toggle_current_favorite();
    ok &= check(!is_favorite(0U) && is_favorite(1U) &&
                    favorite_count == 1U && selection == 0U,
                "successful Favorites removal did not publish state");
    ok &= dirty_framebuffer_matches_full(
        1U, "successful Favorites removal dirty render differs from full");

    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    clear_favorites();
    favorites_loaded = 1;
    storage_ready = 1;
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    selected_status = "ROM STORAGE READY";
    draw_screen();
    reset_fake_file(FAKE_FD, 0, 0);
    fake_write_result = -EIO_LINUX;
    toggle_current_favorite();
    ok &= check(!is_favorite(0U) && favorite_count == 0U &&
                    favorite_catalog_index(0U) == CATALOG_ENTRY_COUNT &&
                    selection == 0U,
                "failed favorite add did not restore its indexed state");
    ok &= dirty_framebuffer_matches_full(
        1U, "failed favorite add rollback differs from a full render");

    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    clear_favorites();
    set_favorite(0U, 1);
    set_favorite(1U, 1);
    favorites_loaded = 1;
    storage_ready = 1;
    view = VIEW_FAVORITES;
    selection = 0U;
    selected_status = "FAVORITES READY";
    draw_screen();
    reset_fake_file(FAKE_FD, 0, 0);
    fake_rename_result = -EIO_LINUX;
    toggle_current_favorite();
    ok &= check(is_favorite(0U) && is_favorite(1U) &&
                    favorite_count == 2U &&
                    favorite_catalog_index(0U) == 0U &&
                    favorite_catalog_index(1U) == 1U && selection == 0U,
                "failed favorite removal did not restore its indexed state");
    ok &= dirty_framebuffer_matches_full(
        1U, "failed favorite removal rollback differs from a full render");

    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    view = VIEW_MEDIA_ENTRIES;
    active_media_category = 0U;
    media_section = CATALOG_MEDIA_SECTION_LISTEN;
    selection = 0U;
    selected_status = "MEDIA STORAGE READY";
    draw_screen();
    old_selection = selection;
    old_first = viewport_first(view, selection);
    selection = 1U;
    selected_status = "DIRECT EVDEV INPUT READY";
    draw_selection_update(old_selection, old_first);
    ok &= dirty_framebuffer_matches_full(
        1U, "media-row dirty movement differs from a full render");

    /* Favorites may publish while Games is visible without an immediate
     * background redraw. The next partial commit must absorb the pending
     * content invalidation, including stars on rows it did not otherwise
     * touch. */
    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    memset(published_favorites, 0, sizeof(published_favorites));
    published_favorites[2U >> 3] |= (u8)(1U << (2U & 7U));
    clear_favorites();
    favorites_loaded = 0;
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    selected_status = "CATALOG READY // ROMS MOUNTING";
    battery_percent = 9;
    charging_state = 0;
    draw_screen();
    finish_favorites_load(published_favorites, 1U, "host-test");
    ok &= check(pending_render_invalid & RENDER_INVALID_CONTENT,
                "Games did not retain async Favorites content invalidation");
    old_selection = selection;
    old_first = viewport_first(view, selection);
    selection = 1U;
    selected_status = "DIRECT EVDEV INPUT READY";
    draw_selection_update(old_selection, old_first);
    ok &= check(pending_render_invalid == 0U,
                "selection commit did not consume content invalidation");
    ok &= dirty_framebuffer_matches_full(
        1U, "selection commit left an untouched async favorite star stale");

    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    clear_favorites();
    favorites_loaded = 0;
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    selected_status = "CATALOG READY // ROMS MOUNTING";
    battery_percent = 9;
    charging_state = 0;
    draw_screen();
    finish_favorites_load(published_favorites, 1U, "host-test");
    battery_percent = 100;
    charging_state = 1;
    draw_battery_update();
    ok &= dirty_framebuffer_matches_full(
        1U, "battery commit left async favorite stars stale");

    /* A failed automatic pending launch changes status without an immediate
     * render. A later battery-only event must consume that invalidation. */
    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    clear_favorites();
    favorites_loaded = 1;
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    selected_status = "GAME QUEUED // STORAGE MOUNTING";
    battery_percent = 9;
    charging_state = 0;
    storage_ready = 1;
    pending_launch.kind = PENDING_LAUNCH_GAME;
    pending_launch.index = 0U;
    pending_launch.active_index = 0U;
    draw_screen();
    reset_fake_file(-ENOENT, 0, 0);
    action = dispatch_pending_launch();
    ok &= check(action == ACTION_NONE &&
                    (pending_render_invalid & RENDER_INVALID_STATUS),
                "failed pending dispatch did not retain status invalidation");
    battery_percent = 100;
    charging_state = 1;
    draw_battery_update();
    ok &= dirty_framebuffer_matches_full(
        1U, "battery commit left failed-dispatch status stale");

    /* A marquee tick repaints only its opaque text window and must still
     * converge from an unknown retained-frame offset to the same pixels as
     * the full-render recovery path. */
    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    selected_status = "ROM STORAGE READY";
    reset_selected_text_scroll();
    fake_now_ms = 1000;
    draw_screen();
    selected_text_scroll.offset = 5U;
    draw_screen();
    reset_selected_text_scroll();
    fake_now_ms = 2000;
    ok &= check(selected_text_scroll_poll_timeout((u64)-1) == 1800U,
                "retained marquee fixture did not rebind its deadline");
    fake_now_ms = 4500;
    ok &= check(service_selected_text_scroll(),
                "marquee dirty-render fixture did not advance");
    ok &= dirty_framebuffer_matches_full(
        1U, "marquee dirty render differs from a full render");

    /* The diagnostic/recovery renderer intentionally writes both exposed
     * pages. Dirty updates must retain that page-selection behavior. */
    setup_test_framebuffer(2U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, sizeof(fake_framebuffer));
    setup_main_view();
    draw_screen();
    old_selection = selection;
    old_first = viewport_first(view, selection);
    selection = 1U;
    selected_status = "DIRECT EVDEV INPUT READY";
    draw_selection_update(old_selection, old_first);
    ok &= dirty_framebuffer_matches_full(
        2U, "two-page diagnostic dirty render differs from a full render");

    return ok;
}

static void setup_navigation_test(struct navigation_batch *batch, u32 test_view) {
    setup_test_framebuffer(1U, fake_framebuffer);
    memset(fake_framebuffer, 0x5a, RG34XX_FB_BYTES);
    clear_favorites();
    favorites_loaded = 1;
    favorite_count = 0U;
    open_test_view(test_view);
    active_system = 0U;
    active_media_category = 0U;
    media_section = CATALOG_MEDIA_SECTION_LISTEN;
    selected_status = test_view == VIEW_SYSTEMS
                          ? "CATALOG READY FROM FIRMWARE"
                          : (test_view == VIEW_GAMES
                                 ? "ROM STORAGE READY"
                                 : "DIRECT FRAMEBUFFER READY");
    battery_percent = -1;
    charging_state = -1;
    pending_launch.kind = PENDING_LAUNCH_NONE;
    pending_replacement = PENDING_REPLACEMENT_NONE;
    pending_render_invalid = 0U;
    runtime_dir_fd = FAKE_FD;
    storage_dir_fd = FAKE_FD;
    config_dir_fd = FAKE_FD;
    reset_navigation_batch(batch);
    draw_screen();
    reset_fake_file(FAKE_FD, 0, 0);
}

static int run_pending_launch_ui_tests(void) {
    struct navigation_batch batch;
    struct frame_resume_state frame_state;
    struct input_event event;
    u32 queued_catalog_index = catalog_system_first(0U);
    int post_action;
    int action;
    int ok = 1;

    event.sec = 0;
    event.usec = 0;
    event.type = EV_KEY;
    event.value = 1;

    /* The first pre-storage A paints only the status and contextual-help
     * bands. It does not make the queue eligible for frame publication. */
    setup_navigation_test(&batch, VIEW_GAMES);
    storage_ready = 0;
    memcpy(fake_framebuffer_reference, fake_framebuffer, RG34XX_FB_BYTES);
    event.code = BTN_EAST;
    action = handle_event(&event);
    ok &= check(action == ACTION_NONE &&
                    pending_launch.kind == PENDING_LAUNCH_GAME &&
                    pending_launch.index == queued_catalog_index &&
                    pending_replacement == PENDING_REPLACEMENT_NONE,
                "pre-storage A did not create one exact visible game queue");
    ok &= check(
        framebuffer_regions_equal(fake_framebuffer,
                                  fake_framebuffer_reference,
                                  0U, 0U, RG34XX_FB_WIDTH, MENU_STATUS_Y) &&
            !framebuffer_regions_equal(
                fake_framebuffer, fake_framebuffer_reference,
                MENU_FRAME_X, MENU_NOTE2_Y,
                MENU_TOP_BAR_WIDTH, MENU_STATUS_H) &&
            framebuffer_regions_equal(
                fake_framebuffer, fake_framebuffer_reference,
                0U, MENU_NOTE2_Y + MENU_STATUS_H, RG34XX_FB_WIDTH,
                MENU_HELP_Y - MENU_NOTE2_Y - MENU_STATUS_H) &&
            !framebuffer_regions_equal(
                fake_framebuffer, fake_framebuffer_reference,
                MENU_FRAME_X, MENU_HELP_Y,
                MENU_TOP_BAR_WIDTH, MENU_STATUS_H) &&
            framebuffer_regions_equal(
                fake_framebuffer, fake_framebuffer_reference,
                0U, MENU_HELP_Y + MENU_STATUS_H,
                RG34XX_FB_WIDTH,
                RG34XX_FB_HEIGHT - MENU_HELP_Y - MENU_STATUS_H),
        "queue creation wrote outside its status and help bands");
    ok &= check(capture_frame_resume_state(&frame_state) < 0,
                "active queue was admitted to a return descriptor");
    ok &= dirty_framebuffer_matches_full(
        1U, "queued footer dirty render differs from a full render");

    /* On the exact queued item the contextual A action is CANCEL. A second A
     * clears to no intent, and later storage readiness has nothing to send. */
    setup_navigation_test(&batch, VIEW_GAMES);
    storage_ready = 0;
    event.code = BTN_EAST;
    (void)handle_event(&event);
    ok &= check(current_selection_matches_pending(),
                "exact queued game did not expose contextual cancellation");
    memcpy(fake_framebuffer_reference, fake_framebuffer, RG34XX_FB_BYTES);
    action = handle_event(&event);
    ok &= check(action == ACTION_NONE &&
                    pending_launch.kind == PENDING_LAUNCH_NONE &&
                    pending_replacement == PENDING_REPLACEMENT_NONE &&
                    !current_selection_matches_pending() &&
                    memcmp(fake_framebuffer, fake_framebuffer_reference,
                           RG34XX_FB_BYTES) != 0,
                "second A did not visibly cancel the exact queued game");
    ok &= dirty_framebuffer_matches_full(
        1U, "cancel-to-none footer differs from a clean full render");
    storage_ready = 1;
    reset_fake_file(FAKE_FD, 0, 0);
    post_action = ACTION_NONE;
    (void)service_post_input_work(
        1, 0, 0, 0, 0, &post_action, -EAGAIN, 0);
    ok &= check(post_action == ACTION_NONE &&
                    pending_launch.kind == PENDING_LAUNCH_NONE &&
                    !fake_opened_path("bird-launch-request"),
                "storage readiness dispatched a cancelled queue");

    /* Ordinary browsing and page movement retain the exact queued identity.
     * The queue line itself needs no rewrite on each movement. */
    setup_navigation_test(&batch, VIEW_GAMES);
    storage_ready = 0;
    event.code = BTN_EAST;
    (void)handle_event(&event);
    event.code = BTN_DPAD_DOWN;
    (void)handle_event(&event);
    ok &= check(selection == 1U &&
                    pending_launch.kind == PENDING_LAUNCH_GAME &&
                    pending_launch.index == queued_catalog_index &&
                    pending_replacement == PENDING_REPLACEMENT_NONE,
                "navigation changed the exact queued game identity");
    ok &= dirty_framebuffer_matches_full(
        1U, "queued navigation dirty render differs from a full render");

    /* A different content selection arms one non-persistent confirmation.
     * Storage readiness cannot dispatch the old intent while that choice is
     * visible. B restores the ordinary queue without navigating back. */
    setup_navigation_test(&batch, VIEW_GAMES);
    storage_ready = 0;
    event.code = BTN_EAST;
    (void)handle_event(&event);
    event.code = BTN_DPAD_DOWN;
    (void)handle_event(&event);
    memcpy(fake_framebuffer_reference, fake_framebuffer, RG34XX_FB_BYTES);
    event.code = BTN_EAST;
    action = handle_event(&event);
    ok &= check(action == ACTION_NONE &&
                    pending_launch.kind == PENDING_LAUNCH_GAME &&
                    pending_launch.index == queued_catalog_index &&
                    pending_replacement == PENDING_REPLACEMENT_CONFIRM,
                "different game did not arm replacement confirmation");
    ok &= check(
        framebuffer_regions_equal(fake_framebuffer,
                                  fake_framebuffer_reference,
                                  0U, 0U, RG34XX_FB_WIDTH, MENU_STATUS_Y) &&
            !framebuffer_regions_equal(
                fake_framebuffer, fake_framebuffer_reference,
                MENU_FRAME_X, MENU_NOTE2_Y,
                MENU_TOP_BAR_WIDTH, MENU_STATUS_H) &&
            framebuffer_regions_equal(
                fake_framebuffer, fake_framebuffer_reference,
                0U, MENU_NOTE2_Y + MENU_STATUS_H,
                RG34XX_FB_WIDTH,
                MENU_HELP_Y - MENU_NOTE2_Y - MENU_STATUS_H) &&
            !framebuffer_regions_equal(
                fake_framebuffer, fake_framebuffer_reference,
                MENU_FRAME_X, MENU_HELP_Y,
                MENU_TOP_BAR_WIDTH, MENU_STATUS_H) &&
            framebuffer_regions_equal(
                fake_framebuffer, fake_framebuffer_reference,
                0U, MENU_HELP_Y + MENU_STATUS_H,
                RG34XX_FB_WIDTH,
                RG34XX_FB_HEIGHT - MENU_HELP_Y - MENU_STATUS_H),
        "replacement confirmation wrote outside status and help bands");
    storage_ready = 1;
    reset_fake_file(FAKE_FD, 0, 0);
    post_action = ACTION_NONE;
    ok &= check(!pending_launch_dispatch_ready(),
                "confirmation remained eligible for zero-time dispatch polling");
    ok &= check(!service_post_input_work(
                    1, 0, 0, 0, 0, &post_action, -EAGAIN, 0) &&
                    post_action == ACTION_NONE &&
                    pending_launch.kind == PENDING_LAUNCH_GAME &&
                    pending_launch.index == queued_catalog_index &&
                    !fake_opened_path("bird-launch-request"),
                "confirmation allowed the old queue to dispatch");
    action = dispatch_pending_launch();
    ok &= check(action == ACTION_NONE &&
                    pending_launch.kind == PENDING_LAUNCH_GAME &&
                    pending_launch.index == queued_catalog_index &&
                    !fake_opened_path("bird-launch-request"),
                "direct dispatch crossed replacement confirmation");
    event.code = BTN_SOUTH;
    action = handle_event(&event);
    ok &= check(action == ACTION_NONE && selection == 1U &&
                    pending_launch.kind == PENDING_LAUNCH_GAME &&
                    pending_launch.index == queued_catalog_index &&
                    pending_replacement == PENDING_REPLACEMENT_NONE &&
                    pending_launch_dispatch_ready(),
                "B did not keep the exact queued game");
    ok &= dirty_framebuffer_matches_full(
        1U, "B-keep footer differs from a full render");

    /* A confirmation replaces in place while storage is unavailable. There
     * is never a second persistent intent. */
    setup_navigation_test(&batch, VIEW_GAMES);
    storage_ready = 0;
    event.code = BTN_EAST;
    (void)handle_event(&event);
    event.code = BTN_DPAD_DOWN;
    (void)handle_event(&event);
    event.code = BTN_EAST;
    (void)handle_event(&event);
    action = handle_event(&event);
    ok &= check(action == ACTION_NONE &&
                    pending_launch.kind == PENDING_LAUNCH_GAME &&
                    pending_launch.index == queued_catalog_index + 1U &&
                    pending_replacement == PENDING_REPLACEMENT_NONE,
                "A did not replace the queued game in place");
    ok &= dirty_framebuffer_matches_full(
        1U, "A-replace footer differs from a full render");

    /* A D-pad event dismisses the prompt, keeps the queue and performs the
     * requested movement in the same dirty commit. */
    setup_navigation_test(&batch, VIEW_GAMES);
    storage_ready = 0;
    event.code = BTN_EAST;
    (void)handle_event(&event);
    event.code = BTN_DPAD_DOWN;
    (void)handle_event(&event);
    event.code = BTN_EAST;
    (void)handle_event(&event);
    event.code = BTN_DPAD_DOWN;
    (void)handle_event(&event);
    ok &= check(selection == 2U &&
                    pending_launch.kind == PENDING_LAUNCH_GAME &&
                    pending_launch.index == queued_catalog_index &&
                    pending_replacement == PENDING_REPLACEMENT_NONE,
                "D-pad dismissal changed or lost the queued game");
    ok &= dirty_framebuffer_matches_full(
        1U, "D-pad confirmation dismissal differs from a full render");

    /* Media uses the same one-intent replacement contract. */
    setup_navigation_test(&batch, VIEW_MEDIA_ENTRIES);
    storage_ready = 0;
    active_media_category = 0U;
    media_section = CATALOG_MEDIA_SECTION_LISTEN;
    ok &= check(catalog_media_category_entry_count(0U) > 1U,
                "pending-media fixture lacks a replacement entry");
    event.code = BTN_EAST;
    (void)handle_event(&event);
    event.code = BTN_DPAD_DOWN;
    (void)handle_event(&event);
    event.code = BTN_EAST;
    (void)handle_event(&event);
    action = handle_event(&event);
    ok &= check(action == ACTION_NONE &&
                    pending_launch.kind == PENDING_LAUNCH_MEDIA &&
                    pending_launch.active_index == 0U &&
                    pending_launch.index == 1U &&
                    pending_replacement == PENDING_REPLACEMENT_NONE,
                "media replacement did not retain one exact intent");
    ok &= dirty_framebuffer_matches_full(
        1U, "queued media footer differs from a full render");

    /* Foreground dispatch clears the queue before request publication, so the
     * frame captured for content return contains no stale queue UI. */
    setup_navigation_test(&batch, VIEW_GAMES);
    storage_ready = 0;
    event.code = BTN_EAST;
    (void)handle_event(&event);
    storage_ready = 1;
    reset_fake_file(FAKE_FD, 0, 0);
    action = dispatch_pending_launch();
    ok &= check(action == ACTION_LAUNCH &&
                    pending_launch.kind == PENDING_LAUNCH_NONE &&
                    pending_replacement == PENDING_REPLACEMENT_NONE &&
                    fake_opened_path("bird-launch-request") &&
                    capture_frame_resume_state(&frame_state) == 0,
                "pending dispatch left stale queue state in its return frame");
    ok &= dirty_framebuffer_matches_full(
        1U, "post-dispatch footer differs from a clean full render");

    /* Launcher apps receive the same explicit replacement guard. A confirmed
     * app action clears the footer before its resume-state filesystem work. */
    setup_navigation_test(&batch, VIEW_GAMES);
    storage_ready = 0;
    event.code = BTN_EAST;
    (void)handle_event(&event);
    open_test_page(MENU_NODE_MANAGE_CONTROLS, MENU_NODE_MANAGE_CONTROLS_TESTER);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
    draw_interactive_screen();
    reset_fake_file(FAKE_FD, 0, 0);
    event.code = BTN_EAST;
    action = handle_event(&event);
    ok &= check(action == ACTION_NONE &&
                    pending_replacement == PENDING_REPLACEMENT_CONFIRM &&
                    pending_launch.kind == PENDING_LAUNCH_GAME,
                "launcher app bypassed replacement confirmation");
    action = handle_event(&event);
    ok &= check(action == ACTION_NONE && pending_launch.kind == PENDING_LAUNCH_TOOL &&
                    pending_launch.index == MENU_NODE_MANAGE_CONTROLS_TESTER &&
                    !pending_launch_dispatch_ready() &&
                    pending_replacement == PENDING_REPLACEMENT_NONE,
                "confirmed tool exited before the storage acknowledgement");
    storage_ready = 1;
    action = dispatch_pending_launch();
    ok &= check(action == ACTION_INPUT_TESTER &&
                    pending_launch.kind == PENDING_LAUNCH_NONE &&
                    pending_replacement == PENDING_REPLACEMENT_NONE &&
                    capture_frame_resume_state(&frame_state) == 0,
                "confirmed launcher app retained stale queue UI");
    ok &= dirty_framebuffer_matches_full(
        1U, "confirmed launcher-app footer differs from a full render");

    setup_navigation_test(&batch, TEST_PAGE(MENU_NODE_MANAGE_SYSTEM_ABOUT));
    storage_ready = 0;
    open_test_page(MENU_NODE_MANAGE_SYSTEM_ABOUT, MENU_NODE_MANAGE_SYSTEM_ABOUT_LICENSES);
    draw_screen();
    action = handle_event(&event);
    ok &= check(action == ACTION_NONE && pending_launch.kind == PENDING_LAUNCH_TOOL &&
                    current_selection_matches_pending() &&
                    !strcmp(pending_launch_name(&pending_launch), "LICENSES") &&
                    dispatch_pending_launch() == ACTION_NONE &&
                    pending_launch.kind == PENDING_LAUNCH_TOOL,
                "Licenses did not retain the launcher while storage was pending");
    ok &= dirty_framebuffer_matches_full(1U, "queued Licenses footer differs");
    setup_test_framebuffer(1U, fake_framebuffer);
    action = handle_event(&event);
    ok &= check(action == ACTION_NONE && pending_launch.kind == PENDING_LAUNCH_NONE,
                "second A did not cancel the queued tool");
    (void)handle_event(&event);
    (void)handle_back();
    storage_ready = 1;
    reset_fake_file(FAKE_FD, 0, 0);
    action = dispatch_pending_launch();
    ok &= check(action == ACTION_LICENSES &&
                    on_node(MENU_NODE_MANAGE_SYSTEM, MENU_NODE_MANAGE_SYSTEM_ABOUT) && dispatch_pending_launch() == ACTION_NONE &&
                    capture_frame_resume_state(&frame_state) == 0,
                "queued Licenses lost its identity, return page or single dispatch");
    ok &= dirty_framebuffer_matches_full(1U, "dispatched Licenses footer differs");

    return ok;
}

/* A sorted table with the selected game at its far end. Other rows
 * share a picture. The second copy can stop in the middle of a write. */
static int run_art_table_tests(void) {
    static struct {
        struct art_head head;
        struct art_entry entries[ART_MAX_ENTRIES];
    } table;
    static u8 blocks[ART_UNIT + 8U];
    struct art_head torn = { .magic = ART_MAGIC, .serial = 6U, .count = 30000U };
    const long files[] = {TEST_ART_A, TEST_ART_B, TEST_PIX};
    const u32 counts[] = {1U, 16383U, 16384U, 30000U, ART_MAX_ENTRIES};
    u64 target = art_hash(catalog_entry_path(0U));
    int old_ready = storage_ready, ok = 1;
    storage_ready = 1;
    blocks[ART_UNIT] = 19U;
    test_art[1] = (struct test_art_file){&torn, sizeof(torn), 0};
    for (u32 k = 0; k < sizeof(counts) / sizeof(counts[0]); k++) {
        u32 count = counts[k];
        table.head = (struct art_head){.magic = ART_MAGIC, .serial = 5U, .count = count};
        for (u32 i = 0; i < count; i++)
            table.entries[i] = (struct art_entry){.game = i, .width = 4U, .height = 4U};
        table.entries[count - 1U].game = target;
        table.entries[count - 1U].at = 1U;
        table.head.sum = art_sum(&table.head);
        test_art[0] = (struct test_art_file){&table, sizeof(table.head) + count * sizeof(*table.entries), 0};
        test_art[2] = (struct test_art_file){blocks, sizeof(blocks), 0};
        close_art();
        reset_fake_file(-ENOENT, 0, 0);
        set_fake_open_script(files, 3U);
        read_picture(0U);
        ok &= check(picture_width == 4U && picture_height == 4U && picture_blocks[0] == 19U,
                    "the intact table behind a torn one lost its last cover");
        u64 total = test_art[0].bytes;
        ok &= check(total == test_art[0].size, "the table was not read exactly once");
        read_picture(1U);
        ok &= check(!picture_width && test_art[0].bytes == total && test_art[2].bytes == 8U,
                    "a missing cover read pixels or reopened the table");
        test_art[2].size--;
        read_picture(0U);
        ok &= check(!picture_width, "a short picture left a cover on screen");
    }
    close_art();
    /* A page of Favorites can alternate systems. A game page checks
     * for a screenshot even on a card that has none. */
    const long pair[] = {TEST_ART_A, -ENOENT, TEST_PIX, -ENOENT, -ENOENT,
                         TEST_ART_A, -ENOENT, TEST_PIX};
    reset_fake_file(-ENOENT, 0, 0);
    fake_close_calls = 0;
    set_fake_open_script(pair, 8U);
    storage_ready = 0;
    ok &= check(!open_art("GREEN") && !fake_open_calls, "a cover was requested before storage");
    storage_ready = 1;
    ok &= check(open_art("GREEN") && !open_art("GREEN.snap") && open_art("BLUE"),
                "the first pictures in a mixed list were missed");
    u64 total = test_art[0].bytes;
    forget_pictures(); /* the quick panel closed */
    ok &= check(open_art("GREEN") && !open_art("GREEN.snap") && open_art("BLUE") &&
                fake_open_calls == 8U && test_art[0].bytes == total,
                "alternating systems or a missing screenshot reread a table");
    close_art();
    ok &= check(fake_close_calls == 4U, "leaving the list kept a picture file open");

    /* Three full tables cannot all fit. The third replaces the first.
     * The first must be read again, the second must still have its own
     * dimensions and pixels, and all open files must be closed once. */
    static const char *const names[] = {"FIRST", "FIRST.snap", "THIRD"};
    fake_close_calls = 0;
    for (u32 i = 0; i < 3U; i++) {
        table.entries[ART_MAX_ENTRIES - 1U].width = (u16)(8U + i);
        table.head.sum = art_sum(&table.head);
        reset_fake_file(-ENOENT, 0, 0);
        set_fake_open_script(files, 3U);
        ok &= check(open_art(names[i]), "a full table failed to open");
    }
    reset_fake_file(-ENOENT, 0, 0);
    const struct art_entry *kept = open_art(names[1]) ? art_find(current_art->table, target) : NULL;
    ok &= check(kept && kept->width == 9U && !fake_open_calls,
                "wrapping lost the other complete table");
    ok &= check(!open_art(names[0]) && fake_open_calls == 2U,
                "a discarded table still pointed to another system's covers");
    close_art();
    ok &= check(fake_close_calls == 9U, "a replaced table kept a picture file open");

    table.head.count = ART_MAX_ENTRIES + 1U;
    test_art[0].bytes = 0U;
    reset_fake_file(-ENOENT, 0, 0);
    set_fake_open_script(files, 3U);
    read_picture(0U);
    ok &= check(!picture_width && test_art[0].bytes == sizeof(table.head),
                "an oversized table was read past its header");
    close_art();
    table.head.count = 1U;
    table.entries[0] = (struct art_entry){.game = target, .width = ART_WIDTH + 1U, .height = 4U};
    table.head.sum = art_sum(&table.head);
    test_art[0].size = sizeof(table.head) + sizeof(*table.entries);
    test_art[2].bytes = 0;
    reset_fake_file(-ENOENT, 0, 0);
    set_fake_open_script(files, 3U);
    read_picture(0U);
    ok &= check(!picture_width && !test_art[2].bytes, "invalid dimensions reached the pixel reader");
    close_art();

    /* The page reads the facts for its labels. The box underneath
     * those labels should not ask for them a second time. */
    u32 old_view = view, old_system = active_system, old_selection = selection, mode = pictures_mode;
    static u8 page[2U * ART_UNIT];
    const long both[] = {TEST_ART_A, -ENOENT, TEST_PIX, TEST_ART_A, -ENOENT, TEST_PIX};
    table.entries[0].width = 4U;
    table.entries[0].about = 1U;
    table.head.sum = art_sum(&table.head);
    test_art[0].bytes = 0U;
    test_art[2] = (struct test_art_file){page, sizeof(page), 0U};
    setup_test_framebuffer(1U, fake_framebuffer);
    view = VIEW_GAMES;
    active_system = selection = 0U;
    pictures_mode = PICTURES_BESIDE;
    reset_fake_file(-ENOENT, 0, 0);
    set_fake_open_script(both, 6U);
    details_open();
    ok &= check(saver == SAVER_DETAILS && test_art[2].bytes == ART_UNIT + 16U,
                "the game page should read one box, one screenshot and one set of facts");
    details_draw();
    ok &= check(test_art[0].bytes == 2U * test_art[0].size,
                "the game page reopened its picture tables");
    pictures_mode = PICTURES_OFF;
    stop_saver();
    ok &= check(!current_art, "a list with pictures off kept the game page's files");
    close_art();
    /* Even a notice already shown this session, or hidden in Kids,
     * means the scraper has published new files. */
    const char notice[] = "notice 3000 box-art-finished\n";
    const char told[] = "box-art-finished\n";
    const struct fake_read_step updates[] = {
        {sizeof(notice) - 1U, notice}, {3U, "on\n"}, /* the Notifications switch */
        {sizeof(told) - 1U, told}
    };
    u32 lock = menu_lock;
    for (u32 k = 0U; k < 2U; k++) {
        menu_lock = k ? MENU_LOCK_KIDS : 0U;
        reset_fake_file(-ENOENT, 0, 0);
        read_picture(0U);
        ok &= check(current_art && picture_item == 0U, "a missing cover was not remembered");
        reset_fake_file(FAKE_FD, 0, 0);
        const long awake[] = {FAKE_FD, -ENOENT}; /* the message, and no standby file */
        set_fake_open_script(awake, 2U);
        set_fake_read_script(updates, 3U);
        toast_receive();
        ok &= check(!current_art && picture_item == PICTURE_NOT_READ && !toast_now.kind,
                    "a silent scraper completion left a missing cover in the cache");
        close_art();
    }
    /* Saves taken over from a second card: once, with where from. Not for kids, and not
     * with the notes off. */
    for (u32 k = 0U; k < 3U; k++) {
        const char copied[] = "notice 6000 saves-copied KNULLI\n";
        const struct fake_read_step read[] = {{sizeof(copied) - 1U, copied}, {k == 1U ? 4U : 3U, k == 1U ? "off\n" : "on\n"}};
        const long awake[] = {FAKE_FD, -ENOENT};
        menu_lock = k == 2U ? MENU_LOCK_KIDS : 0U;
        toast_now.kind = 0U;
        reset_fake_file(FAKE_FD, 0, 0);
        set_fake_open_script(awake, 2U);
        set_fake_read_script(read, 2U);
        toast_receive();
        ok &= check(k ? !toast_now.kind : toast_now.kind && strstr(toast_now.text, "KNULLI") && strstr(toast_now.text, "SAVES"),
                    "the line about saves from another system");
    }
    toast_now.kind = 0U;
    menu_lock = lock;
    view = old_view;
    active_system = old_system;
    selection = old_selection;
    pictures_mode = mode;
    forget_pictures();
    storage_ready = old_ready;
    return ok;
}

static u32 reference_letter(u32 initial) {
    if (initial >= 'a' && initial <= 'z') initial -= 'a' - 'A';
    return initial >= 'A' && initial <= 'Z' ? initial : 0U;
}

static int run_letter_tests(void) {
    struct catalog_view saved = catalog;
    u32 old_view = view, old_row = selection, system = active_system, category = active_media_category;
    static u32 offsets[CATALOG_ENTRY_CAPACITY];
    static char pool[256][2];
    const char *sets[] = {"01[]~", "AAAAAAAAAA", "!@AZ[", "0129AZ[_~", "ABCDEFGLMNOQSTZ",
                          "bBA?AabB!aZ[z", "!!1AABBCDEZ[~"};
    u32 count, first = 0U, seed = 6207U;
    int ok = 1;
    for (u32 n = 0; n < 256U; n++) pool[n][0] = (char)n;
    catalog.pool = &pool[0][0];
    active_system = active_media_category = 0U;
    catalog.system_counts = catalog.media_category_counts = &count;
    catalog.system_firsts = catalog.media_category_firsts = &first;
    catalog.entry_name_offsets = catalog.media_entry_name_offsets = offsets;
    for (u32 trial = 0; trial < 70U && ok; trial++) {
        u32 which = trial % (sizeof(sets) / sizeof(sets[0]));
        const char *set = sets[which];
        catalog.ordered_initials = which != 5U && trial % 4U != 0U;
        view = trial % 2U ? VIEW_GAMES : VIEW_MEDIA_ENTRIES;
        count = 0U;
        for (const char *p = set; *p; p++) {
            seed = seed * 1664525U + 1013904223U;
            u32 run = (seed >> 12) % 51U;
            while (run--) offsets[count++] = (u32)*p * 2U;
        }
        /* Walk from every row in both directions, including L2 at
         * the start and R2 from the last run. */
        for (selection = 0; selection < count && ok; selection++) {
            u32 next = selection;
            u32 previous = selection ? selection : count;
            u32 initial = reference_letter(offsets[next] / 2U);
            while (next < count && reference_letter(offsets[next] / 2U) == initial) next++;
            initial = reference_letter(offsets[previous - 1U] / 2U);
            while (previous && reference_letter(offsets[previous - 1U] / 2U) == initial) previous--;
            ok &= check(letter_steps(1) == next - selection &&
                        letter_steps(-1) == (selection ? selection : count) - previous,
                        "a letter jump skipped a different group than a row-by-row walk");
        }
    }
    view = VIEW_GAMES;
    catalog.ordered_initials = 1U;
    selection = count = 0U;
    ok &= check(!letter_steps(-1) && !letter_steps(1), "a jump moved in an empty list");
    count = CATALOG_ENTRY_CAPACITY;
    for (u32 i = 0; i < count; i++) offsets[i] = 2U * 'Q';
    offsets[count - 1U] = 2U * 'Z';
    ok &= check(letter_steps(1) == count - 1U && letter_steps(-1) == 1U,
                "a jump missed the last entry in a full list");
    catalog = saved;
    active_system = system;
    active_media_category = category;
    view = old_view;
    selection = old_row;
    return ok;
}

static int run_jump_tests(void) {
    const u32 lengths[] = {1U, 2U, 5U, 9U, 10U, 39U, 1000U, 30000U, 65536U};
    u32 seed = 27491U;
    for (u32 i = 0; i < sizeof(lengths) / sizeof(lengths[0]); i++) {
        u32 count = lengths[i];
        for (u32 n = 0; n < 100U; n++) {
            seed = seed * 1664525U + 1013904223U;
            u32 from = seed % count;
            u32 steps = n == 0U ? 0U : n == 1U ? count : n == 2U ? MENU_PAGE_ROWS
                        : seed >> 16;
            for (int d = -1; d <= 1; d++) {
                u32 row = from;
                for (u32 j = 0; j < steps; j++) {
                    if (d < 0) row = row ? row - 1U : count - 1U;
                    if (d > 0) row = row + 1U == count ? 0U : row + 1U;
                }
                if (!check(moved_row(from, count, d, steps) == row,
                           "a jump landed on a different row than repeated presses")) return 0;
            }
        }
    }
    return 1;
}

static int run_navigation_batch_tests(void) {
    struct navigation_batch batch;
    struct input_event event;
    struct ui_resume_state resume;
    u64 before_hash;
    u32 index;
    int action;
    int ok = 1;

    event.sec = 0;
    event.usec = 0;
    event.type = EV_KEY;
    event.code = BTN_DPAD_DOWN;
    event.value = 1;

    /* A drained burst mutates the final in-memory selection without touching
     * pixels or the filesystem, then publishes one dirty render and one
     * atomic resume replacement at the batch boundary. */
    setup_navigation_test(&batch, VIEW_MENU);
    before_hash = framebuffer_hash();
    for (index = 0; index < 3U; index++)
        action = handle_batched_input_event(&batch, &event);
    ok &= check(action == ACTION_NONE && selection == 3U && batch.active &&
                    batch.event_count == 3U &&
                    framebuffer_hash() == before_hash &&
                    fake_create_calls == 0U && fake_rename_calls == 0U,
                "navigation burst performed work before its batch boundary");
    finish_navigation_batch(&batch);
    ok &= check(!batch.active && selection == 3U &&
                    fake_create_calls == 1U && fake_checkpoint_calls == 1U &&
                    fake_open_path_count == 1U &&
                    strcmp(fake_open_path[0],
                           "bird-launcher-ui-resume") == 0,
                "navigation batch did not commit one resume state");
    ok &= dirty_framebuffer_matches_full(
        1U, "batched navigation pixels differ from a full render");

    /* Press, release and SYN records remain one batch. Neutral traffic must
     * neither flush early nor duplicate the movement. */
    setup_navigation_test(&batch, VIEW_MENU);
    event.type = EV_KEY;
    event.code = BTN_DPAD_DOWN;
    event.value = 1;
    (void)handle_batched_input_event(&batch, &event);
    event.type = 0U;
    event.code = 0U;
    event.value = 0;
    (void)handle_batched_input_event(&batch, &event);
    event.type = EV_KEY;
    event.code = BTN_DPAD_DOWN;
    event.value = 0;
    (void)handle_batched_input_event(&batch, &event);
    ok &= check(batch.active && batch.event_count == 1U && selection == 1U &&
                    fake_create_calls == 0U,
                "release/SYN traffic split or duplicated navigation");
    finish_navigation_batch(&batch);
    ok &= check(fake_create_calls == 1U && fake_checkpoint_calls == 1U,
                "press/release batch did not publish exactly once");

    /* The controller map retains its page and action buttons; batching
     * changes event ordering only. */
    setup_navigation_test(&batch, VIEW_SYSTEMS);
    event.type = EV_KEY;
    event.code = H700_BTN_TR;
    event.value = 1;
    (void)handle_batched_input_event(&batch, &event);
    finish_navigation_batch(&batch);
    ok &= check(selection == SYSTEM_ROWS,
                "page-down mapping changed during batching");
    event.code = BTN_EAST;
    action = handle_batched_input_event(&batch, &event);
    ok &= check(action == ACTION_NONE && view == VIEW_GAMES &&
                    active_system == SYSTEM_ROWS,
                "select mapping changed during batching");
    event.code = BTN_SOUTH;
    action = handle_batched_input_event(&batch, &event);
    ok &= check(action == ACTION_NONE && view == VIEW_SYSTEMS,
                "back mapping changed during batching");
    setup_navigation_test(&batch, VIEW_GAMES);
    storage_ready = 1;
    event.code = BTN_NORTH;
    action = handle_batched_input_event(&batch, &event);
    ok &= check(action == ACTION_NONE && view == VIEW_ADD && !is_favorite(0U),
                "Y did not open the Add to page");
    event.code = BTN_DPAD_DOWN;
    action = handle_batched_input_event(&batch, &event);
    finish_navigation_batch(&batch);
    ok &= check(action == ACTION_NONE && selection == 1U, "Favorites is after New collection");
    event.code = BTN_EAST;
    action = handle_batched_input_event(&batch, &event);
    ok &= check(action == ACTION_NONE && view == VIEW_GAMES && is_favorite(0U),
                "favorite mapping changed during batching");

    /* The explicit cap prevents a permanently busy evdev source from keeping
     * an arbitrarily large unpublished recovery window. */
    setup_navigation_test(&batch, VIEW_MENU);
    event.type = EV_KEY;
    event.code = BTN_DPAD_DOWN;
    event.value = 1;
    for (index = 0; index < NAVIGATION_BATCH_MAX_EVENTS + 1U; index++)
        (void)handle_batched_input_event(&batch, &event);
    ok &= check(batch.active && batch.event_count == 1U &&
                    fake_create_calls == 1U && fake_checkpoint_calls == 1U,
                "navigation batch cap did not publish the first bounded batch");
    finish_navigation_batch(&batch);
    ok &= check(!batch.active && fake_create_calls == 1U &&
                    fake_checkpoint_calls == 2U,
                "navigation tail was not committed after the bounded batch");

    setup_navigation_test(&batch, VIEW_MENU);
    event.type = EV_KEY;
    event.code = BTN_DPAD_DOWN;
    event.value = 1;
    (void)handle_batched_input_event(&batch, &event);
    event.type = 0U;
    event.code = 0U;
    event.value = 0;
    for (index = 1U; index < NAVIGATION_BATCH_MAX_RECORDS; index++)
        (void)handle_batched_input_event(&batch, &event);
    ok &= check(!batch.active && fake_create_calls == 1U &&
                    fake_checkpoint_calls == 1U,
                "non-navigation records bypassed the unpublished-batch cap");

    /* Only a list that is still being read can have no rows. */
    setup_navigation_test(&batch, VIEW_FAVORITES);
    favorites_loaded = 0;
    event.type = EV_KEY;
    event.code = BTN_DPAD_DOWN;
    event.value = 1;
    action = handle_batched_input_event(&batch, &event);
    ok &= check(action == ACTION_NONE && !batch.active && selection == 0U &&
                    fake_create_calls == 0U && fake_rename_calls == 0U,
                "empty view created a phantom navigation batch");

    /* A is an ordering boundary: it flushes navigation first and enters the
     * system selected by the final event in that burst. */
    setup_navigation_test(&batch, VIEW_SYSTEMS);
    (void)handle_batched_input_event(&batch, &event);
    (void)handle_batched_input_event(&batch, &event);
    event.code = BTN_EAST;
    action = handle_batched_input_event(&batch, &event);
    ok &= check(action == ACTION_NONE && !batch.active &&
                    active_system == 2U && view == VIEW_GAMES && selection == 0U &&
                    fake_create_calls == 1U && fake_checkpoint_calls == 2U,
                "selection action did not observe the final batched navigation state");

    /* Y is also ordered after the burst and therefore changes only the final
     * selected game. The physical button mapping itself is unchanged. */
    setup_navigation_test(&batch, VIEW_GAMES);
    storage_ready = 1;
    event.code = BTN_DPAD_DOWN;
    (void)handle_batched_input_event(&batch, &event);
    event.code = BTN_NORTH;
    action = handle_batched_input_event(&batch, &event);
    event.code = BTN_DPAD_DOWN; /* New collection is first, Favorites next */
    action = handle_batched_input_event(&batch, &event);
    event.code = BTN_EAST;
    action = handle_batched_input_event(&batch, &event);
    ok &= check(action == ACTION_NONE && !batch.active && selection == 1U &&
                    !is_favorite(0U) && is_favorite(1U),
                "favorite action did not use the final batched selection");

    /* Pending content is independent of the browsing cursor. It remains exact
     * both before and after the visible movement barrier. */
    setup_navigation_test(&batch, VIEW_GAMES);
    pending_launch.kind = PENDING_LAUNCH_GAME;
    pending_launch.index = 0U;
    event.code = BTN_DPAD_DOWN;
    (void)handle_batched_input_event(&batch, &event);
    ok &= check(pending_launch.kind == PENDING_LAUNCH_GAME && batch.active,
                "pending launch changed before the visible batch commit");
    finish_navigation_batch(&batch);
    ok &= check(pending_launch.kind == PENDING_LAUNCH_GAME &&
                    pending_launch.index == 0U && !batch.active,
                "visible navigation did not retain the pending launch");

    /* B flushes the older movement before changing views, so no uncommitted
     * selection survives across the back-navigation ordering boundary. */
    setup_navigation_test(&batch, VIEW_GAMES);
    pending_launch.kind = PENDING_LAUNCH_GAME;
    pending_launch.index = 0U;
    event.code = BTN_DPAD_DOWN;
    (void)handle_batched_input_event(&batch, &event);
    event.code = BTN_SOUTH;
    action = handle_batched_input_event(&batch, &event);
    ok &= check(action == ACTION_NONE && !batch.active &&
                    pending_launch.kind == PENDING_LAUNCH_GAME &&
                    pending_launch.index == 0U &&
                    view == VIEW_SYSTEMS && selection == active_system,
                "back action crossed an uncommitted navigation batch");

    /* A direct content action may follow a navigation batch, but it can exit
     * only after the final selection's request and resume state both commit. */
    setup_navigation_test(&batch, VIEW_GAMES);
    storage_ready = 1;
    event.code = BTN_DPAD_DOWN;
    (void)handle_batched_input_event(&batch, &event);
    event.code = BTN_EAST;
    action = handle_batched_input_event(&batch, &event);
    ok &= check(action == ACTION_LAUNCH && !batch.active && selection == 1U &&
                    fake_checkpoint_calls == 2U && fake_rename_calls == 0U,
                "content handoff did not commit the final batched selection");

    setup_navigation_test(&batch, VIEW_GAMES);
    storage_ready = 1;
    fake_checkpoint_result = -EIO_LINUX;
    event.code = BTN_EAST;
    action = handle_batched_input_event(&batch, &event);
    ok &= check(action == ACTION_NONE &&
                    pending_launch.kind == PENDING_LAUNCH_NONE &&
                    fake_checkpoint_calls == 2U && !fake_rename_calls &&
                    fake_unlinked_launch_request,
                "launcher exit survived a failed authoritative resume handoff");

    /* A checkpoint replaces the whole record in place. The file is opened
     * once and never truncated, and a failed write reopens it next time. */
    setup_navigation_test(&batch, VIEW_MENU);
    reset_fake_file(FAKE_FD, 0, 0);
    fake_checkpoint_result = -EIO_LINUX;
    fake_close_calls = 0;
    ok &= check(save_ui_resume() < 0 && ui_resume_fd < 0 &&
                    fake_close_calls == 1U && fake_rename_calls == 0U &&
                    fake_unlink_calls == 0U,
                "failed resume write removed the committed record");
    reset_fake_file(FAKE_FD, 0, 0);
    ok &= check(save_ui_resume() == 0 && fake_create_calls == 1U &&
                    strcmp(fake_open_path[0], "bird-launcher-ui-resume") == 0,
                "resume record was not created at its final path");
    fake_syscall_trace_count = 0;
    ok &= check(save_ui_resume() == 0 && fake_syscall_trace_count == 1U &&
                    fake_syscall_trace[0] == 68,
                "a later checkpoint needs more than one system call");

    reset_fake_file(FAKE_FD, 0, 0);
    ok &= check(write_handoff_action(ACTION_LAUNCH) == 0 &&
                    fake_create_calls == 1U && fake_rename_calls == 1U &&
                    strcmp(fake_open_path[0], "bird-launch-action.tmp") == 0 &&
                    strcmp(fake_rename_new_path, "bird-launch-action") == 0,
                "early action was not atomically published before exit");
    reset_fake_file(FAKE_FD, 0, 0);
    fake_write_result = -EIO_LINUX;
    ok &= check(write_handoff_action(ACTION_LAUNCH) < 0 &&
                    fake_rename_calls == 0U && fake_unlink_calls == 1U &&
                    strcmp(fake_unlink_path, "bird-launch-action.tmp") == 0,
                "short/failed early action write was accepted");

    setup_navigation_test(&batch, VIEW_GAMES);
    reset_fake_file(FAKE_FD, 0, 0);
    fake_rename_result = -EIO_LINUX;
    ok &= check(publish_handoff_action(ACTION_LAUNCH) < 0 &&
                    fake_unlinked_launch_request && fake_unlink_calls == 4U &&
                    strcmp(selected_status, "HANDOFF PUBLICATION FAILED") == 0,
                "failed action did not clear both frame paths and launch request");

    /* A valid descriptor survives the read until application() atomically
     * refreshes it. Invalid bytes are also left untouched until that deferred
     * checkpoint, so startup never creates an unlink/write crash window. */
    setup_navigation_test(&batch, VIEW_MENU);
    capture_ui_resume_state(&resume);
    resume.view = VIEW_SYSTEMS;
    resume.active_index = 0U;
    resume.selection = SYSTEM_ROWS + 1U;
    reset_fake_file(FAKE_FD, 0, 0);
    fake_payload = (const char *)&resume;
    fake_payload_bytes = sizeof(resume);
    ok &= check(load_ui_resume() == 1 && view == VIEW_SYSTEMS &&
                    selection == SYSTEM_ROWS + 1U &&
                    viewport_first(view, selection) == SYSTEM_ROWS &&
                    fake_unlink_calls == 0U,
                "valid resume did not reconstruct its fixed page safely");
    resume.view = VIEW_MENU;
    resume.active_index = MENU_NODE_COUNT;
    resume.selection = 0U;
    reset_fake_file(FAKE_FD, 0, 0);
    fake_payload = (const char *)&resume;
    fake_payload_bytes = sizeof(resume);
    ok &= check(load_ui_resume() == 0 && fake_unlink_calls == 0U,
                "invalid resume descriptor was mutated before the barrier");
    reset_fake_file(FAKE_FD, 0, 0);
    ok &= check(save_ui_resume() == 0 && fake_create_calls == 1U &&
                    fake_rename_calls == 0U && fake_unlink_calls == 0U,
                "deferred checkpoint did not replace invalid resume state");

    /* A cold Favorites resume reads only the UI descriptor. Storage parsing
     * and its diagnostics remain deferred until after the interactive frame. */
    setup_navigation_test(&batch, VIEW_MENU);
    capture_ui_resume_state(&resume);
    resume.view = VIEW_FAVORITES;
    resume.active_index = 0U;
    resume.selection = 3U;
    favorites_loaded = 0;
    reset_fake_file(FAKE_FD, 0, 0);
    fake_payload = (const char *)&resume;
    fake_payload_bytes = sizeof(resume);
#ifdef BIRD_PROFILE
    bird_profile_reset();
#endif
    ok &= check(load_ui_resume() == 1 && view == VIEW_FAVORITES &&
                    selection == 3U && fake_open_calls == 1U &&
                    !favorites_loaded,
                "Favorites resume performed storage initialization");
#ifdef BIRD_PROFILE
    ok &= check(bird_profile.pre_barrier_diagnostic_writes == 0U,
                "Favorites resume logged before the interactive barrier");
#endif

    return ok;
}

static int run_back_and_handoff_tests(void) {
    struct navigation_batch batch;
#ifdef BIRD_PROFILE
    const struct bird_profile_render_totals *render;
#endif
    int action;
    int result;
    int ok = 1;

    /* Main-page B returns to PLAY with an ordinary dirty selection update.
     * It remains deliberately absent from the visible footer legend and
     * commits resume state only after the row barrier. */
    setup_navigation_test(&batch, VIEW_MENU);
    selection = 2U;
    pending_launch.kind = PENDING_LAUNCH_GAME;
    pending_launch.index = 4U;

    /* Build the authoritative selection-zero content independently. Pixels
     * outside the two dirty rows remain untouched: Home B is no longer a
     * hidden full-screen recovery command. */
    selected_status = "DIRECT EVDEV INPUT READY";
    setup_test_framebuffer(1U, fake_framebuffer_reference);
    memset(fake_framebuffer_reference, 0xa5, RG34XX_FB_BYTES);
    selection = 0U;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    setup_test_framebuffer(1U, fake_framebuffer);
    selection = 2U;
    selected_status = "DIRECT FRAMEBUFFER READY";
    memset(fake_framebuffer, 0xa5, RG34XX_FB_BYTES);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    memset(fake_framebuffer + 10U * RG34XX_FB_STRIDE + 10U * 4U,
           0xde, 4U);
    memset(fake_framebuffer + 200U * RG34XX_FB_STRIDE + 10U * 4U,
           0xad, 4U);
    memset(fake_framebuffer + 470U * RG34XX_FB_STRIDE + 700U * 4U,
           0xbe, 4U);
    reset_fake_file(FAKE_FD, 0, 0);
#ifdef BIRD_PROFILE
    bird_profile_reset();
    fake_now_ms = 2863;
    BIRD_PROFILE_BEGIN_EVENT();
#endif
    action = handle_back();
#ifdef BIRD_PROFILE
    BIRD_PROFILE_FINISH_EVENT();
    render = &bird_profile.render[PROFILE_RENDER_SELECTION_MOVEMENT];
#endif
    ok &= check(action == ACTION_NONE && view == VIEW_MENU && !menu_page &&
                    selection == 0U &&
                    pending_launch.kind == PENDING_LAUNCH_GAME &&
                    pending_launch.index == 4U &&
                    fake_create_calls == 1U && fake_checkpoint_calls == 1U &&
                    strcmp(selected_status, "DIRECT EVDEV INPUT READY") == 0,
                "main-page B did not return to the top selection");
    ok &= check(framebuffer_regions_equal(
                        fake_framebuffer, fake_framebuffer_reference,
                        MENU_LEFT, MENU_CONTENT_Y,
                        MENU_CONTENT_WIDTH, MENU_CONTENT_H) &&
                    framebuffer_pixel(10U, 10U) == 0xdedededeU &&
                    framebuffer_pixel(10U, 200U) == 0xadadadadU &&
                    framebuffer_pixel(700U, 470U) == 0xbebebebeU,
                "main-page B repainted outside its dirty selection rows");
#ifdef BIRD_PROFILE
    ok &= check(render->commits == 1U && render->pages_written == 1U &&
                    bird_profile.render[PROFILE_RENDER_RECOVERY].commits ==
                        0U,
                "main-page B was not recorded as one selection render");
    ok &= check(bird_profile.input_to_barrier_samples == 1U &&
                    bird_profile.resume_before_barrier == 0U &&
                    bird_profile.barrier_to_resume_samples == 1U &&
                    bird_profile.event_pre_barrier_filesystem_ops == 0U &&
                    bird_profile.event_pre_barrier_diagnostic_writes == 0U,
                "main-page B persisted or logged before its row barrier");
    printf("launcher profile benchmark scenario=home-b-top "
           "renders=%lu logical_pixels=%lu visible_bytes=%lu pages=%lu "
           "physical_bytes=%lu syscalls=%lu\n",
           (unsigned long)render->commits,
           (unsigned long)render->logical_pixels,
           (unsigned long)render->visible_bytes,
           (unsigned long)render->pages_written,
           (unsigned long)render->physical_bytes,
           (unsigned long)bird_profile.syscalls);
#endif
    ok &= check(!action_preserves_frame(action) &&
                    action_preserves_frame(ACTION_LAUNCH) &&
                    action_preserves_frame(ACTION_PORTMASTER) &&
                    action_preserves_frame(ACTION_INPUT_TESTER) &&
                    !action_preserves_frame(ACTION_SHUTDOWN) &&
                    action_preserves_frame(ACTION_SLEEP) &&
                    !action_preserves_frame(ACTION_REBOOT),
                "an action changed whether the menu stays on screen");

    reset_fake_file(FAKE_FD, 0, 0);
    begin_fake_file_write_capture();
    result = write_handoff_action(ACTION_REBOOT);
    end_fake_file_write_capture();
    ok &= check(result == 0 && fake_write_capture_bytes == 3U &&
                    memcmp(fake_write_capture, "14\n", 3U) == 0 &&
                    fake_rename_calls == 1U,
                "reboot handoff did not publish the canonical action");

    reset_fake_file(FAKE_FD, 0, 0);
    begin_fake_file_write_capture();
    result = write_handoff_action(ACTION_INPUT_TESTER);
    end_fake_file_write_capture();
    ok &= check(result == 0 && fake_write_capture_bytes == 3U &&
                    memcmp(fake_write_capture, "15\n", 3U) == 0 &&
                    fake_rename_calls == 1U,
                "input tester handoff did not publish the canonical action");

    /* Whatever a row opens: without its action the start's menu ends for nothing. */
    for (u32 node = 1U; node < MENU_NODE_COUNT; node++) {
        char wanted[4];
        if (menu_node[node].kind != MENU_KIND_OPEN &&
            menu_node[node].kind != MENU_KIND_POWER)
            continue;
        if (node == MENU_NODE_MANAGE_APPEARANCE_TILES || node == MENU_NODE_MANAGE_APPEARANCE_RESET ||
            node == MENU_NODE_MANAGE_SCREEN_BRIGHTNESS ||
            node == MENU_NODE_MANAGE_SCREEN_VOLUME)
            continue; /* the menu's own: they arrange Home and open the panel */
        snprintf(wanted, sizeof(wanted), "%02u\n", (unsigned)menu_node[node].target % 100U);
        reset_fake_file(FAKE_FD, 0, 0);
        begin_fake_file_write_capture();
        result = write_handoff_action(menu_node[node].target);
        end_fake_file_write_capture();
        ok &= check(result == 0 && fake_write_capture_bytes == 3U &&
                        memcmp(fake_write_capture, wanted, 3U) == 0 &&
                        fake_rename_calls == 1U,
                    menu_node[node].key);
    }

    /* B in a system returns to its row. */
    setup_navigation_test(&batch, VIEW_GAMES);
    active_system = 3U;
    selection = 2U;
    reset_fake_file(FAKE_FD, 0, 0);
    action = handle_back();
    ok &= check(action == ACTION_NONE && view == VIEW_SYSTEMS &&
                    selection == 3U && fake_create_calls == 1U &&
                    fake_checkpoint_calls == 1U,
                "B did not return to the row of the open system");

    return ok;
}

/* A press of A on a row, with the card's answer to every read. */
static int press_row(u32 page, u32 node, const char *stored) {
    int action;
    storage_ready = 0;
    (void)go_to_menu_page(page, node);
    storage_ready = 1;
    pending_launch.kind = PENDING_LAUNCH_NONE;
    reset_fake_file(FAKE_FD, stored, 0);
    begin_fake_file_write_capture();
    action = select_current();
    end_fake_file_write_capture();
    return action;
}

/* The setting is the first file written; the menu's return checkpoint
 * follows it. */
static int captured(const char *text) {
    return fake_write_capture_bytes >= strlen(text) &&
           memcmp(fake_write_capture, text, strlen(text)) == 0 &&
           (fake_write_capture_bytes == strlen(text) ||
            fake_write_capture[strlen(text)] != '\n');
}

static int note_is(const char *text) {
    const char *note = selected_note();
    return note && !strcmp(note, text);
}

/* Settings change in place: the page stays open, the file is replaced whole,
 * and nothing happens before the card is up. */
static int run_setting_row_tests(void) {
    enum { DISPLAY = MENU_NODE_MANAGE_SCREEN,
           DIM = MENU_NODE_MANAGE_SCREEN_DIMMING,
           BATTERY = MENU_NODE_MANAGE_BATTERY,
           LIMIT = MENU_NODE_MANAGE_BATTERY_LIMIT,
           PASSTHROUGH = MENU_NODE_MANAGE_BATTERY_PASSTHROUGH,
           POWER = MENU_NODE_MANAGE_GAMES_POWER,
           GAMES = MENU_NODE_MANAGE_GAMES,
           SLEEP = MENU_NODE_MANAGE_BATTERY,
           AUTO = MENU_NODE_MANAGE_BATTERY_AUTO };
    struct input_event event = { .type = EV_KEY, .value = 1 };
    int ok = 1;
    int action;

    setup_test_framebuffer(1U, fake_framebuffer);
    action = press_row(DISPLAY, DIM, "");
    ok &= check(action == ACTION_NONE && on_node(DISPLAY, DIM) && captured("D10") &&
                    fake_rename_calls == 1 &&
                    strstr(fake_rename_new_path, "menu-dim") != 0 &&
                    strcmp(fake_rename_new_path, fake_rename_old_path) != 0 &&
                    !strcmp(row_text(), "DIM THE MENU  OFF") &&
                    note_is("THE SCREEN DOESN'T DIM IN THE MENU"),
                "Menu dimming did not turn off in place");
    action = press_row(DISPLAY, DIM, "D10");
    ok &= check(action == ACTION_NONE && !captured("D10") &&
                    !strcmp(row_text(), "DIM THE MENU  ON"),
                "Menu dimming did not turn back on");

    action = press_row(GAMES, POWER, "");
    ok &= check(action == ACTION_NONE && captured("performance") &&
                    strstr(fake_rename_new_path, "power-mode") != 0,
                "Power did not move from balanced to performance");
    (void)press_row(GAMES, POWER, "performance\n");
    ok &= check(captured("saver") && note_is("LONGER BATTERY LIFE. APPLIES TO THE NEXT GAME"),
                "Power did not move from performance to saver");
    (void)press_row(GAMES, POWER, "saver");
    ok &= check(fake_rename_calls == 0 && fake_unlink_calls >= 1 &&
                    !captured("saver") && !captured("performance") &&
                    !strcmp(row_text(), "PERFORMANCE MODE  BALANCED"),
                "Power did not go back to balanced by removing its file");
    (void)press_row(GAMES, POWER, "turbo");
    ok &= check(captured("performance"),
                "an unknown power mode was not read as balanced");

    /* Without a file the kind of build decides. Every choice is written, off
     * too, so an update to the other kind of build keeps it. */
    open_test_page(SLEEP, AUTO);
    reset_fake_file(FAKE_FD, "", 0);
    (void)read_page_settings();
    ok &= check(!strcmp(row_text(), BIRD_RELEASE_BUILD ? "AUTO SLEEP  10 MIN" : "AUTO SLEEP  OFF"),
                "Auto sleep did not start as its kind of build does");
    (void)press_row(SLEEP, AUTO, "30");
    ok &= check(captured("0") && !fake_unlink_calls &&
                    strstr(fake_rename_new_path, "auto-sleep") != 0 &&
                    !strcmp(row_text(), "AUTO SLEEP  OFF"),
                "Auto sleep off was not written down");
    (void)press_row(SLEEP, AUTO, "0");
    ok &= check(captured("5") && !strcmp(row_text(), "AUTO SLEEP  5 MIN"),
                "a chosen off was not read as off");

    /* Left and right step through the values, both ways. */
    for (int right = 0; right < 2; right++) {
        open_test_page(GAMES, POWER);
        reset_fake_file(FAKE_FD, "", 0);
        begin_fake_file_write_capture();
        event.code = right ? BTN_DPAD_RIGHT : BTN_DPAD_LEFT;
        action = handle_event(&event);
        end_fake_file_write_capture();
        ok &= check(action == ACTION_NONE && on_node(GAMES, POWER) &&
                        captured(right ? "performance" : "saver"),
                    "left or right did not step the setting");
    }

    /* Both battery settings are one record, which only the battery service's
     * reader decodes. */
    (void)press_row(BATTERY, LIMIT, "B1P");
    ok &= check(!fake_rename_calls && note_is("CAN'T READ THE BATTERY"),
                "a damaged battery record was overwritten");
    storage_ready = 1;
    reset_fake_file(FAKE_FD, 0, 0);
    open_test_page(BATTERY, LIMIT);
    for (u32 i = 0U; i < 24U; i++) {
        fake_read_script[i].result = 4;
        fake_read_script[i].payload = "B1\x50\x00";
    }
    fake_read_script_count = 24U;
    begin_fake_file_write_capture();
    (void)select_current();
    end_fake_file_write_capture();
    ok &= check(fake_write_capture_bytes >= 4U &&
                    !memcmp(fake_write_capture, "B1\x55\x00", 4U) &&
                    !strcmp(row_text(), "CHARGE LIMIT  85%") &&
                    note_is("CHARGING STOPS AT THIS LEVEL"),
                "the charge limit was not saved with passthrough");
    reset_fake_file(FAKE_FD, 0, 0);
    open_test_page(BATTERY, PASSTHROUGH);
    for (u32 i = 0U; i < 24U; i++) {
        fake_read_script[i].result = 4;
        fake_read_script[i].payload = "B1\x55\x00";
    }
    fake_read_script_count = 24U;
    begin_fake_file_write_capture();
    (void)select_current();
    end_fake_file_write_capture();
    ok &= check(fake_write_capture_bytes >= 4U &&
                    !memcmp(fake_write_capture, "B1\x55\x01", 4U) &&
                    !strcmp(row_text(), "BYPASS CHARGE  ON"),
                "passthrough was not saved with the charge limit");

    /* The new value shows before the card is written, and a write that
     * fails puts the saved value back. */
    open_test_page(DISPLAY, DIM);
    reset_fake_file(FAKE_FD, "D11", 0);
    fake_rename_result = -5;
    (void)set_setting_value(DIM, 0U);
    setup_test_framebuffer(1U, fake_framebuffer);
    draw_screen();
    memcpy(fake_framebuffer_reference, fake_framebuffer,
           sizeof(fake_framebuffer_reference));
    watch_favorite_create = 1;
    change_setting(1);
    watch_favorite_create = 0;
    ok &= check(favorite_visible_at_create,
                "a setting was written before it was drawn");
    ok &= check(note_is("SETTING NOT SAVED") &&
                    !strcmp(row_text(), "DIM THE MENU  ON"),
                "a failed setting write was not noticed");
    ok &= dirty_framebuffer_matches_full(1U, "a failed setting differs from a full render");

    /* Nothing changes before the card is there, and a setting never queues
     * behind a pending launch or replaces one. */
    pending_launch.kind = PENDING_LAUNCH_TOOL;
    pending_launch.index = MENU_NODE_MANAGE_NETWORK_WIFI;
    ok &= check(launch_of_item(item_on_row(selection)).kind == PENDING_LAUNCH_NONE,
                "a setting row asked to replace a pending app");
    pending_launch.kind = PENDING_LAUNCH_NONE;
    storage_ready = 0;
    setup_test_framebuffer(1U, fake_framebuffer);
    reset_fake_file(FAKE_FD, "", 0);
    begin_fake_file_write_capture();
    action = select_current();
    end_fake_file_write_capture();
    ok &= check(action == ACTION_NONE && fake_rename_calls == 0 &&
                    !captured("D1") &&
                    strcmp(selected_status, "SETTINGS WAIT FOR THE CARD") == 0,
                "a setting changed before the card was ready");

    /* The card comes up under an open page: its values appear. */
    (void)set_setting_value(DIM, SETTING_UNKNOWN);
    setup_test_framebuffer(1U, fake_framebuffer);
    draw_screen();
    storage_ready = 1;
    reset_fake_file(FAKE_FD, "D10", 0);
    for (u32 i = 0U; i < 5U; i++) fake_read_script[i] = (struct fake_read_step){3, "D10"};
    fake_read_script_count = 5U;
    refresh_menu();
    ok &= check(!strcmp(row_text(), "DIM THE MENU  OFF"),
                "an open settings page stayed without a value");
    ok &= dirty_framebuffer_matches_full(1U, "values that arrived differ from a full render");

    /* Moving on and off rows with a line of their own, on every page. */
    for (u32 page = 0U; page < MENU_NODE_COUNT; page++) {
        struct navigation_batch batch;
        if (menu_node[page].kind != MENU_KIND_PAGE ||
            !menu_node_leads_somewhere(page)) continue;
        reset_fake_file(FAKE_FD, "", 0);
        (void)go_to_menu_page(page, 0U);
        for (int direction = -1; direction <= 1; direction += 2) {
            for (u32 step = 0U; step <= menu_row_count; step++) {
                setup_test_framebuffer(1U, fake_framebuffer);
                draw_screen();
                reset_navigation_batch(&batch);
                stage_selection_move(&batch, direction, 1U);
                commit_navigation_batch(&batch);
                ok &= dirty_framebuffer_matches_full(
                    1U, "moving through a page differs from a full render");
            }
        }
        /* And back out, one page at a time. */
        while (menu_page) {
            u32 left = menu_page;
            setup_test_framebuffer(1U, fake_framebuffer);
            draw_screen();
            (void)handle_back();
            ok &= dirty_framebuffer_matches_full(1U, "going back differs from a full render");
            ok &= check(selected_node() == left, "B lost the row it came from");
        }
    }
    return ok;
}

/* A row that needs an optional part (docs/CHOICES.md) is not there on a card
 * that left it out, and the same file can leave out any row. A card that
 * never chose, or whose choice is damaged, has every row. */
static long own_title = FAKE_FD;   /* the switch for a start at the title screen */
static long own_drastic = FAKE_FD; /* the folder a person adds */
static long own_folders = FAKE_FD; /* the index's list of unknown folders */

static menu_mask hidden_by(const char *choices) {
    menu_hidden = 0U;
    storage_ready = 1;
    reset_fake_file(choices ? FAKE_FD : -ENOENT, choices, 0);
    fake_open_script[0] = -ENOENT; /* Home's style, then the tiles */
    fake_open_script[1] = -ENOENT;
    fake_open_script[2] = choices ? FAKE_FD : -ENOENT;
    fake_open_script[3] = own_title;
    fake_open_script[4] = own_drastic;
    fake_open_script[5] = own_folders;
    fake_open_script_count = 6U;
    read_card_menu();
    /* The plain menu has no clock and no second theme, so those rows are
     * always left out. */
    return menu_hidden & ~(menu_mask)1 &
           ~(HIDDEN_BIT(MENU_NODE_MANAGE_APPEARANCE_TOPBAR_CLOCK) |
             HIDDEN_BIT(MENU_NODE_MANAGE_APPEARANCE_COLORS));
}

static int run_card_menu_tests(void) {
#define ROW(name) HIDDEN_BIT(MENU_NODE_##name)
    static char padded[4096];
    const menu_mask ports = ROW(PLAY_PORTS_PORTMASTER), saves = ROW(MANAGE_GAMES_SAVES_IMPORT),
              radios = ROW(MANAGE_NETWORK_WIFI) | ROW(MANAGE_NETWORK_BLUETOOTH) |
                       ROW(PLAY_TOGETHER);
    const struct { const char *choices; menu_mask hidden; } cards[] = {
        {"bird-choices 1\narcade\n-portmaster-runtime\n-save-import\n", ports | saves},
        {0, 0U},
        /* An unlisted part is newer than the choice and was installed. */
        {"bird-choices 1\n", 0U},
        {"bird-choices 1\n-arcade\n-portmaster-runtime\nsave-import\n", ports},
        {"bird-choices 1\nportmaster-runtime\nsave-import\n", 0U},
        {"bird-choices 1\n-save-import-old\n", 0U},
        {"bird-choices 1\n-bluetooth\nsave-import\n-wifi\n", radios},
        {"damaged\n-save-import\n", 0U},
        {padded, ports | saves},
        {"bird-choices 1\n-menu-manage-system\n", ROW(MANAGE_SYSTEM)},
        /* A root goes by taking its tile away, never like this. */
        {"bird-choices 1\n-menu-manage\n-menu-quit\n", 0U},
    };
    struct ui_resume_state resume;
    u8 tile[MENU_TILES], tile_seen[MENU_TILES];
    int ok = 1;

    {
        /* A longer line must not look behind the end of the name. */
        static const char name[16] = "GB";
        ok &= check(line_is("GB", 2U, name) && !line_is("GBxx", 4U, name) &&
                        !line_is("G", 1U, name) && !line_is("GC", 2U, name),
                    "a longer line passed for a shorter name");
    }
    memset(padded, ' ', sizeof(padded) - 2U);
    {
        static const char some[] =
            "bird-choices 1\nds\n-portmaster-runtime\n-save-import\n";
        memcpy(padded, some, sizeof(some) - 1U);
    }
    padded[sizeof(padded) - 2U] = '\n';
    /* Until the card is there nothing of it is asked for, apps included. */
    {
        int ready = storage_ready;
        storage_ready = 0;
        app_rows_read = 0;
        reset_fake_file(FAKE_FD, "bird-apps 1\nrow\tclock\ttools\tCLOCK\nend\t1\n", 0);
        read_card_menu();
        ok &= check(fake_open_calls == 0U && !app_rows_read && menu_node_count == MENU_NODE_COUNT,
                    "the menu asked for apps before the card was there");
        storage_ready = ready;
        app_rows_read = 1; /* recent-games-host.c has their tests */
    }
    for (unsigned i = 0; i < sizeof(cards) / sizeof(cards[0]); i++)
        ok &= check(hidden_by(cards[i].choices) == cards[i].hidden,
                    "the menu did not follow the card's choices");

    /* A page whose rows are all left out goes as well, and the next row
     * opens what it says. */
    (void)hidden_by("bird-choices 1\n-bluetooth\n-save-import\n-wifi\n");
    open_test_page(MENU_NODE_MANAGE, 0U);
    for (u32 row = 0U; row < menu_row_count; row++)
        ok &= check(menu_row[row] != MENU_NODE_MANAGE_NETWORK,
                    "a page with nothing in it is still listed");
    open_test_page(MENU_NODE_MANAGE_GAMES, 0U);
    ok &= check(menu_row_count == 8U &&
                    selected_node() == MENU_NODE_MANAGE_APPLICATIONS_EMULATORS,
                "Saves without Import saves is still listed");
    own_title = -ENOENT;
    ok &= check(hidden_by(0) == ROW(MANAGE_GAMES_START) &&
                    strstr(fake_open_path[3], "bird-data/Bird/dev/title-start"),
                "the row for the title screen is there without its switch");
    own_title = FAKE_FD;
    own_drastic = -ENOENT;
    ok &= check(hidden_by(0) == ROW(MANAGE_GAMES_DS3D) &&
                    strstr(fake_open_path[4], "bird-data/DraStic") &&
                    hidden_by("bird-choices 1\nds\n") == ROW(MANAGE_GAMES_DS3D),
                "the DS 3D row is there without a DraStic");
    own_drastic = FAKE_FD;
    own_folders = -ENOENT;
    ok &= check(hidden_by(0) == ROW(MANAGE_GAMES_FOLDERS) &&
                    strstr(fake_open_path[5], "bird-data/Bird/library/unknown-folders"),
                "Unknown folders is listed with none to show");
    own_folders = FAKE_FD;
    (void)hidden_by("bird-choices 1\n-bluetooth\n");
    ok &= check(press_row(MENU_NODE_MANAGE_NETWORK, 0U, 0) == ACTION_NONE &&
                    menu_page == MENU_NODE_MANAGE_NETWORK_WIFI && page_state == PAGE_ASKED,
                "the row left after a hidden one opens the wrong page");
    (void)handle_back();

    /* The rows survive an app or game: the first frame back is right. */
    capture_ui_resume_state(&resume);
    menu_hidden = 0U;
    open_test_page(MENU_NODE_HOME, 0U);
    reset_fake_file(FAKE_FD, 0, 0);
    fake_payload = (const char *)&resume;
    fake_payload_bytes = sizeof(resume);
    ok &= check(load_ui_resume() == 1 &&
                    (menu_hidden & ~(menu_mask)1) ==
                        (ROW(MANAGE_NETWORK_BLUETOOTH) | ROW(MANAGE_APPEARANCE_TOPBAR_CLOCK) |
                         ROW(MANAGE_APPEARANCE_COLORS)) &&
                    on_node(MENU_NODE_MANAGE_NETWORK, MENU_NODE_MANAGE_NETWORK_WIFI),
                "returning to the menu lost its page or its hidden rows");

    /* Home tiles: any nine roots, as long as Manage and Quit are there. */
    for (u32 i = 0U; i < MENU_TILES; i++) tile[i] = home_tile[i];
    {
        static const struct { const char *text; u8 first, fifth; } tiles[] = {
            {"favorites listen read watch play tools recent manage quit\n",
             MENU_NODE_FAVORITES, MENU_NODE_PLAY},
            /* As the release page fills its fixed room. */
            {"quit listen read watch favorites tools recent manage play\n"
             "                                                                  \n",
             MENU_NODE_QUIT, MENU_NODE_FAVORITES},
            /* Refused whole: Quit is missing, one is there twice, one is
             * unknown, one is short. */
            {"play listen read watch create tools recent manage favorites\n", 0, 0},
            {"play play read watch create tools recent manage quit\n", 0, 0},
            {"games listen read watch create tools recent manage quit\n", 0, 0},
            {"play listen read watch create tools recent manage\n", 0, 0},
        };
        for (u32 i = 0U; i < sizeof(tiles) / sizeof(tiles[0]); i++) {
            for (u32 k = 0U; k < MENU_TILES; k++) home_tile[k] = tile[k];
            reset_fake_file(FAKE_FD, tiles[i].text, 0);
            read_home_tiles();
            ok &= check(home_tile[0] == (tiles[i].first ? tiles[i].first : tile[0]) &&
                            home_tile[4] == (tiles[i].fifth ? tiles[i].fifth : tile[4]),
                        "the home tiles did not follow their file");
        }
    }
    /* The place kept for the next menu carries Home's tiles. A layout chosen
     * since, with another Home of its own, reads them again. */
    for (u32 other = 0U; other < 2U; other++) {
        struct ui_resume_state resume;
        reset_fake_file(FAKE_FD, "quit listen read watch create tools recent manage play\n", 0);
        read_home_tiles();
        open_test_page(MENU_NODE_HOME, MENU_NODE_QUIT);
        capture_ui_resume_state(&resume);
        resume.home_default = HOME_DEFAULT + other;
        reset_fake_file(FAKE_FD, 0, 0);
        fake_payload = (const char *)&resume;
        fake_payload_bytes = sizeof(resume);
        for (u32 k = 0U; k < MENU_TILES; k++) home_tile[k] = tile[k];
        (void)load_ui_resume();
        ok &= check(home_tile[0] == (other ? tile[0] : MENU_NODE_QUIT),
                    "a resumed Home did not follow its layout");
    }
    for (u32 k = 0U; k < MENU_TILES; k++) home_tile[k] = tile[k];
    /* The clock's word makes the first picture right, the card's file decides. */
    {
        static const u32 garbage[] = {0U, 1U, 0xffffffffU, 0x5aa5a55aU, 0x9U};
        static const u8 usual[MENU_TILES] = {1, 2, 3, 4, 5, 6, 7, 8, 9};
        struct startup_work_state work;
        struct frame_resume_state frame;
        u8 changed[MENU_TILES];
        fake_tile_word_there = 1;
        reset_fake_file(FAKE_FD, "quit favorites read watch play tools recent manage listen\n", 0);
        read_home_tiles();
        memcpy(changed, home_tile, sizeof(changed));
        ok &= check(changed[0] == MENU_NODE_QUIT && fake_tile_word_writes == 1U,
                    "the tiles of the card were not remembered");
        memcpy(home_tile, usual, sizeof(usual));
        prepare_startup_resume(&work, &frame, 1);
        ok &= check(fake_tile_word_reads == 1U &&
                        !memcmp(home_tile, changed, sizeof(changed)) &&
                        menu_row[0] == MENU_NODE_QUIT && on_node(MENU_NODE_HOME, MENU_NODE_QUIT),
                    "the first menu of a start does not have the changed tiles");
        /* Another card, whose tiles are the usual ones, corrects both. */
        reset_fake_file(-2, 0, 0);
        read_home_tiles();
        ok &= check(!memcmp(home_tile, usual, sizeof(usual)),
                    "remembered tiles outlived the card they came from");
        memcpy(home_tile, changed, sizeof(changed));
        recall_home_tiles();
        ok &= check(!memcmp(home_tile, usual, sizeof(usual)),
                    "the word still has the tiles of the other card");
        /* A flat battery, or anything else that wrote there. */
        for (u32 i = 0U; i < sizeof(garbage) / sizeof(garbage[0]); i++) {
            fake_tile_word = garbage[i];
            recall_home_tiles();
            ok &= check(!memcmp(home_tile, usual, sizeof(usual)),
                        "a word that holds no tiles changed Home");
        }
        fake_tile_word_there = 0;
        tile_word_fd = -1;
        recall_home_tiles();
        remember_home_tiles();
        ok &= check(!memcmp(home_tile, usual, sizeof(usual)),
                    "tiles depend on the clock's word");
        fake_tile_word_there = 1;
    }
    /* Create has no tile now, and there is nothing in it yet. Without the
     * tile of Listen, Listen is the last row of Manage. */
    for (u32 k = 0U; k < MENU_TILES; k++) home_tile[k] = tile[k];
    home_tile[1] = MENU_NODE_FAVORITES;
    favorites_loaded = 1;
    clear_favorites();
    open_test_page(MENU_NODE_MANAGE, 0U);
    ok &= check(menu_row[menu_row_count - 1U] == MENU_NODE_LISTEN,
                "a root without a tile can't be reached");
    selection = menu_row_count - 1U;
    ok &= check(select_current() == ACTION_NONE && view == VIEW_MEDIA_CATEGORIES,
                "a root without a tile did not open");
    (void)handle_back();
    ok &= check(on_node(MENU_NODE_MANAGE, MENU_NODE_LISTEN),
                "B from a root without a tile went elsewhere");

    for (u32 k = 0U; k < MENU_TILES; k++) home_tile[k] = tile[k];
    menu_hidden = 0U;

    /* Any number of home tiles, and a tile for a system (docs/MENU.md, Tiles). */
    {
        static char text[768], expected[256];
        static struct ui_resume_state note;
        static struct fake_read_step steps[2];
        int ready = storage_ready, favorites = favorites_loaded;
        u32 node, used, rows, collections = collection_count;
        int collections_were = collections_read;
        storage_ready = 1;
        favorites_loaded = 1;
        collections_read = 1;
        collection_count = 0U;
        setup_test_framebuffer(1U, fake_framebuffer);
        snprintf(text, sizeof(text), "play manage quit\nsystem:%s\tMy\tSystem\n",
                 catalog_system_name(0U));
        reset_fake_file(FAKE_FD, text, 0);
        read_home_tiles();
        node = home_tile[3];
        ok &= check(home_count == 4U && node >= HOME_TILE_FIRST &&
                        !strcmp(menu_node[node].label, "MY SYSTEM"),
                    "a system's tile was not read, or kept a tab or small letters");
        open_test_page(MENU_NODE_HOME, node);
        draw_screen();
        ok &= check(menu_row_count == 4U && on_node(MENU_NODE_HOME, node),
                    "a system's tile is not on Home");
        capture_ui_resume_state(&note);

        /* Back from a game started on that tile: the same tile is lit. */
        steps[0] = (struct fake_read_step){sizeof(note), (const char *)&note};
        steps[1] = (struct fake_read_step){(long)strlen(text), text};
        open_test_page(MENU_NODE_MANAGE, 0U);
        reset_fake_file(FAKE_FD, 0, 0);
        set_fake_read_script(steps, 2U);
        ok &= check(load_ui_resume() == 1 && on_node(MENU_NODE_HOME, node),
                    "return from a game did not come back to its Home tile");

        /* The file can't be read after the game: the usual tiles, all named. */
        steps[1] = (struct fake_read_step){-5, 0};
        reset_fake_file(FAKE_FD, 0, 0);
        set_fake_read_script(steps, 2U);
        ok &= check(load_ui_resume() == 1 && home_count == MENU_TILES &&
                        view == VIEW_MENU && !menu_page && !selection,
                    "a lost tile file left the note's tiles on Home");
        for (u32 row = 0U; row < menu_row_count; row++)
            ok &= check(menu_node[menu_row[row]].label != 0, "a tile without a name");
        draw_screen();

        /* Eighteen tiles are taken, nineteen are refused whole. */
        for (u32 items = 7U; items <= 8U; items++) {
            used = (u32)snprintf(text, sizeof(text),
                                 "play listen read watch favorites collections tools "
                                 "recent create manage quit\n");
            for (u32 i = 0U; i < items; i++)
                used += (u32)snprintf(text + used, sizeof(text) - used,
                                      "system:S%u\tS%u\n", i, i);
            reset_fake_file(FAKE_FD, text, 0);
            read_home_tiles();
            ok &= check(home_count == (items == 7U ? HOME_MAX : MENU_TILES),
                        "eighteen tiles were not taken, or nineteen were");
        }

        /* Y on a system adds it, before Manage. */
        reset_fake_file(FAKE_FD, "play manage quit\n", 0);
        read_home_tiles();
        view = VIEW_SYSTEMS;
        selection = 0U;
        open_add();
        rows = add_rows();
        ok &= check(view == VIEW_ADD && rows &&
                        add_item_on_row(rows - 1U) == (ITEM_HOME | HOME_ROW_ON),
                    "Home is not the last row of Add to");
        {
            char name[64];
            u32 n = 0U;
            for (const char *from = catalog_system_name(0U); *from && n < MENU_TEXT_MAX; from++)
                name[n++] = (char)(*from >= 'a' && *from <= 'z' ? *from - 32 : *from);
            name[n] = 0;
            snprintf(expected, sizeof(expected), "play\nsystem:%s\t%s\nmanage quit",
                     catalog_system_name(0U), name);
        }
        selection = rows - 1U;
        reset_fake_file(FAKE_FD, 0, 0);
        fake_capture_file_writes = 1;
        (void)choose_add();
        ok &= check(captured(expected) == 0, "adding a tile wrote another file");

        /* Y on a tile moves it, and takes it off. Manage can't be taken off. */
        reset_fake_file(FAKE_FD, "play manage quit\n", 0);
        read_home_tiles();
        open_test_page(MENU_NODE_HOME, MENU_NODE_PLAY);
        open_add();
        ok &= check(add_item_on_row(0U) == (ITEM_HOME | HOME_ROW_MOVE),
                    "a tile does not offer Move");
        /* Picked up, carried right and put down; then with a card that can't
         * be written, which leaves Home as it was. */
        for (u32 broken = 0U; broken < 2U; broken++) {
            struct input_event key = {0};
            reset_fake_file(FAKE_FD, "play manage quit\n", 0);
            read_home_tiles();
            open_test_page(MENU_NODE_HOME, MENU_NODE_PLAY);
            open_add();
            selection = 0U;
            reset_fake_file(FAKE_FD, 0, 0);
            fake_capture_file_writes = 1;
            fake_rename_result = broken ? -5 : 0;
            (void)choose_add();
            ok &= check(move_mode == MOVE_HOLDING && on_node(MENU_NODE_HOME, MENU_NODE_PLAY),
                        "Move did not pick the tile up");
            key.type = EV_KEY;
            key.value = 1;
            key.code = BTN_DPAD_RIGHT;
            move_input(&key);
            ok &= check(home_tile[1] == MENU_NODE_PLAY && selection == 1U,
                        "the tile was not carried");
            key.code = BTN_EAST;
            move_input(&key);
            ok &= check(!move_mode && home_tile[broken ? 0U : 1U] == MENU_NODE_PLAY &&
                            (broken || captured("manage play quit") == 0),
                        broken ? "a move that was not saved stayed" : "moving wrote another file");
            fake_rename_result = 0;
        }
        reset_fake_file(FAKE_FD, "play manage quit\n", 0);
        read_home_tiles();
        open_test_page(MENU_NODE_HOME, MENU_NODE_PLAY);
        open_add();
        selection = 1U;
        reset_fake_file(FAKE_FD, 0, 0);
        fake_capture_file_writes = 1;
        (void)choose_add();
        ok &= check(captured("manage quit") == 0, "removing a tile wrote another file");
        reset_fake_file(FAKE_FD, "play manage quit\n", 0);
        read_home_tiles();
        open_test_page(MENU_NODE_HOME, MENU_NODE_MANAGE);
        open_add();
        for (u32 row = 0U; row < add_rows(); row++)
            ok &= check(add_item_on_row(row) != (ITEM_HOME | HOME_ROW_ON),
                        "Manage can be taken off Home");

        /* The game on a tile is gone: Y still offers Move, and Home to take it off. */
        {
            struct input_event key = {.type = EV_KEY, .code = BTN_NORTH, .value = 1};
            reset_fake_file(FAKE_FD, "play\n/storage/roms/gba/Gone.gba\tGONE\nmanage quit\n", 0);
            read_home_tiles();
            open_test_page(MENU_NODE_HOME, home_tile[1]);
            (void)handle_event(&key);
            ok &= check(view == VIEW_ADD && add_rows() == 2U &&
                            add_item_on_row(0U) == (ITEM_HOME | HOME_ROW_MOVE) &&
                            add_item_on_row(1U) == (ITEM_HOME | HOME_ROW_ON),
                        "Y does nothing on a tile whose game is gone");
            selection = 1U;
            reset_fake_file(FAKE_FD, 0, 0);
            fake_capture_file_writes = 1;
            if (view == VIEW_ADD) (void)choose_add();
            ok &= check(captured("play manage quit") == 0, "a tile whose game is gone stayed on Home");
        }

        /* The writer stops where the reader does: a file of 4,094 bytes is
         * saved and read, one more byte is not written. */
        {
            static char address[CATALOG_PATH_MAX_BYTES + 1U];
            static const u8 full[] = {HOME_NEW, MENU_NODE_MANAGE, MENU_NODE_QUIT};
            for (u32 length = 4076U; length <= 4077U; length++) {
                memset(address, 'a', length);
                memcpy(address, "system:", 7U);
                address[length] = 0;
                reset_fake_file(FAKE_FD, 0, 0);
                fake_capture_file_writes = 1;
                ok &= check((write_home(full, 3U, address, "NAME") != 0) == (length > 4076U) &&
                                fake_write_capture_bytes ==
                                    (length > 4076U ? 0U : HOME_TEXT_MAX - 2U),
                            "the tile file grew past what is read");
            }
        }

        /* An app under Tools as a tile: it opens, and locked it does not. */
        {
            u32 nodes = menu_node_count, tag = app_rows_tag, locked;
            app_rows_read = 0;
            reset_fake_file(FAKE_FD, "bird-apps 1\nrow\tclock\ttools\tCLOCK\nend\t1\n", 0);
            read_app_rows();
            for (locked = 0U; locked <= MENU_LOCK_KIDS; locked++) {
                reset_fake_file(FAKE_FD, "play manage quit\napp:clock\tCLOCK\n", 0);
                read_home_tiles();
                menu_lock = (u8)locked;
                open_test_page(MENU_NODE_HOME, home_tile[3]);
                reset_fake_file(FAKE_FD, 0, 0);
                if (locked == MENU_LOCK_KIDS) {
                    ok &= check(menu_row_count == 2U, "kids see a Home tile");
                    continue;
                }
                int action = select_current();
                ok &= check(locked ? action == ACTION_NONE && view == VIEW_MENU && !menu_page &&
                                         pending_launch.kind == PENDING_LAUNCH_NONE
                                   : action != ACTION_NONE ||
                                         pending_launch.kind == PENDING_LAUNCH_TOOL,
                            locked ? "a locked app tile started" : "an app tile did not start");
                pending_launch.kind = PENDING_LAUNCH_NONE;
            }
            menu_lock = 0U;
            menu_node_count = nodes;
            app_rows_tag = tag;
        }

        /* The card's tiles arrive with a press waiting: Home stays as seen until
         * it is handled, and the press opens what was lit, kept or gone. */
        {
            static const char *const card[] = {"quit play manage\n", "manage quit\n"};
            int fd = input_fd;
            input_fd = FAKE_FD;
            for (u32 i = 0U; i < 2U; i++) {
                reset_fake_file(FAKE_FD, 0, 0);
                read_home_tiles(); /* the usual nine */
                open_test_page(MENU_NODE_HOME, MENU_NODE_PLAY);
                reset_fake_file(FAKE_FD, card[i], 0);
                read_home_tiles();
                fake_ppoll_result = 1;
                fake_ppoll_revents = POLLIN;
                refresh_menu();
                ok &= check(home_waits && menu_row_count == MENU_TILES - 1U &&
                                on_node(MENU_NODE_HOME, MENU_NODE_PLAY),
                            "new tiles came before the waiting press");
                (void)select_current();
                ok &= check(view == VIEW_MENU && menu_page == MENU_NODE_PLAY,
                            "a waiting press did not open what was seen");
                open_test_page(MENU_NODE_HOME, MENU_NODE_PLAY);
                reset_fake_file(FAKE_FD, card[i], 0);
                read_home_tiles();
                open_test_page(MENU_NODE_HOME, MENU_NODE_PLAY);
            }
            /* Nothing waiting: the highlight stays on the entry, not the place,
             * and is on the first tile if the entry went. */
            for (u32 i = 0U; i < 2U; i++) {
                reset_fake_file(FAKE_FD, 0, 0);
                read_home_tiles();
                open_test_page(MENU_NODE_HOME, MENU_NODE_PLAY);
                reset_fake_file(FAKE_FD, card[i], 0);
                read_home_tiles();
                fake_ppoll_result = 0;
                home_waits = 0U;
                refresh_menu();
                ok &= check(!home_waits && on_node(MENU_NODE_HOME, i ? MENU_NODE_MANAGE
                                                                    : MENU_NODE_PLAY) &&
                                selection == (i ? 0U : 1U),
                            "the highlight did not follow its entry");
            }
            input_fd = fd;
        }

        reset_fake_file(FAKE_FD, 0, 0);
        read_home_tiles();
        open_test_page(MENU_NODE_HOME, 0U);
        selection = 0U;
        storage_ready = ready;
        favorites_loaded = favorites;
        collections_read = collections_were;
        collection_count = collections;
    }
    for (u32 k = 0U; k < MENU_TILES; k++) home_tile[k] = tile[k];
    home_count = MENU_TILES;
#undef ROW

    /* How much memory the kernel keeps back is read from the handheld: each
     * zone's low and high marks, not the per-CPU lists that also have a line
     * called high. */
    {
        static const char zoneinfo[] =
                    "Node 0, zone      DMA\n  pages free     9000\n"
                    "        boost    0\n        min      5632\n"
                    "        low      7040\n        high     8448\n"
                    "        promo    9856\n  pagesets\n"
                    "    cpu: 0\n              high:  567\n"
                    "Node 0, zone   Normal\n        low      0\n"
                    "        high     0\n";
        int storage = storage_dir_fd;
        setup_test_framebuffer(1U, fake_framebuffer);
        open_test_page(MENU_NODE_MANAGE_SYSTEM_ABOUT, MENU_NODE_MANAGE_SYSTEM_ABOUT_RESERVE);
        draw_screen();
        info_text[MENU_INFO_RESERVE][0] = 0;
        storage_dir_fd = FAKE_FD;
        reset_fake_file(FAKE_FD, zoneinfo, 0);
        refresh_page_info();
        storage_dir_fd = storage;
        ok &= check(!strcmp(row_text(), "RAM RESERVE  61 MB") &&
                        note_is("HELPS DEMANDING GAMES RUN WELL"),
                    "the memory row did not show this handheld's reserve");
        ok &= check(strcmp(fake_open_path[fake_open_path_count - 1U],
                           "../proc/zoneinfo") == 0,
                    "the first launcher of a start cannot reach the reserve");
        ok &= dirty_framebuffer_matches_full(1U, "the memory row differs from a full render");
        setup_test_framebuffer(1U, fake_framebuffer);
        fake_create_calls = 0U;
        ok &= check(select_current() == ACTION_NONE && !fake_rename_calls &&
                        pending_launch.kind == PENDING_LAUNCH_NONE &&
                        menu_page == MENU_NODE_MANAGE_SYSTEM_ABOUT,
                    "pressing the memory row did something");
    }

    /* The second slot: what the card there holds, or why nothing shows. */
    {
        static const struct { const char *file, *row, *note; } said[] = {
            { "", "TF SLOT 2  NONE", "INSERT A CARD WITH GAMES" },
            { "reading\n", "TF SLOT 2  READING", "ITS GAMES WILL APPEAR SOON" },
            { "files 1234\n", "TF SLOT 2  1234 FILES", "LISTED WITH CARD 1'S FILES" },
            { "some 7\n", "TF SLOT 2  7 FILES", "SOME SKIPPED. SEE REPORT.TXT" },
            { "format\n", "TF SLOT 2  UNREADABLE", "NEEDS EXFAT, FAT32 OR EXT4" },
            { "a word of a later build\n", "TF SLOT 2  NONE", "INSERT A CARD WITH GAMES" },
            { "files 123456789\n", "TF SLOT 2  FILES", "LISTED WITH CARD 1'S FILES" },
        };
        int storage = storage_dir_fd, watch = catalog_watch_fd;
        _Alignas(8) char bytes[sizeof(struct inotify_event) + 16U] = {0};
        struct inotify_event *event = (struct inotify_event *)bytes;
        setup_test_framebuffer(1U, fake_framebuffer);
        open_test_page(MENU_NODE_MANAGE_SYSTEM_STORAGE, 0U);
        draw_screen();
        storage_dir_fd = FAKE_FD;
        for (u32 i = 0U; i < sizeof(said) / sizeof(said[0]); i++) {
            reset_fake_file(FAKE_FD, said[i].file, 0);
            refresh_page_info();
            ok &= check(!strcmp(row_text(), said[i].row) && note_is(said[i].note),
                        said[i].row);
            ok &= dirty_framebuffer_matches_full(1U, "the second card's row differs from a full render");
            setup_test_framebuffer(1U, fake_framebuffer);
            draw_screen();
        }
        ok &= check(strcmp(fake_open_path[fake_open_path_count - 1U], "second-card.txt") == 0,
                    "the second card's row was read from another place");
        /* Told while the page is open. */
        event->mask = IN_MOVED_TO;
        event->len = 16U;
        strcpy(event->name, SECOND_CARD_STATE);
        catalog_watch_fd = FAKE_FD;
        catalog_refresh_ms = 0U;
        info_text[MENU_INFO_SECOND_CARD][0] = 0;
        reset_fake_file(FAKE_FD, 0, 0);
        fake_payload = bytes;
        fake_payload_bytes = sizeof(bytes);
        ok &= check(service_catalog_watch(POLLIN, 1) && !catalog_refresh_ms &&
                        info_text[MENU_INFO_SECOND_CARD][0],
                    "the row did not follow the card");
        catalog_watch_fd = watch;
        storage_dir_fd = storage;
    }

    /* A card that was read and holds no game: Play says where games go. */
    {
        u32 systems = catalog.system_count, result = catalog_load_result;
        open_test_page(MENU_NODE_HOME, 0U);
        catalog.system_count = 0U;
        catalog_load_result = CATALOG_LOAD_MISSING;
        ok &= check(!note_is("COPY GAMES INTO THE ROMS FOLDER"), "said before the card was read");
        catalog_load_result = CATALOG_LOAD_ADOPTED;
        ok &= check(note_is("COPY GAMES INTO THE ROMS FOLDER"), "an empty card says nothing");
        catalog.system_count = 1U;
        ok &= check(!note_is("COPY GAMES INTO THE ROMS FOLDER"), "said on a card with games");
        catalog.system_count = systems;
        catalog_load_result = result;
    }
    return ok;
}

/* Y opens "Add to"; choose Favorites by identity, but keep Home-only Move first. */
static void mark_favorite(void) {
    struct input_event event = { .type = EV_KEY, .code = BTN_NORTH, .value = 1 };
    (void)handle_event(&event);
    if (view != VIEW_ADD) return;
    /* Set, not pressed: a press writes the menu's checkpoint, and the captured
     * first write has to be the list. */
    for (u32 row = 0U; add_listable && row < add_rows(); row++)
        if (add_item_on_row(row) == (ITEM_NODE | MENU_NODE_FAVORITES)) selection = row;
    event.code = BTN_EAST;
    (void)handle_event(&event);
}

/* Favorites holds anything with an address, kept as lines that a rescan or a
 * missing thing cannot damage. */
static int run_place_favorite_tests(void) {
    static char saved[4096];
    char stored[1024];
    const char *song = catalog_media_entry_path(0U);
    const char *album = catalog_media_category_name(0U);
    int ok = 1;

    storage_ready = 1;
    favorites_loaded = 1;
    clear_favorites();
    setup_test_framebuffer(1U, fake_framebuffer);
    reset_fake_file(FAKE_FD, 0, 0);
    /* Y on a song, an album, a system, an app and a page. */
    view = VIEW_MEDIA_ENTRIES;
    active_media_category = 0U;
    media_section = CATALOG_MEDIA_SECTION_LISTEN;
    selection = 0U;
    draw_screen();
    mark_favorite();
    ok &= dirty_framebuffer_matches_full(1U, "marking a song differs from a full render");
    setup_test_framebuffer(1U, fake_framebuffer);
    view = VIEW_MEDIA_CATEGORIES;
    mark_favorite();
    view = VIEW_SYSTEMS;
    selection = 1U;
    mark_favorite();
    open_test_page(MENU_NODE_TOOLS, MENU_NODE_PLAY_PORTS_PORTMASTER);
    mark_favorite();
    begin_fake_file_write_capture();
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    mark_favorite();
    end_fake_file_write_capture();
    ok &= check(favorite_place_count == 4U && favorite_count == 1U &&
                    is_item_favorite(ITEM_MEDIA) && is_item_favorite(ITEM_CATEGORY) &&
                    is_item_favorite(ITEM_SYSTEM | system_on_row(&catalog, 1U)) &&
                    is_item_favorite(ITEM_NODE | MENU_NODE_PLAY_PORTS_PORTMASTER),
                "Y did not mark a song, an album, a system and an app");
    snprintf(stored, sizeof(stored), "%s\nlisten:%s\nsystem:%s\napp:portmaster\n%s\n",
             song, album, catalog_system_name(system_on_row(&catalog, 1U)),
             catalog_entry_path(0U));
    ok &= check(fake_write_capture_bytes >= strlen(stored) &&
                    !memcmp(fake_write_capture, stored, strlen(stored)),
                "favorites were not saved as addresses");

    /* Settings and the roots are not favorites. */
    open_test_page(MENU_NODE_HOME, 0U);
    mark_favorite(); /* on a tile, row 0 picks it up */
    ok &= check(move_mode == MOVE_HOLDING, "Y then A on a tile did not pick it up");
    move_mark(0);
    move_mode = MOVE_NONE;
    open_test_page(MENU_NODE_MANAGE_NETWORK, 0U);
    mark_favorite();
    ok &= check(favorite_rows() == 5U, "a root or a setting became a favorite");

    /* Read back in the same order, with a missing song and a line from a
     * newer build kept for the next save. */
    snprintf(saved, sizeof(saved), "%s/storage/media/listen/Gone/x.mp3\napp:from-later\n", stored);
    reset_favorites();
    fake_now_ms = 1000000;
    reset_fake_file(FAKE_FD, saved, 0);
    load_favorites();
    ok &= check(favorites_loaded && favorite_place_count == 4U && favorite_count == 1U &&
                    favorites_unresolved && favorite_item(0U) == ITEM_MEDIA &&
                    favorite_item(4U) == 0U,
                "saved favorites came back wrong");

    /* Opened from Favorites, B leads back to that row. */
    ok &= check(menu_parent(MENU_NODE_FAVORITES) == MENU_NODE_PLAY,
                "Favorites without a tile is not in Play");
    view = VIEW_FAVORITES;
    selection = 1U;
    setup_test_framebuffer(1U, fake_framebuffer);
    draw_screen();
    ok &= check(select_current() == ACTION_NONE && view == VIEW_MEDIA_ENTRIES &&
                    active_media_category == 0U,
                "a favorite album did not open");
    ok &= dirty_framebuffer_matches_full(1U, "opening a favorite differs from a full render");
    setup_test_framebuffer(1U, fake_framebuffer);
    (void)handle_back();
    ok &= check(view == VIEW_FAVORITES && selection == 1U,
                "B did not lead back to Favorites");
    selection = 2U;
    (void)select_current();
    ok &= check(view == VIEW_GAMES && active_system == system_on_row(&catalog, 1U),
                "a favorite system did not open");
    (void)handle_back();
    ok &= check(view == VIEW_FAVORITES && selection == 2U,
                "B from a favorite system went elsewhere");
    selection = 3U;
    reset_fake_file(FAKE_FD, 0, 0);
    ok &= check(select_current() == ACTION_PORTMASTER,
                "a favorite app did not open");
    selection = 0U;
    reset_fake_file(FAKE_FD, 0, 0);
    ok &= check(select_current() == ACTION_LAUNCH, "a favorite song did not open");

    /* Taking the last one away leaves the list, not an empty page. */
    clear_favorites();
    favorites_unresolved = 0;
    set_favorite(0U, 1);
    view = VIEW_FAVORITES;
    selection = 0U;
    setup_test_framebuffer(1U, fake_framebuffer);
    draw_screen();
    reset_fake_file(FAKE_FD, 0, 0);
    mark_favorite();
    ok &= check(view == VIEW_MENU && menu_page == MENU_NODE_PLAY && !favorite_rows(),
                "an empty Favorites stayed open");
    ok &= dirty_framebuffer_matches_full(1U, "leaving Favorites differs from a full render");
    ok &= check(menu_row[menu_row_count - 1U] != MENU_NODE_FAVORITES,
                "an empty Favorites is still listed");
    clear_favorites();
    recent_count = 0U;
    return ok;
}

static int home_is(const u32 *node, u32 count) {
    if (view != VIEW_MENU || menu_page || menu_row_count != count) return 0;
    for (u32 i = 0U; i < count; i++)
        if (menu_row[i] != node[i]) return 0;
    return 1;
}

static void press_select(u64 shoulders) {
    struct input_event event = {0};
    event.type = EV_KEY;
    event.value = 1;
    event.code = BTN_SELECT;
    memset(fake_held_keys, 0, sizeof(fake_held_keys));
    fake_held_keys[H700_BTN_TL / 64] = shoulders << (H700_BTN_TL % 64);
    reset_fake_file(FAKE_FD, "", 0);
    (void)handle_event(&event);
}

static void press_key(u16 code) {
    struct input_event event = {0};
    event.type = EV_KEY;
    event.value = 1;
    event.code = code;
    (void)handle_event(&event);
}

/* The optional unlock code: set with four buttons, asked for on the way out. */
static int run_unlock_code_tests(void) {
    struct input_event event = {0};
    int direction = 0;
    u32 steps = 0U;
    int ok = 1;

    menu_lock = 0U;
    open_test_page(MENU_NODE_MANAGE_SYSTEM_MENULOCK, MENU_NODE_MANAGE_SYSTEM_MENULOCK_CODE);
    reset_fake_file(-ENOENT, 0, 0);
    (void)select_current();
    ok &= check(code_state == CODE_NEW, "A on an unset code did not ask for one");
    event.type = EV_KEY;
    event.value = 1;
    event.code = BTN_DPAD_DOWN;
    ok &= check(decode_navigation_event(&event, &direction, &steps) == NAVIGATION_EVENT_NONE,
                "a press of the code would also move the menu");
    reset_fake_file(FAKE_FD, "", 0);
    begin_fake_file_write_capture();
    press_key(BTN_EAST);
    press_key(BTN_DPAD_DOWN);
    press_key(H700_BTN_TL);
    ok &= check(code_state == CODE_NEW && !fake_rename_calls, "a part of a code was kept");
    press_key(H700_BTN_TR);
    end_fake_file_write_capture();
    ok &= check(!code_state && fake_rename_calls == 1U && fake_write_capture_bytes >= 4U &&
                    !memcmp(fake_write_capture, "AFIJ", 4U),
                "the four presses were not kept as the code");

    (void)go_to_menu_page(MENU_NODE_HOME, 0U);
    menu_lock = MENU_LOCK_KIOSK;
    refresh_menu();
    memset(fake_held_keys, 0, sizeof(fake_held_keys));
    fake_held_keys[H700_BTN_TL / 64] = 15UL << (H700_BTN_TL % 64);
    reset_fake_file(FAKE_FD, "AFIJ", 0);
    press_key(BTN_SELECT);
    ok &= check(menu_lock && code_state == CODE_UNLOCK, "the chord did not ask for the code");
    press_key(BTN_EAST);
    press_key(BTN_EAST);
    press_key(BTN_EAST);
    fake_payload_offset = 0U; /* the file is read again */
    press_key(BTN_EAST);
    ok &= check(menu_lock && !code_state && code_wrong && !fake_unlink_calls,
                "a wrong code unlocked");
    press_key(BTN_SELECT);
    press_key(BTN_SELECT); /* gives up */
    ok &= check(menu_lock && !code_state, "Select did not give up");
    fake_payload_offset = 0U;
    press_key(BTN_SELECT);
    ok &= check(code_state == CODE_UNLOCK, "the chord did not ask again");
    press_key(BTN_EAST);
    press_key(BTN_DPAD_DOWN);
    press_key(H700_BTN_TL);
    fake_payload_offset = 0U;
    press_key(H700_BTN_TR);
    ok &= check(!menu_lock && !code_state && fake_unlink_calls &&
                    !strcmp(fake_unlink_path, "lock"),
                "the right code did not unlock");

    /* A damaged file is no code. */
    menu_lock = MENU_LOCK_KIOSK;
    reset_fake_file(FAKE_FD, "A?", 0);
    press_key(BTN_SELECT);
    ok &= check(!menu_lock && !code_state, "a damaged code kept a grown-up out");
    return ok;
}

/* Kid and kiosk mode (docs/MENU.md, Locking the menu). */
static int run_menu_lock_tests(void) {
    static const u32 kiosk[] = {MENU_NODE_PLAY, MENU_NODE_LISTEN, MENU_NODE_READ,
                                MENU_NODE_WATCH, MENU_NODE_RECENT, MENU_NODE_QUIT};
    static const u32 kids[] = {MENU_NODE_FAVORITES, MENU_NODE_QUIT};
    struct navigation_batch batch;
    struct ui_resume_state resume;
    menu_mask hidden = menu_hidden;
    int ok = 1;

    reset_fake_file(-ENOENT, 0, 0);
    ok &= check(read_menu_lock() == 0U && fake_open_calls == 1U, "no lock file");
    reset_fake_file(-EIO_LINUX, 0, 0);
    ok &= check(read_menu_lock() == MENU_LOCK_KIOSK, "a failed open lost the menu lock");
    reset_fake_file(FAKE_FD, 0, -EIO_LINUX);
    ok &= check(read_menu_lock() == MENU_LOCK_KIOSK, "a failed read lost the menu lock");
    reset_fake_file(FAKE_FD, "", 0);
    ok &= check(read_menu_lock() == MENU_LOCK_KIOSK, "an empty file lost the menu lock");
    reset_fake_file(-ENOENT, 0, 0);

    setup_navigation_test(&batch, VIEW_MENU);
    storage_ready = 1;
    recent_loaded = 1;
    recent_count = 0U;
    recent_limit = RECENT_DEFAULT;
    menu_lock = 0U;
    lock_known = 1;
    (void)go_to_menu_page(MENU_NODE_HOME, 0U);

    press_select(7UL); /* three shoulders are not the chord */
    ok &= check(!menu_lock && !fake_rename_calls, "a part of the chord locked the menu");
    press_select(15UL);
    ok &= check(menu_lock == MENU_LOCK_KIOSK && home_is(kiosk, 6U) &&
                    fake_rename_calls == 1U && !strcmp(fake_rename_new_path, "lock"),
                "the chord did not lock the menu as a kiosk and keep it");
    capture_ui_resume_state(&resume);
    ok &= check(resume.lock == MENU_LOCK_KIOSK, "the next menu would start unlocked");
    ok &= check(node_is_hidden(MENU_NODE_PLAY_PORTS_PORTMASTER) &&
                    node_is_hidden(MENU_NODE_MANAGE_NETWORK_WIFI) &&
                    !node_is_hidden(MENU_NODE_PLAY_PORTS),
                "a kiosk hides the wrong rows");
    /* Recent can name what is locked. A does nothing, and Y is gone. */
    view = VIEW_RECENT;
    selection = 0U;
    recent_items[0] = ITEM_NODE | MENU_NODE_MANAGE_CONTROLS_TESTER;
    recent_count = 1U;
    ok &= check(select_current() == ACTION_NONE && !selected_action() &&
                    !selected_can_be_favorite(),
                "a locked row could still be opened or kept");
    recent_count = 0U;
    (void)go_to_menu_page(MENU_NODE_HOME, 0U);
    press_select(15UL);
    ok &= check(!menu_lock && fake_unlink_calls == 1U &&
                    !strcmp(fake_unlink_path, "lock"),
                "the chord did not unlock");

    /* A game page or panel opened on the compiled list must not stay
     * over the locked menu when the card finally arrives. */
    storage_ready = 0;
    view = VIEW_GAMES;
    active_system = selection = 0U;
    reset_fake_file(-ENOENT, 0, 0);
    details_open();
    ok &= check(saver == SAVER_DETAILS, "the early game page did not open");
    storage_ready = 1;
    reset_fake_file(FAKE_FD, "kids", 0);
    apply_menu_lock();
    ok &= check(!saver && home_is(kids, 2U), "a game page stayed over the locked menu");
    stop_saver();
    menu_lock = 0U;
    storage_ready = 0;
    (void)go_to_menu_page(MENU_NODE_HOME, 0U);
    reset_fake_file(-ENOENT, 0, 0);
    ok &= check(quick_open(0), "the early panel did not open");
    storage_ready = 1;
    /* The card says kids: on Home with two rows, and no list of recent things. */
    reset_fake_file(FAKE_FD, "kids", 0);
    apply_menu_lock();
    refresh_menu(); /* as when the card arrives */
    ok &= check(!saver && menu_lock == MENU_LOCK_KIDS && home_is(kids, 2U),
                "kids did not get Favorites and Quit alone");
    stop_saver();
    /* A favorite system whose way back was lost does not lead to all of them. */
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    favorite_exit = 0U;
    (void)handle_back();
    ok &= check(home_is(kids, 2U), "B from a game list left kids outside Home");

    ok &= run_unlock_code_tests();
    menu_lock = 0U;
    menu_hidden = hidden;
    (void)go_to_menu_page(MENU_NODE_HOME, 0U);
    return ok;
}

/* A longer language must not push the button hints past the footer: what is
 * drawn there is never cleared again. */
static int run_help_width_tests(void) {
    static const int word[] = {WORD_PLAY, WORD_OPEN, WORD_ADD_TO, WORD_RANDOM, WORD_PAGE, WORD_BACK};
    static const char *const spanish[] = {"INICIAR", "ABRIR", "AGREGAR A", "AZAR", "PASAR", "VOLVER"};
    const char *english[6];
    struct launcher_palette palette;
    struct navigation_batch batch;
    u32 outside = 0U;
    int ok = 1;

    setup_navigation_test(&batch, VIEW_SYSTEMS);
    storage_ready = 1;
    ok &= check(view_has_pages() && selected_can_be_favorite() && random_scope() != RANDOM_NONE,
                "the widest button hints are not the ones tested");
    for (u32 i = 0U; i < 6U; i++) {
        english[i] = menu_word[word[i]];
        menu_word[word[i]] = spanish[i];
    }
    setup_test_framebuffer(1U, fake_framebuffer);
    load_launcher_palette(&palette);
    memset(fake_framebuffer, 0, RG34XX_FB_BYTES);
    draw_help(&palette);
    for (u32 y = 0U; y < 480U; y++)
        for (u32 x = 0U; x < 720U; x++)
            if (x < MENU_FOOTER_X || x >= MENU_FOOTER_X + MENU_TOP_BAR_WIDTH)
                outside += fake_framebuffer[y * RG34XX_FB_STRIDE + x * 4U] != 0;
    ok &= check(!outside, "Spanish button hints run past the footer");
    for (u32 i = 0U; i < 6U; i++) menu_word[word[i]] = english[i];
    return ok;
}

/* The widest glyph can use 24 rows even when the current language after
 * a selection or a language switch has no wide glyphs. The footer's cached
 * background must include all those rows after the wallpaper is released. */
static int run_footer_wide_restore_tests(void) {
    static u8 glyph[25]; /* one full 12 by 12 wide glyph */
    const u8 *old_glyphs = menu_glyphs;
    u32 old_wide = menu_wide_glyphs;
    struct launcher_palette palette;
    struct navigation_batch batch;
    int ok = 1;
    for (u32 row = 0U; row < 12U; row++) {
        glyph[1U + row * 2U] = 0xffU;
        glyph[2U + row * 2U] = 0x0fU;
    }

    setup_navigation_test(&batch, VIEW_MENU);
    load_launcher_palette(&palette);
    for (u32 mode = 0U; mode < 2U; mode++) {
#ifndef BIRD_TEST_STATIC_BASE_XRGB
        if (mode) break;
#else
        static_base = mode ? fake_static_base : 0;
        static_base_read = 0U;
#endif
        setup_test_framebuffer(1U, fake_framebuffer);
        footer_background_captured = 0;
        note_above = 0U;
        menu_glyphs = 0;
        menu_wide_glyphs = 0U;
        draw_static_base(&palette);
        ok &= check(footer_strip(MENU_NOTE2_TOP + MENU_STATUS_INK_H - 1) &&
                        footer_strip(MENU_HELP_TOP) &&
                        footer_strip(MENU_HELP_TOP + MENU_STATUS_INK_H - 1) &&
                        !footer_strip(MENU_HELP_TOP + MENU_STATUS_INK_H),
                    "game picture missed the edges of wide footer text");
#ifdef BIRD_TEST_STATIC_BASE_XRGB
        if (mode) {
            release_static_base();
            ok &= check(!static_base && footer_background_captured,
                        "wide footer test did not release the backdrop");
        }
#endif
        draw_help(&palette);
        memcpy(fake_framebuffer_reference, fake_framebuffer, RG34XX_FB_BYTES);
        menu_glyphs = glyph;
        menu_wide_glyphs = 1U;
        draw_language_glyph(350, MENU_NOTE2_Y, 1U, 2, 2, 0xfa19efU, 0);
        draw_language_glyph(350, MENU_NOTE2_Y, 0x80U, 2, 2, 0xfa19efU, 0);
        draw_language_glyph(350, MENU_HELP_Y, 1U, 2, 2, 0xfa19efU, 0);
        draw_language_glyph(350, MENU_HELP_Y, 0x80U, 2, 2, 0xfa19efU, 0);
        ok &= check(memcmp(fake_framebuffer, fake_framebuffer_reference,
                          RG34XX_FB_BYTES) != 0, "wide footer test drew no ink");
        /* A wide-to-Latin change cannot choose restoration from the new pack. */
        menu_glyphs = 0;
        menu_wide_glyphs = 0U;
        clear_note();
        redraw_help_region(&palette);
        ok &= check(memcmp(fake_framebuffer, fake_framebuffer_reference,
                          RG34XX_FB_BYTES) == 0,
                    "wide footer ink remained after restoring note and help");
    }
#ifdef BIRD_TEST_STATIC_BASE_XRGB
    /* The palette can be read successfully even if the picture cannot.
     * Every later redraw, including a round trip through a game's picture,
     * must use the color of the actual fallback. */
    setup_test_framebuffer(1U, fake_framebuffer);
    picture_colors.magic = PICTURE_COLORS;
    picture_colors.palette = palette;
    picture_colors.palette.background = color(40, 56, 72);
    static_base = fake_static_base;
    static_base_read = 0U;
    fake_populate_result = -EIO_LINUX;
    draw_startup_base();
    draw_startup_menu_overlay(0);
    fake_populate_result = 0;
    ok &= check(!static_base && !footer_background_captured &&
                    framebuffer_pixel(1U, MENU_FOOTER_Y) == picture_colors.palette.background,
                "an unreadable background lost its selected colors");
    memcpy(fake_framebuffer_reference, fake_framebuffer, RG34XX_FB_BYTES);
    draw_interactive_screen();
    ok &= check(!memcmp(fake_framebuffer, fake_framebuffer_reference, RG34XX_FB_BYTES),
                "redrawing a plain footer lost the picture's color");
    picture_width = picture_height = 8U;
    memset(picture_blocks, 0, art_bytes(8U, 8U));
    wallpaper_kept = 0;
    start_behind();
    ok &= check(behind && wallpaper_kept &&
                    framebuffer_pixel(1U, MENU_FOOTER_Y) != picture_colors.palette.background,
                "the game picture was not drawn");
    restore_wallpaper();
    ok &= check(!memcmp(fake_framebuffer, fake_framebuffer_reference, RG34XX_FB_BYTES),
                "restoring a plain footer lost the picture's color");
    picture_width = picture_height = 0U;
    wallpaper_kept = 0;
    picture_colors.magic = 0;
#endif
    menu_glyphs = old_glyphs;
    menu_wide_glyphs = old_wide;
    footer_background_captured = 0;
    return ok;
}

static int run_menu_tree_tests(void) {
    static const char *const home[MENU_TILES] = {
        "PLAY", "LISTEN", "READ", "WATCH", "CREATE", "TOOLS", "RECENT", "SETTINGS", "QUIT"};
    static const struct { u32 page, node; int action; const char *published; } app[] = {
        {MENU_NODE_TOOLS, MENU_NODE_PLAY_PORTS_PORTMASTER, ACTION_PORTMASTER, "12\n"},
        {MENU_NODE_MANAGE_CONTROLS, MENU_NODE_MANAGE_CONTROLS_TESTER, ACTION_INPUT_TESTER, "15\n"},
        {MENU_NODE_MANAGE_SYSTEM, MENU_NODE_MANAGE_SYSTEM_UPDATES, ACTION_UPDATE, "17\n"},
        {MENU_NODE_MANAGE_GAMES_SAVES, MENU_NODE_MANAGE_GAMES_SAVES_IMPORT, ACTION_IMPORT_SAVES, "19\n"},
        {MENU_NODE_MANAGE_SYSTEM, MENU_NODE_MANAGE_SYSTEM_REPORT, ACTION_PROBLEM_REPORT, "20\n"},
        {MENU_NODE_MANAGE_SYSTEM_ABOUT, MENU_NODE_MANAGE_SYSTEM_ABOUT_LICENSES, ACTION_LICENSES, "24\n"},
        {MENU_NODE_QUIT, MENU_NODE_QUIT_SLEEP, ACTION_SLEEP, "22\n"},
        {MENU_NODE_QUIT, MENU_NODE_QUIT_RESTART, ACTION_REBOOT, "14\n"},
        {MENU_NODE_QUIT, MENU_NODE_QUIT_SHUTDOWN, ACTION_SHUTDOWN, "11\n"},
    };
    struct navigation_batch batch;
    char breadcrumb[64];
    int action;
    int ok = 1;

    setup_navigation_test(&batch, VIEW_MENU);
    storage_ready = 1;
    recent_loaded = 1;
    recent_count = 0U;
    recent_limit = RECENT_DEFAULT;
    refresh_menu();
    /* Create waits for its first app; the others keep their order. */
    ok &= check(current_count() == MENU_TILES - 1U, "Home shows Create without an app");
    for (u32 i = 0U; i < current_count(); i++)
        ok &= check(!strcmp(menu_node_label(menu_row[i]), home[i < 4U ? i : i + 1U]),
                    "Home does not hold its roots in their order");

    /* Apps read behind the first picture bring Create in above Recent. The chosen
     * row stays chosen, one row lower. */
    {
        u32 nodes = menu_node_count, tag = app_rows_tag, row;
        for (row = 0U; menu_row[row] != MENU_NODE_RECENT; row++) {}
        selection = row;
        app_rows_read = 0;
        reset_fake_file(FAKE_FD, "bird-apps 1\nrow\tclock\ttools\tCLOCK\nrow\tkerf\tcreate.music\tKERF\nend\t2\n", 0);
        read_app_rows();
        refresh_menu();
        ok &= check(current_count() == MENU_TILES && menu_row[selection] == MENU_NODE_RECENT && selection == row + 1U,
                    "rows that came late moved the choice to another row");
        menu_node_count = nodes;
        app_rows_tag = tag;
        refresh_menu();
        ok &= check(menu_row[selection] == MENU_NODE_RECENT && selection == row,
                    "rows that went moved the choice to another row");
        selection = 0U;
        reset_fake_file(-ENOENT, 0, 0);
    }

    /* Another root with nothing in it keeps its place, quietly: A does nothing. */
    for (u32 i = 0U; i < current_count(); i++) {
        int empty = menu_row[i] == MENU_NODE_RECENT;
        ok &= check((int)(menu_row_muted >> i & 1U) == empty,
                    "the wrong root is shown as empty");
        if (!empty) continue;
        selection = i;
        setup_test_framebuffer(1U, fake_framebuffer);
        draw_screen();
        ok &= check(select_current() == ACTION_NONE && on_node(0U, menu_row[i]),
                    "an empty root opened a page with nothing to show");
        ok &= dirty_framebuffer_matches_full(1U, "A on an empty root left something behind");
    }

    /* Every page is reachable, no page is empty, no trail is cut off. */
    for (u32 node = 1U; node < MENU_NODE_COUNT; node++) {
        if (menu_node[node].kind != MENU_KIND_PAGE || !menu_node_leads_somewhere(node))
            continue;
        if (node == MENU_NODE_MANAGE_SYSTEM_ABOUT) { /* A opens its own screen */
            static const char none[] = "";
            ok &= check(press_row(menu_parent(node), node, none) == ACTION_ABOUT,
                        "About did not open its screen");
            continue;
        }
        open_test_page(menu_parent(node), node);
        ok &= check(on_node(menu_parent(node), node), "a page is not listed on its parent");
        reset_fake_file(-ENOENT, 0, 0);
        ok &= check(select_current() == ACTION_NONE && view == VIEW_MENU &&
                        menu_page == node && menu_row_count && !selection,
                    "a page did not open on its first row");
        ok &= check(current_breadcrumb(breadcrumb, sizeof(breadcrumb)) &&
                        strlen(breadcrumb) <= 23U &&
                        strstr(breadcrumb, menu_node[node].label) != 0,
                    "a breadcrumb does not end in its page or is too long");
    }

    /* Ports have their own page and are no longer among the systems. */
    view = VIEW_SYSTEMS;
    for (u32 row = 0U; row < current_count(); row++)
        ok &= check((item_on_row(row) & ITEM_INDEX) != ports_system(&catalog) &&
                        row_of_system(system_on_row(&catalog, row)) == row,
                    "Systems still lists Ports or lost a row");
    if (ports_system(&catalog) < catalog.system_count) {
        (void)press_row(MENU_NODE_PLAY_PORTS, MENU_NODE_PLAY_PORTS_INSTALLED, 0);
        ok &= check(view == VIEW_GAMES && active_system == ports_system(&catalog),
                    "Installed did not open the ports");
        (void)handle_back();
        ok &= check(on_node(MENU_NODE_PLAY_PORTS, MENU_NODE_PLAY_PORTS_INSTALLED),
                    "B from the ports did not return to their page");
    }

    for (u32 i = 0U; i < sizeof(app) / sizeof(app[0]); i++) {
        int power = app[i].action == ACTION_REBOOT || app[i].action == ACTION_SHUTDOWN;
        recent_count = 0U;
        action = press_row(app[i].page, app[i].node, 0);
        ok &= check(action == app[i].action && action_preserves_frame(action) == !power,
                    "a row handed off the wrong action or lost its return screen");
        /* Apps head Recent like a game does. Settings screens don't. */
        ok &= check(recent_count == (menu_node[app[i].node].recent) &&
                        (!recent_count || recent_items[0] == (ITEM_NODE | app[i].node)),
                    "the wrong rows count as activity");
        reset_fake_file(FAKE_FD, 0, 0);
        begin_fake_file_write_capture();
        action = write_handoff_action(action);
        end_fake_file_write_capture();
        ok &= check(action == 0 && fake_write_capture_bytes == 3U &&
                        memcmp(fake_write_capture, app[i].published, 3U) == 0,
                    "an action was not published across the early handoff");
    }
    recent_count = 0U;

    ok &= run_setting_row_tests();
    ok &= run_card_menu_tests();
    ok &= run_place_favorite_tests();
    ok &= run_menu_lock_tests();
    open_test_page(MENU_NODE_HOME, 0U);
    return ok;
}

#ifdef BIRD_PROFILE
static void reset_profile_log(void) {
    fake_profile_log_bytes = 0;
    fake_profile_log[0] = 0;
}

static int profile_log_contains(const char *needle) {
    u64 end = fake_profile_log_bytes < PROFILE_LOG_BYTES - 1U
                  ? fake_profile_log_bytes : PROFILE_LOG_BYTES - 1U;
    fake_profile_log[end] = 0;
    return strstr(fake_profile_log, needle) != NULL;
}

static u64 profile_syscall_category_sum(void) {
    u64 total = 0;
    u32 kind;
    for (kind = 0; kind < PROFILE_SYSCALL_KIND_COUNT; kind++)
        total += bird_profile.syscall_kind[kind];
    return total;
}

static void setup_profile_path_anchors(void) {
    runtime_dir_fd = FAKE_FD;
    input_dir_fd = FAKE_FD;
    power_dir_fd = FAKE_FD;
    storage_dir_fd = FAKE_FD;
    config_dir_fd = FAKE_FD;
}

static void reset_profile_storage_diagnostics(void) {
    reset_storage_handoff_state();
}

static int run_profile_tests(void) {
    char favorite_line[CATALOG_PATH_MAX_BYTES + 2U];
    const struct bird_profile_render_totals *render;
    struct navigation_batch batch;
    struct input_event event;
    u64 before_syscalls;
    u64 before_diagnostics;
    u64 prior_input_samples;
    u64 maximum_physical;
    u64 first_storage_report_bytes;
    u64 pending_selection_ns;
    u64 unbatched_physical;
    u64 unbatched_syscalls;
    long open_script[4];
    u32 old_first;
    u32 old_selection;
    unsigned clocks_after_first;
    int action;
    int ok = 1;

    /* Profile mode reports the one deterministic post-signal attempt without
     * adding a retry or altering its readiness result. */
    bird_profile_reset();
    reset_profile_log();
    reset_profile_storage_diagnostics();
    fake_now_ms = 6000;
    reset_fake_file(FAKE_FD, 0, 0);
    open_script[0] = -ENOENT;
    open_script[1] = FAKE_FD;
    set_fake_open_script(open_script, 2U);
    fake_capture_diagnostics = 1;
    receive_storage_handoff_signal();
    fake_capture_diagnostics = 0;
    ok &= check(profile_log_contains(
                    "storage_probe result=failed boot_ms=6000 "
                    "post_signal_attempt=1 stage=storage-dir errno=2") &&
                    profile_log_contains(
                        "storage_source=unavailable config_source=live "
                        "open_errno=2"),
                "first post-signal storage-directory failure lacked errno diagnostics");
    first_storage_report_bytes = fake_profile_log_bytes;
    fake_capture_diagnostics = 1;
    receive_storage_handoff_signal();
    probe_storage();
    fake_capture_diagnostics = 0;
    ok &= check(fake_profile_log_bytes == first_storage_report_bytes,
                "failed storage contract emitted a retry diagnostic");

    reset_profile_log();
    reset_profile_storage_diagnostics();
    fake_now_ms = 7000;
    reset_fake_file(FAKE_FD, 0, 0);
    open_script[0] = FAKE_FD;
    open_script[1] = -EIO_LINUX;
    set_fake_open_script(open_script, 2U);
    fake_capture_diagnostics = 1;
    receive_storage_handoff_signal();
    fake_capture_diagnostics = 0;
    ok &= check(profile_log_contains(
                    "post_signal_attempt=1 stage=config-dir errno=5") &&
                    profile_log_contains(
                        "storage_source=live config_source=unavailable "
                        "open_errno=5"),
                "post-signal configuration-directory failure was misclassified");

    reset_profile_log();
    reset_profile_storage_diagnostics();
    fake_now_ms = 8000;
    reset_fake_file(FAKE_FD, 0, 0);
    open_script[0] = FAKE_FD;
    open_script[1] = FAKE_FD;
    open_script[2] = -EIO_LINUX;
    set_fake_open_script(open_script, 3U);
    fake_capture_diagnostics = 1;
    receive_storage_handoff_signal();
    fake_capture_diagnostics = 0;
    ok &= check(profile_log_contains(
                    "post_signal_attempt=1 stage=rom-root errno=5") &&
                    profile_log_contains(
                        "storage_source=live config_source=live"),
                "post-signal ROM-root failure was misclassified");

    reset_profile_log();
    reset_profile_storage_diagnostics();
    fake_now_ms = 9000;
    reset_fake_file(FAKE_FD, 0, 0);
    open_script[0] = FAKE_FD;
    open_script[1] = FAKE_FD;
    open_script[2] = FAKE_FD;
    open_script[3] = -EIO_LINUX;
    set_fake_open_script(open_script, 4U);
    fake_capture_diagnostics = 1;
    receive_storage_handoff_signal();
    fake_capture_diagnostics = 0;
    ok &= check(profile_log_contains(
                    "post_signal_attempt=1 stage=marker errno=5") &&
                    profile_log_contains(
                        "storage_source=live config_source=live"),
                "marker failure lacked acquired anchor sources and errno");

    reset_profile_log();
    reset_profile_storage_diagnostics();
    fake_now_ms = 10000;
    reset_fake_file(FAKE_FD, 0, 0);
    open_script[0] = FAKE_FD;
    open_script[1] = FAKE_FD;
    open_script[2] = FAKE_FD;
    open_script[3] = FAKE_FD;
    set_fake_open_script(open_script, 4U);
    fake_capture_diagnostics = 1;
    receive_storage_handoff_signal();
    fake_capture_diagnostics = 0;
    ok &= check(storage_ready && profile_log_contains(
                    "storage_probe result=ready boot_ms=10000 "
                    "after_signal=1 post_signal_attempt=1 "
                    "storage_source=live config_source=live"),
                "successful first post-signal probe lacked source diagnostics");
    reset_profile_storage_diagnostics();

    /* Serialization is forbidden until an interactive framebuffer barrier.
     * Sampling and serialization are profiler overhead, not launcher work. */
    bird_profile_reset();
    reset_profile_log();
    fake_now_ms = 1000;
    before_syscalls = bird_profile.syscalls;
    (void)bird_profile_now_ns();
    ok &= check(bird_profile.syscalls == before_syscalls,
                "profile clock sampling changed workload syscall totals");
    bird_profile_emit_startup();
    bird_profile_note_exit_and_emit();
    ok &= check(fake_profile_log_bytes == 0 && bird_profile.output_records == 0,
                "profile output occurred before the interactive barrier");

    /* Phase 5A may publish a noninteractive base, but the readiness barrier
     * cannot become interactive until input is open and menu rows are drawn. */
    setup_test_framebuffer(2U, fake_framebuffer);
    setup_main_view();
    bird_profile_application_entry((u64)fake_now_ms * 1000000UL);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_startup_base();
    ok &= check(!bird_profile.interactive_barrier_seen,
                "noninteractive startup base published readiness");
    fake_now_ms++;
    bird_profile_input_opened();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_startup_menu_overlay(0);
    bird_profile_first_frame_marked();
    before_syscalls = bird_profile.syscalls;
    before_diagnostics = bird_profile.diagnostic_writes;
    bird_profile_emit_startup();
    ok &= check(fake_profile_log_bytes > 0 && bird_profile.output_records >= 2,
                "profile output did not become available after the barrier");
    ok &= check(profile_log_contains(
                    "input_open_to_interactive_barrier_ns=") &&
                    !profile_log_contains(
                        "input_open_to_interactive_barrier_ns="
                        "unavailable:barrier-before-input"),
                "interactive startup barrier did not follow input open");
    ok &= check(profile_log_contains(
                    " frame_fingerprint_physical_bytes_read=0") &&
                    profile_log_contains(
                        " frame_fingerprint_visible_bytes_compared=0") &&
                    profile_log_contains(
                        " frame_fingerprint_pages_read=0"),
                "startup profile omitted retained-frame read accounting");
    ok &= check(profile_log_contains(
                    "framebuffer_format path=diagnostic-fallback ") &&
                    profile_log_contains(
                        "red=16:8:0 green=8:8:0 blue=0:8:0 transp=0:0:0") &&
                    profile_log_contains(
                        "pansteps=1:1:0 stride=2880 smem_len=2764800 ") &&
                    profile_log_contains(
                        "virtual_pages=2 mapped_pages=2 mapped_remainder=0 ") &&
                    profile_log_contains(
                        "renderer_page_policy=diagnostic-recovery"),
                "startup profile omitted exact framebuffer format or page behavior");
    ok &= check(bird_profile.syscalls == before_syscalls &&
                    bird_profile.diagnostic_writes == before_diagnostics,
                "profile serialization changed workload counters");
    render = &bird_profile.render[PROFILE_RENDER_STARTUP_FULL];
    maximum_physical = render->logical_pixels * 4U * 2U;
    ok &= check(render->commits == 2U &&
                    render->logical_pixels >=
                        RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT &&
                    render->logical_pixels <= 500000U,
                "startup render reason or logical-pixel bounds are wrong");
    ok &= check(render->pages_written == 4U &&
                    render->visible_bytes <= render->physical_bytes &&
                    render->physical_bytes <= maximum_physical,
                "startup framebuffer page/byte metrics do not reconcile");

    /* Production uses one exact XRGB8888 page. The Phase 5A fallback renders
     * the honest base, then overlays only pixels made interactive by input. */
    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    setup_main_view();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_startup_base();
    bird_profile_input_opened();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_startup_menu_overlay(0);
    render = &bird_profile.render[PROFILE_RENDER_STARTUP_FULL];
    ok &= check(render->commits == 2U && render->pages_written == 2U &&
                    render->physical_bytes <=
                        STARTUP_FRAMEBUFFER_WRITE_BUDGET,
                "Phase 5A startup exceeded its framebuffer-write budget");
    printf("launcher profile benchmark scenario=phase5a-startup "
           "renders=%lu pages=%lu physical_bytes=%lu budget=%lu\n",
           (unsigned long)render->commits,
           (unsigned long)render->pages_written,
           (unsigned long)render->physical_bytes,
           (unsigned long)STARTUP_FRAMEBUFFER_WRITE_BUDGET);

    /* Once the manifest and hardware gates admit the inherited base, startup
     * writes only the newly interactive menu pixels after input is open. */
    bird_profile_reset();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_startup_menu_overlay(1);
    render = &bird_profile.render[PROFILE_RENDER_STARTUP_FULL];
    ok &= check(render->commits == 1U && render->pages_written == 1U &&
                    render->physical_bytes <=
                        INHERITED_BOOT_FRAME_WRITE_BUDGET,
                "Phase 5B inherited overlay exceeded its write budget");
    printf("launcher profile benchmark scenario=phase5b-inherited-overlay "
           "renders=%lu pages=%lu physical_bytes=%lu budget=%lu\n",
           (unsigned long)render->commits,
           (unsigned long)render->pages_written,
           (unsigned long)render->physical_bytes,
           (unsigned long)INHERITED_BOOT_FRAME_WRITE_BUDGET);

    selected_status = "RETURNED TO PREVIOUS SCREEN";
    bird_profile_reset();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_RECOVERY);
    draw_recovery_update();
    render = &bird_profile.render[PROFILE_RENDER_RECOVERY];
    ok &= check(render->commits == 1U && render->pages_written == 1U &&
                    render->physical_bytes == RG34XX_FB_BYTES &&
                    render->visible_bytes == RG34XX_FB_BYTES &&
                    bird_profile.return_scratch_bytes >= RG34XX_FB_BYTES &&
                    bird_profile.return_scratch_bytes <= STARTUP_FRAMEBUFFER_WRITE_BUDGET &&
                    bird_profile.frame_fingerprint_physical_bytes_read == 0U,
                "return did not replace exactly one page without readback");
    printf("launcher profile benchmark scenario=phase5-recovery "
           "renders=%lu pages=%lu physical_bytes=%lu budget=%lu\n",
           (unsigned long)render->commits,
           (unsigned long)render->pages_written,
           (unsigned long)render->physical_bytes,
           (unsigned long)RECOVERY_FRAMEBUFFER_WRITE_BUDGET);

    /* A small primitive makes the metric definitions exact without pinning a
     * brittle whole-screen write count. */
    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    rectangle(-1, 0, 2, 1, 0U);
    BIRD_PROFILE_BARRIER();
    render = &bird_profile.render[PROFILE_RENDER_STATUS];
    ok &= check(render->commits == 1U && render->logical_pixels == 2U &&
                    render->visible_bytes == 4U &&
                    render->physical_bytes == 4U &&
                    render->pages_written == 1U,
                "small framebuffer metric reconciliation failed");
#ifdef BIRD_PROFILE_DEEP
    ok &= check(bird_profile_deep.clipped_pixels == 1U,
                "deep profiling did not count a clipped pixel");
#endif

    /* Hot-path intervals retain sub-millisecond resolution. */
    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    fake_now_ms = 1500;
    fake_now_sub_ms_ns = 100L;
    BIRD_PROFILE_BEGIN_EVENT();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    rectangle(0, 0, 1, 1, 0U);
    fake_now_sub_ms_ns = 900L;
    BIRD_PROFILE_BARRIER();
    BIRD_PROFILE_FINISH_EVENT();
    ok &= check(bird_profile.input_to_barrier_samples == 1U &&
                    bird_profile.input_to_barrier_total_ns == 800U,
                "input-to-barrier timing lost sub-millisecond precision");
    fake_now_sub_ms_ns = 0;

    /* A D-pad response publishes pixels first. The atomic resume replacement
     * and ordinary diagnostics must be entirely after its render barrier. */
    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    setup_main_view();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
#ifdef BIRD_PROFILE_DEEP
    /* Keep renderer-internal benchmark counters scoped to the input event;
     * aggregate Phase 1 render totals continue to retain both commits. */
    bird_profile_zero(&bird_profile_deep, sizeof(bird_profile_deep));
#endif
    fake_now_ms = 2000;
    reset_fake_file(FAKE_FD, 0, 0);
    event.sec = 0;
    event.usec = 0;
    event.type = EV_KEY;
    event.code = BTN_DPAD_DOWN;
    event.value = 1;
    BIRD_PROFILE_BEGIN_EVENT();
    action = handle_event(&event);
    BIRD_PROFILE_FINISH_EVENT();
    render = &bird_profile.render[PROFILE_RENDER_SELECTION_MOVEMENT];
    ok &= check(action == ACTION_NONE && selection == 1U &&
                    render->commits == 1U,
                "D-pad event did not produce one selection render");
    ok &= check(render->logical_pixels < 100000U &&
                    render->visible_bytes < 400000U &&
                    render->pages_written == 1U &&
                    render->physical_bytes == render->visible_bytes,
                "fixed-page movement exceeded its dirty-region byte bounds");
    ok &= check(bird_profile.input_to_barrier_samples == 1U &&
                    bird_profile.event_pre_barrier_filesystem_ops == 0U &&
                    bird_profile.event_pre_barrier_diagnostic_writes == 0U &&
                    bird_profile.event_pre_barrier_diagnostic_bytes == 0U,
                "movement performed filesystem or diagnostic work before pixels");
    ok &= check(bird_profile.resume_before_barrier == 0U &&
                    bird_profile.barrier_to_resume_samples == 1U &&
                    bird_profile.navigation_events == 1U &&
                    bird_profile.navigation_batches == 1U,
                "post-barrier movement persistence or batch metrics are wrong");
    ok &= check(bird_profile.syscalls < 64U &&
                    profile_syscall_category_sum() == bird_profile.syscalls,
                "movement syscall categories or upper bound are wrong");
    ok &= check(
        bird_profile.event_pre_barrier_syscall_kind[PROFILE_SYSCALL_OPENAT] == 0U &&
            bird_profile.event_pre_barrier_syscall_kind[PROFILE_SYSCALL_CLOSE] == 0U &&
            bird_profile.event_pre_barrier_syscall_kind[PROFILE_SYSCALL_WRITE] == 0U &&
            bird_profile.event_pre_barrier_syscall_kind[PROFILE_SYSCALL_RENAMEAT] == 0U,
        "movement issued a persistence syscall before the framebuffer barrier");
#ifdef BIRD_PROFILE_DEEP
    ok &= check(bird_profile_deep.catalog_iterations == 0U &&
                    bird_profile_deep.string_bytes > 0U &&
                    bird_profile_deep.glyph_lookups > 0U &&
                    bird_profile_deep.rectangle_calls > 0U &&
                    bird_profile_deep.fast_rectangle_calls ==
                        bird_profile_deep.rectangle_calls &&
                    bird_profile_deep.fast_row_spans > 0U &&
                    bird_profile_deep.fast_u64_stores > 0U &&
                    bird_profile_deep.fast_u32_stores +
                            bird_profile_deep.fast_u64_stores * 2U ==
                        render->physical_bytes / RG34XX_FB_BYTES_PER_PIXEL &&
                    bird_profile_deep.fallback_rectangle_calls == 0U &&
                    bird_profile_deep.fallback_pixel_checks == 0U &&
                    bird_profile_deep.fallback_pixel_stores == 0U &&
                    bird_profile_deep.fallback_byte_stores == 0U,
                "deep movement counters are incomplete or scanned the catalog");
#endif
    prior_input_samples = bird_profile.input_to_barrier_samples;
    BIRD_PROFILE_BEGIN_EVENT();
    event.type = EV_KEY;
    event.code = 0U;
    event.value = 0;
    (void)handle_event(&event);
    BIRD_PROFILE_FINISH_EVENT();
    ok &= check(bird_profile.input_to_barrier_samples == prior_input_samples,
                "a later non-render event captured a prior barrier");

    printf("launcher profile benchmark scenario=movement syscalls=%lu "
           "navigation_events=%lu navigation_batches=%lu "
           "filesystem_namespace_before_barrier=%lu "
           "file_writes_before_barrier=%lu closes_before_barrier=%lu "
           "diagnostics_before_barrier=%lu "
           "logical_pixels=%lu visible_bytes=%lu pages=%lu physical_bytes=%lu\n",
           (unsigned long)bird_profile.syscalls,
           (unsigned long)bird_profile.navigation_events,
           (unsigned long)bird_profile.navigation_batches,
           (unsigned long)bird_profile.event_pre_barrier_filesystem_ops,
           (unsigned long)(
               bird_profile.event_pre_barrier_syscall_kind[PROFILE_SYSCALL_WRITE] -
               bird_profile.event_pre_barrier_diagnostic_writes),
           (unsigned long)
               bird_profile.event_pre_barrier_syscall_kind[PROFILE_SYSCALL_CLOSE],
           (unsigned long)bird_profile.event_pre_barrier_diagnostic_writes,
           (unsigned long)render->logical_pixels,
           (unsigned long)render->visible_bytes,
           (unsigned long)render->pages_written,
           (unsigned long)render->physical_bytes);
#ifdef BIRD_PROFILE_DEEP
    printf("launcher profile_deep benchmark scenario=movement string_bytes=%lu "
           "catalog_iterations=%lu glyph_lookups=%lu "
           "rectangle_calls=%lu clipped_pixels=%lu fast_rectangle_calls=%lu "
           "fast_row_spans=%lu fast_u32_stores=%lu fast_u64_stores=%lu "
           "fallback_rectangle_calls=%lu fallback_pixel_checks=%lu "
           "fallback_pixel_stores=%lu fallback_byte_stores=%lu\n",
           (unsigned long)bird_profile_deep.string_bytes,
           (unsigned long)bird_profile_deep.catalog_iterations,
           (unsigned long)bird_profile_deep.glyph_lookups,
           (unsigned long)bird_profile_deep.rectangle_calls,
           (unsigned long)bird_profile_deep.clipped_pixels,
           (unsigned long)bird_profile_deep.fast_rectangle_calls,
           (unsigned long)bird_profile_deep.fast_row_spans,
           (unsigned long)bird_profile_deep.fast_u32_stores,
           (unsigned long)bird_profile_deep.fast_u64_stores,
           (unsigned long)bird_profile_deep.fallback_rectangle_calls,
           (unsigned long)bird_profile_deep.fallback_pixel_checks,
           (unsigned long)bird_profile_deep.fallback_pixel_stores,
           (unsigned long)bird_profile_deep.fallback_byte_stores);
#endif

    /* Keep an unbatched semantic reference as benchmark output, not a brittle
     * exact-count contract. It establishes the work eliminated by coalescing. */
    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    setup_main_view();
    runtime_dir_fd = FAKE_FD;
    reset_fake_file(FAKE_FD, 0, 0);
    event.type = EV_KEY;
    event.code = BTN_DPAD_DOWN;
    event.value = 1;
    BIRD_PROFILE_BEGIN_EVENT();
    (void)handle_event(&event);
    BIRD_PROFILE_FINISH_EVENT();
    BIRD_PROFILE_BEGIN_EVENT();
    (void)handle_event(&event);
    BIRD_PROFILE_FINISH_EVENT();
    BIRD_PROFILE_BEGIN_EVENT();
    (void)handle_event(&event);
    BIRD_PROFILE_FINISH_EVENT();
    render = &bird_profile.render[PROFILE_RENDER_SELECTION_MOVEMENT];
    unbatched_physical = render->physical_bytes;
    unbatched_syscalls = bird_profile.syscalls;
    ok &= check(selection == 3U && render->commits == 3U &&
                    bird_profile.navigation_events == 3U &&
                    bird_profile.navigation_batches == 3U &&
                    bird_profile.barrier_to_resume_samples == 3U,
                "unbatched navigation reference lost its semantic commits");
    printf("launcher profile benchmark scenario=movement-unbatched "
           "events=%lu batches=%lu renders=%lu resume_commits=%lu syscalls=%lu "
           "physical_bytes=%lu\n",
           (unsigned long)bird_profile.navigation_events,
           (unsigned long)bird_profile.navigation_batches,
           (unsigned long)render->commits,
           (unsigned long)bird_profile.barrier_to_resume_samples,
           (unsigned long)unbatched_syscalls,
           (unsigned long)unbatched_physical);

    /* Three already-buffered D-pad edges publish one response and one resume
     * transaction, with no filesystem or diagnostics ahead of the pixels. */
    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    setup_main_view();
    runtime_dir_fd = FAKE_FD;
    reset_navigation_batch(&batch);
    reset_fake_file(FAKE_FD, 0, 0);
    event.type = EV_KEY;
    event.code = BTN_DPAD_DOWN;
    event.value = 1;
    (void)handle_batched_input_event(&batch, &event);
    clocks_after_first = fake_clock_calls;
    (void)handle_batched_input_event(&batch, &event);
    (void)handle_batched_input_event(&batch, &event);
    ok &= check(fake_clock_calls == clocks_after_first,
                "coalesced navigation sampled redundant profile clocks");
    finish_navigation_batch(&batch);
    render = &bird_profile.render[PROFILE_RENDER_SELECTION_MOVEMENT];
    ok &= check(selection == 3U && render->commits == 1U &&
                    bird_profile.navigation_events == 3U &&
                    bird_profile.navigation_batches == 1U &&
                    bird_profile.input_to_barrier_samples == 1U &&
                    bird_profile.barrier_to_resume_samples == 1U &&
                    bird_profile.resume_before_barrier == 0U &&
                    bird_profile.event_pre_barrier_filesystem_ops == 0U &&
                    bird_profile.event_pre_barrier_diagnostic_writes == 0U &&
                    bird_profile.syscalls < 20U &&
                    render->physical_bytes < 400000U &&
                    bird_profile.syscalls < unbatched_syscalls &&
                    render->physical_bytes < unbatched_physical &&
                    fake_create_calls == 1U && fake_checkpoint_calls == 1U,
                "batched movement did not produce one post-barrier transaction");
    printf("launcher profile benchmark scenario=movement-batch "
           "events=%lu batches=%lu renders=%lu resume_commits=%lu syscalls=%lu "
           "filesystem_namespace_before_barrier=%lu "
           "diagnostics_before_barrier=%lu physical_bytes=%lu\n",
           (unsigned long)bird_profile.navigation_events,
           (unsigned long)bird_profile.navigation_batches,
           (unsigned long)render->commits,
           (unsigned long)bird_profile.barrier_to_resume_samples,
           (unsigned long)bird_profile.syscalls,
           (unsigned long)bird_profile.event_pre_barrier_filesystem_ops,
           (unsigned long)bird_profile.event_pre_barrier_diagnostic_writes,
           (unsigned long)render->physical_bytes);
    reset_profile_log();
    bird_profile.interactive_barrier_seen = 1;
    bird_profile_note_exit_and_emit();
    ok &= check(profile_log_contains(
                    "navigation_events=3 navigation_batches=1"),
                "exit profile omitted navigation batch aggregates");

    /* A following action is timestamped and baselined when it is read, before
     * the older navigation batch is flushed. Its interval and syscall scope
     * must describe the same real span. */
    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    clear_favorites();
    favorites_loaded = 1;
    view = VIEW_SYSTEMS;
    selection = 0U;
    selected_status = "CATALOG READY FROM FIRMWARE";
    runtime_dir_fd = FAKE_FD;
    reset_navigation_batch(&batch);
    reset_fake_file(FAKE_FD, 0, 0);
    event.type = EV_KEY;
    event.code = BTN_DPAD_DOWN;
    event.value = 1;
    (void)handle_batched_input_event(&batch, &event);
    event.code = BTN_EAST;
    action = handle_batched_input_event(&batch, &event);
    ok &= check(action == ACTION_NONE && !batch.active &&
                    view == VIEW_GAMES && active_system == 1U &&
                    bird_profile.input_to_barrier_samples == 2U &&
                    bird_profile.barrier_to_resume_samples == 2U &&
                    bird_profile.resume_before_barrier == 0U &&
                    bird_profile.event_pre_barrier_filesystem_ops > 0U &&
                    bird_profile.event_pre_barrier_diagnostic_writes == 0U,
                "mixed navigation/action profile used mismatched interval baselines");

    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    clear_favorites();
    favorites_loaded = 1;
    view = VIEW_FAVORITES;
    selection = 0U;
    reset_navigation_batch(&batch);
    event.type = EV_KEY;
    event.code = BTN_DPAD_DOWN;
    event.value = 1;
    (void)handle_batched_input_event(&batch, &event);
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    rectangle(0, 0, 1, 1, 0U);
    BIRD_PROFILE_BARRIER();
    ok &= check(!batch.active && !bird_profile.event_active &&
                    bird_profile.input_to_barrier_samples == 0U &&
                    bird_profile.navigation_events == 0U &&
                    bird_profile.navigation_batches == 0U,
                "empty view left a profile event active for a later barrier");

    /* Record the current cost of moving within the second logical page. The
     * Phase 3B fixed-page assertion is applied after the production policy is
     * changed, so this same scenario gives a directly comparable baseline. */
    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    view = VIEW_SYSTEMS;
    selection = SYSTEM_ROWS;
    selected_status = "CATALOG READY FROM FIRMWARE";
    reset_fake_file(FAKE_FD, 0, 0);
    BIRD_PROFILE_BEGIN_EVENT();
    move_selection(1, 1U);
    BIRD_PROFILE_FINISH_EVENT();
    ok &= check(selection == SYSTEM_ROWS + 1U,
                "second-page benchmark changed selection semantics");
    ok &= check(
        bird_profile.render[PROFILE_RENDER_SELECTION_MOVEMENT].commits == 1U &&
            bird_profile.render[PROFILE_RENDER_SELECTION_MOVEMENT]
                    .physical_bytes < 400000U &&
            bird_profile.render[PROFILE_RENDER_VIEWPORT_CHANGE].commits == 0U,
        "fixed second page did not retain the dirty selection path");
    printf("launcher profile benchmark scenario=second-page-movement "
           "selection_commits=%lu selection_physical_bytes=%lu "
           "viewport_commits=%lu viewport_physical_bytes=%lu\n",
           (unsigned long)bird_profile
               .render[PROFILE_RENDER_SELECTION_MOVEMENT].commits,
           (unsigned long)bird_profile
               .render[PROFILE_RENDER_SELECTION_MOVEMENT].physical_bytes,
           (unsigned long)bird_profile
               .render[PROFILE_RENDER_VIEWPORT_CHANGE].commits,
           (unsigned long)bird_profile
               .render[PROFILE_RENDER_VIEWPORT_CHANGE].physical_bytes);

    /* Crossing row seven changes the current viewport. */
    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    view = VIEW_SYSTEMS;
    selection = SYSTEM_ROWS - 1U;
    selected_status = "CATALOG READY FROM FIRMWARE";
    reset_fake_file(FAKE_FD, 0, 0);
    BIRD_PROFILE_BEGIN_EVENT();
    move_selection(1, 1U);
    BIRD_PROFILE_FINISH_EVENT();
    render = &bird_profile.render[PROFILE_RENDER_VIEWPORT_CHANGE];
    ok &= check(selection == SYSTEM_ROWS &&
                    render->commits == 1U &&
                    render->logical_pixels < 350000U &&
                    render->physical_bytes < 1400000U &&
                    render->pages_written == 1U,
                "fixed-page boundary was not classified as viewport change");
    printf("launcher profile benchmark scenario=viewport-change "
           "logical_pixels=%lu visible_bytes=%lu pages=%lu physical_bytes=%lu\n",
           (unsigned long)render->logical_pixels,
           (unsigned long)render->visible_bytes,
           (unsigned long)render->pages_written,
           (unsigned long)render->physical_bytes);

    bird_profile_reset();
    setup_test_framebuffer(2U, fake_framebuffer);
    setup_main_view();
    old_selection = selection;
    old_first = viewport_first(view, selection);
    selection = 1U;
    selected_status = "DIRECT EVDEV INPUT READY";
    BIRD_PROFILE_RENDER(PROFILE_RENDER_SELECTION_MOVEMENT);
    draw_selection_update(old_selection, old_first);
    render = &bird_profile.render[PROFILE_RENDER_SELECTION_MOVEMENT];
    ok &= check(render->commits == 1U && render->pages_written == 2U &&
                    render->visible_bytes < render->physical_bytes &&
                    render->physical_bytes == render->visible_bytes * 2U,
                "diagnostic dirty movement lost two-page accounting");
#ifdef BIRD_PROFILE_DEEP
    ok &= check(bird_profile_deep.fast_rectangle_calls == 0U &&
                    bird_profile_deep.fallback_rectangle_calls > 0U &&
                    bird_profile_deep.fallback_pixel_checks > 0U &&
                    bird_profile_deep.fallback_pixel_stores > 0U &&
                    bird_profile_deep.fallback_byte_stores ==
                        render->physical_bytes,
                "diagnostic dirty movement bypassed checked fallback stores");
#endif
    printf("launcher profile benchmark scenario=movement-diagnostic "
           "logical_pixels=%lu visible_bytes=%lu pages=%lu physical_bytes=%lu\n",
           (unsigned long)render->logical_pixels,
           (unsigned long)render->visible_bytes,
           (unsigned long)render->pages_written,
           (unsigned long)render->physical_bytes);

    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    setup_main_view();
    reset_fake_file(FAKE_FD, 0, 0);
    action = select_current();
    ok &= check(action == ACTION_NONE && menu_page == MENU_NODE_PLAY &&
                    bird_profile.render[PROFILE_RENDER_VIEW_CHANGE].commits == 1U,
                "view transition did not use the view-change reason");

    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    open_test_page(MENU_NODE_QUIT, MENU_NODE_QUIT_RESTART);
    selected_status = "QUIT OPTIONS READY";
    action = select_current();
    render = &bird_profile.render[PROFILE_RENDER_STATUS];
    ok &= check(action == ACTION_REBOOT && render->commits == 1U &&
                    render->logical_pixels == 0U &&
                    render->visible_bytes == 0U &&
                    render->physical_bytes == 0U &&
                    render->pages_written == 0U,
                "same-view A selection performed framebuffer traffic");
    printf("launcher profile benchmark scenario=same-view-select "
           "logical_pixels=%lu visible_bytes=%lu pages=%lu physical_bytes=%lu\n",
           (unsigned long)render->logical_pixels,
           (unsigned long)render->visible_bytes,
           (unsigned long)render->pages_written,
           (unsigned long)render->physical_bytes);

    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    setup_main_view();
    toggle_current_favorite();
    render = &bird_profile.render[PROFILE_RENDER_STATUS];
    ok &= check(render->commits == 1U &&
                    render->physical_bytes < 100000U,
                "status-only path did not use the status reason");

    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    clear_favorites();
    favorites_loaded = 1;
    storage_ready = 1;
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    selected_status = "ROM STORAGE READY";
    reset_fake_file(FAKE_FD, 0, 0);
    toggle_current_favorite();
    render = &bird_profile.render[PROFILE_RENDER_STATUS];
    ok &= check(is_favorite(0U) && render->commits == 1U &&
                    render->physical_bytes < 300000U &&
                    render->pages_written == 1U,
                "successful favorite update missed its bounded status render");
    printf("launcher profile benchmark scenario=favorite-toggle "
           "logical_pixels=%lu visible_bytes=%lu pages=%lu physical_bytes=%lu\n",
           (unsigned long)render->logical_pixels,
           (unsigned long)render->visible_bytes,
           (unsigned long)render->pages_written,
           (unsigned long)render->physical_bytes);

    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    setup_main_view();
    battery_percent = 9;
    charging_state = 0;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    bird_profile_reset();
    battery_percent = 100;
    charging_state = 1;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_BATTERY);
    draw_battery_update();
    render = &bird_profile.render[PROFILE_RENDER_BATTERY];
    ok &= check(render->commits == 1U &&
                    render->logical_pixels < 5000U &&
                    render->physical_bytes < 20000U &&
                    render->pages_written == 1U,
                "battery render reason was not recorded");
    printf("launcher profile benchmark scenario=battery "
           "logical_pixels=%lu visible_bytes=%lu pages=%lu physical_bytes=%lu\n",
           (unsigned long)render->logical_pixels,
           (unsigned long)render->visible_bytes,
           (unsigned long)render->pages_written,
           (unsigned long)render->physical_bytes);

    setup_test_framebuffer(1U, fake_framebuffer);
    setup_main_view();
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    fake_now_ms = 1000;
    draw_screen();
    bird_profile_reset();
    fake_now_ms = 3500;
    BIRD_PROFILE_BEGIN_EVENT();
    ok &= check(service_selected_text_scroll(),
                "overflow scroll deadline produced no render");
    BIRD_PROFILE_FINISH_EVENT();
    render = &bird_profile.render[PROFILE_RENDER_TEXT_SCROLL];
    ok &= check(render->commits == 1U && render->pages_written == 1U &&
                    render->logical_pixels >=
                        (u64)MENU_TEXT_WINDOW_WIDTH * MENU_TEXT_WINDOW_H &&
                    render->logical_pixels <
                        (u64)MENU_ROW_WIDTH * MENU_ROW_H &&
                    render->physical_bytes <
                        (u64)MENU_ROW_WIDTH * MENU_ROW_H *
                            RG34XX_FB_BYTES_PER_PIXEL &&
                    render->physical_bytes == render->visible_bytes &&
                    render->physical_bytes ==
                        render->logical_pixels * RG34XX_FB_BYTES_PER_PIXEL &&
                    bird_profile.event_pre_barrier_filesystem_ops == 0U &&
                    bird_profile.event_pre_barrier_diagnostic_writes == 0U,
                "text scroll exceeded its text-window render contract");
    printf("launcher profile benchmark scenario=text-scroll "
           "logical_pixels=%lu visible_bytes=%lu pages=%lu physical_bytes=%lu\n",
           (unsigned long)render->logical_pixels,
           (unsigned long)render->visible_bytes,
           (unsigned long)render->pages_written,
           (unsigned long)render->physical_bytes);

    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    clear_favorites();
    view = VIEW_FAVORITES;
    selection = 0U;
    favorites_loaded = 1;
    selected_status = "FAVORITES READY";
    BIRD_PROFILE_RENDER(PROFILE_RENDER_FAVORITES_COMPLETION);
    draw_content_and_status_update();
    render = &bird_profile.render[PROFILE_RENDER_FAVORITES_COMPLETION];
    ok &= check(render->commits == 1U &&
                    render->physical_bytes < RG34XX_FB_BYTES &&
                    render->pages_written == 1U,
                "Favorites-completion dirty render exceeded one full page");
    BIRD_PROFILE_RENDER(PROFILE_RENDER_RECOVERY);
    draw_screen();
    ok &= check(
        bird_profile.render[PROFILE_RENDER_FAVORITES_COMPLETION].commits == 1U &&
            bird_profile.render[PROFILE_RENDER_RECOVERY].commits == 1U,
        "Favorites-completion or recovery reason was not recorded");

    /* Production Favorites wiring distinguishes a completed publication from
     * a deferred retry while preserving today's redraw behavior. */
    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    reset_storage_handoff_state();
    view = VIEW_FAVORITES;
    selection = 0U;
    favorites_loaded = 0;
    favorite_count = 0U;
    next_favorites_retry = (u64)fake_now_ms + 100U;
    reset_fake_file(FAKE_FD, 0, 0);
    receive_storage_handoff_signal();
    load_favorites_and_update_view();
    ok &= check(
        bird_profile.render[PROFILE_RENDER_STATUS].commits == 0U &&
            bird_profile.render[PROFILE_RENDER_FAVORITES_COMPLETION].commits == 0U,
        "deferred Favorites retry rendered before publication");

    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    reset_storage_handoff_state();
    view = VIEW_FAVORITES;
    selection = 0U;
    favorites_loaded = 0;
    favorite_count = 0U;
    next_favorites_retry = 0;
    reset_fake_file(FAKE_FD, 0, 0);
    receive_storage_handoff_signal();
    snprintf(favorite_line, sizeof(favorite_line), "%s\n", catalog_entry_path(0U));
    reset_fake_file(FAKE_FD, favorite_line, 0);
    load_favorites_and_update_view();
    ok &= check(favorites_loaded && favorite_count == 1U &&
                    bird_profile.render[
                        PROFILE_RENDER_FAVORITES_COMPLETION].commits == 1U,
                "successful Favorites publication lacked its render reason");

    /* An exit without a content selection is explicitly unavailable. */
    bird_profile_reset();
    reset_profile_log();
    setup_test_framebuffer(1U, fake_framebuffer);
    setup_main_view();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    bird_profile_note_exit_and_emit();
    ok &= check(profile_log_contains("selection_to_launcher_exit_ns=unavailable"),
                "non-selection exit serialized a false zero interval");

    /* A direct game launch retains the input-read timestamp through exit. */
    bird_profile_reset();
    reset_profile_log();
    setup_test_framebuffer(1U, fake_framebuffer);
    setup_profile_path_anchors();
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    selected_status = "ROM STORAGE READY";
    storage_ready = 1;
    pending_launch.kind = PENDING_LAUNCH_NONE;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    fake_now_ms = 4000;
    fake_now_sub_ms_ns = 100L;
    reset_fake_file(FAKE_FD, 0, 0);
    event.type = EV_KEY;
    event.code = BTN_EAST;
    event.value = 1;
    BIRD_PROFILE_BEGIN_EVENT();
    action = handle_event(&event);
    BIRD_PROFILE_FINISH_EVENT();
    ok &= check(action == ACTION_LAUNCH && bird_profile.selection_pending &&
                    bird_profile.resume_before_barrier > 0U,
                "direct launch lost its selection or content resume commit");
    ok &= check(
        bird_profile.render[PROFILE_RENDER_STATUS].commits == 1U &&
            bird_profile.render[PROFILE_RENDER_STATUS].physical_bytes == 0U,
        "direct launch performed a same-view framebuffer rewrite");
    fake_now_sub_ms_ns = 900L;
    bird_profile_note_exit_and_emit();
    ok &= check(bird_profile.selection_to_exit_ns == 800U &&
                    !profile_log_contains(
                        "selection_to_launcher_exit_ns=unavailable"),
                "direct selection-to-exit interval was not retained");
    fake_now_sub_ms_ns = 0;

    /* Navigation retains both the queued identity and its originating
     * selection timestamp. */
    bird_profile_reset();
    setup_test_framebuffer(1U, fake_framebuffer);
    setup_profile_path_anchors();
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    selected_status = "CATALOG READY // ROMS MOUNTING";
    storage_ready = 0;
    pending_launch.kind = PENDING_LAUNCH_NONE;
    reset_fake_file(-ENOENT, 0, 0);
    BIRD_PROFILE_BEGIN_EVENT();
    action = handle_event(&event);
    BIRD_PROFILE_FINISH_EVENT();
    ok &= check(action == ACTION_NONE &&
                    pending_launch.kind == PENDING_LAUNCH_GAME &&
                    bird_profile.selection_pending,
                "queued game selection did not retain its timestamp");
    pending_selection_ns = bird_profile.selection_ns;
    move_selection(1, 1U);
    ok &= check(pending_launch.kind == PENDING_LAUNCH_GAME &&
                    pending_launch.index == 0U &&
                    bird_profile.selection_pending &&
                    bird_profile.selection_ns == pending_selection_ns,
                "navigation changed the queued selection timestamp");

    /* A queued selection remains attributable when storage later dispatches
     * the one pending intent. */
    bird_profile_reset();
    reset_profile_log();
    setup_test_framebuffer(1U, fake_framebuffer);
    setup_profile_path_anchors();
    view = VIEW_GAMES;
    active_system = 0U;
    selection = 0U;
    selected_status = "CATALOG READY // ROMS MOUNTING";
    storage_ready = 0;
    pending_launch.kind = PENDING_LAUNCH_NONE;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    fake_now_ms = 5000;
    reset_fake_file(-ENOENT, 0, 0);
    BIRD_PROFILE_BEGIN_EVENT();
    action = handle_event(&event);
    BIRD_PROFILE_FINISH_EVENT();
    ok &= check(action == ACTION_NONE &&
                    pending_launch.kind == PENDING_LAUNCH_GAME &&
                    bird_profile.selection_pending,
                "pending dispatch setup lost its selection timestamp");
    ok &= check(
        bird_profile.render[PROFILE_RENDER_STATUS].commits == 1U &&
            bird_profile.render[PROFILE_RENDER_STATUS].pages_written == 1U &&
            bird_profile.render[PROFILE_RENDER_STATUS].physical_bytes > 0U &&
            bird_profile.render[PROFILE_RENDER_STATUS].physical_bytes <
                100000U &&
            bird_profile.event_pre_barrier_filesystem_ops == 0U &&
            bird_profile.event_pre_barrier_diagnostic_writes == 0U,
        "queued selection exceeded its footer-only response contract");
    printf("launcher profile benchmark scenario=pending-queue "
           "logical_pixels=%lu visible_bytes=%lu pages=%lu "
           "physical_bytes=%lu\n",
           (unsigned long)bird_profile.render[
               PROFILE_RENDER_STATUS].logical_pixels,
           (unsigned long)bird_profile.render[
               PROFILE_RENDER_STATUS].visible_bytes,
           (unsigned long)bird_profile.render[
               PROFILE_RENDER_STATUS].pages_written,
           (unsigned long)bird_profile.render[
               PROFILE_RENDER_STATUS].physical_bytes);
    storage_ready = 1;
    fake_now_ms = 5001;
    reset_fake_file(FAKE_FD, 0, 0);
    action = dispatch_pending_launch();
    ok &= check(action == ACTION_LAUNCH && bird_profile.selection_pending,
                "queued dispatch did not retain its originating selection");
    bird_profile_note_exit_and_emit();
    ok &= check(bird_profile.selection_to_exit_ns == 1000000U &&
                    !profile_log_contains(
                        "selection_to_launcher_exit_ns=unavailable"),
                "queued selection-to-exit interval was unavailable");

    /* Contextual cancellation restores both footer bands before its
     * diagnostic and leaves no dispatchable intent. */
    setup_navigation_test(&batch, VIEW_GAMES);
    storage_ready = 0;
    pending_launch.kind = PENDING_LAUNCH_GAME;
    pending_launch.index = catalog_system_first(0U);
    pending_launch.active_index = 0U;
    pending_replacement = PENDING_REPLACEMENT_NONE;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    bird_profile_reset();
    reset_fake_file(FAKE_FD, 0, 0);
    BIRD_PROFILE_BEGIN_EVENT();
    action = handle_event(&event);
    BIRD_PROFILE_FINISH_EVENT();
    render = &bird_profile.render[PROFILE_RENDER_STATUS];
    ok &= check(action == ACTION_NONE &&
                    pending_launch.kind == PENDING_LAUNCH_NONE &&
                    !pending_launch_dispatch_ready() &&
                    render->commits == 1U && render->pages_written == 1U &&
                    render->physical_bytes < 100000U &&
                    bird_profile.event_pre_barrier_filesystem_ops == 0U &&
                    bird_profile.event_pre_barrier_diagnostic_writes == 0U,
                "contextual cancellation crossed its visible barrier");
    printf("launcher profile benchmark scenario=pending-cancel "
           "logical_pixels=%lu visible_bytes=%lu pages=%lu "
           "physical_bytes=%lu\n",
           (unsigned long)render->logical_pixels,
           (unsigned long)render->visible_bytes,
           (unsigned long)render->pages_written,
           (unsigned long)render->physical_bytes);

    /* Both confirmation and confirmed replacement remain footer-only. Their
     * visible barriers precede every resume write and queue diagnostic. */
    setup_navigation_test(&batch, VIEW_GAMES);
    storage_ready = 0;
    pending_launch.kind = PENDING_LAUNCH_GAME;
    pending_launch.index = catalog_system_first(0U);
    pending_launch.active_index = 0U;
    pending_replacement = PENDING_REPLACEMENT_NONE;
    selection = 1U;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    bird_profile_reset();
    reset_fake_file(FAKE_FD, 0, 0);
    BIRD_PROFILE_BEGIN_EVENT();
    action = handle_event(&event);
    BIRD_PROFILE_FINISH_EVENT();
    render = &bird_profile.render[PROFILE_RENDER_STATUS];
    ok &= check(action == ACTION_NONE &&
                    pending_replacement == PENDING_REPLACEMENT_CONFIRM &&
                    pending_launch.index == catalog_system_first(0U) &&
                    render->commits == 1U && render->pages_written == 1U &&
                    render->physical_bytes < 100000U &&
                    bird_profile.event_pre_barrier_filesystem_ops == 0U &&
                    bird_profile.event_pre_barrier_diagnostic_writes == 0U,
                "replacement confirmation crossed its visible barrier");

    bird_profile_reset();
    reset_fake_file(FAKE_FD, 0, 0);
    BIRD_PROFILE_BEGIN_EVENT();
    action = handle_event(&event);
    BIRD_PROFILE_FINISH_EVENT();
    render = &bird_profile.render[PROFILE_RENDER_STATUS];
    ok &= check(action == ACTION_NONE &&
                    pending_replacement == PENDING_REPLACEMENT_NONE &&
                    pending_launch.kind == PENDING_LAUNCH_GAME &&
                    pending_launch.index == catalog_system_first(0U) + 1U &&
                    render->commits == 1U && render->pages_written == 1U &&
                    render->physical_bytes < 100000U &&
                    bird_profile.event_pre_barrier_filesystem_ops == 0U &&
                    bird_profile.event_pre_barrier_diagnostic_writes == 0U,
                "confirmed replacement crossed its visible barrier");
    printf("launcher profile benchmark scenario=pending-replacement "
           "logical_pixels=%lu visible_bytes=%lu pages=%lu "
           "physical_bytes=%lu\n",
           (unsigned long)render->logical_pixels,
           (unsigned long)render->visible_bytes,
           (unsigned long)render->pages_written,
           (unsigned long)render->physical_bytes);

    /* The app path performs a real atomic resume write. It too must happen
     * only after the confirmation footer has visibly cleared. */
    setup_navigation_test(&batch, TEST_PAGE(MENU_NODE_MANAGE_CONTROLS));
    open_test_page(MENU_NODE_MANAGE_CONTROLS, MENU_NODE_MANAGE_CONTROLS_TESTER);
    storage_ready = 1;
    pending_launch.kind = PENDING_LAUNCH_GAME;
    pending_launch.index = catalog_system_first(0U);
    pending_launch.active_index = 0U;
    pending_replacement = PENDING_REPLACEMENT_NONE;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
    draw_screen();
    reset_fake_file(FAKE_FD, 0, 0);
    (void)handle_event(&event);
    bird_profile_reset();
    reset_fake_file(FAKE_FD, 0, 0);
    BIRD_PROFILE_BEGIN_EVENT();
    action = handle_event(&event);
    BIRD_PROFILE_FINISH_EVENT();
    render = &bird_profile.render[PROFILE_RENDER_STATUS];
    ok &= check(action == ACTION_INPUT_TESTER &&
                    pending_launch.kind == PENDING_LAUNCH_NONE &&
                    pending_replacement == PENDING_REPLACEMENT_NONE &&
                    render->commits == 1U && render->pages_written == 1U &&
                    render->physical_bytes < 100000U &&
                    bird_profile.event_pre_barrier_filesystem_ops == 0U &&
                    bird_profile.event_pre_barrier_diagnostic_writes == 0U,
                "confirmed app performed work before clearing its footer");

    bird_profile_reset();
    setup_profile_path_anchors();
    pending_launch.kind = PENDING_LAUNCH_GAME;
    pending_launch.index = 0U;
    pending_launch.active_index = 0U;
    BIRD_PROFILE_MARK_SELECTION();
    reset_fake_file(-ENOENT, 0, 0);
    action = dispatch_pending_launch();
    ok &= check(action == ACTION_NONE && !bird_profile.selection_pending,
                "failed pending dispatch retained a stale selection interval");

#ifdef BIRD_PROFILE_DEEP
    {
        char favorites_file[1024];
        const char *first_path = catalog_entry_path(0U);
        const char *middle_path =
            catalog_entry_path(CATALOG_ENTRY_COUNT / 2U);
        const char *last_path = catalog_entry_path(CATALOG_ENTRY_COUNT - 1U);
        u64 lookup_iterations;
        u64 load_iterations;
        u64 save_iterations;
        u64 load_string_bytes;
        u32 lookup_bound = 1U;
        u32 span = CATALOG_ENTRY_COUNT;
        int file_bytes;

        while (span > 1U) {
            span = (span + 1U) / 2U;
            lookup_bound++;
        }

        bird_profile_reset();
        ok &= check(catalog_find_entry_by_path(
                        last_path, (u32)strlen(last_path)) ==
                        CATALOG_ENTRY_COUNT - 1U,
                    "binary catalog path lookup missed an exact path");
        lookup_iterations = bird_profile_deep.catalog_iterations;
        ok &= check(lookup_iterations > 0U &&
                        lookup_iterations <= lookup_bound,
                    "binary catalog path lookup exceeded its logarithmic bound");

        clear_favorites();
        set_favorite(CATALOG_ENTRY_COUNT - 1U, 1);
        set_favorite(10U, 1);
        bird_profile_zero(&bird_profile_deep, sizeof(bird_profile_deep));
        ok &= check(favorite_catalog_index(0U) == 10U &&
                        favorite_catalog_index(1U) ==
                            CATALOG_ENTRY_COUNT - 1U &&
                        bird_profile_deep.catalog_iterations == 0U,
                    "Favorites ordinal lookup still scanned the catalog");

        file_bytes = snprintf(favorites_file, sizeof(favorites_file),
                              "%s\n%s\n%s\n%s\n", last_path, first_path,
                              middle_path, first_path);
        ok &= check(file_bytes > 0 &&
                        (u32)file_bytes < (u32)sizeof(favorites_file),
                    "Favorites benchmark paths exceeded its host buffer");
        reset_favorites();
        bird_profile_reset();
        reset_fake_file(FAKE_FD, favorites_file, 0);
        load_favorites();
        load_iterations = bird_profile_deep.catalog_iterations;
        load_string_bytes = bird_profile_deep.string_bytes;
        ok &= check(favorites_loaded && favorite_count == 3U &&
                        favorite_catalog_index(0U) == 0U &&
                        favorite_catalog_index(1U) ==
                            CATALOG_ENTRY_COUNT / 2U &&
                        favorite_catalog_index(2U) ==
                            CATALOG_ENTRY_COUNT - 1U &&
                        load_iterations <=
                            (CATALOG_ENTRY_COUNT + 63U) / 64U + 4U * lookup_bound,
                    "Favorites load exceeded one bitmap pass plus path lookups");

        bird_profile_zero(&bird_profile_deep, sizeof(bird_profile_deep));
        reset_fake_file(FAKE_FD, 0, 0);
        ok &= check(save_favorites() == 0,
                    "indexed Favorites benchmark failed to save");
        save_iterations = bird_profile_deep.catalog_iterations;
        ok &= check(save_iterations <= favorite_count,
                    "Favorites save scanned beyond indexed members");
        printf("launcher profile_deep benchmark scenario=favorites-index "
               "lookup_iterations=%lu lookup_bound=%u "
               "load_iterations=%lu load_bound=%u string_bytes=%lu "
               "save_iterations=%lu favorite_count=%u "
               "prior_linear_load_iterations=%u "
               "prior_linear_save_iterations=%u\n",
               (unsigned long)lookup_iterations, lookup_bound,
               (unsigned long)load_iterations,
               (CATALOG_ENTRY_COUNT + 63U) / 64U + 4U * lookup_bound,
               (unsigned long)load_string_bytes,
               (unsigned long)save_iterations, favorite_count,
               CATALOG_ENTRY_COUNT + CATALOG_ENTRY_COUNT / 2U + 3U,
               CATALOG_ENTRY_COUNT);
    }

    bird_profile_reset();
    (void)catalog_path_supported("/storage/roms/a");
    (void)catalog_find_entry_by_path(
        catalog_entry_path(0U),
        (u32)strlen(catalog_entry_path(0U)));
    ok &= check(bird_profile_deep.string_bytes > 20U,
                "deep profiling missed active path-lookup string scans");
    clear_favorites();
    set_favorite(10U, 1);
    bird_profile_zero(&bird_profile_deep, sizeof(bird_profile_deep));
    (void)favorite_catalog_index(0U);
    ok &= check(bird_profile_deep.catalog_iterations == 0U,
                "deep profiling found a catalog scan in indexed lookup");
#endif

    return ok;
}
#endif

static int run_battery_cache_tests(void) {
    static const long direct_fallback_opens[] = {
        -ENOENT, FAKE_FD,
    };
    static const long malformed_cache_opens[] = {FAKE_FD, FAKE_FD};
    static const struct fake_read_step malformed_cache_reads[] = {
        {3, "bad"}, {3, "64\n"},
    };
    int ok = 1;

    power_dir_fd = -1;
    reset_fake_file(FAKE_FD, "57\n", 0);
    ok &= check(read_battery_percent_cached_first() == 57 &&
                    fake_open_calls == 1U &&
                    strcmp(fake_open_path[0], "/tmp/battery.percent") == 0 &&
                    !fake_opened_path(
                        "/sys/class/power_supply/battery/capacity"),
                "resume battery path did not prefer the provider-safe cache");

    reset_fake_file(-ENOENT, "63\n", 0);
    set_fake_open_script(direct_fallback_opens, 2U);
    ok &= check(read_battery_percent() == 63 && fake_open_calls == 2U &&
                    strcmp(fake_open_path[0],
                           "/sys/class/power_supply/battery/capacity") == 0 &&
                    strcmp(fake_open_path[1], "/tmp/battery.percent") == 0,
                "failed kernel capacity reads did not retain cached percent");

    reset_fake_file(FAKE_FD, 0, 0);
    set_fake_open_script(malformed_cache_opens, 2U);
    set_fake_read_script(malformed_cache_reads, 2U);
    ok &= check(read_battery_percent_cached_first() == 64 &&
                    fake_open_calls == 2U &&
                    strcmp(fake_open_path[0], "/tmp/battery.percent") == 0 &&
                    strcmp(fake_open_path[1],
                           "/sys/class/power_supply/battery/capacity") == 0,
                "malformed battery cache blocked the fixed sysfs fallback");

    return ok;
}

static int run_resume_diagnostic_tests(void) {
    int ok = 1;
    /* One record is one write, whatever it is built from. */
    reset_fake_file(FAKE_FD, 0, 0);
    log_text("a=");
    log_number(0);
    log_text(" b=");
    log_number((u64)-1);
    ok &= check(fake_stdout_calls == 0U, "an unfinished record was written");
    log_text("\n");
    ok &= check(fake_stdout_calls == 1U &&
                    strcmp(fake_stdout_capture,
                           "a=0 b=18446744073709551615\n") == 0,
                "log record changed or used several writes");
    /* A record longer than the buffer keeps every byte. */
    reset_fake_file(FAKE_FD, 0, 0);
    for (u32 i = 0; i < sizeof(log_line) + 3U; i++) log_text("x");
    log_text("\n");
    ok &= check(fake_stdout_calls == 2U && !log_line_used,
                "long log record was cut or left behind");
    /* Moving through the menu logs nothing. */
    reset_fake_file(FAKE_FD, 0, 0);
    setup_main_view();
    view = VIEW_MEDIA_ENTRIES;
    active_media_category = 7U;
    selection = 42U;
    fake_clock_calls = 0;
    ok &= check(save_ui_resume() == 0 && fake_stdout_calls == 0U &&
                    fake_clock_calls == 0U,
                "menu checkpoint wrote to the log or read the clock");
    return ok;
}

#ifdef BIRD_TEST_CARD_CATALOG
static char *host_read_file(const char *path, u64 *bytes) {
    FILE *file = fopen(path, "rb");
    char *data;
    long size;
    if (!file) return 0;
    fseek(file, 0, SEEK_END);
    size = ftell(file);
    fseek(file, 0, SEEK_SET);
    data = malloc((size_t)size + 1U);
    if (!data || fread(data, 1, (size_t)size, file) != (size_t)size) {
        fclose(file);
        free(data);
        return 0;
    }
    fclose(file);
    *bytes = (u64)size;
    return data;
}

static void host_reset_card_catalog(void) {
    catalog = catalog_embedded;
    catalog_runtime_active = 0;
    catalog_load_attempted = 0;
    catalog_load_result = CATALOG_LOAD_MISSING;
    catalog_runtime_slot = 0U;
    catalog_refresh_ms = 0U;
}

static u32 host_load_catalog_bytes(const char *data, u64 bytes) {
    host_reset_card_catalog();
    reset_fake_file(FAKE_FD, 0, 0);
    fake_payload = data;
    fake_payload_bytes = bytes;
    return catalog_load_runtime_once();
}

/* A replacement catalog, then one list from the same card. */
static void refresh_with_list(const char *data, u64 bytes, const char *list) {
    const struct fake_read_step reads[] = {
        {128, data}, {(long)bytes - 128, data + 128}, {0, NULL},
        {list ? (long)strlen(list) : -EIO_LINUX, list}, {0, NULL}
    };
    reset_fake_file(FAKE_FD, 0, 0);
    set_fake_read_script(reads, sizeof(reads) / sizeof(reads[0]));
    refresh_card_catalog();
}

static int run_card_catalog_tests(void) {
    static const char kept_path[] =
        "/storage/roms/A2600/2005 Made Up Multicart (Test) (Unl).a26";
    u64 same_bytes = 0U;
    u64 card_bytes = 0U;
    char *same = host_read_file(BIRD_TEST_SAME_CATALOG, &same_bytes);
    char *card = host_read_file(BIRD_TEST_CARD_CATALOG, &card_bytes);
    char *broken;
    u32 embedded_kept;
    u32 embedded_snes;
    u32 index;
    int ok = 1;

    ok &= check(same && card, "card catalogue fixtures missing");
    if (!same || !card) return 0;

    /* Matching identity: one open, one header read, compiled tables stay. */
    ok &= check(host_load_catalog_bytes(same, same_bytes) == CATALOG_LOAD_SAME &&
                    !catalog_runtime_active && fake_open_calls == 1U &&
                    fake_payload_offset == CATALOG_BINARY_HEADER_BYTES &&
                    catalog.entry_count == CATALOG_ENTRY_COUNT &&
                    catalog.pool == catalog_string_pool,
                "matching card catalogue read more than its header");

    /* A different library replaces every table. */
    ok &= check(host_load_catalog_bytes(card, card_bytes) == CATALOG_LOAD_ADOPTED &&
                    catalog_runtime_active && catalog.system_count == 3U &&
                    catalog.entry_count == 6U && catalog.media_entry_count == 3U &&
                    catalog.listen_count == 2U && catalog.read_count == 0U &&
                    strcmp(catalog_system_name(0U), "ATARI 2600") == 0 &&
                    strcmp(catalog_system_name(2U), "SNES") == 0 &&
                    catalog_system_launch_kind(2U) == CATALOG_LAUNCH_RETROARCH &&
                    strcmp(catalog_system_core(2U), "snes9x_libretro.so") == 0 &&
                    strcmp(catalog_media_entry_path(0U),
                           "/storage/media/LISTEN/Album/Song.mp3") == 0,
                "card catalogue tables were not adopted");
    for (index = 0U; index < catalog.entry_count; index++) {
        const char *path = catalog_entry_path(index);
        ok &= check(catalog_find_entry_by_path(path, (u32)strlen(path)) == index,
                    "card catalogue path order lookup failed");
    }
    /* Loaded once per process: a second call reads nothing. */
    reset_fake_file(FAKE_FD, 0, 0);
    ok &= check(catalog_load_runtime_once() == CATALOG_LOAD_ADOPTED &&
                    fake_open_calls == 0U,
                "card catalogue was read twice in one process");

    ok &= check(host_load_catalog_bytes(card, card_bytes - 1U) ==
                        CATALOG_LOAD_INVALID &&
                    !catalog_runtime_active &&
                    catalog.entry_count == CATALOG_ENTRY_COUNT,
                "truncated card catalogue was adopted");
    broken = malloc((size_t)card_bytes + 1U);
    memcpy(broken, card, (size_t)card_bytes);
    broken[card_bytes] = 0;
    ok &= check(host_load_catalog_bytes(broken, card_bytes + 1U) ==
                    CATALOG_LOAD_INVALID,
                "overlong card catalogue was adopted");
    memcpy(broken, card, (size_t)card_bytes);
    /* First system-name offset far outside the pool. */
    broken[CATALOG_BINARY_HEADER_BYTES + 3] = (char)0x7f;
    ok &= check(host_load_catalog_bytes(broken, card_bytes) ==
                        CATALOG_LOAD_INVALID &&
                    catalog.pool == catalog_string_pool,
                "out-of-pool card catalogue offset was adopted");
    memcpy(broken, card, (size_t)card_bytes);
    broken[card_bytes - 1U] = 'x';
    ok &= check(host_load_catalog_bytes(broken, card_bytes) ==
                    CATALOG_LOAD_INVALID,
                "unterminated card catalogue pool was adopted");
    free(broken);
    host_reset_card_catalog();
    reset_fake_file(-ENOENT, 0, 0);
    ok &= check(catalog_load_runtime_once() == CATALOG_LOAD_MISSING &&
                    catalog.entry_count == CATALOG_ENTRY_COUNT,
                "missing card catalogue changed the compiled tables");

    /* Cold boot: a queued launch survives the switch by path, and the open
     * games page follows its system by name. */
    host_reset_card_catalog();
    embedded_kept = catalog_find_entry_by_path(kept_path, (u32)strlen(kept_path));
    embedded_snes = find_system_by_name("SNES");
    ok &= check(embedded_kept < CATALOG_ENTRY_COUNT &&
                    embedded_snes < CATALOG_SYSTEM_COUNT,
                "compiled fixture entries missing");
    open_test_page(MENU_NODE_HOME, 0U);
    queue_pending_launch(PENDING_LAUNCH_GAME, embedded_kept, 0U);
    reset_fake_file(FAKE_FD, 0, 0);
    fake_payload = card;
    fake_payload_bytes = card_bytes;
    adopt_card_catalog_after_storage();
    ok &= check(catalog_runtime_active &&
                    pending_launch.kind == PENDING_LAUNCH_GAME &&
                    strcmp(catalog_entry_path(pending_launch.index), kept_path) == 0,
                "queued launch did not follow its path into the card catalogue");
    take_pending_launch();

    /* Even a search made before the first catalog arrives follows its path.
     * The new list has fewer matches than the old row number. */
    host_reset_card_catalog();
    view = VIEW_SEARCH;
    search_open();
    search_type(12U);
    for (selection = 0; selection < search_count && search_result[selection] != embedded_kept;
         selection++) {}
    ok &= check(selection < search_count, "the early search fixture has no match");
    reset_fake_file(FAKE_FD, 0, 0);
    fake_payload = card;
    fake_payload_bytes = card_bytes;
    adopt_card_catalog_after_storage();
    ok &= check(selection < search_count &&
                !strcmp(catalog_entry_path(item_on_row(selection)), kept_path),
                "the first card list lost a search result");

    host_reset_card_catalog();
    open_test_page(MENU_NODE_HOME, 0U);
    queue_pending_launch(PENDING_LAUNCH_GAME, 3U, 0U);
    reset_fake_file(FAKE_FD, 0, 0);
    fake_payload = card;
    fake_payload_bytes = card_bytes;
    adopt_card_catalog_after_storage();
    ok &= check(pending_launch.kind == PENDING_LAUNCH_NONE,
                "queued launch missing from the card catalogue was kept");

    for (u32 row = 1; row <= 2; ++row) {
        host_reset_card_catalog();
        view = VIEW_GAMES;
        active_system = catalog_entry_system(embedded_kept);
        selection = row;
        queue_pending_launch(PENDING_LAUNCH_GAME, embedded_kept, 0U);
        begin_pending_replacement();
        reset_fake_file(FAKE_FD, 0, 0);
        fake_payload = card;
        fake_payload_bytes = card_bytes;
        adopt_card_catalog_after_storage();
        ok &= check(pending_launch.index == 1U &&
                    (row == 1 ? selection == 2U && pending_replacement == PENDING_REPLACEMENT_CONFIRM
                              : pending_replacement == PENDING_REPLACEMENT_NONE),
                    "replacement confirmation followed a different game");
        take_pending_launch();
    }
    host_reset_card_catalog();
    view = VIEW_MEDIA_ENTRIES;
    media_section = CATALOG_MEDIA_SECTION_LISTEN;
    active_media_category = find_media_category_by_name(media_section, "TALKS");
    selection = 0;
    reset_fake_file(FAKE_FD, 0, 0);
    fake_payload = card;
    fake_payload_bytes = card_bytes;
    adopt_card_catalog_after_storage();
    ok &= check(view == VIEW_MEDIA_ENTRIES && active_media_category == 1 && selection == 1,
                "highlight did not follow the selected song");

    host_reset_card_catalog();
    view = VIEW_GAMES;
    active_system = embedded_snes;
    selection = 40U;
    reset_fake_file(FAKE_FD, 0, 0);
    fake_payload = card;
    fake_payload_bytes = card_bytes;
    adopt_card_catalog_after_storage();
    ok &= check(view == VIEW_GAMES && active_system == 2U && selection == 1U,
                "open games page did not follow its system into the card catalogue");

    /* The index replaced the list behind the open menu. */
    {
        u64 grown_bytes = 0U;
        char *grown = host_read_file(BIRD_TEST_GROWN_CATALOG, &grown_bytes);
        static const char beta[] = "/storage/roms/SNES/Beta.smc";
        _Alignas(8) char events[2][sizeof(struct inotify_event) + 16U];
        struct inotify_event *event;
        u32 old_beta, drops;
        const char *pool;
        ok &= check(grown != 0, "grown catalogue fixture missing");
        if (!grown) return 0;
        host_load_catalog_bytes(card, card_bytes);
        old_beta = catalog_find_entry_by_path(beta, (u32)strlen(beta));
        view = VIEW_GAMES;
        active_system = catalog_entry_system(old_beta);
        selection = old_beta - catalog_system_first(active_system);
        recent_origin = (struct menu_place){ view, selection, active_system, 0U, 0U, 0U };
        storage_ready = 1;
        favorites_loaded = recent_loaded = 0;
        pool = catalog.pool;

        /* Another file in the folder is not the list. */
        memset(events, 0, sizeof(events));
        event = (struct inotify_event *)events[0];
        event->mask = IN_MOVED_TO;
        event->len = 16U;
        strcpy(event->name, "recent.txt");
        catalog_watch_fd = FAKE_FD;
        reset_fake_file(FAKE_FD, 0, 0);
        fake_payload = events[0];
        fake_payload_bytes = sizeof(events[0]);
        ok &= check(service_catalog_watch(POLLIN, 1) && !catalog_refresh_ms,
                    "another file's rename asked for the list");
        strcpy(event->name, "library.catalog");
        reset_fake_file(FAKE_FD, 0, 0);
        fake_payload = events[0];
        fake_payload_bytes = sizeof(events[0]);
        ok &= check(service_catalog_watch(POLLIN, 1) && catalog_refresh_ms &&
                        catalog.pool == pool,
                    "a new list was missed, or read in the same turn");
        ok &= check(!service_catalog_watch(0, 1) && catalog.pool == pool,
                    "a new list was read before the quiet time");
        {
            struct input_event press = { .type = EV_KEY, .code = BTN_DPAD_DOWN, .value = 1 };
            u64 before = catalog_refresh_ms;
            fake_now_ms += 100;
            note_menu_input(&press);
            ok &= check(catalog_refresh_ms > before,
                        "a press did not postpone the new list");
        }

        reset_fake_file(-ENOENT, 0, 0);
        ok &= check(!open_art("EXTRA") && current_art, "a missing table was not remembered");
        /* A torn file changes nothing on the screen. */
        reset_fake_file(FAKE_FD, 0, 0);
        fake_payload = grown;
        fake_payload_bytes = grown_bytes - 1U;
        refresh_card_catalog();
        ok &= check(catalog.pool == pool && selection == 1U && !catalog_refresh_ms && current_art,
                    "a torn list replaced the one in use");

        reset_fake_file(FAKE_FD, 0, 0);
        fake_payload = grown;
        fake_payload_bytes = grown_bytes;
        drops = fake_drop_calls;
        refresh_card_catalog();
        ok &= check(catalog.pool != pool && catalog.entry_count == 8U && !current_art &&
                        fake_drop_calls > drops && !fake_drop_invalid,
                    "the new list was not taken, or the old one was kept in memory");
        ok &= check(view == VIEW_GAMES && selection == 2U &&
                        strcmp(catalog_entry_path(item_on_row(selection)), beta) == 0,
                    "the selected game changed when rows came in above it");
        ok &= check(recent_origin.view == VIEW_GAMES &&
                        recent_origin.selection == 2U &&
                        recent_origin.active_system == active_system,
                    "the place behind Recent did not follow");
        pool = catalog.pool;
        reset_fake_file(FAKE_FD, 0, 0);
        fake_payload = grown;
        fake_payload_bytes = grown_bytes;
        refresh_card_catalog();
        ok &= check(catalog.pool == pool &&
                        fake_payload_offset == CATALOG_BINARY_HEADER_BYTES,
                    "an unchanged list was read whole");

        /* A page on top must agree with the next press of A. Leave
         * Choices open until a different list actually passes its checks. */
        setup_test_framebuffer(1U, fake_framebuffer);
        reset_fake_file(-ENOENT, 0, 0);
        choices_open();
        ok &= check(view == VIEW_CHOICES, "Choices did not open");
        reset_fake_file(FAKE_FD, 0, 0);
        fake_payload = grown;
        fake_payload_bytes = grown_bytes;
        refresh_card_catalog();
        ok &= check(view == VIEW_CHOICES, "the same list silently closed Choices");
        reset_fake_file(FAKE_FD, 0, 0);
        fake_payload = card;
        fake_payload_bytes = card_bytes - 1U;
        refresh_card_catalog();
        ok &= check(view == VIEW_CHOICES, "a torn list silently closed Choices");
        refresh_with_list(card, card_bytes, "");
        ok &= check(view == VIEW_GAMES && item_on_row(selection) == old_beta,
                    "the game behind Choices did not follow the new list");

        reset_fake_file(-ENOENT, 0, 0);
        details_open();
        ok &= check(saver == SAVER_DETAILS, "the game page did not open");
        refresh_with_list(grown, grown_bytes, "");
        ok &= check(saver == SAVER_DETAILS &&
                    !strcmp(catalog_entry_path(item_on_row(selection)), beta),
                    "the game page lost the game when its number changed");
        stop_saver();
        selection = 0U; /* Aardvark will be gone. */
        reset_fake_file(-ENOENT, 0, 0);
        details_open();
        ok &= check(saver == SAVER_DETAILS, "the second game page did not open");
        refresh_with_list(card, card_bytes, "");
        ok &= check(!saver && fb == fake_framebuffer && view == VIEW_GAMES &&
                    !strcmp(catalog_entry_name(item_on_row(selection)), "ALPHA"),
                    "a missing game's page could start a different game");
        stop_saver();

        /* A new list while a row is held: the move is over first, what was
         * held is back in its place and nothing is written. */
        {
            u32 first, second;
            host_load_catalog_bytes(card, card_bytes);
            clear_favorites();
            favorite_places[0] = ITEM_SYSTEM | 0U;
            favorite_places[1] = ITEM_SYSTEM | 1U;
            favorite_place_count = 2U;
            first = favorite_places[0];
            second = favorite_places[1];
            view = VIEW_FAVORITES;
            selection = 0U;
            move_start(1);
            struct input_event down = { .type = EV_KEY, .code = BTN_DPAD_DOWN, .value = 1 };
            move_input(&down);
            ok &= check(move_mode == MOVE_HOLDING && favorite_places[1] == first,
                        "the row was not held and carried");
            reset_fake_file(FAKE_FD, 0, 0);
            fake_payload = grown;
            fake_payload_bytes = grown_bytes;
            fake_rename_new_path[0] = 0;
            refresh_card_catalog();
            ok &= check(!move_mode && catalog.entry_count == 8U && favorite_places[0] == first &&
                            favorite_places[1] == second && !fake_rename_new_path[0],
                        "a new list found a row still held");
            clear_favorites();
            view = VIEW_GAMES;
            selection = 2U;
            pool = catalog.pool;
        }

        /* A game added above the result moves its row and its number.
         * The search, the pending game and the list under it all follow. */
        host_load_catalog_bytes(card, card_bytes);
        old_beta = catalog_find_entry_by_path(beta, (u32)strlen(beta));
        view = VIEW_COLLECTION;
        strcpy(open_name, "Trip");
        open_count = 1U;
        open_items[0] = old_beta;
        selection = 0U;
        quick_search();
        search_type(0U);
        selection = search_count - 1U;
        ok &= check(item_on_row(selection) == old_beta, "the test needs the last A match");
        queue_pending_launch(PENDING_LAUNCH_GAME, old_beta, 0U);
        refresh_with_list(grown, grown_bytes, "/storage/roms/GB/Tiny.gb\n/storage/roms/SNES/Beta.smc\n");
        u32 new_beta = catalog_find_entry_by_path(beta, (u32)strlen(beta));
        ok &= check(view == VIEW_SEARCH && item_on_row(selection) == new_beta &&
                    pending_launch.kind == PENDING_LAUNCH_GAME && pending_launch.index == new_beta,
                    "Search or the pending game took the new occupant of the old row");
        take_pending_launch();
        (void)go_back();
        ok &= check(view == VIEW_COLLECTION && selection == 1U && open_count == 2U &&
                    item_on_row(selection) == new_beta, "the collection under Search kept old indexes");

        /* A removed result leaves its row to another game. A pending
         * decision to replace a queued launch must not pass to that game. */
        quick_search();
        search_type(0U);
        selection = 0U;
        ok &= check(!strcmp(catalog_entry_name(item_on_row(selection)), "AARDVARK"),
                    "the first match should disappear on the smaller card");
        queue_pending_launch(PENDING_LAUNCH_GAME, new_beta, 0U);
        pending_replacement = PENDING_REPLACEMENT_CONFIRM;
        refresh_with_list(card, card_bytes, "/storage/roms/SNES/Beta.smc\n");
        ok &= check(selection == 0U && pending_launch.index == old_beta &&
                    pending_replacement == PENDING_REPLACEMENT_NONE &&
                    !strcmp(catalog_entry_name(item_on_row(selection)), "ALPHA"),
                    "a new search result inherited a confirmation");
        take_pending_launch();
        (void)go_back();

        /* Same path, new title. The match goes from the first group to
         * the last. Use the writable copy of the old table for this. */
        memcpy((char *)catalog_entry_name(old_beta), "ABCD", 4U);
        quick_search();
        search_type(0U);
        selection = 1U;
        ok &= check(item_on_row(selection) == old_beta, "wrong search group in fixture");
        refresh_with_list(grown, grown_bytes, "/storage/roms/SNES/Beta.smc\n");
        ok &= check(selection == search_count - 1U && item_on_row(selection) == new_beta,
                    "the highlight did not follow a renamed result into its new group");
        (void)go_back();

        /* A double tap of Menu can put Recent over a panel search. B
         * must walk back through both lists, even after a rescan. */
        quick_search();
        search_type(0U);
        selection = search_count - 1U;
        open_recent();
        refresh_with_list(card, card_bytes, "/storage/roms/SNES/Alpha.sfc\n/storage/roms/SNES/Beta.smc\n");
        (void)go_back();
        ok &= check(view == VIEW_SEARCH && item_on_row(selection) == old_beta,
                    "B from Recent lost the selected result");
        (void)go_back();
        ok &= check(view == VIEW_COLLECTION && selection == 1U && item_on_row(selection) == old_beta,
                    "B from Search lost the collection after a visit to Recent");

        /* The Add to row itself is unrelated to the highlighted game. */
        host_load_catalog_bytes(card, card_bytes);
        view = VIEW_FAVORITES;
        clear_favorites();
        set_favorite(old_beta, 1);
        favorites_loaded = 1;
        selection = 0U;
        reset_fake_file(-ENOENT, 0, 0);
        open_add();
        ok &= check(view == VIEW_ADD, "Add to did not open over Favorites");
        refresh_with_list(grown, grown_bytes, "/storage/roms/SNES/Beta.smc\n/storage/roms/GB/Tiny.gb\n");
        ok &= check(view == VIEW_FAVORITES && selection == 1U && item_on_row(selection) == new_beta,
                    "Add to lost the favorite on a card change");
        /* A catalog can arrive even if the list fails halfway through.
         * Hide the old rows and follow by path when the retry succeeds. */
        for (int covered = 0; covered <= 1; covered++) {
            host_load_catalog_bytes(card, card_bytes);
            clear_favorites();
            set_favorite(old_beta, 1);
            favorites_loaded = 1;
            view = VIEW_FAVORITES;
            selection = 0U;
            show_view();
            if (covered) quick_search();
            refresh_with_list(grown, grown_bytes, NULL);
            ok &= check(!favorites_loaded && !favorite_rows() && next_favorites_retry,
                        "Favorites published a partial list after a catalog change");
            if (!covered)
                ok &= dirty_framebuffer_matches_full(1U, "failed Favorites reload left stale game rows");
            else {
                refresh_with_list(card, card_bytes, "");
                refresh_with_list(grown, grown_bytes, "");
            }
            fake_now_ms = (long)next_favorites_retry;
            reset_fake_file(FAKE_FD, "/storage/roms/GB/Tiny.gb\n/storage/roms/SNES/Beta.smc\n", 0);
            load_favorites();
            if (covered) (void)go_back();
            ok &= check(view == VIEW_FAVORITES && favorites_loaded && selection == 1U &&
                        item_on_row(selection) == new_beta, "a later retry highlighted a different game");
        }
        favorites_loaded = 0;
        clear_favorites();
        recent_origin = (struct menu_place){0};

        /* In Kids, B from Search must not open the list of all systems
         * when a favorite system vanishes from the card. */
        menu_lock = MENU_LOCK_KIDS;
        view = VIEW_FAVORITES;
        const char *small = "/storage/roms/GB/Tiny.gb";
        u32 tiny = catalog_find_entry_by_path(small, (u32)strlen(small));
        ok &= check(tiny < catalog.entry_count, "the card needs the extra system");
        favorites_loaded = 1;
        selection = 0U;
        set_item_favorite(ITEM_SYSTEM | catalog_entry_system(tiny), 1);
        open_place(favorite_item(0U));
        quick_search();
        search_type(19U); /* T */
        ok &= check(search_count == 1U && search_result[0] == tiny,
                    "a kid could not find the game in a favorite system");
        refresh_with_list(card, card_bytes, "system:GAME BOY\n");
        ok &= check(view == VIEW_SEARCH && !search_count, "a removed favorite stayed in Search");
        (void)go_back();
        ok &= check(view == VIEW_MENU && !menu_page,
                    "B from Search took a kid to the list of all systems");

        /* The card still has the games, but the system is no longer a
         * favorite. Its other games must not be left on screen. */
        view = VIEW_FAVORITES;
        selection = 0U;
        set_item_favorite(ITEM_SYSTEM | catalog_entry_system(old_beta), 1);
        open_place(favorite_item(0U));
        selection = old_beta - catalog_system_first(active_system);
        refresh_with_list(grown, grown_bytes, "system:SNES\n");
        ok &= check(view == VIEW_GAMES && item_on_row(selection) == new_beta,
                    "a kid lost a game in a system that stayed a favorite");
        queue_pending_launch(PENDING_LAUNCH_GAME, item_on_row(0U), 0U);
        refresh_with_list(card, card_bytes, "system:SNES\n");
        ok &= check(view == VIEW_GAMES && item_on_row(selection) == old_beta &&
                    pending_launch.kind == PENDING_LAUNCH_NONE,
                    "a removed game stayed queued in Kids");
        queue_pending_launch(PENDING_LAUNCH_GAME, item_on_row(0U), 0U);
        refresh_with_list(grown, grown_bytes, "/storage/roms/SNES/Beta.smc\n");
        ok &= check(view == VIEW_MENU && !menu_page && pending_launch.kind == PENDING_LAUNCH_NONE,
                    "a kid kept the whole system after it left Favorites");
        menu_lock = 0U;
        favorites_loaded = 0;
        clear_favorites();
        recent_origin = (struct menu_place){0};

        /* Recent and Favorites follow by path as well. */
        host_load_catalog_bytes(card, card_bytes);
        old_beta = catalog_find_entry_by_path(beta, (u32)strlen(beta));
        {
            struct menu_place place = { VIEW_FAVORITES, 1U, 0U, 0U, 0U, 0U };
            u32 listed;
            clear_favorites();
            set_favorite(0U, 1);
            set_favorite(old_beta, 1);
            listed = place_listed_item(&catalog, &place);
            host_load_catalog_bytes(grown, grown_bytes);
            ok &= check(listed == old_beta, "the favorite under the highlight was lost");
            clear_favorites();
        }
        {
            static u64 kept[CATALOG_BINARY_MAX_BYTES / 64U];
            struct catalog_view old;
            struct menu_place place = { VIEW_FAVORITES, 0U, 0U, 0U, 0U, 0U };
            memcpy(kept, card, (size_t)card_bytes);
            ok &= check(catalog_build_runtime_view((const u8 *)kept, card_bytes, &old),
                        "fixture did not parse");
            set_favorite(0U, 1);
            set_favorite(catalog_find_entry_by_path(beta, (u32)strlen(beta)), 1);
            ok &= check(remap_place(&old, &place, old_beta) && place.selection == 1U,
                        "the highlight in Favorites did not follow its game");
            recent_limit = RECENT_DEFAULT;
            recent_count = 2U;
            recent_items[0] = 0U;
            recent_items[1] = catalog_find_entry_by_path(beta, (u32)strlen(beta));
            place = (struct menu_place){ VIEW_RECENT, 0U, 0U, 0U, 0U, 0U };
            ok &= check(remap_place(&old, &place, old_beta) && place.selection == 1U,
                        "the highlight in Recent did not follow its game");
            clear_favorites();
            recent_count = 0U;
        }
        catalog_watch_fd = -1;
        storage_ready = 0;
        recent_origin = (struct menu_place){ 0U, 0U, 0U, 0U, 0U, 0U };
        free(grown);
    }

    open_test_page(MENU_NODE_HOME, 0U);
    active_system = 0U;
    host_reset_card_catalog();
    free(same);
    free(card);
    return ok;
}
#endif

static int run_long_collection_tests(void) {
    const u32 limit = COLLECTION_ROWS_MAX;
    int ok = 1, ready = storage_ready;
    if (catalog.entry_count <= limit + 32U) return 1;
    size_t room = (limit + 32U) * (CATALOG_PATH_MAX_BYTES + 2U) + 1U;
    char *lines = malloc(room);
    if (!lines) abort();
    size_t n = 0U, wanted = 0U;
    for (u32 i = 0; i < limit + 32U; i++) {
        n += (size_t)snprintf(lines + n, room - n, "%s\r\n", catalog_entry_path(i));
        if (i + 1U == limit) wanted = n;
    }
    storage_ready = 1;
    strcpy(open_name, "Trip");
    reset_fake_file(FAKE_FD, lines, 0);
    ok &= check(load_open_collection() == limit && open_items[limit - 1U] == limit - 1U &&
                fake_payload_offset >= wanted && fake_payload_offset < wanted + 512U,
                "the open collection read beyond its last group of rows");
    reset_fake_file(FAKE_FD, lines, 0);
    finished_read = 0;
    read_finished();
    ok &= check(finished_count == limit && is_finished(limit - 1U) && !is_finished(limit) &&
                fake_payload_offset >= wanted && fake_payload_offset < wanted + 512U,
                "Finished read beyond its last group of rows");
    reset_fake_file(FAKE_FD, lines, 0);
    ok &= check(collection_holds(open_name, catalog_entry_path(0)) && fake_payload_offset == 512U,
                "Add to kept reading after it found a game");
    reset_fake_file(FAKE_FD, lines, 0);
    ok &= check(collection_holds(open_name, catalog_entry_path(limit + 31U)) && fake_payload_offset == n,
                "Add to overlooked a game past the display limit");
    reset_fake_file(FAKE_FD, lines, 0);
    struct address_edit edit = {catalog_entry_path(0), FAKE_FD, 0, 0U};
    ok &= check(walk_addresses("Trip.txt", edit_line, &edit) == 0 && edit.found &&
                edit.kept == limit + 31U && fake_payload_offset == n,
                "editing the first row dropped lines beyond the visible list");
    storage_ready = ready;
    open_name[0] = 0;
    finished_read = finished_count = open_count = 0;
    reset_fake_file(-ENOENT, 0, 0);
    free(lines);
    return ok;
}

static int run_favorite_bitmap_tests(void) {
    struct frame_resume_state frame = { 0 };
    static const u32 sizes[] = { 0U, 1U, 7U, 8U, 9U, 63U, 64U, 65U, 30000U, 65535U, 65536U };
    u32 old = catalog.entry_count, seed = 2121U;
    int ok = 1;
    frame.catalog_id_a = catalog.id_a;
    frame.catalog_id_b = catalog.id_b;
    frame.favorites_loaded = 1U;
    for (u32 i = 0; i < sizeof(sizes) / sizeof(*sizes); i++) {
        catalog.entry_count = sizes[i];
        frame.favorites_bytes = catalog_favorites_bytes();
        for (u32 trial = 0U; trial < 9U; trial++) {
            memset(frame.favorites, 0, sizeof(frame.favorites));
            for (u32 j = 0U; j < catalog.entry_count; j++) {
                seed = seed * 1664525U + 1013904223U;
                int set = trial == 0U ? 0 : trial == 1U ? 1 : (seed >> (32U - trial)) == 0U;
                bitmap_set_favorite(frame.favorites, j, set);
            }
            frame.favorite_count = read_favorite_bitmap(frame.favorites, favorite_indices);
            u32 count = 0;
            for (u32 j = 0U; j < catalog.entry_count; j++)
                if (bitmap_is_favorite(frame.favorites, j))
                    ok &= check(favorite_indices[count++] == j, "Favorites changed game order");
            ok &= check(count == frame.favorite_count && frame_resume_favorites_are_consistent(&frame),
                        "the bitmap and the saved list disagree");
            if (catalog.entry_count & 7U) {
                bitmap_set_favorite(frame.favorites, catalog.entry_count, 1);
                frame.favorite_count++;
                ok &= check(!frame_resume_favorites_are_consistent(&frame),
                            "a saved frame accepted a favorite beyond the catalog");
            }
        }
    }
    catalog.entry_count = old;
    clear_favorites();
    return ok;
}

/* A page that another program fills (bird-page.h): opened with nothing read, then as
 * its file says, with the highlight and Back the menu's own. */
static int run_served_page_tests(void) {
#define FIELD(text) text "\0"
#define PAGE_ROW(head, text, label, a, x, note) FIELD(head) FIELD(text) FIELD(label) FIELD(a) FIELD(x) FIELD(note)
    static const char networks[] = FIELD("wifi") FIELD("") FIELD("LOOKING")
        PAGE_ROW("D0s", "WI-FI  ON", "WI-FI", "TURN OFF", "SCAN AGAIN", "SAVED NETWORKS ARE KEPT")
        PAGE_ROW("A0", "KNOWN NETWORKS", "KNOWN NETWORKS", "", "", "")
        PAGE_ROW("X4home", "HOME  CONNECTED", "HOME", "DETAILS", "FORGET", "")
        PAGE_ROW("H2cafe", "CAFE", "CAFE", "JOIN", "", "");
    static const char later[] = FIELD("wifi") FIELD("") FIELD("")
        PAGE_ROW("D0s", "WI-FI  ON", "WI-FI", "TURN OFF", "SCAN AGAIN", "")
        PAGE_ROW("H3new", "NEW", "NEW", "JOIN", "", "")
        PAGE_ROW("H2cafe", "CAFE", "CAFE", "JOIN", "", "")
        PAGE_ROW("H4home", "HOME", "HOME", "CONNECT", "FORGET", "");
    static const char question[] = FIELD("wifi") FIELD("b") FIELD("")
        PAGE_ROW("A0", "FORGET", "FORGET", "", "", "")
        PAGE_ROW("@0=A", "FORGET", "FORGET", "CHOOSE", "", "")
        PAGE_ROW("P0=B", "KEEP", "KEEP", "CHOOSE", "", "");
    static const char other[] = FIELD("bluetooth") FIELD("") FIELD("") PAGE_ROW("@0x", "NO", "NO", "", "", "");
    static const char leaves[] = FIELD("wifi") FIELD("e") FIELD("");
    static const char ended[] = FIELD("wifi") FIELD("q") FIELD("");
    int runtime = runtime_dir_fd, ok = 1;
#define PAGE_SAYS(text) do { reset_fake_file(FAKE_FD, 0, 0); fake_payload = text; \
        fake_payload_bytes = sizeof(text); page_take(); } while (0)
#define SAID(what) (fake_said_count && !strcmp(fake_said[(fake_said_count - 1) % 8], what))
#define SAID_TO(who) (fake_said_count && !strcmp(fake_said_to[(fake_said_count - 1) % 8], who))
    setup_navigation_test(&(struct navigation_batch){0}, VIEW_MENU);
    storage_ready = 1;
    menu_lock = 0U;
    menu_hidden = 1U;
    runtime_dir_fd = FAKE_FD;
    fake_sockets = 1;
    fake_said_count = 0;
    fake_now_ms = 500000;
    setup_test_framebuffer(1U, fake_framebuffer);
    ok &= check(press_row(MENU_NODE_MANAGE_NETWORK, MENU_NODE_MANAGE_NETWORK_WIFI, 0) == ACTION_NONE &&
                    menu_page == MENU_NODE_MANAGE_NETWORK_WIFI && menu_row_count == 1U &&
                    /* the place, as for each page */
                    fake_open_calls == 1U && !strcmp(fake_open_path[0], "bird-launcher-ui-resume") &&
                    !fake_said_count && !strcmp(row_text(), "LOADING") && !selected_action(),
                "opening Wi-Fi read or started something, or does not say that it loads");
    draw_screen();
    ok &= check(page_service() == ACTION_NONE && SAID("restart bird-page-wifi") && fake_said_count == 1,
                "Wi-Fi's program was not asked for once");
    (void)page_service();
    ok &= check(fake_said_count == 1 && page_poll_timeout(60000U) <= PAGE_ASK_MS, "it was asked for again at once");
    PAGE_SAYS(other);
    ok &= check(page_state == PAGE_ASKED, "another page's file was taken for Wi-Fi's");
    ok &= check(SAID("Q") && SAID_TO("bird-page-bluetooth"), "another page's program was not told that it was left");
    PAGE_SAYS(networks);
    ok &= check(page_state == PAGE_SHOWN && menu_row_count == 4U && selection == 2U &&
                    !strcmp(row_text(), "HOME  CONNECTED") && !strcmp(selected_action(), "DETAILS") &&
                    note_is("LOOKING"),
                "the page is not as its program wrote it");
    ok &= dirty_framebuffer_matches_full(1U, "the first rows differ from a full render");
    setup_test_framebuffer(1U, fake_framebuffer);
    draw_screen();
    /* The menu moves the highlight itself, over the heading. */
    fake_said_count = 0;
    ok &= check(served_land(1U, -1) == 0U && served_land(1U, 1) == 2U && !fake_said_count,
                "the highlight rests on a heading");
    selection = 3U;
    draw_screen();
    PAGE_SAYS(later);
    ok &= check(selection == 2U && !strcmp(row_text(), "CAFE"), "the highlight left its row when the list changed");
    ok &= dirty_framebuffer_matches_full(1U, "a changed page differs from a full render");
    setup_test_framebuffer(1U, fake_framebuffer);
    ok &= check(select_current() == ACTION_NONE && SAID("Acafe"), "A was not said with its row");
    press_random();
    ok &= check(SAID("Acafe"), "X was said where it does nothing");
    selection = 3U;
    press_random();
    ok &= check(SAID("Xhome"), "X was not said with its row");
    selection = 0U;
    ok &= check(random_scope() == RANDOM_HERE && !strcmp(menu_word[WORD_RANDOM], "SCAN AGAIN"), "X has another word");
    selection = 1U;
    (void)random_scope();
    ok &= check(strcmp(menu_word[WORD_RANDOM], "SCAN AGAIN") != 0, "X kept a row's word");
    selection = 0U;
    (void)change_setting(1);
    ok &= check(SAID(">s"), "right on the switch was not said");
    /* A question has the program's own B; Select and Start leave all the same. */
    PAGE_SAYS(question);
    ok &= check(selection == 2U && !strcmp(row_text(), "KEEP"), "a question does not begin where it asks to");
    (void)handle_back();
    ok &= check(SAID("B=B") && menu_page == MENU_NODE_MANAGE_NETWORK_WIFI, "B in a question left the page");
    PAGE_SAYS(networks);
    (void)handle_back();
    ok &= check(on_node(MENU_NODE_MANAGE_NETWORK, MENU_NODE_MANAGE_NETWORK_WIFI), "B did not lead back to its row");
    (void)page_service();
    ok &= check(SAID("Q") && SAID_TO("bird-page-wifi") && page_state == PAGE_CLOSED,
                "its program did not hear that the page was left");
    /* "Q" was lost on one that had not bound yet: it is told again when it writes. */
    fake_said_count = 0;
    PAGE_SAYS(networks);
    ok &= check(menu_page == MENU_NODE_MANAGE_NETWORK && fake_said_count == 1 && SAID("Q") &&
                    SAID_TO("bird-page-wifi"),
                "a page that was left came back, or its program stays");
    /* From one page straight to another, with no look at the first in between. */
    (void)press_row(MENU_NODE_MANAGE_NETWORK, MENU_NODE_MANAGE_NETWORK_WIFI, 0);
    (void)page_service();
    fake_said_count = 0;
    page_open(MENU_NODE_MANAGE_NETWORK_BLUETOOTH);
    ok &= check(SAID("Q") && SAID_TO("bird-page-wifi"), "the first program did not hear of it");
    (void)page_service();
    (void)handle_back();
    (void)page_service();
    /* The keyboard has the whole screen: the menu ends with the page's old action. */
    (void)press_row(MENU_NODE_MANAGE_NETWORK, MENU_NODE_MANAGE_NETWORK_WIFI, 0);
    (void)page_service();
    PAGE_SAYS(leaves);
    ok &= check(page_service() == ACTION_WIFI && page_state == PAGE_CLOSED &&
                    on_node(MENU_NODE_MANAGE_NETWORK, MENU_NODE_MANAGE_NETWORK_WIFI),
                "the menu did not make way for the keyboard");
    (void)press_row(MENU_NODE_MANAGE_NETWORK, MENU_NODE_MANAGE_NETWORK_WIFI, 0);
    (void)page_service();
    PAGE_SAYS(ended);
    ok &= check(menu_page == MENU_NODE_MANAGE_NETWORK, "a program that ended left its page open");
    (void)page_service();
    /* One that never answers is asked three times, then the page closes. */
    (void)press_row(MENU_NODE_MANAGE_NETWORK, MENU_NODE_MANAGE_NETWORK_BLUETOOTH, 0);
    fake_said_count = 0;
    for (u32 i = 0U; i < 5U; i++) {
        (void)page_service();
        fake_now_ms += PAGE_ASK_MS;
    }
    ok &= check(on_node(MENU_NODE_MANAGE_NETWORK, MENU_NODE_MANAGE_NETWORK_BLUETOOTH) && page_state == PAGE_CLOSED &&
                    fake_said_count == 4 && !strcmp(fake_said[0], "restart bird-page-bluetooth"),
                "a page without a program stays open");
    /* A lock that arrives closes it. */
    (void)press_row(MENU_NODE_MANAGE_NETWORK, MENU_NODE_MANAGE_NETWORK_WIFI, 0);
    (void)page_service();
    PAGE_SAYS(networks);
    reset_fake_file(FAKE_FD, "kiosk", 0);
    apply_menu_lock();
    (void)page_service();
    ok &= check(menu_page != MENU_NODE_MANAGE_NETWORK_WIFI && page_state == PAGE_CLOSED, "a lock left Wi-Fi open");
    menu_lock = 0U;

    /* Multiplayer lists what can be played together, from this library. */
    pending_launch.kind = PENDING_LAUNCH_NONE;
    (void)press_row(MENU_NODE_PLAY, MENU_NODE_PLAY_TOGETHER, 0);
    if (together_count) {
        ok &= check(view == VIEW_SYSTEMS && together && current_count() == together_count,
                    "Multiplayer does not list its systems");
        for (u32 row = 0U; row < current_count(); row++)
            ok &= check(together_folder(catalog_entry_path(catalog_system_first(item_on_row(row) & ITEM_INDEX))),
                        "Multiplayer lists a system that can't");
        (void)select_current();
        ok &= check(view == VIEW_GAMES && !strcmp(selected_action(), "SELECT") && random_scope() == RANDOM_NONE,
                    "its games are not to choose from");
        fake_said_count = 0;
        ok &= check(select_current() == ACTION_NONE && menu_page == MENU_NODE_PLAY_TOGETHER &&
                        page_service() == ACTION_NONE && SAID("restart bird-page-together"),
                    "a game did not open Host or Join");
        (void)handle_back();
        ok &= check(view == VIEW_GAMES && together, "B did not lead back to the game");
        (void)handle_back();
        (void)handle_back();
        ok &= check(on_node(MENU_NODE_PLAY, MENU_NODE_PLAY_TOGETHER) && !together, "B did not leave Multiplayer");
    }
    ok &= check(together_folder("/storage/roms/GB/a.gb") && together_folder("/storage/roms/.sd2/SNES/a.sfc") &&
                    !together_folder("/storage/roms/GBA/a.gba") && !together_folder("/storage/roms/GBX/a.gb") &&
                    !together_folder("/storage/roms/PS/a.cue") && !together_folder("/storage/roms/N64/a.z64"),
                "a system is offered that can't, or the other way round");
    {
        struct catalog_view all = catalog;
        catalog.system_count = 0U;
        fake_said_count = 0;
        (void)press_row(MENU_NODE_PLAY, MENU_NODE_PLAY_TOGETHER, 0);
        ok &= check(view == VIEW_MENU && menu_page == MENU_NODE_PLAY_TOGETHER && menu_row_count == 1U &&
                        !strcmp(row_text(), menu_word[WORD_NO_TOGETHER]) && note_is(menu_word[WORD_TOGETHER_NOTE]) &&
                        page_service() == ACTION_NONE && !fake_said_count,
                    "a library with none does not say so");
        (void)handle_back();
        (void)page_service();
        catalog = all;
    }
    fake_sockets = 0;
    runtime_dir_fd = runtime;
    /* "All" of Read can be longer than what a move keeps, and has no order of
     * its own: Y offers no Move there. */
    view = VIEW_COLLECTION;
    selection = 0U;
    open_count = COLLECTION_ROWS_MAX + 1U;
    for (u32 by_name = 0U; by_name < 2U; by_name++) {
        open_by_name = (u8)by_name;
        add_home_rows(ITEM_NONE, HOME_MAX, 0U, 0U);
        ok &= check((add_heads && add_head[0] == HOME_ROW_MOVE) == !by_name, "Move and the list of everything");
    }
    open_count = open_by_name = 0U;
    pending_launch.kind = PENDING_LAUNCH_NONE;
    (void)go_to_menu_page(MENU_NODE_HOME, 0U);
    return ok;
}

int main(void) {
    char partial[CATALOG_PATH_MAX_BYTES + 8U];
    char complete[CATALOG_PATH_MAX_BYTES * 2U + 8U];
    u64 due;
    unsigned opens;
    u64 delay;
    int ok = 1;

    ok &= run_framebuffer_primitive_tests();
    ok &= run_long_collection_tests();
    ok &= run_favorite_bitmap_tests();
    ok &= run_phase7_catalog_and_favorites_tests();
    ok &= run_fixed_input_open_tests();
    ok &= run_phase5_startup_tests();
    ok &= run_phase6_background_tests();
    ok &= run_full_render_golden_tests();
    ok &= run_selected_text_scroll_tests();
    ok &= run_dirty_region_render_tests();
    ok &= run_recent_render_tests();
    ok &= run_search_tests();
    ok &= run_choices_tests();
    ok &= run_ds_choice_tests();
    ok &= run_pending_launch_ui_tests();
    ok &= run_art_table_tests();
    ok &= run_letter_tests();
    ok &= run_jump_tests();
    ok &= run_navigation_batch_tests();
    ok &= run_resume_diagnostic_tests();
    ok &= run_menu_tree_tests();
    ok &= run_help_width_tests();
    ok &= run_footer_wide_restore_tests();
    ok &= run_back_and_handoff_tests();
    ok &= run_served_page_tests();
    ok &= run_storage_handoff_tests();
    ok &= run_event_driven_input_discovery_tests();
    ok &= run_event_driven_framebuffer_discovery_tests();
    ok &= run_battery_cache_tests();
#ifdef BIRD_TEST_CARD_CATALOG
    ok &= run_card_catalog_tests();
#endif

    /* ENOENT alone establishes a new, successfully loaded empty collection. */
    reset_favorites();
    fake_now_ms = 1000;
    reset_fake_file(-ENOENT, 0, 0);
    load_favorites();
    ok &= check(favorites_loaded && favorite_count == 0,
                "ENOENT did not become a loaded empty collection");

    /* Any other open failure remains fail-closed and schedules a timed retry. */
    reset_favorites();
    set_favorite(0, 1);
    fake_now_ms = 2000;
    reset_fake_file(-EIO_LINUX, 0, 0);
    load_favorites();
    ok &= check(!favorites_loaded && favorite_count == 0 && !is_favorite(0),
                "open error retained a partial/stale favorites view");
    ok &= check(next_favorites_retry == 2100,
                "open error did not schedule the initial bounded retry");
    opens = fake_open_calls;
    fake_now_ms = 2099;
    load_favorites();
    ok &= check(fake_open_calls == opens,
                "favorites retried before its bounded retry deadline");

    /* A complete line followed by an I/O error must not leak its partial bit. */
    reset_favorites();
    fake_now_ms = 3000;
    snprintf(partial, sizeof(partial), "%s\n", catalog_entry_path(0U));
    reset_fake_file(FAKE_FD, partial, -EIO_LINUX);
    load_favorites();
    due = next_favorites_retry;
    ok &= check(!favorites_loaded && favorite_count == 0 && !is_favorite(0),
                "read error published a partially parsed bitmap");
    fake_open_calls = 0;
    fake_create_calls = 0;
    fake_rename_calls = 0;
    ok &= check(save_favorites() < 0 && fake_open_calls == 0 &&
                    fake_create_calls == 0 && fake_rename_calls == 0,
                "incomplete load was allowed to create or rename favorites");

    /* The first successful retry consumes the full file and publishes at EOF. */
    snprintf(complete, sizeof(complete), "%s\n%s\n",
             catalog_entry_path(CATALOG_ENTRY_COUNT - 1U),
             catalog_entry_path(0U));
    fake_now_ms = (long)due - 1;
    reset_fake_file(FAKE_FD, complete, 0);
    load_favorites();
    ok &= check(!favorites_loaded && fake_open_calls == 0,
                "successful source was opened before the retry deadline");
    fake_now_ms = (long)due;
    load_favorites();
    ok &= check(favorites_loaded && favorite_count == 2 &&
                    is_favorite(0) &&
                    is_favorite(CATALOG_ENTRY_COUNT - 1U) &&
                    favorite_catalog_index(0U) == 0U &&
                    favorite_catalog_index(1U) ==
                        CATALOG_ENTRY_COUNT - 1U,
                "successful later retry did not publish the full bitmap");
    ok &= check(next_favorites_retry == 0 &&
                    favorites_retry_ms == FAVORITES_RETRY_INITIAL_MS,
                "successful retry did not reset retry state");

    /* These helpers are used by the production ppoll loop. Exercise the
     * interrupted/error split, every broken-descriptor bit, EBADF, and cap. */
    ok &= check(classify_poll_result(-EINTR) == POLL_RESULT_INTERRUPTED,
                "EINTR was not classified as an immediate retry");
    ok &= check(classify_poll_result(-EBADF_LINUX) == POLL_RESULT_FAILED,
                "EBADF was not classified as recoverable poll failure");
    ok &= check(classify_poll_result(0) == POLL_RESULT_READY,
                "poll timeout was not classified as ready processing");
    ok &= check(poll_descriptor_failed(POLLERR) &&
                    poll_descriptor_failed(POLLHUP) &&
                    poll_descriptor_failed(POLLNVAL) &&
                    poll_descriptor_failed(POLLIN | POLLHUP) &&
                    !poll_descriptor_failed(POLLIN),
                "poll descriptor error/hup/nval classification is incomplete");
    ok &= check(input_drain_allows_pending_dispatch(-EAGAIN, 0) &&
                    !input_drain_allows_pending_dispatch(-EIO_LINUX, 0) &&
                    !input_drain_allows_pending_dispatch(
                        (long)sizeof(struct input_event) - 1L, 0) &&
                    !input_drain_allows_pending_dispatch(-EAGAIN, 1),
                "incomplete or reconnecting input drain allowed pending dispatch");
    delay = POLL_RETRY_INITIAL_MS;
    fake_sleep_calls = 0;
    for (opens = 0; opens < 32U; opens++)
        delay = recover_poll_delay(delay);
    ok &= check(delay == POLL_RETRY_MAX_MS &&
                    next_poll_retry_ms(delay) == POLL_RETRY_MAX_MS &&
                    fake_sleep_calls == 32U &&
                    fake_last_sleep_ns == (s64)POLL_RETRY_MAX_MS * 1000000L,
                "launcher poll recovery did not sleep or cap its backoff");

    input_fd = 77;
    fake_close_calls = 0;
    abandon_input();
    ok &= check(input_fd == -1 && fake_close_calls == 1,
                "input fault did not close its descriptor");

#ifdef BIRD_PROFILE
    ok &= run_profile_tests();
#endif

    if (!ok) return 1;
    puts("launcher runtime C tests: PASS");
    return 0;
}
