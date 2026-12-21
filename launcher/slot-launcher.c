/*
 * birdOS fixed-device RG34XX-SP launcher: slot theme edition.
 *
 * Each theme is its own launcher (dani, 2026-12-13), so no theme ever costs
 * another latency, memory or battery. This file forked from bird-launcher.c
 * on 2026-12-14 and owns the cartridge shelf; it is built instead of
 * bird-launcher.c when BIRD_CART_THEME is set. Boot-path fixes to
 * bird-launcher.c are not shared automatically: port them here on purpose.
 *
 * Freestanding AArch64 Linux: no libc, dynamic loader, SDL, font engine,
 * image decoder, locale database, configuration parser or storage scan.
 */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;
typedef signed int s32;
typedef signed long s64;

#if defined(BIRD_PROFILE_DEEP) && !defined(BIRD_HOST_TEST)
#error "BIRD_PROFILE_DEEP is host-test-only"
#endif
#if defined(BIRD_PROFILE_DEEP) && !defined(BIRD_PROFILE)
#define BIRD_PROFILE 1
#endif
#if defined(BIRD_REUSE_UBOOT_FRAME) && \
    !defined(BIRD_BOOT_FRAME_MANIFEST_VERIFIED)
#error "U-Boot frame reuse requires an active manifest-verified boot asset"
#endif
#if defined(BIRD_REUSE_UBOOT_FRAME) && \
    (!defined(BIRD_BOOT_FRAME_VISIBLE_HASH_A) || \
     !defined(BIRD_BOOT_FRAME_VISIBLE_HASH_B) || \
     !defined(BIRD_BOOT_FRAME_ASSET_ID))
#error "U-Boot frame reuse requires the generated boot-frame contract"
#endif

#include "bird-device-contract.h"
#include "catalog.generated.h"
#include "theme.generated.h"

/* A solid-color background (configurator "solid color" / "no background",
 * BIRD_BACKGROUND_COLOR at build time) needs no static base: the launcher
 * fills the theme's visible background with one color and never opens, maps
 * or reads the wallpaper file, nor reads the framebuffer back for restores. */
#ifdef BIRD_SOLID_BACKGROUND
#undef BIRD_STATIC_BASE_PATH
#define BIRD_BACKGROUND_FILL                                   \
    color((u8)(((BIRD_SOLID_BACKGROUND) >> 16) & 0xffU),       \
          (u8)(((BIRD_SOLID_BACKGROUND) >> 8) & 0xffU),        \
          (u8)((BIRD_SOLID_BACKGROUND) & 0xffU))
#else
#define BIRD_BACKGROUND_FILL color(10, 14, 20)
#endif

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR 2
#define O_CREAT 0100
#define O_TRUNC 01000
#define O_NONBLOCK 04000
#define O_CLOEXEC 02000000
#define PROT_READ 1
#define PROT_WRITE 2
#define MAP_SHARED 1
#define MAP_PRIVATE 2
#define SEEK_END 2

#define FBIOGET_VSCREENINFO 0x4600
#define FBIOGET_FSCREENINFO 0x4602
#define FB_TYPE_PACKED_PIXELS 0U
#define FB_VISUAL_TRUECOLOR 2U
#define EVIOCGNAME_128 0x80804506
#define EVIOCGID 0x80084502UL
#define EVIOCGBIT_EV 0x80084520UL
#define EVIOCGBIT_KEY 0x80604521UL
#define EVIOCGBIT_ABS 0x80084523UL
#define EVIOCGBIT_FF 0x80104535UL
#define EVIOCSMASK 0x40104593UL

#define EV_SYN 0x00
#define EV_KEY 0x01
#define EV_ABS 0x03
#define BTN_SOUTH 304
#define BTN_EAST 305
#define BUTTON_Y 306
#define BTN_NORTH 307
#define BTN_WEST 308
#define MUOS_BTN_TL 308
#define MUOS_BTN_TR 309
#define H700_BTN_TL 310
#define H700_BTN_TR 311
#define BTN_START 315
#define BTN_MODE 316
#define BTN_DPAD_UP 544
#define BTN_DPAD_DOWN 545
#define BTN_DPAD_LEFT 546
#define BTN_DPAD_RIGHT 547
#define ABS_HAT0X 16
#define ABS_HAT0Y 17
#define POLLIN 0x0001
#define POLLERR 0x0008
#define POLLHUP 0x0010
#define POLLNVAL 0x0020
#define IN_MOVED_TO 0x00000080U
#define IN_CREATE 0x00000100U
#define IN_Q_OVERFLOW 0x00004000U
#define EINTR 4
#define EAGAIN 11
#define ENOENT 2
#define AF_NETLINK 16
#define SOCK_DGRAM 2
#define SOCK_NONBLOCK 04000
#define NETLINK_KOBJECT_UEVENT 15

#define CLOCK_BOOTTIME 7
#ifndef DEVICE_WAIT_MS
#define DEVICE_WAIT_MS 5000UL
#endif
#ifndef ROM_ROOT
#define ROM_ROOT "/storage/roms"
#endif
#ifndef LIVE_STORAGE_ROOT
#define LIVE_STORAGE_ROOT "/storage"
#endif
#define CATALOG_GAME_ROOT "/storage/roms"
#define CATALOG_MEDIA_ROOT "/storage/media"
#ifndef CATALOG_PATH_MAX_BYTES
/* Transitional fallback for catalogues generated before this contract was
 * embedded in catalog.generated.h. New catalogues define the same value. */
#define CATALOG_PATH_MAX_BYTES 4095U
#endif
/* A card catalogue may be larger than the compiled one. Game indexes are u16
 * in the path-order table, so 65,536 entries is the format's hard limit. */
#define CATALOG_ENTRY_CAPACITY 65536U
#define CATALOG_FAVORITES_BYTES (CATALOG_ENTRY_CAPACITY / 8U)
#define CATALOG_SYSTEM_CAPACITY 256U
#define CATALOG_MEDIA_CATEGORY_CAPACITY 256U
#define CATALOG_MEDIA_ENTRY_CAPACITY (1U << 24)
#ifndef LIBRARY_CATALOG_PATH
#define LIBRARY_CATALOG_PATH "/storage/bird-data/Bird/state/library.catalog"
#endif
#define AUX_RETRY_INITIAL_MS 100UL
#define AUX_RETRY_MAX_MS 3200UL
#define AUX_RETRY_LIMIT 8U
#define POLL_RETRY_INITIAL_MS 1UL
#define POLL_RETRY_MAX_MS 100UL
#define FAVORITES_RETRY_INITIAL_MS 100UL
#define FAVORITES_RETRY_MAX_MS 3200UL
#ifndef LAUNCH_REQUEST
#define LAUNCH_REQUEST "/run/bird/bird-launch-request"
#endif
#ifndef UI_RESUME_PATH
#define UI_RESUME_PATH "/run/bird/bird-launcher-ui-resume"
#endif
#ifndef UI_RESUME_TEMP
#define UI_RESUME_TEMP UI_RESUME_PATH ".tmp"
#endif
#ifndef FRAME_RESUME_PATH
#define FRAME_RESUME_PATH "/run/bird/bird-launcher-frame-resume"
#endif
#ifndef FRAME_RESUME_TEMP
#define FRAME_RESUME_TEMP FRAME_RESUME_PATH ".tmp"
#endif
#if defined(HANDOFF_ACTION_PATH) && !defined(HANDOFF_ACTION_TEMP)
#define HANDOFF_ACTION_TEMP HANDOFF_ACTION_PATH ".tmp"
#endif
#define UI_RESUME_MAGIC 0x42495245U
#define FRAME_RESUME_MAGIC 0x4246524dU
#define FRAME_RESUME_VERSION 5U
#ifndef FAVORITES_PATH
#define FAVORITES_PATH "/storage/bird-data/Bird/state/favorites.txt"
#endif
#ifndef FAVORITES_TEMP
#define FAVORITES_TEMP "/storage/bird-data/Bird/state/favorites.tmp"
#endif
#ifndef RECENT_PATH
#define RECENT_PATH "/storage/bird-data/Bird/state/recent.txt"
#endif
#ifndef RECENT_TEMP
#define RECENT_TEMP "/storage/bird-data/Bird/state/recent.tmp"
#endif
#ifndef FIRST_FRAME_MARKER
#define FIRST_FRAME_MARKER "/run/bird/bird-first-frame-ready"
#endif
#ifndef STORAGE_ANCHOR_MARKER
#define STORAGE_ANCHOR_MARKER ""
#endif
#ifndef STORAGE_READY_SIGNAL
#define STORAGE_READY_SIGNAL ""
#endif

#define VIEW_MAIN 0U
#define VIEW_PLAY 1U
#define VIEW_SYSTEMS 2U
#define VIEW_GAMES 3U
#define VIEW_FAVORITES 4U
#define VIEW_MEDIA_CATEGORIES 5U
#define VIEW_MEDIA_ENTRIES 6U
#define VIEW_TOOLS 7U
#define VIEW_QUIT 8U
#define ACTION_NONE 0
#define ACTION_RECOVER 1
#define ACTION_LAUNCH 10
#define ACTION_SHUTDOWN 11
#define ACTION_PORTMASTER 12
#define ACTION_RELOAD 13
#define ACTION_REBOOT 14
#define ACTION_INPUT_TESTER 15
#define ACTION_BATTERY_SETTINGS 16

#define POLL_RESULT_READY 0
#define POLL_RESULT_INTERRUPTED 1
#define POLL_RESULT_FAILED 2

#define NAVIGATION_EVENT_NONE 0
#define NAVIGATION_EVENT_CONSUMED 1
#define NAVIGATION_EVENT_MOVEMENT 2

#define PENDING_LAUNCH_NONE 0U
#define PENDING_LAUNCH_GAME 1U
#define PENDING_LAUNCH_MEDIA 2U
#define PENDING_LAUNCH_TOOL 3U
#define PENDING_REPLACEMENT_NONE 0U
#define PENDING_REPLACEMENT_CONFIRM 1U
#define INPUT_EVENT_SCAN_COUNT ((int)BIRD_DEVICE_INPUT_SCAN_COUNT)
#define PREFERRED_INPUT_EVENT ((int)BIRD_DEVICE_INPUT_PREFERRED_EVENT)
#define NAVIGATION_BATCH_MAX_EVENTS 16U
#define NAVIGATION_BATCH_MAX_RECORDS 32U
#define POWER_EVENT_READ_BUDGET 8U
#define STARTUP_FRAMEBUFFER_WRITE_BUDGET 2100000UL
#define INHERITED_BOOT_FRAME_WRITE_BUDGET 500000UL
#define RECOVERY_FRAMEBUFFER_WRITE_BUDGET 65536UL

#define FRAME_RECOVERY_NONE 0U
#define FRAME_RECOVERY_MATCHED 1U
#define FRAME_RECOVERY_INVALID 2U
#define FRAME_RECOVERY_MISMATCH 3U
#define FRAME_RECOVERY_UNSUPPORTED 4U
#define FRAME_RECOVERY_CANDIDATE 5U
#define FRAME_REGION_HEADER 0U
#define FRAME_REGION_CONTENT 1U
#define FRAME_REGION_FOOTER 2U
#define FRAME_REGION_COUNT 3U

#define STARTUP_TASK_PROFILE 0U
#define STARTUP_TASK_LOG_FRAME 1U
#define STARTUP_TASK_LOG_FORMAT 2U
#define STARTUP_TASK_LOG_INPUT 3U
#define STARTUP_TASK_CHECKPOINT 4U
#define STARTUP_TASK_POWER_ANCHOR 5U
#define STARTUP_TASK_POWER_EVENT 6U
#define STARTUP_TASK_POWER_CHARGING 7U
#define STARTUP_TASK_POWER_PERCENT 8U
#define STARTUP_TASK_POWER_RENDER 9U
#define STARTUP_TASK_STORAGE 10U
#define STARTUP_TASK_FAVORITES 11U
#define STARTUP_TASK_STORAGE_LOG 12U
#define STARTUP_TASK_FRAME_CLEANUP 13U
#define STARTUP_TASK_DONE 14U

/* The accepted stock-root image uses Linux 7.0.11 sun4i-drm fbdev
 * emulation with CONFIG_DRM_FBDEV_OVERALLOC=100. RG34XX-SP measurements show
 * one fixed XRGB8888 page; fbdev reports the unused X byte with a zero-length
 * transparency field. The sun4i dumb-buffer helper keeps the 2,880-byte pitch. */
#define RG34XX_FB_WIDTH BIRD_DEVICE_FB_WIDTH
#define RG34XX_FB_HEIGHT BIRD_DEVICE_FB_HEIGHT
#define RG34XX_FB_BYTES_PER_PIXEL BIRD_DEVICE_FB_BYTES_PER_PIXEL
#define RG34XX_FB_STRIDE BIRD_DEVICE_FB_STRIDE
#define RG34XX_FB_BYTES BIRD_DEVICE_FB_MAPPING_BYTES

/* Build-time packed XRGB wallpaper regions come from the compiled theme
 * (theme.generated.h): only the regions the theme's opaque chrome leaves
 * visible, each row padded to an even pixel count so the hot copy path keeps
 * aligned paired loads. */

#define FRAMEBUFFER_PATH_DIAGNOSTIC 0U
#define FRAMEBUFFER_PATH_RG34XX_XRGB8888 1U
#define FB_MISMATCH_XRES (1UL << 0)
#define FB_MISMATCH_YRES (1UL << 1)
#define FB_MISMATCH_XRES_VIRTUAL (1UL << 2)
#define FB_MISMATCH_YRES_VIRTUAL (1UL << 3)
#define FB_MISMATCH_XOFFSET (1UL << 4)
#define FB_MISMATCH_YOFFSET (1UL << 5)
#define FB_MISMATCH_BPP (1UL << 6)
#define FB_MISMATCH_GRAYSCALE (1UL << 7)
#define FB_MISMATCH_NONSTD (1UL << 8)
#define FB_MISMATCH_RED (1UL << 9)
#define FB_MISMATCH_GREEN (1UL << 10)
#define FB_MISMATCH_BLUE (1UL << 11)
#define FB_MISMATCH_TRANSP (1UL << 12)
#define FB_MISMATCH_TYPE (1UL << 13)
#define FB_MISMATCH_VISUAL (1UL << 14)
#define FB_MISMATCH_XPANSTEP (1UL << 15)
#define FB_MISMATCH_YPANSTEP (1UL << 16)
#define FB_MISMATCH_YWRAPSTEP (1UL << 17)
#define FB_MISMATCH_STRIDE (1UL << 18)
#define FB_MISMATCH_SMEM_LEN (1UL << 19)
#define RENDER_INVALID_CONTENT 1U
#define RENDER_INVALID_STATUS 2U
#define RENDER_INVALID_PENDING_STATUS 4U
#define RENDER_INVALID_HELP 8U

struct fb_bitfield {
    u32 offset;
    u32 length;
    u32 msb_right;
};

struct fb_var_screeninfo {
    u32 xres;
    u32 yres;
    u32 xres_virtual;
    u32 yres_virtual;
    u32 xoffset;
    u32 yoffset;
    u32 bits_per_pixel;
    u32 grayscale;
    struct fb_bitfield red;
    struct fb_bitfield green;
    struct fb_bitfield blue;
    struct fb_bitfield transp;
    u32 nonstd;
    u32 activate;
    u32 height;
    u32 width;
    u32 accel_flags;
    u32 pixclock;
    u32 left_margin;
    u32 right_margin;
    u32 upper_margin;
    u32 lower_margin;
    u32 hsync_len;
    u32 vsync_len;
    u32 sync;
    u32 vmode;
    u32 rotate;
    u32 colorspace;
    u32 reserved[4];
};

#define MENU_FRAME_X 160
#define MENU_FRAME_RIGHT 560
#define MENU_TOP_BAR_X MENU_FRAME_X
#define MENU_TOP_BAR_Y 36
#define MENU_TOP_BAR_WIDTH (MENU_FRAME_RIGHT - MENU_FRAME_X)
#define MENU_TOP_BAR_H 40
#define SIDEBAR_X MENU_FRAME_X
#define SIDEBAR_Y 104
#define SIDEBAR_WIDTH 32
#define MENU_LEFT (SIDEBAR_X + SIDEBAR_WIDTH)
#define MENU_CONTENT_Y SIDEBAR_Y
#define MENU_CONTENT_RIGHT MENU_FRAME_RIGHT
#define MENU_CONTENT_WIDTH (MENU_CONTENT_RIGHT - MENU_LEFT)
#define MENU_CONTENT_H 288
#define MENU_DIVIDER_WIDTH 10
#define MENU_ROW_LEFT (MENU_LEFT + MENU_DIVIDER_WIDTH)
#define MENU_ROW_WIDTH (MENU_CONTENT_RIGHT - MENU_ROW_LEFT)
#define MENU_ROW_SPACING 32
#define MENU_ROW_H MENU_ROW_SPACING
#define MENU_ROW_START_Y (MENU_CONTENT_Y + 5)
#define MENU_PAGE_ROWS (MENU_CONTENT_H / MENU_ROW_SPACING)
#define SYSTEM_ROWS MENU_PAGE_ROWS
#define GAME_ROWS MENU_PAGE_ROWS
#define MENU_MAIN_ROW_START_Y MENU_CONTENT_Y
#define MENU_MAIN_ROW_SPACING MENU_ROW_SPACING
#define MENU_MAIN_ROW_H MENU_ROW_H
#define MENU_MAIN_TEXT_Y_OFFSET 5
#define MENU_TEXT_X (MENU_ROW_LEFT + 12)
#define MENU_LIST_TEXT_LIMIT 18U
#define MENU_LABEL_SCALE 2
#define MENU_SIDEBAR_SCALE 3
#define MENU_SIDEBAR_LETTER_ADVANCE 20
#define MENU_ITEM_SCALE_X 3
#define MENU_ITEM_SCALE_Y 3
#define MENU_TEXT_WINDOW_WIDTH \
    (MENU_LIST_TEXT_LIMIT * 6U * MENU_ITEM_SCALE_X)
#define MENU_TEXT_WINDOW_H (7 * MENU_ITEM_SCALE_Y)
#define MENU_FOOTER_Y 404
#define MENU_FOOTER_H 60
#define MENU_STATUS_Y 407
#define MENU_STATUS_H (7 * MENU_LABEL_SCALE + 2)
#define MENU_STATUS_TEXT_LIMIT 30U
#define MENU_HELP_X_OFFSET 2
#define MENU_HELP_Y 429
#define MENU_CONTROL_TEXT_GAP 6
#define MENU_BATTERY_ICON_MIN_X 489
#define MENU_BATTERY_ICON_Y 47
#define MENU_BATTERY_TEXT_RIGHT 552
#define MENU_SCROLL_INITIAL_DELAY_MS 2500U
#define MENU_SCROLL_STEP_MS 150U
#define MENU_SCROLL_GAP 3U


struct fb_fix_screeninfo {
    char id[16];
    u64 smem_start;
    u32 smem_len;
    u32 type;
    u32 type_aux;
    u32 visual;
    u16 xpanstep;
    u16 ypanstep;
    u16 ywrapstep;
    u32 line_length;
    u64 mmio_start;
    u32 mmio_len;
    u32 accel;
    u16 capabilities;
    u16 reserved[2];
};

struct input_event {
    s64 sec;
    s64 usec;
    u16 type;
    u16 code;
    s32 value;
};

struct input_id {
    u16 bus;
    u16 vendor;
    u16 product;
    u16 version;
};

_Static_assert(sizeof(struct input_id) == 8U, "input ID ABI changed");

struct timespec {
    s64 sec;
    s64 nsec;
};

struct pollfd {
    int fd;
    short events;
    short revents;
};

struct inotify_event {
    s32 wd;
    u32 mask;
    u32 cookie;
    u32 len;
    char name[];
};

struct sockaddr_nl {
    u16 family;
    u16 padding;
    u32 pid;
    u32 groups;
};

struct glyph {
    u8 row[7];
};

struct ui_resume_state {
    u32 magic;
    u32 view;
    u32 active_index;
    u32 selection;
    /* Low bits of the catalogue identity the indexes refer to. */
    u32 catalog_tag;
};

struct frame_fingerprint {
    u64 visible_a;
    u64 visible_b;
    u64 region[FRAME_REGION_COUNT];
    u64 unused_x_hash;
    u32 unused_x_nonzero;
};

struct frame_resume_state {
    u32 magic;
    u32 version;
    struct ui_resume_state ui;
    u32 framebuffer_path;
    u32 framebuffer_bytes;
    s32 charging_state;
    s32 battery_percent;
    u32 favorites_loaded;
    u32 favorite_count;
    /* The catalogue whose indexes the favorites bitmap uses. Only the first
     * favorites_bytes of the bitmap are meaningful, hashed or copied. */
    u64 catalog_id_a;
    u64 catalog_id_b;
    u32 favorites_bytes;
    u32 favorites_unresolved;
    u8 favorites[CATALOG_FAVORITES_BYTES];
    u64 hash_a;
    u64 hash_b;
    /* Diagnostics below do not authorize pixel reuse and are deliberately
     * outside bind_frame_resume_state(); the descriptor digest still protects
     * them from accidental corruption. */
    u64 region_hash[FRAME_REGION_COUNT];
    u64 unused_x_hash;
    u32 unused_x_nonzero;
    u32 reserved;
    u64 descriptor_hash_a;
    u64 descriptor_hash_b;
};

struct startup_work_state {
    u32 task;
    u32 frame_recovery;
    u64 started_ms;
    u64 interactive_frame_ms;
    u64 marker_ms;
    int resume_loaded;
    int previous_charging;
    int previous_battery;
    int boot_frame_reused;
};

struct pending_launch_state {
    u32 kind;
    u32 index;
    u32 active_index;
};

struct navigation_batch {
    u32 old_selection;
    u32 old_first;
    u32 event_count;
    u32 record_count;
    int active;
};

static struct fb_var_screeninfo fb_var;
static struct fb_fix_screeninfo fb_fix;
static volatile u8 *fb;
static int fb_fd = -1;
#ifdef BIRD_STATIC_BASE_PATH
static const u8 *static_base;
static int static_base_fd = -1;
#endif
static u32 framebuffer_path;
static u64 framebuffer_mismatch_mask;
static int input_fd = -1;
static int power_event_fd = -1;
static int h700_input;
static int charging_state = -1;
static int battery_percent = -1;
static int displayed_charging_state = -1;
static int displayed_battery_percent = -1;
static int runtime_dir_fd = -1;
static int input_dir_fd = -1;
static int power_dir_fd = -1;
static int storage_dir_fd = -1;
static int config_dir_fd = -1;
static int storage_signal_fd = -1;
static u64 next_power_event_retry;
static u64 power_event_retry_ms = AUX_RETRY_INITIAL_MS;
static u32 power_event_retry_count;
static int storage_signal_disabled;
static int storage_handoff_signaled;
static int storage_probe_attempted;
static int power_event_disabled;
static u64 input_ready_ms;
static char input_path[32] = "/dev/input/event0";
static u32 view;
static u32 selection;
static u32 active_system;
static u32 active_media_category;
static u32 media_section;
static int axis_x;
static int axis_y;
static int storage_ready;
static int favorites_loaded;
static int favorites_unresolved;
static u32 favorite_count;
static u8 favorites[CATALOG_FAVORITES_BYTES];
static u16 favorite_indices[CATALOG_ENTRY_CAPACITY];
static u64 next_favorites_retry;
static u64 favorites_retry_ms = FAVORITES_RETRY_INITIAL_MS;
static u32 favorites_retry_count;
static struct pending_launch_state pending_launch;
static u32 pending_replacement;
static u32 pending_render_invalid;
static u64 footer_background[(MENU_TOP_BAR_WIDTH * MENU_FOOTER_H) / 2U];
static int footer_background_captured;
static int frame_recovery_fingerprint_attempted;
static u32 frame_recovery_region_mismatch_mask;
static int frame_recovery_unused_x_changed;
static u64 frame_recovery_expected_hash_a;
static u64 frame_recovery_expected_hash_b;
static u64 frame_recovery_actual_hash_a;
static u64 frame_recovery_actual_hash_b;
static int frame_recovery_snapshot_restored;

struct selected_text_scroll_state {
    const char *text;
    u32 view;
    u32 selection;
    u32 context;
    u32 length;
    u32 offset;
    u64 deadline_ms;
};

static struct selected_text_scroll_state selected_text_scroll;

static void probe_storage(void);
static void slot_home(void);
static void slot_show_view(void);
static const char *selected_status = "DIRECT FRAMEBUFFER READY";

static const char *menu_item[6] = {
    "PLAY", "LISTEN", "READ", "WATCH", "TOOLS", "QUIT"
};
static const char *play_item[2] = {"SYSTEMS", "FAVORITES"};
/* slot Settings: the Tools rows, then the Quit rows. */
static const char *tools_item[6] = {"INPUT TESTER", "PORTMASTER", "BATTERY",
                                    "RELOAD", "REBOOT", "SHUTDOWN"};
#define SLOT_TOOL_COUNT 3U
#define SLOT_SETTINGS_ROWS 6U
static const char *quit_item[3] = {"RELOAD", "REBOOT", "SHUTDOWN"};

/* Five-wide uppercase bitmap alphabet plus the exact punctuation this UI uses. */
/* Index by printable byte. Unassigned slots have the blank glyph's rows. */
static const struct glyph font['Z' - ' ' + 1] = {
    ['!' - ' '] = {{4, 4, 4, 4, 4, 0, 4}},
    ['%' - ' '] = {{17, 18, 4, 8, 19, 17, 0}},
    ['&' - ' '] = {{12, 18, 20, 8, 21, 18, 13}},
    ['\'' - ' '] = {{4, 4, 0, 0, 0, 0, 0}},
    ['(' - ' '] = {{2, 4, 8, 8, 8, 4, 2}},
    [')' - ' '] = {{8, 4, 2, 2, 2, 4, 8}},
    ['*' - ' '] = {{0, 21, 14, 31, 14, 21, 0}},
    [',' - ' '] = {{0, 0, 0, 0, 0, 4, 8}},
    ['-' - ' '] = {{0, 0, 0, 31, 0, 0, 0}},
    ['.' - ' '] = {{0, 0, 0, 0, 0, 0, 4}},
    ['/' - ' '] = {{1, 2, 4, 8, 16, 0, 0}},
    ['0' - ' '] = {{14, 17, 19, 21, 25, 17, 14}},
    ['1' - ' '] = {{4, 12, 4, 4, 4, 4, 14}},
    ['2' - ' '] = {{14, 17, 1, 2, 4, 8, 31}},
    ['3' - ' '] = {{30, 1, 1, 14, 1, 1, 30}},
    ['4' - ' '] = {{2, 6, 10, 18, 31, 2, 2}},
    ['5' - ' '] = {{31, 16, 16, 30, 1, 1, 30}},
    ['6' - ' '] = {{14, 16, 16, 30, 17, 17, 14}},
    ['7' - ' '] = {{31, 1, 2, 4, 8, 8, 8}},
    ['8' - ' '] = {{14, 17, 17, 14, 17, 17, 14}},
    ['9' - ' '] = {{14, 17, 17, 15, 1, 1, 14}},
    [':' - ' '] = {{0, 4, 0, 0, 4, 0, 0}},
    ['>' - ' '] = {{16, 8, 4, 2, 4, 8, 16}},
    ['?' - ' '] = {{14, 17, 1, 2, 4, 0, 4}},
    ['A' - ' '] = {{14, 17, 17, 31, 17, 17, 17}},
    ['B' - ' '] = {{30, 17, 17, 30, 17, 17, 30}},
    ['C' - ' '] = {{14, 17, 16, 16, 16, 17, 14}},
    ['D' - ' '] = {{30, 17, 17, 17, 17, 17, 30}},
    ['E' - ' '] = {{31, 16, 16, 30, 16, 16, 31}},
    ['F' - ' '] = {{31, 16, 16, 30, 16, 16, 16}},
    ['G' - ' '] = {{14, 17, 16, 23, 17, 17, 15}},
    ['H' - ' '] = {{17, 17, 17, 31, 17, 17, 17}},
    ['I' - ' '] = {{14, 4, 4, 4, 4, 4, 14}},
    ['J' - ' '] = {{7, 2, 2, 2, 2, 18, 12}},
    ['K' - ' '] = {{17, 18, 20, 24, 20, 18, 17}},
    ['L' - ' '] = {{16, 16, 16, 16, 16, 16, 31}},
    ['M' - ' '] = {{17, 27, 21, 21, 17, 17, 17}},
    ['N' - ' '] = {{17, 25, 21, 19, 17, 17, 17}},
    ['O' - ' '] = {{14, 17, 17, 17, 17, 17, 14}},
    ['P' - ' '] = {{30, 17, 17, 30, 16, 16, 16}},
    ['Q' - ' '] = {{14, 17, 17, 17, 21, 18, 13}},
    ['R' - ' '] = {{30, 17, 17, 30, 20, 18, 17}},
    ['S' - ' '] = {{15, 16, 16, 14, 1, 1, 30}},
    ['T' - ' '] = {{31, 4, 4, 4, 4, 4, 4}},
    ['U' - ' '] = {{17, 17, 17, 17, 17, 17, 14}},
    ['V' - ' '] = {{17, 17, 17, 17, 17, 10, 4}},
    ['W' - ' '] = {{17, 17, 17, 21, 21, 21, 10}},
    ['X' - ' '] = {{17, 17, 10, 4, 10, 17, 17}},
    ['Y' - ' '] = {{17, 17, 10, 4, 4, 4, 4}},
    ['Z' - ' '] = {{31, 1, 2, 4, 8, 16, 31}},
};

#ifdef BIRD_PROFILE
enum bird_profile_render_reason {
    PROFILE_RENDER_STARTUP_FULL,
    PROFILE_RENDER_VIEW_CHANGE,
    PROFILE_RENDER_SELECTION_MOVEMENT,
    PROFILE_RENDER_VIEWPORT_CHANGE,
    PROFILE_RENDER_STATUS,
    PROFILE_RENDER_BATTERY,
    PROFILE_RENDER_FAVORITES_COMPLETION,
    PROFILE_RENDER_RECOVERY,
    PROFILE_RENDER_TEXT_SCROLL,
    PROFILE_RENDER_REASON_COUNT,
};

enum bird_profile_storage_source {
    PROFILE_STORAGE_SOURCE_NONE,
    PROFILE_STORAGE_SOURCE_LIVE,
    PROFILE_STORAGE_SOURCE_SYSROOT,
};

enum bird_profile_storage_stage {
    PROFILE_STORAGE_STAGE_NONE,
    PROFILE_STORAGE_STAGE_STORAGE_DIR,
    PROFILE_STORAGE_STAGE_CONFIG_DIR,
    PROFILE_STORAGE_STAGE_ROM_ROOT,
    PROFILE_STORAGE_STAGE_MARKER,
};

enum bird_profile_syscall_kind {
    PROFILE_SYSCALL_OPENAT,
    PROFILE_SYSCALL_CLOSE,
    PROFILE_SYSCALL_READ,
    PROFILE_SYSCALL_WRITE,
    PROFILE_SYSCALL_FSYNC,
    PROFILE_SYSCALL_IOCTL,
    PROFILE_SYSCALL_MMAP,
    PROFILE_SYSCALL_MUNMAP,
    PROFILE_SYSCALL_CLOCK,
    PROFILE_SYSCALL_PPOLL,
    PROFILE_SYSCALL_SOCKET,
    PROFILE_SYSCALL_BIND,
    PROFILE_SYSCALL_NANOSLEEP,
    PROFILE_SYSCALL_UNLINKAT,
    PROFILE_SYSCALL_RENAMEAT,
    PROFILE_SYSCALL_EXIT,
    PROFILE_SYSCALL_OTHER,
    PROFILE_SYSCALL_KIND_COUNT,
};

struct bird_profile_render_totals {
    u64 commits;
    u64 logical_pixels;
    u64 visible_bytes;
    u64 pages_written;
    u64 physical_bytes;
};

struct bird_profile_event_start {
    u64 input_read_ns;
    u64 filesystem_ops;
    u64 diagnostic_writes;
    u64 diagnostic_bytes;
    u64 syscall_kind[PROFILE_SYSCALL_KIND_COUNT];
};

struct bird_profile_state {
    struct bird_profile_render_totals render[PROFILE_RENDER_REASON_COUNT];
    u64 syscalls;
    u64 syscall_kind[PROFILE_SYSCALL_KIND_COUNT];
    u64 filesystem_ops;
    u64 diagnostic_writes;
    u64 diagnostic_bytes;
    u64 pre_barrier_filesystem_ops;
    u64 pre_barrier_diagnostic_writes;
    u64 pre_barrier_diagnostic_bytes;
    u64 application_entry_ns;
    u64 input_open_ns;
    u64 interactive_barrier_ns;
    u64 first_frame_marker_ns;
    u64 milestone_sequence;
    u64 application_entry_order;
    u64 input_open_order;
    u64 interactive_barrier_order;
    u64 first_frame_marker_order;
    u64 input_to_barrier_total_ns;
    u64 input_to_barrier_max_ns;
    u64 input_to_barrier_samples;
    u64 navigation_events;
    u64 navigation_batches;
    u64 frame_fingerprint_physical_bytes_read;
    u64 frame_fingerprint_visible_bytes_compared;
    u64 frame_fingerprint_pages_read;
    u64 event_pre_barrier_filesystem_ops;
    u64 event_pre_barrier_diagnostic_writes;
    u64 event_pre_barrier_diagnostic_bytes;
    u64 event_pre_barrier_syscall_kind[PROFILE_SYSCALL_KIND_COUNT];
    u64 barrier_to_resume_total_ns;
    u64 barrier_to_resume_max_ns;
    u64 barrier_to_resume_samples;
    u64 resume_before_barrier;
    u64 selection_ns;
    u64 selection_to_exit_ns;
    u64 current_logical_pixels;
    u64 current_visible_bytes;
    u64 current_physical_bytes;
    u64 current_page_mask;
    u64 input_read_ns;
    u64 event_start_filesystem_ops;
    u64 event_start_diagnostic_writes;
    u64 event_start_diagnostic_bytes;
    u64 event_start_syscall_kind[PROFILE_SYSCALL_KIND_COUNT];
    u64 event_barrier_ns;
    u64 barrier_generation;
    u64 event_barrier_generation;
    u64 output_records;
    u32 current_render_reason;
    int current_render_active;
    int interactive_barrier_seen;
    int input_open_seen;
    int event_active;
    int event_barrier_seen;
    int selection_pending;
    int emitting;
    int sampling;
    int application_entry_seen;
    int first_frame_marker_seen;
};

#ifdef BIRD_PROFILE_DEEP
struct bird_profile_deep_state {
    u64 string_calls;
    u64 string_bytes;
    u64 catalog_iterations;
    u64 glyph_lookups;
    u64 rectangle_calls;
    u64 clipped_pixels;
    u64 fast_rectangle_calls;
    u64 fast_row_spans;
    u64 fast_u32_stores;
    u64 fast_u64_stores;
    u64 fallback_rectangle_calls;
    u64 fallback_pixel_checks;
    u64 fallback_pixel_stores;
    u64 fallback_byte_stores;
};
static struct bird_profile_deep_state bird_profile_deep;
#endif

static struct bird_profile_state bird_profile;
static u32 bird_profile_storage_dir_source;
static u32 bird_profile_config_dir_source;
static long bird_profile_storage_live_result;
static long bird_profile_storage_sysroot_result;
static long bird_profile_config_live_result;
static long bird_profile_config_sysroot_result;
static int bird_profile_storage_signal_seen;
static u64 bird_profile_storage_after_signal_attempt;
static u64 bird_profile_now_ns(void);
static void bird_profile_application_entry(u64 now);
static void bird_profile_input_opened(void);
static void bird_profile_begin_event(void);
static void bird_profile_capture_event_start(
    struct bird_profile_event_start *start);
static void bird_profile_begin_event_from_start(
    const struct bird_profile_event_start *start);
static void bird_profile_finish_event(void);
static void bird_profile_navigation_event(void);
static void bird_profile_navigation_batch(void);
static void bird_profile_mark_selection(void);
static void bird_profile_cancel_selection(void);
static void bird_profile_resume_committed(void);
static void bird_profile_first_frame_marked(void);
static void bird_profile_emit_startup(void);
static void bird_profile_note_exit_and_emit(void);

static void bird_profile_note_syscall(long number) {
    u32 kind = PROFILE_SYSCALL_OTHER;
    if (bird_profile.emitting || bird_profile.sampling) return;
    if (number == 56) kind = PROFILE_SYSCALL_OPENAT;
    else if (number == 57) kind = PROFILE_SYSCALL_CLOSE;
    else if (number == 63) kind = PROFILE_SYSCALL_READ;
    else if (number == 64) kind = PROFILE_SYSCALL_WRITE;
    else if (number == 82) kind = PROFILE_SYSCALL_FSYNC;
    else if (number == 29) kind = PROFILE_SYSCALL_IOCTL;
    else if (number == 222) kind = PROFILE_SYSCALL_MMAP;
    else if (number == 215) kind = PROFILE_SYSCALL_MUNMAP;
    else if (number == 113) kind = PROFILE_SYSCALL_CLOCK;
    else if (number == 73) kind = PROFILE_SYSCALL_PPOLL;
    else if (number == 198) kind = PROFILE_SYSCALL_SOCKET;
    else if (number == 200) kind = PROFILE_SYSCALL_BIND;
    else if (number == 101) kind = PROFILE_SYSCALL_NANOSLEEP;
    else if (number == 35) kind = PROFILE_SYSCALL_UNLINKAT;
    else if (number == 38) kind = PROFILE_SYSCALL_RENAMEAT;
    else if (number == 93) kind = PROFILE_SYSCALL_EXIT;
    bird_profile.syscall_kind[kind]++;
    if (!bird_profile.emitting && !bird_profile.sampling)
        bird_profile.syscalls++;
}

static void bird_profile_note_filesystem(void) {
    bird_profile.filesystem_ops++;
    if (!bird_profile.interactive_barrier_seen)
        bird_profile.pre_barrier_filesystem_ops++;
}

static void bird_profile_note_diagnostic(u64 bytes) {
    bird_profile.diagnostic_writes++;
    bird_profile.diagnostic_bytes += bytes;
    if (!bird_profile.interactive_barrier_seen) {
        bird_profile.pre_barrier_diagnostic_writes++;
        bird_profile.pre_barrier_diagnostic_bytes += bytes;
    }
}

static void bird_profile_begin_render(u32 reason) {
    bird_profile.current_render_reason = reason < PROFILE_RENDER_REASON_COUNT
                                             ? reason
                                             : PROFILE_RENDER_RECOVERY;
    bird_profile.current_logical_pixels = 0;
    bird_profile.current_visible_bytes = 0;
    bird_profile.current_physical_bytes = 0;
    bird_profile.current_page_mask = 0;
    bird_profile.current_render_active = 1;
}

static void bird_profile_note_fb_span(int x, int framebuffer_y, u32 pixels,
                                      u32 bytes) {
    u32 page = fb_var.yres ? (u32)framebuffer_y / fb_var.yres : 0U;
    u64 offset;
    u64 stored_pixels;
    if (!pixels || (bytes != 2U && bytes != 3U && bytes != 4U))
        return;
    offset = (u64)framebuffer_y * fb_fix.line_length +
             (u64)(x + (int)fb_var.xoffset) * bytes;
    if (offset + bytes > fb_fix.smem_len) return;
    stored_pixels = (fb_fix.smem_len - offset) / bytes;
    if (stored_pixels > pixels) stored_pixels = pixels;
    bird_profile.current_physical_bytes += stored_pixels * bytes;
    if (framebuffer_y >= (int)fb_var.yoffset &&
        framebuffer_y < (int)(fb_var.yoffset + fb_var.yres))
        bird_profile.current_visible_bytes += stored_pixels * bytes;
    if (stored_pixels)
        bird_profile.current_page_mask |= 1UL << (page < 63U ? page : 63U);
}

static void bird_profile_note_rectangle(int x, int y, int width, int height) {
    int first_x;
    int last_x;
    int first_y;
    int last_y;
    int yy;
    u32 bytes;
    u32 visible_width;
    u64 logical_pixels;
#ifdef BIRD_PROFILE_DEEP
    u64 screen_pixels;
#endif
    if (!bird_profile.current_render_active || width <= 0 || height <= 0)
        return;
    logical_pixels = (u64)(u32)width * (u64)(u32)height;
    bird_profile.current_logical_pixels += logical_pixels;
    first_x = x < 0 ? 0 : x;
    last_x = x + width > (int)fb_var.xres
                 ? (int)fb_var.xres : x + width;
    first_y = y < 0 ? 0 : y;
    last_y = y + height > (int)fb_var.yres
                 ? (int)fb_var.yres : y + height;
    if (first_x >= last_x || first_y >= last_y) {
#ifdef BIRD_PROFILE_DEEP
        bird_profile_deep.clipped_pixels += logical_pixels;
#endif
        return;
    }
    visible_width = (u32)(last_x - first_x);
#ifdef BIRD_PROFILE_DEEP
    screen_pixels = (u64)visible_width * (u64)(last_y - first_y);
    bird_profile_deep.clipped_pixels += logical_pixels - screen_pixels;
#endif
    bytes = (fb_var.bits_per_pixel + 7U) / 8U;
    for (yy = first_y; yy < last_y; yy++) {
        bird_profile_note_fb_span(first_x, yy, visible_width, bytes);
        if (fb_var.yres_virtual >= fb_var.yres * 2U)
            bird_profile_note_fb_span(first_x, yy + (int)fb_var.yres,
                                      visible_width, bytes);
        else if (fb_var.yoffset)
            bird_profile_note_fb_span(first_x, yy + (int)fb_var.yoffset,
                                      visible_width, bytes);
    }
}

static u64 bird_profile_page_count(u64 mask) {
    u64 count = 0;
    while (mask) {
        count += mask & 1UL;
        mask >>= 1;
    }
    return count;
}

static void bird_profile_note_barrier(int interactive) {
    struct bird_profile_render_totals *total;
    u64 now;
    u64 delta;
    u32 kind;
    if (!bird_profile.current_render_active) return;
    now = bird_profile_now_ns();
    total = &bird_profile.render[bird_profile.current_render_reason];
    total->commits++;
    total->logical_pixels += bird_profile.current_logical_pixels;
    total->visible_bytes += bird_profile.current_visible_bytes;
    total->pages_written += bird_profile_page_count(bird_profile.current_page_mask);
    total->physical_bytes += bird_profile.current_physical_bytes;
    bird_profile.barrier_generation++;
    if (interactive && !bird_profile.interactive_barrier_seen) {
        bird_profile.interactive_barrier_seen = 1;
        bird_profile.interactive_barrier_ns = now;
        bird_profile.interactive_barrier_order = ++bird_profile.milestone_sequence;
    }
    if (bird_profile.event_active) {
        delta = now >= bird_profile.input_read_ns
                    ? now - bird_profile.input_read_ns : 0;
        bird_profile.input_to_barrier_total_ns += delta;
        if (delta > bird_profile.input_to_barrier_max_ns)
            bird_profile.input_to_barrier_max_ns = delta;
        bird_profile.input_to_barrier_samples++;
        bird_profile.event_pre_barrier_filesystem_ops +=
            bird_profile.filesystem_ops - bird_profile.event_start_filesystem_ops;
        bird_profile.event_pre_barrier_diagnostic_writes +=
            bird_profile.diagnostic_writes - bird_profile.event_start_diagnostic_writes;
        bird_profile.event_pre_barrier_diagnostic_bytes +=
            bird_profile.diagnostic_bytes - bird_profile.event_start_diagnostic_bytes;
        for (kind = 0; kind < PROFILE_SYSCALL_KIND_COUNT; kind++)
            bird_profile.event_pre_barrier_syscall_kind[kind] +=
                bird_profile.syscall_kind[kind] -
                bird_profile.event_start_syscall_kind[kind];
        bird_profile.event_barrier_ns = now;
        bird_profile.event_barrier_generation = bird_profile.barrier_generation;
        bird_profile.event_barrier_seen = 1;
    }
    bird_profile.current_render_active = 0;
}

#ifdef BIRD_PROFILE_DEEP
static void bird_profile_deep_note_string(u64 bytes) {
    bird_profile_deep.string_calls++;
    bird_profile_deep.string_bytes += bytes;
}
#define BIRD_PROFILE_DEEP_STRING(bytes) bird_profile_deep_note_string(bytes)
#define BIRD_PROFILE_DEEP_STRING_BYTE() (bird_profile_deep.string_bytes++)
#define BIRD_PROFILE_DEEP_CATALOG_ITERATION() \
    (bird_profile_deep.catalog_iterations++)
#define BIRD_PROFILE_DEEP_GLYPH_LOOKUP() (bird_profile_deep.glyph_lookups++)
#define BIRD_PROFILE_DEEP_RECTANGLE() (bird_profile_deep.rectangle_calls++)
#define BIRD_PROFILE_DEEP_FAST_RECTANGLE(rows) do { \
    bird_profile_deep.fast_rectangle_calls++; \
    bird_profile_deep.fast_row_spans += (rows); \
} while (0)
#define BIRD_PROFILE_DEEP_FAST_U32_STORES(stores) \
    (bird_profile_deep.fast_u32_stores += (stores))
#define BIRD_PROFILE_DEEP_FAST_U64_STORES(stores) \
    (bird_profile_deep.fast_u64_stores += (stores))
#define BIRD_PROFILE_DEEP_FALLBACK_RECTANGLE() \
    (bird_profile_deep.fallback_rectangle_calls++)
#define BIRD_PROFILE_DEEP_FALLBACK_PIXEL_CHECK() \
    (bird_profile_deep.fallback_pixel_checks++)
#define BIRD_PROFILE_DEEP_FALLBACK_PIXEL_STORE(bytes) do { \
    bird_profile_deep.fallback_pixel_stores++; \
    bird_profile_deep.fallback_byte_stores += (bytes); \
} while (0)
#else
#define BIRD_PROFILE_DEEP_STRING(bytes) ((void)0)
#define BIRD_PROFILE_DEEP_STRING_BYTE() ((void)0)
#define BIRD_PROFILE_DEEP_CATALOG_ITERATION() ((void)0)
#define BIRD_PROFILE_DEEP_GLYPH_LOOKUP() ((void)0)
#define BIRD_PROFILE_DEEP_RECTANGLE() ((void)0)
#define BIRD_PROFILE_DEEP_FAST_RECTANGLE(rows) ((void)0)
#define BIRD_PROFILE_DEEP_FAST_U32_STORES(stores) ((void)0)
#define BIRD_PROFILE_DEEP_FAST_U64_STORES(stores) ((void)0)
#define BIRD_PROFILE_DEEP_FALLBACK_RECTANGLE() ((void)0)
#define BIRD_PROFILE_DEEP_FALLBACK_PIXEL_CHECK() ((void)0)
#define BIRD_PROFILE_DEEP_FALLBACK_PIXEL_STORE(bytes) ((void)0)
#endif

#define BIRD_PROFILE_SYSCALL(number) bird_profile_note_syscall(number)
#define BIRD_PROFILE_FILESYSTEM() bird_profile_note_filesystem()
#define BIRD_PROFILE_DIAGNOSTIC(bytes) bird_profile_note_diagnostic(bytes)
#define BIRD_PROFILE_RENDER(reason) bird_profile_begin_render(reason)
#define BIRD_PROFILE_RECTANGLE(x, y, width, height) \
    bird_profile_note_rectangle(x, y, width, height)
#define BIRD_PROFILE_BARRIER() bird_profile_note_barrier(1)
#define BIRD_PROFILE_NONINTERACTIVE_BARRIER() bird_profile_note_barrier(0)
#define BIRD_PROFILE_APPLICATION_ENTRY(now) bird_profile_application_entry(now)
#define BIRD_PROFILE_INPUT_OPENED() bird_profile_input_opened()
#define BIRD_PROFILE_BEGIN_EVENT() bird_profile_begin_event()
#define BIRD_PROFILE_FINISH_EVENT() bird_profile_finish_event()
#define BIRD_PROFILE_NAVIGATION_EVENT() bird_profile_navigation_event()
#define BIRD_PROFILE_NAVIGATION_BATCH() bird_profile_navigation_batch()
#define BIRD_PROFILE_FRAME_HASH(physical_bytes, visible_bytes, pages) \
    bird_profile_frame_hash(physical_bytes, visible_bytes, pages)
#define BIRD_PROFILE_MARK_SELECTION() bird_profile_mark_selection()
#define BIRD_PROFILE_CANCEL_SELECTION() bird_profile_cancel_selection()
#define BIRD_PROFILE_RESUME_COMMITTED() bird_profile_resume_committed()
#define BIRD_PROFILE_FIRST_FRAME_MARKED() bird_profile_first_frame_marked()
#define BIRD_PROFILE_EMIT_STARTUP() bird_profile_emit_startup()
#define BIRD_PROFILE_EXIT_AND_EMIT() bird_profile_note_exit_and_emit()
#else
#define BIRD_PROFILE_SYSCALL(number)
#define BIRD_PROFILE_FILESYSTEM()
#define BIRD_PROFILE_DIAGNOSTIC(bytes)
#define BIRD_PROFILE_RENDER(reason)
#define BIRD_PROFILE_RECTANGLE(x, y, width, height)
#define BIRD_PROFILE_BARRIER()
#define BIRD_PROFILE_NONINTERACTIVE_BARRIER()
#define BIRD_PROFILE_DEEP_STRING(bytes)
#define BIRD_PROFILE_DEEP_STRING_BYTE()
#define BIRD_PROFILE_DEEP_CATALOG_ITERATION()
#define BIRD_PROFILE_DEEP_GLYPH_LOOKUP()
#define BIRD_PROFILE_DEEP_RECTANGLE()
#define BIRD_PROFILE_DEEP_FAST_RECTANGLE(rows)
#define BIRD_PROFILE_DEEP_FAST_U32_STORES(stores)
#define BIRD_PROFILE_DEEP_FAST_U64_STORES(stores)
#define BIRD_PROFILE_DEEP_FALLBACK_RECTANGLE()
#define BIRD_PROFILE_DEEP_FALLBACK_PIXEL_CHECK()
#define BIRD_PROFILE_DEEP_FALLBACK_PIXEL_STORE(bytes)
#define BIRD_PROFILE_APPLICATION_ENTRY(now)
#define BIRD_PROFILE_INPUT_OPENED()
#define BIRD_PROFILE_BEGIN_EVENT()
#define BIRD_PROFILE_FINISH_EVENT()
#define BIRD_PROFILE_NAVIGATION_EVENT()
#define BIRD_PROFILE_NAVIGATION_BATCH()
#define BIRD_PROFILE_FRAME_HASH(physical_bytes, visible_bytes, pages)
#define BIRD_PROFILE_MARK_SELECTION()
#define BIRD_PROFILE_CANCEL_SELECTION()
#define BIRD_PROFILE_RESUME_COMMITTED()
#define BIRD_PROFILE_FIRST_FRAME_MARKED()
#define BIRD_PROFILE_EMIT_STARTUP()
#define BIRD_PROFILE_EXIT_AND_EMIT()
#endif

/* The launcher starts with the catalogue compiled into it. Each card also
 * carries its own catalogue file, written in the background by
 * bird-library-index.py. Both share one fixed-width layout, so every accessor
 * reads through this view and switching to the card's tables is a pointer
 * swap. When the file's identity equals the compiled one, the view never
 * changes and the file body is never read. */
struct catalog_view {
    const char *pool;
    const u32 *system_name_offsets;
    const u32 *system_core_offsets;
    const u32 *system_firsts;
    const u32 *system_counts;
    const u8 *system_launch_kinds;
    const u32 *entry_name_offsets;
    const u32 *entry_path_offsets;
    const u8 *entry_systems;
    const u16 *entry_path_order_xor;
    const u32 *media_category_name_offsets;
    const u32 *media_category_core_offsets;
    const u32 *media_category_firsts;
    const u32 *media_category_counts;
    const u8 *media_category_sections;
    const u8 *media_category_launch_kinds;
    const u32 *media_entry_name_offsets;
    const u32 *media_entry_path_offsets;
    const u8 *media_entry_categories;
    u32 pool_bytes;
    u32 system_count;
    u32 entry_count;
    u32 media_category_count;
    u32 media_entry_count;
    u32 listen_first;
    u32 listen_count;
    u32 read_first;
    u32 read_count;
    u32 watch_first;
    u32 watch_count;
    u64 id_a;
    u64 id_b;
};

static const struct catalog_view catalog_embedded = {
    catalog_string_pool,
    catalog_system_name_offsets,
    catalog_system_core_offsets,
    catalog_system_firsts,
    catalog_system_counts,
    catalog_system_launch_kinds,
    catalog_entry_name_offsets,
    catalog_entry_path_offsets,
    catalog_entry_systems,
    catalog_entry_path_order_xor,
    catalog_media_category_name_offsets,
    catalog_media_category_core_offsets,
    catalog_media_category_firsts,
    catalog_media_category_counts,
    catalog_media_category_sections,
    catalog_media_category_launch_kinds,
    catalog_media_entry_name_offsets,
    catalog_media_entry_path_offsets,
    catalog_media_entry_categories,
    (u32)CATALOG_STRING_POOL_BYTES,
    CATALOG_SYSTEM_COUNT,
    CATALOG_ENTRY_COUNT,
    CATALOG_MEDIA_CATEGORY_COUNT,
    CATALOG_MEDIA_ENTRY_COUNT,
    CATALOG_LISTEN_CATEGORY_FIRST,
    CATALOG_LISTEN_CATEGORY_COUNT,
    CATALOG_READ_CATEGORY_FIRST,
    CATALOG_READ_CATEGORY_COUNT,
    CATALOG_WATCH_CATEGORY_FIRST,
    CATALOG_WATCH_CATEGORY_COUNT,
    CATALOG_CONTENT_ID_A,
    CATALOG_CONTENT_ID_B,
};

static struct catalog_view catalog = {
    catalog_string_pool,
    catalog_system_name_offsets,
    catalog_system_core_offsets,
    catalog_system_firsts,
    catalog_system_counts,
    catalog_system_launch_kinds,
    catalog_entry_name_offsets,
    catalog_entry_path_offsets,
    catalog_entry_systems,
    catalog_entry_path_order_xor,
    catalog_media_category_name_offsets,
    catalog_media_category_core_offsets,
    catalog_media_category_firsts,
    catalog_media_category_counts,
    catalog_media_category_sections,
    catalog_media_category_launch_kinds,
    catalog_media_entry_name_offsets,
    catalog_media_entry_path_offsets,
    catalog_media_entry_categories,
    (u32)CATALOG_STRING_POOL_BYTES,
    CATALOG_SYSTEM_COUNT,
    CATALOG_ENTRY_COUNT,
    CATALOG_MEDIA_CATEGORY_COUNT,
    CATALOG_MEDIA_ENTRY_COUNT,
    CATALOG_LISTEN_CATEGORY_FIRST,
    CATALOG_LISTEN_CATEGORY_COUNT,
    CATALOG_READ_CATEGORY_FIRST,
    CATALOG_READ_CATEGORY_COUNT,
    CATALOG_WATCH_CATEGORY_FIRST,
    CATALOG_WATCH_CATEGORY_COUNT,
    CATALOG_CONTENT_ID_A,
    CATALOG_CONTENT_ID_B,
};

/* Keep every runtime consumer behind this fixed-index interface. Generated
 * strings live in one immutable pool and fixed-width arrays carry only byte
 * offsets or scalar fields; no catalog pointer table needs relocation. These
 * accessors remain in the launcher translation unit so the optimizer can
 * inline each pool lookup completely. */
static const char *catalog_system_name(u32 index) {
    return catalog.pool + catalog.system_name_offsets[index];
}

static const char *catalog_system_core(u32 index) {
    return catalog.pool + catalog.system_core_offsets[index];
}

static u32 catalog_system_first(u32 index) {
    return catalog.system_firsts[index];
}

static u32 catalog_system_entry_count(u32 index) {
    return catalog.system_counts[index];
}

static u32 catalog_system_launch_kind(u32 index) {
    return catalog.system_launch_kinds[index];
}

static const char *catalog_entry_name(u32 index) {
    return catalog.pool + catalog.entry_name_offsets[index];
}

static const char *catalog_entry_path(u32 index) {
    return catalog.pool + catalog.entry_path_offsets[index];
}

static u32 catalog_entry_system(u32 index) {
    return catalog.entry_systems[index];
}

static const char *catalog_media_category_name(u32 index) {
    return catalog.pool + catalog.media_category_name_offsets[index];
}

static const char *catalog_media_category_core(u32 index) {
    return catalog.pool + catalog.media_category_core_offsets[index];
}

static u32 catalog_media_category_first(u32 index) {
    return catalog.media_category_firsts[index];
}

static u32 catalog_media_category_entry_count(u32 index) {
    return catalog.media_category_counts[index];
}

static u32 catalog_media_category_section(u32 index) {
    return catalog.media_category_sections[index];
}

static u32 catalog_media_category_launch_kind(u32 index) {
    return catalog.media_category_launch_kinds[index];
}

static const char *catalog_media_entry_name(u32 index) {
    return catalog.pool + catalog.media_entry_name_offsets[index];
}

static const char *catalog_media_entry_path(u32 index) {
    return catalog.pool + catalog.media_entry_path_offsets[index];
}

static u32 __attribute__((unused)) catalog_media_entry_category(u32 index) {
    return catalog.media_entry_categories[index];
}

static u32 catalog_entry_path_order_index(u32 ordinal) {
    return (u32)catalog.entry_path_order_xor[ordinal] ^ ordinal;
}

#ifdef BIRD_HOST_TEST
extern long bird_test_syscall6(long number, long a0, long a1, long a2,
                               long a3, long a4, long a5);
#endif

static long syscall6(long number, long a0, long a1, long a2, long a3, long a4, long a5) {
    BIRD_PROFILE_SYSCALL(number);
#ifdef BIRD_HOST_TEST
    return bird_test_syscall6(number, a0, a1, a2, a3, a4, a5);
#else
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    register long x3 __asm__("x3") = a3;
    register long x4 __asm__("x4") = a4;
    register long x5 __asm__("x5") = a5;
    register long x8 __asm__("x8") = number;
    __asm__ volatile("svc 0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5), "r"(x8) : "memory", "cc");
    return x0;
#endif
}

static long sys_open(const char *path, int flags) {
    BIRD_PROFILE_FILESYSTEM();
    return syscall6(56, AT_FDCWD, (long)path, flags, 0, 0, 0);
}

static long sys_close(int fd) {
    return syscall6(57, fd, 0, 0, 0, 0, 0);
}

static long sys_read(int fd, void *buffer, u64 length) {
    return syscall6(63, fd, (long)buffer, (long)length, 0, 0, 0);
}

static long sys_write(int fd, const void *buffer, u64 length) {
    return syscall6(64, fd, (long)buffer, (long)length, 0, 0, 0);
}

static long sys_fsync(int fd) {
    return syscall6(82, fd, 0, 0, 0, 0, 0);
}

static long sys_ioctl(int fd, u64 request, void *arg) {
    return syscall6(29, fd, (long)request, (long)arg, 0, 0, 0);
}

static void *sys_mmap(u64 length) {
    return (void *)syscall6(222, 0, (long)length, PROT_READ | PROT_WRITE, MAP_SHARED, fb_fd, 0);
}

static void *sys_mmap_readonly(int fd, u64 length) {
    return (void *)syscall6(222, 0, (long)length, PROT_READ,
                            MAP_PRIVATE, fd, 0);
}

static long sys_lseek(int fd, s64 offset, int whence) {
    return syscall6(62, fd, (long)offset, whence, 0, 0, 0);
}

static long sys_munmap(void *address, u64 length) {
    return syscall6(215, (long)address, (long)length, 0, 0, 0, 0);
}

static long sys_clock_gettime(struct timespec *value) {
    return syscall6(113, CLOCK_BOOTTIME, (long)value, 0, 0, 0, 0);
}

static long sys_ppoll(struct pollfd *fds, u64 count, struct timespec *timeout) {
    return syscall6(73, (long)fds, (long)count, (long)timeout, 0, 0, 0);
}

static long sys_inotify_init1(int flags) {
    return syscall6(26, flags, 0, 0, 0, 0, 0);
}

static long sys_inotify_add_watch(int fd, const char *path, u32 mask) {
    BIRD_PROFILE_FILESYSTEM();
    return syscall6(27, fd, (long)path, mask, 0, 0, 0);
}

static long sys_socket(int domain, int type, int protocol) {
    return syscall6(198, domain, type, protocol, 0, 0, 0);
}

static long sys_bind(int fd, const struct sockaddr_nl *address, u32 length) {
    return syscall6(200, fd, (long)address, length, 0, 0, 0);
}

static void sys_nanosleep(s64 nanoseconds) {
    struct timespec request;
    request.sec = 0;
    request.nsec = nanoseconds;
    syscall6(101, (long)&request, 0, 0, 0, 0, 0);
}

__attribute__((noreturn)) static void sys_exit(int status) {
    syscall6(93, status, 0, 0, 0, 0, 0);
    __builtin_unreachable();
}

static u64 string_length(const char *text) {
    u64 length = 0;
    while (text[length]) length++;
    BIRD_PROFILE_DEEP_STRING(length + 1U);
    return length;
}

static int string_equal(const char *left, const char *right) {
    while (*left && *left == *right) {
        BIRD_PROFILE_DEEP_STRING_BYTE();
        left++;
        right++;
    }
    BIRD_PROFILE_DEEP_STRING_BYTE();
    return *left == *right;
}

static int string_starts_with(const char *text, const char *prefix) {
    while (*prefix) {
        BIRD_PROFILE_DEEP_STRING_BYTE();
        if (*text++ != *prefix++) return 0;
    }
    return 1;
}

/* Runtime, input, and power exist before the storage handoff. Storage is
 * deliberately excluded: opening its mountpoint before mount --move would
 * retain the covered empty directory forever. */
static void open_critical_path_anchors(void) {
    if (runtime_dir_fd < 0)
        runtime_dir_fd = (int)sys_open("/run/bird", O_RDONLY | O_NONBLOCK);
    if (input_dir_fd < 0)
        input_dir_fd = (int)sys_open("/dev/input", O_RDONLY | O_NONBLOCK);
}

static void open_power_path_anchor(void) {
    if (power_dir_fd < 0)
        power_dir_fd = (int)sys_open("/sys/class/power_supply/battery",
                                     O_RDONLY | O_NONBLOCK);
}

static void close_storage_anchors(void) {
    if (storage_dir_fd >= 0) sys_close(storage_dir_fd);
    if (config_dir_fd >= 0) sys_close(config_dir_fd);
    storage_dir_fd = -1;
    config_dir_fd = -1;
#ifdef BIRD_PROFILE
    bird_profile_storage_dir_source = PROFILE_STORAGE_SOURCE_NONE;
    bird_profile_config_dir_source = PROFILE_STORAGE_SOURCE_NONE;
    bird_profile_storage_live_result = 0;
    bird_profile_storage_sysroot_result = 0;
    bird_profile_config_live_result = 0;
    bird_profile_config_sysroot_result = 0;
#endif
}

/* The early process receives its edge only after prepare_sysroot has published
 * the completed tree below /sysroot. A final-root process has no edge and uses
 * the already-mounted live tree. Each process gets exactly one acquisition
 * attempt; failure is a readiness-contract failure, never a polling mode. */
static void acquire_storage_anchors_once(void) {
#ifdef BIRD_PROFILE
    if (STORAGE_READY_SIGNAL[0]) {
        bird_profile_storage_sysroot_result =
            sys_open("/sysroot/storage", O_RDONLY | O_NONBLOCK);
        storage_dir_fd = (int)bird_profile_storage_sysroot_result;
        if (storage_dir_fd >= 0)
            bird_profile_storage_dir_source = PROFILE_STORAGE_SOURCE_SYSROOT;
        bird_profile_config_sysroot_result =
            sys_open("/sysroot/storage/bird-data/Bird/state",
                     O_RDONLY | O_NONBLOCK);
        config_dir_fd = (int)bird_profile_config_sysroot_result;
        if (config_dir_fd >= 0)
            bird_profile_config_dir_source = PROFILE_STORAGE_SOURCE_SYSROOT;
    } else {
        bird_profile_storage_live_result =
            sys_open(LIVE_STORAGE_ROOT, O_RDONLY | O_NONBLOCK);
        storage_dir_fd = (int)bird_profile_storage_live_result;
        if (storage_dir_fd >= 0)
            bird_profile_storage_dir_source = PROFILE_STORAGE_SOURCE_LIVE;
        bird_profile_config_live_result =
            sys_open("/storage/bird-data/Bird/state", O_RDONLY | O_NONBLOCK);
        config_dir_fd = (int)bird_profile_config_live_result;
        if (config_dir_fd >= 0)
            bird_profile_config_dir_source = PROFILE_STORAGE_SOURCE_LIVE;
    }
#else
    if (STORAGE_READY_SIGNAL[0]) {
        storage_dir_fd = (int)sys_open("/sysroot/storage",
                                      O_RDONLY | O_NONBLOCK);
        config_dir_fd = (int)sys_open("/sysroot/storage/bird-data/Bird/state",
                                     O_RDONLY | O_NONBLOCK);
    } else {
        storage_dir_fd = (int)sys_open(LIVE_STORAGE_ROOT,
                                      O_RDONLY | O_NONBLOCK);
        config_dir_fd = (int)sys_open("/storage/bird-data/Bird/state",
                                     O_RDONLY | O_NONBLOCK);
    }
#endif
}

static int anchored_dirfd(const char *path, const char **relative) {
    static const char run_root[] = "/run/bird";
    static const char input_root[] = "/dev/input";
    static const char power_root[] = "/sys/class/power_supply/battery";
    static const char config_root[] = "/storage/bird-data/Bird/state";
    u64 length;

    length = sizeof(run_root) - 1U;
    if (runtime_dir_fd >= 0 && string_starts_with(path, run_root) &&
        path[length] == '/') {
        *relative = path + length + 1U;
        return runtime_dir_fd;
    }
    length = sizeof(input_root) - 1U;
    if (input_dir_fd >= 0 && string_starts_with(path, input_root) &&
        path[length] == '/') {
        *relative = path + length + 1U;
        return input_dir_fd;
    }
    length = sizeof(power_root) - 1U;
    if (power_dir_fd >= 0 && string_starts_with(path, power_root) &&
        path[length] == '/') {
        *relative = path + length + 1U;
        return power_dir_fd;
    }
    length = sizeof(config_root) - 1U;
    if (config_dir_fd >= 0 && string_starts_with(path, config_root) &&
        path[length] == '/') {
        *relative = path + length + 1U;
        return config_dir_fd;
    }
    length = string_length(LIVE_STORAGE_ROOT);
    if (storage_dir_fd >= 0 && string_starts_with(path, LIVE_STORAGE_ROOT) &&
        path[length] == '/') {
        *relative = path + length + 1U;
        return storage_dir_fd;
    }
    *relative = path;
    return AT_FDCWD;
}

static long fixed_open(const char *path, int flags) {
    const char *relative;
    int dirfd = anchored_dirfd(path, &relative);
    BIRD_PROFILE_FILESYSTEM();
    return syscall6(56, dirfd, (long)relative, flags, 0, 0, 0);
}

static long fixed_create(const char *path, int flags, int mode) {
    const char *relative;
    int dirfd = anchored_dirfd(path, &relative);
    BIRD_PROFILE_FILESYSTEM();
    return syscall6(56, dirfd, (long)relative, flags, mode, 0, 0);
}

static long fixed_unlink(const char *path) {
    const char *relative;
    int dirfd = anchored_dirfd(path, &relative);
    BIRD_PROFILE_FILESYSTEM();
    return syscall6(35, dirfd, (long)relative, 0, 0, 0, 0);
}

static long fixed_rename(const char *old_path, const char *new_path) {
    const char *old_relative;
    const char *new_relative;
    int old_dirfd = anchored_dirfd(old_path, &old_relative);
    int new_dirfd = anchored_dirfd(new_path, &new_relative);
    BIRD_PROFILE_FILESYSTEM();
    return syscall6(38, old_dirfd, (long)old_relative,
                    new_dirfd, (long)new_relative, 0, 0);
}

/*
 * Canonical catalog paths are also the live fixed-device paths. Validate the
 * exact game and media roots; do not admit arbitrary files below /storage.
 */
/* Return the checked byte count so writers need no second scan. */
static u32 catalog_path_supported(const char *path) {
    u64 game_root_length = string_length(CATALOG_GAME_ROOT);
    u64 media_root_length = string_length(CATALOG_MEDIA_ROOT);
    u64 length = 0;

    while (path[length]) {
        u8 byte = (u8)path[length];
        BIRD_PROFILE_DEEP_STRING_BYTE();
        if (length >= CATALOG_PATH_MAX_BYTES || byte < 32U || byte == 127U)
            return 0;
        length++;
    }
    BIRD_PROFILE_DEEP_STRING_BYTE();
    return ((length > game_root_length &&
            string_starts_with(path, CATALOG_GAME_ROOT) &&
            path[game_root_length] == '/') ||
           (length > media_root_length &&
            string_starts_with(path, CATALOG_MEDIA_ROOT) &&
            path[media_root_length] == '/')) ? (u32)length : 0;
}

static const char *resolve_live_path(const char *path) {
    if (!catalog_path_supported(path)) return 0;
    return path;
}

static void log_text(const char *text) {
#ifdef BIRD_PROFILE
    u64 length = string_length(text);
    BIRD_PROFILE_DIAGNOSTIC(length);
    sys_write(1, text, length);
#else
    sys_write(1, text, string_length(text));
#endif
}

static void log_number(u64 value) {
    char buffer[24];
    int position = 23;
    buffer[position--] = 0;
    if (!value) buffer[position--] = '0';
    while (value) {
        buffer[position--] = (char)('0' + (value % 10));
        value /= 10;
    }
    BIRD_PROFILE_DIAGNOSTIC((u64)(22 - position));
    sys_write(1, &buffer[position + 1], (u64)(22 - position));
}

static u64 boot_ms(void) {
    struct timespec now;
    if (sys_clock_gettime(&now) < 0) return 0;
    return (u64)now.sec * 1000UL + (u64)(now.nsec / 1000000L);
}

#ifdef BIRD_PROFILE
static const char *bird_profile_storage_source_name(u32 source) {
    if (source == PROFILE_STORAGE_SOURCE_LIVE) return "live";
    if (source == PROFILE_STORAGE_SOURCE_SYSROOT) return "sysroot";
    return "unavailable";
}

static const char *bird_profile_storage_stage_name(u32 stage) {
    if (stage == PROFILE_STORAGE_STAGE_STORAGE_DIR) return "storage-dir";
    if (stage == PROFILE_STORAGE_STAGE_CONFIG_DIR) return "config-dir";
    if (stage == PROFILE_STORAGE_STAGE_ROM_ROOT) return "rom-root";
    if (stage == PROFILE_STORAGE_STAGE_MARKER) return "marker";
    return "unknown";
}

static u64 bird_profile_storage_errno(long result) {
    return result < 0 ? (u64)-result : 0U;
}

static void bird_profile_storage_signal_received(void) {
    bird_profile_storage_signal_seen = 1;
    bird_profile_storage_after_signal_attempt = 0U;
}

static void bird_profile_storage_probe_failed(u32 stage, long result, u64 now) {
    if (!bird_profile_storage_signal_seen) return;
    log_text("bird_profile storage_probe result=failed boot_ms=");
    log_number(now);
    log_text(" post_signal_attempt=");
    log_number(bird_profile_storage_after_signal_attempt);
    log_text(" stage=");
    log_text(bird_profile_storage_stage_name(stage));
    log_text(" errno=");
    log_number(bird_profile_storage_errno(result));
    log_text(" storage_source=");
    log_text(bird_profile_storage_source_name(
        bird_profile_storage_dir_source));
    log_text(" config_source=");
    log_text(bird_profile_storage_source_name(
        bird_profile_config_dir_source));
    if (stage == PROFILE_STORAGE_STAGE_STORAGE_DIR) {
        log_text(" live_errno=");
        log_number(bird_profile_storage_errno(
            bird_profile_storage_live_result));
        log_text(" sysroot_errno=");
        log_number(bird_profile_storage_errno(
            bird_profile_storage_sysroot_result));
    } else if (stage == PROFILE_STORAGE_STAGE_CONFIG_DIR) {
        log_text(" live_errno=");
        log_number(bird_profile_storage_errno(
            bird_profile_config_live_result));
        log_text(" sysroot_errno=");
        log_number(bird_profile_storage_errno(
            bird_profile_config_sysroot_result));
    }
    log_text("\n");
}

static void bird_profile_storage_probe_ready(u64 now) {
    if (!bird_profile_storage_signal_seen) return;
    log_text("bird_profile storage_probe result=ready boot_ms=");
    log_number(now);
    log_text(" after_signal=");
    log_number((u64)bird_profile_storage_signal_seen);
    log_text(" post_signal_attempt=");
    log_number(bird_profile_storage_after_signal_attempt);
    log_text(" storage_source=");
    log_text(bird_profile_storage_source_name(
        bird_profile_storage_dir_source));
    log_text(" config_source=");
    log_text(bird_profile_storage_source_name(
        bird_profile_config_dir_source));
    log_text("\n");
}

static const char *bird_profile_render_name[PROFILE_RENDER_REASON_COUNT] = {
    "startup-full",
    "view-change",
    "selection-movement",
    "viewport-change",
    "status",
    "battery",
    "favorites-completion",
    "recovery",
    "text-scroll",
};

static const char *bird_profile_syscall_name[PROFILE_SYSCALL_KIND_COUNT] = {
    "openat", "close", "read", "write", "fsync", "ioctl", "mmap",
    "munmap", "clock", "ppoll", "socket", "bind", "nanosleep",
    "unlinkat", "renameat", "exit", "other",
};

static u64 bird_profile_now_ns(void) {
    struct timespec now;
    bird_profile.sampling = 1;
    (void)sys_clock_gettime(&now);
    bird_profile.sampling = 0;
    return (u64)now.sec * 1000000000UL + (u64)now.nsec;
}

static void bird_profile_zero(void *memory, u64 bytes) {
    u8 *cursor = (u8 *)memory;
    while (bytes--) *cursor++ = 0;
}

static void bird_profile_reset(void) {
    bird_profile_zero(&bird_profile, sizeof(bird_profile));
#ifdef BIRD_PROFILE_DEEP
    bird_profile_zero(&bird_profile_deep, sizeof(bird_profile_deep));
#endif
}

static void bird_profile_application_entry(u64 now) {
    bird_profile.application_entry_ns = now;
    bird_profile.application_entry_order = ++bird_profile.milestone_sequence;
    bird_profile.application_entry_seen = 1;
}

static void bird_profile_input_opened(void) {
    if (bird_profile.input_open_seen) return;
    bird_profile.input_open_ns = bird_profile_now_ns();
    bird_profile.input_open_order = ++bird_profile.milestone_sequence;
    bird_profile.input_open_seen = 1;
}

static void bird_profile_begin_event(void) {
    struct bird_profile_event_start start;
    bird_profile_capture_event_start(&start);
    bird_profile_begin_event_from_start(&start);
}

static void bird_profile_capture_event_start(
    struct bird_profile_event_start *start) {
    u32 kind;
    start->input_read_ns = bird_profile_now_ns();
    start->filesystem_ops = bird_profile.filesystem_ops;
    start->diagnostic_writes = bird_profile.diagnostic_writes;
    start->diagnostic_bytes = bird_profile.diagnostic_bytes;
    for (kind = 0; kind < PROFILE_SYSCALL_KIND_COUNT; kind++)
        start->syscall_kind[kind] = bird_profile.syscall_kind[kind];
}

static void bird_profile_begin_event_from_start(
    const struct bird_profile_event_start *start) {
    u32 kind;
    bird_profile.event_active = 1;
    bird_profile.event_barrier_seen = 0;
    bird_profile.event_barrier_ns = 0;
    bird_profile.event_barrier_generation = bird_profile.barrier_generation;
    bird_profile.input_read_ns = start->input_read_ns;
    bird_profile.event_start_filesystem_ops = start->filesystem_ops;
    bird_profile.event_start_diagnostic_writes = start->diagnostic_writes;
    bird_profile.event_start_diagnostic_bytes = start->diagnostic_bytes;
    for (kind = 0; kind < PROFILE_SYSCALL_KIND_COUNT; kind++)
        bird_profile.event_start_syscall_kind[kind] = start->syscall_kind[kind];
}

static void bird_profile_navigation_event(void) {
    bird_profile.navigation_events++;
}

static void bird_profile_navigation_batch(void) {
    bird_profile.navigation_batches++;
}

static void bird_profile_frame_hash(u64 physical_bytes, u64 visible_bytes,
                                    u64 pages) {
    bird_profile.frame_fingerprint_physical_bytes_read += physical_bytes;
    bird_profile.frame_fingerprint_visible_bytes_compared += visible_bytes;
    bird_profile.frame_fingerprint_pages_read += pages;
}

static void bird_profile_finish_event(void) {
    bird_profile.event_active = 0;
    bird_profile.event_barrier_seen = 0;
    bird_profile.event_barrier_ns = 0;
}

static void bird_profile_mark_selection(void) {
    bird_profile.selection_ns = bird_profile.event_active
                                    ? bird_profile.input_read_ns
                                    : bird_profile_now_ns();
    bird_profile.selection_pending = 1;
}

static void bird_profile_cancel_selection(void) {
    bird_profile.selection_pending = 0;
    bird_profile.selection_ns = 0;
}

static void bird_profile_resume_committed(void) {
    u64 now;
    u64 delta;
    if (!bird_profile.event_active) return;
    if (!bird_profile.event_barrier_seen) {
        bird_profile.resume_before_barrier++;
        return;
    }
    now = bird_profile_now_ns();
    delta = now >= bird_profile.event_barrier_ns
                ? now - bird_profile.event_barrier_ns : 0;
    bird_profile.barrier_to_resume_total_ns += delta;
    if (delta > bird_profile.barrier_to_resume_max_ns)
        bird_profile.barrier_to_resume_max_ns = delta;
    bird_profile.barrier_to_resume_samples++;
}

static void bird_profile_first_frame_marked(void) {
    bird_profile.first_frame_marker_ns = bird_profile_now_ns();
    bird_profile.first_frame_marker_order = ++bird_profile.milestone_sequence;
    bird_profile.first_frame_marker_seen = 1;
}

static void bird_profile_write_text(const char *text) {
    const char *end = text;
    while (*end) end++;
    (void)sys_write(1, text, (u64)(end - text));
}

static void bird_profile_write_number(u64 value) {
    char buffer[24];
    int position = 23;
    buffer[position--] = 0;
    if (!value) buffer[position--] = '0';
    while (value) {
        buffer[position--] = (char)('0' + value % 10U);
        value /= 10U;
    }
    (void)sys_write(1, &buffer[position + 1], (u64)(22 - position));
}

static void bird_profile_write_interval(const char *name, int start_seen,
                                        u64 start, u64 start_order,
                                        int end_seen, u64 end, u64 end_order,
                                        const char *reverse_reason) {
    bird_profile_write_text(" ");
    bird_profile_write_text(name);
    bird_profile_write_text("=");
    if (!start_seen || !end_seen) {
        bird_profile_write_text("unavailable");
    } else if (end_order < start_order) {
        bird_profile_write_text("unavailable:");
        bird_profile_write_text(reverse_reason);
    } else {
        bird_profile_write_number(end - start);
    }
}

static void bird_profile_emit_framebuffer_format(void) {
    u64 page_bytes = (u64)fb_fix.line_length * fb_var.yres;
    u64 virtual_pages = fb_var.yres
                            ? (fb_var.yres_virtual + fb_var.yres - 1U) /
                                  fb_var.yres
                            : 0U;
    u64 mapped_pages = page_bytes
                           ? ((u64)fb_fix.smem_len + page_bytes - 1U) /
                                 page_bytes
                           : 0U;
    u64 mapped_remainder = page_bytes ? fb_fix.smem_len % page_bytes : 0U;
    u64 active_page = fb_var.yres ? fb_var.yoffset / fb_var.yres : 0U;
    bird_profile.output_records++;
    bird_profile_write_text("bird_profile framebuffer_format path=");
    bird_profile_write_text(
        framebuffer_path == FRAMEBUFFER_PATH_RG34XX_XRGB8888
            ? "rg34xx-xrgb8888" : "diagnostic-fallback");
    bird_profile_write_text(" mismatch_mask=");
    bird_profile_write_number(framebuffer_mismatch_mask);
    bird_profile_write_text(" visible=");
    bird_profile_write_number(fb_var.xres);
    bird_profile_write_text("x");
    bird_profile_write_number(fb_var.yres);
    bird_profile_write_text(" virtual=");
    bird_profile_write_number(fb_var.xres_virtual);
    bird_profile_write_text("x");
    bird_profile_write_number(fb_var.yres_virtual);
    bird_profile_write_text(" offset=");
    bird_profile_write_number(fb_var.xoffset);
    bird_profile_write_text(":");
    bird_profile_write_number(fb_var.yoffset);
    bird_profile_write_text(" bpp=");
    bird_profile_write_number(fb_var.bits_per_pixel);
    bird_profile_write_text(" grayscale=");
    bird_profile_write_number(fb_var.grayscale);
    bird_profile_write_text(" nonstd=");
    bird_profile_write_number(fb_var.nonstd);
    bird_profile_write_text(" red=");
    bird_profile_write_number(fb_var.red.offset);
    bird_profile_write_text(":");
    bird_profile_write_number(fb_var.red.length);
    bird_profile_write_text(":");
    bird_profile_write_number(fb_var.red.msb_right);
    bird_profile_write_text(" green=");
    bird_profile_write_number(fb_var.green.offset);
    bird_profile_write_text(":");
    bird_profile_write_number(fb_var.green.length);
    bird_profile_write_text(":");
    bird_profile_write_number(fb_var.green.msb_right);
    bird_profile_write_text(" blue=");
    bird_profile_write_number(fb_var.blue.offset);
    bird_profile_write_text(":");
    bird_profile_write_number(fb_var.blue.length);
    bird_profile_write_text(":");
    bird_profile_write_number(fb_var.blue.msb_right);
    bird_profile_write_text(" transp=");
    bird_profile_write_number(fb_var.transp.offset);
    bird_profile_write_text(":");
    bird_profile_write_number(fb_var.transp.length);
    bird_profile_write_text(":");
    bird_profile_write_number(fb_var.transp.msb_right);
    bird_profile_write_text(" type=");
    bird_profile_write_number(fb_fix.type);
    bird_profile_write_text(" type_aux=");
    bird_profile_write_number(fb_fix.type_aux);
    bird_profile_write_text(" visual=");
    bird_profile_write_number(fb_fix.visual);
    bird_profile_write_text(" pansteps=");
    bird_profile_write_number(fb_fix.xpanstep);
    bird_profile_write_text(":");
    bird_profile_write_number(fb_fix.ypanstep);
    bird_profile_write_text(":");
    bird_profile_write_number(fb_fix.ywrapstep);
    bird_profile_write_text(" stride=");
    bird_profile_write_number(fb_fix.line_length);
    bird_profile_write_text(" smem_len=");
    bird_profile_write_number(fb_fix.smem_len);
    bird_profile_write_text(" page_bytes=");
    bird_profile_write_number(page_bytes);
    bird_profile_write_text(" virtual_pages=");
    bird_profile_write_number(virtual_pages);
    bird_profile_write_text(" mapped_pages=");
    bird_profile_write_number(mapped_pages);
    bird_profile_write_text(" mapped_remainder=");
    bird_profile_write_number(mapped_remainder);
    bird_profile_write_text(" active_page=");
    bird_profile_write_number(active_page);
    bird_profile_write_text(" activate=");
    bird_profile_write_number(fb_var.activate);
    bird_profile_write_text(" vmode=");
    bird_profile_write_number(fb_var.vmode);
    bird_profile_write_text(" rotate=");
    bird_profile_write_number(fb_var.rotate);
    bird_profile_write_text(" colorspace=");
    bird_profile_write_number(fb_var.colorspace);
    bird_profile_write_text(" accel=");
    bird_profile_write_number(fb_fix.accel);
    bird_profile_write_text(" capabilities=");
    bird_profile_write_number(fb_fix.capabilities);
    bird_profile_write_text(" renderer_page_policy=");
    bird_profile_write_text(
        framebuffer_path == FRAMEBUFFER_PATH_RG34XX_XRGB8888
            ? "fixed-0" : "diagnostic-recovery");
    bird_profile_write_text("\n");
}

static void bird_profile_emit_startup(void) {
    if (!bird_profile.interactive_barrier_seen) return;
    bird_profile.emitting = 1;
    bird_profile.output_records++;
    bird_profile_write_text("bird_profile milestone=startup");
    bird_profile_write_interval("entry_to_input_open_ns",
                                bird_profile.application_entry_seen,
                                bird_profile.application_entry_ns,
                                bird_profile.application_entry_order,
                                bird_profile.input_open_seen,
                                bird_profile.input_open_ns,
                                bird_profile.input_open_order,
                                "input-before-entry");
    bird_profile_write_interval("input_open_to_interactive_barrier_ns",
                                bird_profile.input_open_seen,
                                bird_profile.input_open_ns,
                                bird_profile.input_open_order,
                                bird_profile.interactive_barrier_seen,
                                bird_profile.interactive_barrier_ns,
                                bird_profile.interactive_barrier_order,
                                "barrier-before-input");
    bird_profile_write_interval("barrier_to_first_frame_marker_ns",
                                bird_profile.interactive_barrier_seen,
                                bird_profile.interactive_barrier_ns,
                                bird_profile.interactive_barrier_order,
                                bird_profile.first_frame_marker_seen,
                                bird_profile.first_frame_marker_ns,
                                bird_profile.first_frame_marker_order,
                                "marker-before-barrier");
    bird_profile_write_text(" pre_barrier_filesystem_namespace_ops=");
    bird_profile_write_number(bird_profile.pre_barrier_filesystem_ops);
    bird_profile_write_text(" pre_barrier_diagnostic_writes=");
    bird_profile_write_number(bird_profile.pre_barrier_diagnostic_writes);
    bird_profile_write_text(" pre_barrier_diagnostic_bytes=");
    bird_profile_write_number(bird_profile.pre_barrier_diagnostic_bytes);
    bird_profile_write_text(" frame_fingerprint_physical_bytes_read=");
    bird_profile_write_number(
        bird_profile.frame_fingerprint_physical_bytes_read);
    bird_profile_write_text(" frame_fingerprint_visible_bytes_compared=");
    bird_profile_write_number(
        bird_profile.frame_fingerprint_visible_bytes_compared);
    bird_profile_write_text(" frame_fingerprint_pages_read=");
    bird_profile_write_number(bird_profile.frame_fingerprint_pages_read);
    bird_profile_write_text("\n");
    bird_profile_emit_framebuffer_format();
    bird_profile.emitting = 0;
}

static void bird_profile_emit_render_totals(void) {
    u32 reason;
    for (reason = 0; reason < PROFILE_RENDER_REASON_COUNT; reason++) {
        const struct bird_profile_render_totals *total =
            &bird_profile.render[reason];
        if (!total->commits) continue;
        bird_profile.output_records++;
        bird_profile_write_text("bird_profile render_reason=");
        bird_profile_write_text(bird_profile_render_name[reason]);
        bird_profile_write_text(" commits=");
        bird_profile_write_number(total->commits);
        bird_profile_write_text(" logical_pixels_requested=");
        bird_profile_write_number(total->logical_pixels);
        bird_profile_write_text(" visible_framebuffer_bytes=");
        bird_profile_write_number(total->visible_bytes);
        bird_profile_write_text(" pages_written=");
        bird_profile_write_number(total->pages_written);
        bird_profile_write_text(" physical_bytes_stored=");
        bird_profile_write_number(total->physical_bytes);
        bird_profile_write_text("\n");
    }
}

static void bird_profile_emit_syscall_totals(void) {
    u32 kind;
    bird_profile.output_records++;
    bird_profile_write_text("bird_profile syscall_categories");
    for (kind = 0; kind < PROFILE_SYSCALL_KIND_COUNT; kind++) {
        bird_profile_write_text(" ");
        bird_profile_write_text(bird_profile_syscall_name[kind]);
        bird_profile_write_text("=");
        bird_profile_write_number(bird_profile.syscall_kind[kind]);
    }
    bird_profile_write_text("\n");
}

static void bird_profile_emit_event_syscall_totals(void) {
    u32 kind;
    bird_profile.output_records++;
    bird_profile_write_text("bird_profile event_pre_barrier_syscalls");
    for (kind = 0; kind < PROFILE_SYSCALL_KIND_COUNT; kind++) {
        bird_profile_write_text(" ");
        bird_profile_write_text(bird_profile_syscall_name[kind]);
        bird_profile_write_text("=");
        bird_profile_write_number(
            bird_profile.event_pre_barrier_syscall_kind[kind]);
    }
    bird_profile_write_text("\n");
}

static void bird_profile_note_exit_and_emit(void) {
    u64 now = bird_profile_now_ns();
    if (bird_profile.selection_pending && now >= bird_profile.selection_ns)
        bird_profile.selection_to_exit_ns = now - bird_profile.selection_ns;
    if (!bird_profile.interactive_barrier_seen) return;
    bird_profile.emitting = 1;
    bird_profile.output_records++;
    bird_profile_write_text("bird_profile milestone=exit");
    bird_profile_write_text(" input_read_to_barrier_samples=");
    bird_profile_write_number(bird_profile.input_to_barrier_samples);
    bird_profile_write_text(" input_read_to_barrier_total_ns=");
    bird_profile_write_number(bird_profile.input_to_barrier_total_ns);
    bird_profile_write_text(" input_read_to_barrier_max_ns=");
    bird_profile_write_number(bird_profile.input_to_barrier_max_ns);
    bird_profile_write_text(" navigation_events=");
    bird_profile_write_number(bird_profile.navigation_events);
    bird_profile_write_text(" navigation_batches=");
    bird_profile_write_number(bird_profile.navigation_batches);
    bird_profile_write_text(" frame_fingerprint_physical_bytes_read=");
    bird_profile_write_number(
        bird_profile.frame_fingerprint_physical_bytes_read);
    bird_profile_write_text(" frame_fingerprint_visible_bytes_compared=");
    bird_profile_write_number(
        bird_profile.frame_fingerprint_visible_bytes_compared);
    bird_profile_write_text(" frame_fingerprint_pages_read=");
    bird_profile_write_number(bird_profile.frame_fingerprint_pages_read);
    bird_profile_write_text(" event_pre_barrier_filesystem_namespace_ops=");
    bird_profile_write_number(bird_profile.event_pre_barrier_filesystem_ops);
    bird_profile_write_text(" event_pre_barrier_diagnostic_writes=");
    bird_profile_write_number(bird_profile.event_pre_barrier_diagnostic_writes);
    bird_profile_write_text(" event_pre_barrier_diagnostic_bytes=");
    bird_profile_write_number(bird_profile.event_pre_barrier_diagnostic_bytes);
    bird_profile_write_text(" barrier_to_resume_samples=");
    bird_profile_write_number(bird_profile.barrier_to_resume_samples);
    bird_profile_write_text(" barrier_to_resume_total_ns=");
    bird_profile_write_number(bird_profile.barrier_to_resume_total_ns);
    bird_profile_write_text(" barrier_to_resume_max_ns=");
    bird_profile_write_number(bird_profile.barrier_to_resume_max_ns);
    bird_profile_write_text(" resume_before_barrier=");
    bird_profile_write_number(bird_profile.resume_before_barrier);
    bird_profile_write_text(" barrier_to_resume_commit_ns=");
    if (bird_profile.barrier_to_resume_samples)
        bird_profile_write_number(bird_profile.barrier_to_resume_total_ns);
    else if (bird_profile.resume_before_barrier)
        bird_profile_write_text("unavailable:commit-before-barrier");
    else
        bird_profile_write_text("unavailable");
    bird_profile_write_text(" selection_to_launcher_exit_ns=");
    if (bird_profile.selection_pending)
        bird_profile_write_number(bird_profile.selection_to_exit_ns);
    else
        bird_profile_write_text("unavailable");
    bird_profile_write_text(" syscalls=");
    bird_profile_write_number(bird_profile.syscalls);
    bird_profile_write_text(" filesystem_namespace_ops=");
    bird_profile_write_number(bird_profile.filesystem_ops);
    bird_profile_write_text(" diagnostic_writes=");
    bird_profile_write_number(bird_profile.diagnostic_writes);
    bird_profile_write_text(" diagnostic_bytes=");
    bird_profile_write_number(bird_profile.diagnostic_bytes);
    bird_profile_write_text("\n");
    bird_profile_emit_syscall_totals();
    bird_profile_emit_event_syscall_totals();
    bird_profile_emit_render_totals();
#ifdef BIRD_PROFILE_DEEP
    bird_profile.output_records++;
    bird_profile_write_text("bird_profile_deep string_calls=");
    bird_profile_write_number(bird_profile_deep.string_calls);
    bird_profile_write_text(" string_bytes=");
    bird_profile_write_number(bird_profile_deep.string_bytes);
    bird_profile_write_text(" catalog_iterations=");
    bird_profile_write_number(bird_profile_deep.catalog_iterations);
    bird_profile_write_text(" glyph_lookups=");
    bird_profile_write_number(bird_profile_deep.glyph_lookups);
    bird_profile_write_text(" rectangle_calls=");
    bird_profile_write_number(bird_profile_deep.rectangle_calls);
    bird_profile_write_text(" clipped_pixels=");
    bird_profile_write_number(bird_profile_deep.clipped_pixels);
    bird_profile_write_text(" fast_rectangle_calls=");
    bird_profile_write_number(bird_profile_deep.fast_rectangle_calls);
    bird_profile_write_text(" fast_row_spans=");
    bird_profile_write_number(bird_profile_deep.fast_row_spans);
    bird_profile_write_text(" fast_u32_stores=");
    bird_profile_write_number(bird_profile_deep.fast_u32_stores);
    bird_profile_write_text(" fast_u64_stores=");
    bird_profile_write_number(bird_profile_deep.fast_u64_stores);
    bird_profile_write_text(" fallback_rectangle_calls=");
    bird_profile_write_number(bird_profile_deep.fallback_rectangle_calls);
    bird_profile_write_text(" fallback_pixel_checks=");
    bird_profile_write_number(bird_profile_deep.fallback_pixel_checks);
    bird_profile_write_text(" fallback_pixel_stores=");
    bird_profile_write_number(bird_profile_deep.fallback_pixel_stores);
    bird_profile_write_text(" fallback_byte_stores=");
    bird_profile_write_number(bird_profile_deep.fallback_byte_stores);
    bird_profile_write_text("\n");
#endif
    bird_profile.emitting = 0;
}
#endif

/*
 * Charging is owned by the AXP717 kernel driver. Bird reads its fixed sysfs
 * contract directly and blocks on kernel uevents, so the indicator needs no
 * polling timer, helper daemon or dependency on the later ROCKNIX service
 * graph. The second path keeps the launcher useful with an unpatched kernel.
 */
static int read_charging_state(void) {
    static const char *paths[] = {
        "/sys/class/power_supply/battery/status",
        "/sys/class/power_supply/axp20x-battery/status",
    };
    char value[32];
    u32 index;

    for (index = 0; index < sizeof(paths) / sizeof(paths[0]); index++) {
        long fd = fixed_open(paths[index], O_RDONLY | O_NONBLOCK);
        long count;
        if (fd < 0) continue;
        count = sys_read((int)fd, value, sizeof(value) - 1U);
        sys_close((int)fd);
        if (count <= 0) continue;
        value[count] = 0;
        return string_starts_with(value, "Charging") ? 1 : 0;
    }
    return -1;
}

static int read_battery_percent_path(const char *path) {
    char value[16];
    long fd = fixed_open(path, O_RDONLY | O_NONBLOCK);
    long count;
    long offset = 0;
    int result = 0;
    int digits = 0;

    if (fd < 0) return -1;
    count = sys_read((int)fd, value, sizeof(value));
    sys_close((int)fd);
    if (count <= 0) return -1;
    while (offset < count && (value[offset] == ' ' || value[offset] == '\t'))
        offset++;
    while (offset < count && value[offset] >= '0' && value[offset] <= '9') {
        result = result * 10 + (value[offset++] - '0');
        digits++;
    }
    return digits && result <= 100 ? result : -1;
}

static int read_battery_percent_direct(void) {
    static const char *paths[] = {
        "/sys/class/power_supply/battery/capacity",
        "/sys/class/power_supply/axp20x-battery/capacity",
    };
    u32 index;

    for (index = 0; index < sizeof(paths) / sizeof(paths[0]); index++) {
        int result = read_battery_percent_path(paths[index]);
        if (result >= 0) return result;
    }
    return -1;
}

static int read_battery_percent(void) {
    int result = read_battery_percent_direct();
    if (result >= 0) return result;
    return read_battery_percent_path("/tmp/battery.percent");
}

static int read_battery_percent_cached_first(void) {
    int result = read_battery_percent_path("/tmp/battery.percent");
    if (result >= 0) return result;
    return read_battery_percent_direct();
}

static int open_power_events(void) {
    struct sockaddr_nl address;
    long fd = sys_socket(AF_NETLINK, SOCK_DGRAM | SOCK_NONBLOCK,
                         NETLINK_KOBJECT_UEVENT);
    if (fd < 0) return -1;
    address.family = AF_NETLINK;
    address.padding = 0;
    address.pid = 0;
    address.groups = 1;
    if (sys_bind((int)fd, &address, sizeof(address)) < 0) {
        sys_close((int)fd);
        return -1;
    }
    return (int)fd;
}

static u64 next_retry_delay(u64 delay) {
    if (delay >= AUX_RETRY_MAX_MS / 2UL) return AUX_RETRY_MAX_MS;
    return delay * 2UL;
}

static int classify_poll_result(long result) {
    if (result >= 0) return POLL_RESULT_READY;
    if (result == -EINTR) return POLL_RESULT_INTERRUPTED;
    return POLL_RESULT_FAILED;
}

static int poll_descriptor_failed(short revents) {
    return (revents & (POLLERR | POLLHUP | POLLNVAL)) != 0;
}

static int input_drain_allows_pending_dispatch(long terminal_result,
                                               int reconnect_required) {
    return terminal_result == -EAGAIN && !reconnect_required;
}

static u64 next_poll_retry_ms(u64 delay) {
    if (delay >= POLL_RETRY_MAX_MS / 2UL) return POLL_RETRY_MAX_MS;
    return delay * 2UL;
}

static u64 recover_poll_delay(u64 delay) {
    sys_nanosleep((s64)(delay * 1000000UL));
    return next_poll_retry_ms(delay);
}

static void schedule_power_event_retry(const char *reason) {
    if (power_event_fd >= 0) sys_close(power_event_fd);
    power_event_fd = -1;
    if (power_event_retry_count >= AUX_RETRY_LIMIT) {
        power_event_disabled = 1;
        log_text("power_uevent result=degraded reason=");
        log_text(reason);
        log_text("\n");
        return;
    }
    next_power_event_retry = boot_ms() + power_event_retry_ms;
    power_event_retry_count++;
    log_text("power_uevent result=retry reason=");
    log_text(reason);
    log_text(" delay_ms=");
    log_number(power_event_retry_ms);
    log_text(" attempt=");
    log_number(power_event_retry_count);
    log_text("\n");
    power_event_retry_ms = next_retry_delay(power_event_retry_ms);
}

static void try_power_event_open_at(u64 now, int time_sampled) {
    int reopened;
    if (power_event_fd >= 0 || power_event_disabled) return;
    if (next_power_event_retry) {
        if (!time_sampled) now = boot_ms();
        if (now < next_power_event_retry) return;
    }
    reopened = open_power_events();
    if (reopened < 0) {
        schedule_power_event_retry("open-failed");
        return;
    }
    power_event_fd = reopened;
    if (power_event_retry_count)
        log_text("power_uevent result=recovered\n");
    next_power_event_retry = 0;
}

static void try_power_event_open(void) {
    try_power_event_open_at(0U, 0);
}

static void disable_storage_signal(const char *reason) {
    if (storage_signal_fd >= 0) sys_close(storage_signal_fd);
    storage_signal_fd = -1;
    storage_signal_disabled = 1;
    log_text("storage_signal result=contract-failed reason=");
    log_text(reason);
    log_text("\n");
}

static void open_storage_signal_once(void) {
    long reopened;
    if (storage_signal_fd >= 0 || storage_signal_disabled || storage_ready)
        return;
    if (!STORAGE_READY_SIGNAL[0]) {
        storage_signal_disabled = 1;
        return;
    }
    reopened = fixed_open(STORAGE_READY_SIGNAL, O_RDWR | O_NONBLOCK);
    if (reopened < 0) {
        disable_storage_signal("open-failed");
        return;
    }
    storage_signal_fd = (int)reopened;
}

static int is_power_supply_uevent(const char *event, u64 length) {
    u64 offset = 0;
    while (offset < length) {
        const char *field = event + offset;
        u64 field_length = string_length(field);
        if (string_equal(field, "SUBSYSTEM=power_supply")) return 1;
        offset += field_length + 1U;
    }
    return 0;
}

static void mark_first_frame(void) {
    long fd = fixed_create(FIRST_FRAME_MARKER,
                           O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd >= 0) {
        sys_close((int)fd);
        BIRD_PROFILE_FIRST_FRAME_MARKED();
    }
}

static int write_exact(int fd, const char *buffer, u64 length) {
    while (length) {
        long written = sys_write(fd, buffer, length);
        if (written <= 0) return -1;
        buffer += written;
        length -= (u64)written;
    }
    return 0;
}

static int compare_catalog_path(const char *line, u32 length,
                                const char *path) {
    u32 offset = 0U;
    while (offset < length && path[offset]) {
        u8 left = (u8)line[offset];
        u8 right = (u8)path[offset];
        BIRD_PROFILE_DEEP_STRING_BYTE();
        BIRD_PROFILE_DEEP_STRING_BYTE();
        if (left < right) return -1;
        if (left > right) return 1;
        offset++;
    }
    if (offset == length) {
        BIRD_PROFILE_DEEP_STRING_BYTE();
        return path[offset] ? -1 : 0;
    }
    BIRD_PROFILE_DEEP_STRING_BYTE();
    return 1;
}

static u32 catalog_find_entry_by_path(const char *line, u32 length) {
    u32 low = 0U;
    u32 high = catalog.entry_count;
    while (low < high) {
        u32 middle = low + (high - low) / 2U;
        u32 catalog_index = catalog_entry_path_order_index(middle);
        int comparison;
        BIRD_PROFILE_DEEP_CATALOG_ITERATION();
        comparison = compare_catalog_path(
            line, length, catalog_entry_path(catalog_index));
        if (comparison < 0)
            high = middle;
        else if (comparison > 0)
            low = middle + 1U;
        else
            return catalog_index;
    }
    return catalog.entry_count;
}

static int bitmap_is_favorite(const u8 *bitmap, u32 catalog_index) {
    return (bitmap[catalog_index >> 3] &
            (u8)(1U << (catalog_index & 7U))) != 0;
}

static void bitmap_set_favorite(u8 *bitmap, u32 catalog_index, int enabled) {
    u8 mask = (u8)(1U << (catalog_index & 7U));
    if (enabled)
        bitmap[catalog_index >> 3] |= mask;
    else
        bitmap[catalog_index >> 3] &= (u8)~mask;
}

static int is_favorite(u32 catalog_index) {
    return bitmap_is_favorite(favorites, catalog_index);
}

static u32 favorite_index_lower_bound(const u16 *indices, u32 count,
                                      u32 catalog_index) {
    u32 low = 0U;
    u32 high = count;
    while (low < high) {
        u32 middle = low + (high - low) / 2U;
        if ((u32)indices[middle] < catalog_index)
            low = middle + 1U;
        else
            high = middle;
    }
    return low;
}

static void set_favorite(u32 catalog_index, int enabled) {
    u32 position;
    u32 offset;
    int current;
    if (catalog_index >= catalog.entry_count) return;
    current = is_favorite(catalog_index);
    if (current == !!enabled) return;
    position = favorite_index_lower_bound(favorite_indices, favorite_count,
                                          catalog_index);
    if (enabled) {
        for (offset = favorite_count; offset > position; offset--)
            favorite_indices[offset] = favorite_indices[offset - 1U];
        favorite_indices[position] = (u16)catalog_index;
        bitmap_set_favorite(favorites, catalog_index, 1);
        favorite_count++;
        return;
    }
    if (position >= favorite_count ||
        (u32)favorite_indices[position] != catalog_index)
        return;
    for (offset = position + 1U; offset < favorite_count; offset++)
        favorite_indices[offset - 1U] = favorite_indices[offset];
    favorite_count--;
    bitmap_set_favorite(favorites, catalog_index, 0);
}

static u32 favorite_catalog_index(u32 ordinal) {
    if (ordinal >= favorite_count) return catalog.entry_count;
    return favorite_indices[ordinal];
}

static int match_favorite_path(const char *line, u32 length, u8 *bitmap,
                               u32 *count) {
    u32 catalog_index = catalog_find_entry_by_path(line, length);
    if (catalog_index >= catalog.entry_count) return 0;
    if (!bitmap_is_favorite(bitmap, catalog_index)) {
        bitmap_set_favorite(bitmap, catalog_index, 1);
        (*count)++;
    }
    return 1;
}

static u32 rebuild_favorite_index(const u8 *bitmap) {
    u32 catalog_index;
    u32 count = 0U;
    for (catalog_index = 0U; catalog_index < catalog.entry_count;
         catalog_index++) {
        BIRD_PROFILE_DEEP_CATALOG_ITERATION();
        if (bitmap_is_favorite(bitmap, catalog_index))
            favorite_indices[count++] = (u16)catalog_index;
    }
    return count;
}

static void log_favorite_line_issue(u64 line_number, const char *reason,
                                    u64 path_bytes) {
    log_text("favorites_line line=");
    log_number(line_number);
    log_text(" result=ignored reason=");
    log_text(reason);
    log_text(" bytes=");
    log_number(path_bytes);
    log_text("\n");
}

static int favorite_line_well_formed(const char *line, u32 length) {
    u32 i;
    if (!length || line[0] != '/') return 0;
    for (i = 0; i < length; i++) {
        u8 byte = (u8)line[i];
        if (byte < 32U || byte == 127U) return 0;
    }
    return 1;
}

static void load_favorite_line(const char *line, u32 stored_length,
                               u64 raw_length, u64 line_number,
                               int overflow, char last_byte, u8 *bitmap,
                               u32 *count) {
    u64 path_bytes = raw_length;
    u32 path_length = stored_length;

    /* Accept a single CR only as the terminator of a CRLF file. */
    if (path_bytes && last_byte == '\r') path_bytes--;
    if (!overflow && path_length && line[path_length - 1U] == '\r')
        path_length--;

    if (overflow || path_bytes > CATALOG_PATH_MAX_BYTES) {
        log_favorite_line_issue(line_number, "over-limit", path_bytes);
        return;
    }
    if (!favorite_line_well_formed(line, path_length)) {
        log_favorite_line_issue(line_number,
                                path_length ? "malformed" : "empty",
                                path_bytes);
        return;
    }
    if (!match_favorite_path(line, path_length, bitmap, count)) {
        favorites_unresolved = 1;
        log_favorite_line_issue(line_number, "not-in-catalog", path_bytes);
    }
}

static void clear_favorites(void) {
    u32 i;
    for (i = 0; i < sizeof(favorites); i++) favorites[i] = 0;
    favorite_count = 0;
}

static void schedule_favorites_retry(const char *stage, long error) {
    u64 now = boot_ms();

    clear_favorites();
    favorites_loaded = 0;
    next_favorites_retry = now + favorites_retry_ms;
    if (favorites_retry_count != (u32)-1) favorites_retry_count++;
    log_text("favorites_load boot_ms=");
    log_number(now);
    log_text(" result=retry stage=");
    log_text(stage);
    log_text(" errno=");
    log_number((u64)-error);
    log_text(" delay_ms=");
    log_number(favorites_retry_ms);
    log_text(" attempt=");
    log_number(favorites_retry_count);
    log_text("\n");
    if (favorites_retry_ms < FAVORITES_RETRY_MAX_MS / 2UL)
        favorites_retry_ms *= 2UL;
    else
        favorites_retry_ms = FAVORITES_RETRY_MAX_MS;
}

static void finish_favorites_load(const u8 *bitmap, u32 count,
                                  const char *result) {
    u32 i;
    for (i = 0; i < sizeof(favorites); i++) favorites[i] = bitmap[i];
    favorite_count = rebuild_favorite_index(favorites);
    if (favorite_count != count) result = "index-recovered";
    favorites_loaded = 1;
    next_favorites_retry = 0;
    favorites_retry_ms = FAVORITES_RETRY_INITIAL_MS;
    favorites_retry_count = 0;
    if (view == VIEW_GAMES)
        pending_render_invalid |= RENDER_INVALID_CONTENT;
    log_text("favorites_load boot_ms=");
    log_number(boot_ms());
    log_text(" result=");
    log_text(result);
    log_text(" count=");
    log_number(favorite_count);
    log_text("\n");
}

static void load_favorites(void) {
    char chunk[512];
    /* One extra byte permits a maximum-sized CRLF line. Paths need no NUL. */
    char line[CATALOG_PATH_MAX_BYTES + 1U];
    u8 candidate[CATALOG_FAVORITES_BYTES];
    u32 candidate_count = 0;
    u32 line_length = 0;
    u64 raw_length = 0;
    u64 line_number = 1;
    int overflow = 0;
    char last_byte = 0;
    u32 i;
    u64 now;
    long fd;
    long count;

    if (favorites_loaded) return;
    if (!storage_ready) {
        log_text("favorites_load boot_ms=");
        log_number(boot_ms());
        log_text(" result=deferred-storage\n");
        return;
    }
    now = boot_ms();
    if (now < next_favorites_retry) return;
    for (i = 0; i < sizeof(candidate); i++) candidate[i] = 0;

    favorites_unresolved = 0;
    fd = fixed_open(FAVORITES_PATH, O_RDONLY);
    if (fd < 0) {
        if (fd == -ENOENT) {
            finish_favorites_load(candidate, 0, "new");
            return;
        }
        schedule_favorites_retry("open", fd);
        return;
    }

    for (;;) {
        long offset;
        count = sys_read((int)fd, chunk, sizeof(chunk));
        if (count == -EINTR) continue;
        if (count <= 0) break;
        for (offset = 0; offset < count; offset++) {
            char c = chunk[offset];
            if (c == '\n') {
                load_favorite_line(line, line_length, raw_length, line_number,
                                   overflow, last_byte, candidate,
                                   &candidate_count);
                line_length = 0;
                raw_length = 0;
                overflow = 0;
                last_byte = 0;
                line_number++;
            } else {
                raw_length++;
                last_byte = c;
                if (line_length < sizeof(line))
                    line[line_length++] = c;
                else
                    overflow = 1;
            }
        }
    }
    if (count < 0) {
        sys_close((int)fd);
        schedule_favorites_retry("read", count);
        return;
    }
    if (raw_length || overflow)
        load_favorite_line(line, line_length, raw_length, line_number,
                           overflow, last_byte, candidate, &candidate_count);
    sys_close((int)fd);
    finish_favorites_load(candidate, candidate_count, "ready");
}

static void capture_ui_resume_state(struct ui_resume_state *state) {
    state->magic = UI_RESUME_MAGIC;
    state->catalog_tag = (u32)catalog.id_a;
    state->view = view;
    if (view == VIEW_MEDIA_ENTRIES)
        state->active_index = active_media_category;
    else if (view == VIEW_MEDIA_CATEGORIES)
        state->active_index = media_section;
    else
        state->active_index = active_system;
    state->selection = selection;
}

/* One fixed diagnostic record per successful checkpoint. All fields retain
 * their original decimal spelling; the bounded buffer holds four full u64s.
 * Keep this after the visible response and atomic resume publication. */
static void log_ui_resume_saved(u64 timestamp, u32 saved_view,
                                u32 active_index, u32 saved_selection) {
    static const char *const labels[] = {
        "ui_resume_save boot_ms=", " view=", " active_index=", " selection="
    };
    const u64 values[] = { timestamp, saved_view, active_index, saved_selection };
    char record[sizeof("ui_resume_save boot_ms= view= active_index= selection="
                       " result=ready\n") + 4U * 20U];
    char *output = record;
    const char *text;
    u32 field;
    for (field = 0; field < 4U; field++) {
        char digits[20];
        u32 count = 0;
        u64 value = values[field];
        text = labels[field];
        while (*text) *output++ = *text++;
        do {
            digits[count++] = (char)('0' + value % 10U);
            value /= 10U;
        } while (value);
        while (count) *output++ = digits[--count];
    }
    text = " result=ready\n";
    while (*text) *output++ = *text++;
    BIRD_PROFILE_DIAGNOSTIC((u64)(output - record));
    (void)sys_write(1, record, (u64)(output - record));
}

static int save_ui_resume(void) {
    struct ui_resume_state state;
    long fd;
    capture_ui_resume_state(&state);

    /* Keep the last committed navigation batch readable until the replacement
     * is complete. A crash between the framebuffer barrier and this rename
     * can therefore lose only the current batch, never truncate the prior one. */
    fd = fixed_create(UI_RESUME_TEMP, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd < 0) return -1;
    if (write_exact((int)fd, (const char *)&state, sizeof(state)) < 0) {
        sys_close((int)fd);
        fixed_unlink(UI_RESUME_TEMP);
        return -1;
    }
    sys_close((int)fd);
    if (fixed_rename(UI_RESUME_TEMP, UI_RESUME_PATH) < 0) {
        fixed_unlink(UI_RESUME_TEMP);
        return -1;
    }
    BIRD_PROFILE_RESUME_COMMITTED();
    log_ui_resume_saved(boot_ms(), view, state.active_index, selection);
    return 0;
}

static void preserve_early_handoff_state(void) {
#ifdef PERSIST_UI_STATE
    (void)save_ui_resume();
#endif
}

static int write_handoff_action(int action) {
#ifdef HANDOFF_ACTION_PATH
    char value[3];
    long fd;
    if (action < ACTION_LAUNCH || action > ACTION_BATTERY_SETTINGS) return 0;
    value[0] = (char)('0' + action / 10);
    value[1] = (char)('0' + action % 10);
    value[2] = '\n';
    fd = fixed_create(HANDOFF_ACTION_TEMP,
                      O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd < 0) return -1;
    if (write_exact((int)fd, value, sizeof(value)) < 0) {
        sys_close((int)fd);
        fixed_unlink(HANDOFF_ACTION_TEMP);
        return -1;
    }
    sys_close((int)fd);
    if (fixed_rename(HANDOFF_ACTION_TEMP, HANDOFF_ACTION_PATH) < 0) {
        fixed_unlink(HANDOFF_ACTION_TEMP);
        return -1;
    }
    return 0;
#else
    (void)action;
    return 0;
#endif
}

static u32 media_category_count(void);

static int load_ui_resume(void) {
    struct ui_resume_state state;
    long fd = fixed_open(UI_RESUME_PATH, O_RDONLY);
    long count;
    if (fd < 0) return 0;
    count = sys_read((int)fd, &state, sizeof(state));
    sys_close((int)fd);

    if (count != (long)sizeof(state) || state.magic != UI_RESUME_MAGIC)
        goto invalid;
    /* Indexes into a different card catalogue are meaningless. */
    if (state.catalog_tag != (u32)catalog.id_a &&
        state.view != VIEW_MAIN && state.view != VIEW_PLAY &&
        state.view != VIEW_TOOLS && state.view != VIEW_QUIT)
        goto invalid;
    if (state.view == VIEW_MAIN) {
        if (state.selection >= 6U) goto invalid;
    } else if (state.view == VIEW_PLAY) {
        if (state.selection >= 2U) goto invalid;
    } else if (state.view == VIEW_TOOLS) {
        if (state.selection >= SLOT_SETTINGS_ROWS) goto invalid;
    } else if (state.view == VIEW_QUIT) {
        if (state.selection >= 3U) goto invalid;
    } else if (state.view == VIEW_SYSTEMS) {
        if (state.selection >= catalog.system_count) goto invalid;
    } else if (state.view == VIEW_GAMES) {
        if (state.active_index >= catalog.system_count ||
            state.selection >= catalog_system_entry_count(state.active_index))
            goto invalid;
    } else if (state.view == VIEW_FAVORITES) {
        /* Storage and Favorites initialization are post-marker work. Until
         * then a cold resume renders the explicit loading state; a verified
         * retained frame restores the exact Favorites snapshot separately. */
    } else if (state.view == VIEW_MEDIA_ENTRIES) {
        if (state.active_index >= catalog.media_category_count ||
            state.selection >=
                catalog_media_category_entry_count(state.active_index))
            goto invalid;
    } else if (state.view == VIEW_MEDIA_CATEGORIES) {
        if (state.active_index < CATALOG_MEDIA_SECTION_LISTEN ||
            state.active_index > CATALOG_MEDIA_SECTION_WATCH)
            goto invalid;
        media_section = state.active_index;
        if (state.selection >= media_category_count()) goto invalid;
    } else {
        goto invalid;
    }

    view = state.view;
    if (view == VIEW_GAMES)
        active_system = state.active_index;
    else if (view == VIEW_MEDIA_ENTRIES) {
        active_media_category = state.active_index;
        media_section = catalog_media_category_section(active_media_category);
    } else if (view == VIEW_MEDIA_CATEGORIES)
        media_section = state.active_index;
    selection = state.selection;
    selected_status = "RETURNED TO PREVIOUS SCREEN";
    return 1;
invalid:
    /* The deferred checkpoint atomically replaces malformed state after the
     * menu is interactive. Do not add a startup unlink/write crash window. */
    return 0;
}

static void log_ui_resume_loaded(void) {
    struct ui_resume_state state;
    capture_ui_resume_state(&state);
    log_text("ui_resume_load boot_ms=");
    log_number(boot_ms());
    log_text(" view=");
    log_number(view);
    log_text(" active_index=");
    log_number(state.active_index);
    log_text(" selection=");
    log_number(selection);
    log_text(" result=ready\n");
}

static void fingerprint_framebuffer(struct frame_fingerprint *fingerprint) {
    /* mmap supplies page alignment; the exact 2,880-byte stride and even
     * width keep every two-pixel volatile load 8-byte aligned. */
    volatile u64 *pixel_pairs = (volatile u64 *)fb;
    u64 visible_a = 1469598103934665603UL;
    u64 visible_b = 0x9e3779b97f4a7c15UL;
    u64 unused_x_hash = 0x6a09e667f3bcc909UL;
    u32 unused_x_nonzero = 0U;
    u32 pair_index = 0U;
    u32 region_index;
    BIRD_PROFILE_FRAME_HASH(RG34XX_FB_BYTES,
                            RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT * 3UL, 1U);
    for (region_index = 0; region_index < FRAME_REGION_COUNT;
         region_index++) {
        u64 region_a;
        u64 region_b;
        u32 pairs_remaining;
        if (region_index == FRAME_REGION_HEADER) {
            region_a = 0x243f6a8885a308d3UL;
            region_b = 0x082efa98ec4e6c89UL;
            pairs_remaining = 95U * (RG34XX_FB_WIDTH / 2U);
        } else if (region_index == FRAME_REGION_CONTENT) {
            region_a = 0x13198a2e03707344UL;
            region_b = 0x452821e638d01377UL;
            pairs_remaining = (RG34XX_FB_HEIGHT - 95U - 66U) *
                              (RG34XX_FB_WIDTH / 2U);
        } else {
            region_a = 0xa4093822299f31d0UL;
            region_b = 0xbe5466cf34e90c6cUL;
            pairs_remaining = 66U * (RG34XX_FB_WIDTH / 2U);
        }
        while (pairs_remaining--) {
            u64 physical = *pixel_pairs++;
            u64 visible = physical & 0x00ffffff00ffffffUL;
            u64 unused_x = ((physical >> 24) & 0xffU) |
                           ((physical >> 48) & 0xff00U);
            region_a ^= visible;
            region_a *= 1099511628211UL;
            region_b += visible;
            region_b += region_b << 10;
            region_b ^= region_b >> 6;
            if (unused_x) {
                unused_x_hash ^= unused_x | ((u64)pair_index << 16);
                unused_x_hash = (unused_x_hash << 9) |
                                (unused_x_hash >> (64U - 9U));
                unused_x_nonzero += (unused_x & 0xffU) != 0U;
                unused_x_nonzero += (unused_x & 0xff00U) != 0U;
            }
            pair_index++;
        }
        region_b += region_b << 3;
        region_b ^= region_b >> 11;
        region_b += region_b << 15;
        fingerprint->region[region_index] =
            region_a ^ region_b;
        visible_a ^= region_a;
        visible_a *= 1099511628211UL;
        visible_a ^= region_b;
        visible_a *= 1099511628211UL;
        visible_b += region_a;
        visible_b += visible_b << 10;
        visible_b ^= visible_b >> 6;
        visible_b += region_b;
        visible_b += visible_b << 10;
        visible_b ^= visible_b >> 6;
    }
    visible_b += visible_b << 3;
    visible_b ^= visible_b >> 11;
    visible_b += visible_b << 15;
    fingerprint->visible_a = visible_a;
    fingerprint->visible_b = visible_b;
    fingerprint->unused_x_hash = unused_x_hash;
    fingerprint->unused_x_nonzero = unused_x_nonzero;
}

#ifdef BIRD_REUSE_UBOOT_FRAME
static int inherited_boot_frame_matches(void) {
    struct frame_fingerprint fingerprint;
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888 ||
        fb_fix.smem_len != RG34XX_FB_BYTES)
        return 0;
    fingerprint_framebuffer(&fingerprint);
    return fingerprint.visible_a == (u64)BIRD_BOOT_FRAME_VISIBLE_HASH_A &&
           fingerprint.visible_b == (u64)BIRD_BOOT_FRAME_VISIBLE_HASH_B;
}
#endif

static void hash_frame_resume_bytes(const u8 *bytes, u64 length,
                                    u64 *hash_a, u64 *hash_b) {
    u64 offset;
    u64 a = *hash_a;
    u64 b = *hash_b;
    for (offset = 0; offset < length; offset++) {
        u64 byte = bytes[offset];
        a ^= byte;
        a *= 1099511628211UL;
        b += byte;
        b += b << 10;
        b ^= b >> 6;
    }
    b += b << 3;
    b ^= b >> 11;
    b += b << 15;
    *hash_a = a;
    *hash_b = b;
}

static u32 frame_resume_favorites_bytes(const struct frame_resume_state *state) {
    return state->favorites_bytes <= CATALOG_FAVORITES_BYTES
               ? state->favorites_bytes
               : CATALOG_FAVORITES_BYTES;
}

static u32 catalog_favorites_bytes(void) {
    return (catalog.entry_count + 7U) / 8U;
}

/* Hash only the used favorites prefix: the bitmap is sized for the largest
 * possible card catalogue, but a return should not pay for unused bytes. */
static void bind_frame_resume_state(const struct frame_resume_state *state,
                                    u64 *hash_a, u64 *hash_b) {
    const u8 *bytes = (const u8 *)&state->ui;
    u64 length = (u64)(state->favorites - bytes) +
                 frame_resume_favorites_bytes(state);
    hash_frame_resume_bytes(bytes, length, hash_a, hash_b);
}

static void frame_resume_descriptor_hash(
    const struct frame_resume_state *state, u64 *hash_a, u64 *hash_b) {
    const u8 *bytes = (const u8 *)state;
    const u8 *tail = (const u8 *)&state->hash_a;
    u64 length = (u64)(state->favorites - bytes) +
                 frame_resume_favorites_bytes(state);
    *hash_a = 1469598103934665603UL;
    *hash_b = 0x9e3779b97f4a7c15UL;
    hash_frame_resume_bytes(bytes, length, hash_a, hash_b);
    hash_frame_resume_bytes(
        tail, (u64)((const u8 *)&state->descriptor_hash_a - tail),
        hash_a, hash_b);
}

static void seal_frame_resume_descriptor(struct frame_resume_state *state) {
    frame_resume_descriptor_hash(state, &state->descriptor_hash_a,
                                 &state->descriptor_hash_b);
}

static int frame_resume_descriptor_is_sealed(
    const struct frame_resume_state *state) {
    u64 hash_a;
    u64 hash_b;
    frame_resume_descriptor_hash(state, &hash_a, &hash_b);
    return state->descriptor_hash_a == hash_a &&
           state->descriptor_hash_b == hash_b;
}

static int capture_frame_resume_state(struct frame_resume_state *state) {
    struct frame_fingerprint fingerprint;
    u64 offset;
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888 ||
        fb_fix.smem_len != RG34XX_FB_BYTES ||
        pending_launch.kind != PENDING_LAUNCH_NONE ||
        pending_replacement != PENDING_REPLACEMENT_NONE ||
        (pending_render_invalid &
         (RENDER_INVALID_CONTENT | RENDER_INVALID_PENDING_STATUS |
          RENDER_INVALID_HELP)))
        return -1;
    for (offset = 0; offset < (u64)(state->favorites - (u8 *)state); offset++)
        ((u8 *)state)[offset] = 0U;
    for (offset = (u64)((u8 *)&state->hash_a - (u8 *)state);
         offset < sizeof(*state); offset++)
        ((u8 *)state)[offset] = 0U;
    state->magic = FRAME_RESUME_MAGIC;
    state->version = FRAME_RESUME_VERSION;
    capture_ui_resume_state(&state->ui);
    state->framebuffer_path = framebuffer_path;
    state->framebuffer_bytes = RG34XX_FB_BYTES;
    /* Bind the values that actually produced the retained pixels. Startup
     * power reads may update the live values before their deferred render. */
    state->charging_state = displayed_charging_state;
    state->battery_percent = displayed_battery_percent;
    state->favorites_loaded = favorites_loaded ? 1U : 0U;
    state->favorites_unresolved = favorites_loaded && favorites_unresolved;
    state->favorite_count = favorite_count;
    state->catalog_id_a = catalog.id_a;
    state->catalog_id_b = catalog.id_b;
    state->favorites_bytes = catalog_favorites_bytes();
    for (offset = 0; offset < state->favorites_bytes; offset++)
        state->favorites[offset] = favorites[offset];
    fingerprint_framebuffer(&fingerprint);
    state->hash_a = fingerprint.visible_a;
    state->hash_b = fingerprint.visible_b;
    for (offset = 0; offset < FRAME_REGION_COUNT; offset++)
        state->region_hash[offset] = fingerprint.region[offset];
    state->unused_x_hash = fingerprint.unused_x_hash;
    state->unused_x_nonzero = fingerprint.unused_x_nonzero;
    bind_frame_resume_state(state, &state->hash_a, &state->hash_b);
    seal_frame_resume_descriptor(state);
    return 0;
}

static int frame_resume_favorites_are_consistent(
    const struct frame_resume_state *state) {
    u32 catalog_index;
    u32 count = 0U;
    if (state->catalog_id_a != catalog.id_a ||
        state->catalog_id_b != catalog.id_b ||
        state->favorites_bytes != catalog_favorites_bytes())
        return 0;
    for (catalog_index = 0U;
         catalog_index < state->favorites_bytes * 8U;
         catalog_index++) {
        if (!bitmap_is_favorite(state->favorites, catalog_index)) continue;
        if (catalog_index >= catalog.entry_count) return 0;
        count++;
    }
    if (count != state->favorite_count) return 0;
    if (!state->favorites_loaded && count) return 0;
    return 1;
}

static int frame_resume_state_is_candidate(
    const struct frame_resume_state *state) {
    struct ui_resume_state current;
    if (state->magic != FRAME_RESUME_MAGIC ||
        state->version != FRAME_RESUME_VERSION ||
        state->charging_state < -1 || state->charging_state > 1 ||
        state->battery_percent < -1 || state->battery_percent > 100 ||
        state->favorites_loaded > 1U || state->favorites_unresolved > 1U ||
        state->favorite_count > catalog.entry_count ||
        !frame_resume_favorites_are_consistent(state) ||
        !frame_resume_descriptor_is_sealed(state))
        return 0;
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888 ||
        state->framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888 ||
        fb_fix.smem_len != RG34XX_FB_BYTES ||
        state->framebuffer_bytes != RG34XX_FB_BYTES)
        return 0;
    capture_ui_resume_state(&current);
    if (state->ui.magic != current.magic ||
        state->ui.view != current.view ||
        state->ui.selection != current.selection)
        return 0;
    if ((current.view == VIEW_GAMES ||
         current.view == VIEW_MEDIA_ENTRIES ||
         current.view == VIEW_MEDIA_CATEGORIES) &&
        state->ui.active_index != current.active_index)
        return 0;
    return 1;
}

static int frame_resume_state_matches(const struct frame_resume_state *state) {
    struct frame_fingerprint fingerprint;
    u64 hash_a;
    u64 hash_b;
    u32 region;
    if (!frame_resume_state_is_candidate(state)) return 0;
    fingerprint_framebuffer(&fingerprint);
    hash_a = fingerprint.visible_a;
    hash_b = fingerprint.visible_b;
    bind_frame_resume_state(state, &hash_a, &hash_b);
    frame_recovery_fingerprint_attempted = 1;
    frame_recovery_region_mismatch_mask = 0U;
    for (region = 0; region < FRAME_REGION_COUNT; region++) {
        if (state->region_hash[region] != fingerprint.region[region])
            frame_recovery_region_mismatch_mask |= 1U << region;
    }
    frame_recovery_unused_x_changed =
        state->unused_x_hash != fingerprint.unused_x_hash ||
        state->unused_x_nonzero != fingerprint.unused_x_nonzero;
    frame_recovery_expected_hash_a = state->hash_a;
    frame_recovery_expected_hash_b = state->hash_b;
    frame_recovery_actual_hash_a = hash_a;
    frame_recovery_actual_hash_b = hash_b;
    return state->hash_a == hash_a && state->hash_b == hash_b;
}

static u32 read_frame_resume_candidate(struct frame_resume_state *state) {
    long fd;
    long count;
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888)
        return FRAME_RECOVERY_UNSUPPORTED;
    fd = fixed_open(FRAME_RESUME_PATH, O_RDONLY);
    if (fd < 0) return FRAME_RECOVERY_NONE;
    count = sys_read((int)fd, state, sizeof(*state));
    sys_close((int)fd);
    if (count != (long)sizeof(*state) ||
        state->magic != FRAME_RESUME_MAGIC ||
        state->version != FRAME_RESUME_VERSION ||
        !frame_resume_descriptor_is_sealed(state))
        return FRAME_RECOVERY_INVALID;
    if (!frame_resume_state_is_candidate(state))
        return FRAME_RECOVERY_MISMATCH;
    return FRAME_RECOVERY_CANDIDATE;
}

static void restore_frame_resume_snapshot(
    const struct frame_resume_state *state) {
    u64 offset;
    charging_state = state->charging_state;
    battery_percent = state->battery_percent;
    displayed_charging_state = state->charging_state;
    displayed_battery_percent = state->battery_percent;
    favorites_loaded = (int)state->favorites_loaded;
    favorites_unresolved = (int)state->favorites_unresolved;
    for (offset = 0; offset < sizeof(favorites); offset++)
        favorites[offset] = offset < frame_resume_favorites_bytes(state)
                                ? state->favorites[offset]
                                : 0U;
    favorite_count = rebuild_favorite_index(favorites);
    frame_recovery_snapshot_restored = 1;
}

static u32 restore_frame_resume_candidate(
    const struct frame_resume_state *state) {
    /* The prior launcher frame can become visible as Sway releases scanout.
     * Never add the full-frame verification delay before direct input has
     * reopened; a missing input path falls back instead of claiming reuse. */
    if (input_fd < 0 || !frame_resume_state_is_candidate(state))
        return FRAME_RECOVERY_MISMATCH;
    restore_frame_resume_snapshot(state);
    if (!frame_resume_state_matches(state)) return FRAME_RECOVERY_MISMATCH;
    return FRAME_RECOVERY_MATCHED;
}

static u32 __attribute__((unused)) inspect_frame_resume(void) {
    struct frame_resume_state state;
    u32 result = read_frame_resume_candidate(&state);
    if (result == FRAME_RECOVERY_CANDIDATE)
        result = restore_frame_resume_candidate(&state);
    return result;
}

static int publish_frame_resume(void) {
    struct frame_resume_state state;
    long fd;
    if (capture_frame_resume_state(&state) < 0) return -1;
    fd = fixed_create(FRAME_RESUME_TEMP,
                      O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd < 0) return -1;
    if (write_exact((int)fd, (const char *)&state, sizeof(state)) < 0) {
        sys_close((int)fd);
        fixed_unlink(FRAME_RESUME_TEMP);
        return -1;
    }
    sys_close((int)fd);
    if (fixed_rename(FRAME_RESUME_TEMP, FRAME_RESUME_PATH) < 0) {
        fixed_unlink(FRAME_RESUME_TEMP);
        return -1;
    }
    return 0;
}

static int action_preserves_frame(int action) {
    return action == ACTION_LAUNCH || action == ACTION_PORTMASTER ||
           action == ACTION_RELOAD || action == ACTION_INPUT_TESTER ||
           action == ACTION_BATTERY_SETTINGS;
}

static void clear_frame_resume(void) {
    fixed_unlink(FRAME_RESUME_TEMP);
    fixed_unlink(FRAME_RESUME_PATH);
}

/* The bitmap cannot represent a removed card or an unindexed title.
 * Only reread when a valid path was absent. Keep the original authoritative
 * until all missing paths and current selections have reached the temp file. */
static int preserve_unresolved_favorites(int target) {
    char chunk[512], line[CATALOG_PATH_MAX_BYTES + 1U];
    u32 length = 0;
    int overflow = 0;
    long source = fixed_open(FAVORITES_PATH, O_RDONLY);
    if (source < 0) return -1;
    for (;;) {
        long i, n = sys_read((int)source, chunk, sizeof(chunk));
        if (n == -EINTR) continue;
        if (n < 0) goto fail;
        for (i = 0; i < (n ? n : 1); i++) {
            char c = n ? chunk[i] : '\n';
            if (c != '\n') {
                if (length < sizeof(line)) line[length++] = c;
                else overflow = 1;
                continue;
            }
            if (length && line[length - 1U] == '\r') length--;
            if (!overflow && length <= CATALOG_PATH_MAX_BYTES &&
                favorite_line_well_formed(line, length) &&
                catalog_find_entry_by_path(line, length) == catalog.entry_count) {
                line[length] = '\n';
                if (write_exact(target, line, length + 1U) < 0) goto fail;
            }
            length = 0;
            overflow = 0;
        }
        if (!n) break;
    }
    sys_close((int)source);
    return 0;
fail:
    sys_close((int)source);
    return -1;
}

/* Only touch this page during an edit. Leave room for the newline of
 * even the longest supported path. No permanent staging allocation. */
static __attribute__((noinline)) int write_visible_favorites(int fd) {
    char page[CATALOG_PATH_MAX_BYTES + 1U];
    u32 ordinal, used = 0;
    for (ordinal = 0; ordinal < favorite_count; ordinal++) {
        const char *path = catalog_entry_path(favorite_catalog_index(ordinal));
        u32 i, length;
        BIRD_PROFILE_DEEP_CATALOG_ITERATION();
        length = catalog_path_supported(path);
        if (!length) return -1;
        if (used + length >= sizeof(page)) {
            if (write_exact(fd, page, used) < 0) return -1;
            used = 0;
        }
        for (i = 0; i < length; i++) page[used++] = path[i];
        page[used++] = '\n';
    }
    return write_exact(fd, page, used);
}

/* Negative means unchanged. A positive result means visible but the
 * directory sync failed. Never undo a rename only in memory. */
static int save_favorites(void) {
    long fd, dir = config_dir_fd;
    int failed;
    if (!favorites_loaded) {
        log_text("favorites_save result=blocked reason=load-incomplete\n");
        return -1;
    }
    fd = fixed_create(FAVORITES_TEMP,
                      O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd < 0) return -1;
    failed = write_visible_favorites((int)fd) < 0 ||
             (favorites_unresolved && preserve_unresolved_favorites((int)fd) < 0) ||
             sys_fsync((int)fd) < 0;
    if (sys_close((int)fd) < 0 || failed ||
        fixed_rename(FAVORITES_TEMP, FAVORITES_PATH) < 0) {
        fixed_unlink(FAVORITES_TEMP);
        return -1;
    }
    if (dir < 0) dir = fixed_open("/storage/bird-data/Bird/state", O_RDONLY);
    if (dir < 0) return 1;
    failed = sys_fsync((int)dir) < 0;
    if (config_dir_fd < 0) sys_close((int)dir);
    return failed;
}

static void save_recent(u32 catalog_index) {
    const char *path = catalog_entry_path(catalog_index);
    long fd;
    int result = -1;
    if (!catalog_path_supported(path)) {
        log_text("recent_save boot_ms=");
        log_number(boot_ms());
        log_text(" result=unsupported-path\n");
        return;
    }
    fd = fixed_create(RECENT_TEMP, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd >= 0) {
        if (write_exact((int)fd, path, string_length(path)) == 0 &&
            write_exact((int)fd, "\n", 1) == 0)
            result = 0;
        sys_close((int)fd);
    }
    if (!result && fixed_rename(RECENT_TEMP, RECENT_PATH) == 0) {
        log_text("recent_save boot_ms=");
        log_number(boot_ms());
        log_text(" result=ready path=");
        log_text(path);
        log_text("\n");
        return;
    }
    fixed_unlink(RECENT_TEMP);
    log_text("recent_save boot_ms=");
    log_number(boot_ms());
    log_text(" result=failed\n");
}

static int framebuffer_field_is(struct fb_bitfield field, u32 offset,
                                u32 length) {
    return field.offset == offset && field.length == length &&
           field.msb_right == 0U;
}

static void configure_framebuffer_path(void) {
    framebuffer_path = FRAMEBUFFER_PATH_DIAGNOSTIC;
    framebuffer_mismatch_mask = 0U;
    if (fb_var.xres != RG34XX_FB_WIDTH)
        framebuffer_mismatch_mask |= FB_MISMATCH_XRES;
    if (fb_var.yres != RG34XX_FB_HEIGHT)
        framebuffer_mismatch_mask |= FB_MISMATCH_YRES;
    if (fb_var.xres_virtual != RG34XX_FB_WIDTH)
        framebuffer_mismatch_mask |= FB_MISMATCH_XRES_VIRTUAL;
    if (fb_var.yres_virtual != RG34XX_FB_HEIGHT)
        framebuffer_mismatch_mask |= FB_MISMATCH_YRES_VIRTUAL;
    if (fb_var.xoffset != 0U)
        framebuffer_mismatch_mask |= FB_MISMATCH_XOFFSET;
    if (fb_var.yoffset != 0U)
        framebuffer_mismatch_mask |= FB_MISMATCH_YOFFSET;
    if (fb_var.bits_per_pixel != 32U)
        framebuffer_mismatch_mask |= FB_MISMATCH_BPP;
    if (fb_var.grayscale != 0U)
        framebuffer_mismatch_mask |= FB_MISMATCH_GRAYSCALE;
    if (fb_var.nonstd != 0U)
        framebuffer_mismatch_mask |= FB_MISMATCH_NONSTD;
    if (!framebuffer_field_is(fb_var.red, 16U, 8U))
        framebuffer_mismatch_mask |= FB_MISMATCH_RED;
    if (!framebuffer_field_is(fb_var.green, 8U, 8U))
        framebuffer_mismatch_mask |= FB_MISMATCH_GREEN;
    if (!framebuffer_field_is(fb_var.blue, 0U, 8U))
        framebuffer_mismatch_mask |= FB_MISMATCH_BLUE;
    if (!framebuffer_field_is(fb_var.transp, 0U, 0U))
        framebuffer_mismatch_mask |= FB_MISMATCH_TRANSP;
    if (fb_fix.type != FB_TYPE_PACKED_PIXELS)
        framebuffer_mismatch_mask |= FB_MISMATCH_TYPE;
    if (fb_fix.visual != FB_VISUAL_TRUECOLOR)
        framebuffer_mismatch_mask |= FB_MISMATCH_VISUAL;
    if (fb_fix.xpanstep != 1U)
        framebuffer_mismatch_mask |= FB_MISMATCH_XPANSTEP;
    if (fb_fix.ypanstep != 1U)
        framebuffer_mismatch_mask |= FB_MISMATCH_YPANSTEP;
    if (fb_fix.ywrapstep != 0U)
        framebuffer_mismatch_mask |= FB_MISMATCH_YWRAPSTEP;
    if (fb_fix.line_length != RG34XX_FB_STRIDE)
        framebuffer_mismatch_mask |= FB_MISMATCH_STRIDE;
    if (fb_fix.smem_len != RG34XX_FB_BYTES)
        framebuffer_mismatch_mask |= FB_MISMATCH_SMEM_LEN;
    if (framebuffer_mismatch_mask) return;
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
}

static u32 scale_component(u8 value, struct fb_bitfield field) {
    if (!field.length) return 0;
    u64 maximum = field.length >= 32 ? 0xffffffffUL : ((1UL << field.length) - 1UL);
    return (u32)((((u64)value * maximum + 127UL) / 255UL) << field.offset);
}

static u32 color(u8 red, u8 green, u8 blue) {
    if (framebuffer_path == FRAMEBUFFER_PATH_RG34XX_XRGB8888)
        return ((u32)red << 16) | ((u32)green << 8) |
               (u32)blue;
    return scale_component(red, fb_var.red) | scale_component(green, fb_var.green) |
           scale_component(blue, fb_var.blue) | scale_component(255, fb_var.transp);
}

static void store_pixel(int x, int framebuffer_y, u32 value) {
    u32 bytes = (fb_var.bits_per_pixel + 7U) / 8U;
    u64 offset = (u64)framebuffer_y * fb_fix.line_length + (u64)(x + (int)fb_var.xoffset) * bytes;
    if (offset + bytes > fb_fix.smem_len) return;
    BIRD_PROFILE_DEEP_FALLBACK_PIXEL_STORE(bytes);
    if (bytes == 2) {
        fb[offset] = (u8)value;
        fb[offset + 1] = (u8)(value >> 8);
    } else if (bytes == 3) {
        fb[offset] = (u8)value;
        fb[offset + 1] = (u8)(value >> 8);
        fb[offset + 2] = (u8)(value >> 16);
    } else if (bytes == 4) {
        fb[offset] = (u8)value;
        fb[offset + 1] = (u8)(value >> 8);
        fb[offset + 2] = (u8)(value >> 16);
        fb[offset + 3] = (u8)(value >> 24);
    }
}

static void pixel(int x, int y, u32 value) {
    BIRD_PROFILE_DEEP_FALLBACK_PIXEL_CHECK();
    if (x < 0 || y < 0 || (u32)x >= fb_var.xres || (u32)y >= fb_var.yres) return;

    /* Preserve the recovery path's historical all-pages write when a
     * noncanonical framebuffer exposes multiple pages or a selected offset. */
    store_pixel(x, y, value);
    if (fb_var.yres_virtual >= fb_var.yres * 2U)
        store_pixel(x, y + (int)fb_var.yres, value);
    else if (fb_var.yoffset)
        store_pixel(x, y + (int)fb_var.yoffset, value);
}

/* Four XRGB pixels let Clang issue a single STP of two 64-bit words.
 * Both mappings and the fill prologue guarantee 8 bytes, not 16. Keep
 * writes volatile and count both words in the deep traffic profile. */
typedef __uint128_t xrgb_quad __attribute__((aligned(8), may_alias));

static void rg34xx_fill_span(volatile u32 *target, u32 pixels, u32 value) {
    u64 pair = (u64)value | ((u64)value << 32);
    xrgb_quad quad = ((xrgb_quad)pair << 64) | pair;
    volatile u64 *wide;

    if (((u64)target & 7UL) && pixels) {
        *target++ = value;
        pixels--;
        BIRD_PROFILE_DEEP_FAST_U32_STORES(1U);
    }

    wide = (volatile u64 *)target;
    while (pixels >= 8U) {
        volatile xrgb_quad *to = (volatile xrgb_quad *)wide;
        to[0] = quad;
        to[1] = quad;
        wide += 4;
        pixels -= 8U;
        BIRD_PROFILE_DEEP_FAST_U64_STORES(4U);
    }
    while (pixels >= 2U) {
        *wide++ = pair;
        pixels -= 2U;
        BIRD_PROFILE_DEEP_FAST_U64_STORES(1U);
    }
    if (pixels) {
        *(volatile u32 *)wide = value;
        BIRD_PROFILE_DEEP_FAST_U32_STORES(1U);
    }
}

static void rg34xx_rectangle(int x, int y, int width, int height, u32 value) {
    int first_x = x < 0 ? 0 : x;
    int first_y = y < 0 ? 0 : y;
    int last_x = x + width > (int)RG34XX_FB_WIDTH
                     ? (int)RG34XX_FB_WIDTH : x + width;
    int last_y = y + height > (int)RG34XX_FB_HEIGHT
                     ? (int)RG34XX_FB_HEIGHT : y + height;
    volatile u8 *row;
    u32 pixels;

    if (width <= 0 || height <= 0 || first_x >= last_x || first_y >= last_y)
        return;
    pixels = (u32)(last_x - first_x);
    row = fb + (u64)(u32)first_y * RG34XX_FB_STRIDE +
          (u64)(u32)first_x * RG34XX_FB_BYTES_PER_PIXEL;
    BIRD_PROFILE_DEEP_FAST_RECTANGLE((u64)(u32)(last_y - first_y));
    while (first_y++ < last_y) {
        rg34xx_fill_span((volatile u32 *)row, pixels, value);
        row += RG34XX_FB_STRIDE;
    }
}

static void rectangle(int x, int y, int width, int height, u32 value) {
    int yy;
    int xx;
    BIRD_PROFILE_RECTANGLE(x, y, width, height);
    BIRD_PROFILE_DEEP_RECTANGLE();
    if (framebuffer_path == FRAMEBUFFER_PATH_RG34XX_XRGB8888) {
        rg34xx_rectangle(x, y, width, height, value);
        return;
    }
    BIRD_PROFILE_DEEP_FALLBACK_RECTANGLE();
    for (yy = y; yy < y + height; yy++)
        for (xx = x; xx < x + width; xx++) pixel(xx, yy, value);
}

static const struct glyph *find_glyph(char c) {
    u32 index = (u32)(u8)c - ' ';
    BIRD_PROFILE_DEEP_GLYPH_LOOKUP();
    return &font[index < sizeof(font) / sizeof(font[0]) ? index : 0U];
}

/* A nonempty five-bit row starts at bit 31. Skip blank columns, then
 * count and clear one run of ink. The low 27 zeros always end the run. */
static inline int take_glyph_run(u32 *bits, int *column) {
    *column = __builtin_clz(*bits);
    int length = __builtin_clz(~(*bits << *column));
    *bits &= 0xffffffffU >> (*column + length);
    return length;
}

/* Share the run loop across the menu, help labels and battery text. */
static __attribute__((noinline)) void draw_character_scaled(
    int x, int y, char c, int scale_x, int scale_y, u32 value) {
    const struct glyph *glyph = find_glyph(c);
    for (int row = 0; row < 7; row++) {
        u32 bits = (u32)glyph->row[row] << 27;
        while (bits) {
            int column;
            int length = take_glyph_run(&bits, &column);
            rectangle(x + column * scale_x, y + row * scale_y,
                      length * scale_x, scale_y, value);
        }
    }
}

static void draw_character(int x, int y, char c, int scale, u32 value) {
    draw_character_scaled(x, y, c, scale, scale, value);
}

static void draw_text(int x, int y, const char *text, int scale, u32 value) {
    while (*text) {
        draw_character(x, y, *text++, scale, value);
        x += 6 * scale;
    }
}

static void draw_text_limited(int x, int y, const char *text, int scale, u32 value, u32 limit) {
    while (*text && limit) {
        draw_character(x, y, *text++, scale, value);
        x += 6 * scale;
        limit--;
    }
}

static void draw_item_text_limited(int x, int y, const char *text,
                                   u32 value, u32 limit) {
    while (*text && limit) {
        draw_character_scaled(x, y, *text++, MENU_ITEM_SCALE_X,
                              MENU_ITEM_SCALE_Y, value);
        x += 6 * MENU_ITEM_SCALE_X;
        limit--;
    }
}

static void draw_item_text(int x, int y, const char *text, u32 value) {
    draw_item_text_limited(x, y, text, value, 0xffffffffU);
}

static void draw_item_text_window(int x, int y, const char *text,
                                  u32 length, u32 offset, u32 value) {
    u32 index;
    u32 cycle = length + MENU_SCROLL_GAP;
    for (index = 0U; index < MENU_LIST_TEXT_LIMIT; index++) {
        u32 source = offset + index;
        char character;
        if (!offset && source >= length) break;
        source %= cycle;
        character = source < length ? text[source] : ' ';
        draw_character_scaled(x, y, character, MENU_ITEM_SCALE_X,
                              MENU_ITEM_SCALE_Y, value);
        x += 6 * MENU_ITEM_SCALE_X;
    }
}

static void draw_battery_status(u32 charging, u32 idle, u32 panel) {
    char label[5];
    u32 length = 0;
    int value = battery_percent;
    u32 tone = charging_state == 1 ? charging : idle;
    u32 fill = 0U;
    int label_x;
    int icon_x;

    if (value < 0 || value > 100) {
        label[length++] = '-';
        label[length++] = '-';
    } else if (value == 100) {
        label[length++] = '1';
        label[length++] = '0';
        label[length++] = '0';
    } else if (value >= 10) {
        label[length++] = (char)('0' + value / 10);
        label[length++] = (char)('0' + value % 10);
    } else {
        label[length++] = (char)('0' + value);
    }
    label[length++] = '%';
    label[length] = 0;
    label_x = MENU_BATTERY_TEXT_RIGHT -
              (int)(length * 6U * MENU_LABEL_SCALE);
    icon_x = label_x - 15;
    rectangle(icon_x, MENU_BATTERY_ICON_Y, 10, 18, tone);
    rectangle(icon_x + 3, MENU_BATTERY_ICON_Y - 2, 4, 2, tone);
    rectangle(icon_x + 2, MENU_BATTERY_ICON_Y + 2, 6, 14, panel);
    if (value >= 0 && value <= 100) {
        fill = ((u32)value * 14U + 99U) / 100U;
        if (fill)
            rectangle(icon_x + 2,
                      MENU_BATTERY_ICON_Y + 16 - (int)fill,
                      6, (int)fill, tone);
    }
    draw_text(label_x,
              MENU_TOP_BAR_Y + 13, label, MENU_LABEL_SCALE, tone);
}

static u32 media_category_first(void) {
    if (media_section == CATALOG_MEDIA_SECTION_LISTEN)
        return catalog.listen_first;
    if (media_section == CATALOG_MEDIA_SECTION_READ)
        return catalog.read_first;
    return catalog.watch_first;
}

static u32 media_category_count(void) {
    if (media_section == CATALOG_MEDIA_SECTION_LISTEN)
        return catalog.listen_count;
    if (media_section == CATALOG_MEDIA_SECTION_READ)
        return catalog.read_count;
    return catalog.watch_count;
}

static const char *media_section_name(void) {
    if (media_section == CATALOG_MEDIA_SECTION_LISTEN) return "LISTEN";
    if (media_section == CATALOG_MEDIA_SECTION_READ) return "READ";
    return "WATCH";
}

static const char *empty_media_text(void) {
    if (media_section == CATALOG_MEDIA_SECTION_LISTEN) return "NOTHING TO LISTEN TO YET";
    if (media_section == CATALOG_MEDIA_SECTION_READ) return "NOTHING TO READ YET";
    return "NOTHING TO WATCH YET";
}

static u32 current_count(void) {
    if (view == VIEW_MAIN) return 6U;
    if (view == VIEW_PLAY) return 2U;
    if (view == VIEW_TOOLS) return SLOT_SETTINGS_ROWS;
    if (view == VIEW_QUIT) return 3U;
    if (view == VIEW_SYSTEMS) return catalog.system_count;
    if (view == VIEW_GAMES) return catalog_system_entry_count(active_system);
    if (view == VIEW_FAVORITES) return favorite_count;
    if (view == VIEW_MEDIA_CATEGORIES) return media_category_count();
    if (view == VIEW_MEDIA_ENTRIES)
        return catalog_media_category_entry_count(active_media_category);
    return 0U;
}

/* Phase 3B uses stable fixed pages. The row count is derived from the exact
 * content height so every page is nine complete row slots with no clipped
 * tenth row or unused partial-row strip. Movement within every page remains a
 * two-row dirty update. Selection alone therefore reconstructs the exact page
 * after resume without adding another persisted state field. */
static u32 viewport_first(u32 current_view, u32 current_selection) {
    u32 rows = (current_view == VIEW_SYSTEMS ||
                current_view == VIEW_MEDIA_CATEGORIES)
                   ? SYSTEM_ROWS : GAME_ROWS;
    if (current_view != VIEW_SYSTEMS && current_view != VIEW_GAMES &&
        current_view != VIEW_FAVORITES &&
        current_view != VIEW_MEDIA_CATEGORIES &&
        current_view != VIEW_MEDIA_ENTRIES)
        return 0U;
    return (current_selection / rows) * rows;
}

struct launcher_palette {
    u32 background;
    u32 panel;
    u32 menu_panel;
    u32 menu_shadow;
    u32 selected;
    u32 primary;
    u32 muted;
    u32 sidebar;
    u32 ink;
    u32 charging;
};

static void load_launcher_palette(struct launcher_palette *palette) {
    palette->background = BIRD_BACKGROUND_FILL;
    palette->panel = color(239, 226, 217);
    palette->sidebar = color(239, 226, 217);
    palette->menu_panel = color(36, 10, 18);
    palette->menu_shadow = color(15, 8, 12);
    palette->selected = color(239, 226, 217);
    palette->primary = color(239, 226, 217);
    palette->muted = color(205, 170, 169);
    palette->ink = color(36, 10, 18);
    palette->charging = color(88, 137, 104);
}

#ifdef BIRD_STATIC_BASE_PATH
static void open_static_base(void) {
    long mapped;
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888) return;
    static_base_fd = (int)sys_open(BIRD_STATIC_BASE_PATH, O_RDONLY);
    if (static_base_fd < 0) return;
    if (sys_lseek(static_base_fd, 0, SEEK_END) != (long)STATIC_BASE_BYTES) {
        sys_close(static_base_fd);
        static_base_fd = -1;
        return;
    }
    mapped = (long)sys_mmap_readonly(static_base_fd, STATIC_BASE_BYTES);
    if ((u64)mapped >= (u64)-4095L) {
        sys_close(static_base_fd);
        static_base_fd = -1;
        return;
    }
    static_base = (const u8 *)mapped;
}

static void close_static_base(void) {
    if (static_base) {
        sys_munmap((void *)static_base, STATIC_BASE_BYTES);
        static_base = 0;
    }
    if (static_base_fd >= 0) {
        sys_close(static_base_fd);
        static_base_fd = -1;
    }
}
#else
#define open_static_base() ((void)0)
#define close_static_base() ((void)0)
#endif

static int static_base_is_available(void) {
#ifdef BIRD_STATIC_BASE_PATH
    return static_base != 0;
#else
    return 0;
#endif
}

#ifdef BIRD_STATIC_BASE_PATH
/* Keep one copy loop for all nine generated regions. An 80-pixel block
 * divides both the 160-pixel side strips and the 720-pixel scanlines. */
static __attribute__((noinline)) void copy_static_base_region(
    u32 x, u32 y, u32 width, u32 height, u64 source_offset, u32 source_stride) {
    enum { BLOCK_PIXELS = 80, BLOCK_PAIRS = BLOCK_PIXELS / 2 };
    u32 row;
    BIRD_PROFILE_RECTANGLE(x, y, width, height);
    /* The native framebuffer and the packed asset are page-aligned mappings.
     * The generator pads each source row to a whole pair of pixels. Full
     * width bands therefore copy as one span, including across scanlines. */
    if (width * 4U == RG34XX_FB_STRIDE && source_stride == RG34XX_FB_STRIDE) {
        width *= height;
        height = 1U;
    }
    for (row = 0U; row < height; row++) {
        const u32 *source = (const u32 *)(static_base + source_offset +
                                         (u64)row * source_stride);
        volatile u32 *target = (volatile u32 *)(fb +
            (u64)(y + row) * RG34XX_FB_STRIDE + x * 4U);
        u32 pixels = width;
        if (!(x & 1U)) {
            while (pixels >= BLOCK_PIXELS) {
                const xrgb_quad *from = (const xrgb_quad *)source;
                volatile xrgb_quad *to = (volatile xrgb_quad *)target;
                for (u32 i = 0; i < BLOCK_PIXELS / 4U; i += 2U) {
                    xrgb_quad a = from[i], b = from[i + 1];
                    to[i] = a;
                    to[i + 1] = b;
                }
                target += BLOCK_PIXELS;
                source += BLOCK_PIXELS;
                pixels -= BLOCK_PIXELS;
                BIRD_PROFILE_DEEP_FAST_U64_STORES(BLOCK_PAIRS);
            }
        }
        /* Tails and odd-x spans cannot assume matching pair alignment. */
        while (pixels--) {
            *target++ = *source++;
            BIRD_PROFILE_DEEP_FAST_U32_STORES(1U);
        }
    }
}
#endif

static int copy_static_base(void) {
#ifdef BIRD_STATIC_BASE_PATH
    if (!static_base ||
        framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888)
        return 0;
    BIRD_THEME_COPY_STATIC_BASE(copy_static_base_region);
    return 1;
#else
    return 0;
#endif
}

static void capture_footer_background(void) {
    u32 row;
#ifdef BIRD_SOLID_BACKGROUND
    /* Restores repaint the solid color; no framebuffer read-back needed. */
    return;
#endif
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888 ||
        static_base_is_available() || footer_background_captured || !fb)
        return;
    for (row = 0U; row < MENU_FOOTER_H; row++) {
        const volatile u64 *source =
            (const volatile u64 *)(fb +
                (u64)(MENU_FOOTER_Y + row) * RG34XX_FB_STRIDE +
                MENU_FRAME_X * 4U);
        u64 *target = footer_background +
            row * (MENU_TOP_BAR_WIDTH / 2U);
        u32 pair;
        for (pair = 0U; pair < MENU_TOP_BAR_WIDTH / 2U; pair++)
            target[pair] = source[pair];
    }
    footer_background_captured = 1;
}

static void restore_footer_background(int y, int height) {
    u32 row;
    int source_y = y - MENU_FOOTER_Y;
    if (source_y < 0 || source_y + height > MENU_FOOTER_H) return;
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888) {
        rectangle(MENU_FRAME_X, y, MENU_TOP_BAR_WIDTH, height,
                  BIRD_BACKGROUND_FILL);
        return;
    }
    BIRD_PROFILE_RECTANGLE(MENU_FRAME_X, y, MENU_TOP_BAR_WIDTH, height);
    for (row = 0U; row < (u32)height; row++) {
        const u64 *source;
        volatile u64 *target = (volatile u64 *)(fb +
            (u64)(y + (int)row) * RG34XX_FB_STRIDE +
            MENU_FRAME_X * 4U);
        u32 pairs = MENU_TOP_BAR_WIDTH / 2U;
        if (static_base_is_available()) {
#ifdef BIRD_STATIC_BASE_PATH
            source = (const u64 *)(static_base + THEME_RESTORE_FOOTER_OFFSET +
                (u64)(y + (int)row - THEME_RESTORE_FOOTER_Y0) *
                    THEME_RESTORE_FOOTER_STRIDE +
                (MENU_FRAME_X - THEME_RESTORE_FOOTER_X0) * 4U);
#else
            source = 0;
#endif
        } else if (footer_background_captured)
            source = footer_background +
                (u32)(source_y + (int)row) * pairs;
        else {
            rectangle(MENU_FRAME_X, y + (int)row,
                      MENU_TOP_BAR_WIDTH, 1, BIRD_BACKGROUND_FILL);
            continue;
        }
        while (pairs >= 4U) {
            target[0] = source[0];
            target[1] = source[1];
            target[2] = source[2];
            target[3] = source[3];
            target += 4;
            source += 4;
            pairs -= 4U;
            BIRD_PROFILE_DEEP_FAST_U64_STORES(4U);
        }
        while (pairs--) {
            *target++ = *source++;
            BIRD_PROFILE_DEEP_FAST_U64_STORES(1U);
        }
    }
}

static void draw_content_background(const struct launcher_palette *palette) {
    rectangle(MENU_LEFT, MENU_CONTENT_Y, MENU_DIVIDER_WIDTH, MENU_CONTENT_H,
              color(55, 18, 29));
    rectangle(MENU_ROW_LEFT, MENU_CONTENT_Y, MENU_ROW_WIDTH, MENU_CONTENT_H,
              palette->menu_panel);
}

static void draw_static_chrome(const struct launcher_palette *palette) {
    rectangle(SIDEBAR_X + 3, SIDEBAR_Y + MENU_CONTENT_H,
              MENU_CONTENT_RIGHT - (SIDEBAR_X + 3), 3,
              palette->menu_shadow);
    rectangle(MENU_TOP_BAR_X, MENU_TOP_BAR_Y,
              MENU_TOP_BAR_WIDTH, MENU_TOP_BAR_H,
              palette->panel);
    rectangle(SIDEBAR_X, SIDEBAR_Y, SIDEBAR_WIDTH,
              MENU_CONTENT_H, palette->sidebar);
    draw_content_background(palette);
}

static void draw_static_base(const struct launcher_palette *palette) {
    if (copy_static_base()) {
        draw_static_chrome(palette);
        return;
    }
    /* The fallback writes every visible pixel exactly once. It reproduces the
     * final static chrome without first clearing the full frame and then
     * overpainting large panels, keeping Phase 5A inside one-page traffic. */
    rectangle(0, 0, 720, 36, palette->background);
    rectangle(0, 36, 160, 40, palette->background);
    rectangle(160, 36, 400, 40, palette->panel);
    rectangle(560, 36, 160, 40, palette->background);
    rectangle(0, 76, 720, 28, palette->background);
    rectangle(0, 104, 160, 288, palette->background);
    rectangle(160, 104, 32, 288, palette->sidebar);
    draw_content_background(palette);
    rectangle(560, 104, 160, 288, palette->background);
    rectangle(0, 392, 163, 3, palette->background);
    rectangle(163, 392, 397, 3, palette->menu_shadow);
    rectangle(560, 392, 160, 3, palette->background);
    rectangle(0, 395, 720, 85, palette->background);
}

static u32 current_catalog_index(void) {
    if (view == VIEW_GAMES) {
        if (selection < catalog_system_entry_count(active_system))
            return catalog_system_first(active_system) + selection;
    }
    if (view == VIEW_FAVORITES && selection < favorite_count)
        return favorite_catalog_index(selection);
    return catalog.entry_count;
}

static u32 breadcrumb_push_text(char *out, u32 length, u32 limit,
                               const char *text) {
    while (*text && length + 1U < limit) {
        out[length++] = *text++;
    }
    return length;
}

static u32 breadcrumb_push_separator(char *out, u32 length, u32 limit) {
    return breadcrumb_push_text(out, length, limit, " / ");
}

static void draw_character_rotated_ccw(int x, int y, char c, int scale,
                                      u32 value) {
    const struct glyph *glyph = find_glyph(c);
    for (int row = 0; row < 7; row++) {
        u32 bits = (u32)glyph->row[row] << 27;
        while (bits) {
            int column;
            int length = take_glyph_run(&bits, &column);
            rectangle(x + row * scale, y + (5 - column - length) * scale,
                      scale, length * scale, value);
        }
    }
}

static void draw_text_vertical(int x, int y, const char *text, int scale,
                               u32 value, u32 length) {
    u32 index;
    for (index = 0U; index < length; index++)
        draw_character_rotated_ccw(
            x, y + (int)(length - index - 1U) *
                       MENU_SIDEBAR_LETTER_ADVANCE,
            text[index], scale, value);
}

static const char *current_sidebar_label(void) {
    const char *label = "HOME";
    if (view == VIEW_PLAY)
        label = "PLAY";
    else if (view == VIEW_TOOLS)
        label = "TOOLS";
    else if (view == VIEW_QUIT)
        label = "QUIT";
    else if (view == VIEW_SYSTEMS)
        label = "SYSTEMS";
    else if (view == VIEW_GAMES)
        label = catalog_system_name(active_system);
    else if (view == VIEW_FAVORITES)
        label = "FAVORITES";
    else if (view == VIEW_MEDIA_CATEGORIES)
        label = media_section_name();
    else if (view == VIEW_MEDIA_ENTRIES)
        label = catalog_media_category_name(active_media_category);
    return label;
}

static void draw_sidebar_label(const struct launcher_palette *palette) {
    const char *label = current_sidebar_label();
    u32 length;
    int width;
    int height;
    int x;
    int y;

    length = (u32)string_length(label);
    if (length > (u32)((MENU_CONTENT_H - 5 * MENU_SIDEBAR_SCALE) /
                       MENU_SIDEBAR_LETTER_ADVANCE + 1))
        length = (u32)((MENU_CONTENT_H - 5 * MENU_SIDEBAR_SCALE) /
                       MENU_SIDEBAR_LETTER_ADVANCE + 1);
    width = 7 * MENU_SIDEBAR_SCALE;
    height = length ? (int)(length - 1U) *
                          MENU_SIDEBAR_LETTER_ADVANCE +
                      5 * MENU_SIDEBAR_SCALE : 0;
    x = SIDEBAR_X + (SIDEBAR_WIDTH - width) / 2;
    y = SIDEBAR_Y + (MENU_CONTENT_H - height) / 2;
    draw_text_vertical(x, y, label, MENU_SIDEBAR_SCALE,
                       palette->ink, length);
}

static u32 current_breadcrumb(char *path, u32 limit) {
    u32 length;

    length = 0U;
    if (view == VIEW_MAIN) {
        if (limit) path[0] = 0;
        return 0U;
    } else if (view == VIEW_PLAY) {
        length = breadcrumb_push_text(path, length, limit, "PLAY");
    } else if (view == VIEW_TOOLS) {
        length = breadcrumb_push_text(path, length, limit, "TOOLS");
    } else if (view == VIEW_QUIT) {
        length = breadcrumb_push_text(path, length, limit, "QUIT");
    } else if (view == VIEW_SYSTEMS) {
        length = breadcrumb_push_text(path, length, limit, "PLAY");
        length = breadcrumb_push_separator(path, length, limit);
        length = breadcrumb_push_text(path, length, limit, "SYSTEMS");
    } else if (view == VIEW_GAMES) {
        length = breadcrumb_push_text(path, length, limit, "PLAY");
        length = breadcrumb_push_separator(path, length, limit);
        length = breadcrumb_push_text(path, length, limit, "SYSTEMS");
        length = breadcrumb_push_separator(path, length, limit);
        length = breadcrumb_push_text(path, length, limit,
                                     catalog_system_name(active_system));
    } else if (view == VIEW_FAVORITES) {
        length = breadcrumb_push_text(path, length, limit, "PLAY");
        length = breadcrumb_push_separator(path, length, limit);
        length = breadcrumb_push_text(path, length, limit, "FAVORITES");
    } else if (view == VIEW_MEDIA_CATEGORIES) {
        length = breadcrumb_push_text(path, length, limit,
                                     media_section_name());
    } else {
        length = breadcrumb_push_text(path, length, limit,
                                     media_section_name());
        length = breadcrumb_push_separator(path, length, limit);
        length = breadcrumb_push_text(path, length, limit,
                                     catalog_media_category_name(
                                         active_media_category));
    }
    if (limit) path[length < limit ? length : limit - 1U] = 0;
    return length;
}

static void draw_breadcrumb(const struct launcher_palette *palette) {
    char path[64];
    u32 length = current_breadcrumb(path, sizeof(path));

    if (length) {
        draw_text_limited(MENU_TOP_BAR_X + 20,
                          MENU_TOP_BAR_Y + 13,
                          path, MENU_LABEL_SCALE,
                          palette->ink, 23U);
    }
}

static void draw_header(const struct launcher_palette *palette) {
    draw_sidebar_label(palette);
    draw_breadcrumb(palette);
}

static u32 selected_text_context(void) {
    if (view == VIEW_GAMES) return active_system;
    if (view == VIEW_MEDIA_CATEGORIES) return media_section;
    if (view == VIEW_MEDIA_ENTRIES) return active_media_category;
    return 0U;
}

static const char *current_selected_text(void) {
    if (selection >= current_count()) return 0;
    if (view == VIEW_MAIN) return menu_item[selection];
    if (view == VIEW_PLAY) return play_item[selection];
    if (view == VIEW_TOOLS) return tools_item[selection];
    if (view == VIEW_QUIT) return quit_item[selection];
    if (view == VIEW_SYSTEMS) return catalog_system_name(selection);
    if (view == VIEW_GAMES)
        return catalog_entry_name(catalog_system_first(active_system) +
                                  selection);
    if (view == VIEW_FAVORITES)
        return catalog_entry_name(favorite_catalog_index(selection));
    if (view == VIEW_MEDIA_CATEGORIES)
        return catalog_media_category_name(media_category_first() + selection);
    if (view == VIEW_MEDIA_ENTRIES)
        return catalog_media_entry_name(
            catalog_media_category_first(active_media_category) + selection);
    return 0;
}

static void reset_selected_text_scroll(void) {
    selected_text_scroll.text = 0;
    selected_text_scroll.deadline_ms = 0U;
    selected_text_scroll.offset = 0U;
    selected_text_scroll.length = 0U;
}

static void bind_selected_text_scroll(const char *text) {
    u32 context = selected_text_context();
    u32 length;
    if (selected_text_scroll.text == text &&
        selected_text_scroll.view == view &&
        selected_text_scroll.selection == selection &&
        selected_text_scroll.context == context)
        return;
    reset_selected_text_scroll();
    if (!text) return;
    length = (u32)string_length(text);
    selected_text_scroll.text = text;
    selected_text_scroll.view = view;
    selected_text_scroll.selection = selection;
    selected_text_scroll.context = context;
    selected_text_scroll.length = length;
    if (length <= MENU_LIST_TEXT_LIMIT) return;
    selected_text_scroll.deadline_ms = boot_ms() +
                                       MENU_SCROLL_INITIAL_DELAY_MS;
}

static void draw_main_row(u32 item_index,
                          const struct launcher_palette *palette) {
    const char **items = view == VIEW_MAIN ? menu_item :
                         (view == VIEW_PLAY ? play_item :
                          (view == VIEW_TOOLS ? tools_item : quit_item));
    int top = MENU_MAIN_ROW_START_Y +
              (int)item_index * MENU_MAIN_ROW_SPACING;
    int y = top + MENU_MAIN_TEXT_Y_OFFSET;
    if (item_index == selection) {
        bind_selected_text_scroll(items[item_index]);
        rectangle(MENU_ROW_LEFT, top, MENU_ROW_WIDTH, MENU_MAIN_ROW_H,
                  palette->selected);
        draw_item_text_limited(MENU_TEXT_X, y, items[item_index],
                               palette->ink, MENU_LIST_TEXT_LIMIT);
    } else {
        draw_item_text(MENU_TEXT_X, y, items[item_index], palette->primary);
    }
}

static void draw_list_row(u32 item_index, u32 screen_row,
                          const struct launcher_palette *palette) {
    const char *name;
    u32 catalog_index = catalog.entry_count;
    int is_selected = item_index == selection;
    int top = MENU_CONTENT_Y + (int)screen_row * MENU_ROW_SPACING;
    int y = top + 5;

    if (view == VIEW_SYSTEMS) {
        name = catalog_system_name(item_index);
    } else if (view == VIEW_GAMES) {
        catalog_index = catalog_system_first(active_system) + item_index;
        name = catalog_entry_name(catalog_index);
    } else if (view == VIEW_FAVORITES) {
        catalog_index = favorite_catalog_index(item_index);
        name = catalog_entry_name(catalog_index);
    } else if (view == VIEW_MEDIA_CATEGORIES) {
        name = catalog_media_category_name(media_category_first() + item_index);
    } else {
        name = catalog_media_entry_name(
            catalog_media_category_first(active_media_category) + item_index);
    }

    if (is_selected) {
        bind_selected_text_scroll(name);
        rectangle(MENU_ROW_LEFT, top, MENU_ROW_WIDTH, MENU_ROW_H,
                  palette->selected);
        if (selected_text_scroll.text == name &&
            selected_text_scroll.offset)
            draw_item_text_window(MENU_TEXT_X, y, name,
                                  selected_text_scroll.length,
                                  selected_text_scroll.offset,
                                  palette->ink);
        else
            draw_item_text_limited(MENU_TEXT_X, y, name, palette->ink,
                                   MENU_LIST_TEXT_LIMIT);
    } else {
        draw_item_text_limited(MENU_TEXT_X, y, name, palette->primary,
                               MENU_LIST_TEXT_LIMIT);
    }
    if (view == VIEW_GAMES && is_favorite(catalog_index))
        draw_text(MENU_CONTENT_RIGHT - 18,
                  y, "*", MENU_LABEL_SCALE,
                  is_selected ? palette->ink : palette->primary);
}

static void draw_content(const struct launcher_palette *palette) {
    u32 i;
    if (view == VIEW_MAIN || view == VIEW_PLAY ||
        view == VIEW_TOOLS || view == VIEW_QUIT) {
        for (i = 0; i < current_count(); i++) draw_main_row(i, palette);
    } else {
        u32 count = current_count();
        u32 rows = (view == VIEW_SYSTEMS ||
                    view == VIEW_MEDIA_CATEGORIES)
                       ? SYSTEM_ROWS : GAME_ROWS;
        u32 first = viewport_first(view, selection);
        if (view == VIEW_FAVORITES && !count)
            draw_item_text(MENU_TEXT_X, MENU_CONTENT_Y + 56,
                           favorites_loaded ? "NO FAVORITES YET"
                                            : "LOADING FAVORITES",
                           palette->primary);
        if (view == VIEW_MEDIA_CATEGORIES && !count)
            draw_item_text(MENU_TEXT_X, MENU_CONTENT_Y + 56,
                           empty_media_text(), palette->primary);
        for (i = 0; i < rows && first + i < count; i++)
            draw_list_row(first + i, i, palette);
    }
}

static void draw_face_button(int x, int y, char button,
                             const struct launcher_palette *palette) {
    rectangle(x + 4, y, 6, 2, palette->primary);
    rectangle(x + 2, y + 2, 10, 2, palette->primary);
    rectangle(x, y + 4, 14, 6, palette->primary);
    rectangle(x + 2, y + 10, 10, 2, palette->primary);
    rectangle(x + 4, y + 12, 6, 2, palette->primary);
    draw_character(x + 5, y + 3, button, 1, palette->ink);
}

static void draw_shoulder_button(int x, int y, char side,
                                 const struct launcher_palette *palette) {
    rectangle(x + 2, y, 16, 2, palette->primary);
    rectangle(x, y + 2, 20, 10, palette->primary);
    rectangle(x + 2, y + 12, 16, 2, palette->primary);
    draw_character(x + 5, y + 3, side, 1, palette->ink);
    draw_character(x + 11, y + 3, '1', 1, palette->ink);
}

static int control_group_width(const char *label) {
    return 14 + MENU_CONTROL_TEXT_GAP +
           (int)string_length(label) * 6 * MENU_LABEL_SCALE;
}

static int draw_control_group(int x, char button, const char *label,
                              const struct launcher_palette *palette) {
    draw_face_button(x, MENU_HELP_Y, button, palette);
    x += 14 + MENU_CONTROL_TEXT_GAP;
    draw_text(x, MENU_HELP_Y, label, MENU_LABEL_SCALE, palette->primary);
    return x + (int)string_length(label) * 6 * MENU_LABEL_SCALE;
}

static int page_control_width(void) {
    return 20 + MENU_CONTROL_TEXT_GAP + 20 + MENU_CONTROL_TEXT_GAP +
           4 * 6 * MENU_LABEL_SCALE;
}

static int draw_page_control(int x,
                             const struct launcher_palette *palette) {
    draw_shoulder_button(x, MENU_HELP_Y, 'L', palette);
    x += 20 + MENU_CONTROL_TEXT_GAP;
    draw_shoulder_button(x, MENU_HELP_Y, 'R', palette);
    x += 20 + MENU_CONTROL_TEXT_GAP;
    draw_text(x, MENU_HELP_Y, "PAGE", MENU_LABEL_SCALE, palette->primary);
    return x + 4 * 6 * MENU_LABEL_SCALE;
}

static int pending_launch_matches_game(u32 catalog_index) {
    return pending_launch.kind == PENDING_LAUNCH_GAME &&
           pending_launch.index == catalog_index;
}

static int pending_launch_matches_media(u32 category_index, u32 item_index) {
    return pending_launch.kind == PENDING_LAUNCH_MEDIA &&
           pending_launch.active_index == category_index &&
           pending_launch.index == item_index;
}

static __attribute__((noinline)) int current_selection_matches_pending(void) {
    if (view == VIEW_TOOLS)
        return pending_launch.kind == PENDING_LAUNCH_TOOL &&
               pending_launch.index == selection;
    if (view == VIEW_GAMES || view == VIEW_FAVORITES)
        return pending_launch_matches_game(current_catalog_index());
    if (view == VIEW_MEDIA_ENTRIES)
        return pending_launch_matches_media(active_media_category, selection);
    return 0;
}

static const char *pending_launch_name(
    const struct pending_launch_state *pending) {
    if (pending->kind == PENDING_LAUNCH_GAME)
        return catalog_entry_name(pending->index);
    if (pending->kind == PENDING_LAUNCH_TOOL)
        return tools_item[pending->index];
    return catalog_media_entry_name(
        catalog_media_category_first(pending->active_index) + pending->index);
}

static void draw_pending_status(const struct launcher_palette *palette) {
    const char *prefix;
    const char *name;
    u32 prefix_length;
    u32 value;
    int x;

    if (pending_launch.kind == PENDING_LAUNCH_NONE) return;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        prefix = "REPLACE // ";
        prefix_length = 11U;
        value = palette->primary;
    } else {
        prefix = "QUEUED // ";
        prefix_length = 10U;
        value = palette->muted;
    }
    name = pending_launch_name(&pending_launch);
    x = MENU_TOP_BAR_X + 20;
    draw_text(x, MENU_STATUS_Y, prefix, MENU_LABEL_SCALE, value);
    draw_text_limited(
        x + (int)prefix_length * 6 * MENU_LABEL_SCALE,
        MENU_STATUS_Y, name, MENU_LABEL_SCALE, value,
        MENU_STATUS_TEXT_LIMIT - prefix_length);
}

static void draw_help(const struct launcher_palette *palette) {
    const int gap = 10;
    const char *action = (view == VIEW_SYSTEMS ||
                          view == VIEW_MEDIA_CATEGORIES)
                             ? "OPEN" :
                         (view == VIEW_MAIN || view == VIEW_PLAY ||
                          view == VIEW_TOOLS || view == VIEW_QUIT)
                             ? "SELECT" : "PLAY";
    int paged = view == VIEW_SYSTEMS || view == VIEW_GAMES ||
                view == VIEW_FAVORITES ||
                view == VIEW_MEDIA_CATEGORIES ||
                view == VIEW_MEDIA_ENTRIES;
    int favorite_action = view == VIEW_GAMES || view == VIEW_FAVORITES;
    const char *favorite_label = view == VIEW_FAVORITES ? "DEL" : "FAV";
    int show_back = view != VIEW_MAIN;
    int width;
    int x;

    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        width = control_group_width("REPLACE") + gap +
                control_group_width("KEEP");
        x = MENU_FRAME_X + (MENU_TOP_BAR_WIDTH - width) / 2 +
            MENU_HELP_X_OFFSET;
        x = draw_control_group(x, 'A', "REPLACE", palette) + gap;
        (void)draw_control_group(x, 'B', "KEEP", palette);
        return;
    }
    if (current_selection_matches_pending()) action = "CANCEL";
    width = control_group_width(action);
    if (paged) width += page_control_width() + gap;
    if (favorite_action)
        width += control_group_width(favorite_label) + gap;
    if (show_back) width += control_group_width("BACK") + gap;
    x = MENU_FRAME_X + (MENU_TOP_BAR_WIDTH - width) / 2 +
        MENU_HELP_X_OFFSET;
    if (paged) {
        x = draw_page_control(x, palette) + gap;
    }
    x = draw_control_group(x, 'A', action, palette) + gap;
    if (favorite_action)
        x = draw_control_group(x, 'Y', favorite_label, palette) + gap;
    if (show_back) (void)draw_control_group(x, 'B', "BACK", palette);
}

static void redraw_pending_status_region(
    const struct launcher_palette *palette) {
    restore_footer_background(MENU_STATUS_Y, MENU_STATUS_H);
    draw_pending_status(palette);
}

static void redraw_help_region(const struct launcher_palette *palette) {
    restore_footer_background(MENU_HELP_Y, MENU_STATUS_H);
    draw_help(palette);
}

static __attribute__((noinline)) void redraw_invalid_footer(
    const struct launcher_palette *palette) {
    if (pending_render_invalid & RENDER_INVALID_PENDING_STATUS)
        redraw_pending_status_region(palette);
    if (pending_render_invalid & RENDER_INVALID_HELP)
        redraw_help_region(palette);
}

static void framebuffer_store_barrier(void) {
#ifndef BIRD_HOST_TEST
    __asm__ volatile("dmb ishst" ::: "memory");
#endif
}

static void framebuffer_barrier(void) {
    framebuffer_store_barrier();
    BIRD_PROFILE_BARRIER();
}

static void framebuffer_noninteractive_barrier(void) {
    framebuffer_store_barrier();
    BIRD_PROFILE_NONINTERACTIVE_BARRIER();
}

static void redraw_content_region(const struct launcher_palette *palette) {
    draw_content_background(palette);
    draw_content(palette);
}

static void redraw_battery_region(const struct launcher_palette *palette) {
    rectangle(MENU_BATTERY_ICON_MIN_X - 2, MENU_TOP_BAR_Y + 6,
              MENU_FRAME_RIGHT - MENU_BATTERY_ICON_MIN_X + 2,
              MENU_TOP_BAR_H - 12, palette->panel);
    draw_battery_status(palette->charging, palette->ink, palette->panel);
}

/* ---- Cartridge shelf theme (BIRD_CART_THEME_PATH) -------------------------
 * A slot-style carousel for the list views (systems, games, favorites, media).
 * firmware/cart_theme.py does every image operation at build time and writes
 * one flat pack: the backdrop, every cart already composited over the exact
 * backdrop pixels it covers at the three carousel positions, and the label
 * font as 4-bit coverage with an ink-on-paper colour table. The launcher
 * maps the pack read-only on first use and only copies rows and stores table
 * colours: no decoder, no scaling, no blending, no allocation. If the pack is
 * missing or malformed the launcher keeps the list layout. */
#ifndef BIRD_CART_THEME_PATH
#define BIRD_CART_THEME_PATH "/storage/bird-data/Bird/themes/cart.birdtheme"
#endif
#define CART_MAGIC_A 0x44524942U /* "BIRD" */
#define CART_MAGIC_B 0x00545243U /* "CRT\0" */
#define CART_VERSION 1U
#define CART_HEADER_BYTES 128U
#define CART_SHELL_BYTES 192U
#define CART_CELL_BYTES 32U
#define CART_CELLS 5U
#define CART_SYSTEM_BYTES 20U
#define CART_FONT_FIRST 32U
#define CART_FONT_LAST 95U
#define CART_GLYPHS (CART_FONT_LAST - CART_FONT_FIRST + 1U)
#define CART_TEXT_MAX 160U
#define CART_LINES_MAX 8U
#define CART_SCREEN_W 720U
#define CART_SCREEN_H 480U
#define CART_PACK_MAX (64UL << 20)
#ifndef BIRD_CART_LABELS_PATH
#define BIRD_CART_LABELS_PATH "/storage/bird-data/Bird/themes/cart.birdlabels"
#endif
#define CART_LABELS_HEADER 64U
#define CART_LABELS_ENTRY 16U
#define CART_LABELS_MAX (4UL << 30)
#define CART_HEART_INK 0x00e83a3fU
#define CART_RUNS 0x80000000U /* image offset flag: rows of colour runs */

struct cart_pack_header {
    u32 shell_count, shells, systems, system_count, fallback;
    u32 backdrop, font, min_px, max_px, lut, paper, pad, max_lines;
    u32 media[3];
};

struct cart_cell {
    int x, y, w, h;
    u32 pixels;
    int clip_x, clip_y, clip_w, clip_h;
    int full_x, full_y, full_w, full_h;
    u32 max_px_q6, max_h_q6;
};

struct cart_line {
    u32 start;
    u32 length;
};

static const u8 *cart_pack;
static u64 cart_pack_bytes;
static int cart_pack_state; /* 0 untried, 1 mapped and valid, -1 unusable */
static int cart_screen_shown;
static struct cart_pack_header cart_header;

static u32 cart_u32(u64 offset) {
    return (u32)cart_pack[offset] | (u32)cart_pack[offset + 1U] << 8 |
           (u32)cart_pack[offset + 2U] << 16 | (u32)cart_pack[offset + 3U] << 24;
}

static u32 cart_u16(u64 offset) {
    return (u32)cart_pack[offset] | (u32)cart_pack[offset + 1U] << 8;
}

static int cart_s16(u64 offset) {
    return (int)(short)cart_u16(offset);
}

static int cart_range(u64 offset, u64 bytes) {
    return offset <= cart_pack_bytes && bytes <= cart_pack_bytes - offset;
}

static void cart_read_cell(u32 shell, u32 position, struct cart_cell *cell) {
    u64 o = (u64)cart_header.shells + (u64)shell * CART_SHELL_BYTES + 20U +
            (u64)position * CART_CELL_BYTES;
    cell->x = cart_s16(o);
    cell->y = cart_s16(o + 2U);
    cell->w = (int)cart_u16(o + 4U);
    cell->h = (int)cart_u16(o + 6U);
    cell->pixels = cart_u32(o + 8U);
    cell->clip_x = cart_s16(o + 12U);
    cell->clip_y = cart_s16(o + 14U);
    cell->clip_w = (int)cart_u16(o + 16U);
    cell->clip_h = (int)cart_u16(o + 18U);
    cell->full_x = cart_s16(o + 20U);
    cell->full_y = cart_s16(o + 22U);
    cell->full_w = (int)cart_u16(o + 24U);
    cell->full_h = (int)cart_u16(o + 26U);
    cell->max_px_q6 = cart_u16(o + 28U);
    cell->max_h_q6 = cart_u16(o + 30U);
}

/* An image is raw BGRX rows, or (CART_RUNS) a row table of offsets from the
 * image start, each row a u32 count then runs of (length << 24 | colour)
 * whose lengths add up to exactly the image width. */
static int cart_image_valid(u32 image, u32 width, u32 height) {
    u64 base = image & ~CART_RUNS;
    u32 y;
    if (!(image & CART_RUNS)) return cart_range(base, (u64)width * height * 4U);
    if (!cart_range(base, (u64)height * 4U)) return 0;
    for (y = 0U; y < height; y++) {
        u64 row = base + cart_u32(base + (u64)y * 4U);
        u32 count, i, total = 0U;
        if (!cart_range(row, 4U)) return 0;
        count = cart_u32(row);
        if (!cart_range(row + 4U, (u64)count * 4U)) return 0;
        for (i = 0U; i < count; i++) {
            u32 length = cart_u32(row + 4U + (u64)i * 4U) >> 24;
            if (!length) return 0;
            total += length;
        }
        if (total != width) return 0;
    }
    return 1;
}

static int cart_cell_valid(const struct cart_cell *c) {
    if (c->x < 0 || c->y < 0 || c->w < 0 || c->h < 0 ||
        (u32)(c->x + c->w) > CART_SCREEN_W || (u32)(c->y + c->h) > CART_SCREEN_H)
        return 0;
    if (!cart_image_valid(c->pixels, (u32)c->w, (u32)c->h)) return 0;
    if (c->clip_w && c->clip_h &&
        (c->clip_x < c->x || c->clip_y < c->y ||
         c->clip_x + c->clip_w > c->x + c->w ||
         c->clip_y + c->clip_h > c->y + c->h))
        return 0;
    return c->full_w > 0 && c->full_h > 0;
}

/* One bounds pass at map time, so drawing never checks pack offsets. */
static __attribute__((noinline, minsize)) int cart_pack_validate(void) {
    u32 i, j;
    struct cart_pack_header *h = &cart_header;
    if (cart_pack_bytes < CART_HEADER_BYTES ||
        cart_u32(0U) != CART_MAGIC_A || cart_u32(4U) != CART_MAGIC_B ||
        cart_u32(8U) != CART_VERSION || cart_u32(12U) != CART_HEADER_BYTES ||
        cart_u32(16U) != cart_pack_bytes)
        return 0;
    h->shell_count = cart_u32(20U);
    h->shells = cart_u32(24U);
    h->systems = cart_u32(28U);
    h->system_count = cart_u32(32U);
    h->fallback = cart_u32(36U);
    h->backdrop = cart_u32(40U);
    h->font = cart_u32(44U);
    h->min_px = cart_u32(48U);
    h->max_px = cart_u32(52U);
    h->lut = cart_u32(56U);
    h->paper = cart_u32(60U);
    h->pad = cart_u32(64U);
    h->max_lines = cart_u32(68U);
    h->media[0] = cart_u32(72U);
    h->media[1] = cart_u32(76U);
    h->media[2] = cart_u32(80U);
    if (!h->shell_count || h->shell_count > 256U ||
        !cart_range(h->shells, (u64)h->shell_count * CART_SHELL_BYTES) ||
        !cart_range(h->systems, (u64)h->system_count * CART_SYSTEM_BYTES) ||
        !cart_image_valid(h->backdrop, CART_SCREEN_W, CART_SCREEN_H) ||
        !cart_range(h->lut, 64U) || (h->lut & 3U) ||
        h->fallback >= h->shell_count || h->media[0] >= h->shell_count ||
        h->media[1] >= h->shell_count || h->media[2] >= h->shell_count ||
        !h->min_px || h->min_px > h->max_px || h->max_px > 255U ||
        h->max_lines == 0U || h->max_lines > CART_LINES_MAX ||
        !cart_range(h->font, (u64)(h->max_px - h->min_px + 1U) * 8U))
        return 0;
    for (i = 0U; i < h->system_count; i++)
        if (cart_u32(h->systems + i * CART_SYSTEM_BYTES + 16U) >= h->shell_count)
            return 0;
    for (i = 0U; i < h->shell_count; i++) {
        for (j = 0U; j < CART_CELLS; j++) {
            struct cart_cell cell;
            cart_read_cell(i, j, &cell);
            if (!cart_cell_valid(&cell)) return 0;
        }
    }
    for (i = 0U; i <= h->max_px - h->min_px; i++) {
        u32 table = cart_u32(h->font + i * 8U + 4U);
        if (!cart_range(table, CART_GLYPHS * 12U) || !cart_u16(h->font + i * 8U + 2U))
            return 0;
        for (j = 0U; j < CART_GLYPHS; j++) {
            u64 g = (u64)table + j * 12U;
            u32 gw = cart_pack[g + 4U];
            u32 gh = cart_pack[g + 5U];
            u32 cov = cart_u32(g + 8U);
            if (gw && gh && !cart_range(cov, (u64)((gw + 1U) / 2U) * gh)) return 0;
        }
    }
    return 1;
}

/* Game label images (firmware/cart_labels.py): optional, mapped lazily with
 * the pack, so only labels drawn on screen are ever read from the card. */
static const u8 *cart_labels;
static u64 cart_labels_bytes;
static u32 cart_label_count;

static __attribute__((noinline, minsize)) void cart_labels_open(void) {
    long fd = fixed_open(BIRD_CART_LABELS_PATH, O_RDONLY);
    long size, mapped;
    const u8 *h;
    if (fd < 0) return;
    size = sys_lseek((int)fd, 0, SEEK_END);
    if (size < (long)CART_LABELS_HEADER || (u64)size > CART_LABELS_MAX) {
        sys_close((int)fd);
        log_text("cart_labels result=invalid reason=size\n");
        return;
    }
    mapped = (long)sys_mmap_readonly((int)fd, (u64)size);
    sys_close((int)fd);
    if ((u64)mapped >= (u64)-4095L) return;
    h = (const u8 *)mapped;
    if (*(const u64 *)h != 0x004C424C44524942ULL || *(const u32 *)(h + 8) != 1U ||
        *(const u32 *)(h + 12) != CART_LABELS_HEADER || *(const u64 *)(h + 16) != (u64)size ||
        *(const u32 *)(h + 28) != CART_LABELS_HEADER ||
        (u64)CART_LABELS_HEADER + (u64)*(const u32 *)(h + 24) * CART_LABELS_ENTRY > (u64)size) {
        sys_munmap((void *)h, (u64)size);
        log_text("cart_labels result=invalid reason=layout\n");
        return;
    }
    cart_labels = h;
    cart_labels_bytes = (u64)size;
    cart_label_count = *(const u32 *)(h + 24);
    log_text("cart_labels result=ready\n");
}

/* The label image for a game path at a well size, or 0. Entries are sorted
 * by (hash, w, h); the hash is FNV-1a of the path below the game root. */
static __attribute__((noinline)) const u8 *cart_label_find(const char *path, u32 w, u32 h) {
    u64 root = string_length(CATALOG_GAME_ROOT);
    u64 hash = 0xCBF29CE484222325ULL;
    u32 lo = 0U, hi = cart_label_count;
    if (!cart_labels || !path || !string_starts_with(path, CATALOG_GAME_ROOT) || path[root] != '/')
        return 0;
    for (path += root + 1U; *path; path++)
        hash = (hash ^ (u8)*path) * 0x100000001B3ULL;
    while (lo < hi) {
        u32 mid = lo + (hi - lo) / 2U;
        if (*(const u64 *)(cart_labels + CART_LABELS_HEADER + (u64)mid * CART_LABELS_ENTRY) < hash)
            lo = mid + 1U;
        else
            hi = mid;
    }
    for (; lo < cart_label_count; lo++) {
        const u8 *e = cart_labels + CART_LABELS_HEADER + (u64)lo * CART_LABELS_ENTRY;
        u32 offset = *(const u32 *)(e + 12);
        if (*(const u64 *)e != hash) break;
        if (*(const u16 *)(e + 8) != w || *(const u16 *)(e + 10) != h) continue;
        if ((offset & 3U) || offset < CART_LABELS_HEADER + cart_label_count * CART_LABELS_ENTRY ||
            (u64)offset + (u64)w * h * 2U > cart_labels_bytes)
            return 0;
        return cart_labels + offset;
    }
    return 0;
}

static int cart_labels_tried;

/* Labels live on BIRD-DATA: open them once storage is mounted. */
static void cart_labels_when_storage(int storage_known_ready) {
    if (cart_labels_tried || (!storage_ready && !storage_known_ready)) return;
    cart_labels_tried = 1;
    cart_labels_open();
}

static __attribute__((noinline, minsize)) int cart_pack_open(int storage_known_ready) {
    long fd = -1;
    long size;
    long mapped;
    if (cart_pack_state) return cart_pack_state > 0;
#ifdef BIRD_CART_BOOT_PATH
    /* The early image may carry the pack itself, so the shelf is the first
     * frame. Without it, fall back to the BIRD-DATA copy below. */
    {
        static int boot_tried;
        if (!boot_tried && framebuffer_path == FRAMEBUFFER_PATH_RG34XX_XRGB8888) {
            boot_tried = 1;
            fd = fixed_open(BIRD_CART_BOOT_PATH, O_RDONLY);
        }
    }
#endif
    /* The pack lives on BIRD-DATA: until storage is ready the shelf views
     * keep the list layout, and nothing is opened or retried. */
    if (fd < 0 && !storage_ready && !storage_known_ready) return 0;
    cart_pack_state = -1;
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888) return 0;
    if (fd < 0) fd = fixed_open(BIRD_CART_THEME_PATH, O_RDONLY);
    if (fd < 0) {
        log_text("cart_theme result=missing\n");
        return 0;
    }
    size = sys_lseek((int)fd, 0, SEEK_END);
    if (size < (long)CART_HEADER_BYTES || (u64)size > CART_PACK_MAX) {
        sys_close((int)fd);
        log_text("cart_theme result=invalid reason=size\n");
        return 0;
    }
    mapped = (long)sys_mmap_readonly((int)fd, (u64)size);
    sys_close((int)fd);
    if ((u64)mapped >= (u64)-4095L) {
        log_text("cart_theme result=invalid reason=mmap\n");
        return 0;
    }
    cart_pack = (const u8 *)mapped;
    cart_pack_bytes = (u64)size;
    if (!cart_pack_validate()) {
        sys_munmap((void *)cart_pack, cart_pack_bytes);
        cart_pack = 0;
        cart_pack_bytes = 0U;
        log_text("cart_theme result=invalid reason=layout\n");
        return 0;
    }
    cart_pack_state = 1;
    log_text("cart_theme result=ready\n");
    cart_labels_when_storage(storage_known_ready);
    return 1;
}

static int cart_pack_ready(void) {
    return cart_pack_open(0);
}

/* slot has no list screens: shelves of carts and the Settings panel. */
static int cart_view(u32 current_view) {
    return current_view == VIEW_GAMES || current_view == VIEW_FAVORITES ||
           current_view == VIEW_TOOLS;
}

/* Full-screen draws (view changes, startup) decide whether the screen is a
 * shelf; partial updates follow what is on screen, so storage becoming ready
 * never switches layouts by itself. */
static int cart_view_active(void) {
    return cart_view(view) && cart_pack_ready();
}

static int cart_screen_is_shelf(void) {
    return cart_screen_shown != 0 && cart_view(view);
}

static u32 cart_shell_for_folder(const char *path) {
    u64 root = string_length(CATALOG_GAME_ROOT);
    u32 i;
    if (!path || !string_starts_with(path, CATALOG_GAME_ROOT) || path[root] != '/')
        return cart_header.fallback;
    path += root + 1U;
    for (i = 0U; i < cart_header.system_count; i++) {
        const u8 *key = cart_pack + cart_header.systems + i * CART_SYSTEM_BYTES;
        u32 k = 0U;
        while (k < 16U && key[k] && path[k] == (char)key[k]) k++;
        if (k < 16U && !key[k] && k && path[k] == '/')
            return cart_u32(cart_header.systems + i * CART_SYSTEM_BYTES + 16U);
    }
    return cart_header.fallback;
}

static u32 cart_shell_for_system(u32 system) {
    if (system >= catalog.system_count || !catalog_system_entry_count(system))
        return cart_header.fallback;
    return cart_shell_for_folder(catalog_entry_path(catalog_system_first(system)));
}

static u32 cart_shell_for_media(void) {
    if (media_section == CATALOG_MEDIA_SECTION_LISTEN) return cart_header.media[0];
    if (media_section == CATALOG_MEDIA_SECTION_READ) return cart_header.media[1];
    return cart_header.media[2];
}

/* Item i of the current view: its shell, label text and favourite mark. */
static __attribute__((noinline)) u32 cart_item(u32 index, const char **name, int *favorite,
                                                const char **path) {
    u32 catalog_index;
    *favorite = 0;
    *path = 0;
    if (view == VIEW_SYSTEMS) {
        *name = catalog_system_name(index);
        return cart_shell_for_system(index);
    }
    if (view == VIEW_GAMES) {
        catalog_index = catalog_system_first(active_system) + index;
        *name = catalog_entry_name(catalog_index);
        *favorite = is_favorite(catalog_index);
        *path = catalog_entry_path(catalog_index);
        return cart_shell_for_system(active_system);
    }
    if (view == VIEW_FAVORITES) {
        catalog_index = favorite_catalog_index(index);
        *name = catalog_entry_name(catalog_index);
        *favorite = 1;
        *path = catalog_entry_path(catalog_index);
        return cart_shell_for_system(catalog_entry_system(catalog_index));
    }
    if (view == VIEW_MAIN || view == VIEW_PLAY || view == VIEW_TOOLS || view == VIEW_QUIT) {
        /* Menu carts: Listen, Read and Watch wear their media shells. */
        *name = view == VIEW_MAIN ? menu_item[index] : view == VIEW_PLAY ? play_item[index] :
                view == VIEW_TOOLS ? tools_item[index] : quit_item[index];
        if (view == VIEW_MAIN && index >= 1U && index <= 3U) return cart_header.media[index - 1U];
        return cart_header.fallback;
    }
    if (view == VIEW_MEDIA_CATEGORIES)
        *name = catalog_media_category_name(media_category_first() + index);
    else
        *name = catalog_media_entry_name(
            catalog_media_category_first(active_media_category) + index);
    return cart_shell_for_media();
}

static __attribute__((noinline)) void cart_copy_rows(int x, int y, int width, int height,
                           const u8 *source, u32 source_stride) {
    int row;
    BIRD_PROFILE_RECTANGLE(x, y, width, height);
    for (row = 0; row < height; row++) {
        const u32 *src = (const u32 *)(source + (u64)(u32)row * source_stride);
        volatile u32 *dst = (volatile u32 *)(fb +
            (u64)(u32)(y + row) * RG34XX_FB_STRIDE + (u64)(u32)x * 4U);
        u32 pixels = (u32)width;
        if (((u64)dst & 7U) && pixels) {
            *dst++ = *src++;
            pixels--;
        }
        while (pixels >= 2U) {
            *(volatile u64 *)dst = *(const u64 *)src;
            dst += 2;
            src += 2;
            pixels -= 2U;
        }
        if (pixels) *dst = *src;
    }
}

/* Paint the (sx, sy, width, height) part of an image at (x, y). Raw images
 * copy rows; run images fill each run's visible part with paired stores. */
static __attribute__((noinline)) void cart_draw_image(u32 image, u32 image_w,
                                                      int sx, int sy, int x, int y,
                                                      int width, int height) {
    int row;
    if (width <= 0 || height <= 0) return;
    if (!(image & CART_RUNS)) {
        cart_copy_rows(x, y, width, height,
                       cart_pack + image + ((u64)(u32)sy * image_w + (u32)sx) * 4U,
                       image_w * 4U);
        return;
    }
    BIRD_PROFILE_RECTANGLE(x, y, width, height);
    for (row = 0; row < height; row++) {
        u64 base = image & ~CART_RUNS;
        u64 runs = base + cart_u32(base + (u64)(u32)(sy + row) * 4U);
        u32 count = cart_u32(runs);
        const u32 *run = (const u32 *)(cart_pack + runs + 4U);
        volatile u8 *line = fb + (u64)(u32)(y + row) * RG34XX_FB_STRIDE;
        int from = 0;
        int end = sx + width;
        u32 i;
        for (i = 0U; i < count && from < end; i++) {
            int to = from + (int)(run[i] >> 24);
            int a = from > sx ? from : sx;
            int b = to < end ? to : end;
            if (a < b)
                rg34xx_fill_span((volatile u32 *)(line + (u64)(u32)(x + a - sx) * 4U),
                                 (u32)(b - a), run[i] & 0x00ffffffU);
            from = to;
        }
    }
}

static void cart_restore_backdrop(int x, int y, int width, int height) {
    cart_draw_image(cart_header.backdrop, CART_SCREEN_W, x, y, x, y, width, height);
}

static void cart_draw_cell(const struct cart_cell *cell) {
    cart_draw_image(cell->pixels, (u32)cell->w, 0, 0, cell->x, cell->y, cell->w, cell->h);
}

/* Repaint only the label well from the cell (paper), for a same-shell move. */
static void cart_draw_label_paper(const struct cart_cell *cell) {
    cart_draw_image(cell->pixels, (u32)cell->w, cell->clip_x - cell->x,
                    cell->clip_y - cell->y, cell->clip_x, cell->clip_y,
                    cell->clip_w, cell->clip_h);
}

/* slot's clean_label: drop (...) and [...] groups and lone dashes, single
 * spaces between words. Falls back to the raw name if nothing is left. */
static __attribute__((noinline, minsize)) u32 cart_short_name(const char *name, u8 *out) {
    u32 length = 0U;
    u32 depth = 0U;
    u32 word_start = 0U;
    const char *p;
    for (p = name; *p && length < CART_TEXT_MAX - 1U; p++) {
        u8 c = (u8)*p;
        if (c == '(' || c == '[') {
            depth++;
            continue;
        }
        if (c == ')' || c == ']') {
            if (depth) depth--;
            continue;
        }
        if (depth) continue;
        if (c == ' ' || c == '\t') {
            if (length > word_start) {
                if (length - word_start == 1U && out[word_start] == '-')
                    length = word_start;
                else
                    out[length++] = ' ';
            }
            word_start = length;
            continue;
        }
        out[length++] = c;
    }
    if (length > word_start && length - word_start == 1U && out[word_start] == '-')
        length = word_start;
    while (length && out[length - 1U] == ' ') length--;
    if (!length) {
        for (p = name; *p && length < CART_TEXT_MAX - 1U; p++) out[length++] = (u8)*p;
    }
    out[length] = 0;
    return length;
}

static u64 cart_glyph(u32 px, u8 c) {
    u32 code = c;
    if (code >= 97U && code <= 122U) code -= 32U;
    if (code < CART_FONT_FIRST || code > CART_FONT_LAST) code = 63U;
    return (u64)cart_u32(cart_header.font + (px - cart_header.min_px) * 8U + 4U) +
           (u64)(code - CART_FONT_FIRST) * 12U;
}

static s64 cart_width(u32 px, const u8 *text, u32 length, s64 tracking) {
    s64 width = 0;
    u32 i;
    if (!length) return 0;
    for (i = 0U; i < length; i++) width += (s64)cart_u16(cart_glyph(px, text[i]));
    return width + tracking * 64 * (s64)(length - 1U);
}

/* Greedy wrap of text into lines (ranges of text). Returns the line count, or
 * CART_LINES_MAX + 1 when more lines would be needed. With break_words a word
 * wider than max_w is split by characters, as slot's break_word does. */
static __attribute__((noinline)) u32 cart_wrap(u32 px, const u8 *text, u32 length, s64 tracking,
                     s64 max_w, int break_words, struct cart_line *lines) {
    u32 count = 0U;
    u32 i = 0U;
    s64 space = (s64)cart_u16(cart_glyph(px, ' ')) + 2 * tracking * 64;
    int open = 0;
    u32 line_start = 0U, line_length = 0U;
    s64 line_w = 0;
    while (i < length) {
        u32 word = i;
        u32 word_length;
        while (i < length && text[i] != ' ') i++;
        word_length = i - word;
        while (i < length && text[i] == ' ') i++;
        while (word_length) {
            u32 part_length = word_length;
            s64 part_w = cart_width(px, text + word, part_length, tracking);
            if (break_words && part_w > max_w) {
                part_length = 1U;
                while (part_length < word_length &&
                       cart_width(px, text + word, part_length + 1U, tracking) <= max_w)
                    part_length++;
                part_w = cart_width(px, text + word, part_length, tracking);
            }
            if (!open) {
                line_start = word;
                line_length = part_length;
                line_w = part_w;
                open = 1;
            } else if (line_w + space + part_w <= max_w) {
                line_length = word + part_length - line_start;
                line_w += space + part_w;
            } else {
                if (count >= CART_LINES_MAX) return CART_LINES_MAX + 1U;
                lines[count].start = line_start;
                lines[count].length = line_length;
                count++;
                line_start = word;
                line_length = part_length;
                line_w = part_w;
            }
            word += part_length;
            word_length -= part_length;
        }
    }
    if (open) {
        if (count >= CART_LINES_MAX) return CART_LINES_MAX + 1U;
        lines[count].start = line_start;
        lines[count].length = line_length;
        count++;
    }
    return count;
}

static __attribute__((noinline)) void cart_draw_text(const struct cart_cell *cell, const char *name) {
    u8 text[CART_TEXT_MAX];
    struct cart_line lines[CART_LINES_MAX];
    u32 length, count = 0U, px, i, j;
    s64 tracking = 0, max_w, ascent, line_h, baseline;
    const u32 *lut = (const u32 *)(cart_pack + cart_header.lut);
    int fitted = 0;
    if (cell->clip_w <= 0 || cell->clip_h <= 0 || !name) return;
    length = cart_short_name(name, text);
    max_w = ((s64)cell->full_w - 2 * (s64)cart_header.pad) * 64;
    px = cell->max_px_q6 / 64U;
    if (px > cart_header.max_px) px = cart_header.max_px;
    for (; px > cart_header.min_px; px--) {
        s64 line_size = (s64)cart_u16(cart_header.font + (px - cart_header.min_px) * 8U + 2U);
        tracking = (s64)((px * 10U + 50U) / 100U);
        count = cart_wrap(px, text, length, tracking, max_w, 0, lines);
        if (count > cart_header.max_lines) continue;
        for (i = 0U; i < count; i++)
            if (cart_width(px, text + lines[i].start, lines[i].length, tracking) > max_w)
                break;
        if (i < count) continue;
        if (cell->max_h_q6 && line_size * (s64)count > (s64)cell->max_h_q6) continue;
        fitted = 1;
        break;
    }
    if (!fitted) {
        px = cart_header.min_px;
        tracking = (s64)((px * 10U + 50U) / 100U);
        count = cart_wrap(px, text, length, tracking, max_w, 1, lines);
        if (count > CART_LINES_MAX) count = CART_LINES_MAX;
    }
    ascent = (s64)cart_u16(cart_header.font + (px - cart_header.min_px) * 8U);
    line_h = (s64)cart_u16(cart_header.font + (px - cart_header.min_px) * 8U + 2U);
    baseline = (((s64)cell->full_h * 64 - line_h * (s64)count) >> 1) + ascent;
    for (i = 0U; i < count; i++) {
        const u8 *line = text + lines[i].start;
        s64 pen = (((s64)cell->full_w * 64 -
                    cart_width(px, line, lines[i].length, tracking)) >> 1);
        for (j = 0U; j < lines[i].length; j++) {
            u64 g = cart_glyph(px, line[j]);
            int gw = (int)cart_pack[g + 4U];
            int gh = (int)cart_pack[g + 5U];
            int gx = cell->full_x + (int)((pen + (s64)(signed char)cart_pack[g + 2U] * 64 + 32) >> 6);
            int gy = cell->full_y +
                     (int)((baseline - ((s64)gh + (signed char)cart_pack[g + 3U]) * 64 + 32) >> 6);
            const u8 *cov = cart_pack + cart_u32(g + 8U);
            u32 row_bytes = ((u32)gw + 1U) / 2U;
            int row, col;
            for (row = 0; row < gh; row++) {
                int y = gy + row;
                volatile u32 *dst;
                if (y < cell->clip_y || y >= cell->clip_y + cell->clip_h) continue;
                dst = (volatile u32 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE);
                for (col = 0; col < gw; col++) {
                    int x = gx + col;
                    u8 byte;
                    u32 level;
                    if (x < cell->clip_x || x >= cell->clip_x + cell->clip_w) continue;
                    byte = cov[(u32)row * row_bytes + (u32)col / 2U];
                    level = (col & 1) ? (byte & 15U) : (u32)(byte >> 4);
                    if (level) dst[x] = lut[level];
                }
            }
            pen += (s64)cart_u16(g) + tracking * 64;
        }
        baseline += line_h;
    }
}

/* slot's favourite heart: a 2x pixel heart in the label's top-right corner. */
static __attribute__((noinline, minsize)) void cart_draw_heart(const struct cart_cell *cell) {
    static const u8 heart[6] = {0x36, 0x7f, 0x7f, 0x3e, 0x1c, 0x08};
    int x0 = cell->full_x + cell->full_w - 14 - 5;
    int y0 = cell->full_y + 5;
    int row, col;
    for (row = 0; row < 6; row++)
        for (col = 0; col < 7; col++) {
            int x = x0 + col * 2, y = y0 + row * 2;
            if (!(heart[row] & (0x40U >> col))) continue;
            if (x < cell->clip_x || y < cell->clip_y ||
                x + 2 > cell->clip_x + cell->clip_w ||
                y + 2 > cell->clip_y + cell->clip_h)
                continue;
            rg34xx_rectangle(x, y, 2, 2, CART_HEART_INK);
        }
}

struct cart_slot {
    u32 shell;
    u32 position;
    u32 item;
    int favorite;
    const char *name;
    const char *path; /* games and favourites: for the label image */
    struct cart_cell cell;
};

/* Fill the three carousel slots (centre, left, right) for a selection.
 * Returns which slots are shown (bit 0 centre, 1 left, 2 right). */
static __attribute__((noinline)) u32 cart_layout(u32 current_selection, struct cart_slot slots[3]) {
    u32 count = current_count();
    u32 shown = 0U;
    u32 i;
    if (!count || current_selection >= count) return 0U;
    slots[0].item = current_selection;
    shown = 1U;
    if (count > 2U) {
        slots[1].item = current_selection ? current_selection - 1U : count - 1U;
        shown |= 2U;
    }
    if (count > 1U) {
        slots[2].item = current_selection + 1U < count ? current_selection + 1U : 0U;
        shown |= 4U;
    }
    for (i = 0U; i < 3U; i++) {
        if (!(shown & (1U << i))) continue;
        slots[i].shell = cart_item(slots[i].item, &slots[i].name, &slots[i].favorite,
                                   &slots[i].path);
    }
    slots[0].position = 0U;
    for (i = 1U; i < 3U; i++) {
        u32 centre_w, side_w;
        if (!(shown & (1U << i))) continue;
        centre_w = cart_u16(cart_header.shells + slots[0].shell * CART_SHELL_BYTES + 16U);
        side_w = cart_u16(cart_header.shells + slots[i].shell * CART_SHELL_BYTES + 16U);
        slots[i].position = i + (centre_w <= side_w ? 0U : 2U);
    }
    for (i = 0U; i < 3U; i++)
        if (shown & (1U << i))
            cart_read_cell(slots[i].shell, slots[i].position, &slots[i].cell);
    return shown;
}

/* Copy the visible part of an RGB565 label image into the label well. */
static __attribute__((noinline)) void cart_draw_label_image(const struct cart_cell *cell,
                                                            const u8 *image) {
    int row;
    BIRD_PROFILE_RECTANGLE(cell->clip_x, cell->clip_y, cell->clip_w, cell->clip_h);
    for (row = 0; row < cell->clip_h; row++) {
        const u16 *src = (const u16 *)(image +
            ((u64)(u32)(cell->clip_y - cell->full_y + row) * (u32)cell->full_w +
             (u32)(cell->clip_x - cell->full_x)) * 2U);
        volatile u32 *dst = (volatile u32 *)(fb +
            (u64)(u32)(cell->clip_y + row) * RG34XX_FB_STRIDE + (u64)(u32)cell->clip_x * 4U);
        int col;
        for (col = 0; col < cell->clip_w; col++) {
            u32 v = src[col];
            u32 r = (v >> 11) & 31U, g = (v >> 5) & 63U, b = v & 31U;
            dst[col] = ((r << 3) | (r >> 2)) << 16 | ((g << 2) | (g >> 4)) << 8 |
                       ((b << 3) | (b >> 2));
        }
    }
}

static void cart_draw_slot(const struct cart_slot *slot, int whole_cell) {
    const u8 *label = 0;
    if (slot->cell.clip_w > 0 && slot->cell.clip_h > 0)
        label = cart_label_find(slot->path, (u32)slot->cell.full_w, (u32)slot->cell.full_h);
    if (whole_cell)
        cart_draw_cell(&slot->cell);
    else if (!label)
        cart_draw_label_paper(&slot->cell);
    if (label)
        cart_draw_label_image(&slot->cell, label);
    else
        cart_draw_text(&slot->cell, slot->name);
    if (slot->favorite) cart_draw_heart(&slot->cell);
}

static __attribute__((noinline, minsize)) void cart_draw_battery(void) {
    /* Bottom-left of the slot front, as slot shows it. */
    int percent = battery_percent;
    char text[5];
    u32 ink = 0x00e8e4dcU;
    int length = 0;
    cart_restore_backdrop(20, 444, 110, 22);
    if (percent < 0) return;
    rg34xx_rectangle(24, 449, 22, 12, ink);
    rg34xx_rectangle(46, 452, 2, 6, ink);
    rg34xx_rectangle(26, 451, 18, 8, 0x00141414U);
    rg34xx_rectangle(26, 451, (18 * (percent > 100 ? 100 : percent)) / 100, 8,
                     charging_state > 0 ? 0x0058a968U : ink);
    if (percent >= 100) text[length++] = '1';
    if (percent >= 10) text[length++] = (char)('0' + (percent / 10) % 10);
    text[length++] = (char)('0' + percent % 10);
    text[length++] = '%';
    text[length] = 0;
    draw_text(56, 448, text, 2, ink);
}

#define CART_SCREEN_NONE 0
#define CART_SCREEN_BACKDROP 1
#define CART_SCREEN_SHELF 2

static void cart_draw_backdrop(void) {
    cart_restore_backdrop(0, 0, (int)CART_SCREEN_W, (int)CART_SCREEN_H);
    cart_screen_shown = CART_SCREEN_BACKDROP;
}

/* ---- slot home and Settings ----------------------------------------------
 * The slot launcher has no main menu: it starts on a shelf of carts. L/R
 * switch shelves (Favorites first when there are any, then each system with
 * games), left/right pick a cart, A plays, Y marks a favourite. A paper tag
 * at the top names the shelf. Start or Menu opens Settings, one paper panel
 * with the Tools rows and the Quit rows; B, Start or Menu goes back. All of
 * it is pack paper, pack font and rectangles: nothing new to load. */
#define SLOT_TAG_X 210
#define SLOT_TAG_Y 8
#define SLOT_TAG_W 300
#define SLOT_TAG_H 32
#define SLOT_TAG_PX 16U
#define SLOT_PANEL_X 180
#define SLOT_PANEL_Y 56
#define SLOT_PANEL_W 360
#define SLOT_ROW_H 44
#define SLOT_ROW_PX 18U
#define SLOT_TEXT_INSET 8
#define SLOT_PANEL_H (SLOT_ROW_H * ((int)SLOT_SETTINGS_ROWS + 1) + 2 * SLOT_TEXT_INSET)

static __attribute__((noinline)) void slot_paper_text(int x, int y, int w, int h, u32 px,
                                                     const char *text) {
    struct cart_cell c;
    rg34xx_rectangle(x, y, w, h, cart_header.paper);
    c.x = c.clip_x = c.full_x = x;
    c.y = c.clip_y = c.full_y = y;
    c.w = c.clip_w = c.full_w = w;
    c.h = c.clip_h = c.full_h = h;
    c.pixels = 0U;
    c.max_px_q6 = px * 64U;
    c.max_h_q6 = 0U;
    cart_draw_text(&c, text);
}

static const char *slot_shelf_name(void) {
    return view == VIEW_FAVORITES ? "FAVORITES" : catalog_system_name(active_system);
}

static void slot_draw_tag(void) {
    slot_paper_text(SLOT_TAG_X, SLOT_TAG_Y, SLOT_TAG_W, SLOT_TAG_H, SLOT_TAG_PX,
                    slot_shelf_name());
}

static int slot_tag_overlaps(const struct cart_cell *c) {
    return c->x < SLOT_TAG_X + SLOT_TAG_W && c->x + c->w > SLOT_TAG_X &&
           c->y < SLOT_TAG_Y + SLOT_TAG_H && c->y + c->h > SLOT_TAG_Y;
}

static void slot_draw_settings_row(u32 row) {
    char text[24];
    const char *name = tools_item[row];
    u32 n = 0U;
    if (row == selection) { text[n++] = '>'; text[n++] = ' '; }
    while (*name && n < 20U) text[n++] = *name++;
    if (row == selection) { text[n++] = ' '; text[n++] = '<'; }
    text[n] = 0;
    slot_paper_text(SLOT_PANEL_X + SLOT_TEXT_INSET,
                    SLOT_PANEL_Y + SLOT_TEXT_INSET + SLOT_ROW_H * ((int)row + 1),
                    SLOT_PANEL_W - 2 * SLOT_TEXT_INSET, SLOT_ROW_H, SLOT_ROW_PX, text);
}

static __attribute__((noinline)) void slot_draw_settings(void) {
    const u32 *lut = (const u32 *)(cart_pack + cart_header.lut);
    u32 row;
    rg34xx_rectangle(SLOT_PANEL_X - 3, SLOT_PANEL_Y - 3, SLOT_PANEL_W + 6, SLOT_PANEL_H + 6,
                     lut[15]);
    slot_paper_text(SLOT_PANEL_X, SLOT_PANEL_Y, SLOT_PANEL_W, SLOT_PANEL_H, SLOT_ROW_PX, "");
    slot_paper_text(SLOT_PANEL_X + SLOT_TEXT_INSET, SLOT_PANEL_Y + SLOT_TEXT_INSET,
                    SLOT_PANEL_W - 2 * SLOT_TEXT_INSET, SLOT_ROW_H, SLOT_ROW_PX, "SETTINGS");
    rg34xx_rectangle(SLOT_PANEL_X + SLOT_TEXT_INSET, SLOT_PANEL_Y + SLOT_TEXT_INSET + SLOT_ROW_H - 2,
                     SLOT_PANEL_W - 2 * SLOT_TEXT_INSET, 2, lut[15]);
    for (row = 0U; row < SLOT_SETTINGS_ROWS; row++) slot_draw_settings_row(row);
}

/* Carts and battery over a backdrop that is already on screen. */
static void cart_draw_overlay(void) {
    struct cart_slot slots[3];
    u32 shown, i;
    if (cart_screen_shown == CART_SCREEN_NONE) cart_draw_backdrop();
    if (view == VIEW_TOOLS) {
        slot_draw_settings();
    } else {
        shown = cart_layout(selection, slots);
        for (i = 0U; i < 3U; i++)
            if (shown & (1U << i)) cart_draw_slot(&slots[i], 1);
        slot_draw_tag();
    }
    cart_draw_battery();
    cart_screen_shown = CART_SCREEN_SHELF;
}

static __attribute__((noinline)) void cart_draw_full(void) {
    cart_draw_backdrop();
    cart_draw_overlay();
}

static void cart_note_recovered_frame(void) {
    /* The retained frame is whatever the previous launcher showed; it came
     * back from content that ran from storage, so storage is mounted. */
    cart_screen_shown = cart_view(view) && cart_pack_open(1)
                            ? CART_SCREEN_SHELF : CART_SCREEN_NONE;
}

static void cart_note_list_screen(void) {
    cart_screen_shown = CART_SCREEN_NONE;
}

/* A move repaints, per slot, only what changed: the label well when the same
 * shell stays in place, or the old cell's backdrop plus the new cell when the
 * shell (or its side variant) changes. */
static __attribute__((noinline)) void cart_draw_selection_update(u32 old_selection) {
    struct cart_slot before[3], after[3];
    u32 old_shown, new_shown, i;
    int tag_hit = 0;
    if (cart_screen_shown != CART_SCREEN_SHELF) {
        cart_draw_full();
        return;
    }
    if (view == VIEW_TOOLS) {
        /* Only the two rows whose pointer changed. */
        slot_draw_settings_row(old_selection);
        if (selection != old_selection) slot_draw_settings_row(selection);
        return;
    }
    old_shown = cart_layout(old_selection, before);
    new_shown = cart_layout(selection, after);
    for (i = 0U; i < 3U; i++) {
        int had = (old_shown >> i) & 1U, has = (new_shown >> i) & 1U;
        int same = had && has && before[i].shell == after[i].shell &&
                   before[i].position == after[i].position;
        if (had && !same) {
            cart_restore_backdrop(before[i].cell.x, before[i].cell.y,
                                  before[i].cell.w, before[i].cell.h);
            tag_hit |= slot_tag_overlaps(&before[i].cell);
        }
        if (has) {
            cart_draw_slot(&after[i], !same);
            tag_hit |= !same && slot_tag_overlaps(&after[i].cell);
        }
    }
    if (tag_hit) slot_draw_tag();
}

static void draw_screen(void) {
    struct launcher_palette palette;
    if (cart_view_active()) {
        cart_draw_full();
        pending_render_invalid = 0U;
        framebuffer_barrier();
        displayed_charging_state = charging_state;
        displayed_battery_percent = battery_percent;
        return;
    }
    cart_note_list_screen();
    load_launcher_palette(&palette);
    draw_static_base(&palette);
    capture_footer_background();
    draw_header(&palette);
    draw_content(&palette);
    draw_battery_status(palette.charging, palette.ink, palette.panel);
    draw_pending_status(&palette);
    draw_help(&palette);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
}

static void draw_interactive_screen(void) {
    struct launcher_palette palette;
    if (cart_view_active()) {
        cart_draw_full();
        pending_render_invalid = 0U;
        framebuffer_barrier();
        displayed_charging_state = charging_state;
        displayed_battery_percent = battery_percent;
        return;
    }
    if (cart_screen_shown) {
        /* Leaving the shelf: its backdrop is not the list theme's. */
        draw_screen();
        return;
    }
    load_launcher_palette(&palette);
    /* The surrounding backdrop is already authoritative while the launcher
     * owns the framebuffer. Repaint only the fixed opaque chrome and dynamic
     * UI so verified inherited-frame builds can omit the duplicate early
     * wallpaper without losing it on the first view change. */
    draw_static_chrome(&palette);
    capture_footer_background();
    if (pending_launch.kind != PENDING_LAUNCH_NONE ||
        (pending_render_invalid & RENDER_INVALID_PENDING_STATUS))
        restore_footer_background(MENU_STATUS_Y, MENU_STATUS_H);
    restore_footer_background(MENU_HELP_Y, MENU_STATUS_H);
    draw_header(&palette);
    draw_content(&palette);
    draw_battery_status(palette.charging, palette.ink, palette.panel);
    draw_pending_status(&palette);
    draw_help(&palette);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
}

static void draw_startup_base(void) {
    struct launcher_palette palette;
    load_launcher_palette(&palette);
    footer_background_captured = 0;
    if (cart_view_active())
        cart_draw_backdrop();
    else
        draw_static_base(&palette);
    pending_render_invalid = 0U;
    framebuffer_noninteractive_barrier();
    displayed_charging_state = -1;
    displayed_battery_percent = -1;
}

static void draw_startup_menu_overlay(void) {
    struct launcher_palette palette;
    if (cart_view_active()) {
        cart_draw_overlay();
        pending_render_invalid = 0U;
        framebuffer_barrier();
        displayed_charging_state = charging_state;
        displayed_battery_percent = battery_percent;
        return;
    }
    load_launcher_palette(&palette);
    capture_footer_background();
    draw_header(&palette);
    draw_content(&palette);
    draw_battery_status(palette.charging, palette.ink, palette.panel);
    draw_pending_status(&palette);
    draw_help(&palette);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
}

static void draw_recovery_update(void) {
    cart_note_recovered_frame();
    pending_render_invalid = 0U;
    framebuffer_barrier();
}

static void draw_status_update(void) {
    struct launcher_palette palette;
    if (cart_screen_is_shelf()) {
        if (pending_render_invalid & RENDER_INVALID_CONTENT) cart_draw_full();
        pending_render_invalid = 0U;
        framebuffer_barrier();
        return;
    }
    load_launcher_palette(&palette);
    if (pending_render_invalid & RENDER_INVALID_CONTENT)
        redraw_content_region(&palette);
    redraw_invalid_footer(&palette);
    pending_render_invalid = 0U;
    framebuffer_barrier();
}

static void draw_battery_update(void) {
    struct launcher_palette palette;
    if (cart_screen_is_shelf()) {
        if (pending_render_invalid & RENDER_INVALID_CONTENT)
            cart_draw_full();
        else
            cart_draw_battery();
        pending_render_invalid = 0U;
        framebuffer_barrier();
        displayed_charging_state = charging_state;
        displayed_battery_percent = battery_percent;
        return;
    }
    load_launcher_palette(&palette);
    if (pending_render_invalid & RENDER_INVALID_CONTENT)
        redraw_content_region(&palette);
    redraw_invalid_footer(&palette);
    redraw_battery_region(&palette);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
}

static void draw_content_and_status_update(void) {
    struct launcher_palette palette;
    if (cart_screen_is_shelf()) {
        cart_draw_full();
        pending_render_invalid = 0U;
        framebuffer_barrier();
        return;
    }
    load_launcher_palette(&palette);
    redraw_content_region(&palette);
    redraw_invalid_footer(&palette);
    pending_render_invalid = 0U;
    framebuffer_barrier();
}

static void draw_selection_update(u32 old_selection, u32 old_first) {
    struct launcher_palette palette;
    u32 new_first = viewport_first(view, selection);
    if (cart_screen_is_shelf()) {
        if (pending_render_invalid & RENDER_INVALID_CONTENT)
            cart_draw_full();
        else
            cart_draw_selection_update(old_selection);
        pending_render_invalid = 0U;
        framebuffer_barrier();
        return;
    }
    load_launcher_palette(&palette);

    if ((pending_render_invalid & RENDER_INVALID_CONTENT) ||
        new_first != old_first) {
        redraw_content_region(&palette);
    } else if (view == VIEW_MAIN || view == VIEW_PLAY ||
               view == VIEW_TOOLS || view == VIEW_QUIT) {
        int old_y = MENU_MAIN_ROW_START_Y +
                    (int)old_selection * MENU_MAIN_ROW_SPACING;
        rectangle(MENU_ROW_LEFT, old_y, MENU_ROW_WIDTH,
                  MENU_MAIN_ROW_H, palette.menu_panel);
        draw_main_row(old_selection, &palette);
        if (selection != old_selection)
            draw_main_row(selection, &palette);
    } else {
        u32 old_row = old_selection - old_first;
        u32 new_row = selection - new_first;
        int old_y = MENU_CONTENT_Y + (int)old_row * MENU_ROW_SPACING;
        rectangle(MENU_ROW_LEFT, old_y, MENU_ROW_WIDTH,
                  MENU_ROW_H, palette.menu_panel);
        draw_list_row(old_selection, old_row, &palette);
        if (selection != old_selection)
            draw_list_row(selection, new_row, &palette);
    }
    redraw_invalid_footer(&palette);
    pending_render_invalid = 0U;
    framebuffer_barrier();
}

static u64 selected_text_scroll_poll_timeout(u64 timeout_ms) {
    u64 now;
    u64 wait;
    if (cart_screen_is_shelf()) return timeout_ms;
    bind_selected_text_scroll(current_selected_text());
    if (!selected_text_scroll.deadline_ms) return timeout_ms;
    now = boot_ms();
    wait = selected_text_scroll.deadline_ms > now
               ? selected_text_scroll.deadline_ms - now
               : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void draw_selected_text_scroll(const char *text,
                                      const struct launcher_palette *palette) {
    int y;
    if (view == VIEW_MAIN || view == VIEW_PLAY ||
        view == VIEW_TOOLS || view == VIEW_QUIT) {
        y = MENU_MAIN_ROW_START_Y +
            (int)selection * MENU_MAIN_ROW_SPACING +
            MENU_MAIN_TEXT_Y_OFFSET;
    } else {
        u32 first = viewport_first(view, selection);
        y = MENU_CONTENT_Y +
            (int)(selection - first) * MENU_ROW_SPACING + 5;
    }
    rectangle(MENU_TEXT_X, y, MENU_TEXT_WINDOW_WIDTH,
              MENU_TEXT_WINDOW_H, palette->selected);
    draw_item_text_window(MENU_TEXT_X, y, text,
                          selected_text_scroll.length,
                          selected_text_scroll.offset, palette->ink);
}

static int service_selected_text_scroll(void) {
    struct launcher_palette palette;
    const char *text;
    u64 now;
    if (!selected_text_scroll.deadline_ms || cart_screen_is_shelf()) return 0;
    text = current_selected_text();
    if (
        selected_text_scroll.text != text ||
        selected_text_scroll.view != view ||
        selected_text_scroll.selection != selection ||
        selected_text_scroll.context != selected_text_context())
        return 0;
    now = boot_ms();
    if (now < selected_text_scroll.deadline_ms) return 0;
    selected_text_scroll.offset++;
    if (selected_text_scroll.offset >=
        selected_text_scroll.length + MENU_SCROLL_GAP) {
        selected_text_scroll.offset = 0U;
        selected_text_scroll.deadline_ms = now +
                                           MENU_SCROLL_INITIAL_DELAY_MS;
    } else {
        selected_text_scroll.deadline_ms = now + MENU_SCROLL_STEP_MS;
    }

    BIRD_PROFILE_RENDER(PROFILE_RENDER_TEXT_SCROLL);
    load_launcher_palette(&palette);
    draw_selected_text_scroll(text, &palette);
    framebuffer_barrier();
    return 1;
}

static int publish_handoff_action(int action) {
    if (write_handoff_action(action) == 0) return 0;
    clear_frame_resume();
    if (action == ACTION_LAUNCH)
        fixed_unlink(LAUNCH_REQUEST);
    BIRD_PROFILE_CANCEL_SELECTION();
    selected_status = "HANDOFF PUBLICATION FAILED";
    log_text("handoff_action boot_ms=");
    log_number(boot_ms());
    log_text(" action=");
    log_number((u64)action);
    log_text(" result=publish-failed\n");
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    draw_status_update();
    return -1;
}

static int write_content_request(u8 launch_kind, const char *core,
                                 const char *name, const char *path,
                                 const char *status) {
    char kind[2];
    long fd;
    if (!catalog_path_supported(path)) {
        selected_status = "UNSUPPORTED CONTENT PATH";
        log_text("launch_request result=unsupported-path\n");
        return ACTION_NONE;
    }
    fd = fixed_create(LAUNCH_REQUEST, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd < 0) {
        selected_status = "LAUNCH REQUEST FAILED";
        log_text("launch_request result=open-failed\n");
        return ACTION_NONE;
    }

    kind[0] = (char)('0' + launch_kind);
    kind[1] = '\n';
    if (sys_write((int)fd, kind, sizeof(kind)) != (long)sizeof(kind) ||
        sys_write((int)fd, core, string_length(core)) != (long)string_length(core) ||
        sys_write((int)fd, "\n", 1) != 1 ||
        sys_write((int)fd, name, string_length(name)) != (long)string_length(name) ||
        sys_write((int)fd, "\n", 1) != 1 ||
        sys_write((int)fd, path, string_length(path)) != (long)string_length(path) ||
        sys_write((int)fd, "\n", 1) != 1) {
        sys_close((int)fd);
        selected_status = "LAUNCH REQUEST WRITE FAILED";
        log_text("launch_request result=write-failed\n");
        return ACTION_NONE;
    }
    sys_close((int)fd);
    if (save_ui_resume() < 0) {
        fixed_unlink(LAUNCH_REQUEST);
        selected_status = "RETURN STATE SAVE FAILED";
        log_text("launch_request result=resume-save-failed\n");
        return ACTION_NONE;
    }
    selected_status = status;
    log_text("launch_request boot_ms=");
    log_number(boot_ms());
    log_text(" kind=");
    log_number(launch_kind);
    log_text(" core=");
    log_text(core);
    log_text(" path=");
    log_text(path);
    log_text(" result=ready\n");
    return ACTION_LAUNCH;
}

static int launch_catalog_entry(u32 catalog_index) {
    u32 system_index;
    const char *catalog_path;
    const char *path;
    long fd;
    int action;
    if (catalog_index >= catalog.entry_count) return ACTION_NONE;
    system_index = catalog_entry_system(catalog_index);
    catalog_path = catalog_entry_path(catalog_index);
    path = resolve_live_path(catalog_path);
    fd = path ? fixed_open(path, O_RDONLY | O_NONBLOCK) : -1;
    log_text("rom_test boot_ms=");
    log_number(boot_ms());
    log_text(" path=");
    log_text(catalog_path);
    if (path != catalog_path) {
        log_text(" live=");
        log_text(path ? path : "path-too-long");
    }
    if (fd >= 0) {
        sys_close((int)fd);
        log_text(" result=ready\n");
        action = write_content_request(
            catalog_system_launch_kind(system_index),
            catalog_system_core(system_index), catalog_entry_name(catalog_index),
            catalog_path, "STARTING GAME");
        if (action == ACTION_LAUNCH) save_recent(catalog_index);
        return action;
    }
    selected_status = "WAITING FOR ROM STORAGE";
    log_text(" result=not-ready\n");
    return ACTION_NONE;
}

static int launch_media_entry(u32 category_index, u32 item_index) {
    const char *catalog_path;
    const char *path;
    u32 entry_index;
    long fd;
    if (category_index >= catalog.media_category_count)
        return ACTION_NONE;
    if (item_index >= catalog_media_category_entry_count(category_index))
        return ACTION_NONE;
    entry_index = catalog_media_category_first(category_index) + item_index;
    catalog_path = catalog_media_entry_path(entry_index);
    path = resolve_live_path(catalog_path);
    fd = path ? fixed_open(path, O_RDONLY | O_NONBLOCK) : -1;
    log_text("media_test boot_ms=");
    log_number(boot_ms());
    log_text(" path=");
    log_text(catalog_path);
    if (path != catalog_path) {
        log_text(" live=");
        log_text(path ? path : "path-too-long");
    }
    if (fd >= 0) {
        sys_close((int)fd);
        log_text(" result=ready\n");
        return write_content_request(
            catalog_media_category_launch_kind(category_index),
            catalog_media_category_core(category_index),
            catalog_media_entry_name(entry_index), catalog_path,
            "STARTING MEDIA");
    }
    selected_status = "WAITING FOR MEDIA STORAGE";
    log_text(" result=not-ready\n");
    return ACTION_NONE;
}

static void log_pending_identity(const struct pending_launch_state *pending) {
    if (pending->kind == PENDING_LAUNCH_GAME) {
        log_text(" kind=game catalog_index=");
        log_number(pending->index);
    } else if (pending->kind == PENDING_LAUNCH_TOOL) {
        log_text(" kind=tool selection=");
        log_number(pending->index);
    } else if (pending->kind == PENDING_LAUNCH_MEDIA) {
        log_text(" kind=media category_index=");
        log_number(pending->active_index);
        log_text(" selection=");
        log_number(pending->index);
    }
}

/* Queue diagnostics run only after the visible barrier. Keep their repeated
 * formatting calls out of line so profiling does not duplicate them into the
 * early launcher's fixed binary budget. */
static __attribute__((noinline, minsize)) void log_pending_queued(
    const struct pending_launch_state *pending) {
    log_text("pending_launch boot_ms=");
    log_number(boot_ms());
    log_text(" event=queued");
    log_pending_identity(pending);
    log_text("\n");
}

static __attribute__((noinline, minsize)) void log_pending_cancelled(
    const struct pending_launch_state *pending, const char *reason) {
    if (pending->kind == PENDING_LAUNCH_NONE) return;
    log_text("pending_launch boot_ms=");
    log_number(boot_ms());
    log_text(" event=cancelled reason=");
    log_text(reason);
    log_pending_identity(pending);
    log_text("\n");
}

static __attribute__((noinline)) struct pending_launch_state
take_pending_launch(void) {
    struct pending_launch_state request = pending_launch;
    int cancel_help_visible = current_selection_matches_pending();
    pending_launch.kind = PENDING_LAUNCH_NONE;
    pending_launch.index = 0U;
    pending_launch.active_index = 0U;
    pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
    if (pending_replacement != PENDING_REPLACEMENT_NONE ||
        cancel_help_visible)
        pending_render_invalid |= RENDER_INVALID_HELP;
    pending_replacement = PENDING_REPLACEMENT_NONE;
    return request;
}

static __attribute__((noinline)) void queue_pending_launch(
    u32 kind, u32 index, u32 active_index) {
    pending_launch.kind = kind;
    pending_launch.index = index;
    pending_launch.active_index = active_index;
    pending_render_invalid |= RENDER_INVALID_PENDING_STATUS |
                              RENDER_INVALID_HELP;
    pending_replacement = PENDING_REPLACEMENT_NONE;
}

static int pending_launch_dispatch_ready(void) {
    return storage_ready &&
           pending_launch.kind != PENDING_LAUNCH_NONE &&
           pending_replacement == PENDING_REPLACEMENT_NONE;
}

static int launch_tool(u32 index) {
    if (save_ui_resume() != 0) {
        selected_status = "RETURN STATE SAVE FAILED";
        return ACTION_NONE;
    }
    if (index == 0U) {
        selected_status = "OPENING INPUT TESTER";
        return ACTION_INPUT_TESTER;
    }
    if (index == 1U) {
        selected_status = "CONNECTING PORTMASTER";
        return ACTION_PORTMASTER;
    }
    selected_status = "OPENING BATTERY SETTINGS";
    return ACTION_BATTERY_SETTINGS;
}

static int dispatch_pending_launch(void) {
    struct pending_launch_state request;
    int action;
    if (!pending_launch_dispatch_ready()) return ACTION_NONE;
    request = take_pending_launch();
    /* Once the queue is visible, retire it before diagnostics, path probes or
     * request publication. A successful exit can therefore publish only a
     * clean retained frame, and a failed dispatch never leaves a false queue. */
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    draw_status_update();
    log_text("pending_launch boot_ms=");
    log_number(boot_ms());
    log_text(" event=dispatch");
    log_pending_identity(&request);
    log_text("\n");
    if (request.kind == PENDING_LAUNCH_GAME)
        action = launch_catalog_entry(request.index);
    else if (request.kind == PENDING_LAUNCH_MEDIA)
        action = launch_media_entry(request.active_index, request.index);
    else if (request.kind == PENDING_LAUNCH_TOOL)
        action = launch_tool(request.index);
    else
        action = ACTION_NONE;
    if (action == ACTION_NONE) {
        BIRD_PROFILE_CANCEL_SELECTION();
        pending_render_invalid |= RENDER_INVALID_STATUS;
    }
    log_text("pending_launch boot_ms=");
    log_number(boot_ms());
    log_text(" event=dispatch-result action=");
    log_number((u64)action);
    log_text("\n");
    return action;
}

static int current_selection_would_replace_pending(void) {
    u32 catalog_index;
    if (pending_launch.kind == PENDING_LAUNCH_NONE) return 0;
    if (view == VIEW_GAMES || view == VIEW_FAVORITES) {
        catalog_index = current_catalog_index();
        return catalog_index < catalog.entry_count &&
               !pending_launch_matches_game(catalog_index);
    }
    if (view == VIEW_MEDIA_ENTRIES)
        return active_media_category < catalog.media_category_count &&
               selection < catalog_media_category_entry_count(
                               active_media_category) &&
               !pending_launch_matches_media(active_media_category,
                                             selection);
    return view == VIEW_TOOLS && !current_selection_matches_pending();
}

static void begin_pending_replacement(void) {
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) return;
    pending_replacement = PENDING_REPLACEMENT_CONFIRM;
    pending_render_invalid |= RENDER_INVALID_PENDING_STATUS |
                              RENDER_INVALID_HELP;
}

static __attribute__((noinline)) void dismiss_pending_replacement(void) {
    if (pending_replacement == PENDING_REPLACEMENT_NONE) return;
    pending_replacement = PENDING_REPLACEMENT_NONE;
    pending_render_invalid |= RENDER_INVALID_PENDING_STATUS |
                              RENDER_INVALID_HELP;
}

static void visibly_cancel_pending_launch(const char *reason) {
    struct pending_launch_state request;
    if (pending_launch.kind == PENDING_LAUNCH_NONE) return;
    request = take_pending_launch();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    draw_status_update();
    log_pending_cancelled(&request, reason);
}

static int slot_settings_by_default;

static void draw_favorite_change(int old_help) {
    if (pending_launch.kind != PENDING_LAUNCH_NONE &&
        old_help != current_selection_matches_pending())
        pending_render_invalid |= RENDER_INVALID_HELP;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    if (view == VIEW_GAMES)
        draw_selection_update(selection, viewport_first(view, selection));
    else
        draw_content_and_status_update();
}

static void toggle_current_favorite(void) {
    u32 catalog_index = current_catalog_index();
    int cancel_help_was_visible =
        pending_launch.kind != PENDING_LAUNCH_NONE &&
        current_selection_matches_pending();
    u32 old_selection = selection;
    int was_favorite, result;
    u32 old_system = active_system;
    int old_default = slot_settings_by_default;
    int left_shelf;
    if (catalog_index >= catalog.entry_count) {
        selected_status = "NO FAVORITE SELECTED";
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
        draw_status_update();
        return;
    }
    if (!storage_ready || !favorites_loaded) {
        selected_status = "WAITING FOR FAVORITES STORAGE";
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
        draw_status_update();
        return;
    }
    if (!catalog_path_supported(catalog_entry_path(catalog_index))) {
        selected_status = "UNSUPPORTED FAVORITE PATH";
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
        draw_status_update();
        log_text("favorite_toggle result=unsupported-path\n");
        return;
    }

    was_favorite = is_favorite(catalog_index);
    set_favorite(catalog_index, !was_favorite);

    selected_status = was_favorite ? "FAVORITE REMOVED" : "FAVORITE ADDED";
    if (view == VIEW_FAVORITES && selection >= favorite_count)
        selection = favorite_count ? favorite_count - 1U : 0U;
    left_shelf = view == VIEW_FAVORITES && !favorite_count;
    if (left_shelf) {
        slot_home();
        reset_selected_text_scroll();
        BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
        draw_interactive_screen();
    } else
        draw_favorite_change(cancel_help_was_visible);

    result = save_favorites();
    if (result < 0) {
        int help = current_selection_matches_pending();
        set_favorite(catalog_index, was_favorite);
        selection = old_selection;
        selected_status = "FAVORITES SAVE FAILED";
        if (left_shelf) {
            view = VIEW_FAVORITES;
            active_system = old_system;
            slot_settings_by_default = old_default;
            reset_selected_text_scroll();
            BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
            draw_interactive_screen();
        } else
            draw_favorite_change(help);
        log_text("favorite_toggle result=save-failed path=");
    } else if (result > 0) {
        selected_status = "FAVORITES SYNC FAILED";
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
        draw_status_update();
        log_text("favorite_toggle result=sync-failed path=");
    } else {
        log_text(was_favorite ? "favorite_toggle result=removed path="
                              : "favorite_toggle result=added path=");
    }
    log_text(catalog_entry_path(catalog_index));
    log_text("\n");
    preserve_early_handoff_state();
}

static int select_current(void) {
    int action = ACTION_NONE;
    int rendered = 0;
    int queued = 0;
    int replacement_confirmed =
        pending_replacement == PENDING_REPLACEMENT_CONFIRM;
    struct pending_launch_state replaced;
    u32 original_view = view;

    replaced.kind = PENDING_LAUNCH_NONE;
    replaced.index = 0U;
    replaced.active_index = 0U;
    if (!replacement_confirmed &&
        current_selection_would_replace_pending()) {
        begin_pending_replacement();
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
        draw_status_update();
        preserve_early_handoff_state();
        return ACTION_NONE;
    }
    if (replacement_confirmed) dismiss_pending_replacement();

    if (view == VIEW_MAIN) {
        if (selection == 0U) {
            view = VIEW_PLAY;
            selection = 0U;
            selected_status = "PLAY SYSTEMS READY";
        } else if (selection == 1U) {
            media_section = CATALOG_MEDIA_SECTION_LISTEN;
            view = VIEW_MEDIA_CATEGORIES;
            selection = 0U;
            selected_status = "AUDIO CATALOG READY FROM FIRMWARE";
        } else if (selection == 2U) {
            media_section = CATALOG_MEDIA_SECTION_READ;
            view = VIEW_MEDIA_CATEGORIES;
            selection = 0U;
            selected_status = "READING LIBRARY READY FROM FIRMWARE";
        } else if (selection == 3U) {
            media_section = CATALOG_MEDIA_SECTION_WATCH;
            view = VIEW_MEDIA_CATEGORIES;
            selection = 0U;
            selected_status = "VIDEO CATALOG READY FROM FIRMWARE";
        } else if (selection == 4U) {
            view = VIEW_TOOLS;
            selection = 0U;
            selected_status = "TOOLS READY";
        } else {
            view = VIEW_QUIT;
            selection = 0U;
            selected_status = "QUIT OPTIONS READY";
        }
    } else if (view == VIEW_PLAY) {
        if (selection == 0U) {
            view = VIEW_SYSTEMS;
            selection = 0U;
            selected_status = "CATALOG READY FROM FIRMWARE";
        } else if (selection == 1U) {
            view = VIEW_FAVORITES;
            selection = 0U;
            selected_status = favorites_loaded ? "FAVORITES READY" : "FAVORITES LOAD WITH STORAGE";
        }
    } else if (view == VIEW_TOOLS && selection < SLOT_TOOL_COUNT) {
        /* Only this launcher can acknowledge the moved storage mounts.
         * Keep it alive and accepting input until that handoff completes. */
        if (current_selection_matches_pending()) {
            visibly_cancel_pending_launch("user-cancel");
            BIRD_PROFILE_CANCEL_SELECTION();
            rendered = 1;
        } else if (STORAGE_ANCHOR_MARKER[0] && !storage_ready) {
            if (replacement_confirmed) replaced = pending_launch;
            queue_pending_launch(PENDING_LAUNCH_TOOL, selection, 0U);
            queued = 1;
        } else {
            if (pending_launch.kind != PENDING_LAUNCH_NONE) {
                visibly_cancel_pending_launch("replacement-confirmed");
                rendered = 1;
            }
            action = launch_tool(selection);
        }
    } else if (view == VIEW_QUIT || view == VIEW_TOOLS) {
        u32 quit = view == VIEW_TOOLS ? selection - SLOT_TOOL_COUNT : selection;
        if (pending_launch.kind != PENDING_LAUNCH_NONE) {
            visibly_cancel_pending_launch("terminal-action");
            BIRD_PROFILE_CANCEL_SELECTION();
            rendered = 1;
        }
        if (quit == 0U) {
            selected_status = "RELOADING LAUNCHER";
            action = ACTION_RELOAD;
        } else if (quit == 1U) {
            selected_status = "REBOOTING";
            action = ACTION_REBOOT;
        } else {
            selected_status = "SHUTTING DOWN";
            action = ACTION_SHUTDOWN;
        }
    } else if (view == VIEW_SYSTEMS) {
        active_system = selection;
        view = VIEW_GAMES;
        selection = 0U;
        selected_status = storage_ready ? "ROM STORAGE READY" : "CATALOG READY // ROMS MOUNTING";
    } else if (view == VIEW_GAMES || view == VIEW_FAVORITES) {
        u32 catalog_index = current_catalog_index();
        if (catalog_index < catalog.entry_count) {
            if (pending_launch_matches_game(catalog_index)) {
                visibly_cancel_pending_launch("user-cancel");
                BIRD_PROFILE_CANCEL_SELECTION();
                rendered = 1;
            } else if (storage_ready) {
                if (pending_launch.kind != PENDING_LAUNCH_NONE) {
                    visibly_cancel_pending_launch(
                        replacement_confirmed ? "replacement-confirmed"
                                              : "direct-selection");
                    rendered = 1;
                }
                action = launch_catalog_entry(catalog_index);
            } else {
                if (replacement_confirmed) replaced = pending_launch;
                queue_pending_launch(PENDING_LAUNCH_GAME, catalog_index, 0U);
                selected_status = "GAME QUEUED // STORAGE MOUNTING";
                queued = 1;
            }
        } else {
            selected_status = "NO GAME SELECTED";
        }
    } else if (view == VIEW_MEDIA_CATEGORIES) {
        if (selection < media_category_count()) {
            active_media_category = media_category_first() + selection;
            view = VIEW_MEDIA_ENTRIES;
            selection = 0U;
            selected_status = storage_ready ? "MEDIA STORAGE READY" : "CATALOG READY // MEDIA MOUNTING";
        } else {
            selected_status = empty_media_text();
        }
    } else if (view == VIEW_MEDIA_ENTRIES) {
        if (active_media_category < catalog.media_category_count &&
            selection <
                catalog_media_category_entry_count(active_media_category)) {
            if (pending_launch_matches_media(active_media_category,
                                             selection)) {
                visibly_cancel_pending_launch("user-cancel");
                BIRD_PROFILE_CANCEL_SELECTION();
                rendered = 1;
            } else if (storage_ready) {
                if (pending_launch.kind != PENDING_LAUNCH_NONE) {
                    visibly_cancel_pending_launch(
                        replacement_confirmed ? "replacement-confirmed"
                                              : "direct-selection");
                    rendered = 1;
                }
                action = launch_media_entry(active_media_category, selection);
            } else {
                if (replacement_confirmed) replaced = pending_launch;
                queue_pending_launch(PENDING_LAUNCH_MEDIA, selection,
                                     active_media_category);
                selected_status = "MEDIA QUEUED // STORAGE MOUNTING";
                queued = 1;
            }
        }
    }
    if (!rendered) {
        BIRD_PROFILE_RENDER(view != original_view
                                ? PROFILE_RENDER_VIEW_CHANGE
                                : PROFILE_RENDER_STATUS);
        if (view != original_view)
            draw_interactive_screen();
        else
            draw_status_update();
    }
    if (replaced.kind != PENDING_LAUNCH_NONE)
        log_pending_cancelled(&replaced, "replacement-confirmed");
    if (queued) log_pending_queued(&pending_launch);
    if (action == ACTION_NONE) preserve_early_handoff_state();
    return action;
}

static void reset_navigation_batch(struct navigation_batch *batch) {
    batch->old_selection = 0U;
    batch->old_first = 0U;
    batch->event_count = 0U;
    batch->record_count = 0U;
    batch->active = 0;
}

static void stage_selection_move(struct navigation_batch *batch,
                                 int direction, u32 steps) {
    u32 count = current_count();
    int cancel_help_was_visible = 0;
    if (pending_launch.kind == PENDING_LAUNCH_NONE)
        BIRD_PROFILE_CANCEL_SELECTION();
    else
        cancel_help_was_visible = current_selection_matches_pending();
    if (!count) return;
    if (!batch->active) {
        batch->old_selection = selection;
        batch->old_first = viewport_first(view, selection);
        batch->event_count = 0U;
        batch->record_count = 0U;
        batch->active = 1;
    }
    while (steps--) {
        if (direction < 0) selection = selection > 0U ? selection - 1U : count - 1U;
        if (direction > 0) selection = selection + 1U < count ? selection + 1U : 0U;
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE &&
        cancel_help_was_visible != current_selection_matches_pending())
        pending_render_invalid |= RENDER_INVALID_HELP;
    batch->event_count++;
    BIRD_PROFILE_NAVIGATION_EVENT();
    selected_status = "DIRECT EVDEV INPUT READY";
}

static void commit_navigation_batch(struct navigation_batch *batch) {
    if (!batch->active) return;
    reset_selected_text_scroll();
    BIRD_PROFILE_RENDER(batch->old_first != viewport_first(view, selection)
                            ? PROFILE_RENDER_VIEWPORT_CHANGE
                            : PROFILE_RENDER_SELECTION_MOVEMENT);
    draw_selection_update(batch->old_selection, batch->old_first);

    /* The queued identity is independent of the browsing selection. Publish
     * the movement first, then persist only that visible navigation state. */
    preserve_early_handoff_state();
    BIRD_PROFILE_NAVIGATION_BATCH();
    reset_navigation_batch(batch);
}

static void move_selection(int direction, u32 steps) {
    struct navigation_batch batch;
    reset_navigation_batch(&batch);
    stage_selection_move(&batch, direction, steps);
    commit_navigation_batch(&batch);
}

/* slot shelves. Shelf index catalog.system_count stands for Favorites, so
 * stepping right from the last system wraps through Favorites to the first. */
static int slot_shelf_usable(u32 shelf) {
    if (shelf == catalog.system_count) return favorites_loaded && favorite_count;
    return shelf < catalog.system_count && catalog_system_entry_count(shelf) != 0U;
}

static u32 slot_step_shelf(u32 shelf, int direction) {
    u32 n = catalog.system_count + 1U;
    u32 i;
    for (i = 0U; i < n; i++) {
        shelf = direction > 0 ? (shelf + 1U) % n : (shelf + n - 1U) % n;
        if (slot_shelf_usable(shelf)) return shelf;
    }
    return n;
}

static void slot_enter_shelf(u32 shelf) {
    if (shelf == catalog.system_count) {
        view = VIEW_FAVORITES;
    } else {
        view = VIEW_GAMES;
        active_system = shelf;
    }
    selection = 0U;
}

/* Settings shown only because no shelf had games yet (e.g. the built-in
 * catalogue is empty until the card's own catalogue is adopted). */

/* Any view slot does not draw becomes the first system shelf (Settings when
 * the card has no games at all). Favorites still loading stays put. */
static void slot_home(void) {
    u32 shelf;
    if (view == VIEW_TOOLS && !slot_settings_by_default) return;
    if (view == VIEW_GAMES && slot_shelf_usable(active_system)) return;
    if (view == VIEW_FAVORITES && (!favorites_loaded || favorite_count)) return;
    shelf = slot_step_shelf(catalog.system_count, 1);
    if (shelf > catalog.system_count) {
        if (view != VIEW_TOOLS) selection = 0U;
        view = VIEW_TOOLS;
        slot_settings_by_default = 1;
        return;
    }
    slot_settings_by_default = 0;
    slot_enter_shelf(shelf);
}

static void slot_show_view(void) {
    reset_selected_text_scroll();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
    draw_interactive_screen();
    preserve_early_handoff_state();
}

static void slot_switch_shelf(int direction) {
    u32 current = view == VIEW_FAVORITES ? catalog.system_count : active_system;
    u32 next = slot_step_shelf(current, direction);
    if (next > catalog.system_count || next == current) return;
    slot_enter_shelf(next);
    selected_status = "SHELF READY";
    slot_show_view();
}

static u32 slot_return_view = VIEW_MAIN;
static u32 slot_return_system;
static u32 slot_return_selection;

static void slot_open_settings(void) {
    slot_settings_by_default = 0;
    slot_return_view = view;
    slot_return_system = active_system;
    slot_return_selection = selection;
    view = VIEW_TOOLS;
    selection = 0U;
    selected_status = "SETTINGS READY";
    slot_show_view();
}

static void slot_close_settings(void) {
    view = slot_return_view == VIEW_TOOLS ? VIEW_MAIN : slot_return_view;
    active_system = slot_return_system;
    selection = slot_return_selection;
    slot_home();
    if (selection >= current_count()) selection = 0U;
    selected_status = "SHELF READY";
    slot_show_view();
}

static int handle_back(void) {
    if (pending_launch.kind == PENDING_LAUNCH_NONE)
        BIRD_PROFILE_CANCEL_SELECTION();
    if (view == VIEW_TOOLS) {
        slot_close_settings();
        return 0;
    }
    if (view == VIEW_GAMES || view == VIEW_FAVORITES) {
        /* The shelf is home: there is nothing behind it. */
        return ACTION_NONE;
    }
    if (view == VIEW_FAVORITES) {
        view = VIEW_PLAY;
        selection = 1U;
        selected_status = "PLAY SYSTEMS READY";
        BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
        draw_interactive_screen();
        preserve_early_handoff_state();
        return 0;
    }
    if (view == VIEW_GAMES) {
        view = VIEW_SYSTEMS;
        selection = active_system;
        selected_status = "CATALOG READY FROM FIRMWARE";
        BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
        draw_interactive_screen();
        preserve_early_handoff_state();
        return 0;
    }
    if (view == VIEW_SYSTEMS) {
        view = VIEW_PLAY;
        selection = 0U;
        selected_status = "PLAY SYSTEMS READY";
        BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
        draw_interactive_screen();
        preserve_early_handoff_state();
        return 0;
    }
    if (view == VIEW_PLAY) {
        view = VIEW_MAIN;
        selection = 0U;
        selected_status = "DIRECT FRAMEBUFFER READY";
        BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
        draw_interactive_screen();
        preserve_early_handoff_state();
        return 0;
    }
    if (view == VIEW_TOOLS) {
        view = VIEW_MAIN;
        selection = 4U;
        selected_status = "DIRECT FRAMEBUFFER READY";
        BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
        draw_interactive_screen();
        preserve_early_handoff_state();
        return 0;
    }
    if (view == VIEW_QUIT) {
        view = VIEW_MAIN;
        selection = 5U;
        selected_status = "DIRECT FRAMEBUFFER READY";
        BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
        draw_interactive_screen();
        preserve_early_handoff_state();
        return 0;
    }
    if (view == VIEW_MEDIA_ENTRIES) {
        view = VIEW_MEDIA_CATEGORIES;
        selection = active_media_category - media_category_first();
        selected_status = "MEDIA CATALOG READY FROM FIRMWARE";
        BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
        draw_interactive_screen();
        preserve_early_handoff_state();
        return 0;
    }
    if (view == VIEW_MEDIA_CATEGORIES) {
        view = VIEW_MAIN;
        selection = media_section == CATALOG_MEDIA_SECTION_LISTEN
                        ? 1U
                        : (media_section == CATALOG_MEDIA_SECTION_READ ? 2U : 3U);
        selected_status = "DIRECT FRAMEBUFFER READY";
        BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
        draw_interactive_screen();
        preserve_early_handoff_state();
        return 0;
    }
    if (view != VIEW_MAIN) return ACTION_NONE;
    selected_status = "DIRECT EVDEV INPUT READY";
    if (selection != 0U) {
        u32 old_selection = selection;
        selection = 0U;
        reset_selected_text_scroll();
        BIRD_PROFILE_RENDER(PROFILE_RENDER_SELECTION_MOVEMENT);
        draw_selection_update(old_selection, 0U);
    }
    preserve_early_handoff_state();
    return ACTION_NONE;
}

static void reset_input_latches(void) {
    axis_x = 0;
    axis_y = 0;
}

static void abandon_input(void) {
    reset_input_latches();
    if (input_fd >= 0) sys_close(input_fd);
    input_fd = -1;
}

static int update_axis_latch(int *latch, int value) {
    int next = value < 0 ? -1 : (value > 0 ? 1 : 0);
    int direction = next && !*latch ? next : 0;
    *latch = next;
    return direction;
}

static int decode_navigation_event(const struct input_event *event,
                                   int *direction, u32 *steps) {
    *direction = 0;
    *steps = 0U;
    if (event->type == EV_KEY && event->value == 1) {
        u16 page_up_button = h700_input ? H700_BTN_TL : MUOS_BTN_TL;
        u16 page_down_button = h700_input ? H700_BTN_TR : MUOS_BTN_TR;

        if (h700_input && (view == VIEW_GAMES || view == VIEW_FAVORITES) &&
            (event->code == H700_BTN_TL || event->code == H700_BTN_TR))
            return NAVIGATION_EVENT_NONE; /* slot: L/R switch shelves */
        if (h700_input && (event->code == BTN_DPAD_UP ||
                           event->code == BTN_DPAD_LEFT)) {
            *direction = -1;
            *steps = 1U;
            return NAVIGATION_EVENT_MOVEMENT;
        }
        if (h700_input && (event->code == BTN_DPAD_DOWN ||
                           event->code == BTN_DPAD_RIGHT)) {
            *direction = 1;
            *steps = 1U;
            return NAVIGATION_EVENT_MOVEMENT;
        }
        if ((view == VIEW_SYSTEMS || view == VIEW_GAMES || view == VIEW_FAVORITES ||
             view == VIEW_MEDIA_CATEGORIES || view == VIEW_MEDIA_ENTRIES) &&
            event->code == page_up_button) {
            *direction = -1;
            *steps = view == VIEW_SYSTEMS || view == VIEW_MEDIA_CATEGORIES
                         ? SYSTEM_ROWS : GAME_ROWS;
            return NAVIGATION_EVENT_MOVEMENT;
        }
        if ((view == VIEW_SYSTEMS || view == VIEW_GAMES || view == VIEW_FAVORITES ||
             view == VIEW_MEDIA_CATEGORIES || view == VIEW_MEDIA_ENTRIES) &&
            event->code == page_down_button) {
            *direction = 1;
            *steps = view == VIEW_SYSTEMS || view == VIEW_MEDIA_CATEGORIES
                         ? SYSTEM_ROWS : GAME_ROWS;
            return NAVIGATION_EVENT_MOVEMENT;
        }
    }

    if (event->type == EV_ABS) {
        if (event->code == ABS_HAT0X) {
            *direction = update_axis_latch(&axis_x, event->value);
            *steps = *direction ? 1U : 0U;
            return *direction ? NAVIGATION_EVENT_MOVEMENT
                              : NAVIGATION_EVENT_CONSUMED;
        }
        if (event->code == ABS_HAT0Y) {
            *direction = update_axis_latch(&axis_y, event->value);
            *steps = *direction ? 1U : 0U;
            return *direction ? NAVIGATION_EVENT_MOVEMENT
                              : NAVIGATION_EVENT_CONSUMED;
        }
    }
    return NAVIGATION_EVENT_NONE;
}

static int input_event_is_action_boundary(const struct input_event *event) {
    u16 select_button;
    u16 back_button;
    u16 favorite_button;
    if (event->type != EV_KEY || event->value != 1) return 0;
    select_button = h700_input ? BTN_EAST : BTN_SOUTH;
    back_button = h700_input ? BTN_SOUTH : BTN_EAST;
    favorite_button = h700_input ? BTN_NORTH : BUTTON_Y;
    if (event->code == select_button || event->code == back_button)
        return 1;
    if (h700_input && (event->code == BTN_START || event->code == BTN_MODE))
        return 1;
    return (view == VIEW_GAMES || view == VIEW_FAVORITES) &&
           (event->code == favorite_button ||
            (h700_input && (event->code == H700_BTN_TL || event->code == H700_BTN_TR)));
}

#ifdef BIRD_PROFILE
static int bird_profile_event_may_start(const struct input_event *event) {
    if (event->type == EV_KEY && event->value == 1) return 1;
    return event->type == EV_ABS &&
           (event->code == ABS_HAT0X || event->code == ABS_HAT0Y);
}
#endif

static int handle_event(const struct input_event *event) {
    int direction;
    u32 steps;
    int navigation = decode_navigation_event(event, &direction, &steps);
    if (navigation == NAVIGATION_EVENT_MOVEMENT) {
        if (pending_replacement == PENDING_REPLACEMENT_CONFIRM)
            dismiss_pending_replacement();
        move_selection(direction, steps);
        return 0;
    }
    if (navigation == NAVIGATION_EVENT_CONSUMED) return 0;

    if (event->type == EV_KEY && event->value == 1) {
        u16 select_button = h700_input ? BTN_EAST : BTN_SOUTH;
        u16 back_button = h700_input ? BTN_SOUTH : BTN_EAST;
        u16 favorite_button = h700_input ? BTN_NORTH : BUTTON_Y;

        if (event->code == select_button) {
#ifdef BIRD_PROFILE
            int action;
            if (pending_launch.kind == PENDING_LAUNCH_NONE ||
                pending_replacement == PENDING_REPLACEMENT_CONFIRM)
                BIRD_PROFILE_MARK_SELECTION();
            action = select_current();
            if (action == ACTION_NONE &&
                pending_launch.kind == PENDING_LAUNCH_NONE)
                BIRD_PROFILE_CANCEL_SELECTION();
            return action;
#else
            return select_current();
#endif
        }
        if (event->code == back_button) {
            if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
                dismiss_pending_replacement();
                BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
                draw_status_update();
                preserve_early_handoff_state();
                return ACTION_NONE;
            }
            return handle_back();
        }
        if (pending_replacement == PENDING_REPLACEMENT_CONFIRM)
            return ACTION_NONE;
        if ((view == VIEW_GAMES || view == VIEW_FAVORITES) &&
            event->code == favorite_button) {
            toggle_current_favorite();
            return 0;
        }
        if (h700_input && (view == VIEW_GAMES || view == VIEW_FAVORITES) &&
            (event->code == H700_BTN_TL || event->code == H700_BTN_TR)) {
            slot_switch_shelf(event->code == H700_BTN_TR ? 1 : -1);
            return 0;
        }
        if (h700_input && (event->code == BTN_START || event->code == BTN_MODE)) {
            if (view == VIEW_TOOLS)
                slot_close_settings();
            else
                slot_open_settings();
            return 0;
        }
    }
    return 0;
}

static void finish_navigation_batch(struct navigation_batch *batch) {
    if (!batch->active) return;
    commit_navigation_batch(batch);
    BIRD_PROFILE_FINISH_EVENT();
}

static int handle_batched_input_event(struct navigation_batch *batch,
                                      const struct input_event *event) {
#ifdef BIRD_PROFILE
    struct bird_profile_event_start input_start;
    int input_start_captured = 0;
#endif
    int direction;
    u32 steps;
    int navigation;

#ifdef BIRD_PROFILE
    if ((!batch->active && bird_profile_event_may_start(event)) ||
        (batch->active && input_event_is_action_boundary(event))) {
        /* Preserve both time and workload baselines across an older batch
         * flush. Coalesced records reuse the existing batch start. */
        bird_profile_capture_event_start(&input_start);
        input_start_captured = 1;
    }
#endif
    navigation = decode_navigation_event(event, &direction, &steps);

    if (navigation == NAVIGATION_EVENT_MOVEMENT) {
        if (pending_replacement == PENDING_REPLACEMENT_CONFIRM)
            dismiss_pending_replacement();
        if (!batch->active) {
#ifdef BIRD_PROFILE
            if (input_start_captured)
                bird_profile_begin_event_from_start(&input_start);
#endif
        }
        stage_selection_move(batch, direction, steps);
        if (!batch->active) {
            BIRD_PROFILE_FINISH_EVENT();
        } else {
            batch->record_count++;
        }
        if (batch->active &&
            (batch->event_count >= NAVIGATION_BATCH_MAX_EVENTS ||
             batch->record_count >= NAVIGATION_BATCH_MAX_RECORDS))
            finish_navigation_batch(batch);
        return ACTION_NONE;
    }
    if (navigation == NAVIGATION_EVENT_CONSUMED) {
        if (batch->active) {
            batch->record_count++;
            if (batch->record_count >= NAVIGATION_BATCH_MAX_RECORDS)
                finish_navigation_batch(batch);
        }
        return ACTION_NONE;
    }

    if (input_event_is_action_boundary(event)) {
        finish_navigation_batch(batch);
#ifdef BIRD_PROFILE
        if (input_start_captured)
            bird_profile_begin_event_from_start(&input_start);
#endif
        navigation = handle_event(event);
        BIRD_PROFILE_FINISH_EVENT();
        return navigation;
    }
    if (batch->active) {
        batch->record_count++;
        if (batch->record_count >= NAVIGATION_BATCH_MAX_RECORDS)
            finish_navigation_batch(batch);
    }
    return ACTION_NONE;
}

static void receive_storage_handoff_signal(void) {
    if (storage_handoff_signaled || storage_ready) return;
    storage_handoff_signaled = 1;
#ifdef BIRD_PROFILE
    bird_profile_storage_signal_received();
#endif
    probe_storage();
}

/* Runtime card catalogue -------------------------------------------------
 *
 * Fixed little-endian layout written by generate-launcher-catalog.py (see its
 * render_binary). Every table offset follows from the header counts, so there
 * is nothing to parse: one read, one bounds pass, then a pointer swap. */
struct catalog_file_header {
    u8 magic[8];
    u32 version;
    u32 header_bytes;
    u32 file_bytes;
    u32 system_count;
    u32 entry_count;
    u32 media_category_count;
    u32 media_entry_count;
    u32 pool_bytes;
    u32 listen_first;
    u32 listen_count;
    u32 read_first;
    u32 read_count;
    u32 watch_first;
    u32 watch_count;
    u64 id_a;
    u64 id_b;
    u8 reserved[48];
};

typedef char catalog_file_header_size_check
    [sizeof(struct catalog_file_header) == CATALOG_BINARY_HEADER_BYTES ? 1 : -1];

#define CATALOG_LOAD_MISSING 0U
#define CATALOG_LOAD_SAME 1U
#define CATALOG_LOAD_ADOPTED 2U
#define CATALOG_LOAD_INVALID 3U

/* Untouched bss pages cost nothing; only the card catalogue's own bytes are
 * ever faulted in, and only when it differs from the compiled catalogue. */
static u64 catalog_runtime_storage[CATALOG_BINARY_MAX_BYTES / 8U];
static int catalog_runtime_active;
static int catalog_load_attempted;
static u32 catalog_load_result = CATALOG_LOAD_MISSING;

struct catalog_layout_cursor {
    const u8 *base;
    u64 offset;
    u64 limit;
    int failed;
};

static __attribute__((noinline, minsize)) const u8 *catalog_layout_take(struct catalog_layout_cursor *cursor,
                                     u64 bytes) {
    const u8 *result;
    if (cursor->failed || bytes > cursor->limit - cursor->offset) {
        cursor->failed = 1;
        return 0;
    }
    result = cursor->base + cursor->offset;
    cursor->offset += (bytes + 3U) & ~3UL;
    if (cursor->offset > cursor->limit) cursor->offset = cursor->limit;
    return result;
}

static __attribute__((noinline, minsize)) int catalog_offsets_valid(const u32 *offsets, u32 count, u32 pool_bytes) {
    u32 index;
    for (index = 0U; index < count; index++)
        if (offsets[index] >= pool_bytes) return 0;
    return 1;
}

static __attribute__((noinline, minsize)) int catalog_build_runtime_view(const u8 *data, u64 file_bytes,
                                      struct catalog_view *view) {
    const struct catalog_file_header *header =
        (const struct catalog_file_header *)data;
    struct catalog_layout_cursor cursor;
    u32 S = header->system_count;
    u32 E = header->entry_count;
    u32 C = header->media_category_count;
    u32 M = header->media_entry_count;
    u32 P = header->pool_bytes;
    u32 index;
    u32 running;

    if (S > CATALOG_SYSTEM_CAPACITY || E > CATALOG_ENTRY_CAPACITY ||
        C > CATALOG_MEDIA_CATEGORY_CAPACITY || M > CATALOG_MEDIA_ENTRY_CAPACITY ||
        !P)
        return 0;
    cursor.base = data;
    cursor.offset = CATALOG_BINARY_HEADER_BYTES;
    cursor.limit = file_bytes;
    cursor.failed = 0;
    view->system_name_offsets = (const u32 *)catalog_layout_take(&cursor, 4UL * S);
    view->system_core_offsets = (const u32 *)catalog_layout_take(&cursor, 4UL * S);
    view->system_firsts = (const u32 *)catalog_layout_take(&cursor, 4UL * S);
    view->system_counts = (const u32 *)catalog_layout_take(&cursor, 4UL * S);
    view->system_launch_kinds = catalog_layout_take(&cursor, S);
    view->entry_name_offsets = (const u32 *)catalog_layout_take(&cursor, 4UL * E);
    view->entry_path_offsets = (const u32 *)catalog_layout_take(&cursor, 4UL * E);
    view->entry_systems = catalog_layout_take(&cursor, E);
    view->entry_path_order_xor = (const u16 *)catalog_layout_take(&cursor, 2UL * E);
    view->media_category_name_offsets =
        (const u32 *)catalog_layout_take(&cursor, 4UL * C);
    view->media_category_core_offsets =
        (const u32 *)catalog_layout_take(&cursor, 4UL * C);
    view->media_category_firsts = (const u32 *)catalog_layout_take(&cursor, 4UL * C);
    view->media_category_counts = (const u32 *)catalog_layout_take(&cursor, 4UL * C);
    view->media_category_sections = catalog_layout_take(&cursor, C);
    view->media_category_launch_kinds = catalog_layout_take(&cursor, C);
    view->media_entry_name_offsets =
        (const u32 *)catalog_layout_take(&cursor, 4UL * M);
    view->media_entry_path_offsets =
        (const u32 *)catalog_layout_take(&cursor, 4UL * M);
    view->media_entry_categories = catalog_layout_take(&cursor, M);
    if (cursor.failed || file_bytes - cursor.offset != P) return 0;
    view->pool = (const char *)(data + cursor.offset);
    if (view->pool[P - 1U]) return 0;

    /* One bounds pass. After it, every accessor result is a NUL-terminated
     * string inside the pool and every index is inside its table. */
    if (!catalog_offsets_valid(view->system_name_offsets, S, P) ||
        !catalog_offsets_valid(view->system_core_offsets, S, P) ||
        !catalog_offsets_valid(view->entry_name_offsets, E, P) ||
        !catalog_offsets_valid(view->entry_path_offsets, E, P) ||
        !catalog_offsets_valid(view->media_category_name_offsets, C, P) ||
        !catalog_offsets_valid(view->media_category_core_offsets, C, P) ||
        !catalog_offsets_valid(view->media_entry_name_offsets, M, P) ||
        !catalog_offsets_valid(view->media_entry_path_offsets, M, P))
        return 0;
    running = 0U;
    for (index = 0U; index < S; index++) {
        if (view->system_firsts[index] != running ||
            view->system_counts[index] > E - running ||
            view->system_launch_kinds[index] < CATALOG_LAUNCH_RETROARCH ||
            view->system_launch_kinds[index] > CATALOG_LAUNCH_OPENBOR)
            return 0;
        running += view->system_counts[index];
    }
    if (running != E) return 0;
    for (index = 0U; index < E; index++) {
        if (view->entry_systems[index] >= S ||
            ((u32)view->entry_path_order_xor[index] ^ index) >= E)
            return 0;
    }
    running = 0U;
    for (index = 0U; index < C; index++) {
        if (view->media_category_firsts[index] != running ||
            view->media_category_counts[index] > M - running ||
            view->media_category_sections[index] < CATALOG_MEDIA_SECTION_LISTEN ||
            view->media_category_sections[index] > CATALOG_MEDIA_SECTION_WATCH ||
            view->media_category_launch_kinds[index] < CATALOG_LAUNCH_MPV ||
            view->media_category_launch_kinds[index] > CATALOG_LAUNCH_KOREADER)
            return 0;
        running += view->media_category_counts[index];
    }
    if (running != M) return 0;
    for (index = 0U; index < M; index++)
        if (view->media_entry_categories[index] >= C) return 0;
    if (header->listen_first > C || header->listen_count > C - header->listen_first ||
        header->read_first > C || header->read_count > C - header->read_first ||
        header->watch_first > C || header->watch_count > C - header->watch_first)
        return 0;
    for (index = 0U; index < header->listen_count; index++)
        if (view->media_category_sections[header->listen_first + index] !=
            CATALOG_MEDIA_SECTION_LISTEN) return 0;
    for (index = 0U; index < header->read_count; index++)
        if (view->media_category_sections[header->read_first + index] !=
            CATALOG_MEDIA_SECTION_READ) return 0;
    for (index = 0U; index < header->watch_count; index++)
        if (view->media_category_sections[header->watch_first + index] !=
            CATALOG_MEDIA_SECTION_WATCH) return 0;

    view->pool_bytes = P;
    view->system_count = S;
    view->entry_count = E;
    view->media_category_count = C;
    view->media_entry_count = M;
    view->listen_first = header->listen_first;
    view->listen_count = header->listen_count;
    view->read_first = header->read_first;
    view->read_count = header->read_count;
    view->watch_first = header->watch_first;
    view->watch_count = header->watch_count;
    view->id_a = header->id_a;
    view->id_b = header->id_b;
    return 1;
}

typedef char catalog_view_word_check
    [sizeof(struct catalog_view) % 8U == 0U ? 1 : -1];

/* Word copy: freestanding builds have no memcpy for struct assignment. */
static void catalog_set_view(const struct catalog_view *view) {
    const u64 *source = (const u64 *)view;
    volatile u64 *target = (volatile u64 *)&catalog;
    u32 index;
    for (index = 0U; index < sizeof(struct catalog_view) / 8U; index++)
        target[index] = source[index];
}

static __attribute__((noinline, minsize)) int catalog_header_magic_valid(const struct catalog_file_header *header) {
    static const u8 magic[8] = { 'B', 'I', 'R', 'D', 'C', 'A', 'T', 0 };
    u32 index;
    for (index = 0U; index < 8U; index++)
        if (header->magic[index] != magic[index]) return 0;
    return header->version == CATALOG_BINARY_VERSION &&
           header->header_bytes == CATALOG_BINARY_HEADER_BYTES;
}

static __attribute__((noinline, minsize)) void log_catalog_load(const char *result, u64 bytes) {
    log_text("catalog_load boot_ms=");
    log_number(boot_ms());
    log_text(" result=");
    log_text(result);
    log_text(" bytes=");
    log_number(bytes);
    log_text(" entries=");
    log_number(catalog.entry_count);
    log_text(" media=");
    log_number(catalog.media_entry_count);
    log_text("\n");
}

/* Read the card catalogue once per process, while the compiled tables are
 * still active (the runtime buffer is never overwritten while in use). The
 * common case, a card whose catalogue matches the compiled one, costs one
 * open and one 128-byte read. */
static __attribute__((noinline, minsize)) u32 catalog_load_runtime_once(void) {
    struct catalog_file_header *header =
        (struct catalog_file_header *)catalog_runtime_storage;
    struct catalog_view view;
    u8 *data = (u8 *)catalog_runtime_storage;
    u64 received;
    long fd;
    long count;
    u8 extra;

    if (catalog_load_attempted) return catalog_load_result;
    catalog_load_attempted = 1;
    fd = fixed_open(LIBRARY_CATALOG_PATH, O_RDONLY);
    if (fd < 0) {
        catalog_load_result = CATALOG_LOAD_MISSING;
        log_catalog_load("missing", 0U);
        return catalog_load_result;
    }
    count = sys_read((int)fd, header, CATALOG_BINARY_HEADER_BYTES);
    if (count != (long)CATALOG_BINARY_HEADER_BYTES ||
        !catalog_header_magic_valid(header)) {
        sys_close((int)fd);
        catalog_load_result = CATALOG_LOAD_INVALID;
        log_catalog_load("invalid-header", (u64)(count < 0 ? 0 : count));
        return catalog_load_result;
    }
    if (header->id_a == catalog_embedded.id_a &&
        header->id_b == catalog_embedded.id_b) {
        sys_close((int)fd);
        catalog_load_result = CATALOG_LOAD_SAME;
        log_catalog_load("compiled", CATALOG_BINARY_HEADER_BYTES);
        return catalog_load_result;
    }
    if (header->file_bytes < CATALOG_BINARY_HEADER_BYTES ||
        header->file_bytes > CATALOG_BINARY_MAX_BYTES) {
        sys_close((int)fd);
        catalog_load_result = CATALOG_LOAD_INVALID;
        log_catalog_load("invalid-size", header->file_bytes);
        return catalog_load_result;
    }
    received = CATALOG_BINARY_HEADER_BYTES;
    while (received < header->file_bytes) {
        count = sys_read((int)fd, data + received, header->file_bytes - received);
        if (count <= 0) break;
        received += (u64)count;
    }
    /* A longer file than its header claims is a torn or foreign write. */
    count = received == header->file_bytes ? sys_read((int)fd, &extra, 1U) : 0;
    sys_close((int)fd);
    if (received != header->file_bytes || count != 0 ||
        !catalog_build_runtime_view(data, received, &view)) {
        catalog_load_result = CATALOG_LOAD_INVALID;
        log_catalog_load("invalid", received);
        return catalog_load_result;
    }
    catalog_set_view(&view);
    catalog_runtime_active = 1;
    catalog_load_result = CATALOG_LOAD_ADOPTED;
    log_catalog_load("card", received);
    return catalog_load_result;
}

static __attribute__((noinline, minsize)) u32 find_system_by_name(const char *name) {
    u32 index;
    for (index = 0U; index < catalog.system_count; index++) {
        const char *candidate = catalog_system_name(index);
        const char *left = name;
        while (*left && *left == *candidate) { left++; candidate++; }
        if (*left == *candidate) return index;
    }
    return catalog.system_count;
}

static __attribute__((noinline, minsize)) u32 find_media_category_by_name(u32 section, const char *name) {
    u32 index;
    for (index = 0U; index < catalog.media_category_count; index++) {
        const char *candidate = catalog_media_category_name(index);
        const char *left = name;
        if (catalog_media_category_section(index) != section) continue;
        while (*left && *left == *candidate) { left++; candidate++; }
        if (*left == *candidate) return index;
    }
    return catalog.media_category_count;
}

/* The previous tables are immutable. Only a different card needs a lookup.
 * An identical path under a different provider cannot inherit consent. */
static u32 remap_game(u32 old) {
    const struct catalog_view *c = &catalog_embedded;
    if (old < c->entry_count) {
        const char *path = c->pool + c->entry_path_offsets[old];
        u32 match = catalog_find_entry_by_path(path, string_length(path));
        if (match < catalog.entry_count) {
            u32 from = c->entry_systems[old], to = catalog_entry_system(match);
            if (c->system_launch_kinds[from] == catalog_system_launch_kind(to) &&
                string_equal(c->pool + c->system_core_offsets[from], catalog_system_core(to)))
                return match;
        }
    }
    return catalog.entry_count;
}

static u32 remap_media(u32 category, u32 row) {
    const struct catalog_view *c = &catalog_embedded;
    if (category < c->media_category_count && row < c->media_category_counts[category]) {
        u32 old = c->media_category_firsts[category] + row;
        const char *path = c->pool + c->media_entry_path_offsets[old];
        for (u32 i = 0; i < catalog.media_entry_count; i++) {
            u32 to = catalog_media_entry_category(i);
            if (c->media_category_sections[category] == catalog_media_category_section(to) &&
                string_equal(path, catalog_media_entry_path(i)) &&
                c->media_category_launch_kinds[category] == catalog_media_category_launch_kind(to) &&
                string_equal(c->pool + c->media_category_core_offsets[category],
                             catalog_media_category_core(to)))
                return i;
        }
    }
    return catalog.media_entry_count;
}

static __attribute__((noinline, minsize)) void adopt_card_catalog_after_storage(void) {
    const struct catalog_view *c = &catalog_embedded;
    int retained = 0;
    if (catalog_runtime_active || catalog_load_runtime_once() != CATALOG_LOAD_ADOPTED) return;

    if (pending_launch.kind == PENDING_LAUNCH_GAME ||
        pending_launch.kind == PENDING_LAUNCH_MEDIA) {
        int game = pending_launch.kind == PENDING_LAUNCH_GAME;
        u32 found = game ? remap_game(pending_launch.index) :
            remap_media(pending_launch.active_index, pending_launch.index);
        if (found == (game ? catalog.entry_count : catalog.media_entry_count)) {
            /* Old indexes cannot be queried against the new tables. */
            struct pending_launch_state cancelled = pending_launch;
            pending_launch.kind = PENDING_LAUNCH_NONE;
            pending_launch.index = pending_launch.active_index = 0;
            pending_replacement = PENDING_REPLACEMENT_NONE;
            pending_render_invalid |= RENDER_INVALID_PENDING_STATUS | RENDER_INVALID_HELP;
            log_pending_cancelled(&cancelled, "catalog-changed");
        } else if (game) {
            pending_launch.index = found;
        } else {
            pending_launch.active_index = catalog_media_entry_category(found);
            pending_launch.index = found - catalog_media_category_first(pending_launch.active_index);
        }
    }

    if (view == VIEW_GAMES || view == VIEW_SYSTEMS) {
        u32 old = view == VIEW_GAMES ? active_system : selection;
        if (old < c->system_count) {
            u32 system = find_system_by_name(c->pool + c->system_name_offsets[old]);
            if (view == VIEW_SYSTEMS) {
                if (system < catalog.system_count) selection = system;
            } else {
                u32 match = selection < c->system_counts[old] ?
                    remap_game(c->system_firsts[old] + selection) : catalog.entry_count;
                if (match < catalog.entry_count) {
                    system = catalog_entry_system(match);
                    selection = match - catalog_system_first(system);
                    retained = 1;
                }
                if (system >= catalog.system_count) {
                    view = VIEW_SYSTEMS;
                    selection = system = 0;
                }
                active_system = system;
            }
        }
    } else if (view == VIEW_MEDIA_ENTRIES || view == VIEW_MEDIA_CATEGORIES) {
        u32 first = media_section == CATALOG_MEDIA_SECTION_LISTEN ? c->listen_first :
                    media_section == CATALOG_MEDIA_SECTION_READ ? c->read_first : c->watch_first;
        u32 old = view == VIEW_MEDIA_ENTRIES ? active_media_category : first + selection;
        if (old < c->media_category_count) {
            u32 category = find_media_category_by_name(media_section,
                c->pool + c->media_category_name_offsets[old]);
            if (view == VIEW_MEDIA_CATEGORIES) {
                if (category < catalog.media_category_count) selection = category - media_category_first();
            } else {
                u32 match = remap_media(old, selection);
                if (match < catalog.media_entry_count) {
                    category = catalog_media_entry_category(match);
                    selection = match - catalog_media_category_first(category);
                    retained = 1;
                }
                if (category >= catalog.media_category_count) {
                    view = VIEW_MEDIA_CATEGORIES;
                    selection = category = 0;
                }
                active_media_category = category;
            }
        }
    }
    if (!retained) dismiss_pending_replacement();
    slot_home();
    if (view == VIEW_SYSTEMS || view == VIEW_GAMES ||
        view == VIEW_MEDIA_CATEGORIES || view == VIEW_MEDIA_ENTRIES) {
        u32 count = current_count();
        if (selection >= count) selection = count ? count - 1U : 0U;
        /* The rows on screen came from the other catalogue. */
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
        draw_screen();
    } else if (pending_launch.kind == PENDING_LAUNCH_NONE &&
               (pending_render_invalid & RENDER_INVALID_PENDING_STATUS)) {
        draw_status_update();
    }
}

static void probe_storage(void) {
    long fd;
    u64 now;
#ifdef BIRD_PROFILE
    long storage_result;
    long config_result;
#endif
    if (storage_ready || storage_probe_attempted) return;
    if (STORAGE_READY_SIGNAL[0] && !storage_handoff_signaled) return;
    storage_probe_attempted = 1;
    now = boot_ms();
#ifdef BIRD_PROFILE
    if (bird_profile_storage_signal_seen)
        bird_profile_storage_after_signal_attempt++;
#endif
    /*
     * An initramfs-owned Bird must retain both directory descriptors before
     * the special-mount handoff and switch_root. The marker is the bounded
     * readiness acknowledgement consumed by bird-early.sh; it never makes the
     * already-interactive menu wait for storage. The readiness edge orders one
     * exact /sysroot acquisition after prepare_sysroot; a normal root process
     * makes one acquisition from the already-mounted live tree.
     */
    close_storage_anchors();
    acquire_storage_anchors_once();
#ifdef BIRD_PROFILE
    storage_result = STORAGE_READY_SIGNAL[0]
                         ? bird_profile_storage_sysroot_result
                         : bird_profile_storage_live_result;
    config_result = STORAGE_READY_SIGNAL[0]
                        ? bird_profile_config_sysroot_result
                        : bird_profile_config_live_result;
#endif
    if (storage_dir_fd < 0) {
#ifdef BIRD_PROFILE
        bird_profile_storage_probe_failed(
            PROFILE_STORAGE_STAGE_STORAGE_DIR,
            storage_result, now);
#endif
        return;
    }
    if (config_dir_fd < 0) {
#ifdef BIRD_PROFILE
        bird_profile_storage_probe_failed(
            PROFILE_STORAGE_STAGE_CONFIG_DIR,
            config_result, now);
#endif
        return;
    }
    fd = fixed_open(ROM_ROOT, O_RDONLY | O_NONBLOCK);
    if (fd < 0) {
#ifdef BIRD_PROFILE
        bird_profile_storage_probe_failed(PROFILE_STORAGE_STAGE_ROM_ROOT,
                                          fd, now);
#endif
        return;
    }
    sys_close((int)fd);
    if (STORAGE_ANCHOR_MARKER[0]) {
        fd = fixed_create(STORAGE_ANCHOR_MARKER,
                          O_WRONLY | O_CREAT | O_TRUNC, 0600);
        if (fd < 0) {
#ifdef BIRD_PROFILE
            bird_profile_storage_probe_failed(PROFILE_STORAGE_STAGE_MARKER,
                                              fd, now);
#endif
            return;
        }
        long written = sys_write((int)fd, "ready\n", 6U);
        sys_close((int)fd);
        /* root-ready tests -s. A failed write leaves the watchdog armed. */
        if (written <= 0) {
#ifdef BIRD_PROFILE
            bird_profile_storage_probe_failed(PROFILE_STORAGE_STAGE_MARKER,
                                              written, now);
#endif
            return;
        }
        log_text("storage_anchor_ready boot_ms=");
        log_number(now);
        log_text("\n");
    }
#ifdef BIRD_PROFILE
    bird_profile_storage_probe_ready(now);
#endif
    storage_ready = 1;
    storage_signal_disabled = 1;
    if (storage_signal_fd >= 0) {
        sys_close(storage_signal_fd);
        storage_signal_fd = -1;
    }
    log_text("storage_ready boot_ms=");
    log_number(now);
    log_text(" path=" ROM_ROOT " ui_redraw=");
    log_text(view == VIEW_FAVORITES ? "favorites" : "deferred");
    log_text("\n");
    adopt_card_catalog_after_storage();
    if (cart_view(view) && !cart_screen_shown && cart_pack_open(1)) {
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
        draw_screen();
    } else if (cart_pack_state > 0 && !cart_labels_tried) {
        /* Boot pack shelf already up: label images arrive with storage.
         * Repaint only the carts, never the whole frame. */
        cart_labels_when_storage(1);
        if (cart_labels && cart_screen_shown == CART_SCREEN_SHELF && view != VIEW_TOOLS) {
            cart_draw_overlay();
            framebuffer_barrier();
        }
    }
}

static void load_favorites_and_update_view(void) {
    int was_loaded;
    if (!storage_ready || favorites_loaded) return;
    was_loaded = favorites_loaded;
    load_favorites();
    if (!was_loaded && favorites_loaded && view == VIEW_FAVORITES && !favorite_count) {
        slot_home();
        BIRD_PROFILE_RENDER(PROFILE_RENDER_FAVORITES_COMPLETION);
        draw_interactive_screen();
        return;
    }
    if (!was_loaded && favorites_loaded && view == VIEW_FAVORITES) {
        if (!favorite_count)
            selection = 0U;
        else if (selection >= favorite_count)
            selection = favorite_count - 1U;
        BIRD_PROFILE_RENDER(PROFILE_RENDER_FAVORITES_COMPLETION);
        draw_content_and_status_update();
    }
}

static void set_input_path(int index) {
    static const char prefix[] = "/dev/input/event";
    int position = 0;
    while (prefix[position]) {
        input_path[position] = prefix[position];
        position++;
    }
    if (index >= 10) input_path[position++] = (char)('0' + index / 10);
    input_path[position++] = (char)('0' + index % 10);
    input_path[position] = 0;
}

static int fixed_input_scan_index(int order) {
    int index;
    if (!order) return PREFERRED_INPUT_EVENT;
    index = order - 1;
    return index >= PREFERRED_INPUT_EVENT ? index + 1 : index;
}

static int input_words_equal(const u64 *left, const u64 *right, u32 count) {
    u32 index;

    for (index = 0U; index < count; index++) {
        if (left[index] != right[index]) return 0;
    }
    return 1;
}

static int h700_input_contract_matches(int fd) {
    static const u64 expected_key[BIRD_DEVICE_INPUT_KEY_BITMAP_WORD_COUNT] =
        BIRD_DEVICE_INPUT_KEY_BITMAP_WORDS;
    static const u64 expected_ff[BIRD_DEVICE_INPUT_FF_BITMAP_WORD_COUNT] =
        BIRD_DEVICE_INPUT_FF_BITMAP_WORDS;
    struct input_id id;
    u64 event_bits = 0U;
    u64 key_bits[BIRD_DEVICE_INPUT_KEY_BITMAP_WORD_COUNT] = {0U};
    u64 absolute_bits = 0U;
    u64 force_feedback_bits[BIRD_DEVICE_INPUT_FF_BITMAP_WORD_COUNT] = {0U};

    if (sys_ioctl(fd, EVIOCGID, &id) < 0 ||
        sys_ioctl(fd, EVIOCGBIT_EV, &event_bits) < 0 ||
        sys_ioctl(fd, EVIOCGBIT_KEY, key_bits) < 0 ||
        sys_ioctl(fd, EVIOCGBIT_ABS, &absolute_bits) < 0 ||
        sys_ioctl(fd, EVIOCGBIT_FF, force_feedback_bits) < 0)
        return 0;
    return id.bus == BIRD_DEVICE_INPUT_BUS &&
           id.vendor == BIRD_DEVICE_INPUT_VENDOR &&
           id.product == BIRD_DEVICE_INPUT_PRODUCT &&
           id.version == BIRD_DEVICE_INPUT_VERSION &&
           event_bits == BIRD_DEVICE_INPUT_EV_BITMAP &&
           input_words_equal(key_bits, expected_key,
                             BIRD_DEVICE_INPUT_KEY_BITMAP_WORD_COUNT) &&
           absolute_bits == BIRD_DEVICE_INPUT_ABS_BITMAP &&
           input_words_equal(force_feedback_bits, expected_ff,
                             BIRD_DEVICE_INPUT_FF_BITMAP_WORD_COUNT);
}

struct input_mask {
    u32 type;
    u32 codes_size;
    u64 codes;
};

/* The menu uses buttons only. Telling evdev so lets the kernel stop reading
 * the sticks until another reader opens the pad (h700-sticks.patch). A kernel
 * that refuses the mask keeps the previous behaviour. */
static void ignore_sticks(int fd) {
    static const u64 types = (1UL << EV_SYN) | (1UL << EV_KEY);
    struct input_mask mask = {EV_SYN, sizeof(types), (u64)&types};

    (void)sys_ioctl(fd, EVIOCSMASK, &mask);
}

static int try_fixed_input_index(int index) {
    char name[128];

    set_input_path(index);
    input_fd = (int)fixed_open(input_path, O_RDONLY | O_NONBLOCK);
    if (input_fd < 0) {
        input_fd = -1;
        return -1;
    }

    name[0] = 0;
    if (sys_ioctl(input_fd, EVIOCGNAME_128, name) < 0) name[0] = 0;
    name[127] = 0;
    if (string_equal(name, "muOS-Keys")) {
        h700_input = 0;
        goto found;
    }
    if (string_equal(name, BIRD_DEVICE_INPUT_NAME) &&
        h700_input_contract_matches(input_fd)) {
        h700_input = 1;
        ignore_sticks(input_fd);
        goto found;
    }
    sys_close(input_fd);
    input_fd = -1;
    return -1;

found:
    BIRD_PROFILE_INPUT_OPENED();
    reset_input_latches();
    input_ready_ms = boot_ms();
    return 0;
}

static int open_fixed_input_once(void) {
    int order;

    for (order = 0; order < INPUT_EVENT_SCAN_COUNT; order++) {
        if (try_fixed_input_index(fixed_input_scan_index(order)) == 0)
            return 0;
    }
    return -1;
}

static int fixed_input_event_index(const char *name, u32 length) {
    static const char prefix[] = "event";
    u32 position = 0U;
    int index = 0;

    while (prefix[position]) {
        if (position >= length || name[position] != prefix[position])
            return -1;
        position++;
    }
    if (position >= length || name[position] < '0' || name[position] > '9')
        return -1;
    while (position < length && name[position] >= '0' && name[position] <= '9') {
        index = index * 10 + (name[position] - '0');
        if (index >= INPUT_EVENT_SCAN_COUNT) return -1;
        position++;
    }
    if (position >= length || name[position] != 0) return -1;
    return index;
}

static int open_fixed_input_watch(void) {
    int fd = (int)sys_inotify_init1(O_NONBLOCK | O_CLOEXEC);

    if (fd < 0) return -1;
    if (sys_inotify_add_watch(fd, "/dev/input", IN_CREATE | IN_MOVED_TO) < 0) {
        sys_close(fd);
        return -1;
    }
    return fd;
}

static int wait_fixed_input_watch(int watch_fd) {
    _Alignas(8) u8 event_buffer[512];
    u64 deadline = boot_ms() + DEVICE_WAIT_MS;
    struct pollfd poll;

    while (boot_ms() < deadline) {
        struct timespec timeout;
        u64 now = boot_ms();
        u64 remaining = deadline > now ? deadline - now : 0U;
        long ready;

        timeout.sec = (s64)(remaining / 1000UL);
        timeout.nsec = (s64)((remaining % 1000UL) * 1000000UL);
        poll.fd = watch_fd;
        poll.events = POLLIN;
        poll.revents = 0;
        ready = sys_ppoll(&poll, 1U, &timeout);
        if (ready == -EINTR) continue;
        if (ready <= 0 || (poll.revents & (POLLERR | POLLHUP | POLLNVAL)))
            return -1;
        if (poll.revents & POLLIN) {
            for (;;) {
                long count = sys_read(watch_fd, event_buffer,
                                      sizeof(event_buffer));
                u64 offset = 0U;

                if (count == -EINTR) continue;
                if (count == -EAGAIN) break;
                if (count <= 0) return -1;
                while (offset + sizeof(struct inotify_event) <= (u64)count) {
                    struct inotify_event *event =
                        (struct inotify_event *)(event_buffer + offset);
                    u64 record_bytes = sizeof(*event) + event->len;
                    int index;

                    if (record_bytes > (u64)count - offset) return -1;
                    if (event->mask & IN_Q_OVERFLOW) {
                        if (open_fixed_input_once() == 0) return 0;
                    } else if ((event->mask & (IN_CREATE | IN_MOVED_TO)) &&
                               event->len) {
                        index = fixed_input_event_index(event->name,
                                                        event->len);
                        if (index >= 0 && try_fixed_input_index(index) == 0)
                            return 0;
                    }
                    offset += record_bytes;
                }
                if (offset != (u64)count) return -1;
            }
        }
    }
    return -1;
}

static int open_fixed_input_poll_fallback(void) {
    u64 deadline = boot_ms() + DEVICE_WAIT_MS;

    while (boot_ms() < deadline) {
        if (open_fixed_input_once() == 0) return 0;
        sys_nanosleep(1000000L);
    }
    return -1;
}

/* On both boot and return the built-in gamepad is usually present.
 * A miss still needs the full scan AFTER registration to cover devices
 * created between the speculative open and inotify_add_watch. Leave the
 * watch armed across framebuffer setup only if still waiting for input. */
static int preopen_fixed_input(int *pending_watch) {
    int input_watch_fd;

    *pending_watch = -1;
    if (try_fixed_input_index(PREFERRED_INPUT_EVENT) == 0) return 1;
    input_watch_fd = open_fixed_input_watch();
    if (open_fixed_input_once() == 0) {
        if (input_watch_fd >= 0) sys_close(input_watch_fd);
        return 1;
    }
    *pending_watch = input_watch_fd;
    return 0;
}

static int open_fixed_input(void) {
    int watch_fd;
    int result;

    if (preopen_fixed_input(&watch_fd)) return 0;
    if (watch_fd < 0) result = open_fixed_input_poll_fallback();
    else {
        result = wait_fixed_input_watch(watch_fd);
        sys_close(watch_fd);
    }
    if (result < 0) log_text("error wait fixed RG34XX-SP input\n");
    return result;
}

static int framebuffer_event_name_matches(const char *name, u32 length) {
    return length >= 4U && name[0] == 'f' && name[1] == 'b' &&
           name[2] == '0' && name[3] == 0;
}

static int try_fixed_framebuffer(void) {
    int fd = (int)sys_open(BIRD_DEVICE_FRAMEBUFFER_NODE, O_RDWR);

    if (fd < 0) return -1;
    fb_fd = fd;
    return 0;
}

static int open_fixed_framebuffer_watch(void) {
    int fd = (int)sys_inotify_init1(O_NONBLOCK | O_CLOEXEC);

    if (fd < 0) return -1;
    if (sys_inotify_add_watch(fd, "/dev", IN_CREATE | IN_MOVED_TO) < 0) {
        sys_close(fd);
        return -1;
    }
    return fd;
}

static int wait_fixed_framebuffer_watch(int watch_fd) {
    _Alignas(8) u8 event_buffer[512];
    u64 deadline = boot_ms() + DEVICE_WAIT_MS;
    struct pollfd poll;

    for (;;) {
        struct timespec timeout;
        u64 now = boot_ms();
        u64 remaining;
        long ready;

        if (now >= deadline) return -1;
        remaining = deadline - now;
        timeout.sec = (s64)(remaining / 1000UL);
        timeout.nsec = (s64)((remaining % 1000UL) * 1000000UL);
        poll.fd = watch_fd;
        poll.events = POLLIN;
        poll.revents = 0;
        ready = sys_ppoll(&poll, 1U, &timeout);
        if (ready == -EINTR) continue;
        if (ready <= 0 || (poll.revents & (POLLERR | POLLHUP | POLLNVAL)))
            return -1;
        if (poll.revents & POLLIN) {
            for (;;) {
                long count = sys_read(watch_fd, event_buffer,
                                      sizeof(event_buffer));
                u64 offset = 0U;

                if (count == -EINTR) continue;
                if (count == -EAGAIN) break;
                if (count <= 0) return -1;
                while (offset + sizeof(struct inotify_event) <= (u64)count) {
                    struct inotify_event *event =
                        (struct inotify_event *)(event_buffer + offset);
                    u64 record_bytes = sizeof(*event) + event->len;

                    if (record_bytes > (u64)count - offset) return -1;
                    if (event->mask & IN_Q_OVERFLOW) {
                        if (try_fixed_framebuffer() == 0) return 0;
                    } else if ((event->mask & (IN_CREATE | IN_MOVED_TO)) &&
                               event->len &&
                               framebuffer_event_name_matches(event->name,
                                                              event->len)) {
                        if (try_fixed_framebuffer() == 0) return 0;
                    }
                    offset += record_bytes;
                }
                if (offset != (u64)count) return -1;
            }
        }
    }
    return -1;
}

static int open_fixed_framebuffer_poll_fallback(void) {
    u64 deadline = boot_ms() + DEVICE_WAIT_MS;

    while (boot_ms() < deadline) {
        if (try_fixed_framebuffer() == 0) return 0;
        sys_nanosleep(1000000L);
    }
    return -1;
}

static int open_fixed_framebuffer(void) {
    int watch_fd;
    int result;

    if (try_fixed_framebuffer() == 0) return 0;
    watch_fd = open_fixed_framebuffer_watch();
    /* Recheck after arming, even if the first probe just failed. */
    if (watch_fd < 0) result = open_fixed_framebuffer_poll_fallback();
    else {
        result = try_fixed_framebuffer();
        if (result < 0) result = wait_fixed_framebuffer_watch(watch_fd);
        sys_close(watch_fd);
    }
    return result;
}

static void log_input_ready(void) {
    log_text("input ");
    log_text(input_path);
    log_text(" name=");
    log_text(h700_input ? BIRD_DEVICE_INPUT_NAME : "muOS-Keys");
    log_text(" map=");
    log_text(h700_input ? "mainline-h700" : "vendor-muos");
    log_text(" ready_boot_ms=");
    log_number(input_ready_ms);
    log_text("\n");
}

static int reconnect_input(const char *reason) {
    log_text("input reconnect boot_ms=");
    log_number(boot_ms());
    log_text(" reason=");
    log_text(reason);
    log_text("\n");
    abandon_input();
    if (open_fixed_input() < 0) return -1;
    log_input_ready();
    return 0;
}

static const char *frame_recovery_name(u32 result) {
    if (result == FRAME_RECOVERY_MATCHED) return "matched";
    if (result == FRAME_RECOVERY_INVALID) return "invalid";
    if (result == FRAME_RECOVERY_MISMATCH) return "mismatch";
    if (result == FRAME_RECOVERY_UNSUPPORTED) return "unsupported";
    if (result == FRAME_RECOVERY_CANDIDATE) return "candidate";
    return "absent";
}

static void reset_frame_recovery_diagnostics(void) {
    frame_recovery_fingerprint_attempted = 0;
    frame_recovery_region_mismatch_mask = 0U;
    frame_recovery_unused_x_changed = 0;
    frame_recovery_expected_hash_a = 0U;
    frame_recovery_expected_hash_b = 0U;
    frame_recovery_actual_hash_a = 0U;
    frame_recovery_actual_hash_b = 0U;
    frame_recovery_snapshot_restored = 0;
}

static void prepare_startup_resume(struct startup_work_state *work,
                                   struct frame_resume_state *frame,
                                   int fresh_run) {
    reset_frame_recovery_diagnostics();
    /* The initramfs starts exactly once on a new /run tmpfs. Only the
     * final-root launcher can inherit a checkpoint from another process. */
    if (fresh_run) {
        work->resume_loaded = 0;
        work->frame_recovery = framebuffer_path == FRAMEBUFFER_PATH_RG34XX_XRGB8888
                                   ? FRAME_RECOVERY_NONE : FRAME_RECOVERY_UNSUPPORTED;
        return;
    }
    work->resume_loaded = load_ui_resume();
    work->frame_recovery = read_frame_resume_candidate(frame);
}

static void log_frame_recovery(u32 result) {
    log_text("frame_recovery result=");
    log_text(frame_recovery_name(result));
    log_text(" snapshot=");
    log_text(frame_recovery_snapshot_restored ? "restored" : "none");
    if (frame_recovery_fingerprint_attempted) {
        log_text(" visible_region_mismatch_mask=");
        log_number(frame_recovery_region_mismatch_mask);
        log_text(" unused_x=");
        log_text(frame_recovery_unused_x_changed ? "changed" : "stable");
        log_text(" expected_bound_a=");
        log_number(frame_recovery_expected_hash_a);
        log_text(" actual_bound_a=");
        log_number(frame_recovery_actual_hash_a);
        log_text(" expected_bound_b=");
        log_number(frame_recovery_expected_hash_b);
        log_text(" actual_bound_b=");
        log_number(frame_recovery_actual_hash_b);
    }
    log_text("\n");
}

static int startup_work_pending(const struct startup_work_state *work) {
    return work->task < STARTUP_TASK_DONE;
}

static int retained_frame_can_wait_for_verification(u32 recovery) {
    return recovery == FRAME_RECOVERY_CANDIDATE && input_fd >= 0;
}

static u64 startup_input_timeout(const struct startup_work_state *work,
                                 u64 timeout_ms) {
    return startup_work_pending(work) ? 0U : timeout_ms;
}

static void log_startup_power(void) {
    log_text("power battery_state=");
    log_text(charging_state == 1 ? "charging" :
             (charging_state == 0 ? "not-charging" : "unavailable"));
    log_text(" uevent=");
    log_text(power_event_fd >= 0 ? "ready" :
             (power_event_disabled ? "degraded" : "retrying"));
    log_text(" percent=");
    if (battery_percent >= 0)
        log_number((u64)battery_percent);
    else
        log_text("unavailable");
    log_text(" boot_ms=");
    log_number(boot_ms());
    log_text("\n");
}

static void service_startup_work_step(struct startup_work_state *work) {
    switch (work->task) {
    case STARTUP_TASK_PROFILE:
        BIRD_PROFILE_EMIT_STARTUP();
        break;
    case STARTUP_TASK_LOG_FRAME:
        log_text("direct launcher start boot_ms=");
        log_number(work->started_ms);
        log_text("\nfirst_frame_visible boot_ms=");
        log_number(work->interactive_frame_ms);
        log_text(" input_ready=1 render=");
        log_text(work->frame_recovery == FRAME_RECOVERY_MATCHED
                     ? "recovery" : "full");
        log_text(" boot_frame=");
        if (work->boot_frame_reused)
            log_text("verified-reuse");
        else if (static_base_is_available())
            log_text("native-base");
        else
#ifdef BIRD_SOLID_BACKGROUND
            log_text("solid-color");
#else
            log_text("procedural-fallback");
#endif
#ifdef BIRD_REUSE_UBOOT_FRAME
        log_text(" boot_asset_id=");
        log_number((u64)BIRD_BOOT_FRAME_ASSET_ID);
#endif
        log_text("\nfirst_frame boot_ms=");
        log_number(work->marker_ms);
        log_text(" input_ready=1 catalog_entries=");
        log_number(catalog.entry_count);
        log_text(" media_entries=");
        log_number(catalog.media_entry_count);
        log_text("\n");
        break;
    case STARTUP_TASK_LOG_FORMAT:
        log_text("path_anchors runtime=");
        log_text(runtime_dir_fd >= 0 ? "ready" : "missing");
        log_text(" input=");
        log_text(input_dir_fd >= 0 ? "ready" : "missing");
        log_text(" power=");
        log_text(power_dir_fd >= 0 ? "ready" : "deferred");
        log_text(" storage=");
        log_text(storage_dir_fd >= 0 ? "ready" : "deferred");
        log_text(" config=");
        log_text(config_dir_fd >= 0 ? "ready" : "deferred");
        log_text("\nframebuffer visible=");
        log_number(fb_var.xres);
        log_text("x");
        log_number(fb_var.yres);
        log_text(" virtual=");
        log_number(fb_var.xres_virtual);
        log_text("x");
        log_number(fb_var.yres_virtual);
        log_text(" bpp=");
        log_number(fb_var.bits_per_pixel);
        log_text(" stride=");
        log_number(fb_fix.line_length);
        log_text(" bytes=");
        log_number(fb_fix.smem_len);
        log_text(framebuffer_path == FRAMEBUFFER_PATH_RG34XX_XRGB8888
                     ? " path=rg34xx-xrgb8888 page=fixed-0\n"
                     : " path=diagnostic-fallback\n");
        break;
    case STARTUP_TASK_LOG_INPUT:
        log_input_ready();
        if (work->resume_loaded) log_ui_resume_loaded();
        log_frame_recovery(work->frame_recovery);
        break;
    case STARTUP_TASK_CHECKPOINT:
#ifdef PERSIST_UI_STATE
        if (!work->resume_loaded) (void)save_ui_resume();
#endif
        break;
    case STARTUP_TASK_POWER_ANCHOR:
        open_power_path_anchor();
        break;
    case STARTUP_TASK_POWER_EVENT:
        try_power_event_open();
        break;
    case STARTUP_TASK_POWER_CHARGING:
        charging_state = read_charging_state();
        break;
    case STARTUP_TASK_POWER_PERCENT:
        battery_percent = work->resume_loaded ?
            read_battery_percent_cached_first() : read_battery_percent();
        break;
    case STARTUP_TASK_POWER_RENDER:
        if (charging_state != work->previous_charging ||
            battery_percent != work->previous_battery) {
            BIRD_PROFILE_RENDER(PROFILE_RENDER_BATTERY);
            draw_battery_update();
        }
        log_startup_power();
        break;
    case STARTUP_TASK_STORAGE:
        if (STORAGE_READY_SIGNAL[0])
            open_storage_signal_once();
        else
            probe_storage();
        break;
    case STARTUP_TASK_FAVORITES:
        load_favorites_and_update_view();
        break;
    case STARTUP_TASK_STORAGE_LOG:
        if (STORAGE_READY_SIGNAL[0]) {
            log_text("storage_signal=");
            log_text(storage_signal_fd >= 0 ? "ready" :
                     (storage_signal_disabled ? "contract-failed" : "missing"));
            log_text(" boot_ms=");
            log_number(boot_ms());
            log_text("\n");
        }
        break;
    case STARTUP_TASK_FRAME_CLEANUP:
        clear_frame_resume();
        break;
    default:
        work->task = STARTUP_TASK_DONE;
        return;
    }
    work->task++;
}

static int service_startup_work_after_input_sample(
    struct startup_work_state *work, int exit_action,
    long input_terminal_result, int input_reconnect_required) {
    if (exit_action != ACTION_NONE || !startup_work_pending(work) ||
        !input_drain_allows_pending_dispatch(input_terminal_result,
                                             input_reconnect_required))
        return 0;
    service_startup_work_step(work);
    return 1;
}

static u64 idle_background_poll_timeout(int startup_ready, u64 timeout_ms) {
    u64 deadline = 0U;
    u64 now;
    u64 retry_wait;
    if (!startup_ready || !timeout_ms) return 0U;
    if ((!STORAGE_READY_SIGNAL[0] && !storage_probe_attempted) ||
        (power_event_fd < 0 && !power_event_disabled &&
         !next_power_event_retry) ||
        (storage_ready && !favorites_loaded && !next_favorites_retry))
        return 0U;
    if (power_event_fd < 0 && !power_event_disabled)
        deadline = next_power_event_retry;
    if (storage_ready && !favorites_loaded &&
        (!deadline || next_favorites_retry < deadline))
        deadline = next_favorites_retry;
    if (!deadline) return timeout_ms;
    now = boot_ms();
    retry_wait = deadline > now ? deadline - now : 0U;
    return retry_wait < timeout_ms ? retry_wait : timeout_ms;
}

static int service_storage_poll_event(short revents, int polled) {
    long count;
    if (!polled || !revents) return 0;
    if (poll_descriptor_failed(revents)) {
        disable_storage_signal(
            (revents & POLLNVAL) ? "poll-nval" :
            ((revents & POLLHUP) ? "poll-hup" : "poll-error"));
        return 1;
    }
    if (revents & POLLIN) {
        char storage_event[32];
        /* This FIFO publishes one readiness edge. Consume at most one read
         * attempt after each clean input sample so an auxiliary descriptor
         * can never monopolize the event loop. An interrupted read is simply
         * retried after the next input sample. */
        count = sys_read(storage_signal_fd, storage_event,
                         sizeof(storage_event));
        if (count > 0) {
            log_text("storage_signal_received boot_ms=");
            log_number(boot_ms());
            log_text("\n");
            receive_storage_handoff_signal();
        } else if (count < 0 && count != -EAGAIN && count != -EINTR) {
            disable_storage_signal("read-error");
        }
        return 1;
    }
    return 0;
}

static int service_power_poll_event(short revents, int polled) {
    long count;
    if (!polled || !revents) return 0;
    if (poll_descriptor_failed(revents)) {
        schedule_power_event_retry(
            (revents & POLLNVAL) ? "poll-nval" :
            ((revents & POLLHUP) ? "poll-hup" : "poll-error"));
        return 1;
    }
    if (revents & POLLIN) {
        char uevent[2049];
        u32 read_attempts = 0U;
        int previous = charging_state;
        int previous_percent = battery_percent;
        int power_changed = 0;
        /* Coalesce a bounded uevent burst into one sysfs snapshot and one
         * possible battery render. If the budget is exhausted, the live
         * descriptor remains readable and the next clean input sample gets
         * the next background slot. EINTR counts toward the same bound. */
        while (read_attempts < POWER_EVENT_READ_BUDGET) {
            read_attempts++;
            count = sys_read(power_event_fd, uevent, sizeof(uevent) - 1U);
            if (count > 0) {
                uevent[count] = 0;
                if (is_power_supply_uevent(uevent, (u64)count))
                    power_changed = 1;
                continue;
            }
            if (count == -EINTR) continue;
            if (count < 0 && count != -EAGAIN)
                schedule_power_event_retry("read-error");
            break;
        }
        if (power_changed) {
            charging_state = read_charging_state();
            battery_percent = read_battery_percent();
        }
        if (power_changed && (charging_state != previous ||
                              battery_percent != previous_percent)) {
            log_text("power battery_state=");
            log_text(charging_state == 1 ? "charging" :
                     (charging_state == 0 ? "not-charging" : "unavailable"));
            log_text(" boot_ms=");
            log_number(boot_ms());
            log_text(" percent=");
            if (battery_percent >= 0)
                log_number((u64)battery_percent);
            else
                log_text("unavailable");
            log_text("\n");
            BIRD_PROFILE_RENDER(PROFILE_RENDER_BATTERY);
            draw_battery_update();
        }
        return 1;
    }
    return 0;
}

static int service_idle_background_after_input(
    int startup_ready, short storage_revents, int storage_polled,
    short power_revents, int power_polled) {
    u64 now = 0U;
    int sampled_time = 0;
    if (!startup_ready) return 0;
    if (service_storage_poll_event(storage_revents, storage_polled)) return 1;
    if (service_power_poll_event(power_revents, power_polled)) return 1;
    if (!STORAGE_READY_SIGNAL[0] && !storage_probe_attempted) {
        probe_storage();
        return 1;
    }
    if (storage_ready && !favorites_loaded) {
        if (!next_favorites_retry) {
            load_favorites_and_update_view();
            return 1;
        }
        now = boot_ms();
        sampled_time = 1;
        if (now >= next_favorites_retry) {
            load_favorites_and_update_view();
            return 1;
        }
    }
    if (power_event_fd < 0 && !power_event_disabled) {
        if (!next_power_event_retry) {
            try_power_event_open();
            return 1;
        }
        if (!sampled_time) now = boot_ms();
        if (now >= next_power_event_retry) {
            try_power_event_open_at(now, 1);
            return 1;
        }
    }
    return 0;
}

static int service_post_input_work(
    int startup_ready, short storage_revents, int storage_polled,
    short power_revents, int power_polled, int *exit_action,
    long input_terminal_result, int input_reconnect_required) {
    if (*exit_action != ACTION_NONE ||
        !input_drain_allows_pending_dispatch(input_terminal_result,
                                             input_reconnect_required))
        return 0;
    /* A ready pending intent is foreground work. Dispatch it before any
     * continuously readable auxiliary descriptor can consume another slot.
     * When storage is not ready, its readiness edge still runs below as the
     * one background unit for this input sample. */
    if (startup_ready && pending_launch_dispatch_ready()) {
        *exit_action = dispatch_pending_launch();
        return 1;
    }
    return service_idle_background_after_input(startup_ready, storage_revents,
                                              storage_polled, power_revents,
                                              power_polled);
}

static int application(void) {
#ifdef BIRD_PROFILE
    u64 profile_started_ns = bird_profile_now_ns();
#endif
    u64 started = boot_ms();
    u64 poll_retry_ms = POLL_RETRY_INITIAL_MS;
    u32 poll_error_count = 0;
    int exit_action = ACTION_NONE;
    int input_preopened;
    int input_watch_fd;
    int frame_resume_snapshot_ready;
    int startup_base_ready = 0;
    struct frame_resume_state frame_resume;
    struct startup_work_state startup_work;
    BIRD_PROFILE_APPLICATION_ENTRY(profile_started_ns);

    open_critical_path_anchors();
    /* On a normal content return, input already exists. Open it before
     * inspecting framebuffer state so retained interactive rows are never
     * deliberately preserved while the launcher waits for an input device. */
    input_preopened = preopen_fixed_input(&input_watch_fd);

    if (open_fixed_framebuffer() < 0) {
        log_text("error wait " BIRD_DEVICE_FRAMEBUFFER_NODE "\n");
        if (input_watch_fd >= 0) sys_close(input_watch_fd);
        if (input_preopened) abandon_input();
        return 2;
    }
    if (sys_ioctl(fb_fd, FBIOGET_VSCREENINFO, &fb_var) < 0 ||
        sys_ioctl(fb_fd, FBIOGET_FSCREENINFO, &fb_fix) < 0) {
        log_text("error framebuffer ioctl\n");
        sys_close(fb_fd);
        if (input_watch_fd >= 0) sys_close(input_watch_fd);
        if (input_preopened) abandon_input();
        return 3;
    }
    configure_framebuffer_path();

    if (fb_var.bits_per_pixel != 16 && fb_var.bits_per_pixel != 24 && fb_var.bits_per_pixel != 32) {
        log_text("error unsupported framebuffer depth\n");
        sys_close(fb_fd);
        if (input_watch_fd >= 0) sys_close(input_watch_fd);
        if (input_preopened) abandon_input();
        return 4;
    }

    fb = (volatile u8 *)sys_mmap(fb_fix.smem_len);
    if ((u64)fb >= (u64)-4095L) {
        log_text("error framebuffer mmap\n");
        sys_close(fb_fd);
        if (input_watch_fd >= 0) sys_close(input_watch_fd);
        if (input_preopened) abandon_input();
        return 5;
    }
    open_static_base();

    startup_work.started_ms = started;
    startup_work.boot_frame_reused = 0;
    /* A final-root launcher (every return from content) already has storage.
     * Select the card catalogue before any saved index is interpreted. The
     * early launcher adopts it at storage readiness instead. */
    if (!STORAGE_READY_SIGNAL[0]) catalog_load_runtime_once();
    prepare_startup_resume(&startup_work, &frame_resume, STORAGE_READY_SIGNAL[0]);
    slot_home();
    frame_resume_snapshot_ready =
        startup_work.frame_recovery == FRAME_RECOVERY_CANDIDATE;
    if (!retained_frame_can_wait_for_verification(
            startup_work.frame_recovery)) {
        startup_work.boot_frame_reused = 0;
#ifdef BIRD_REUSE_UBOOT_FRAME
        if (startup_work.frame_recovery != FRAME_RECOVERY_CANDIDATE &&
            inherited_boot_frame_matches()) {
            startup_work.boot_frame_reused = 1;
            startup_base_ready = 1;
        } else
#endif
        {
            BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
            draw_startup_base();
            startup_base_ready = 1;
        }
        if (startup_work.frame_recovery == FRAME_RECOVERY_CANDIDATE)
            startup_work.frame_recovery = FRAME_RECOVERY_MISMATCH;
    }

    if (input_fd < 0) {
        int input_result;

        if (input_watch_fd >= 0)
            input_result = wait_fixed_input_watch(input_watch_fd);
        else
            input_result = open_fixed_input();
        if (input_watch_fd >= 0) {
            sys_close(input_watch_fd);
            input_watch_fd = -1;
        }
        if (input_result < 0) {
            log_text("error wait fixed RG34XX-SP input\n");
            close_static_base();
            sys_munmap((void *)fb, fb_fix.smem_len);
            sys_close(fb_fd);
            return 6;
        }
    }
    if (startup_work.frame_recovery == FRAME_RECOVERY_CANDIDATE)
        startup_work.frame_recovery =
            restore_frame_resume_candidate(&frame_resume);
    else if (frame_resume_snapshot_ready)
        restore_frame_resume_snapshot(&frame_resume);
    if (startup_work.frame_recovery == FRAME_RECOVERY_MATCHED) {
        BIRD_PROFILE_RENDER(PROFILE_RENDER_RECOVERY);
        draw_recovery_update();
    } else if (startup_base_ready) {
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
        draw_startup_menu_overlay();
    } else {
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
        draw_screen();
    }
    startup_work.interactive_frame_ms = boot_ms();
    startup_work.marker_ms = boot_ms();
    startup_work.previous_charging = charging_state;
    startup_work.previous_battery = battery_percent;
    startup_work.task = STARTUP_TASK_PROFILE;
    mark_first_frame();

service_events:
    while (exit_action == ACTION_NONE) {
        struct pollfd polls[3];
        struct timespec poll_timeout;
        struct timespec *timeout = 0;
        struct input_event event;
        struct navigation_batch navigation_batch;
        long count;
        long poll_result;
        u64 timeout_ms = (u64)-1;
        u64 poll_count = 1;
        int input_reconnect_after_drain = 0;
        int power_index = -1;
        int storage_index = -1;
        int startup_ready = !startup_work_pending(&startup_work);

        reset_navigation_batch(&navigation_batch);

        polls[0].fd = input_fd;
        polls[0].events = POLLIN;
        polls[0].revents = 0;
        if (startup_ready && power_event_fd >= 0) {
            power_index = (int)poll_count;
            polls[poll_count].fd = power_event_fd;
            polls[poll_count].events = POLLIN;
            polls[poll_count].revents = 0;
            poll_count++;
        }
        if (pending_launch_dispatch_ready()) {
            /* Sample already-buffered B/navigation before automatic dispatch. */
            timeout_ms = 0;
        } else if (startup_ready && !storage_ready) {
            if (storage_signal_fd >= 0) {
                storage_index = (int)poll_count;
                polls[poll_count].fd = storage_signal_fd;
                polls[poll_count].events = POLLIN;
                polls[poll_count].revents = 0;
                poll_count++;
            }
        }
        if (!startup_ready) {
            /* A zero-time input sample precedes every bounded startup task. */
            timeout_ms = startup_input_timeout(&startup_work, timeout_ms);
        } else {
            timeout_ms = idle_background_poll_timeout(startup_ready, timeout_ms);
            timeout_ms = selected_text_scroll_poll_timeout(timeout_ms);
        }
        if (timeout_ms != (u64)-1) {
            poll_timeout.sec = (s64)(timeout_ms / 1000UL);
            poll_timeout.nsec = (s64)((timeout_ms % 1000UL) * 1000000UL);
            timeout = &poll_timeout;
        }
        poll_result = sys_ppoll(polls, poll_count, timeout);
        if (classify_poll_result(poll_result) == POLL_RESULT_INTERRUPTED)
            continue;
        if (classify_poll_result(poll_result) == POLL_RESULT_FAILED) {
            if (power_index >= 0)
                schedule_power_event_retry("ppoll-error");
            if (storage_index >= 0)
                disable_storage_signal("ppoll-error");
            poll_error_count++;
            log_text("ppoll result=error errno=");
            log_number((u64)-poll_result);
            log_text(" retry_ms=");
            log_number(poll_retry_ms);
            log_text(" attempt=");
            log_number(poll_error_count);
            log_text("\n");
            if (poll_error_count >= AUX_RETRY_LIMIT) {
                log_text("ppoll result=fatal action=reload\n");
                exit_action = ACTION_RECOVER;
                break;
            }
            poll_retry_ms = recover_poll_delay(poll_retry_ms);
            continue;
        }
        poll_retry_ms = POLL_RETRY_INITIAL_MS;
        poll_error_count = 0;
        if (power_index >= 0 &&
            !poll_descriptor_failed(polls[power_index].revents)) {
            power_event_retry_count = 0;
            power_event_retry_ms = AUX_RETRY_INITIAL_MS;
        }
        if (poll_descriptor_failed(polls[0].revents)) {
            input_reconnect_after_drain = 1;
            if (!(polls[0].revents & POLLIN)) {
                if (reconnect_input("poll-descriptor") < 0) {
                    exit_action = ACTION_RECOVER;
                    break;
                }
                continue;
            }
        }

        for (;;) {
            count = sys_read(input_fd, &event, sizeof(event));
            if (count == (long)sizeof(event)) {
                exit_action = handle_batched_input_event(
                    &navigation_batch, &event);
                if (exit_action != ACTION_NONE) break;
                continue;
            }
            if (count == -EINTR) continue;
            finish_navigation_batch(&navigation_batch);
            if (count < 0 && count != -EAGAIN) {
                log_text("input read-error errno=");
                log_number((u64)-count);
                log_text("\n");
                input_reconnect_after_drain = 1;
            } else if (count > 0) {
                log_text("input read-error reason=partial-event\n");
                input_reconnect_after_drain = 1;
            } else if (count == 0) {
                log_text("input read-error reason=end-of-file\n");
                input_reconnect_after_drain = 1;
            }
            break;
        }
        if (exit_action == ACTION_NONE && input_reconnect_after_drain) {
            if (reconnect_input("drain-terminal") < 0)
                exit_action = ACTION_RECOVER;
            else
                continue;
        }
        if (exit_action == ACTION_NONE &&
            !input_drain_allows_pending_dispatch(
                count, input_reconnect_after_drain))
            continue;
        if (service_startup_work_after_input_sample(
                &startup_work, exit_action, count,
                input_reconnect_after_drain)) {
            continue;
        }
        if (startup_ready && service_selected_text_scroll()) continue;
        if (service_post_input_work(
                startup_ready,
                storage_index >= 0 ? polls[storage_index].revents : 0,
                storage_index >= 0,
                power_index >= 0 ? polls[power_index].revents : 0,
                power_index >= 0, &exit_action, count,
                input_reconnect_after_drain)) {
            /* Every foreground dispatch or deferred unit yields before any
             * further background work. A failed dispatch therefore exposes
             * its status to a fresh input sample too. */
            continue;
        }
    }

    if (action_preserves_frame(exit_action)) {
        if (publish_frame_resume() < 0) {
            clear_frame_resume();
            log_text("frame_recovery_publish result=failed\n");
        } else {
            log_text("frame_recovery_publish result=ready\n");
        }
    }
    if (publish_handoff_action(exit_action) < 0) {
        exit_action = ACTION_NONE;
        goto service_events;
    }

    if (exit_action == ACTION_LAUNCH)
        log_text("exit reason=launch-request boot_ms=");
    else if (exit_action == ACTION_SHUTDOWN)
        log_text("exit reason=shutdown-request boot_ms=");
    else if (exit_action == ACTION_PORTMASTER)
        log_text("exit reason=portmaster-request boot_ms=");
    else if (exit_action == ACTION_RELOAD)
        log_text("exit reason=user-reload boot_ms=");
    else if (exit_action == ACTION_REBOOT)
        log_text("exit reason=reboot-request boot_ms=");
    else if (exit_action == ACTION_INPUT_TESTER)
        log_text("exit reason=input-tester-request boot_ms=");
    else if (exit_action == ACTION_BATTERY_SETTINGS)
        log_text("exit reason=battery-settings-request boot_ms=");
    else
        log_text("exit reason=runtime-recovery boot_ms=");
    log_number(boot_ms());
    log_text("\n");
    if (power_event_fd >= 0) sys_close(power_event_fd);
    if (storage_signal_fd >= 0) sys_close(storage_signal_fd);
    sys_close(input_fd);
    close_static_base();
    sys_munmap((void *)fb, fb_fix.smem_len);
    sys_close(fb_fd);
    if (config_dir_fd >= 0) sys_close(config_dir_fd);
    if (storage_dir_fd >= 0) sys_close(storage_dir_fd);
    if (power_dir_fd >= 0) sys_close(power_dir_fd);
    if (input_dir_fd >= 0) sys_close(input_dir_fd);
    if (runtime_dir_fd >= 0) sys_close(runtime_dir_fd);
    BIRD_PROFILE_EXIT_AND_EMIT();
    if (exit_action == ACTION_LAUNCH || exit_action == ACTION_SHUTDOWN ||
        exit_action == ACTION_PORTMASTER || exit_action == ACTION_RELOAD ||
        exit_action == ACTION_REBOOT || exit_action == ACTION_INPUT_TESTER ||
        exit_action == ACTION_BATTERY_SETTINGS ||
        exit_action == ACTION_RECOVER)
        return exit_action;
    return 0;
}

#ifndef BIRD_HOST_TEST
__attribute__((noreturn, visibility("default"))) void _start(void) {
    sys_exit(application());
}
#endif
