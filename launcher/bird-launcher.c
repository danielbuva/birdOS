/*
 * birdOS fixed-device RG34XX-SP launcher.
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

/* The menu is built for size (docs/MENU.md, The menu's own size): these loops, which move
 * pixels, are written out n times all the same. */
#ifdef __clang__
#define LOOP_PRAGMA(words) _Pragma(#words)
#define UNROLLED(n) LOOP_PRAGMA(clang loop unroll_count(n))
#else
#define UNROLLED(n)
#endif
#ifdef BIRD_CONTRACT_HEADER /* another screen: tools/device/screen.py */
#include BIRD_CONTRACT_HEADER
#else
#include "bird-device-contract.h"
#endif
#include "bird-menu-dim.h"
#include "bird-battery-policy.h"
#include "bird-charger-start.h"
#include "bird-battery-empty.h"
#include "bird-layout.h"
#include "menu.generated.h"
#ifdef BIRD_CATALOG_HEADER /* host tests: a made-up library */
#include BIRD_CATALOG_HEADER
#else
#include "catalog.generated.h"
#endif
#ifdef BIRD_THEME_HEADER /* another screen: tools/device/screen.py */
#include BIRD_THEME_HEADER
#else
#include "theme.generated.h"
#endif
/* A build from a private launcher folder has a copy there. */
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wshift-op-parentheses"
#include "bird-look.h"

#if __has_include("bird-art.h")
#include "bird-art.h"
#else
#include "../apps/scraper/bird-art.h"
#endif
#pragma clang diagnostic pop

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
#define O_APPEND 02000
#define O_NONBLOCK 04000
#define O_CLOEXEC 02000000
#define PROT_READ 1
#define PROT_WRITE 2
#define MAP_SHARED 1
#define MAP_PRIVATE 2
#define MADV_DONTNEED 4
#define MADV_POPULATE_READ 22
#define SEEK_END 2

#define FBIOGET_VSCREENINFO 0x4600
#define FBIOGET_FSCREENINFO 0x4602
#define FB_TYPE_PACKED_PIXELS 0U
#define FB_VISUAL_TRUECOLOR 2U

#define EV_KEY 0x01
#define BTN_SOUTH 304
#define BTN_EAST 305
#define BTN_NORTH 307
#define BTN_WEST 308
#define EVIOCGKEY_HELD 0x80604518UL /* EVIOCGKEY(96) */
#define BTN_SELECT 314
#define BTN_START 315
#define BTN_MODE 316
#define BTN_THUMBR 318 /* a click of the right stick */
/* What opens a game's page (bird-details.h). A look that has a use of its own
 * for Select names another button in its look.h. */
#ifndef LOOK_PAGE_BUTTON
#define LOOK_PAGE_BUTTON BTN_SELECT
#endif
#define H700_BTN_TL 310
#define H700_BTN_TR 311
#define H700_BTN_TL2 312
#define H700_BTN_TR2 313
#define BTN_DPAD_UP 544
#define BTN_DPAD_DOWN 545
#define BTN_DPAD_LEFT 546
#define BTN_DPAD_RIGHT 547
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
#define EFBIG 27
#define AF_NETLINK 16
#define SOCK_DGRAM 2
#define SOCK_NONBLOCK 04000
#define NETLINK_KOBJECT_UEVENT 15

#define CLOCK_BOOTTIME 7
#define SCHED_FIFO 1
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
#ifndef CATALOG_ORDERED_INITIALS
#define CATALOG_ORDERED_INITIALS 0U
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
/* A list that changed under the menu waits for this long without a press. */
#define CATALOG_QUIET_MS 500UL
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
#ifndef FRAME_RESUME_PATH
#define FRAME_RESUME_PATH "/run/bird/bird-launcher-frame-resume"
#endif
#ifndef FRAME_RESUME_TEMP
#define FRAME_RESUME_TEMP FRAME_RESUME_PATH ".tmp"
#endif
#if defined(HANDOFF_ACTION_PATH) && !defined(HANDOFF_ACTION_TEMP)
#define HANDOFF_ACTION_TEMP HANDOFF_ACTION_PATH ".tmp"
#endif
#define UI_RESUME_MAGIC 0x42495247U
#define FRAME_RESUME_MAGIC 0x4246524dU
#define FRAME_RESUME_VERSION 12U
#ifndef FAVORITES_PATH
#define FAVORITES_PATH "/storage/bird-data/Bird/state/favorites.txt"
#endif
#ifndef COLLECTIONS_PATH
#define COLLECTIONS_PATH "/storage/bird-data/Bird/state/collections"
#endif
#ifndef PLAYLIST_PATH
#define PLAYLIST_PATH "/run/bird/bird-playlist"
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
/* docs/RECENT_GAMES.md */
#define RECENT_DEFAULT 9U  /* one screen */
#define RECENT_MAX 36U     /* four screens */
#define RECENT_LINES 64U   /* distinct paths looked at and kept */
#define RECENT_WINDOW 8192U
#define RECENT_KEEP_BYTES 6000U
#define FAVORITE_PLACES_MAX 128U
#ifndef FIRST_FRAME_MARKER
#define FIRST_FRAME_MARKER "/run/bird/bird-first-frame-ready"
#endif
#ifndef STORAGE_ANCHOR_MARKER
#define STORAGE_ANCHOR_MARKER ""
#endif
#ifndef STORAGE_READY_SIGNAL
#define STORAGE_READY_SIGNAL ""
#endif

/* A page of the menu tree, or one of the lists under it. */
#define VIEW_MENU 0U
#define VIEW_SEARCH 1U
#define VIEW_CHOICES 7U
#define VIEW_SYSTEMS 2U
#define VIEW_GAMES 3U
#define VIEW_FAVORITES 4U
#define VIEW_MEDIA_CATEGORIES 5U
#define VIEW_MEDIA_ENTRIES 6U
#define VIEW_RECENT 9U
#define VIEW_COLLECTIONS 10U /* the names */
#define VIEW_COLLECTION 11U  /* one of them */
#define VIEW_ADD 12U         /* "Add to", over the list it was opened from */
#define COLLECTION_MAX 32U
#define COLLECTION_ROWS_MAX 512U
#define OPEN_ROWS_MAX (1U << 18) /* all of Read, as one list */
#define COLLECTION_NAME_MAX 63U
#define ACTION_NONE 0
#define ACTION_RECOVER 1
#define POLL_RESULT_READY 0
#define POLL_RESULT_INTERRUPTED 1
#define POLL_RESULT_FAILED 2

#define NAVIGATION_EVENT_NONE 0
#define NAVIGATION_EVENT_MOVEMENT 1

#define PENDING_LAUNCH_NONE 0U
#define PENDING_LAUNCH_GAME 1U
#define PENDING_LAUNCH_MEDIA 2U
#define PENDING_LAUNCH_TOOL 3U
#define PENDING_REPLACEMENT_NONE 0U
#define PENDING_REPLACEMENT_CONFIRM 1U
#define NAVIGATION_BATCH_MAX_EVENTS 16U
#define NAVIGATION_BATCH_MAX_RECORDS 32U
#define POWER_EVENT_READ_BUDGET 8U
#define STARTUP_FRAMEBUFFER_WRITE_BUDGET 2100000UL
#define INHERITED_BOOT_FRAME_WRITE_BUDGET 500000UL
#define RECOVERY_FRAMEBUFFER_WRITE_BUDGET RG34XX_FB_BYTES

#define FRAME_RECOVERY_NONE 0U
#define FRAME_RECOVERY_REBUILT 1U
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
#define FRAMEBUFFER_PATH_RETURN 2U
#define RETURN_ROWS 16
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

/* The top bar and the list stand at frame_x: in the middle, or at the left with
 * a picture beside them. The footer never moves. */
/* The list stands in the middle of the screen: 160 on 720, 120 on 640. */
#define SCREEN_W ((int)BIRD_DEVICE_FB_WIDTH)
#define MENU_NARROW (BIRD_DEVICE_FB_WIDTH < 720U)
#define MENU_TOP_BAR_WIDTH 400
#define SCREEN_SIDE ((SCREEN_W - MENU_TOP_BAR_WIDTH) / 2)
#define FRAME_HOME_X SCREEN_SIDE
#define FRAME_ASIDE_X 8
static int frame_x = FRAME_HOME_X;
#define MENU_FRAME_X frame_x
#define MENU_FRAME_RIGHT (MENU_FRAME_X + MENU_TOP_BAR_WIDTH)
#define MENU_TOP_BAR_X MENU_FRAME_X
#define MENU_TOP_BAR_Y 36
#define MENU_TOP_BAR_H 40
#define SIDEBAR_X MENU_FRAME_X
#define SIDEBAR_Y 104
#define SIDEBAR_WIDTH 32
#define MENU_LEFT (SIDEBAR_X + SIDEBAR_WIDTH)
#define MENU_CONTENT_Y SIDEBAR_Y
#define MENU_CONTENT_RIGHT MENU_FRAME_RIGHT
#define MENU_CONTENT_WIDTH (MENU_TOP_BAR_WIDTH - SIDEBAR_WIDTH)
/* Whole extra rows on taller compile-time displays. */
#define MENU_CONTENT_H (288 + (((int)RG34XX_FB_HEIGHT - 480) / 32) * 32)
#define MENU_SHADOW_H 3
/* The panel for a game's picture, right of the list. */
#define BESIDE_X (FRAME_ASIDE_X + MENU_TOP_BAR_WIDTH)
#define BESIDE_Y MENU_TOP_BAR_Y
#define BESIDE_WIDTH (SCREEN_W - BESIDE_X - FRAME_ASIDE_X) /* 304 on 720 */
#define BESIDE_H (MENU_CONTENT_Y + MENU_CONTENT_H - BESIDE_Y)
#define MENU_DIVIDER_WIDTH 10
#define MENU_ROW_LEFT (MENU_LEFT + MENU_DIVIDER_WIDTH)
#define MENU_ROW_WIDTH (MENU_CONTENT_WIDTH - MENU_DIVIDER_WIDTH)
#define MENU_ROW_SPACING 32
#define MENU_ROW_H MENU_ROW_SPACING
#define MENU_ROW_START_Y (MENU_CONTENT_Y + 5)
#define MENU_PAGE_ROWS (MENU_CONTENT_H / MENU_ROW_SPACING)
#define SYSTEM_ROWS MENU_PAGE_ROWS
#define GAME_ROWS MENU_PAGE_ROWS
/* A full page, the root without a tile and every app. */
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
#define MENU_FOOTER_X FRAME_HOME_X
#define MENU_FOOTER_Y ((int)RG34XX_FB_HEIGHT - 76)
/* The last row we ever restore is the bottom of a wide help glyph. */
#define MENU_FOOTER_H (MENU_HELP_TOP + MENU_STATUS_INK_H - MENU_FOOTER_Y)
/* The note under the list. Two lines fill the gap; one line is centred in it. */
#define MENU_STATUS_Y ((int)RG34XX_FB_HEIGHT - 73)
#define MENU_NOTE2_Y ((int)RG34XX_FB_HEIGHT - 51)
#define MENU_STATUS_H (11 * MENU_LABEL_SCALE) /* spacing between the note lines */
#define MENU_STATUS_INK_H (12 * MENU_LABEL_SCALE) /* 12 rows of wide glyph dots */
#define MENU_STATUS_TEXT_LIMIT 30U
#define MENU_HELP_X_OFFSET 2
#define BREADCRUMB_TEXT_LIMIT 23U
#define MENU_HELP_Y ((int)RG34XX_FB_HEIGHT - 27)
#define MENU_HELP_TOP (MENU_HELP_Y - 1) /* wide letters start one pixel above the baseline */
#define MENU_NOTE_CENTER_TOP ((MENU_CONTENT_Y + MENU_CONTENT_H + MENU_SHADOW_H + MENU_HELP_TOP - MENU_STATUS_INK_H + 1) / 2)
#define MENU_NOTE_CENTER_Y (MENU_NOTE_CENTER_TOP + (MENU_STATUS_INK_H - 7 * MENU_LABEL_SCALE) / 2)
/* The note's two bands, each redrawn like the help line. The first is touched
 * only while a long note stands there. */
#define MENU_NOTE2_TOP (MENU_FOOTER_Y + MENU_STATUS_H)
static unsigned char note_above; /* 1: two bands, 2: centred band */
#define HELP_WIDTH_MAX (MENU_TOP_BAR_WIDTH - 2 * MENU_HELP_X_OFFSET)
#define MENU_CONTROL_TEXT_GAP 6
#define MENU_BATTERY_ICON_MIN_X (MENU_FRAME_X + 329)
#define MENU_BATTERY_ICON_Y 47
#define MENU_MARKS_MIN_X (MENU_BATTERY_ICON_MIN_X - 44)
#define MENU_BATTERY_TEXT_RIGHT (MENU_FRAME_X + 392)
#define MENU_SCROLL_INITIAL_DELAY_MS 1800U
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

#include "bird-person.h"

/* Letters a search holds (bird-search.h). */
#define SEARCH_MAX 18U

struct ui_resume_state {
    u32 magic;
    u32 view;
    u32 active_index;
    /* A row, or on a page of the tree the node itself: which rows a page has
     * depends on the card. */
    u32 selection;
    /* Low bits of the catalogue identity the indexes refer to. */
    u32 catalog_tag;
    /* menu_hidden in words, so rows this card leaves out never flash. */
    u32 hidden[4];
    /* The installed apps whose node numbers this record uses. */
    u32 app_rows_tag;
    u32 favorite_exit;
    u32 language; /* a choice of the setting, or LANGUAGE_UNKNOWN */
    u32 lock;     /* menu_lock, so the next menu starts locked and reads nothing */
    char person[PERSON_MAX + 4U]; /* person_id, for the same reason */
    u8 home_tile[(HOME_MAX + 3U) & ~3U];
    u32 home_count;
    u32 home_default; /* HOME_DEFAULT of the menu that wrote this */
    char collection[COLLECTION_NAME_MAX + 1U]; /* the open one */
    u32 search_length;
    char search_query[(SEARCH_MAX + 3U) & ~3U];
    u32 line_bytes; /* behind this record: bird-return-row.h */
};

struct frame_resume_state {
    u64 descriptor_hash_a;
    u64 descriptor_hash_b;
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
    u32 scroll_offset;
    u32 recent_loaded;
    u32 recent_limit;
    u32 recent_count;
    u32 recent_compact_due;
    u32 recent_items[RECENT_MAX];
    u32 favorite_place_count;
    u32 favorite_places[FAVORITE_PLACES_MAX];
    u32 pictures; /* the list showed pictures */
    /* Read one extra byte to reject trailing data even for a full card. */
    u8 favorites[CATALOG_FAVORITES_BYTES + 1U];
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
static int return_y;
static int return_rows = RETURN_ROWS;
static int fb_fd = -1;
#ifdef BIRD_STATIC_BASE_PATH
static const u8 *static_base;
static int static_base_fd = -1;
static u64 static_base_read; /* bytes at its end known to be in memory */
#endif
static u32 framebuffer_path;
static u64 framebuffer_mismatch_mask;
static int input_fd = -1;
static int power_event_fd = -1;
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
static int catalog_watch_fd = -1;
static u64 catalog_refresh_ms; /* when to read the card's list again, 0: not due */
static u64 next_power_event_retry;
static u64 power_event_retry_ms = AUX_RETRY_INITIAL_MS;
static u32 power_event_retry_count;
static int storage_signal_disabled;
static int storage_handoff_signaled;
static int storage_probe_attempted;
static int power_event_disabled;
static u64 input_ready_ms;
static u32 view;
static u32 selection;
static u32 active_system;
static u32 active_media_category;
static u32 media_section;
static int storage_ready;
static int lock_known; /* menu_lock and person_id are what the card says */
/* The optional unlock code: four buttons being pressed, for a new one or to unlock. */
#define CODE_NONE 0U
#define CODE_NEW 1U
#define CODE_UNLOCK 2U
#define CODE_LENGTH 4U
static u32 code_state;
static u32 code_length;
static char code_typed[CODE_LENGTH + 1U];
static char code_note[MENU_TEXT_MAX + 12U];
static int code_wrong;
static __attribute__((noinline, minsize)) void start_code(u32 state);
static __attribute__((noinline, minsize)) void press_code(u16 code);
static int favorites_loaded;
static int favorites_unresolved;
static u32 favorite_count;
static u8 favorites[CATALOG_FAVORITES_BYTES];
/* The rest is still zero from process start. A shorter catalog must
 * not hide old favorite bits from a later clear or a frame restore. */
static u32 favorite_span = (CATALOG_ENTRY_COUNT + 7U) / 8U;
static u16 favorite_indices[CATALOG_ENTRY_CAPACITY];
/* Search (bird-search.h): what was typed, the games that match, the lit key.
 * The selection is a result, or SEARCH_KEYS on the keyboard. */
#define SEARCH_ROWS 4U
#define SEARCH_KEYS 0xffffffffU
static char search_query[SEARCH_MAX];
static u32 search_length;
static u32 search_count;
static u32 search_key;
static u16 search_result[CATALOG_ENTRY_CAPACITY];
#define SEARCH_KEY_LIMIT 38U
static void search_run(void);
static u64 next_favorites_retry;
static u64 favorites_retry_ms = FAVORITES_RETRY_INITIAL_MS;
static u32 favorites_retry_count;
/* Anything that opens, as one number. The top byte says what it is, the rest
 * is its index in the catalogue or the menu, so a game is its plain index. */
#define ITEM_MEDIA (1U << 24)
#define ITEM_NODE (2U << 24)
#define ITEM_SYSTEM (3U << 24)
#define ITEM_CATEGORY (4U << 24)
#define ITEM_COLLECTION (5U << 24)
#define ITEM_NEW_COLLECTION (6U << 24)
#define ITEM_HOME (7U << 24) /* a Home row of the "Add to" page */
#define ITEM_INDEX 0xffffffU
#define ITEM_NONE 0xffffffffU
/* Favorites that aren't games. */
static u32 favorite_places[FAVORITE_PLACES_MAX];
static u32 favorite_place_count;
static u32 favorite_removed = ITEM_NONE;
/* The selection to restore after a failed read, in the current catalog. */
static u32 retry_favorite = ITEM_NONE;
static void restore_retry_favorite(void);
enum { MOVE_NONE, MOVE_ARRANGING, MOVE_HOLDING };
static u8 move_mode, move_once; /* bird-move.h */
static int move_still(void);
static int move_end(void);
/* Names are shown in capitals, the only letters the menu has for names. */
static char collection_file[COLLECTION_MAX][COLLECTION_NAME_MAX + 1U];
static char collection_label[COLLECTION_MAX][COLLECTION_NAME_MAX + 1U];
static u32 collection_count;
static int collections_read;
/* The open one, by name: a new look at the folder can move its number. */
static char open_name[COLLECTION_NAME_MAX + 1U];
static u32 open_items[OPEN_ROWS_MAX];
static u32 open_count;
static u32 open_section; /* opened from Read or Watch: only what belongs there, else 0 */
static u8 open_by_name;  /* it is in the order of the names */
static u8 shelf_shown;   /* Read or Watch has a collection (bird-shelf.h) */
static u8 shelf_known;   /* which those are is as the card has it */
/* The "Add to" page: what it adds, what it is in, and the row it came from. */
static u32 add_item, add_members, add_view, add_selection;

/* Newest first. Counts what the card holds, up to RECENT_MAX; recent_limit is
 * how many of them show. */
static u32 recent_items[RECENT_MAX];
static u32 recent_count;
static u32 recent_limit = RECENT_DEFAULT;
static int recent_loaded;
static int recent_compact_due;
/* On a page of the tree selection is the node, elsewhere the row. */
struct menu_place {
    u32 view, selection, active_system, active_media_category, media_section, page;
};
/* Where Recent was opened, to go back there. After a game that is gone, and
 * back means its row on Home. */
static struct menu_place recent_origin = {
    VIEW_MENU, MENU_NODE_RECENT, 0U, 0U, 0U, MENU_NODE_HOME};
/* Recent can open over Search. Each needs its own way back. */
static struct menu_place search_origin;
/* Search opened from the quick panel returns to the place under it. */
static u8 search_from_panel;
static int menu_press_woke; /* the last press lit a dimmed panel */
static int menu_armed;      /* Menu is down alone: it acts when let go */
static u64 menu_down_ms;
static s64 menu_down_us; /* the kernel's stamp: how long it was held */
#define MENU_TAP_MS 500U /* held longer it was meant as something else */
static void menu_cancel(void);
static struct pending_launch_state pending_launch;
static u8 welcome_due; /* a new card's first menu opens the welcome */
static u32 pending_replacement;
static u32 pending_render_invalid;
static u64 footer_background[(MENU_TOP_BAR_WIDTH * MENU_FOOTER_H) / 2U];
static int footer_background_captured;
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
static int scroll_x; /* where that text stands, and in how many letters */
static u32 scroll_letters;

__attribute__((noinline, minsize)) static void probe_storage(void);
static void compact_recent(void);
/* bird-menu-extras.h */
#define CHIME_SOUND 3U    /* the menu sound's choice; above it, haptics */
#define CHIME_HAPTICS 4U
static u8 chime_mode;     /* 0: silent and still */
static int haptic_fd = -1;
static u8 chime_known;    /* the card has said which */
static u8 clips_on;
/* Something drawn over the menu: the screensaver or the quick panel. */
#define SAVER_PICTURE 1U
#define SAVER_PANEL 2U
#define SAVER_DETAILS 3U /* a game's page (bird-details.h) */
static u8 saver;
static int start_saver(void);
static void stop_saver(void);
/* bird-level.h: what is up, the volume bar or a small message (bird-toast.h), and that
 * it redirected the drawing itself. */
enum { LEVEL_BAR = 1, LEVEL_TOAST };
static u8 level_up, level_owns;
static u8 framebuffer_drawn; /* since the copy last went to the screen */
/* A look whose rows go down to where the small message stands says here where it has just
 * drawn the chosen one, from its first line to the one after its last. */
static struct { int y0, y1; u32 row; u8 view; } chosen_at;
static __attribute__((unused)) void look_chosen(int y0, int y1);
static void level_clear(void);
/* The game that was left still closes (bird-closing.h). */
static u8 closing;
static int closing_holds(const struct pending_launch_state *launch, int leave);
static void closing_moved(void);
static void chime(char what);
static void restart_chime(void);
static void haptic_set(u32 strength);
static void haptic_tick(void);
static void clip_stop(void);
__attribute__((unused)) static const char *selected_status = "DIRECT FRAMEBUFFER READY";

#define MENU_SEARCH_IN_PANEL 1
#define MENU_HOME_STYLE
static u8 home_made; /* Home was made from the card (bird-home-style.h) */
static u32 held_press; /* 1 + the row of a tile not yet known that A was on */
static u8 home_made_of;  /* the style Home was made in */
static u8 home_changed; /* the start archive has yet to hear of Home's style or tiles */
static void read_jobs_state(void); /* bird-marks.h */
#define MENU_JOBS_LOOK() read_jobs_state()
#include "bird-menu-tree.h"

/* The page of the tree on screen (docs/MENU.md). Its rows are the nodes that
 * have something behind them. Home keeps all nine at their place and mutes the
 * ones without. */
static u32 menu_page;
static int catalog_runtime_active;
static u8 menu_row[MENU_ROWS_MAX];
static u32 menu_row_count;
static u32 menu_row_muted; /* a bit a tile, on Home only */

/* A page that another program fills (bird-page.h): what its rows are besides
 * their text. Empty until such a page is opened. */
#define PAGE_ID_MAX 15U
#define SERVED_HEADING 1U /* the highlight passes it */
#define SERVED_MUTED 2U
#define SERVED_CHANGES 4U /* left and right change it where it stands */
#define SERVED_SMALL 8U   /* the value in small letters */
#define SERVED_SELECT 16U /* the highlight goes here */
#define SERVED_NONE 255U
static struct served_row {
    const char *id, *label, *a, *x, *note; /* a, x: what the buttons do, or "" */
    u8 flags, bars;                /* bars: a signal, 1 to 4 */
} served[MENU_SERVED];
enum { PAGE_CLOSED, PAGE_DUE, PAGE_ASKED, PAGE_SHOWN };
static u8 page_state;
static int served_row(u32 node) { return node >= SERVED_FIRST; }
/* Multiplayer lists the systems two handhelds can play together, and no others. */
static u8 together;
static u32 together_from; /* the game its page was opened on */
static u32 page_node;
static u8 page_backs;     /* the program has a page of its own for B to go back to */
static u8 page_comes_back; /* opened again by the next menu */
static const char *page_note;
static const char *page_name(u32 node);
static int page_tell(char what);
static void page_open(u32 node);
static u32 served_land(u32 row, int direction);
static void together_read(void);
static void together_open(void);
static void together_choose(u32 game);
static int pictures_installed; /* the scraper is one of the installed apps */
/* The choices of the setting, in the order of menu.tsv. */
#define PICTURES_BESIDE 0U
#define PICTURES_BEHIND 1U
#define PICTURES_ROWS 2U
#define PICTURES_OFF 3U
/* The setting's last choice: beside, with the short video after the picture. */
#define PICTURES_VIDEO 4U
static u32 pictures_mode;
static void set_pictures(u32 value) {
    clips_on = value == PICTURES_VIDEO;
    pictures_mode = clips_on ? PICTURES_BESIDE : value;
}
#define BESIDE_CLOSED 0
#define BESIDE_SLIDING 1
#define BESIDE_OPEN 2
static int beside;
static int behind; /* a picture stands in place of the wallpaper */
static int view_takes_pictures(void);
/* A setting row shows its value once the card has been read. */
static char setting_text[SETTING_COUNT][MENU_ROW_MAX + 4U];
static u8 setting_value[SETTING_COUNT];
#define SETTING_UNKNOWN 0xffU
/* Percent for one press on the quick panel's brightness row. The setting's
 * word is the one the button program reads too (bird-menu-dim.h). */
static u8 light_step = BIRD_STEP;
static int setting_failed;
/* What a row about the handheld says, once its page has been open. */
static char info_text[MENU_INFO_COUNT][MENU_TEXT_MAX + 12U]; /* a whole shortcut row */
static int left_known; /* the time-left row has a number */
static u32 card_state; /* of the second card, in card_states */
static int card_watched;
#ifdef BIRD_TILE_WORD
static int tile_word_fd = -1;
#endif
/* The texts on screen, once the card has said which. */
#define LANGUAGE_UNKNOWN 0xffU
static u32 language = LANGUAGE_UNKNOWN;
static int use_language(u32 choice);
/* A place opened from Favorites: row + 1, and the page B goes back from. */
static u32 favorite_exit;
#define EXIT_TO_COLLECTION 0x8000U
#define EXIT_TO_HOME 0x4000U

/* Five-wide uppercase bitmap alphabet plus the exact punctuation this UI uses. */
/* Index by printable byte. Unassigned slots have the blank glyph's rows. The
 * small letters stand for the letters with a mark that other languages need, in
 * the order of ACCENTED in generate-launcher-menu.py. No name holds one. */
static const struct glyph font['x' - ' ' + 1] = {
    ['!' - ' '] = {{4, 4, 4, 4, 4, 0, 4}},
    ['%' - ' '] = {{17, 18, 4, 8, 19, 17, 0}},
    ['&' - ' '] = {{12, 18, 20, 8, 21, 18, 13}},
    ['\'' - ' '] = {{4, 4, 0, 0, 0, 0, 0}},
    ['(' - ' '] = {{2, 4, 8, 8, 8, 4, 2}},
    [')' - ' '] = {{8, 4, 2, 2, 2, 4, 8}},
    ['*' - ' '] = {{0, 21, 14, 31, 14, 21, 0}},
#ifdef BIRD_DEVICE_NO_STICKS
    /* The in-menu D-pad setting shows the button combination in its note. */
    ['+' - ' '] = {{0, 4, 4, 31, 4, 4, 0}},
#endif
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
    ['a' - ' '] = {{4, 14, 17, 31, 17, 17, 17}}, /* Á */
    ['b' - ' '] = {{4, 14, 17, 31, 17, 17, 17}}, /* À */
    ['c' - ' '] = {{10, 14, 17, 31, 17, 17, 17}}, /* Â */
    ['d' - ' '] = {{22, 14, 17, 31, 17, 17, 17}}, /* Ã */
    ['e' - ' '] = {{4, 31, 16, 30, 16, 16, 31}}, /* É */
    ['f' - ' '] = {{10, 31, 16, 30, 16, 16, 31}}, /* Ê */
    ['g' - ' '] = {{4, 14, 4, 4, 4, 4, 14}}, /* Í */
    ['h' - ' '] = {{4, 14, 17, 17, 17, 17, 14}}, /* Ó */
    ['i' - ' '] = {{10, 14, 17, 17, 17, 17, 14}}, /* Ô */
    ['j' - ' '] = {{22, 14, 17, 17, 17, 17, 14}}, /* Õ */
    ['k' - ' '] = {{4, 17, 17, 17, 17, 17, 14}}, /* Ú */
    ['l' - ' '] = {{22, 17, 25, 21, 19, 17, 17}}, /* Ñ */
    ['m' - ' '] = {{14, 17, 16, 16, 17, 14, 4}}, /* Ç */
    ['n' - ' '] = {{4, 31, 16, 30, 16, 16, 31}}, /* È */
    ['o' - ' '] = {{4, 14, 4, 4, 4, 4, 14}}, /* Ì */
    ['p' - ' '] = {{4, 14, 17, 17, 17, 17, 14}}, /* Ò */
    ['q' - ' '] = {{4, 17, 17, 17, 17, 17, 14}}, /* Ù */
    ['r' - ' '] = {{0, 14, 17, 31, 17, 17, 17}}, /* Ä */
    ['s' - ' '] = {{0, 14, 17, 17, 17, 17, 14}}, /* Ö */
    ['t' - ' '] = {{0, 17, 17, 17, 17, 17, 14}}, /* Ü */
    ['u' - ' '] = {{0, 31, 16, 30, 16, 16, 31}}, /* Ë */
    ['v' - ' '] = {{10, 14, 4, 4, 4, 4, 14}}, /* Î */
    ['w' - ' '] = {{0, 14, 4, 4, 4, 4, 14}}, /* Ï */
    ['x' - ' '] = {{10, 17, 17, 17, 17, 17, 14}}, /* Û */
};
/* What those have above the seven rows of every letter. Ç has nothing there. */
static const u8 font_mark[] = {2, 8, 4, 13, 2, 4, 2, 2, 4, 13, 2, 13, 0,
                               8, 8, 8, 8, 10, 10, 10, 10, 4, 10, 4};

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
    u64 return_scratch_bytes;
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
static long bird_profile_storage_open_result;
static long bird_profile_config_open_result;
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
    if (framebuffer_path == FRAMEBUFFER_PATH_RETURN) {
        bird_profile.return_scratch_bytes += stored_pixels * bytes;
        return;
    }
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
    u32 ordered_initials;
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
    CATALOG_ORDERED_INITIALS,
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
    CATALOG_ORDERED_INITIALS,
    CATALOG_CONTENT_ID_A,
    CATALOG_CONTENT_ID_B,
};

/* Keep every runtime consumer behind this fixed-index interface. Generated
 * strings live in one immutable pool and fixed-width arrays carry only byte
 * offsets or scalar fields; no catalog pointer table needs relocation. These
 * accessors remain in the launcher translation unit so the optimizer can
 * inline each pool lookup completely. */
__attribute__((noinline, minsize)) static const char *catalog_system_name(u32 index) {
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

__attribute__((noinline, minsize)) static const char *catalog_entry_name(u32 index) {
    return catalog.pool + catalog.entry_name_offsets[index];
}

static const char *catalog_entry_path(u32 index) {
    return catalog.pool + catalog.entry_path_offsets[index];
}

static u32 catalog_entry_system(u32 index) {
    return catalog.entry_systems[index];
}

__attribute__((noinline, minsize)) static const char *catalog_media_category_name(u32 index) {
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

__attribute__((noinline, minsize)) static const char *catalog_media_entry_name(u32 index) {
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

static long sys_pwrite(int fd, const void *buffer, u64 length, u64 offset) {
    return syscall6(68, fd, (long)buffer, (long)length, (long)offset, 0, 0);
}

static long sys_pread(int fd, void *buffer, u64 length, u64 offset) {
    return syscall6(67, fd, (long)buffer, (long)length, (long)offset, 0, 0);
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

static void discard_pages(const void *address, u64 length) {
    (void)syscall6(233, (long)address, (long)length, MADV_DONTNEED, 0, 0, 0);
}

/* Read a file mapping now. A card that can't deliver it is an error here and
 * would be a SIGBUS at the first access. */
__attribute__((noinline, minsize)) static long populate_pages(const void *address, u64 length) {
    return syscall6(233, (long)address, (long)length, MADV_POPULATE_READ,
                    0, 0, 0);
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

__attribute__((noinline, minsize)) static void sys_nanosleep(s64 nanoseconds) {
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

__attribute__((noinline, minsize)) static int string_equal(const char *left, const char *right) {
    while (*left && *left == *right) {
        BIRD_PROFILE_DEEP_STRING_BYTE();
        left++;
        right++;
    }
    BIRD_PROFILE_DEEP_STRING_BYTE();
    return *left == *right;
}

__attribute__((noinline, minsize)) static int string_starts_with(const char *text, const char *prefix) {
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
    bird_profile_storage_open_result = 0;
    bird_profile_config_open_result = 0;
#endif
}

/* The library index replaces the card's list while the menu may be open. The
 * folder is watched, not the file, because a new card has no list yet. The
 * early menu can only name the folder before switch_root; the watch belongs to
 * the folder itself and stays. Without it, the next menu shows the new list. */
static void watch_card_catalog(void) {
    if (catalog_watch_fd >= 0 || config_dir_fd < 0) return;
    catalog_watch_fd = (int)sys_inotify_init1(O_NONBLOCK | O_CLOEXEC);
    if (catalog_watch_fd < 0) return;
    if (sys_inotify_add_watch(catalog_watch_fd,
                              "/storage/bird-data/Bird/state",
                              IN_MOVED_TO) < 0) {
        sys_close(catalog_watch_fd);
        catalog_watch_fd = -1;
    }
}

/* The early process receives its edge when the card's storage is complete at
 * /storage, and init moves that mount below the final root only after the
 * acknowledgement. The descriptors stay with the mount. A final-root process
 * has no edge and finds the same paths. Each process gets exactly one
 * acquisition attempt; failure is a readiness-contract failure, never a
 * polling mode. */
static void acquire_storage_anchors_once(void) {
    long storage = sys_open(LIVE_STORAGE_ROOT, O_RDONLY | O_NONBLOCK);
    long config = sys_open("/storage/bird-data/Bird/state",
                           O_RDONLY | O_NONBLOCK);
    storage_dir_fd = (int)storage;
    config_dir_fd = (int)config;
#ifdef BIRD_PROFILE
    bird_profile_storage_open_result = storage;
    bird_profile_config_open_result = config;
    if (storage >= 0)
        bird_profile_storage_dir_source = PROFILE_STORAGE_SOURCE_LIVE;
    if (config >= 0)
        bird_profile_config_dir_source = PROFILE_STORAGE_SOURCE_LIVE;
#endif
}

__attribute__((noinline, minsize)) static int anchored_dirfd(const char *path, const char **relative) {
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

__attribute__((noinline, minsize)) static long fixed_unlink(const char *path) {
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
__attribute__((noinline, minsize)) static u32 catalog_path_supported(const char *path) {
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

/* After the first game stdout is a file on the card. Gather each record so
 * it costs one write there. Every record ends in a newline, which flushes. */
static char log_line[256];
static u32 log_line_used;

static void log_flush(void) {
    if (!log_line_used) return;
    BIRD_PROFILE_DIAGNOSTIC(log_line_used);
    sys_write(1, log_line, log_line_used);
    log_line_used = 0U;
}

__attribute__((noinline, minsize)) static void log_character(char character) {
    log_line[log_line_used++] = character;
    if (character == '\n' || log_line_used == sizeof(log_line)) log_flush();
}

static __attribute__((noinline)) void log_text(const char *text) {
    while (*text) log_character(*text++);
}

static __attribute__((noinline)) void log_number(u64 value) {
    char digits[20];
    u32 count = 0U;
    do {
        digits[count++] = (char)('0' + value % 10U);
        value /= 10U;
    } while (value);
    while (count) log_character(digits[--count]);
}

__attribute__((noinline, minsize)) static u64 boot_ms(void) {
    struct timespec now;
    if (sys_clock_gettime(&now) < 0) return 0;
    return (u64)now.sec * 1000UL + (u64)(now.nsec / 1000000L);
}

/* Menu dimming ------------------------------------------------------------
 *
 * One deadline a minute after the last press, one wakeup, then nothing. The
 * brightness file stays open, so the press that ends it needs only an unlink
 * and a write before it is handled like any other press. When a volume key,
 * the lid or bird-dim restores the light instead, the backlight's own uevent
 * arrives on the battery socket and the minute starts again. */
#define MENU_DIM_WAIT_FOR_INPUT ((u64)-1)

static int backlight_dir_fd = -1;
static int menu_dim_light_fd = -1;
static u32 menu_dim_level;         /* raw level to restore, 0 while lit */
static u64 menu_dim_deadline_ms;   /* 0: start counting at the next wait */

__attribute__((noinline, minsize)) static u32 read_menu_dim_number(int fd) {
    char text[8];
    long count = sys_pread(fd, text, sizeof(text), 0U);
    u32 value = 0U;
    long index;
    for (index = 0; index < count && text[index] >= '0' &&
                    text[index] <= '9'; index++)
        value = value * 10U + (u32)(text[index] - '0');
    return value;
}

__attribute__((noinline, minsize)) static int write_menu_dim_number(int fd, u32 value) {
    char text[8];
    u32 at = sizeof(text);
    text[--at] = '\n';
    do {
        text[--at] = (char)('0' + value % 10U);
        value /= 10U;
    } while (value && at);
    return sys_pwrite(fd, text + at, sizeof(text) - at, 0U) ==
           (long)(sizeof(text) - at);
}

static int open_menu_light(void) {
    if (menu_dim_light_fd < 0)
        menu_dim_light_fd = (int)syscall6(56, backlight_dir_fd,
                                          (long)"brightness",
                                          O_RDWR | O_CLOEXEC, 0, 0, 0);
    return menu_dim_light_fd >= 0;
}

/* Someone else may already have restored the level and moved it since. Then
 * the record is gone and there is nothing to write. */
static __attribute__((noinline)) void light_menu(void) {
    if (menu_dim_level && fixed_unlink(MENU_DIM_RECORD) == 0)
        (void)write_menu_dim_number(menu_dim_light_fd, menu_dim_level);
    menu_dim_level = 0U;
    menu_dim_deadline_ms = 0U;
}

static __attribute__((noinline, minsize)) u32 read_menu_dim_record(void) {
    u32 level;
    int fd = (int)fixed_open(MENU_DIM_RECORD, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 0U;
    level = read_menu_dim_number(fd);
    sys_close(fd);
    return level;
}

static u64 menu_sleep_ms; /* 0: not planned */

static void notice_menu_light(void) {
    if (!menu_dim_level || read_menu_dim_record()) return;
    menu_dim_level = 0U;
    menu_sleep_ms = 0U; /* someone is here */
    menu_dim_deadline_ms = 0U;
}

/* Keep the panel's own directory before the early root loses /sys. A record
 * here means the previous launcher died while dimmed. */
static __attribute__((noinline)) void open_menu_dim(void) {
    if (backlight_dir_fd < 0)
        backlight_dir_fd = (int)sys_open(BIRD_DEVICE_BACKLIGHT_DIRECTORY,
                                         O_RDONLY | O_NONBLOCK);
    menu_dim_level = read_menu_dim_record();
    if (menu_dim_level && !open_menu_light()) menu_dim_level = 0U;
    light_menu();
}

/* Reads up to size - 1 bytes and ends them with a 0. Returns the length. */
static __attribute__((noinline, minsize)) long read_small_file(const char *path, char *text, u64 size) {
    long count;
    int fd = (int)fixed_open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    text[0] = 0;
    if (fd < 0) return fd;
    count = sys_read(fd, text, size - 1U);
    sys_close(fd);
    text[count > 0 ? count : 0] = 0;
    return count;
}

/* Do not replace a file another writer saved while we were making or
 * restoring a copy. The first menu may still have the early root. */
static __attribute__((noinline, minsize)) long move_to_free_name(const char *from, const char *to) {
    const char *old_name, *new_name;
    int old_dir = anchored_dirfd(from, &old_name);
    int new_dir = anchored_dirfd(to, &new_name);
    BIRD_PROFILE_FILESYSTEM();
    return syscall6(276 /* renameat2 */, old_dir, (long)old_name, new_dir,
                    (long)new_name, 1 /* RENAME_NOREPLACE */, 0);
}

/* 1 moved, 0 a previous copy, -1 leave the setting alone. These settings
 * only go aside when nonempty. A directory or an empty file cannot count. */
static __attribute__((noinline, minsize)) int keep_bad_setting(const char *path, const char *aside) {
    char byte[2];
    long moved = move_to_free_name(path, aside);
    if (moved == 0) return 1;
    if (moved == -17 /* EEXIST */ && read_small_file(aside, byte, sizeof(byte)) > 0) return 0;
    return -1;
}

/* The menu of a start still has the early root, where /run and /proc have
 * moved away, so such paths go through the storage folder it holds open. */
#define LIVE_ROOT LIVE_STORAGE_ROOT "/.."

/* What Auto sleep is until someone chooses: off in a development build, 10
 * minutes in a release build. Every choice is written down, off too, so it
 * survives an update to the other kind. payload.py sets the 1. */
#ifndef BIRD_RELEASE_BUILD
#define BIRD_RELEASE_BUILD 0
#endif
#define AUTO_SLEEP_DEFAULT (BIRD_RELEASE_BUILD ? 2U : 0U)

static u32 read_setting(u32 index);

/* Hardware > Sleep > Auto sleep. A menu nobody touches sleeps, as with
 * Quit > Sleep. The setting is read once, when the menu goes dim, and one
 * deadline follows: an idle menu wakes no more often than before. */
static u8 menu_slept;     /* a deadline passed while the handheld slept */

static __attribute__((noinline, minsize)) void plan_menu_sleep(void) {
    const char *text = menu_setting[SETTING_AUTO_SLEEP].choice[
        read_setting(SETTING_AUTO_SLEEP)].value;
    u64 minutes = 0U;
    while (*text) minutes = minutes * 10U + (u64)(*text++ - '0');
    menu_sleep_ms = minutes ? boot_ms() + minutes * 60000U : 0U;
}

/* On a cable there is nothing to save, so look again later. The lid or the
 * power button can put the handheld to sleep with this menu still running,
 * and a second request would wake it: then wait, and after the wake give a
 * whole wait again. */
static __attribute__((noinline, minsize)) int menu_sleep_due(long poll_result) {
    char online[2];
    if (poll_result != 0 || !menu_sleep_ms || boot_ms() < menu_sleep_ms)
        return 0;
    plan_menu_sleep();
    if (read_small_file(LIVE_ROOT "/run/bird/standby.state", online, sizeof(online)) >= 0) {
        menu_slept = 1;
        return 0;
    }
    if (menu_slept) {
        menu_slept = 0;
        return 0;
    }
    return read_small_file(LIVE_ROOT "/sys/class/power_supply/axp20x-usb/online",
                           online, sizeof(online)) > 0 && online[0] == '0';
}

static int menu_dim_allowed(void) {
    char record[MENU_DIM_SETTING_BYTES + 1];
    long count;
    int fd = (int)fixed_open(MENU_DIM_SETTING, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 1;
    count = sys_read(fd, record, sizeof(record));
    sys_close(fd);
    return !menu_dim_turned_off(record, count);
}

/* A screensaver shows this long before the screen dims. */
#define SAVER_BEFORE_DIM_MS 240000UL

static __attribute__((noinline, minsize)) void dim_menu(void) {
    u32 level;
    int fd;
    int recorded;
    if (!saver && start_saver()) {
        menu_dim_deadline_ms = boot_ms() + SAVER_BEFORE_DIM_MS;
        return;
    }
    menu_dim_deadline_ms = MENU_DIM_WAIT_FOR_INPUT;
    if (backlight_dir_fd < 0 || !menu_dim_allowed() || !open_menu_light())
        return;
    level = read_menu_dim_number(menu_dim_light_fd);
    if (level <= MENU_DIM_RAW) return;
    fd = (int)fixed_create(MENU_DIM_RECORD,
                           O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (fd < 0) return;
    recorded = write_menu_dim_number(fd, level);
    sys_close(fd);
    if (recorded && write_menu_dim_number(menu_dim_light_fd, MENU_DIM_RAW))
        menu_dim_level = level;
    else
        fixed_unlink(MENU_DIM_RECORD);
}

static u64 menu_dim_poll_timeout(u64 timeout_ms) {
    u64 now;
    u64 wait;
    u64 deadline;
    if (menu_dim_level || menu_dim_deadline_ms == MENU_DIM_WAIT_FOR_INPUT) {
        if (!menu_sleep_ms) return timeout_ms;
        now = boot_ms();
        deadline = menu_sleep_ms;
    } else {
        now = boot_ms();
        if (!menu_dim_deadline_ms)
            menu_dim_deadline_ms = now + MENU_DIM_AFTER_MS;
        deadline = menu_dim_deadline_ms;
        /* Behind a screensaver the sleep may come first. */
        if (saver && menu_sleep_ms && menu_sleep_ms < deadline)
            deadline = menu_sleep_ms;
    }
    wait = deadline > now ? deadline - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* Only a wait that ran out can be the deadline. */
static int service_menu_dim(long poll_result) {
    if (poll_result != 0 || menu_dim_level || !menu_dim_deadline_ms ||
        menu_dim_deadline_ms == MENU_DIM_WAIT_FOR_INPUT ||
        boot_ms() < menu_dim_deadline_ms)
        return 0;
    dim_menu();
    /* The sleep counts from the first idle minute, whatever is on the screen. */
    if (!menu_sleep_ms) {
        menu_slept = 0;
        plan_menu_sleep();
    }
    if (recent_compact_due) compact_recent();
    return 1;
}

static int menu_button_seen;

/* Any button counts, also one the menu ignores. Stick noise does not. */
static void note_menu_input(const struct input_event *event) {
    if (event->type != EV_KEY) return;
    if (catalog_refresh_ms) catalog_refresh_ms = boot_ms() + CATALOG_QUIET_MS;
    if (event->value != 1) return;
    menu_button_seen = 1;
    menu_sleep_ms = 0U;
    menu_press_woke = menu_dim_level != 0U;
    if (menu_dim_level) light_menu();
    menu_dim_deadline_ms = 0U;
}

#ifdef BIRD_PROFILE
static const char *bird_profile_storage_source_name(u32 source) {
    if (source == PROFILE_STORAGE_SOURCE_LIVE) return "live";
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
        log_text(" open_errno=");
        log_number(bird_profile_storage_errno(
            bird_profile_storage_open_result));
    } else if (stage == PROFILE_STORAGE_STAGE_CONFIG_DIR) {
        log_text(" open_errno=");
        log_number(bird_profile_storage_errno(
            bird_profile_config_open_result));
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
    bird_profile_write_text(" return_scratch_bytes=");
    bird_profile_write_number(bird_profile.return_scratch_bytes);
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
    bird_profile_write_text(" return_scratch_bytes=");
    bird_profile_write_number(bird_profile.return_scratch_bytes);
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
 * graph.
 */
__attribute__((noinline, minsize)) static int read_charging_state(void) {
    char value[32];
    long fd = fixed_open("/sys/class/power_supply/battery/status",
                         O_RDONLY | O_NONBLOCK);
    long count;

    if (fd < 0) return -1;
    count = sys_read((int)fd, value, sizeof(value) - 1U);
    sys_close((int)fd);
    if (count <= 0) return -1;
    value[count] = 0;
    return string_starts_with(value, "Charging") ? 1 : 0;
}

__attribute__((noinline, minsize)) static int read_battery_percent_path(const char *path) {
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
    return read_battery_percent_path("/sys/class/power_supply/battery/capacity");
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

#include "bird-marks.h"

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

__attribute__((noinline, minsize)) static int poll_descriptor_failed(short revents) {
    return (revents & (POLLERR | POLLHUP | POLLNVAL)) != 0;
}

__attribute__((noinline, minsize)) static int input_drain_allows_pending_dispatch(long terminal_result,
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

__attribute__((noinline, minsize)) static void schedule_power_event_retry(const char *reason) {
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

__attribute__((noinline, minsize)) static void try_power_event_open_at(u64 now, int time_sampled) {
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

static int uevent_has(const char *event, u64 length, const char *subsystem) {
    u64 offset = 0;
    while (offset < length) {
        const char *field = event + offset;
        u64 field_length = string_length(field);
        if (string_equal(field, subsystem)) return 1;
        offset += field_length + 1U;
    }
    return 0;
}

static int is_power_supply_uevent(const char *event, u64 length) {
    return uevent_has(event, length, "SUBSYSTEM=power_supply");
}

static void mark_first_frame(void) {
    long fd = fixed_create(FIRST_FRAME_MARKER,
                           O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd >= 0) {
        /* A menu that isn't ours names itself (docs/FRONTENDS.md). */
        LOOK(sys_write((int)fd, LOOK_NAME "\n", sizeof(LOOK_NAME));)
        sys_close((int)fd);
        BIRD_PROFILE_FIRST_FRAME_MARKED();
    }
}

__attribute__((noinline, minsize)) static int write_exact(int fd, const char *buffer, u64 length) {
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

__attribute__((noinline, minsize)) static u32 catalog_find_entry_by_path(const char *line, u32 length) {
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

__attribute__((noinline, minsize)) static int bitmap_is_favorite(const u8 *bitmap, u32 catalog_index) {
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

static u32 game_index_lower_bound(const u16 *indices, u32 count, u32 catalog_index) {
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
    position = game_index_lower_bound(favorite_indices, favorite_count, catalog_index);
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

/* Anything that can be opened has one address, as a line of text: the path of
 * a game or a media file, system:, listen:, read: or watch: and a name, or the
 * menu's own app: and menu- names. Recent and Favorites keep those lines on the
 * card, so a rescan can move every index and a missing thing costs nothing. */
static const char *const item_prefix[] = {
    "/", "app:", "menu-", "system:", "listen:", "read:", "watch:"};
#define ITEM_PREFIX_SYSTEM 3U
#define ITEM_PREFIX_LISTEN 4U
#define ITEM_PREFIX_COUNT 7U

static __attribute__((noinline, minsize)) int item_exists(u32 item) {
    u32 index = item & ITEM_INDEX;
    switch (item >> 24) {
    case 0U: return index < catalog.entry_count;
    case ITEM_MEDIA >> 24: return index < catalog.media_entry_count;
    case ITEM_NODE >> 24:
        return (index && index < menu_node_count) ||
               (index >= HOME_TILE_FIRST && index < MENU_NODES_ALL);
    case ITEM_HOME >> 24: return index < 3U;
    case ITEM_SYSTEM >> 24: return index < catalog.system_count;
    case ITEM_CATEGORY >> 24: return index < catalog.media_category_count;
    case ITEM_COLLECTION >> 24: return index < collection_count;
    case ITEM_NEW_COLLECTION >> 24: return !index;
    default: return 0;
    }
}

static const char *menu_node_label(u32 node);

static const char *item_name(u32 item) {
    u32 index = item & ITEM_INDEX;
    if (!item_exists(item)) return 0;
    if (item < ITEM_MEDIA) return catalog_entry_name(index);
    if (item < ITEM_NODE) return catalog_media_entry_name(index);
    if (item < ITEM_SYSTEM) return menu_node_label(index);
    if (item < ITEM_CATEGORY) return catalog_system_name(index);
    if (item < ITEM_COLLECTION) return catalog_media_category_name(index);
    if (item < ITEM_NEW_COLLECTION) return collection_label[index];
    if (item >= ITEM_HOME)
        return index ? menu_word[WORD_MOVE] : menu_node[MENU_NODE_HOME].label;
    return menu_word[WORD_NEW_COLLECTION];
}

/* Returns the length of the line, 0 if it has none. */
static __attribute__((noinline, minsize)) u32 item_line(
    u32 item, char line[CATALOG_PATH_MAX_BYTES + 1U]) {
    u32 index = item & ITEM_INDEX, length = 0U;
    const char *prefix = "", *text;
    if (item < ITEM_MEDIA) text = catalog_entry_path(index);
    else if (item < ITEM_NODE) text = catalog_media_entry_path(index);
    else if (item < ITEM_SYSTEM)
        text = menu_node[index].app ? menu_node[index].app : menu_node[index].key;
    else if (item < ITEM_CATEGORY) {
        prefix = item_prefix[ITEM_PREFIX_SYSTEM];
        text = catalog_system_name(index);
    } else {
        prefix = item_prefix[ITEM_PREFIX_LISTEN +
                             catalog_media_category_section(index) -
                             CATALOG_MEDIA_SECTION_LISTEN];
        text = catalog_media_category_name(index);
    }
    if (!text) return 0U; /* a row made for one screen has nothing to stand for */
    if (item < ITEM_NODE && !catalog_path_supported(text)) return 0U;
    while (*prefix) line[length++] = *prefix++;
    while (*text && length < CATALOG_PATH_MAX_BYTES) line[length++] = *text++;
    return *text ? 0U : length;
}

/* What a line stands for on this card now, or ITEM_NONE. */
static __attribute__((noinline, minsize)) u32 find_item(const char *line,
                                                        u32 length) {
    u32 node;
    if (line_starts(line, length, "/")) {
        u32 game = catalog_find_entry_by_path(line, length);
        if (game < catalog.entry_count) return game;
        /* The media list has no path order. */
        if (line_starts(line, length, CATALOG_MEDIA_ROOT))
            for (u32 i = 0U; i < catalog.media_entry_count; i++)
                if (line_is(line, length, catalog_media_entry_path(i)))
                    return ITEM_MEDIA | i;
        return ITEM_NONE;
    }
    if ((node = find_menu_node(line, length))) return ITEM_NODE | node;
    if (line_starts(line, length, item_prefix[ITEM_PREFIX_SYSTEM])) {
        for (u32 i = 0U; i < catalog.system_count; i++)
            if (line_is(line + 7U, length - 7U, catalog_system_name(i)))
                return ITEM_SYSTEM | i;
        return ITEM_NONE;
    }
    for (u32 i = 0U; i < catalog.media_category_count; i++) {
        const char *prefix = item_prefix[ITEM_PREFIX_LISTEN +
                                         catalog_media_category_section(i) -
                                         CATALOG_MEDIA_SECTION_LISTEN];
        u32 skip = (u32)string_length(prefix);
        if (line_starts(line, length, prefix) &&
            line_is(line + skip, length - skip, catalog_media_category_name(i)))
            return ITEM_CATEGORY | i;
    }
    return ITEM_NONE;
}

static __attribute__((noinline, minsize)) int item_line_well_formed(const char *line, u32 length) {
    u32 i;
    for (i = 0U; i < ITEM_PREFIX_COUNT; i++)
        if (line_starts(line, length, item_prefix[i])) break;
    if (i == ITEM_PREFIX_COUNT) return 0;
    for (i = 0U; i < length; i++) {
        u8 byte = (u8)line[i];
        if (byte < 32U || byte == 127U) return 0;
    }
    return 1;
}

/* Games are a bitmap in catalogue order. Everything else a person marks is a
 * short list, shown before them in the order it was added. */
static u32 favorite_rows(void) {
    return favorite_place_count + favorite_count;
}

static __attribute__((noinline, minsize)) u32 favorite_item(u32 row) {
    if (row < favorite_place_count) return favorite_places[row];
    row -= favorite_place_count;
    return row < favorite_count ? favorite_indices[row] : ITEM_NONE;
}

static __attribute__((noinline, minsize)) int is_item_favorite(u32 item) {
    if (item < ITEM_MEDIA) return item < catalog.entry_count && is_favorite(item);
    for (u32 i = 0U; i < favorite_place_count; i++)
        if (favorite_places[i] == item) return 1;
    return 0;
}

/* False if there is no room. */
static __attribute__((noinline, minsize)) int set_item_favorite(u32 item, int enabled) {
    u32 at = 0U;
    if (item < ITEM_MEDIA) {
        set_favorite(item, enabled);
        return 1;
    }
    while (at < favorite_place_count && favorite_places[at] != item) at++;
    if (enabled) {
        if (at < favorite_place_count) return 1;
        if (at == FAVORITE_PLACES_MAX) return 0;
        favorite_places[favorite_place_count++] = item;
    } else if (at < favorite_place_count) {
        for (; at + 1U < favorite_place_count; at++)
            favorite_places[at] = favorite_places[at + 1U];
        favorite_place_count--;
    }
    return 1;
}

/* Things that open. Moving through the menu is not activity. */
static __attribute__((noinline, minsize)) int item_can_be_recent(u32 item) {
    return item_exists(item) &&
           (item < ITEM_NODE ||
            (item < ITEM_SYSTEM && menu_node[item & ITEM_INDEX].recent));
}

static int match_favorite_line(const char *line, u32 length, u8 *bitmap,
                               u32 *count) {
    u32 item = find_item(line, length);
    if (item == ITEM_NONE ||
        (item >= ITEM_NODE && item < ITEM_SYSTEM &&
         node_is_hidden(item & ITEM_INDEX)))
        return 0;
    if (item >= ITEM_MEDIA) return set_item_favorite(item, 1);
    if (!bitmap_is_favorite(bitmap, item)) {
        bitmap_set_favorite(bitmap, item, 1);
        (*count)++;
    }
    return 1;
}

static u32 catalog_favorites_bytes(void) {
    return (catalog.entry_count + 7U) / 8U;
}

/* Read the bitmap a word at a time. A sparse list only has to visit
 * the set bits. Pass no output to check a saved frame before using it. */
__attribute__((noinline, minsize)) static u32 read_favorite_bitmap(const u8 *bitmap, u16 *indices) {
    u32 bytes = catalog_favorites_bytes();
    u32 count = 0U;
    for (u32 at = 0U; at < bytes; at += 8U) {
        u64 bits = 0U;
        BIRD_PROFILE_DEEP_CATALOG_ITERATION();
        if (at + 8U <= bytes) {
            __builtin_memcpy(&bits, bitmap + at, sizeof(bits));
        } else {
            for (u32 i = at; i < bytes; i++)
                bits |= (u64)bitmap[i] << ((i - at) * 8U);
        }
        for (; bits; bits &= bits - 1U) {
            if (indices) indices[count] = (u16)(at * 8U + (u32)__builtin_ctzl(bits));
            count++;
        }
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

static __attribute__((noinline, minsize)) void load_favorite_line(const char *line, u32 stored_length,
                               u64 raw_length, u64 line_number,
                               int overflow, char last_byte, u8 *bitmap,
                               u32 *count) {
    u64 path_bytes = raw_length;
    u32 path_length = stored_length;

    /* Accept a single CR only as the terminator of a CRLF file. */
    if (path_bytes && last_byte == '\r') path_bytes--;
    if (!overflow && path_length && line[path_length - 1U] == '\r')
        path_length--;

    /* What nobody understands stays in the file too (preserve_unresolved_favorites). */
    if (overflow || path_bytes > CATALOG_PATH_MAX_BYTES) {
        favorites_unresolved = 1;
        log_favorite_line_issue(line_number, "over-limit", path_bytes);
        return;
    }
    if (!item_line_well_formed(line, path_length)) {
        if (path_length) favorites_unresolved = 1;
        log_favorite_line_issue(line_number,
                                path_length ? "malformed" : "empty",
                                path_bytes);
        return;
    }
    if (!match_favorite_line(line, path_length, bitmap, count)) {
        favorites_unresolved = 1;
        log_favorite_line_issue(line_number, "not-in-catalog", path_bytes);
    }
}

__attribute__((noinline, minsize)) static void clear_favorites(void) {
    u32 i;
    u32 bytes = catalog_favorites_bytes();
    if (bytes > favorite_span) favorite_span = bytes;
    for (i = 0; i < favorite_span; i++) favorites[i] = 0;
    favorite_count = 0;
    favorite_place_count = 0;
}

__attribute__((noinline, minsize)) static void schedule_favorites_retry(const char *stage, long error) {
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

__attribute__((noinline, minsize)) static void finish_favorites_load(const u8 *bitmap, u32 count,
                                  const char *result) {
    u32 i;
    for (i = 0; i < catalog_favorites_bytes(); i++) favorites[i] = bitmap[i];
    favorite_count = read_favorite_bitmap(favorites, favorite_indices);
    if (favorite_count != count) result = "index-recovered";
    favorites_loaded = 1;
    if (retry_favorite != ITEM_NONE) restore_retry_favorite();
    next_favorites_retry = 0;
    favorites_retry_ms = FAVORITES_RETRY_INITIAL_MS;
    favorites_retry_count = 0;
    /* Stars. The roots have none. */
    if (view != VIEW_FAVORITES && (view != VIEW_MENU || menu_page))
        pending_render_invalid |= RENDER_INVALID_CONTENT;
    log_text("favorites_load boot_ms=");
    log_number(boot_ms());
    log_text(" result=");
    log_text(result);
    log_text(" count=");
    log_number(favorite_rows());
    log_text("\n");
}

/* Of favorites or a collection: ten thousand games are under 1 MB. A longer file
 * has a damaged length. The menu doesn't wait for its end, and leaves it alone. */
#define LIST_MOST (8U << 20)

__attribute__((noinline, minsize)) static void load_favorites(void) {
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
    u32 i, all = 0U;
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
    for (i = 0; i < catalog_favorites_bytes(); i++) candidate[i] = 0;

    favorites_unresolved = 0;
    favorite_place_count = 0;
    fd = fixed_open(person_path(FAVORITES_PATH), O_RDONLY);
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
        if ((all += (u32)count) > LIST_MOST) {
            count = -EFBIG;
            break;
        }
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
        if (count == -EFBIG) next_favorites_retry = now + 600000UL;
        return;
    }
    if (raw_length || overflow)
        load_favorite_line(line, line_length, raw_length, line_number,
                           overflow, last_byte, candidate, &candidate_count);
    sys_close((int)fd);
    finish_favorites_load(candidate, candidate_count, "ready");
}

#include "bird-collections.h"
static int item_can_be_favorite(u32 item);
#include "bird-home.h"
#include "bird-home-style.h"
static void choices_behind(u32 *under_view, u32 *under_selection);
static u32 choices_rows(void);

__attribute__((noinline, minsize)) static void capture_ui_resume_state(struct ui_resume_state *state) {
    state->magic = UI_RESUME_MAGIC;
    state->catalog_tag = (u32)catalog.id_a;
    state->hidden[0] = (u32)menu_hidden;
    state->hidden[1] = (u32)(menu_hidden >> 32);
    state->hidden[2] = (u32)(menu_hidden >> 64);
    state->hidden[3] = (u32)(menu_hidden >> 96);
    state->app_rows_tag = app_rows_tag;
    state->favorite_exit = favorite_exit;
    state->language = language;
    state->lock = menu_lock;
    for (u32 i = 0U; i < sizeof(state->person); i++) state->person[i] = person_id[i];
    for (u32 i = 0U; i < sizeof(state->home_tile); i++)
        state->home_tile[i] = i < home_count ? home_tile[i] : 0U;
    state->home_count = home_count;
    state->home_default = HOME_DEFAULT;
    /* The "Add to" page is not a place to come back to. */
    u32 shown = view == VIEW_ADD ? add_view : view;
    u32 row = view == VIEW_ADD ? add_selection : selection;
    if (view == VIEW_CHOICES) choices_behind(&shown, &row);
    state->view = shown;
    state->search_length = search_length;
    for (u32 i = 0U; i < sizeof(state->search_query); i++)
        state->search_query[i] = i < search_length ? search_query[i] : 0;
    if (shown == VIEW_MEDIA_ENTRIES)
        state->active_index = active_media_category;
    else if (shown == VIEW_MEDIA_CATEGORIES)
        state->active_index = media_section;
    else if (shown == VIEW_COLLECTION)
        state->active_index = open_section;
    else if (shown == VIEW_MENU)
        state->active_index = menu_page;
    else if (view == VIEW_SEARCH)
        state->active_index = search_key;
    else
        state->active_index = active_system;
    state->selection = shown == VIEW_MENU ? menu_row[row] : row;
    /* A page that another program fills is not one to come back to: its row is. */
    if (shown == VIEW_MENU && page_name(menu_page)) {
        state->selection = menu_page;
        state->active_index = menu_parent(menu_page);
    }
    /* On Read and Watch: whether the page has collections, so that only then the
     * next menu reads them before it draws the page. */
    const char *name = shown != VIEW_MEDIA_CATEGORIES ? open_name : shelf_shown ? "*" : "";
    if (shown == VIEW_MENU || shown == VIEW_SYSTEMS || shown == VIEW_GAMES)
        name = together || page_comes_back ? "+" : "";
    for (u32 i = 0U; i < sizeof(state->collection); i++) state->collection[i] = *name ? *name++ : 0;
    state->line_bytes = 0U;
}

/* Every visible move ends here, so the next press waits for it. Keep the
 * descriptor and replace the whole record with one write to tmpfs. The next
 * launcher reads it only after this process has gone, and a kill cannot
 * split a write this small. Do not log moves: stdout can be on the card. */
static int ui_resume_fd = -1;

__attribute__((noinline, minsize)) static int save_ui_resume(void) {
    struct ui_resume_state state;
    capture_ui_resume_state(&state);
    if (ui_resume_fd < 0) {
        ui_resume_fd = (int)fixed_create(UI_RESUME_PATH,
                                         O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
        if (ui_resume_fd < 0) return -1;
    }
    if (sys_pwrite(ui_resume_fd, &state, sizeof(state), 0U) !=
        (long)sizeof(state)) {
        /* Reopen next time in case the descriptor itself is the problem. */
        sys_close(ui_resume_fd);
        ui_resume_fd = -1;
        return -1;
    }
    BIRD_PROFILE_RESUME_COMMITTED();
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
    if (action < ACTION_LAUNCH || action > ACTION_LAST) return 0;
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

__attribute__((noinline, minsize)) static u32 recent_shown(void);
static __attribute__((noinline, minsize)) int read_page_settings(void);

static u32 media_app_count(u32 section);

/* Ports have their own page, so Systems lists every other system. */
static __attribute__((noinline, minsize)) u32 ports_system(const struct catalog_view *c) {
    u32 system = 0U;
    while (system < c->system_count &&
           c->system_launch_kinds[system] != CATALOG_LAUNCH_PORTMASTER) system++;
    return system;
}

static u8 together_row[CATALOG_SYSTEM_CAPACITY];
static u32 together_count;
static u32 system_on_row(const struct catalog_view *c, u32 row) {
    if (together) return row < together_count ? together_row[row] : c->system_count;
    return row + (row >= ports_system(c));
}

static u32 row_of_system(u32 system) {
    if (together) {
        u32 row = 0U;
        while (row < together_count && together_row[row] != system) row++;
        return row < together_count ? row : 0U;
    }
    return system - (system > ports_system(&catalog));
}

/* Listen, Read and Watch show their apps first, before the card's albums. */
static __attribute__((noinline, minsize)) u32 media_app_count(u32 section) {
    u32 count = 0U, node = 0U;
    u32 page = menu_list_node[MENU_LIST_LISTEN + section -
                              CATALOG_MEDIA_SECTION_LISTEN];
    while ((node = next_app(page, node))) count++;
    return count;
}

#include "bird-shelf.h"

static __attribute__((noinline, minsize)) u32 list_count(u32 list) {
    u32 ports;
    if (list == MENU_LIST_LISTEN)
        return media_app_count(CATALOG_MEDIA_SECTION_LISTEN) + catalog.listen_count;
    if (list == MENU_LIST_READ)
        return media_app_count(CATALOG_MEDIA_SECTION_READ) + catalog.read_count;
    if (list == MENU_LIST_WATCH)
        return media_app_count(CATALOG_MEDIA_SECTION_WATCH) + catalog.watch_count;
    if (list == MENU_LIST_FAVORITES) return favorite_rows();
    if (list == MENU_LIST_RECENT) return recent_shown();
    if (list == MENU_LIST_COLLECTIONS) return collection_rows();
    if (list == MENU_LIST_SEARCH) return catalog.entry_count;
    if (together && list == MENU_LIST_SYSTEMS) return together_count;
    ports = ports_system(&catalog);
    if (list == MENU_LIST_SYSTEMS)
        return catalog.system_count - (ports < catalog.system_count);
    return ports < catalog.system_count ? catalog_system_entry_count(ports) : 0U;
}

/* Empty means empty only once the card has been read. */
static int list_known(u32 list) {
    if (list == MENU_LIST_FAVORITES) return favorites_loaded;
    if (list == MENU_LIST_RECENT) return recent_loaded;
    if (list == MENU_LIST_COLLECTIONS) return collections_read;
    /* Its rows need the list itself, so it has no loading page. */
    if (list == MENU_LIST_PORTS) return 1;
    return storage_ready || catalog_runtime_active;
}

#ifdef BIRD_TILE_WORD
/* In no build: whether the boot ROM uses this register is unknown (docs/MENU.md,
 * The first picture).
 * The order of the tiles, kept a second time in the first word of the clock's
 * battery-backed registers, so the very first menu is right long before the
 * card can be read. Nine digits to base eleven (a root less one): one word, so it can't be
 * half written, and any other content fails tiles_are_valid. The card's file
 * decides and corrects the word (docs/MENU.md, Tiles). The early launcher keeps
 * the file open, because /sys moves away from it. */
#define TILE_WORD_PATH "/sys/bus/nvmem/devices/nvmem0/nvmem"
#define TILE_WORD_BASE MENU_ROOTS
_Static_assert(MENU_TILES == 9U && TILE_WORD_BASE <= 11U,
               "the tiles must fit one word");

static __attribute__((noinline, minsize)) int tile_word_file(void) {
    if (tile_word_fd < 0)
        tile_word_fd = (int)sys_open(TILE_WORD_PATH, O_RDWR | O_CLOEXEC);
    return tile_word_fd;
}

static __attribute__((noinline, minsize)) void recall_home_tiles(void) {
    u8 tile[MENU_TILES];
    u32 word;
    if (sys_pread(tile_word_file(), &word, sizeof(word), 0U) !=
        (long)sizeof(word))
        return;
    for (u32 i = 0U; i < MENU_TILES; i++) {
        tile[i] = (u8)(word % TILE_WORD_BASE + 1U);
        word /= TILE_WORD_BASE;
    }
    if (word || !tiles_are_valid(tile, MENU_TILES)) return;
    for (u32 i = 0U; i < MENU_TILES; i++) home_tile[i] = tile[i];
}

static __attribute__((noinline, minsize)) void remember_home_tiles(void) {
    u32 word = 0U;
    if (home_count != MENU_TILES) return;
    for (u32 i = 0U; i < MENU_TILES; i++)
        if (home_tile[i] > MENU_ROOTS) return;
    for (u32 i = MENU_TILES; i--;) word = word * TILE_WORD_BASE + home_tile[i] - 1U;
    (void)sys_pwrite(tile_word_file(), &word, sizeof(word), 0U);
}
#endif

#if LOOK_HOME_CAP
/* A look whose Home holds LOOK_HOME_CAP tiles shows the others a page at a
 * time: menu_row is then the page on screen, home_skip rows into Home. */
static u32 home_skip, home_total;

static __attribute__((noinline, minsize)) void home_window(u32 at) {
    u32 skip = at - at % LOOK_HOME_CAP, count = menu_row_count - skip;
    if (count > LOOK_HOME_CAP) count = LOOK_HOME_CAP;
    for (u32 i = 0U; i < count; i++) menu_row[i] = menu_row[i + skip];
    home_total = menu_row_count;
    home_skip = skip;
    menu_row_muted >>= skip;
    menu_row_count = count;
    selection = at - skip;
}
#else
#define home_skip 0U
#endif

/* The Home tiles on screen, or last on screen, for a look that draws or walks
 * Home itself: every tile, or the page of them selection counts in. */
static __attribute__((unused)) u32 home_page_rows(u8 *row, u32 *muted) {
    u32 count = menu_page_rows(0U, row, muted);
#if LOOK_HOME_CAP
    u32 skip = home_skip < count ? home_skip : 0U;
    count -= skip;
    if (count > LOOK_HOME_CAP) count = LOOK_HOME_CAP;
    for (u32 i = 0U; i < count; i++) row[i] = row[i + skip];
    *muted >>= skip;
#endif
    return count;
}

/* A press made while Home showed the old tiles opens what was seen: with one
 * waiting, new tiles stay off the screen until it has been handled. */
static u8 home_waits;

static __attribute__((noinline, minsize)) int home_change_waits(void) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count, same = 0U;
    struct pollfd input = {input_fd, POLLIN, 0};
    struct timespec none = {0, 0};
    if (view != VIEW_MENU || menu_page) return 0;
    count = home_page_rows(row, &muted);
    if (count == menu_row_count)
        while (same < count && row[same] == menu_row[same]) same++;
    /* The usual Home doesn't change, and costs no call. */
    if (count == menu_row_count && same == count) return 0;
    home_waits = sys_ppoll(&input, 1U, &none) > 0 && (input.revents & POLLIN);
    return home_waits;
}

/* Ports is a page only while an app has put a row beside its list. */
static int ports_is_the_list(u32 node) {
    return node == MENU_NODE_PLAY_PORTS && !next_app(MENU_NODE_PLAY_PORTS, 0U);
}

/* Puts the page on, or the nearest one above that has rows, with the given
 * node selected, or the one before it. True if a setting's text changed. */
static __attribute__((noinline, minsize)) int go_to_menu_page(u32 page, u32 node) {
    while (page && (ports_is_the_list(page) || !menu_node_leads_somewhere(page))) {
        node = page;
        page = menu_parent(page);
    }
    view = VIEW_MENU;
    menu_page = page;
    menu_row_count = menu_page_rows(page, menu_row, &menu_row_muted);
    selection = menu_row_for(page, menu_row, menu_row_count, node);
    if (!page) favorite_exit = 0U;
    if (page != MENU_NODE_PLAY_TOGETHER) together = 0U;
#if LOOK_HOME_CAP
    if (!page) home_window(selection);
#endif
    return storage_ready && read_page_settings();
}

/* The node of the tree that is on screen, itself or through its list. */
static __attribute__((noinline, minsize)) u32 view_node(void) {
    u32 list = MENU_LIST_SYSTEMS;
    if (view == VIEW_MENU) return menu_page;
    if (view == VIEW_FAVORITES) list = MENU_LIST_FAVORITES;
    else if (view == VIEW_SEARCH) list = MENU_LIST_SEARCH;
    else if (view == VIEW_RECENT) list = MENU_LIST_RECENT;
    else if (view == VIEW_COLLECTION && open_section) return section_node(open_section);
    else if (view >= VIEW_COLLECTIONS) list = MENU_LIST_COLLECTIONS;
    else if (view == VIEW_MEDIA_CATEGORIES || view == VIEW_MEDIA_ENTRIES)
        return section_node(media_section);
    else if (view == VIEW_GAMES && active_system == ports_system(&catalog))
        return ports_is_the_list(MENU_NODE_PLAY_PORTS) ? MENU_NODE_PLAY_PORTS
                                                       : MENU_NODE_PLAY_PORTS_INSTALLED;
    return together ? MENU_NODE_PLAY_TOGETHER : menu_list_node[list];
}

/* Which open page or list this is, for the way back to Favorites. */
static __attribute__((noinline, minsize)) u32 view_code(void) {
    return view << 8 | (view == VIEW_MENU ? menu_page
                        : view == VIEW_GAMES ? active_system
                        : view == VIEW_MEDIA_ENTRIES ? active_media_category
                                                     : media_section);
}

static u32 item_on_row(u32 row) {
    u32 item = ITEM_NONE;
    if (view == VIEW_MENU) {
        if (row >= menu_row_count) return ITEM_NONE;
        if (menu_page || menu_row[row] < HOME_TILE_FIRST) return ITEM_NODE | menu_row[row];
        const char *address = menu_node[menu_row[row]].app;
        item = find_item(address, (u32)string_length(address));
        /* A system or game the card can't show yet keeps its tile and name. */
        return item_exists(item) ? item : ITEM_NODE | menu_row[row];
    }
    if (view == VIEW_FAVORITES) return favorite_item(row);
    if (view == VIEW_CHOICES) return ITEM_NONE;
    if (view == VIEW_SEARCH)
        return row < search_count ? search_result[row] : ITEM_NONE;
    if (view == VIEW_RECENT)
        return row < recent_shown() ? recent_items[row] : ITEM_NONE;
    if (view == VIEW_COLLECTIONS)
        return row < collection_count ? ITEM_COLLECTION | row : ITEM_NONE;
    if (view == VIEW_COLLECTION)
        return row < open_count ? open_items[row] : ITEM_NONE;
    if (view == VIEW_ADD) return add_item_on_row(row);
    if (view == VIEW_SYSTEMS) {
        if (row < list_count(MENU_LIST_SYSTEMS))
            item = ITEM_SYSTEM | system_on_row(&catalog, row);
    } else if (view == VIEW_GAMES) {
        if (active_system < catalog.system_count &&
            row < catalog_system_entry_count(active_system))
            item = catalog_system_first(active_system) + row;
    } else if (view == VIEW_MEDIA_CATEGORIES) {
        item = shelf_item(&catalog, media_section, row);
    } else if (active_media_category < catalog.media_category_count &&
               row < catalog_media_category_entry_count(active_media_category)) {
        item = ITEM_MEDIA |
               (catalog_media_category_first(active_media_category) + row);
    }
    return item;
}

/* On a page of the tree: the node of the selected row. */
static u32 selected_node(void) {
    return view == VIEW_MENU ? menu_row[selection] : 0U;
}

static u32 selected_kind(void) {
    return view == VIEW_MENU ? menu_node[menu_row[selection]].kind
                             : MENU_KIND_PAGE;
}

static u32 current_count(void);
static u32 choices_item(void);
#include "bird-return-row.h"

static void go_to_shelf_row(u32 item) {
    view = VIEW_MEDIA_CATEGORIES;
    selection = shelf_row_of(media_section, item);
    if (selection >= shelf_rows(media_section)) selection = 0U;
}

static __attribute__((noinline, minsize)) int load_ui_resume(void) {
    struct ui_resume_state state;
    long fd = fixed_open(UI_RESUME_PATH, O_RDONLY);
    long count;
    menu_mask hidden;
    int followed = 0;
    if (fd < 0) return 0;
    count = sys_read((int)fd, &state, sizeof(state));
    if (count == (long)sizeof(state) && state.magic == UI_RESUME_MAGIC &&
        state.catalog_tag != (u32)catalog.id_a) {
        /* Indexes into a different card catalogue are meaningless. */
        state.favorite_exit = 0U;
        followed = state.view != VIEW_MENU && state.view != VIEW_COLLECTIONS;
        if (followed && !read_return_row((int)fd, &state)) count = 0;
    }
    sys_close((int)fd);

    if (count != (long)sizeof(state) || state.magic != UI_RESUME_MAGIC)
        goto invalid;
    hidden = (menu_mask)((u64)state.hidden[3] << 32 | state.hidden[2]) << 64 |
             ((u64)state.hidden[1] << 32 | state.hidden[0]);
    if (MENU_NODE_COUNT - MENU_ROOTS < 128U &&
        hidden >> ((MENU_NODE_COUNT - MENU_ROOTS) & 127U)) goto invalid;
    if (!tiles_are_valid(state.home_tile, state.home_count)) goto invalid;
    if (state.lock > MENU_LOCK_KIDS || !person_is_valid(state.person)) goto invalid;
    menu_lock = state.lock;
    for (u32 i = 0U; i < sizeof(state.person); i++) person_id[i] = state.person[i];
    lock_known = 1;
    /* English is what the program holds, so only another language is a read. */
    if (state.language == LANGUAGE_UNKNOWN) /* the Language screen was open */
        state.language = read_setting(SETTING_LANGUAGE);
    if (state.language < menu_setting[SETTING_LANGUAGE].count &&
        (!state.language || use_language(state.language)))
        language = state.language;
    menu_hidden = hidden;
    {
        /* An item tile's address and name are in the card's file, not in the
         * note. With one, Home is what the file holds now: the note's numbers
         * would name tiles that may have no name. A layout chosen since may
         * have another Home of its own than the one that wrote the note. */
        u32 roots = 0U;
        while (roots < state.home_count && state.home_tile[roots] < HOME_TILE_FIRST) roots++;
        if (roots < state.home_count || state.home_default != HOME_DEFAULT) {
            read_home_tiles();
        } else {
            for (u32 i = 0U; i < state.home_count; i++) home_tile[i] = state.home_tile[i];
            home_count = state.home_count;
        }
    }
    if (state.collection[0] == '+' && (state.view == VIEW_SYSTEMS || state.view == VIEW_GAMES)) {
        together = 1U;
        together_read();
    }
    if (state.view == VIEW_MENU) {
        if (state.active_index >= MENU_NODE_COUNT || !state.selection ||
            menu_node[state.active_index].kind != MENU_KIND_PAGE)
            goto invalid;
        /* After an app came or went, another one's number means nothing. Any
         * number past the end leads to the last row before it. */
        if (!state.active_index && state.selection >= HOME_TILE_FIRST &&
            state.selection < HOME_TILE_FIRST + HOME_MAX) {
            /* A system's or game's tile on Home; the first one if it went. */
        } else if (state.selection >= MENU_NODE_COUNT && state.active_index &&
            state.app_rows_tag != app_rows_tag) {
            u32 own = 0U;
#ifdef LOOK_NAME
            /* On the list of layouts this program knows which row was chosen:
             * its own. */
            if (state.active_index == MENU_NODE_MANAGE_APPEARANCE_THEMES)
                own = find_menu_node("app:" LOOK_NAME, sizeof("app:" LOOK_NAME) - 1U);
#endif
            state.selection = own ? own : MENU_NODE_COUNT + MENU_APPS;
        } else if (state.selection >= menu_node_count ||
                 menu_parent(state.selection) != state.active_index)
            goto invalid;
        (void)go_to_menu_page(state.active_index, state.selection);
        favorite_exit = menu_page ? state.favorite_exit : 0U;
        if (state.collection[0] == '+' && page_name(state.selection)) {
            page_node = state.selection;
            page_state = PAGE_DUE;
        }
        selected_status = "RETURNED TO PREVIOUS SCREEN";
        return 1;
    } else if (state.view == VIEW_SEARCH) {
        if (state.active_index >= SEARCH_KEY_LIMIT ||
            state.search_length > SEARCH_MAX) goto invalid;
        search_key = state.active_index;
        search_length = state.search_length;
        for (u32 i = 0U; i < search_length; i++)
            search_query[i] = state.search_query[i];
        search_run();
        /* A kid's results wait for the favorites, restored after this. */
        if (menu_lock == MENU_LOCK_KIDS) state.selection = return_row = SEARCH_KEYS;
        if (state.selection != SEARCH_KEYS && state.selection >= search_count)
            goto invalid;
    } else if (state.view == VIEW_SYSTEMS) {
        if (state.selection >= list_count(MENU_LIST_SYSTEMS)) goto invalid;
    } else if (state.view == VIEW_GAMES) {
        if (state.active_index >= catalog.system_count ||
            state.selection >= catalog_system_entry_count(state.active_index))
            goto invalid;
    } else if (state.view == VIEW_FAVORITES) {
        /* Storage and Favorites initialization are post-marker work. Until
         * then a cold resume renders the explicit loading state; a verified
         * return record restores the exact Favorites snapshot separately. */
    } else if (state.view == VIEW_COLLECTIONS) {
        read_collections();
        if (collections_read && state.selection >= collection_count)
            goto invalid;
    } else if (state.view == VIEW_COLLECTION) {
        /* A menu comes back with the card there, so its file is read now. */
        for (u32 i = 0U; i < sizeof(open_name); i++)
            open_name[i] = state.collection[i];
        open_name[COLLECTION_NAME_MAX] = 0;
        read_collections();
        count = (long)find_collection(open_name);
        if (count >= (long)collection_count) goto invalid;
        if (state.active_index != CATALOG_MEDIA_SECTION_READ &&
            state.active_index != CATALOG_MEDIA_SECTION_WATCH) state.active_index = 0U;
        open_section = state.active_index;
        if (state.selection >= load_open_collection()) {
            if (!followed) goto invalid;
            state.view = VIEW_COLLECTIONS; /* its last game is gone */
            state.selection = return_row = (u32)count;
        }
    } else if (state.view == VIEW_RECENT) {
        /* As with Favorites, the return record holds the list itself. */
        if (state.selection >= RECENT_MAX) goto invalid;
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
        if (state.collection[0]) shelf_read();
        if (state.selection >= shelf_rows(media_section)) {
            if (!shelf_rows(media_section) || state.app_rows_tag == app_rows_tag)
                goto invalid;
            state.selection = 0U;
        }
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
    if (followed && view != VIEW_FAVORITES && view != VIEW_RECENT) {
        selection = return_row;
        go_to_return_row();
    }
    favorite_exit = state.favorite_exit;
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

#ifdef BIRD_REUSE_UBOOT_FRAME
static int inherited_boot_frame_matches(void) {
    /* mmap supplies page alignment; the exact 2,880-byte stride and even
     * width keep every two-pixel volatile load 8-byte aligned. */
    volatile u64 *pixel_pairs = (volatile u64 *)fb;
    u64 visible_a = 1469598103934665603UL;
    u64 visible_b = 0x9e3779b97f4a7c15UL;
    u32 region_index;
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888 ||
        fb_fix.smem_len != RG34XX_FB_BYTES)
        return 0;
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
            region_a ^= visible;
            region_a *= 1099511628211UL;
            region_b += visible;
            region_b += region_b << 10;
            region_b ^= region_b >> 6;
        }
        region_b += region_b << 3;
        region_b ^= region_b >> 11;
        region_b += region_b << 15;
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
    return visible_a == (u64)BIRD_BOOT_FRAME_VISIBLE_HASH_A &&
           visible_b == (u64)BIRD_BOOT_FRAME_VISIBLE_HASH_B;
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

/* Only the current catalogue's prefix is serialized. A record can restore
 * UI state, never authorize reuse of pixels left by a different process. */
static u64 frame_resume_bytes(void) {
    return __builtin_offsetof(struct frame_resume_state, favorites) +
           catalog_favorites_bytes();
}

__attribute__((noinline, minsize)) static void frame_resume_descriptor_hash(
    const struct frame_resume_state *state, u64 *hash_a, u64 *hash_b) {
    const u8 *start = (const u8 *)&state->magic;
    *hash_a = 1469598103934665603UL;
    *hash_b = 0x9e3779b97f4a7c15UL;
    hash_frame_resume_bytes(start, frame_resume_bytes() -
                            __builtin_offsetof(struct frame_resume_state, magic),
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
    u64 offset;
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888 ||
        fb_fix.smem_len != RG34XX_FB_BYTES ||
        pending_launch.kind != PENDING_LAUNCH_NONE ||
        pending_replacement != PENDING_REPLACEMENT_NONE ||
        (pending_render_invalid &
         (RENDER_INVALID_CONTENT | RENDER_INVALID_PENDING_STATUS |
          RENDER_INVALID_HELP)))
        return -1;
    for (offset = 0;
         offset < __builtin_offsetof(struct frame_resume_state, favorites);
         offset++)
        ((u8 *)state)[offset] = 0U;
    state->magic = FRAME_RESUME_MAGIC;
    state->version = FRAME_RESUME_VERSION;
    capture_ui_resume_state(&state->ui);
    state->framebuffer_path = framebuffer_path;
    state->framebuffer_bytes = RG34XX_FB_BYTES;
    /* Save what was on screen when selected. Startup
     * power reads may update the live values before their deferred render. */
    state->charging_state = displayed_charging_state;
    state->battery_percent = displayed_battery_percent;
    state->favorites_loaded = favorites_loaded ? 1U : 0U;
    state->favorites_unresolved = favorites_loaded && favorites_unresolved;
    state->favorite_count = favorite_count;
    if (favorites_loaded) {
        state->favorite_place_count = favorite_place_count;
        for (offset = 0; offset < favorite_place_count; offset++)
            state->favorite_places[offset] = favorite_places[offset];
    }
    state->catalog_id_a = catalog.id_a;
    state->catalog_id_b = catalog.id_b;
    state->favorites_bytes = catalog_favorites_bytes();
    state->scroll_offset = selected_text_scroll.offset;
    state->pictures = beside || (view_takes_pictures() &&
                                pictures_mode != PICTURES_BESIDE);
    /* Opening something leaves the list as it is, so the next menu needs no
     * read. After a row of the tree it is read again: importing saves can
     * rename games. */
    if (recent_loaded && view != VIEW_MENU) {
        state->recent_loaded = 1U;
        state->recent_limit = recent_limit;
        state->recent_count = recent_count;
        state->recent_compact_due = recent_compact_due ? 1U : 0U;
        for (offset = 0; offset < recent_count; offset++)
            state->recent_items[offset] = recent_items[offset];
    }
    for (offset = 0; offset < state->favorites_bytes; offset++)
        state->favorites[offset] = favorites[offset];
    seal_frame_resume_descriptor(state);
    return 0;
}

static int frame_resume_favorites_are_consistent(
    const struct frame_resume_state *state) {
    u32 tail = catalog.entry_count & 7U;
    u32 count;
    if (state->catalog_id_a != catalog.id_a ||
        state->catalog_id_b != catalog.id_b ||
        state->favorites_bytes != catalog_favorites_bytes())
        return 0;
    if (tail && (state->favorites[state->favorites_bytes - 1U] >> tail)) return 0;
    count = read_favorite_bitmap(state->favorites, 0);
    if (count != state->favorite_count) return 0;
    if (state->favorite_place_count > FAVORITE_PLACES_MAX) return 0;
    for (u32 i = 0U; i < state->favorite_place_count; i++)
        if (state->favorite_places[i] < ITEM_MEDIA ||
            !item_exists(state->favorite_places[i])) return 0;
    count += state->favorite_place_count;
    if (!state->favorites_loaded && (count || state->favorites_unresolved))
        return 0;
    if (state->ui.view == VIEW_FAVORITES && state->favorites_loaded &&
        state->ui.selection >= (count ? count : 1U)) return 0;
    return 1;
}

static int frame_resume_recent_is_consistent(
    const struct frame_resume_state *state) {
    u32 shown = state->recent_count < state->recent_limit
                    ? state->recent_count : state->recent_limit;
    if (state->recent_loaded > 1U || state->recent_limit > RECENT_MAX ||
        state->recent_count > RECENT_MAX || state->recent_compact_due > 1U ||
        (!state->recent_loaded && (state->recent_count || state->recent_limit)))
        return 0;
    for (u32 i = 0U; i < state->recent_count; i++)
        if (!item_can_be_recent(state->recent_items[i])) return 0;
    return state->ui.view != VIEW_RECENT ||
           (state->recent_loaded && state->ui.selection < shown);
}

static u32 qualify_frame_resume(
    const struct frame_resume_state *state) {
    struct ui_resume_state current;
    if (state->magic != FRAME_RESUME_MAGIC ||
        state->version != FRAME_RESUME_VERSION ||
        !frame_resume_descriptor_is_sealed(state))
        return FRAME_RECOVERY_INVALID;
    if (state->charging_state < -1 || state->charging_state > 1 ||
        state->battery_percent < -1 || state->battery_percent > 100 ||
        state->favorites_loaded > 1U || state->favorites_unresolved > 1U ||
        state->favorite_count > catalog.entry_count ||
        !frame_resume_favorites_are_consistent(state) ||
        !frame_resume_recent_is_consistent(state))
        return FRAME_RECOVERY_MISMATCH;
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888 ||
        state->framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888 ||
        fb_fix.smem_len != RG34XX_FB_BYTES ||
        state->framebuffer_bytes != RG34XX_FB_BYTES)
        return FRAME_RECOVERY_MISMATCH;
    capture_ui_resume_state(&current);
    if (state->ui.magic != current.magic ||
        state->ui.catalog_tag != current.catalog_tag ||
        state->ui.app_rows_tag != current.app_rows_tag ||
        state->ui.language != current.language ||
        state->ui.view != current.view ||
        state->ui.selection != current.selection)
        return FRAME_RECOVERY_MISMATCH;
    if (current.view == VIEW_COLLECTION &&
        !string_equal(state->ui.collection, current.collection))
        return FRAME_RECOVERY_MISMATCH;
    if ((current.view == VIEW_MENU || current.view == VIEW_GAMES ||
         current.view == VIEW_MEDIA_ENTRIES ||
         current.view == VIEW_MEDIA_CATEGORIES) &&
        state->ui.active_index != current.active_index)
        return FRAME_RECOVERY_MISMATCH;
    return FRAME_RECOVERY_CANDIDATE;
}

static u32 read_frame_resume_candidate(struct frame_resume_state *state) {
    long fd;
    long count;
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888)
        return FRAME_RECOVERY_UNSUPPORTED;
    fd = fixed_open(FRAME_RESUME_PATH, O_RDONLY);
    if (fd < 0) return FRAME_RECOVERY_NONE;
    count = sys_read((int)fd, state, frame_resume_bytes() + 1U);
    sys_close((int)fd);
    if (count != (long)frame_resume_bytes()) return FRAME_RECOVERY_INVALID;
    return qualify_frame_resume(state);
}

static void restore_selected_text_scroll(u32 offset);

__attribute__((noinline, minsize)) static void restore_frame_resume_snapshot(
    const struct frame_resume_state *state) {
    u64 offset;
    charging_state = state->charging_state;
    battery_percent = state->battery_percent;
    displayed_charging_state = state->charging_state;
    displayed_battery_percent = state->battery_percent;
    favorites_loaded = (int)state->favorites_loaded;
    favorites_unresolved = (int)state->favorites_unresolved;
    for (offset = 0; offset < state->favorites_bytes; offset++)
        favorites[offset] = state->favorites[offset];
    for (; offset < favorite_span; offset++) favorites[offset] = 0U;
    favorite_count = read_favorite_bitmap(favorites, favorite_indices);
    favorite_place_count = state->favorite_place_count;
    for (offset = 0; offset < favorite_place_count; offset++)
        favorite_places[offset] = state->favorite_places[offset];
    if (menu_lock == MENU_LOCK_KIDS && view == VIEW_SEARCH) search_run();
    if (state->recent_loaded) {
        recent_loaded = 1;
        recent_limit = state->recent_limit;
        recent_count = state->recent_count;
        recent_compact_due = (int)state->recent_compact_due;
        for (offset = 0; offset < recent_count; offset++)
            recent_items[offset] = state->recent_items[offset];
    }
    /* The lists above decide which rows a page has. */
    if (view == VIEW_MENU)
        (void)go_to_menu_page(menu_page, menu_row[selection]);
    restore_selected_text_scroll(state->scroll_offset);
    frame_recovery_snapshot_restored = 1;
}

static void restore_pictures(void);

static u32 restore_frame_resume_candidate(
    const struct frame_resume_state *state) {
    /* read_frame_resume_candidate already checked this private snapshot.
     * Input may still be missing. Never publish an interactive row then. */
    if (input_fd < 0) return FRAME_RECOVERY_MISMATCH;
    restore_frame_resume_snapshot(state);
    if (state->pictures) restore_pictures();
    return FRAME_RECOVERY_REBUILT;
}

static u32 __attribute__((unused)) inspect_frame_resume(void) {
    struct frame_resume_state state;
    u32 result = read_frame_resume_candidate(&state);
    if (result == FRAME_RECOVERY_CANDIDATE)
        result = restore_frame_resume_candidate(&state);
    return result;
}

__attribute__((noinline, minsize)) static int publish_frame_resume(void) {
    struct frame_resume_state state;
    long fd;
    if (capture_frame_resume_state(&state) < 0) return -1;
    fd = fixed_create(FRAME_RESUME_TEMP,
                      O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd < 0) return -1;
    if (write_exact((int)fd, (const char *)&state, frame_resume_bytes()) < 0) {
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
    return action >= ACTION_LAUNCH && action != ACTION_SHUTDOWN &&
           action != ACTION_REBOOT;
}

__attribute__((noinline, minsize)) static void clear_frame_resume(void) {
    fixed_unlink(FRAME_RESUME_TEMP);
    fixed_unlink(FRAME_RESUME_PATH);
}

/* Games are all in memory. Of the rest, a line past the last free place or a
 * row this card hides is known but not held, so it must stay in the file. */
static int favorite_is_written(u32 item) {
    return item < ITEM_MEDIA ||
           (item != ITEM_NONE &&
            (item == favorite_removed || is_item_favorite(item)));
}

/* The bitmap cannot represent a removed card or an unindexed title, nor a line
 * that is damaged. Only reread when there was one. Keep the original authoritative
 * until all missing paths and current selections have reached the temp file. */
static __attribute__((noinline, minsize)) int preserve_unresolved_favorites(int target) {
    char chunk[512], line[CATALOG_PATH_MAX_BYTES + 2U];
    u32 length = 0;
    int overflow = 0;
    long source = fixed_open(person_path(FAVORITES_PATH), O_RDONLY);
    if (source < 0) return -1;
    for (;;) {
        long i, n = sys_read((int)source, chunk, sizeof(chunk));
        if (n == -EINTR) continue;
        if (n < 0) goto fail;
        for (i = 0; i < (n ? n : 1); i++) {
            char c = n ? chunk[i] : '\n';
            if (c != '\n') {
                /* Longer than any address: it passes through in pieces. */
                if (length > CATALOG_PATH_MAX_BYTES) {
                    if (write_exact(target, line, length) < 0) goto fail;
                    length = 0;
                    overflow = 1;
                }
                line[length++] = c;
                continue;
            }
            if (length && line[length - 1U] == '\r') length--;
            if (overflow || length > CATALOG_PATH_MAX_BYTES ||
                (length && (!item_line_well_formed(line, length) ||
                            !favorite_is_written(find_item(line, length))))) {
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
__attribute__((minsize)) static __attribute__((noinline)) int write_visible_favorites(int fd) {
    char page[CATALOG_PATH_MAX_BYTES + 1U];
    char line[CATALOG_PATH_MAX_BYTES + 1U];
    u32 ordinal, used = 0;
    for (ordinal = 0; ordinal < favorite_rows(); ordinal++) {
        u32 i, length = item_line(favorite_item(ordinal), line);
        BIRD_PROFILE_DEEP_CATALOG_ITERATION();
        if (!length) return -1;
        if (used + length >= sizeof(page)) {
            if (write_exact(fd, page, used) < 0) return -1;
            used = 0;
        }
        for (i = 0; i < length; i++) page[used++] = line[i];
        page[used++] = '\n';
    }
    return write_exact(fd, page, used);
}

/* Negative means unchanged. A positive result means visible but the
 * directory sync failed. Never undo a rename only in memory. */
__attribute__((noinline, minsize)) static int save_favorites(void) {
    long fd, dir = person_id[0] ? -1 : config_dir_fd;
    int failed;
    if (!favorites_loaded) {
        log_text("favorites_save result=blocked reason=load-incomplete\n");
        return -1;
    }
    fd = fixed_create(person_path(FAVORITES_TEMP),
                      O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd < 0) return -1;
    failed = write_visible_favorites((int)fd) < 0 ||
             (favorites_unresolved && preserve_unresolved_favorites((int)fd) < 0) ||
             sys_fsync((int)fd) < 0;
    if (sys_close((int)fd) < 0 || failed ||
        fixed_rename(person_path(FAVORITES_TEMP), person_path(FAVORITES_PATH)) < 0) {
        fixed_unlink(person_path(FAVORITES_TEMP));
        return -1;
    }
    if (dir < 0) dir = fixed_open(person_path("/storage/bird-data/Bird/state/."), O_RDONLY);
    if (dir < 0) return 1;
    failed = sys_fsync((int)dir) < 0;
    if (dir != config_dir_fd) sys_close((int)dir);
    return failed;
}

/* Recent ------------------------------------------------------------------
 *
 * recent.txt is a log of what was opened, newest last (docs/RECENT_GAMES.md):
 * the path of a game, song, book or film, or app: and a name. Opening one adds
 * a line with one write and renames nothing. The list is read once, behind the
 * menu, and then travels in the return record. */
struct recent_line {
    u16 at;
    u16 length;
};

static u32 recent_shown(void) {
    return recent_count < recent_limit ? recent_count : recent_limit;
}

/* L1 and R1 turn pages. A page of the tree and Recent usually fit. */
static u32 current_count(void);
static __attribute__((noinline, minsize)) int view_has_pages(void) {
    if (view == VIEW_CHOICES) return 0;
    if (view == VIEW_MENU) return menu_row_count > MENU_PAGE_ROWS;
    if (view == VIEW_SEARCH)
        return selection != SEARCH_KEYS && search_count > SEARCH_ROWS;
    if (view >= VIEW_COLLECTIONS) return current_count() > MENU_PAGE_ROWS;
    return view != VIEW_RECENT || recent_shown() > GAME_ROWS;
}

static __attribute__((minsize)) u32 read_recent_limit(void) {
    char text[4];
    u32 value = 0U;
    long count, i;
    int fd = (int)fixed_open(
        menu_setting[SETTING_RECENT_GAMES].path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return RECENT_DEFAULT;
    count = sys_read(fd, text, sizeof(text));
    sys_close(fd);
    if (count > 0 && text[count - 1] == '\n') count--;
    if (count < 1 || count > 2) return RECENT_DEFAULT;
    for (i = 0; i < count; i++) {
        if (text[i] < '0' || text[i] > '9') return RECENT_DEFAULT;
        value = value * 10U + (u32)(text[i] - '0');
    }
    return value < RECENT_MAX ? value : RECENT_MAX;
}

/* The end of the log. Returns its bytes, or an error. A bad place in it can give
 * the older part alone, without a word: that is an error too. */
__attribute__((noinline, minsize)) static long read_recent_tail(char *text, u32 *skipped) {
    long fd = fixed_open(person_path(RECENT_PATH), O_RDONLY | O_CLOEXEC);
    long size, count;
    *skipped = 0U;
    if (fd < 0) return fd;
    size = count = sys_lseek((int)fd, 0, SEEK_END);
    if (size > (long)RECENT_WINDOW) *skipped = 1U;
    if (size > 0) {
        u64 bytes = *skipped ? RECENT_WINDOW : (u64)size;
        count = sys_pread((int)fd, text, bytes, (u64)size - bytes);
        if (count >= 0 && count < (long)bytes) count = -1;
    }
    sys_close((int)fd);
    return count;
}

/* Split the log into distinct lines, newest first. A power cut can leave
 * the last line unfinished or full of anything: a line that is no address
 * is skipped, and an unfinished one counts only if it names a game. */
static __attribute__((minsize)) u32 split_recent(const char *text, u32 used, u32 skipped,
                        struct recent_line *line) {
    u32 count = 0U;
    u32 end = used;
    while (end && count < RECENT_LINES) {
        u32 start = end;
        u32 length, i;
        while (start && text[start - 1U] != '\n') start--;
        if (!start && skipped) break;
        length = end - start;
        if (length && text[end - 1U] == '\r') length--;
        if (item_line_well_formed(text + start, length) &&
            (end != used || find_item(text + start, length) != ITEM_NONE)) {
            for (i = 0U; i < count; i++) {
                u32 byte = 0U;
                if (line[i].length != length) continue;
                while (byte < length &&
                       text[line[i].at + byte] == text[start + byte]) byte++;
                if (byte == length) break;
            }
            if (i == count) {
                line[count].at = (u16)start;
                line[count++].length = (u16)length;
            }
        }
        end = start ? start - 1U : 0U;
    }
    return count;
}

/* A log that can't be read shows as empty and is left alone. A hidden list
 * reads only its setting. */
static __attribute__((noinline, minsize)) void load_recent(void) {
    char text[RECENT_WINDOW];
    struct recent_line line[RECENT_LINES];
    u32 skipped, lines, i;
    long used;
    recent_loaded = 1;
    recent_count = 0U;
    recent_compact_due = 0;
    recent_limit = read_recent_limit();
    if (!recent_limit) return;
    used = read_recent_tail(text, &skipped);
    if (used <= 0) return;
    recent_compact_due = (int)skipped;
    lines = split_recent(text, (u32)used, skipped, line);
    /* The card may no longer have it. Its line stays. */
    for (i = 0U; i < lines && recent_count < RECENT_MAX; i++) {
        u32 item = find_item(text + line[i].at, line[i].length);
        if (item_can_be_recent(item)) recent_items[recent_count++] = item;
    }
}

/* Keep the log to one read. This waits for the card, so it runs only when
 * the menu has been idle for a minute and dims. */
static int store_setting(const char *temp, const char *path, const char *text);
static __attribute__((noinline, minsize)) void compact_recent(void) {
    char text[RECENT_WINDOW];
    char kept[RECENT_KEEP_BYTES + 1U];
    struct recent_line line[RECENT_LINES];
    u32 skipped, lines, bytes = 0U, used = 0U, keep = 0U;
    long count;
    recent_compact_due = 0;
    count = read_recent_tail(text, &skipped);
    if (count <= 0) return;
    lines = split_recent(text, (u32)count, skipped, line);
    while (keep < lines &&
           bytes + line[keep].length + 1U <= RECENT_KEEP_BYTES)
        bytes += line[keep++].length + 1U;
    if (!keep) return;
    while (keep--) {
        for (u32 i = 0U; i < line[keep].length; i++)
            kept[used++] = text[line[keep].at + i];
        kept[used++] = '\n';
    }
    kept[used] = 0;
    log_text(store_setting(person_path(RECENT_TEMP), person_path(RECENT_PATH), kept)
                 ? "recent_compact result=failed\n"
                 : "recent_compact result=ready\n");
}

/* On the launch path. No sync and no rename: an append can't lose the lines
 * before it, and the kernel writes it out while the game starts. The line
 * starts with a newline too, in case a power cut left the last one open. */
static __attribute__((noinline, minsize)) void save_recent(u32 item) {
    char line[CATALOG_PATH_MAX_BYTES + 3U];
    u32 length, position;
    long fd;
    int failed;
    if (recent_count && recent_items[0] == item) return;
    length = item_line(item, line + 1);
    if (!length) {
        log_text("recent_save result=unsupported-path\n");
        return;
    }
    line[0] = '\n';
    line[length + 1U] = '\n';
    fd = fixed_create(person_path(RECENT_PATH),
                      O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
    failed = fd < 0 ||
             sys_write((int)fd, line, length + 2U) != (long)(length + 2U);
    if (fd >= 0) sys_close((int)fd);
    if (failed) {
        log_text("recent_save result=failed\n");
        return;
    }
    if (!recent_loaded || !recent_limit) return;
    for (position = 0U; position < recent_count &&
                        recent_items[position] != item; position++) {}
    if (position == recent_count) {
        if (recent_count < RECENT_MAX) recent_count++;
        else position--;
    }
    for (; position; position--)
        recent_items[position] = recent_items[position - 1U];
    recent_items[0] = item;
}

/* What was just opened heads the list, so return to that row. */
static void note_opened(u32 item) {
    save_recent(item);
    if (view != VIEW_RECENT || !selection) return;
    selection = 0U;
    (void)save_ui_resume();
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
    if (framebuffer_path != FRAMEBUFFER_PATH_DIAGNOSTIC)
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
    /* Most of the first picture is whole rows of one color: 32 pixels a turn. */
    while (pixels >= 32U) {
        volatile xrgb_quad *to = (volatile xrgb_quad *)wide;
        to[0] = quad;
        to[1] = quad;
        to[2] = quad;
        to[3] = quad;
        to[4] = quad;
        to[5] = quad;
        to[6] = quad;
        to[7] = quad;
        wide += 16;
        pixels -= 32U;
        BIRD_PROFILE_DEEP_FAST_U64_STORES(16U);
    }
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
#ifdef BIRD_MENU_ROTATION_AUDIT
#ifndef BIRD_HOST_TEST
#error "BIRD_MENU_ROTATION_AUDIT is host-test-only"
#endif
    m3_record(x, y, width, height, value);
#endif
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

/* Clip the same menu primitives and artwork in screen coordinates. Only
 * the destination is relative to the current scratch strip. */
static int clip_return_rows(int *y, int *height) {
    int top = *y < return_y ? return_y : *y;
    int end = *y + *height;
    if (end > return_y + return_rows) end = return_y + return_rows;
    *y = top - return_y;
    *height = end - top;
    return *height > 0;
}

/* Host text observer, shared with the kit fixtures. The production draw
 * path has no calls or state when this flag is absent. */
#ifdef BIRD_MENU_TEXT_AUDIT
#ifndef BIRD_HOST_TEST
#error "BIRD_MENU_TEXT_AUDIT is host-test-only"
#endif
#include "../apps/kit/bird-kit-audit.h"
#define MENU_AUDIT_BEGIN(x,y,scale,text,cells) kit_audit_begin(x,y,scale,text,cells)
#define MENU_AUDIT_END() kit_audit_end()
#define MENU_AUDIT_PAINT(x,y,w,h) kit_audit_paint(x,y,w,h)
#define MENU_AUDIT_MISSING(c) kit_audit_fallback((u8)(c),'?',0)
#define MENU_AUDIT_CUT(text,shown,total) kit_audit_cut(text,shown,total)
#else
#define MENU_AUDIT_BEGIN(...) ((void)0)
#define MENU_AUDIT_END() ((void)0)
#define MENU_AUDIT_PAINT(...) ((void)0)
#define MENU_AUDIT_MISSING(...) ((void)0)
#define MENU_AUDIT_CUT(...) ((void)0)
#endif

static void rectangle(int x, int y, int width, int height, u32 value) {
    MENU_AUDIT_PAINT(x, y, width, height);
    int yy;
    int xx;
    if (framebuffer_path == FRAMEBUFFER_PATH_RG34XX_XRGB8888) {
        BIRD_PROFILE_RECTANGLE(x, y, width, height);
        BIRD_PROFILE_DEEP_RECTANGLE();
        rg34xx_rectangle(x, y, width, height, value);
        return;
    }
    if (framebuffer_path == FRAMEBUFFER_PATH_RETURN &&
        !clip_return_rows(&y, &height)) return;
    BIRD_PROFILE_RECTANGLE(x, y, width, height);
    BIRD_PROFILE_DEEP_RECTANGLE();
    if (framebuffer_path == FRAMEBUFFER_PATH_RETURN) {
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

static __attribute__((noinline, minsize)) void draw_mark(
    int x, int y, char c, int scale_x, int scale_y, u32 value, int turned) {
    u32 bits = (u32)font_mark[c - 'a'] << 27;
    while (bits) {
        int column;
        int length = take_glyph_run(&bits, &column);
        if (turned)
            rectangle(x - scale_x, y + (5 - column - length) * scale_x,
                      scale_x, length * scale_x, value);
        else
            rectangle(x + column * scale_x, y - scale_y,
                      length * scale_x, scale_y, value);
    }
}

/* A letter from the language file's own glyphs. A narrow one is one byte from
 * 1 up. A wide one is two: a byte above the narrow ones and below a space,
 * which only waits, and one from 0x80 up, which draws over both cells. Names
 * from the card hold no byte below a space, so theirs from 0x80 up stay blank. */
#ifdef BIRD_LOOK
static u8 look_drew; /* a look's frame is on screen, not the plain menu */
#else
#define look_drew 0
#endif

static __attribute__((noinline, minsize, cold)) void draw_language_glyph(
    int x, int y, u8 c, int scale_x, int scale_y, u32 value, int turned) {
    static u32 lead; /* 1 + the wide glyph's number / 128, while one waits */
    u32 narrow = menu_glyphs[0];
    const u8 *rows = menu_glyphs + 1U;
    u32 waiting = lead;
    lead = 0U;
    if (c < 0x20U) {
        if (c > narrow) {
            lead = c - narrow;
            return;
        }
        rows += (c - 1U) * 8U;
        for (int row = 0; row < 8; row++) {
            u32 bits = (u32)rows[row] << 27;
            while (bits) {
                int column;
                int length = take_glyph_run(&bits, &column);
                /* The first row is the mark's, above the letter. */
                if (turned)
                    rectangle(x + (row - 1) * scale_x, y + (5 - column - length) * scale_x,
                              scale_x, length * scale_x, value);
                else
                    rectangle(x + column * scale_x, y + (row - 1) * scale_y,
                              length * scale_x, scale_y, value);
            }
        }
        return;
    }
    u32 glyph = (waiting - 1U) * 128U + (c - 0x80U);
    if (!waiting || c < 0x80U || glyph >= menu_wide_glyphs) {
        MENU_AUDIT_MISSING(c);
        return;
    }
    rows += narrow * 8U + glyph * 24U;
    int dot = scale_x >= 2 ? 2 : 1;
    int left, top;
    if (turned) {
        left = x + (7 * scale_x - 12 * dot) / 2;
        top = y + (MENU_SIDEBAR_LETTER_ADVANCE + 5 * scale_x - 12 * dot) / 2;
    } else {
        left = x - 6 * scale_x + 6 * (scale_x - dot);
        /* Large text is centred on the Latin letters. Small text is taller
         * than the line: under the list it starts at the footer's edge, clear
         * of the help line. */
        top = scale_y > 2 ? y + (7 * scale_y - 12 * dot) / 2 :
              look_drew ? y - 5 : /* a look places its own lines */
              y >= MENU_HELP_Y ? y - 1 :
              (y == MENU_NOTE_CENTER_Y || y == MENU_NOTE_CENTER_Y + 2) ? MENU_NOTE_CENTER_TOP :
              y >= MENU_NOTE2_Y ? MENU_NOTE2_TOP :
              y >= MENU_FOOTER_Y ? MENU_FOOTER_Y : y - 5;
    }
    for (int row = 0; row < 12; row++) {
        u32 bits = (u32)(rows[row * 2] | rows[row * 2 + 1] << 8) << 20;
        while (bits) {
            int column;
            int length = take_glyph_run(&bits, &column);
            if (turned)
                rectangle(left + row * dot, top + (12 - column - length) * dot,
                          dot, length * dot, value);
            else
                rectangle(left + column * dot, top + row * dot,
                          length * dot, dot, value);
        }
    }
}

static inline int language_byte(char c) {
    return menu_glyphs && ((u8)(c - 1) < 31U || (u8)c >= 0x80U);
}

/* Share the run loop across the menu, help labels and battery text. */
static __attribute__((noinline)) void draw_character_scaled(
    int x, int y, char c, int scale_x, int scale_y, u32 value) {
    if (__builtin_expect(language_byte(c), 0)) {
        draw_language_glyph(x, y, (u8)c, scale_x, scale_y, value, 0);
        return;
    }
    const struct glyph *glyph = find_glyph(c);
#ifdef BIRD_MENU_TEXT_AUDIT
    if (c != ' ' && !(glyph->row[0] | glyph->row[1] | glyph->row[2] | glyph->row[3] |
                      glyph->row[4] | glyph->row[5] | glyph->row[6]))
        MENU_AUDIT_MISSING(c);
#endif
    for (int row = 0; row < 7; row++) {
        u32 bits = (u32)glyph->row[row] << 27;
        while (bits) {
            int column;
            int length = take_glyph_run(&bits, &column);
            rectangle(x + column * scale_x, y + row * scale_y,
                      length * scale_x, scale_y, value);
        }
    }
    if ((u32)(u8)c - 'a' < sizeof(font_mark))
        draw_mark(x, y, c, scale_x, scale_y, value, 0);
}

static void draw_character(int x, int y, char c, int scale, u32 value) {
    draw_character_scaled(x, y, c, scale, scale, value);
}

static void draw_text(int x, int y, const char *text, int scale, u32 value) {
    MENU_AUDIT_BEGIN(x, y, scale, text, string_length(text));
    while (*text) {
        draw_character(x, y, *text++, scale, value);
        x += 6 * scale;
    }
    MENU_AUDIT_END();
}

/* How wide the letters of the row being drawn are: narrower for a long one. */
static int text_scale_x = MENU_ITEM_SCALE_X;

static void draw_text_limited(int x, int y, const char *text, int scale, u32 value, u32 limit) {
    MENU_AUDIT_BEGIN(x, y, scale, text, limit);
    while (*text && limit) {
        draw_character(x, y, *text++, scale, value);
        x += 6 * scale;
        limit--;
    }
    MENU_AUDIT_END();
}

/* A name that goes on past its row ends in two dots. */
static void draw_item_text_limited(int x, int y, const char *text,
                                   u32 value, u32 limit) {
    int cut = string_length(text) > limit;
    if (cut) MENU_AUDIT_CUT(text, limit, string_length(text));
    MENU_AUDIT_BEGIN(x, y, text_scale_x, text, limit);
    while (*text && limit) {
        char c = *text++;
        draw_character_scaled(x, y, cut && limit <= 2U ? '.' : c,
                              text_scale_x, MENU_ITEM_SCALE_Y, value);
        x += 6 * text_scale_x;
        limit--;
    }
    MENU_AUDIT_END();
}

static void draw_item_text(int x, int y, const char *text, u32 value) {
    draw_item_text_limited(x, y, text, value, 0xffffffffU);
}

static void draw_item_text_window(int x, int y, const char *text,
                                  u32 length, u32 offset, u32 value, u32 letters) {
    u32 index;
    u32 cycle = length + MENU_SCROLL_GAP;
    MENU_AUDIT_BEGIN(x, y, text_scale_x, text, length);
    for (index = 0U; index < letters; index++) {
        u32 source = offset + index;
        char character;
        if (!offset && source >= length) break;
        source %= cycle;
        character = source < length ? text[source] : ' ';
        draw_character_scaled(x, y, character, text_scale_x,
                              MENU_ITEM_SCALE_Y, value);
        x += 6 * text_scale_x;
    }
    MENU_AUDIT_END();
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
    label_x = MENU_BATTERY_TEXT_RIGHT;
    if (bar_battery_percent())
        label_x -= (int)(length * 6U * MENU_LABEL_SCALE);
    if (!bar_battery_icon()) {
        if (bar_battery_percent())
            draw_text(label_x, MENU_TOP_BAR_Y + 13, label, MENU_LABEL_SCALE, tone);
#ifndef LOOK_DRAWS_MARKS
        draw_menu_marks(label_x - (bar_battery_percent() ? 8 : 0), MENU_BATTERY_ICON_Y + 2, idle);
#endif
        return;
    }
    icon_x = label_x - (bar_battery_percent() ? 15 : 10);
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
    if (bar_battery_percent())
        draw_text(label_x,
                  MENU_TOP_BAR_Y + 13, label, MENU_LABEL_SCALE, tone);
#ifndef LOOK_DRAWS_MARKS
    draw_menu_marks(icon_x - 8, MENU_BATTERY_ICON_Y + 2, idle);
#endif
}

static const char *selected_note(void);
static const char *selected_choice_action(void);
static const char *choices_note(void);
static void choices_open(void);
__attribute__((noinline, minsize)) static void choices_leave(void);
static int choices_input(u32 code);

static __attribute__((noinline, minsize)) u32 current_count(void) {
    if (view == VIEW_MENU) return menu_row_count;
    if (view == VIEW_SYSTEMS) return list_count(MENU_LIST_SYSTEMS);
    if (view == VIEW_GAMES) return catalog_system_entry_count(active_system);
    if (view == VIEW_FAVORITES) return favorite_rows();
    if (view == VIEW_RECENT) return recent_shown();
    if (view == VIEW_COLLECTIONS) return collection_rows();
    if (view == VIEW_COLLECTION) return open_count;
    if (view == VIEW_ADD) return add_rows();
    if (view == VIEW_SEARCH) return search_count;
    if (view == VIEW_CHOICES) return choices_rows();
    if (view == VIEW_MEDIA_CATEGORIES) return shelf_rows(media_section);
    return catalog_media_category_entry_count(active_media_category);
}

/* Phase 3B uses stable fixed pages. The row count is derived from the exact
 * content height so every page is nine complete row slots with no clipped
 * tenth row or unused partial-row strip. Movement within every page remains a
 * two-row dirty update. Selection alone therefore reconstructs the exact page
 * after resume without adding another persisted state field. */
static u32 viewport_first(u32 current_view, u32 current_selection) {
    /* Search shows its results below what was typed. */
    if (current_view == VIEW_SEARCH)
        return current_selection / SEARCH_ROWS * SEARCH_ROWS - 1U;
    return (current_selection / MENU_PAGE_ROWS) * MENU_PAGE_ROWS;
}

struct launcher_palette {
    u32 background;
    u32 panel;
    u32 menu_panel;
    u32 menu_shadow;
    u32 selected;
    u32 primary;
    u32 muted;
    u32 inert;
    u32 sidebar;
    u32 ink;
    u32 charging;
    u32 well; /* behind the list's divider and behind a missing game picture */
};

#ifdef BIRD_STATIC_BASE_PATH
/* "Color the menu from it" (docs/START_PICTURE.md): the start picture's file may
 * end in the finished colors. themes.py worked them out when the picture was
 * chosen, so there is nothing to compute here. */
#define PICTURE_COLORS 0x3153524f4c4f4342UL /* "BCOLORS1" */
static struct {
    u64 magic; /* 0: birdOS's own colors */
    struct launcher_palette palette;
} picture_colors;
_Static_assert(sizeof(picture_colors) == 56, "themes.py writes this");
#endif

/* One copy: inlined it was in every drawing path. */
static __attribute__((noinline, minsize)) void load_launcher_palette(struct launcher_palette *palette) {
    palette->background = BIRD_BACKGROUND_FILL;
    palette->panel = color(239, 226, 217);
    palette->sidebar = color(239, 226, 217);
    palette->menu_panel = color(36, 10, 18);
    palette->menu_shadow = color(15, 8, 12);
    palette->selected = color(239, 226, 217);
    palette->primary = color(239, 226, 217);
    palette->muted = color(205, 170, 169);
    palette->inert = color(132, 96, 102);
    palette->ink = color(36, 10, 18);
    palette->charging = color(88, 137, 104);
    palette->well = color(55, 18, 29);
#ifdef BIRD_STATIC_BASE_PATH
    if (picture_colors.magic) *palette = picture_colors.palette;
#endif
}

#ifdef BIRD_STATIC_BASE_PATH
__attribute__((noinline, minsize)) static void open_static_base(void) {
    long mapped;
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888) return;
    static_base_fd = (int)sys_open(BIRD_STATIC_BASE_PATH, O_RDONLY);
    if (static_base_fd < 0) return;
    mapped = sys_lseek(static_base_fd, 0, SEEK_END);
    if (mapped != (long)STATIC_BASE_BYTES &&
        !(mapped == (long)(STATIC_BASE_BYTES + sizeof(picture_colors)) &&
          sys_pread(static_base_fd, &picture_colors, sizeof(picture_colors),
                    STATIC_BASE_BYTES) == (long)sizeof(picture_colors) &&
          picture_colors.magic == PICTURE_COLORS)) {
        picture_colors.magic = 0;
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

__attribute__((noinline, minsize)) static void close_static_base(void) {
    if (static_base) {
        sys_munmap((void *)static_base, STATIC_BASE_BYTES);
        static_base = 0;
    }
    static_base_read = 0U;
    if (static_base_fd >= 0) {
        sys_close(static_base_fd);
        static_base_fd = -1;
    }
}

/* The start leaves this file's digest to `bird-ready picture`, so a bad card
 * block can still be met here. Then the menu goes on with its plain
 * background. */
__attribute__((noinline, minsize)) static int static_base_readable(u64 offset) {
    u64 first = offset & ~4095UL;
    if (!static_base) return 0;
    if (static_base_read >= STATIC_BASE_BYTES - first) return 1;
    if (populate_pages(static_base + first, STATIC_BASE_BYTES - first) < 0) {
        log_text("menu background unreadable\n");
        close_static_base();
        return 0;
    }
    static_base_read = STATIC_BASE_BYTES - first;
    return 1;
}
#else
#define open_static_base() ((void)0)
#define close_static_base() ((void)0)
#endif

__attribute__((noinline, minsize)) static int static_base_is_available(void) {
#ifdef BIRD_STATIC_BASE_PATH
    return static_base_readable(THEME_RESTORE_FOOTER_OFFSET);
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
    if (framebuffer_path == FRAMEBUFFER_PATH_RETURN) {
        int start = (int)y;
        int rows = (int)height;
        if (!clip_return_rows(&start, &rows)) return;
        source_offset += (u64)(return_y + start - (int)y) * source_stride;
        y = (u32)start;
        height = (u32)rows;
    }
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
                UNROLLED(10)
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
    if (framebuffer_path == FRAMEBUFFER_PATH_DIAGNOSTIC ||
        !static_base_readable(0U))
        return 0;
    BIRD_THEME_COPY_STATIC_BASE(copy_static_base_region);
    return 1;
#else
    return 0;
#endif
}

/* The palette can survive an unreadable picture. Match draw_static_base. */
static u32 plain_footer_color(void) {
#ifdef BIRD_STATIC_BASE_PATH
    if (picture_colors.magic) return picture_colors.palette.background;
#endif
    return BIRD_BACKGROUND_FILL;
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
                MENU_FOOTER_X * 4U);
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
    int mapped = framebuffer_path == FRAMEBUFFER_PATH_RG34XX_XRGB8888 &&
                 static_base_is_available();
    if (framebuffer_path != FRAMEBUFFER_PATH_RG34XX_XRGB8888 ||
        (!mapped && !footer_background_captured)) {
        rectangle(MENU_FOOTER_X, y, MENU_TOP_BAR_WIDTH, height,
                  plain_footer_color());
        return;
    }
    BIRD_PROFILE_RECTANGLE(MENU_FOOTER_X, y, MENU_TOP_BAR_WIDTH, height);
    for (row = 0U; row < (u32)height; row++) {
        const u64 *source;
        volatile u64 *target = (volatile u64 *)(fb +
            (u64)(y + (int)row) * RG34XX_FB_STRIDE +
            MENU_FOOTER_X * 4U);
        u32 pairs = MENU_TOP_BAR_WIDTH / 2U;
        if (mapped) {
#ifdef BIRD_STATIC_BASE_PATH
            source = (const u64 *)(static_base + THEME_RESTORE_FOOTER_OFFSET +
                (u64)(y + (int)row - THEME_RESTORE_FOOTER_Y0) *
                    THEME_RESTORE_FOOTER_STRIDE +
                (MENU_FOOTER_X - THEME_RESTORE_FOOTER_X0) * 4U);
#else
            source = 0;
#endif
        } else {
            source = footer_background + (u32)(source_y + (int)row) * pairs;
        }
        UNROLLED(4)
        while (pairs >= 4U) {
            xrgb_quad a = ((const xrgb_quad *)source)[0], b = ((const xrgb_quad *)source)[1];
            ((volatile xrgb_quad *)target)[0] = a;
            ((volatile xrgb_quad *)target)[1] = b;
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
              palette->well);
    rectangle(MENU_ROW_LEFT, MENU_CONTENT_Y, MENU_ROW_WIDTH, MENU_CONTENT_H,
              palette->menu_panel);
}

static void draw_static_chrome(const struct launcher_palette *palette) {
    rectangle(SIDEBAR_X + 3, SIDEBAR_Y + MENU_CONTENT_H,
              MENU_TOP_BAR_WIDTH - 3, MENU_SHADOW_H,
              palette->menu_shadow);
    rectangle(MENU_TOP_BAR_X, MENU_TOP_BAR_Y,
              MENU_TOP_BAR_WIDTH, MENU_TOP_BAR_H,
              palette->panel);
    rectangle(SIDEBAR_X, SIDEBAR_Y, SIDEBAR_WIDTH,
              MENU_CONTENT_H, palette->sidebar);
    draw_content_background(palette);
}

/* What the open menu covers and the closed one does not: its left and right
 * ends, and the gap below the top bar. The artwork is let go after the start,
 * so this keeps those pixels, once a launcher and only if a picture shows. */
static const struct { u16 x, y, width, height; } beside_cover[] = {
    {FRAME_ASIDE_X, MENU_TOP_BAR_Y, FRAME_HOME_X - FRAME_ASIDE_X, MENU_TOP_BAR_H},
    {FRAME_ASIDE_X, MENU_CONTENT_Y, FRAME_HOME_X - FRAME_ASIDE_X,
     MENU_CONTENT_H + MENU_SHADOW_H},
    {FRAME_HOME_X, MENU_CONTENT_Y + MENU_CONTENT_H, 4, MENU_SHADOW_H},
    {BESIDE_X, MENU_TOP_BAR_Y + MENU_TOP_BAR_H,
     FRAME_HOME_X + MENU_TOP_BAR_WIDTH - BESIDE_X,
     MENU_CONTENT_Y - MENU_TOP_BAR_Y - MENU_TOP_BAR_H},
    {FRAME_HOME_X + MENU_TOP_BAR_WIDTH, BESIDE_Y,
     BESIDE_X + BESIDE_WIDTH - FRAME_HOME_X - MENU_TOP_BAR_WIDTH,
     BESIDE_H + MENU_SHADOW_H},
};
/* The two ends and the gap together span two side strips of the
 * picture's height, plus the four pixels across the start of the shadow. */
#define BESIDE_COVER_PAIRS ((FRAME_HOME_X - FRAME_ASIDE_X) * (BESIDE_H + MENU_SHADOW_H) + \
                            2 * MENU_SHADOW_H)
static u64 beside_background[BESIDE_COVER_PAIRS];
static int beside_background_captured;

static __attribute__((noinline)) void move_beside_background(int restore) {
    u64 *kept = beside_background;
    for (u32 i = 0U; i < sizeof(beside_cover) / sizeof(beside_cover[0]); i++) {
        u32 pairs = beside_cover[i].width / 2U;
        for (int y = beside_cover[i].y;
             y < beside_cover[i].y + beside_cover[i].height; y++, kept += pairs) {
            volatile u64 *row;
            int at = y;
            if (framebuffer_path == FRAMEBUFFER_PATH_RETURN) {
                at = y - return_y;
                if (at < 0 || at >= return_rows) continue;
            }
            row = (volatile u64 *)(fb + (u64)(u32)at * RG34XX_FB_STRIDE +
                                   beside_cover[i].x * 4U);
            u32 pair = 0U;
            UNROLLED(4)
            for (; pair + 1U < pairs; pair += 2U) {
                if (restore) *(volatile xrgb_quad *)(row + pair) = *(const xrgb_quad *)(kept + pair);
                else *(xrgb_quad *)(kept + pair) = *(const volatile xrgb_quad *)(row + pair);
            }
            if (pair < pairs) {
                if (restore) row[pair] = kept[pair];
                else kept[pair] = row[pair];
            }
        }
        if (restore)
            BIRD_PROFILE_RECTANGLE(beside_cover[i].x, beside_cover[i].y,
                                   beside_cover[i].width, beside_cover[i].height);
    }
}

static void capture_beside_background(void) {
    if (beside_background_captured) return;
    move_beside_background(0);
    beside_background_captured =
        framebuffer_path != FRAMEBUFFER_PATH_RETURN ||
        return_y + return_rows >= BESIDE_Y + BESIDE_H + MENU_SHADOW_H;
}

static void restore_beside_background(void) {
    if (beside_background_captured) move_beside_background(1);
}

/* The panel without its picture. */
static void draw_beside_background(const struct launcher_palette *palette) {
    rectangle(BESIDE_X, BESIDE_Y, BESIDE_WIDTH, BESIDE_H, palette->menu_panel);
    rectangle(BESIDE_X, BESIDE_Y + BESIDE_H, BESIDE_WIDTH, MENU_SHADOW_H,
              palette->menu_shadow);
}

static void draw_open_chrome(const struct launcher_palette *palette) {
    capture_beside_background();
    draw_static_chrome(palette);
    draw_beside_background(palette);
}

static void draw_static_base(const struct launcher_palette *palette) {
    if (copy_static_base()) {
        if (beside) draw_open_chrome(palette);
        else draw_static_chrome(palette);
        return;
    }
    /* A generated footer needs only its fill color. Keep the saved artwork
     * untouched when drawing from a mapped file above. */
    footer_background_captured = 0;
    /* The fallback writes every visible pixel exactly once. It reproduces the
     * final static chrome without first clearing the full frame and then
     * overpainting large panels, keeping Phase 5A inside one-page traffic. */
    rectangle(0, 0, SCREEN_W, 36, palette->background);
    rectangle(0, 36, SCREEN_SIDE, 40, palette->background);
    rectangle(SCREEN_SIDE, 36, 400, 40, palette->panel);
    rectangle(SCREEN_SIDE + 400, 36, SCREEN_SIDE, 40, palette->background);
    rectangle(0, 76, SCREEN_W, 28, palette->background);
    rectangle(0, MENU_CONTENT_Y, SCREEN_SIDE, MENU_CONTENT_H, palette->background);
    rectangle(SCREEN_SIDE, MENU_CONTENT_Y, SIDEBAR_WIDTH, MENU_CONTENT_H, palette->sidebar);
    if (!beside) draw_content_background(palette);
    rectangle(SCREEN_SIDE + MENU_TOP_BAR_WIDTH, MENU_CONTENT_Y, SCREEN_SIDE, MENU_CONTENT_H, palette->background);
    rectangle(0, MENU_CONTENT_Y + MENU_CONTENT_H, SCREEN_SIDE + 3, MENU_SHADOW_H, palette->background);
    rectangle(SCREEN_SIDE + 3, MENU_CONTENT_Y + MENU_CONTENT_H, MENU_TOP_BAR_WIDTH - 3, MENU_SHADOW_H, palette->menu_shadow);
    rectangle(SCREEN_SIDE + MENU_TOP_BAR_WIDTH, MENU_CONTENT_Y + MENU_CONTENT_H, SCREEN_SIDE, MENU_SHADOW_H, palette->background);
    rectangle(0, MENU_CONTENT_Y + MENU_CONTENT_H + MENU_SHADOW_H, SCREEN_W,
              (int)RG34XX_FB_HEIGHT - (MENU_CONTENT_Y + MENU_CONTENT_H + MENU_SHADOW_H), palette->background);
    if (beside) draw_open_chrome(palette);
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
    if (__builtin_expect(language_byte(c), 0)) {
        draw_language_glyph(x, y, (u8)c, scale, scale, value, 1);
        return;
    }
    const struct glyph *glyph = find_glyph(c);
#ifdef BIRD_MENU_TEXT_AUDIT
    if (c != ' ' && !(glyph->row[0] | glyph->row[1] | glyph->row[2] | glyph->row[3] |
                      glyph->row[4] | glyph->row[5] | glyph->row[6]))
        MENU_AUDIT_MISSING(c);
#endif
    for (int row = 0; row < 7; row++) {
        u32 bits = (u32)glyph->row[row] << 27;
        while (bits) {
            int column;
            int length = take_glyph_run(&bits, &column);
            rectangle(x + row * scale, y + (5 - column - length) * scale,
                      scale, length * scale, value);
        }
    }
    if ((u32)(u8)c - 'a' < sizeof(font_mark))
        draw_mark(x, y, c, scale, scale, value, 1);
}

static void draw_text_vertical(int x, int y, const char *text, int scale,
                               u32 value, u32 length) {
    u32 index;
    MENU_AUDIT_BEGIN(x, y, scale, text, length);
    for (index = 0U; index < length; index++)
        draw_character_rotated_ccw(
            x, y + (int)(length - index - 1U) *
                       MENU_SIDEBAR_LETTER_ADVANCE,
            text[index], scale, value);
    MENU_AUDIT_END();
}

static __attribute__((noinline, minsize)) const char *current_sidebar_label(void) {
    if (view == VIEW_ADD) return menu_word[WORD_ADD_TO];
    if (view == VIEW_COLLECTION && find_collection(open_name) < collection_count)
        return collection_label[find_collection(open_name)];
    if (view == VIEW_MEDIA_ENTRIES)
        return catalog_media_category_name(active_media_category);
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return catalog_system_name(active_system);
    return menu_node[view_node()].label;
}

static void draw_sidebar_label(const struct launcher_palette *palette) {
    const char *label = current_sidebar_label();
    u32 length;
    int width;
    int height;
    int x;
    int y;
    char shown[(MENU_CONTENT_H - 5 * MENU_SIDEBAR_SCALE) /
               MENU_SIDEBAR_LETTER_ADVANCE + 1];

    length = (u32)string_length(label);
    if (length > (u32)sizeof(shown)) {
        MENU_AUDIT_CUT(label, sizeof(shown), length);
        for (length = 0U; length < (u32)sizeof(shown) - 2U; length++)
            shown[length] = label[length];
        shown[length++] = '.';
        shown[length++] = '.';
        label = shown;
    }
    width = 7 * MENU_SIDEBAR_SCALE;
    height = length ? (int)(length - 1U) *
                          MENU_SIDEBAR_LETTER_ADVANCE +
                      5 * MENU_SIDEBAR_SCALE : 0;
    x = SIDEBAR_X + (SIDEBAR_WIDTH - width) / 2;
    y = SIDEBAR_Y + (MENU_CONTENT_H - height) / 2;
    draw_text_vertical(x, y, label, MENU_SIDEBAR_SCALE,
                       palette->ink, length);
}

/* The way here, as in PLAY / SYSTEMS / GBA. Too long for the bar, it loses its
 * first names, because the last ones say where you are. */
static __attribute__((noinline, minsize)) u32 current_breadcrumb(char *path, u32 limit) {
    const char *name[8];
    u32 count = 0U, length = 0U, total = 0U;
    if (!limit) return 0U;
    if (view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION ||
        (view == VIEW_GAMES && active_system != ports_system(&catalog)))
        name[count++] = current_sidebar_label();
    /* "Add to" says what it adds instead of the way there. */
    if (view == VIEW_ADD) {
        name[count++] = item_name(add_item);
        name[count++] = current_sidebar_label();
    }
    for (u32 node = view == VIEW_ADD ? 0U : view_node(); node && count < 8U;
         node = menu_parent(node))
        name[count++] = menu_node[node].label;
    for (u32 i = 0U; i < count; i++)
        total += (u32)string_length(name[i]) + (i ? 3U : 0U);
    while (count > 1U && total > BREADCRUMB_TEXT_LIMIT)
        total -= (u32)string_length(name[--count]) + 3U;
    while (count--) {
        length = breadcrumb_push_text(path, length, limit, name[count]);
        if (count) length = breadcrumb_push_separator(path, length, limit);
    }
    path[length] = 0;
    return length;
}

static __attribute__((noinline, minsize)) void draw_breadcrumb(const struct launcher_palette *palette) {
    char path[64];
    u32 length = current_breadcrumb(path, sizeof(path));

    if (length) {
        draw_text_limited(MENU_TOP_BAR_X + 20,
                          MENU_TOP_BAR_Y + 13,
                          path, MENU_LABEL_SCALE,
                          palette->ink, BREADCRUMB_TEXT_LIMIT);
    }
}

static void draw_header(const struct launcher_palette *palette) {
    draw_sidebar_label(palette);
    draw_breadcrumb(palette);
}

static u32 selected_text_context(void) {
    if (view == VIEW_MENU) return menu_page;
    if (view == VIEW_GAMES) return active_system;
    if (view == VIEW_MEDIA_CATEGORIES) return media_section;
    if (view == VIEW_MEDIA_ENTRIES) return active_media_category;
    return 0U;
}

/* Small pictures in the rows move the names to the right. */
#define ROW_PICTURE_X 8
#define ROW_PICTURE_WIDTH 36
#define ROW_PICTURE_HEIGHT 28
#define ROW_PICTURE_LETTERS 2U

__attribute__((noinline, minsize)) static int rows_have_pictures(void) {
    return pictures_mode == PICTURES_ROWS && view_takes_pictures();
}

static int row_text_x(int pictures) {
    return MENU_TEXT_X + (pictures ? ROW_PICTURE_WIDTH + 4 : 0);
}

static u32 row_text_limit(int pictures) {
    return MENU_LIST_TEXT_LIMIT - (pictures ? ROW_PICTURE_LETTERS : 0U);
}

/* A row that says "LABEL  VALUE": every value ends at the same place, at the
 * right. A value longer than what the label leaves is cut there, and goes past
 * while its row is chosen; the label never moves. */
#define MENU_VALUE_RIGHT (MENU_TEXT_X + MENU_TEXT_WINDOW_WIDTH)
#define VALUE_LETTERS_LEAST 6U
struct row_value {
    const char *text;
    u32 label, room, length; /* letters shown of the label and the value; all of it */
};

/* 0: this row has no value. Pages and lists never do, and cost one look. */
static __attribute__((noinline, minsize)) int row_value_within(const char *name,
                                                               struct row_value *value,
                                                               u32 limit, u32 gap) {
    u32 label = 0U;
    if (!name) return 0;
    while (name[label] && (name[label] != ' ' || name[label + 1U] != ' ')) label++;
    if (!name[label]) return 0;
    value->text = name + label + 2U;
    value->length = (u32)string_length(value->text);
    value->room = value->length;
    if (label + gap + value->length > limit) {
        value->room = label + gap + VALUE_LETTERS_LEAST < limit
                          ? limit - gap - label : VALUE_LETTERS_LEAST;
        if (value->room > value->length) value->room = value->length;
        if (label > limit - 1U - value->room)
            label = limit - 1U - value->room;
    }
    value->label = label;
    return 1;
}

/* What a look asks: its own rows hold MENU_LIST_TEXT_LIMIT letters. */
static int row_value_of(const char *name, struct row_value *value) {
    return row_value_within(name, value, MENU_LIST_TEXT_LIMIT, 2U);
}

/* Names keep their normal size; values use the smaller label letters.
 * Reserve six value cells when possible and a gap for the left chevron. */
#define MENU_VALUE_SCALE MENU_LABEL_SCALE
#define MENU_VALUE_DY 4
#define MENU_VALUE_GAP 24U
static int menu_row_value(const char *name, struct row_value *value, int *left, int *right) {
    if (!row_value_within(name, value, MENU_LIST_TEXT_LIMIT, 2U)) return 0;
    u32 room = (MENU_TEXT_WINDOW_WIDTH - MENU_VALUE_GAP - value->label * 6U * MENU_ITEM_SCALE_X) /
               (6U * MENU_VALUE_SCALE);
    value->room = value->length < room ? value->length : room;
    *left = MENU_TEXT_X;
    *right = MENU_VALUE_RIGHT;
    text_scale_x = MENU_ITEM_SCALE_X;
    return 1;
}

static int row_may_have_value(u32 item) {
    /* Home's rows have none, and one of its tiles may be a game. */
    return view == VIEW_MENU && menu_page && menu_node[item & ITEM_INDEX].kind >= MENU_KIND_OPEN;
}

static void draw_row_picture(u32 item, u32 screen_row);

static int item_is_served(u32 item) {
    return view == VIEW_MENU && menu_page && served_row(item & ITEM_INDEX);
}

/* A row another program filled: a name, and at the right a value in the menu's
 * letters or in small ones, and how strong a signal is. */
#define SERVED_BARS_WIDTH 42

static const char *served_value(u32 node) {
    const struct served_row *row = &served[node - SERVED_FIRST];
    const char *value = menu_node[node].label + string_length(row->label);
    return *value ? value + 2 : value;
}

/* Letters of the name that fit before all that. */
static __attribute__((noinline, minsize)) u32 served_letters(u32 node) {
    const struct served_row *row = &served[node - SERVED_FIRST];
    int width = (int)string_length(served_value(node)) *
                6 * MENU_VALUE_SCALE;
    if (width) width += row->flags & SERVED_CHANGES ? 30 : 12;
    if (row->bars) width += SERVED_BARS_WIDTH;
    width = MENU_TEXT_WINDOW_WIDTH - width;
    return width < 6 * MENU_ITEM_SCALE_X ? 1U : (u32)(width / (6 * MENU_ITEM_SCALE_X));
}

static int scroll_scale_x = MENU_ITEM_SCALE_X;
static int scroll_is_value;

/* What moves when it is too long: the value of a row that has one. */
static const char *current_selected_text(void) {
    u32 item = item_on_row(selection);
    const char *name = item_name(item);
    struct row_value value;
    int pictures = rows_have_pictures();
    scroll_x = row_text_x(pictures);
    scroll_letters = row_text_limit(pictures);
    scroll_scale_x = MENU_ITEM_SCALE_X;
    scroll_is_value = 0;
    if (item_is_served(item)) {
        name = served[(item & ITEM_INDEX) - SERVED_FIRST].label;
        scroll_letters = served_letters(item & ITEM_INDEX);
        return name;
    }
    int left, right;
    if (row_may_have_value(item) && menu_row_value(name, &value, &left, &right)) {
        scroll_letters = value.room;
        scroll_is_value = 1;
        scroll_scale_x = MENU_VALUE_SCALE;
        scroll_x = right - (int)value.room * 6 * scroll_scale_x;
        return value.text;
    }
    return name;
}

/* A game marked finished: the font has no tick. */
static __attribute__((noinline, minsize)) void draw_tick(int x, int y, u32 value) {
    static const u8 rise[6] = { 6, 8, 10, 8, 6, 4 };
    for (int i = 0; i < 6; i++) rectangle(x + 2 * i, y + rise[i], 2, 4, value);
}

__attribute__((noinline, minsize)) static void reset_selected_text_scroll(void) {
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
    if (length <= scroll_letters) return;
    selected_text_scroll.deadline_ms = boot_ms() +
                                       MENU_SCROLL_INITIAL_DELAY_MS;
}

/* Full and partial draws must agree at every pause, including after a wrap. */
static void draw_row_text(int x, int y, const char *text, u32 tone,
                          u32 letters, int selected) {
    if (selected && selected_text_scroll.text == text && selected_text_scroll.offset)
        draw_item_text_window(x, y, text, selected_text_scroll.length,
                              selected_text_scroll.offset, tone, letters);
    else
        draw_item_text_limited(x, y, text, tone, letters);
}

/* The selected value stays distinct from the name while keeping contrast.
 * Preserve the existing palette format, including a supplied picture palette. */
static u32 row_value_tone(const struct launcher_palette *palette, int selected, u32 tone) {
    if (!selected) return tone == palette->inert ? tone : palette->muted;
    if (framebuffer_path == FRAMEBUFFER_PATH_DIAGNOSTIC) return tone;
    u32 rb = ((palette->ink & 0xff00ffU) * 3U + (palette->selected & 0xff00ffU)) >> 2;
    u32 g = ((palette->ink & 0x00ff00U) * 3U + (palette->selected & 0x00ff00U)) >> 2;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

/* Match the normal row's pause, scroll, and two-dot truncation at the smaller
 * scale; never mutate the name renderer's scale. */
static void draw_value_text(int x, int y, const char *text, u32 tone,
                            u32 length, u32 letters, int selected) {
    y += MENU_VALUE_DY;
    u32 offset = selected && selected_text_scroll.text == text
                     ? selected_text_scroll.offset : 0U;
    if (!offset) {
        if (length <= letters) {
            draw_text_limited(x, y, text, MENU_VALUE_SCALE, tone, length);
            return;
        }
        u32 prefix = letters > 2U ? letters - 2U : 0U;
        MENU_AUDIT_CUT(text, prefix, length);
        draw_text_limited(x, y, text, MENU_VALUE_SCALE, tone, prefix);
        draw_text_limited(x + (int)prefix * 6 * MENU_VALUE_SCALE, y,
                          "..", MENU_VALUE_SCALE, tone, letters - prefix);
        return;
    }
    MENU_AUDIT_BEGIN(x, y, MENU_VALUE_SCALE, text, length);
    for (u32 i = 0; i < letters; i++) {
        u32 source = (offset + i) % (length + MENU_SCROLL_GAP);
        draw_character(x + (int)i * 6 * MENU_VALUE_SCALE, y,
                       source < length ? text[source] : ' ', MENU_VALUE_SCALE, tone);
    }
    MENU_AUDIT_END();
}

static void restore_selected_text_scroll(u32 offset) {
    bind_selected_text_scroll(current_selected_text());
    if (selected_text_scroll.length > scroll_letters &&
        offset < selected_text_scroll.length + MENU_SCROLL_GAP)
        selected_text_scroll.offset = offset;
    else
        selected_text_scroll.offset = 0U;
}

static __attribute__((noinline, minsize)) int row_is_muted(u32 row) {
    if (view != VIEW_MENU) return 0;
    if (!menu_page) return menu_row_muted >> row & 1U;
    return served_row(menu_row[row]) &&
           served[menu_row[row] - SERVED_FIRST].flags & (SERVED_HEADING | SERVED_MUTED);
}

/* A value that left and right change stands between chevrons. Both always do
 * something, because every setting goes round. The menu's letters have no "<". */
static __attribute__((noinline, minsize)) void draw_chevrons(int from, int to, int y, u32 tone) {
    for (int row = 0; row < 5; row++) {
        int in = 3 * (row < 3 ? row : 4 - row);
        rectangle(from - 12 - in, y + 3 + row * 3, 3, 3, tone);
        rectangle(to + in, y + 3 + row * 3, 3, 3, tone);
    }
}

/* Whether left and right change this row where it stands. */
static int node_changes_here(u32 node) {
    return menu_node[node].kind == MENU_KIND_SETTING ||
           (served_row(node) && served[node - SERVED_FIRST].flags & SERVED_CHANGES) ||
           node == MENU_NODE_MANAGE_SCREEN_BRIGHTNESS || node == MENU_NODE_MANAGE_SCREEN_VOLUME;
}

/* The label at the left and the value at the right. 0: the row has no value. */
static __attribute__((noinline, minsize)) int draw_row_value(
    u32 item, const char *name, int y, int is_selected, u32 tone,
    const struct launcher_palette *palette) {
    struct row_value value;
    int from, left, right, scale;
    /* Binding the moving text measures the row too, so it comes first. */
    if (is_selected) bind_selected_text_scroll(current_selected_text());
    if (!menu_row_value(name, &value, &left, &right)) return 0;
    scale = text_scale_x;
    u32 name_length = (u32)(value.text - name) - 2U;
    /* This span never scrolls. Avoid the scrolling window's per-cell modulo. */
    if (name_length > value.label) MENU_AUDIT_CUT(name, value.label, name_length);
    MENU_AUDIT_BEGIN(left, y, scale, name, value.label);
    for (u32 i = 0; i < value.label; i++) {
        char c = name_length > value.label && value.label - i <= 2U ? '.' : name[i];
        draw_character_scaled(left + (int)i * 6 * scale, y, c,
                              MENU_ITEM_SCALE_X, MENU_ITEM_SCALE_Y, tone);
    }
    MENU_AUDIT_END();
    from = right - (int)value.room * 6 * MENU_VALUE_SCALE;
    draw_value_text(from, y, value.text, row_value_tone(palette, is_selected, tone), value.length, value.room, is_selected);
    text_scale_x = MENU_ITEM_SCALE_X;
    if (node_changes_here(item & ITEM_INDEX))
        draw_chevrons(from, right + 3, y, is_selected ? palette->ink : palette->muted);
    return 1;
}

static __attribute__((noinline, minsize)) void draw_served_row(
    u32 node, int y, int is_selected, u32 tone, const struct launcher_palette *palette) {
    const struct served_row *row = &served[node - SERVED_FIRST];
    const char *value = served_value(node);
    u32 letters = served_letters(node);
    int right = MENU_VALUE_RIGHT;
    int from;
    for (int bar = 0; row->bars && bar < 4; bar++) {
        int high = 5 + bar * 5;
        rectangle(right - 33 + bar * 9, y + 20 - high, 6, high,
                  bar < row->bars ? tone : is_selected ? palette->muted : palette->inert);
    }
    if (row->bars) right -= SERVED_BARS_WIDTH;
    from = right - (int)string_length(value) * 6 * MENU_VALUE_SCALE;
    draw_text(from, y + MENU_VALUE_DY, value, MENU_VALUE_SCALE, row_value_tone(palette, is_selected, tone));
    if (row->flags & SERVED_HEADING) {
        draw_text(MENU_TEXT_X, y + 6, row->label, MENU_LABEL_SCALE, palette->muted);
        return;
    }
    if (is_selected) bind_selected_text_scroll(current_selected_text());
    draw_row_text(MENU_TEXT_X, y, row->label, tone, letters, is_selected);
    if (row->flags & SERVED_CHANGES)
        draw_chevrons(from, right + 3, y, is_selected ? palette->ink : palette->muted);
}

static void draw_list_row(u32 item_index, u32 screen_row,
                          const struct launcher_palette *palette) {
    u32 item = item_on_row(item_index);
    const char *name = item_name(item);
    int is_selected = item_index == selection;
    int top = MENU_CONTENT_Y + (int)screen_row * MENU_ROW_SPACING;
    int y = top + 5;
    u32 tone = row_is_muted(item_index)
                   ? palette->inert
                   : is_selected ? palette->ink : palette->primary;

    if (!name) return;
    if (is_selected)
        rectangle(MENU_ROW_LEFT, top, MENU_ROW_WIDTH, MENU_ROW_H,
                  palette->selected);
    if (item_is_served(item)) {
        draw_served_row(item & ITEM_INDEX, y, is_selected, tone, palette);
        return;
    }
    if (row_may_have_value(item) &&
        draw_row_value(item, name, y, is_selected, tone, palette))
        return;
    if (is_selected) bind_selected_text_scroll(current_selected_text());
    /* The row geometry and the thumbnail use the same picture decision. */
    int pictures = rows_have_pictures();
    draw_row_text(row_text_x(pictures), y, name, tone, row_text_limit(pictures), is_selected);
    if (pictures) draw_row_picture(item, screen_row);
    if (view == VIEW_ADD ? add_row_is_member(item_index)
                         : view != VIEW_FAVORITES && is_item_favorite(item))
        draw_text(MENU_CONTENT_RIGHT - 18,
                  y, "*", MENU_LABEL_SCALE,
                  is_selected ? palette->ink : palette->primary);
    if (item < ITEM_MEDIA && view != VIEW_ADD &&
        !(view == VIEW_COLLECTION && is_finished_name(open_name)) &&
        is_finished(item))
        draw_tick(MENU_CONTENT_RIGHT - 36, y,
                  is_selected ? palette->ink : palette->primary);
}

static void search_draw(const struct launcher_palette *palette);
static void choices_draw(const struct launcher_palette *palette);

static void draw_content_rows(const struct launcher_palette *palette,
                              u32 start, u32 end) {
    u32 count = current_count();
    u32 first = viewport_first(view, selection);
    if (view == VIEW_SEARCH) {
        search_draw(palette);
        return;
    }
    if (view == VIEW_CHOICES) {
        choices_draw(palette);
        return;
    }
    /* An empty list is left as soon as it is known to be empty. */
    if (!count)
        draw_item_text(MENU_TEXT_X, MENU_CONTENT_Y + 56, menu_word[WORD_LOADING],
                       palette->primary);
    if (end > MENU_PAGE_ROWS) end = MENU_PAGE_ROWS;
    for (u32 i = start; i < end && first + i < count; i++)
        draw_list_row(first + i, i, palette);
}

static void draw_content(const struct launcher_palette *palette) {
    draw_content_rows(palette, 0U, MENU_PAGE_ROWS);
}

static u32 button_layout; /* the effective legacy or independent layout identity */
#include "bird-key.h"

static void key_dot(int x, int y, int w, int h, u32 tone) { rectangle(x, y, w, h, tone); }

/* Original bold 8x10 letters, within the same 14-pixel face cap.
 * Identical adjacent rows are one rectangle, not one draw per dot. */
static void draw_cap_letter(int x, int y, char mark, u32 ink) {
    static const u8 letter[][10] = {
        {60,126,195,195,195,255,255,195,195,195}, /* A */
        {252,254,195,195,254,254,195,195,254,252}, /* B */
        {60,126,195,192,192,192,192,195,126,60}, /* C */
        {252,254,195,195,195,195,195,195,254,252}, /* D */
        {195,195,102,60,24,24,60,102,195,195}, /* X */
        {195,195,102,60,24,24,24,24,24,24}, /* Y */
    };
    int at = mark >= 'A' && mark <= 'D' ? mark - 'A' : mark == 'X' ? 4 : mark == 'Y' ? 5 : -1;
    if (at < 0) {
        draw_character(x + 5, y + 3, mark, 1, ink);
        return;
    }
    for (int row = 0; row < 10;) {
        int end = row + 1;
        while (end < 10 && letter[at][end] == letter[at][row]) end++;
        u32 bits = (u32)letter[at][row] << 24;
        while (bits) {
            int column;
            int length = take_glyph_run(&bits, &column);
            rectangle(x + 3 + column, y + 2 + row, length, end - row, ink);
        }
        row = end;
    }
}

/* The button that does the job of this letter, as the person's layout has it. */
static void draw_face_button(int x, int y, char button,
                             const struct launcher_palette *palette) {
    char name[2] = {button, 0};
    char mark = bird_key_letter(name);
    u32 fill = bird_key_fill(name, palette->primary);
    u32 ink = bird_key_ink(name, palette->ink);
    if (!mark && !layout_mark(button_layout, bird_key_at(name))) {
        bird_key_shape(name, x + 7, y + 7, 14, palette->muted, key_dot);
        return;
    }
    rectangle(x + 4, y, 6, 2, fill);
    rectangle(x + 2, y + 2, 10, 2, fill);
    rectangle(x, y + 4, 14, 6, fill);
    rectangle(x + 2, y + 10, 10, 2, fill);
    rectangle(x + 4, y + 12, 6, 2, fill);
    if (mark) draw_cap_letter(x, y, mark, ink);
    else bird_key_shape(name, x + 7, y + 7, 14, ink, key_dot);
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

static int page_control_width(int word) {
    return 20 + MENU_CONTROL_TEXT_GAP + 20 +
           (word ? MENU_CONTROL_TEXT_GAP +
                       (int)string_length(menu_word[WORD_PAGE]) * 6 *
                           MENU_LABEL_SCALE
                 : 0);
}

static int draw_page_control(int x, int word,
                             const struct launcher_palette *palette) {
    draw_shoulder_button(x, MENU_HELP_Y, 'L', palette);
    x += 20 + MENU_CONTROL_TEXT_GAP;
    draw_shoulder_button(x, MENU_HELP_Y, 'R', palette);
    if (!word) return x + 20;
    x += 20 + MENU_CONTROL_TEXT_GAP;
    draw_text(x, MENU_HELP_Y, menu_word[WORD_PAGE], MENU_LABEL_SCALE, palette->primary);
    return x + (int)string_length(menu_word[WORD_PAGE]) * 6 * MENU_LABEL_SCALE;
}

/* What pressing A on an item would start, if anything. */
__attribute__((noinline, minsize)) static struct pending_launch_state launch_of_item(u32 item) {
    struct pending_launch_state launch = {PENDING_LAUNCH_NONE, 0U, 0U};
    u32 index = item & ITEM_INDEX;
    if (!item_exists(item)) return launch;
    if (item < ITEM_MEDIA) {
        launch.kind = PENDING_LAUNCH_GAME;
        launch.index = index;
    } else if (item < ITEM_NODE) {
        launch.kind = PENDING_LAUNCH_MEDIA;
        launch.active_index = catalog_media_entry_category(index);
        launch.index = index - catalog_media_category_first(launch.active_index);
    } else if (item < ITEM_SYSTEM && (menu_node[index].kind == MENU_KIND_OPEN ||
               index == MENU_NODE_MANAGE_SYSTEM_ABOUT) &&
               index != MENU_NODE_MANAGE_APPEARANCE_TILES && /* the menu's own */
               index != MENU_NODE_MANAGE_APPEARANCE_RESET &&
               !page_name(index) &&
               !node_changes_here(index)) {
        launch.kind = PENDING_LAUNCH_TOOL;
        launch.index = index;
    }
    return launch;
}

static int launch_is_pending(const struct pending_launch_state *launch) {
    return launch->kind != PENDING_LAUNCH_NONE &&
           launch->kind == pending_launch.kind &&
           launch->index == pending_launch.index &&
           launch->active_index == pending_launch.active_index;
}

static __attribute__((noinline)) int current_selection_matches_pending(void) {
    struct pending_launch_state launch;
    if (pending_launch.kind == PENDING_LAUNCH_NONE) return 0;
    launch = launch_of_item(item_on_row(selection));
    return launch_is_pending(&launch);
}

/* Anything that opens, and places, but not settings, roots or power. */
static int item_can_be_favorite(u32 item) {
    u32 node = item & ITEM_INDEX;
    if (item >= ITEM_COLLECTION || !item_exists(item)) return 0;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM || menu_node[node].recent) return 1;
    if (!menu_node[node].parent || (menu_node[node].kind != MENU_KIND_PAGE &&
                                    menu_node[node].kind != MENU_KIND_LIST))
        return 0;
    while (menu_node[node].parent) node = menu_node[node].parent;
    return node != MENU_NODE_MANAGE && node != MENU_NODE_QUIT;
}

static int item_is_locked(u32 item) {
    return item >= ITEM_NODE && item < ITEM_SYSTEM &&
           node_is_locked(item & ITEM_INDEX);
}

/* What A does on the selected row, or 0. */
/* Left and right go through the languages the card has; A on the row opens the
 * screen where one is chosen, added or removed (docs/LANGUAGES.md). */
static int on_language_row(void) {
    return view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING &&
           menu_node[selected_node()].target == SETTING_LANGUAGE;
}

static __attribute__((noinline, minsize)) const char *selected_action(void) {
    u32 item = item_on_row(selection);
    u32 kind = selected_kind();
    if (current_selection_matches_pending()) return menu_word[WORD_CANCEL];
    if (item_is_locked(item)) return 0;
    if (view == VIEW_ADD)
        return menu_word[item == ITEM_NEW_COLLECTION || item > (ITEM_HOME | HOME_ROW_ON)
                             ? WORD_SELECT
                         : add_row_is_member(selection) ? WORD_REMOVE : WORD_ADD];
    if (view == VIEW_SEARCH && selection == SEARCH_KEYS)
        return menu_word[WORD_TYPE];
    if (view == VIEW_CHOICES) return selected_choice_action();
    if (view != VIEW_MENU)
        return menu_word[item != ITEM_NONE && item >= ITEM_NODE ? WORD_OPEN : together ? WORD_SELECT : WORD_PLAY];
    if (kind == MENU_KIND_SERVED) {
        const char *word = served[selected_node() - SERVED_FIRST].a;
        return word && *word ? word : 0;
    }
    if (kind == MENU_KIND_INFO) {
#ifdef BIRD_DEVICE_NO_STICKS
        if (storage_ready && !menu_lock && selected_node() == MENU_NODE_MANAGE_CONTROLS_KEYS_DPAD)
            return menu_word[WORD_CHANGE];
#endif
        return 0;
    }
    if (row_is_muted(selection)) return 0;
    return menu_word[on_language_row() ? WORD_OPEN :
                     node_changes_here(selected_node()) ? WORD_CHANGE : WORD_SELECT];
}

/* Whether Y does something: it adds the row to Favorites or a collection, and
 * on a collection's name it edits that. */
static int collection_item(u32 item) {
    return item >= ITEM_COLLECTION && item < ITEM_NEW_COLLECTION && item_exists(item);
}

static __attribute__((noinline, minsize)) int on_collection_row(void) {
    return collection_item(item_on_row(selection));
}

static __attribute__((noinline, minsize)) int selected_can_be_favorite(void) {
    if (menu_lock || view == VIEW_ADD || view == VIEW_CHOICES) return 0;
    if (view == VIEW_COLLECTIONS) return selection < collection_count;
    if (view == VIEW_GAMES || view == VIEW_FAVORITES || view == VIEW_COLLECTION)
        return 1;
    /* A Home tile may need a catalogue lookup. Resolve it once per row. */
    u32 item = item_on_row(selection);
    return collection_item(item) || item_can_be_favorite(item);
}

static __attribute__((noinline, minsize)) int selected_can_go_home(void) {
    if (menu_lock || view != VIEW_MENU) return 0;
    u32 item = item_on_row(selection);
    /* A tile whose game or system is gone is its own item: it can be moved and taken off. */
    return item_can_be_home(item) ||
           (!menu_page && item >= (ITEM_NODE | HOME_TILE_FIRST) && item < ITEM_SYSTEM);
}

#define RANDOM_NONE 0U
#define RANDOM_HERE 1U   /* a row of this list */
#define RANDOM_INSIDE 2U /* open the row, then one of its rows */
#define RANDOM_GAMES 3U  /* any game */
/* What X picks from. */
static int choices_of_game(void);

static __attribute__((noinline, minsize)) u32 random_scope(void) {
    /* On a game's Start page X opens the game's page, so the footer every
     * look draws for X says so. Put back at the next footer elsewhere. */
    static const char *x_word;
    if (x_word) menu_word[WORD_RANDOM] = x_word, x_word = 0;
    /* Two people agree on a game. */
    if (view == VIEW_ADD || view == VIEW_SEARCH || (together && view != VIEW_MENU)) return RANDOM_NONE;
    if (view == VIEW_CHOICES) {
        if (!choices_of_game()) return RANDOM_NONE;
        x_word = menu_word[WORD_RANDOM];
        menu_word[WORD_RANDOM] = menu_word[WORD_DETAILS];
        return RANDOM_HERE;
    }
    /* A kid stays in the list on the screen. */
    if (menu_lock == MENU_LOCK_KIDS)
        return view != VIEW_MENU && view != VIEW_SYSTEMS &&
                       view != VIEW_MEDIA_CATEGORIES && current_count() > 1U
                   ? RANDOM_HERE : RANDOM_NONE;
    if (view == VIEW_MENU) {
        /* The row's own node, even when a Home tile stands for a game. */
        u32 node = selected_node();
        if (served_row(node)) {
            const char *word = served[node - SERVED_FIRST].x;
            if (!word || !*word) return RANDOM_NONE;
            x_word = menu_word[WORD_RANDOM];
            menu_word[WORD_RANDOM] = word;
            return RANDOM_HERE;
        }
        /* Not on Home: the first picture stays as it was. */
        if (node == MENU_NODE_PLAY_SYSTEMS) return RANDOM_GAMES;
        return menu_node[node].kind == MENU_KIND_LIST &&
                       (menu_node[node].target == MENU_LIST_PORTS ||
                        menu_node[node].target == MENU_LIST_FAVORITES ||
                        menu_node[node].target == MENU_LIST_RECENT) &&
                       list_count(menu_node[node].target)
                   ? RANDOM_INSIDE : RANDOM_NONE;
    }
    if (view == VIEW_SYSTEMS || view == VIEW_COLLECTIONS || view == VIEW_MEDIA_CATEGORIES) {
        u32 item = item_on_row(selection);
        if (view != VIEW_MEDIA_CATEGORIES || item >= ITEM_NODE)
            return item >= ITEM_SYSTEM && item_exists(item) ? RANDOM_INSIDE : RANDOM_NONE;
    }
    return current_count() - first_file_row() > 1U ? RANDOM_HERE : RANDOM_NONE;
}

static const char *pending_launch_name(
    const struct pending_launch_state *pending) {
    if (pending->kind == PENDING_LAUNCH_GAME)
        return catalog_entry_name(pending->index);
    if (pending->kind == PENDING_LAUNCH_TOOL)
        return menu_node[pending->index].label;
    return catalog_media_entry_name(
        catalog_media_category_first(pending->active_index) + pending->index);
}

static __attribute__((noinline, minsize)) void draw_pending_status(const struct launcher_palette *palette) {
    const char *prefix;
    const char *name;
    u32 prefix_length;
    u32 value;
    int x;

    if (pending_launch.kind == PENDING_LAUNCH_NONE) {
        const char *note = selected_note();
        /* The strip has two spare rows below the text. Letters with a mark need
         * them, and the languages show their own note in English too. */
        int low = (language && language != LANGUAGE_UNKNOWN) ||
                  (view == VIEW_MENU && menu_node[selected_node()].kind == MENU_KIND_SETTING &&
                   menu_node[selected_node()].target == SETTING_LANGUAGE);
        if (note) {
            /* Two lines break at the last space that fits. */
            u32 length = 0U, cut = 0U;
            while (note[length]) {
                if (note[length] == ' ' && length <= MENU_STATUS_TEXT_LIMIT) cut = length;
                length++;
            }
            if (length > MENU_STATUS_TEXT_LIMIT) {
                if (!cut) cut = MENU_STATUS_TEXT_LIMIT;
                draw_text_limited(MENU_FOOTER_X + 20, MENU_STATUS_Y, note,
                                  MENU_LABEL_SCALE, palette->muted, cut);
                note += cut + (note[cut] == ' ' ? 1U : 0U);
                note_above = 1U;
            } else {
                note_above = 2U;
            }
            int y = note_above == 2U ? MENU_NOTE_CENTER_Y : MENU_NOTE2_Y;
            draw_text(MENU_FOOTER_X + 20, y + (low ? 2 : 0), note,
                      MENU_LABEL_SCALE, palette->muted);
        }
        return;
    }
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        prefix = menu_word[WORD_REPLACE];
        value = palette->primary;
    } else {
        prefix = menu_word[WORD_QUEUED];
        value = palette->muted;
    }
    name = pending_launch_name(&pending_launch);
    x = MENU_FOOTER_X + 20;
    prefix_length = (u32)string_length(prefix) + 4U;
    note_above = 2U;
    draw_text(x, MENU_NOTE_CENTER_Y, prefix, MENU_LABEL_SCALE, value);
    draw_text(x + (int)(prefix_length - 4U) * 6 * MENU_LABEL_SCALE,
              MENU_NOTE_CENTER_Y, " // ", MENU_LABEL_SCALE, value);
    draw_text_limited(
        x + (int)prefix_length * 6 * MENU_LABEL_SCALE,
        MENU_NOTE_CENTER_Y, name, MENU_LABEL_SCALE, value,
        MENU_STATUS_TEXT_LIMIT - prefix_length);
}

static void draw_help(const struct launcher_palette *palette) {
    int gap = 10;
    const char *action = selected_action();
    int paged = view_has_pages();
    int favorite_action = selected_can_be_favorite();
    const char *favorite_label = menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO];
    int random = random_scope() != RANDOM_NONE;
    const char *random_label = menu_word[WORD_RANDOM];
    int page_word = 1;
    int show_back = view != VIEW_MENU || menu_page;
    const char *back = menu_word[view == VIEW_SEARCH && search_length &&
                                 selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK];
    int width;
    int x;

    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        width = control_group_width(menu_word[WORD_REPLACE]) + gap +
                control_group_width(menu_word[WORD_KEEP]);
        x = MENU_FOOTER_X + (MENU_TOP_BAR_WIDTH - width) / 2 +
            MENU_HELP_X_OFFSET;
        x = draw_control_group(x, 'A', menu_word[WORD_REPLACE], palette) + gap;
        (void)draw_control_group(x, 'B', menu_word[WORD_KEEP], palette);
        return;
    }
    width = action ? control_group_width(action) : -gap;
    if (paged) width += page_control_width(1) + gap;
    if (favorite_action)
        width += control_group_width(favorite_label) + gap;
    if (random) width += control_group_width(random_label) + gap;
    if (show_back) width += control_group_width(back) + gap;
    /* The strip under the list holds no more. The page's word goes first,
     * then some of the room between groups, then L1 and R1 whole: paging is
     * found by trying, and a button that only says "?" reads as help. What
     * runs past the strip would stay on the screen, so the random game's word
     * is the last to go. */
    if (width > HELP_WIDTH_MAX && paged) {
        width -= page_control_width(1) - page_control_width(0);
        page_word = 0;
    }
    if (width > HELP_WIDTH_MAX) {
        width -= 4 * (paged + !!action + favorite_action + random +
                      show_back - 1);
        gap = 6;
    }
    if (width > HELP_WIDTH_MAX && paged) {
        width -= page_control_width(0) + gap;
        paged = 0;
    }
    if (width > HELP_WIDTH_MAX && random) {
        width -= control_group_width(random_label) - control_group_width("?");
        random_label = "?";
    }
    x = MENU_FOOTER_X + (MENU_TOP_BAR_WIDTH - width) / 2 +
        MENU_HELP_X_OFFSET;
    if (paged) {
        x = draw_page_control(x, page_word, palette) + gap;
    }
    if (action)
        x = draw_control_group(x, 'A', action, palette) + gap;
    if (favorite_action)
        x = draw_control_group(x, 'Y', favorite_label, palette) + gap;
    if (random)
        x = draw_control_group(x, 'X', random_label, palette) + gap;
    if (show_back) (void)draw_control_group(x, 'B', back, palette);
}

static void clear_note(void) {
    if (note_above == 2U) {
        restore_footer_background(MENU_NOTE_CENTER_TOP, MENU_STATUS_INK_H);
        note_above = 0U;
        return;
    }
    if (note_above) {
        restore_footer_background(MENU_FOOTER_Y, MENU_STATUS_H);
        note_above = 0U;
    }
    restore_footer_background(MENU_NOTE2_TOP, MENU_STATUS_INK_H);
}

static void redraw_pending_status_region(
    const struct launcher_palette *palette) {
    clear_note();
    draw_pending_status(palette);
}

static void redraw_help_region(const struct launcher_palette *palette) {
    restore_footer_background(MENU_HELP_TOP, MENU_STATUS_INK_H);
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
    framebuffer_drawn = 1U;
    BIRD_PROFILE_BARRIER();
}

static void framebuffer_noninteractive_barrier(void) {
    framebuffer_store_barrier();
    framebuffer_drawn = 1U;
    BIRD_PROFILE_NONINTERACTIVE_BARRIER();
}

static void redraw_content_region(const struct launcher_palette *palette) {
    draw_content_background(palette);
    draw_content(palette);
}

static __attribute__((noinline, minsize)) u32 append_number(char *out, u32 length, u32 value);
static void preserve_early_handoff_state(void);
#include "bird-search.h"
static __attribute__((noinline, minsize)) int store_setting_bytes(const char *temp, const char *path,
                               const char *text, u64 length);
static const char *selected_note(void);
static __attribute__((noinline, minsize)) void show_view(void);
#include "bird-choices.h"

static void redraw_battery_region(const struct launcher_palette *palette) {
    rectangle(MENU_MARKS_MIN_X - 2, MENU_TOP_BAR_Y + 6,
              MENU_FRAME_RIGHT - MENU_MARKS_MIN_X + 2,
              MENU_TOP_BAR_H - 12, palette->panel);
    draw_battery_status(palette->charging, palette->ink, palette->panel);
}

static void show_panel(void);
static void show_behind(void);

#ifdef BIRD_LOOK
/* Which tiles Home has. Many looks show them beside every page of the menu. */
static u32 look_home_drawn;
static __attribute__((noinline, minsize)) u32 look_home_tag(void) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, tag = 1U;
    u32 count = home_page_rows(row, &muted);
    for (u32 i = 0U; i < count; i++) tag = tag * 31U + row[i];
    return tag;
}
#endif

static void draw_screen(void) {
    struct launcher_palette palette;
    LOOK(look_home_drawn = look_home_tag();)
    LOOK(if ((look_drew = (u8)look_frame())) return;)
    load_launcher_palette(&palette);
    draw_static_base(&palette);
    draw_header(&palette);
    draw_content(&palette);
    draw_battery_status(palette.charging, palette.ink, palette.panel);
    draw_pending_status(&palette);
    draw_help(&palette);
    if (beside) show_panel();
    if (behind) show_behind();
    pending_render_invalid = 0U;
    framebuffer_barrier();
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
}

static void leave_pictures(void);

static void draw_interactive_screen(void) {
    struct launcher_palette palette;
    if (pictures_installed && !view_takes_pictures()) leave_pictures();
    LOOK(look_home_drawn = look_home_tag();)
    LOOK(if ((look_drew = (u8)look_frame())) return;)
    load_launcher_palette(&palette);
    /* The surrounding backdrop is already authoritative while the launcher
     * owns the framebuffer. Repaint only the fixed opaque chrome and dynamic
     * UI so verified inherited-frame builds can omit the duplicate early
     * wallpaper without losing it on the first view change. */
    draw_static_chrome(&palette);
    if (pending_launch.kind != PENDING_LAUNCH_NONE ||
        (pending_render_invalid & RENDER_INVALID_PENDING_STATUS))
        clear_note();
    restore_footer_background(MENU_HELP_TOP, MENU_STATUS_INK_H);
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

#include "bird-look-theme.h"

static void draw_startup_base(void) {
    struct launcher_palette palette;
#ifdef LOOK_THEMES
    if (!look_read_theme(LOOK_THEME_KEPT)) (void)look_read_theme(LOOK_THEME_BUILT);
#endif
#ifdef LOOK_VIEWS
    (void)look_read_view(LOOK_VIEW_KEPT);
#endif
    LOOK(if ((look_drew = (u8)look_startup())) return;)
    load_launcher_palette(&palette);
    footer_background_captured = 0;
    draw_static_base(&palette);
    pending_render_invalid = 0U;
    framebuffer_noninteractive_barrier();
    displayed_charging_state = -1;
    displayed_battery_percent = -1;
}

static void draw_startup_menu_overlay(int inherited) {
    struct launcher_palette palette;
    LOOK(if ((look_drew = (u8)look_frame())) return;)
    load_launcher_palette(&palette);
    /* Only an inherited picture can have artwork with no file to read. */
    if (inherited) capture_footer_background();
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

/* After content the single fbdev page can contain anything. Composing
 * complete strips in cache avoids both uncached reads and a transient
 * empty menu. Each pixel is published once, after input has reopened. */
#define RETURN_PAGE 4096UL
#define STRIP_BYTES (RG34XX_FB_STRIDE * RETURN_ROWS)
#define RETURN_BYTES ((STRIP_BYTES + RETURN_PAGE - 1U) & ~(RETURN_PAGE - 1U))
_Static_assert(RG34XX_FB_HEIGHT % RETURN_ROWS == 0 &&
               STRIP_BYTES % (4U * sizeof(xrgb_quad)) == 0, "whole strips");
static xrgb_quad return_strip[RETURN_BYTES / sizeof(xrgb_quad)]
    __attribute__((aligned(RETURN_PAGE)));

static void draw_pending_status(const struct launcher_palette *palette);

static void compose_return_strip(const struct launcher_palette *palette) {
    int end = return_y + RETURN_ROWS;
    draw_static_base(palette);
    if (return_y < MENU_TOP_BAR_Y + MENU_TOP_BAR_H && end > MENU_TOP_BAR_Y) {
        draw_breadcrumb(palette);
        draw_battery_status(palette->charging, palette->ink, palette->panel);
    }
    if (return_y < MENU_CONTENT_Y + MENU_CONTENT_H && end > MENU_CONTENT_Y) {
        int first = return_y > MENU_CONTENT_Y ? return_y - MENU_CONTENT_Y : 0;
        draw_sidebar_label(palette);
        draw_content_rows(palette, (u32)first / MENU_ROW_SPACING,
                          (u32)(end - MENU_CONTENT_Y + MENU_ROW_SPACING - 1) /
                              MENU_ROW_SPACING);
    }
    /* The note under the list. Pending actions cannot produce a return record. */
    if (return_y < MENU_NOTE2_TOP + MENU_STATUS_INK_H && end > MENU_FOOTER_Y)
        draw_pending_status(palette);
    if (return_y < MENU_HELP_TOP + MENU_STATUS_INK_H && end > MENU_HELP_TOP)
        draw_help(palette);
}

static void draw_recovery_update(void) {
    struct launcher_palette palette;
    volatile u8 *display = fb;
    volatile xrgb_quad *out = (volatile xrgb_quad *)display;
    LOOK(if ((look_drew = (u8)look_frame())) return;)
    load_launcher_palette(&palette);
    framebuffer_path = FRAMEBUFFER_PATH_RETURN;
    fb = (volatile u8 *)return_strip;
    for (return_y = 0; return_y < (int)RG34XX_FB_HEIGHT;
         return_y += RETURN_ROWS) {
        compose_return_strip(&palette);
        for (u32 i = 0; i < STRIP_BYTES / sizeof(*out); i += 4U) {
            xrgb_quad a = return_strip[i], b = return_strip[i + 1];
            xrgb_quad c = return_strip[i + 2], d = return_strip[i + 3];
            out[i] = a;
            out[i + 1] = b;
            out[i + 2] = c;
            out[i + 3] = d;
        }
        out += STRIP_BYTES / sizeof(*out);
        BIRD_PROFILE_DEEP_FAST_U64_STORES(STRIP_BYTES / 8U);
    }
    fb = display;
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    BIRD_PROFILE_RECTANGLE(0, 0, RG34XX_FB_WIDTH, RG34XX_FB_HEIGHT);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
}

static void discard_return_pages(void) {
    /* No other object shares these 4 KiB pages on the H700. */
    discard_pages(return_strip, sizeof(return_strip));
}

/* Once the menu is up only the two footer strips behind changing text are
 * ever restored. Keep those and let the artwork go. The early launcher's
 * copy sits in the initramfs, where an open file pins all 833 KiB in RAM
 * after switch_root has deleted it. */
__attribute__((noinline, minsize)) static void release_static_base(void) {
#ifdef BIRD_STATIC_BASE_PATH
    /* Retain every row a later language can draw, including wide glyphs. */
    static const u8 strips[][2] = {
        {0, MENU_NOTE2_TOP - MENU_FOOTER_Y + MENU_STATUS_INK_H},
        {MENU_HELP_TOP - MENU_FOOTER_Y, MENU_STATUS_INK_H}
    };
    if (!static_base_is_available()) return;
    for (u32 i = 0; i < sizeof(strips) / sizeof(strips[0]); i++) {
        for (u32 row = strips[i][0]; row < strips[i][0] + strips[i][1]; row++) {
            const u64 *source = (const u64 *)(static_base +
                THEME_RESTORE_FOOTER_OFFSET +
                (u64)(MENU_FOOTER_Y + row - THEME_RESTORE_FOOTER_Y0) *
                    THEME_RESTORE_FOOTER_STRIDE +
                (MENU_FOOTER_X - THEME_RESTORE_FOOTER_X0) * 4U);
            u64 *target = footer_background + row * (MENU_TOP_BAR_WIDTH / 2U);
            for (u32 pair = 0; pair < MENU_TOP_BAR_WIDTH / 2U; pair++)
                target[pair] = source[pair];
        }
    }
    footer_background_captured = 1;
    close_static_base();
#endif
}

static void draw_status_update(void) {
    struct launcher_palette palette;
    LOOK(if ((look_drew = (u8)look_frame())) return;)
    load_launcher_palette(&palette);
    if (pending_render_invalid & RENDER_INVALID_CONTENT)
        redraw_content_region(&palette);
    redraw_invalid_footer(&palette);
    pending_render_invalid = 0U;
    framebuffer_barrier();
}

static void draw_battery_update(void) {
    struct launcher_palette palette;
    displayed_marks = menu_marks; /* a look draws them itself */
    LOOK(if ((look_drew = (u8)look_frame())) return;)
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
    LOOK(if ((look_drew = (u8)look_frame())) return;)
    load_launcher_palette(&palette);
    redraw_content_region(&palette);
    redraw_invalid_footer(&palette);
    pending_render_invalid = 0U;
    framebuffer_barrier();
}

static void draw_selection_update(u32 old_selection, u32 old_first) {
    struct launcher_palette palette;
    u32 new_first = viewport_first(view, selection);
    LOOK(if ((look_drew = (u8)look_frame())) return;)
    load_launcher_palette(&palette);

    if ((pending_render_invalid & RENDER_INVALID_CONTENT) ||
        new_first != old_first) {
        redraw_content_region(&palette);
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
    LOOK(if (LOOK_DRAWS) return timeout_ms;) /* a look moves long names itself */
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
    int y = MENU_CONTENT_Y + 5 +
            (int)(selection - viewport_first(view, selection)) *
                MENU_ROW_SPACING;
    if (scroll_is_value) {
        rectangle(scroll_x, y - 1, (int)scroll_letters * 6 * MENU_VALUE_SCALE, 24, palette->selected);
        draw_value_text(scroll_x, y, text, row_value_tone(palette, 1, palette->ink), selected_text_scroll.length, scroll_letters, 1);
        return;
    }
    rectangle(scroll_x, y, (int)scroll_letters * 6 * scroll_scale_x,
              MENU_TEXT_WINDOW_H, palette->selected);
    text_scale_x = scroll_scale_x;
    draw_row_text(scroll_x, y, text, palette->ink, scroll_letters, 1);
    text_scale_x = MENU_ITEM_SCALE_X;
}

static int service_selected_text_scroll(void) {
    struct launcher_palette palette;
    const char *text;
    u64 now;
    if (!selected_text_scroll.deadline_ms) return 0;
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

static __attribute__((noinline, minsize)) int publish_handoff_action(int action) {
    if (write_handoff_action(action) == 0) return 0;
    clear_frame_resume();
    if (action == ACTION_LAUNCH || action == ACTION_OPEN_APP ||
        action == ACTION_COLLECTIONS)
        fixed_unlink(LAUNCH_REQUEST);
    /* The launch already moved its game to the top. */
    if (view == VIEW_RECENT) pending_render_invalid |= RENDER_INVALID_CONTENT;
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

#define RESUME_NOTE MENU_DIM_SETTING_DIRECTORY "/resume"
static u8 resume_waits; /* a charger start left the note for later */

static __attribute__((noinline, minsize)) int write_content_request(u8 launch_kind, const char *core,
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
    /* Something else is played now: the waiting game is old news. */
    if (resume_waits) fixed_unlink(RESUME_NOTE);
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

static __attribute__((noinline, minsize)) int launch_catalog_entry(u32 catalog_index) {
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
        if (action == ACTION_LAUNCH) {
            note_opened(catalog_index);
        }
        return action;
    }
    selected_status = "WAITING FOR ROM STORAGE";
    log_text(" result=not-ready\n");
    return ACTION_NONE;
}

static __attribute__((noinline, minsize)) int launch_media_entry(u32 category_index, u32 item_index) {
    const char *catalog_path;
    const char *path;
    u32 entry_index;
    long fd;
    int action;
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
        action = write_content_request(
            catalog_media_category_launch_kind(category_index),
            catalog_media_category_core(category_index),
            catalog_media_entry_name(entry_index), catalog_path,
            "STARTING MEDIA");
        if (action == ACTION_LAUNCH) {
            if (view == VIEW_COLLECTION) write_playlist(selection);
            note_opened(ITEM_MEDIA | entry_index);
        }
        return action;
    }
    selected_status = "WAITING FOR MEDIA STORAGE";
    log_text(" result=not-ready\n");
    return ACTION_NONE;
}

__attribute__((noinline, minsize)) static void log_pending_identity(const struct pending_launch_state *pending) {
    if (pending->kind == PENDING_LAUNCH_GAME) {
        log_text(" kind=game catalog_index=");
        log_number(pending->index);
    } else if (pending->kind == PENDING_LAUNCH_TOOL) {
        log_text(" kind=tool node=");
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

#ifdef BIRD_WELCOME_FIRST
static int welcome_landed(void);
static void welcome_leave_word(void);
#define WELCOME_DUE (welcome_due && welcome_landed())
#else
#define WELCOME_DUE welcome_due
#endif

static int pending_launch_dispatch_ready(void) {
    return storage_ready &&
           (WELCOME_DUE || (pending_launch.kind != PENDING_LAUNCH_NONE &&
                            pending_replacement == PENDING_REPLACEMENT_NONE));
}

/* Settings are rows of the menu (docs/MENU.md). Most are one word in a file of
 * their own: menu.tsv names the file and the choices, and nothing here knows
 * which setting it is. Three kinds need a line of their own: the number of
 * recent items, the record both battery settings share, and the home tiles. */

static __attribute__((noinline, minsize)) int store_setting_bytes(const char *temp, const char *path,
                               const char *text, u64 length) {
    /* Whole file, then rename, then its own folder, as favorites are saved. */
    char folder[256];
    u32 end = 0U;
    long fd = fixed_create(temp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC,
                           0644);
    long dir;
    int failed;
    if (fd < 0) return -1;
    failed = write_exact((int)fd, text, length) < 0 || sys_fsync((int)fd) < 0;
    if (sys_close((int)fd) < 0 || failed || fixed_rename(temp, path) < 0) {
        fixed_unlink(temp);
        return -1;
    }
    for (u32 i = 0U; path[i] && i < sizeof(folder); i++) {
        folder[i] = path[i];
        if (path[i] == '/') end = i;
    }
    folder[end] = 0;
    dir = fixed_open(folder, O_RDONLY | O_CLOEXEC);
    if (dir < 0) return 0;
    sys_fsync((int)dir);
    sys_close((int)dir);
    return 0;
}

static __attribute__((noinline, minsize)) int store_setting(const char *temp, const char *path,
                         const char *text) {
    return store_setting_bytes(temp, path, text, string_length(text));
}

static __attribute__((noinline, minsize)) int read_battery_settings(struct battery_settings *settings) {
    char record[6];
    long count;
    int fd = (int)fixed_open(LIVE_ROOT BATTERY_NATIVE_READY,
                             O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd == -ENOENT)
        fd = (int)fixed_open(LIVE_ROOT BATTERY_POLICY_READY,
                             O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return 0;
    sys_close(fd);
    count = read_small_file(menu_setting[SETTING_CHARGE_LIMIT].path, record,
                            sizeof(record));
    if (count == -ENOENT) {
        settings->limit = 80U;
        settings->passthrough = 0U;
        return 1;
    }
    return decode_battery_settings(settings, (const unsigned char *)record,
                                   count);
}

/* Four of A to J, one a button. Anything else is no code: a damaged file must
 * not keep a grown-up out. */
static __attribute__((noinline, minsize)) u32 read_lock_code(char *code) {
    u32 i = 0U;
    if (read_small_file(menu_setting[SETTING_LOCK_CODE].path, code, CODE_LENGTH + 2U) <
        (long)CODE_LENGTH) return 0U;
    while (i < CODE_LENGTH && code[i] >= 'A' && code[i] <= 'J') i++;
    return i == CODE_LENGTH;
}

/* A choice, or for the special ones the number itself. */
static __attribute__((noinline, minsize)) u32 read_setting(u32 index) {
    const struct menu_setting *setting = &menu_setting[index];
    struct battery_settings battery;
    char text[20];
    long count;
    if (index == SETTING_BUTTON_TYPE || index == SETTING_BUTTON_HINT_STYLE ||
        index == SETTING_BUTTON_HINT_COLOR) {
        struct bird_controls c = layout_axes(button_layout);
        return index == SETTING_BUTTON_TYPE ? c.type :
               index == SETTING_BUTTON_HINT_STYLE ? c.appearance : c.color;
    }
    if (index == SETTING_RECENT_GAMES) return read_recent_limit();
    if (index == SETTING_LOCK_CODE) return read_lock_code(text);
#ifdef LOOK_THEMES
    /* A file for each layout, so the path is not the row's. */
    if (index == SETTING_LOOK_THEME) return look_theme;
#endif
    if (index == SETTING_CHARGE_LIMIT || index == SETTING_PASSTHROUGH) {
        if (!read_battery_settings(&battery)) return SETTING_UNKNOWN;
        return index == SETTING_CHARGE_LIMIT ? battery.limit
                                             : battery.passthrough;
    }
    count = read_small_file(setting->path, text, sizeof(text));
    /* The configurator fills a file it can't shorten with spaces. */
    for (long end = count; end > 0 && (text[end - 1] == '\n' || text[end - 1] == ' '); end--)
        text[end - 1] = 0;
    for (u32 i = 0U; count > 0 && i < setting->count; i++)
        if (string_equal(text, setting->choice[i].value)) return i;
    /* What a card says from before the steps: Light, Medium and Strong. */
    if (index == SETTING_HAPTICS && count > 0) {
        if (string_equal(text, "light")) return 1U;
        if (string_equal(text, "medium")) return 4U;
        if (string_equal(text, "strong")) return 10U;
    }
#ifdef LOOK_HOME_DEFAULT
    if (index == SETTING_HOME_STYLE && (count <= 0 || !text[0]) && look_home_default())
        return LOOK_HOME_DEFAULT;
#endif
    /* Otherwise the first choice is the one without a file. */
    if (index == SETTING_PLUG_IN) return CHARGER_DARK_BY_DEFAULT;
    return index == SETTING_AUTO_SLEEP ? AUTO_SLEEP_DEFAULT : 0U;
}

static __attribute__((noinline, minsize)) u32 append_number(char *out, u32 length, u32 value) {
    for (u32 unit = 10000U; unit > 1U; unit /= 10U)
        if (value >= unit) out[length++] = (char)('0' + value / unit % 10U);
    out[length++] = (char)('0' + value % 10U);
    out[length] = 0;
    return length;
}

/* As append_text, but the line ends at `room` letters. */
static __attribute__((noinline, minsize)) u32 append_room(char *out, u32 length, const char *text,
                                                          u32 room) {
    while (*text && length < room) out[length++] = *text++;
    out[length] = 0;
    return length;
}

/* Which of 9, 18, 36 and off is meant. Another number may be in the file: any
 * screen that writes it can offer finer steps. */
static __attribute__((noinline, minsize)) u32 recent_choice(u32 limit) {
    return !limit ? 3U : limit <= RECENT_DEFAULT ? 0U
           : limit <= 2U * RECENT_DEFAULT ? 1U : 2U;
}

/* True if the row reads differently now. */
static __attribute__((noinline, minsize)) int set_setting_value(u32 node, u32 value) {
    u32 index = menu_node[node].target;
    char *text = setting_text[index];
    const u32 room = sizeof(setting_text[0]) - 1U;
    u32 length;
    if (setting_value[index] == value && (text[0] || value == SETTING_UNKNOWN))
        return 0;
    /* The selected value is rewritten in place; its address is unchanged. */
    if (view == VIEW_MENU && selection < menu_row_count && menu_row[selection] == node)
        reset_selected_text_scroll();
    setting_value[index] = (u8)value;
    text[0] = 0;
    if (value == SETTING_UNKNOWN) return 1;
    /* The two of a language are meant for one row. "  100%" has its place. */
    length = append_room(text, 0U, menu_node[node].label, room - 6U);
    length = append_text(text, length, "  "); /* the value starts here */
    if (index == SETTING_CHARGE_LIMIT)
        (void)append_text(text, append_number(text, length, value), "%");
    else if (index == SETTING_PASSTHROUGH)
        (void)append_room(text, length, menu_word[value ? WORD_ON : WORD_OFF], room);
    else if (index == SETTING_RECENT_GAMES && value)
        (void)append_number(text, length, value);
#ifdef LOOK_THEMES
    else if (index == SETTING_LOOK_THEME)
        (void)append_room(text, length, look_theme_name[value], room);
#endif
    else
        (void)append_room(text, length,
                          menu_setting[index].choice[
                              index == SETTING_RECENT_GAMES
                                  ? recent_choice(value) : value].label, room);
    return 1;
}

#include "bird-link-rows.h"

static void use_layout(void);

/* Read when their page opens, so a change made over SSH shows too. */
static __attribute__((noinline, minsize)) int read_page_settings(void) {
    if (menu_page == MENU_NODE_MANAGE_CONTROLS) use_layout();
    int changed = read_link_rows();
    setting_failed = 0;
    for (u32 row = 0U; row < menu_row_count; row++) {
        const struct menu_node *node = &menu_node[menu_row[row]];
        if (node->kind == MENU_KIND_SETTING)
            changed |= set_setting_value(menu_row[row],
                                         read_setting(node->target));
    }
    return changed;
}

static u32 step_value(u32 value, u32 count, int direction) {
    return direction > 0 ? (value + 1U) % count : (value + count - 1U) % count;
}

/* One independent tuple, or the exact old two-file choices; never migrate
 * by writing just because an existing card was opened. */
static __attribute__((noinline, minsize)) void use_layout(void) {
    char record[LAYOUT_RECORD_BYTES];
    long n = read_small_file(LAYOUT_CONTROLS_SETTING, record, sizeof(record));
    unsigned layout = layout_controls(record, n);
    button_layout = layout ? layout : layout_row(read_setting(SETTING_BUTTON_LAYOUT),
                                                  read_setting(SETTING_BUTTON_STYLE));
}

static __attribute__((noinline, minsize)) void use_light_step(u32 choice) {
    const char *word = choice < menu_setting[SETTING_BRIGHTNESS_STEP].count
                           ? menu_setting[SETTING_BRIGHTNESS_STEP].choice[choice].value : "";
    light_step = (u8)bird_step_of(word, (long)string_length(word));
}

static __attribute__((noinline, minsize)) u32 next_setting_value(u32 index, u32 value, int direction) {
    if (index == SETTING_BUTTON_TYPE) {
        /* The former GameCube map is a current value, not a new choice. */
        if (value == TYPE_LEGACY_CUBE) return direction > 0 ? TYPE_NORMAL : TYPE_SWAP_BOTH;
        return step_value(value, TYPE_LEGACY_CUBE, direction);
    }
    if (index == SETTING_BUTTON_STYLE) {
        /* Only the styles this controller comes in. */
        u32 pad = read_setting(SETTING_BUTTON_LAYOUT);
        do value = step_value(value, menu_setting[index].count, direction);
        while (!layout_offers(pad, value));
        return value;
    }
    if (index == SETTING_CHARGE_LIMIT)
        return 50U + 5U * step_value((value - 50U) / 5U, 11U, direction);
    if (index == SETTING_PASSTHROUGH) return !value;
    if (index == SETTING_RECENT_GAMES) {
        static const u8 limit[4] = {RECENT_DEFAULT, 2U * RECENT_DEFAULT,
                                    RECENT_MAX, 0U};
        u32 choice = recent_choice(value);
        return direction > 0 && value < limit[choice]
                   ? limit[choice] : limit[step_value(choice, 4U, direction)];
    }
    return step_value(value, menu_setting[index].count, direction);
}

static __attribute__((noinline, minsize)) int write_setting(u32 index, u32 value) {
    const struct menu_setting *setting = &menu_setting[index];
    char text[8];
    if (index == SETTING_BUTTON_TYPE || index == SETTING_BUTTON_HINT_STYLE ||
        index == SETTING_BUTTON_HINT_COLOR) {
        struct bird_controls c = layout_axes(button_layout);
        if (index == SETTING_BUTTON_TYPE) c.type = value;
        else if (index == SETTING_BUTTON_HINT_STYLE) c.appearance = value;
        else c.color = value;
        char record[LAYOUT_RECORD_BYTES];
        layout_record(record, c);
        int failed = store_setting(LAYOUT_CONTROLS_TEMP, LAYOUT_CONTROLS_SETTING, record);
        if (!failed) button_layout = layout_compose(c);
        return failed;
    }
    if (index == SETTING_CHARGE_LIMIT || index == SETTING_PASSTHROUGH) {
        text[0] = 'B';
        text[1] = '1';
        text[2] = (char)setting_value[SETTING_CHARGE_LIMIT];
        text[3] = (char)setting_value[SETTING_PASSTHROUGH];
        return store_setting_bytes(setting->temp, setting->path, text, 4U);
    }
    if (index == SETTING_RECENT_GAMES) value = recent_choice(value);
#ifdef LOOK_THEMES
    /* A digit and a newline, as themes.py takes it. The first is written too:
     * the start may have been built with another. */
    if (index == SETTING_LOOK_THEME) {
        char digit[3] = {(char)('0' + value), '\n', 0};
        return store_setting(LOOK_THEME_CARD ".tmp", LOOK_THEME_CARD, digit);
    }
#endif
#ifdef LOOK_HOME_DEFAULT
    /* No file means this look's own Home, so Everything is written down. */
    if (index == SETTING_HOME_STYLE && !value)
        return store_setting(setting->temp, setting->path, "everything");
#endif
    if (!setting->choice[value].value[0])
        return fixed_unlink(setting->path) < 0 && read_setting(index) != value;
    return store_setting(setting->temp, setting->path,
                         setting->choice[value].value);
}

/* The new value shows first and the card is written after, as with favorites. */
static __attribute__((noinline, minsize)) void draw_setting(void) {
    pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    draw_selection_update(selection, viewport_first(view, selection));
}

static __attribute__((noinline, minsize)) void show_setting(u32 node, u32 value) {
    (void)set_setting_value(node, value);
    draw_setting();
}

/* English is in the menu; another language is a file the card may hold. */
static __attribute__((noinline, minsize)) int use_language(u32 choice) {
    static const char folder[] = LIVE_STORAGE_ROOT "/bird-data/Bird/languages/";
    const char *name = menu_setting[SETTING_LANGUAGE].choice[choice].value;
    char path[sizeof(folder) + 24U];
    (void)append_text(path, append_text(path, append_text(path, 0U, folder), name), ".birdlang");
    if (!read_menu_language(name[0] ? path : 0)) {
        log_text("menu_language result=unreadable\n");
        return 0;
    }
    language = choice;
    /* Rows that show a value are put together again from the new words. */
    for (u32 i = 0U; i < SETTING_COUNT; i++) setting_text[i][0] = 0;
    for (u32 i = 0U; i < MENU_INFO_COUNT; i++) info_text[i][0] = 0;
    reset_selected_text_scroll();
    pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
    return 1;
}

static void show_view(void);

/* The whole screen reads differently, so all of it is drawn, before the card
 * is written as with every setting. */
/* A language whose file the card doesn't have is passed over. English needs
 * none, so this ends. */
static __attribute__((noinline, minsize)) void change_language(
    u32 node, u32 previous, u32 value, int direction) {
    int failed;
    while (!use_language(value)) value = next_setting_value(SETTING_LANGUAGE, value, direction);
    (void)set_setting_value(node, value);
    show_view();
    failed = write_setting(SETTING_LANGUAGE, value);
    log_text(failed ? "setting menu_language result=failed\n"
                    : "setting menu_language result=ready\n");
    if (!failed) return;
    (void)use_language(previous);
    setting_failed = 1;
    pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
    (void)set_setting_value(node, previous);
    show_view();
}

static void set_read_ahead(int on); /* bird-ahead.h */
static void change_level(u32 node, int direction); /* bird-quick.h */

static __attribute__((noinline, minsize)) void change_setting(int direction) {
    u32 node = selected_node();
    u32 index = menu_node[node].target;
    u32 previous, value;
    int failed;
    if (menu_node[node].kind != MENU_KIND_SETTING) { /* they don't wait for the card */
        if (served_row(node)) (void)page_tell(direction < 0 ? '<' : '>');
        else change_level(node, direction);
        return;
    }
    if (!storage_ready) {
        selected_status = "SETTINGS WAIT FOR THE CARD";
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
        draw_status_update();
        return;
    }
    setting_failed = 0;
    if (index == SETTING_LOCK_CODE) {
        if (!read_setting(index)) {
            start_code(CODE_NEW);
            return;
        }
        setting_failed = fixed_unlink(menu_setting[index].path) < 0;
        show_setting(node, read_setting(index));
        return;
    }
    if (index == SETTING_CHARGE_LIMIT || index == SETTING_PASSTHROUGH)
        (void)read_page_settings();
    previous = read_setting(index);
    if (previous == SETTING_UNKNOWN) {
        show_setting(node, previous);
        return;
    }
    value = next_setting_value(index, previous, direction);
    if (index == SETTING_LANGUAGE) {
        change_language(node, previous, value, direction);
        return;
    }
    show_setting(node, value);
    failed = write_setting(index, value);
    log_text("setting ");
    log_text(menu_node[node].key);
    log_text("=");
    log_number(value);
    log_text(failed ? " result=failed\n" : " result=ready\n");
    if (failed) {
        setting_failed = 1;
        show_setting(node, previous);
#ifdef LOOK_THEMES
    } else if (index == SETTING_LOOK_THEME) {
        look_theme = value;
        look_keep_theme();
        home_changed = 1U; /* themes.py builds it into the next start */
        show_view();
#endif
    } else if (index == SETTING_HOME_STYLE) {
        home_changed = 1U;
        read_home_tiles();
    } else if (index == SETTING_BAR_BATTERY || index == SETTING_BAR_WIFI ||
               index == SETTING_BAR_BLUETOOTH || index == SETTING_BAR_CLOCK) {
        read_menu_marks();
        draw_battery_update();
    } else if (index == SETTING_PICTURES) {
        set_pictures(value);
        clip_stop();
    } else if (index == SETTING_BRIGHTNESS_STEP) {
        use_light_step(value);
    } else if (index == SETTING_MENU_SOUND) {
        chime_mode = (u8)((chime_mode & ~CHIME_SOUND) | value);
        chime_known = 1;
        restart_chime();
    } else if (index == SETTING_HAPTICS) {
        haptic_set(value);
        /* The new strength is felt as it is chosen, by A too. */
        if (haptic_fd >= 0) haptic_tick();
        chime_mode = (u8)((chime_mode & CHIME_SOUND) | value * CHIME_HAPTICS);
        chime_known = 1;
    } else if (index == SETTING_BUTTON_TYPE || index == SETTING_BUTTON_HINT_STYLE ||
               index == SETTING_BUTTON_HINT_COLOR) {
        show_view();  /* the saved tuple is already the effective layout */
    } else if (index == SETTING_BUTTON_LAYOUT ||
               index == SETTING_BUTTON_STYLE) {
        /* A controller picked anew comes in its usual style. */
        if (index == SETTING_BUTTON_LAYOUT)
            setting_failed = write_setting(SETTING_BUTTON_STYLE,
                                           layout_usual_style(value));
        use_layout();
        (void)read_page_settings();
        show_view();
    } else if (index == SETTING_READ_AHEAD) {
        set_read_ahead(value == 1U);
    } else if (index == SETTING_RECENT_GAMES) {
        /* A hidden list holds nothing. Read it behind the menu when it shows. */
        recent_limit = value;
        if (!value) recent_count = 0U;
        else if (!previous) recent_loaded = 0;
    }
}

/* What bird-second-card.py and the library index write about the card in the
 * second slot: a word, and for the last two a number. Without the file no
 * card has been in since the start. */
#define SECOND_CARD_STATE "second-card.txt"
static const struct { char name[8]; u8 value, note; } card_states[] = {
    { "none", WORD_CARD_NONE, WORD_CARD_NONE_NOTE },
    { "reading", WORD_CARD_READING, WORD_CARD_READING_NOTE },
    { "same", WORD_CARD_SAME, WORD_CARD_SAME_NOTE },
    { "empty", WORD_CARD_EMPTY, WORD_CARD_EMPTY_NOTE },
    { "format", WORD_CARD_FORMAT, WORD_CARD_FORMAT_NOTE },
    { "damaged", WORD_CARD_DAMAGED, WORD_CARD_DAMAGED_NOTE },
    { "full", WORD_CARD_FULL, WORD_CARD_FULL_NOTE },
    { "files", WORD_CARD_FILES, WORD_CARD_FILES_NOTE },
    { "some", WORD_CARD_FILES, WORD_CARD_SOME_NOTE },
};

static u32 catalog_load_result;

/* The line under the list, about the selected row. */
/* Rows that say something beside their name: the player in use, and the layout
 * this menu draws. Read after the page is on screen. */
static char players_text[MENU_TEXT_MAX + 80U], layout_text[MENU_TEXT_MAX + MENU_TEXT_MAX + 4U];
static u8 reset_armed; /* Reset theme asks first: its next press does it */

static __attribute__((noinline, minsize)) const char *selected_note(void) {
    const struct menu_node *node = &menu_node[selected_node()];
    if (code_state) return code_note;
    if (view == VIEW_SEARCH) return search_note();
    if (view == VIEW_CHOICES) return choices_note();
    if (view == VIEW_SYSTEMS && !menu_lock && storage_ready && !together)
        return menu_word[WORD_OPTIONS_HINT];
    if (view != VIEW_MENU) return 0;
    if (code_wrong) return menu_word[WORD_WRONG_CODE];
    if (selected_node() == MENU_NODE_MANAGE_APPEARANCE_RESET)
        return menu_word[reset_armed ? WORD_RESET_ASK : WORD_RESET_NOTE];
    reset_armed = 0U; /* moved on: the question is withdrawn */
    if (selected_node() == MENU_NODE_QUIT_RESTART)
        return menu_word[WORD_RESTART_NOTE];
    if (node->kind == MENU_KIND_SERVED) {
        const char *note = served[selected_node() - SERVED_FIRST].note;
        return note && *note ? note : page_note;
    }
    /* Said where the themes and the apps are, while some are left out. */
    if (app_rows_left && (menu_page == MENU_NODE_MANAGE_APPEARANCE_THEMES ||
                          selected_node() == MENU_NODE_MANAGE_APPEARANCE_THEMES))
        return menu_word[WORD_APPS_LEFT];
    /* A card that was read and holds no game: Play says where games go. */
    if (!catalog.system_count && catalog_load_result - 1U < 2U && /* same, adopted */
        (node == &menu_node[MENU_NODE_PLAY] || node->parent == MENU_NODE_PLAY))
        return menu_word[WORD_GAMES_NONE_NOTE];
    if (node->kind == MENU_KIND_INFO && node->target == MENU_INFO_VERSION)
        return MENU_VERSION_NOTE;
#ifdef BIRD_DEVICE_NO_STICKS
    if (storage_ready && node->kind == MENU_KIND_INFO && node->target == MENU_INFO_KEYS_DPAD)
        return menu_keys[MENU_INFO_KEYS_DPAD - MENU_INFO_KEYS];
#endif
    if (node->kind == MENU_KIND_INFO && node->target >= MENU_INFO_KEYS)
        return menu_word[WORD_SHORTCUT_NOTE];
    if (node->kind == MENU_KIND_INFO)
        return menu_word[node->target == MENU_INFO_RESERVE ? WORD_RESERVE_NOTE :
                         node->target == MENU_INFO_TIME_LEFT ?
                             (charging_state == 1 ? WORD_LEFT_CHARGING :
                              left_known ? WORD_LEFT_NOTE : WORD_LEFT_LEARNING) :
                             card_states[card_state].note];
    if (node->kind != MENU_KIND_SETTING || !storage_ready) return 0;
    if (setting_failed) return menu_word[WORD_NOT_SAVED];
    if (!setting_text[node->target][0]) return menu_word[WORD_NO_BATTERY];
    return menu_setting[node->target].choice[
        node->target == SETTING_RECENT_GAMES
            ? recent_choice(setting_value[node->target])
            : menu_setting[node->target].count > 1U ? setting_value[node->target]
                                                    : 0U].note;
}

static const char *menu_node_label(u32 index) {
    const struct menu_node *node = &menu_node[index];
    if (node->kind == MENU_KIND_SETTING && setting_text[node->target][0])
        return setting_text[node->target];
    if (node->kind == MENU_KIND_INFO && info_text[node->target][0])
        return info_text[node->target];
    if (index == MENU_NODE_MANAGE_PLAYERS && players_text[0]) return players_text;
    if (index == MENU_NODE_MANAGE_APPEARANCE_THEMES && layout_text[0]) return layout_text;
    return node->label;
}

/* Free pages the kernel keeps back: every zone's low and high marks, which
 * is what MemAvailable leaves out. It follows the RAM size, so it is read from
 * the handheld rather than written here. 0 if it can't be read. */
static __attribute__((noinline, minsize)) u32 read_reserve_mib(void) {
    char text[8192];
    u32 length = 0U, pages = 0U;
    long count;
    int fd = (int)fixed_open(LIVE_ROOT "/proc/zoneinfo", O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 0U;
    while (length < sizeof(text) - 1U &&
           (count = sys_read(fd, text + length,
                             sizeof(text) - 1U - length)) > 0)
        length += (u32)count;
    sys_close(fd);
    text[length] = 0;
    for (const char *line = text; *line; line++) {
        const char *at = line;
        u32 value = 0U;
        if (line != text && line[-1] != '\n') continue;
        while (*at == ' ') at++;
        if (string_starts_with(at, "low ")) at += 4;
        else if (string_starts_with(at, "high ")) at += 5;
        else continue;
        while (*at == ' ') at++;
        while (*at >= '0' && *at <= '9')
            value = value * 10U + (u32)(*at++ - '0');
        pages += value;
    }
    return (pages + 128U) / 256U; /* 4 KiB pages */
}

/* "TIME LEFT  3 H", as the menu in a game says it: whole hours from one hour
 * on, minutes below. bird-powerstate writes the file, only while it has a
 * number it can stand by. Read when the page opens. */
static __attribute__((noinline, minsize)) void read_time_left(char *out, u32 length) {
    char line[8];
    u32 minutes = 0U;
    long count = read_small_file("/run/bird/battery-left", line, sizeof(line));
    long i = 0;
    for (; i < count && line[i] >= '0' && line[i] <= '9'; i++)
        minutes = minutes * 10U + (u32)(line[i] - '0');
    left_known = i > 0 && minutes > 0U && minutes < 6000U;
    if (!left_known)
        (void)append_text(out, length, "--");
    else if (minutes >= 60U)
        (void)append_text(out, append_number(out, length, (minutes + 30U) / 60U), " H");
    else
        (void)append_text(out, append_number(out, length, minutes), " MIN");
}

/* "CARD 2  128 FILES". Read each time, because a card comes and goes. */
static __attribute__((noinline, minsize)) void read_second_card(char *out, u32 length) {
    char line[24];
    const char *number = 0;
    u32 found = 0U;
    long count = read_small_file("/run/bird/" SECOND_CARD_STATE, line, sizeof(line));
    for (long i = 0; i < count; i++) {
        if (line[i] == ' ' && !number) number = line + i + 1;
        if (line[i] == ' ' || line[i] == '\n') line[i] = 0;
    }
    for (u32 i = 1U; count > 0 && i < sizeof(card_states) / sizeof(card_states[0]); i++)
        if (string_equal(line, card_states[i].name)) found = i;
    card_state = found;
    if (found && number && string_length(number) <= 5U)
        length = append_text(out, append_text(out, length, number), " ");
    (void)append_room(out, length, menu_word[card_states[found].value], sizeof(info_text[0]) - 1U);
}

/* "PROFILES  NAME": the names file has a line "id\tname\tkind" for each player. */
static __attribute__((noinline, minsize)) void read_player_name(void) {
    char text[1024], line[sizeof(players_text)];
    const char *id = person_id[0] ? person_id : "1", *name = "PLAYER 1";
    long count = 0, fd = fixed_open(PERSON_FOLDERS "names", O_RDONLY | O_CLOEXEC);
    u32 length;
    if (fd >= 0) {
        count = sys_read((int)fd, text, sizeof(text) - 1U);
        sys_close((int)fd);
    }
    text[count > 0 ? count : 0] = 0;
    for (char *at = text; *at;) {
        u32 n = 0U;
        while (id[n] && at[n] == id[n]) n++;
        int found = !id[n] && at[n] == '\t';
        char *end = at;
        while (*end && *end != '\n') end++;
        char *next = *end ? end + 1 : end;
        if (found) {
            char *stop = at + n + 1U;
            while (stop < end && *stop != '\t') stop++;
            *stop = 0;
            if (stop > at + n + 1U) name = at + n + 1U;
            break;
        }
        at = next;
    }
    length = append_text(line, append_text(line, 0U, menu_node[MENU_NODE_MANAGE_PLAYERS].label), "  ");
    for (u32 i = 0U; name[i] && i < 64U; i++) line[length++] = name[i];
    line[length] = 0;
    (void)append_text(players_text, 0U, line);
}

#ifdef BIRD_DEVICE_NO_STICKS
#define BIRD_DPAD_SMALL
#include "bird-dpad-mode.h"
#undef BIRD_DPAD_SMALL

static const char *pad_label(int mode) {
    return mode == PAD_PER_GAME ? "PER GAME" :
        menu_word[mode == PAD_STICK ? WORD_ON : mode == PAD_BUTTONS ? WORD_OFF : WORD_NOT_SAVED];
}
#endif

/* What the page's rows about the handheld say, after the page is on screen.
 * The memory row is read once a launcher. */
static __attribute__((noinline, minsize)) void refresh_page_info(void) {
    if (!storage_ready || view != VIEW_MENU) return;
    for (u32 row = 0U; row < menu_row_count; row++) {
        const struct menu_node *node = &menu_node[menu_row[row]];
        char text[sizeof(info_text[0]) + 8U];
        u32 length;
        if (menu_row[row] == MENU_NODE_MANAGE_PLAYERS ||
            menu_row[row] == MENU_NODE_MANAGE_APPEARANCE_THEMES) {
            char was[sizeof(players_text)];
            const char *now;
            (void)append_text(was, 0U, menu_node_label(menu_row[row]));
            if (menu_row[row] == MENU_NODE_MANAGE_PLAYERS) read_player_name();
            else (void)append_text(layout_text,
                                   append_text(layout_text, append_text(layout_text, 0U, node->label), "  "),
                                   menu_word[WORD_DEFAULT]);
            now = menu_node_label(menu_row[row]);
            if (string_equal(was, now)) continue;
            reset_selected_text_scroll();
            pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
            if (row == selection) draw_selection_update(selection, viewport_first(view, selection));
            else draw_content_and_status_update();
            continue;
        }
        if (node->kind != MENU_KIND_INFO) continue;
        length = append_text(text, append_text(text, 0U, node->label), "  ");
        if (node->target == MENU_INFO_RESERVE) {
            u32 mib = info_text[MENU_INFO_RESERVE][0] ? 0U : read_reserve_mib();
            if (!mib || mib > 999U) continue;
            (void)append_text(text, append_number(text, length, mib), " MB");
        } else if (node->target == MENU_INFO_VERSION) {
            (void)append_text(text, length, MENU_VERSION);
        } else if (node->target == MENU_INFO_TIME_LEFT) {
            read_time_left(text, length);
#ifdef BIRD_DEVICE_NO_STICKS
        } else if (node->target == MENU_INFO_KEYS_DPAD) {
            /* Storage made A available while this row was selected. */
            if (row == selection && !info_text[node->target][0])
                pending_render_invalid |= RENDER_INVALID_HELP;
            (void)append_room(text, length, pad_label(pad_choice()), sizeof(info_text[0]) - 1U);
#endif
        } else if (node->target >= MENU_INFO_KEYS) {
            (void)append_text(text, length, menu_keys[node->target - MENU_INFO_KEYS]);
        } else {
            read_second_card(text, length);
            /* Watched from the first look on: the early menu's own path to
             * this folder is gone, so by its descriptor. Nothing else in the
             * menu depends on the current folder. */
            if (!card_watched && catalog_watch_fd >= 0 &&
                syscall6(50, runtime_dir_fd, 0, 0, 0, 0, 0) >= 0) /* fchdir */
                card_watched = sys_inotify_add_watch(catalog_watch_fd, ".", IN_MOVED_TO) >= 0;
        }
        text[sizeof(info_text[0]) - 1U] = 0;
        if (string_equal(info_text[node->target], text)) continue;
        (void)append_text(info_text[node->target], 0U, text);
        reset_selected_text_scroll();
        pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
        if (row == selection) draw_selection_update(selection, viewport_first(view, selection));
        else draw_content_and_status_update();
    }
}

__attribute__((noinline, minsize)) static void read_installed_apps(void) {
    if (pictures_installed) return;
    read_app_rows();
    pictures_installed = find_menu_node("app:scraper", 11U) != 0U;
    if (pictures_installed) {
        set_pictures(read_setting(SETTING_PICTURES));
    }
}

static void read_chime_mode(void);

__attribute__((noinline, minsize)) static void read_card_menu(void) {
    if (!storage_ready) return;
    int frames = home_has_frames();
#ifdef LOOK_THEMES
    u32 theme = look_theme;
    if (look_read_theme(LOOK_THEME_CARD) && theme != look_theme) {
        look_keep_theme();
        show_view();
    }
#endif
#ifdef LOOK_VIEWS
    u32 kept = look_view;
    if (!look_view_unsaved && look_read_view(LOOK_VIEW_CARD) && kept != look_view) show_view();
#endif
    read_installed_apps();
    read_menu_from_card();
    /* A menu that resumed has read the card's rows already, so frames made
     * before the card was there are filled here. */
    if (frames && home_has_frames()) read_home_tiles();
    /* A frame has the same number as what fills it, so nothing sees a change. */
    if (frames && !home_has_frames()) {
        /* Home may hold fewer tiles than it had frames. */
        if (view == VIEW_MENU && !menu_page)
            (void)go_to_menu_page(MENU_NODE_HOME, selection ? menu_row[selection] : 0U);
        show_view();
    }
    read_chime_mode();
    read_menu_marks();
    if (menu_marks != displayed_marks) draw_battery_update();
    if (language != LANGUAGE_UNKNOWN) return;
    language = read_setting(SETTING_LANGUAGE);
    if (!language) return;
    if (!use_language(language)) {
        language = 0U;
        return;
    }
    if (view == VIEW_MENU && !home_change_waits())
        (void)go_to_menu_page(menu_page, menu_row[selection]);
    show_view();
}

static __attribute__((noinline)) void dismiss_pending_replacement(void) {
    if (pending_replacement == PENDING_REPLACEMENT_NONE) return;
    pending_replacement = PENDING_REPLACEMENT_NONE;
    pending_render_invalid |= RENDER_INVALID_PENDING_STATUS |
                              RENDER_INVALID_HELP;
}

static void return_from_recent(void);

#include "bird-pictures.h"
#include "bird-menu-extras.h"
#include "bird-ahead.h"
#ifdef BIRD_GOODBYE
static const char *goodbye_word; /* bird-goodbye.h */
#endif
#ifdef BIRD_LOOK
#include "bird-look-run.h"
#include LOOK_CODE
#endif

#if LOOK_HOME_CAP
/* A press that went round the end of Home's page goes to the next one: left
 * and right when the highlight went the other way, up and down when it left
 * the last or first tile. Which way, or 0. */
static __attribute__((noinline, minsize)) int home_page_step(u32 code, u32 was) {
    u32 to = selection, last = menu_row_count - 1U;
    if (view != VIEW_MENU || menu_page || home_total <= LOOK_HOME_CAP) return 0;
    if (code == BTN_DPAD_RIGHT && to < was) return 1;
    if (code == BTN_DPAD_LEFT && to > was) return -1;
    if (code == BTN_DPAD_DOWN && was == last && !to) return 1;
    if (code == BTN_DPAD_UP && !was && to == last) return -1;
    return 0;
}

static __attribute__((noinline, minsize)) void turn_home_page(u32 code, int step) {
    u32 to = selection, skip = home_skip;
    if (step > 0) skip = skip + LOOK_HOME_CAP < home_total ? skip + LOOK_HOME_CAP : 0U;
    else skip = skip ? skip - LOOK_HOME_CAP
                     : (home_total - 1U) / LOOK_HOME_CAP * LOOK_HOME_CAP;
    if (code == BTN_DPAD_DOWN) to = 0U;
    else if (code == BTN_DPAD_UP) to = LOOK_HOME_CAP - 1U;
    menu_row_count = menu_page_rows(0U, menu_row, &menu_row_muted);
    if (skip + to >= menu_row_count) to = menu_row_count - 1U - skip;
    home_window(skip + to);
    reset_selected_text_scroll();
}
#endif

/* The choices of menu sounds and buttons, read once, when the card is there. */
static __attribute__((noinline, minsize)) void read_chime_mode(void) {
    static u8 done;
    u32 value;
    if (done) return;
    done = 1;
    use_layout();
    use_light_step(read_setting(SETTING_BRIGHTNESS_STEP));
    if (button_layout) show_view(); /* the hints are drawn its way */
    value = read_setting(SETTING_MENU_SOUND);
    chime_mode = value == SETTING_UNKNOWN ? 0U : (u8)value;
    value = read_setting(SETTING_HAPTICS);
    if (value && value != SETTING_UNKNOWN) {
        haptic_set(value);
        chime_mode |= (u8)(value * CHIME_HAPTICS);
    }
    chime_known = 1;
    chime(CHIME_HERE);
}

static __attribute__((noinline, minsize)) void show_view(void) {
    BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
    draw_interactive_screen();
    refresh_page_info();
}

/* A list that turned out empty has nothing to show, so step out of it. */
static __attribute__((noinline, minsize)) int leave_empty_list(void) {
    u32 node = view_node();
    if (view == VIEW_COLLECTION) {
        if (open_count) return 0;
        read_collections();
        view = VIEW_COLLECTIONS;
        selection = 0U;
        if (collection_count) {
            dismiss_pending_replacement();
            return 1;
        }
    }
    if (view != VIEW_SYSTEMS && view != VIEW_FAVORITES && view != VIEW_RECENT &&
        view != VIEW_MEDIA_CATEGORIES && view != VIEW_COLLECTIONS)
        return 0;
    if (together ? together_count : list_count(menu_node[node].target) || !list_known(menu_node[node].target))
        return 0;
    if (view == VIEW_RECENT) return_from_recent();
    else (void)go_to_menu_page(menu_parent(node), node);
    dismiss_pending_replacement();
    return 1;
}

/* The card, its lists or its choices are known now. Draw only what that
 * changed: usually nothing, or the tone of a row. */
static __attribute__((noinline, minsize)) void refresh_menu(void) {
    struct launcher_palette palette;
    u8 before[MENU_ROWS_MAX];
    u32 page = menu_page, count = menu_row_count, muted = menu_row_muted;
    u32 selected = selection;
    int same;
    if (view != VIEW_MENU) {
        if (!leave_empty_list()) return;
        show_view();
        preserve_early_handoff_state();
        return;
    }
    if (home_change_waits()) return;
    for (u32 row = 0U; row < count; row++) before[row] = menu_row[row];
    /* A made Home puts a game where Play was: the first tile stays chosen. */
    same = !go_to_menu_page(page, home_made && !page && !selection ? 0U : menu_row[selection]);
    if (menu_page != page) {
        show_view();
        return;
    }
    same = same && count == menu_row_count && selected == selection;
    for (u32 row = 0U; same && row < count; row++)
        same = before[row] == menu_row[row];
    if (!same) {
        reset_selected_text_scroll();
        pending_render_invalid |= RENDER_INVALID_PENDING_STATUS |
                                  RENDER_INVALID_HELP;
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
        /* A look's update draws the row that was left and the new one. Here a tile came or went. */
        LOOK(if (look_screen()) { show_view(); refresh_page_info(); return; })
        draw_content_and_status_update();
    LOOK(} else if (look_home_drawn != look_home_tag() && look_screen()) {
        show_view();
        return;)
    } else if ((muted ^= menu_row_muted)) {
        /* A look draws the whole screen, never the plain menu's rows over it. */
        LOOK(if (look_screen()) { show_view(); return; })
        load_launcher_palette(&palette);
        for (u32 row = 0U; row < count; row++) {
            if (!(muted >> row & 1U)) continue;
            rectangle(MENU_ROW_LEFT, MENU_CONTENT_Y + (int)row * MENU_ROW_SPACING,
                      MENU_ROW_WIDTH, MENU_ROW_H, palette.menu_panel);
            draw_list_row(row, row, &palette);
            if (row == selection) pending_render_invalid |= RENDER_INVALID_HELP;
        }
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
        draw_status_update();
    }
    refresh_page_info();
}

/* Which app action 23 means: its address, one line. */
static __attribute__((noinline, minsize)) int write_app_request(const char *address) {
    char line[42];
    u32 length = append_text(line, 0U, address);
    int fd = (int)fixed_create(LAUNCH_REQUEST, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    int failed;
    if (fd < 0) return -1;
    line[length++] = '\n';
    failed = write_exact(fd, line, length) < 0;
    if (sys_close(fd) < 0 || failed) {
        fixed_unlink(LAUNCH_REQUEST);
        return -1;
    }
    return 0;
}

static __attribute__((noinline, minsize)) int launch_tool(u32 node) {
    if (menu_node[node].target == ACTION_OPEN_APP &&
        write_app_request(menu_node[node].app + 4) < 0) { /* without app: */
        selected_status = "APP REQUEST FAILED";
        return ACTION_NONE;
    }
    if (save_ui_resume() != 0) {
        selected_status = "RETURN STATE SAVE FAILED";
        return ACTION_NONE;
    }
    if (menu_node[node].recent) note_opened(ITEM_NODE | node);
    selected_status = "OPENING";
    return node == MENU_NODE_MANAGE_SYSTEM_ABOUT ? ACTION_ABOUT : menu_node[node].target;
}

/* The languages and the welcome may change the choice, so the menu that comes
 * back reads it again. */
static __attribute__((noinline, minsize)) int open_screen(const char *name) {
    u32 shown = language;
    if (write_app_request(name) < 0) {
        selected_status = "APP REQUEST FAILED";
        return ACTION_NONE;
    }
    language = LANGUAGE_UNKNOWN;
    if (save_ui_resume() != 0) {
        language = shown;
        selected_status = "RETURN STATE SAVE FAILED";
        return ACTION_NONE;
    }
    selected_status = "OPENING";
    return ACTION_OPEN_APP;
}

static __attribute__((noinline, minsize)) int start_launch(const struct pending_launch_state *launch) {
    if (closing && closing_holds(launch, ACTION_NONE)) return ACTION_NONE;
    if (launch->kind == PENDING_LAUNCH_GAME)
        return launch_catalog_entry(launch->index);
    if (launch->kind == PENDING_LAUNCH_MEDIA)
        return launch_media_entry(launch->active_index, launch->index);
    if (launch->kind == PENDING_LAUNCH_TOOL)
        return menu_node[launch->index].kind == MENU_KIND_SETTING ? open_screen("languages") : launch_tool(launch->index);
    return ACTION_NONE;
}

__attribute__((noinline, minsize)) static int dispatch_pending_launch(void) {
    struct pending_launch_state request;
    int action;
    if (!pending_launch_dispatch_ready()) return ACTION_NONE;
    if (welcome_due) {
        welcome_due = 0;
#ifdef BIRD_WELCOME_FIRST
        welcome_leave_word();
#endif
        return open_screen("welcome");
    }
    request = take_pending_launch();
    /* Once the queue is visible, retire it before diagnostics, path probes or
     * request publication. A successful exit can therefore publish only a
     * clean snapshot, and a failed dispatch never leaves a false queue. */
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    draw_status_update();
    log_text("pending_launch boot_ms=");
    log_number(boot_ms());
    log_text(" event=dispatch");
    log_pending_identity(&request);
    log_text("\n");
    action = start_launch(&request);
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

static void begin_pending_replacement(void) {
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) return;
    pending_replacement = PENDING_REPLACEMENT_CONFIRM;
    pending_render_invalid |= RENDER_INVALID_PENDING_STATUS |
                              RENDER_INVALID_HELP;
}

static __attribute__((noinline, minsize)) void visibly_cancel_pending_launch(const char *reason) {
    struct pending_launch_state request;
    if (pending_launch.kind == PENDING_LAUNCH_NONE) return;
    request = take_pending_launch();
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    draw_status_update();
    log_pending_cancelled(&request, reason);
}

static __attribute__((noinline, minsize)) void draw_favorite_change(int old_help) {
    if (pending_launch.kind != PENDING_LAUNCH_NONE &&
        old_help != current_selection_matches_pending())
        pending_render_invalid |= RENDER_INVALID_HELP;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    if (view != VIEW_FAVORITES) {
        draw_selection_update(selection, viewport_first(view, selection));
    } else {
        /* One row left has nothing to pick at random. */
        pending_render_invalid |= RENDER_INVALID_HELP;
        draw_content_and_status_update();
    }
}

static void draw_status_with(const char *status) {
    selected_status = status;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    draw_status_update();
}

/* A list can still be open under Recent, Search, or both. */
static struct menu_place *covered_list(void) {
    struct menu_place *under = view == VIEW_RECENT ? &recent_origin : 0;
    if ((under ? under->view : view) == VIEW_SEARCH && search_from_panel)
        return &search_origin;
    return under;
}

static __attribute__((noinline, minsize)) int select_listed_item(
    struct menu_place *place, u32 item) {
    if (item == ITEM_NONE) return 0;
    if (place->view == VIEW_FAVORITES && item < ITEM_MEDIA) {
        if (!is_favorite(item)) return 0;
        place->selection = favorite_place_count +
            game_index_lower_bound(favorite_indices, favorite_count, item);
        return 1;
    }
    u32 count = place->view == VIEW_FAVORITES ? favorite_place_count
                : place->view == VIEW_COLLECTION ? open_count : recent_shown();
    for (u32 row = 0U; row < count; row++)
        if ((place->view == VIEW_FAVORITES ? favorite_item(row)
             : place->view == VIEW_COLLECTION ? open_items[row]
                                              : recent_items[row]) == item) {
            place->selection = row;
            return 1;
        }
    return 0;
}

static void restore_retry_favorite(void) {
    struct menu_place *under = covered_list();
    if (view == VIEW_FAVORITES) {
        struct menu_place here = { .view = VIEW_FAVORITES };
        if (select_listed_item(&here, retry_favorite)) selection = here.selection;
    } else if (under && under->view == VIEW_FAVORITES) {
        (void)select_listed_item(under, retry_favorite);
    }
    retry_favorite = ITEM_NONE;
}

/* Favorites holds whatever has an address: a game, a song, an album, a
 * system, an app or a page. */
static __attribute__((noinline, minsize)) void toggle_current_favorite(void) {
    char line[CATALOG_PATH_MAX_BYTES + 1U];
    u32 item = item_on_row(selection);
    u32 rows = favorite_rows(), length;
    int cancel_help_was_visible = current_selection_matches_pending();
    u32 old_selection = selection;
    int was_favorite, result;
    if (!item_can_be_favorite(item)) {
        draw_status_with("NO FAVORITE SELECTED");
        return;
    }
    if (!storage_ready || !favorites_loaded) {
        draw_status_with("WAITING FOR FAVORITES STORAGE");
        return;
    }
    length = item_line(item, line);
    if (!length) {
        draw_status_with("UNSUPPORTED FAVORITE PATH");
        log_text("favorite_toggle result=unsupported-path\n");
        return;
    }
    line[length] = 0;

    struct menu_place *under = covered_list();
    u32 marked = under && under->view == VIEW_FAVORITES ? favorite_item(under->selection) : ITEM_NONE;
    was_favorite = is_item_favorite(item);
    if (!set_item_favorite(item, !was_favorite)) {
        draw_status_with("NO ROOM FOR ANOTHER FAVORITE");
        log_text("favorite_toggle result=full\n");
        return;
    }
    favorite_removed = was_favorite ? item : ITEM_NONE;

    selected_status = was_favorite ? "FAVORITE REMOVED" : "FAVORITE ADDED";
    if (view == VIEW_FAVORITES) {
        if (selection && selection >= rows - 1U) selection = rows - 2U;
        pending_render_invalid |= RENDER_INVALID_HELP;
    }
    draw_favorite_change(cancel_help_was_visible);

    result = save_favorites();
    favorite_removed = ITEM_NONE;
    if (result < 0) {
        int help = current_selection_matches_pending();
        (void)set_item_favorite(item, was_favorite);
        /* A place that comes back goes to the end of the places. */
        selection = item < ITEM_MEDIA || view != VIEW_FAVORITES
                        ? old_selection : favorite_place_count - 1U;
        selected_status = "FAVORITES SAVE FAILED";
        draw_favorite_change(help);
        log_text("favorite_toggle result=save-failed path=");
    } else if (result > 0) {
        draw_status_with("FAVORITES SYNC FAILED");
        log_text("favorite_toggle result=sync-failed path=");
    } else {
        log_text(was_favorite ? "favorite_toggle result=removed path="
                              : "favorite_toggle result=added path=");
    }
    log_text(line);
    log_text("\n");
    if (marked != ITEM_NONE) (void)select_listed_item(under, marked);
    if (leave_empty_list()) show_view();
    preserve_early_handoff_state();
}

static void open_recent(void);
static void move_selection(int direction, u32 steps);

#define EXIT_TO_COLLECTION 0x8000U
#define EXIT_TO_HOME 0x4000U

/* A place in the menu: a page, a list, a system or an album. */
static __attribute__((noinline, minsize)) void open_place(u32 item) {
    u32 index = item & ITEM_INDEX;
    /* B goes back to Favorites or to the collection this was opened from. */
    u32 from = view == VIEW_FAVORITES ? selection + 1U
               : view == VIEW_COLLECTION ? (selection + 1U) | EXIT_TO_COLLECTION
                                         : 0U;
    /* And to Home, from a tile that is not a root. */
    if (view == VIEW_MENU && !menu_page && menu_row[selection] >= HOME_TILE_FIRST)
        from = (selection + 1U) | EXIT_TO_HOME;
    if (selected_note()) pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
    if (item < ITEM_SYSTEM && ports_is_the_list(index)) index = MENU_NODE_PLAY_PORTS_INSTALLED;
    if (item >= ITEM_COLLECTION) {
        (void)append_text(open_name, 0U, collection_file[index]);
        open_section = view == VIEW_MEDIA_CATEGORIES ? media_section : 0U;
        if (!load_open_collection()) return;
        view = VIEW_COLLECTION;
        selection = 0U;
    } else if (item >= ITEM_CATEGORY) {
        media_section = catalog_media_category_section(index);
        active_media_category = index;
        view = VIEW_MEDIA_ENTRIES;
        selection = 0U;
    } else if (item >= ITEM_SYSTEM) {
        active_system = index;
        view = VIEW_GAMES;
        selection = 0U;
    } else if (menu_node[index].kind == MENU_KIND_PAGE) {
        (void)go_to_menu_page(index, 0U);
    } else if (index == MENU_NODE_PLAY_TOGETHER) {
        together_open();
    } else if (menu_node[index].kind == MENU_KIND_OPEN) {
        page_open(index);
    } else {
        u32 list = menu_node[index].target;
        if (list == MENU_LIST_RECENT) {
            open_recent();
            return;
        }
        selection = 0U;
        if (list == MENU_LIST_SEARCH) {
            search_from_panel = 0;
            view = VIEW_SEARCH;
            search_open();
        } else if (list == MENU_LIST_PORTS) {
            active_system = ports_system(&catalog);
            view = VIEW_GAMES;
        } else if (list == MENU_LIST_COLLECTIONS) {
            read_collections();
            view = VIEW_COLLECTIONS;
        } else if (list >= MENU_LIST_LISTEN) {
            media_section = list - MENU_LIST_LISTEN + CATALOG_MEDIA_SECTION_LISTEN;
            view = VIEW_MEDIA_CATEGORIES;
            shelf_read_now();
        } else {
            view = list == MENU_LIST_FAVORITES ? VIEW_FAVORITES : VIEW_SYSTEMS;
        }
    }
    if (from) favorite_exit = from << 16 | view_code();
    selected_status = "OPENED";
}

static __attribute__((noinline, minsize)) void close_add(void) {
    view = add_view;
    if (view == VIEW_MEDIA_CATEGORIES) shelf_read_now(); /* the page had one offered */
    selection = add_selection;
    selected_status = "DIRECT EVDEV INPUT READY";
    show_view();
}

/* Y on a row. The page is over the list, which stays where it was. */
static __attribute__((noinline, minsize)) void open_add(void) {
    char line[CATALOG_PATH_MAX_BYTES + 1U];
    u32 item = item_on_row(selection), length;
    u32 tile = HOME_MAX;
    if (view == VIEW_MENU && !menu_page && selection < menu_row_count) {
        u32 node = menu_row[selection];
        for (tile = 0U; tile < home_count && home_tile[tile] != node; tile++) {}
        if (tile == home_count) tile = HOME_MAX;
        /* A tile whose game is gone can still be moved and taken off. */
        if (node >= HOME_TILE_FIRST && !item_exists(item)) item = ITEM_NODE | node;
    }
    if (tile == HOME_MAX && !item_can_be_home(item)) {
        draw_status_with("NO FAVORITE SELECTED");
        return;
    }
    if (!storage_ready || !favorites_loaded) {
        draw_status_with("WAITING FOR FAVORITES STORAGE");
        return;
    }
    {
        u8 all[MENU_ROWS_MAX]; /* every Home row, not only the page's */
        u32 muted, rows = menu_page_rows(0U, all, &muted);
        add_home_rows(item, tile, selection + home_skip, rows);
    }
    length = add_listable ? item_line(item, line) : 0U;
    if (add_listable && !length) {
        draw_status_with("UNSUPPORTED FAVORITE PATH");
        return;
    }
    if (!add_rows()) return;
    line[length] = 0;
    if (add_listable) {
        read_collections();
        if (item < ITEM_MEDIA) offer_collection(FINISHED_NAME, WORD_FINISHED);
        if (all_address(item)) offer_collection(ALL_NAME, WORD_ALL);
    }
    add_item = item;
    add_members = 0U;
    for (u32 i = 0U; add_listable && i < collection_count; i++)
        if (collection_holds(collection_file[i], add_address(item, i, line)))
            add_members |= 1U << i;
    add_view = view;
    add_selection = selection;
    view = VIEW_ADD;
    selection = 0U;
    show_view();
}

/* A on the "Add to" page: one choice, then back to the list. The answer shows
 * before the card is written. */
/* A on the HOME or the MOVE row. */
static void move_start(int hold);
static void move_draw(void);
static __attribute__((noinline, minsize)) void choose_home(u32 what) {
    u32 under = add_view, row = add_selection;
    int place;
    view = add_view;
    selection = add_selection;
    selected_status = "DIRECT EVDEV INPUT READY";
    if (what == HOME_ROW_MOVE) {
        move_start(1);
        move_draw();
        return;
    }
    place = change_home();
    if (place >= 0 && under == VIEW_MENU) {
        u32 node = menu_page ? menu_row[row] : 0U;
        if (!menu_page) {
            /* The row keeps its place. */
            u8 all[MENU_ROWS_MAX];
            u32 muted, rows = menu_page_rows(0U, all, &muted);
            u32 at = row + home_skip;
            node = place < (int)HOME_MAX ? home_tile[place] : all[at < rows ? at : rows - 1U];
        }
        (void)go_to_menu_page(menu_page, node);
    }
    log_text(place < 0 ? "home_tiles result=failed\n" : "home_tiles result=saved\n");
    show_view();
    if (place < 0) draw_status_with(menu_word[WORD_NOT_SAVED]);
    preserve_early_handoff_state();
}

static __attribute__((noinline, minsize)) int choose_add(void) {
    char line[CATALOG_PATH_MAX_BYTES + 1U];
    u32 chosen = add_item_on_row(selection), row, length;
    u32 new_row = chosen == ITEM_NEW_COLLECTION;
    int add = !add_row_is_member(selection);
    if (chosen >= ITEM_HOME && chosen != ITEM_NONE) {
        choose_home(chosen & ITEM_INDEX);
        return ACTION_NONE;
    }
    if (chosen == (ITEM_NODE | MENU_NODE_FAVORITES)) {
        close_add();
        toggle_current_favorite();
        return ACTION_NONE;
    }
    row = (chosen & ITEM_INDEX) + 1U; /* of a collection */
    length = item_line(add_item, line);
    line[length] = 0;
    if (new_row) {
        shelf_shown = 1U; /* there will be one */
        if (write_collection_request("new\n", line) < 0 || save_ui_resume() != 0) {
            draw_status_with("COLLECTION REQUEST FAILED");
            return ACTION_NONE;
        }
        return ACTION_COLLECTIONS;
    }
    int finished = add_item < ITEM_MEDIA &&
                   is_finished_name(collection_file[row - 1U]);
    if (finished) set_finished(add_item, add);
    char name[COLLECTION_NAME_MAX + 1U];
    const char *address = add_address(add_item, row - 1U, line);
    (void)append_text(name, 0U, collection_file[row - 1U]);
    close_add();
    if (write_collection(name, address, add) < 0) {
        finished_read = 0;
        log_text("collection_save result=failed\n");
        draw_status_with("COLLECTION SAVE FAILED");
        return ACTION_NONE;
    }
    log_text(add ? "collection_save result=added path="
                 : "collection_save result=removed path=");
    log_text(line);
    log_text("\n");
    struct menu_place *under = covered_list();
    if ((view == VIEW_COLLECTION || (under && under->view == VIEW_COLLECTION)) &&
        string_equal(open_name, name)) {
        u32 marked = under && under->selection < open_count ? open_items[under->selection] : ITEM_NONE;
        u32 count = load_open_collection();
        if (under) {
            (void)select_listed_item(under, marked);
            return ACTION_NONE;
        }
        if (selection >= count) selection = count ? count - 1U : 0U;
        (void)leave_empty_list();
        show_view();
        preserve_early_handoff_state();
    }
    shelf_known = 0U;
    if (view == VIEW_MEDIA_CATEGORIES) {
        /* The row stays chosen, or the collection that has it now. */
        shelf_read_now();
        go_to_shelf_row(add_item);
        if (item_on_row(selection) != add_item)
            go_to_shelf_row(ITEM_COLLECTION | find_collection(name));
        show_view();
        preserve_early_handoff_state();
    }
    return ACTION_NONE;
}

/* Y. */
static __attribute__((noinline, minsize)) int press_add(void) {
    if (on_collection_row()) {
        if (write_collection_request("edit\n", collection_file[item_on_row(selection) & ITEM_INDEX]) < 0 ||
            save_ui_resume() != 0) {
            draw_status_with("COLLECTION REQUEST FAILED");
            return ACTION_NONE;
        }
        return ACTION_COLLECTIONS;
    }
    open_add();
    return ACTION_NONE;
}

static u32 random_below(u32 count) {
    struct timespec now = {0, 0};
    (void)sys_clock_gettime(&now);
    return (u32)((((u64)now.nsec ^ (u64)now.sec << 30) * 0x9e3779b97f4a7c15UL) >> 32) %
           count;
}

/* X: the highlight goes to a random game. A starts it, X takes another. */
static __attribute__((noinline, minsize)) void random_pick(u32 scope) {
    u32 count;
    if (scope == RANDOM_HERE) {
        u32 first = first_file_row(), step;
        count = current_count();
        step = 1U + random_below(count - first - 1U);
        if (selection + step >= count) step += first; /* on past the rows that open a list */
        move_selection(1, step);
        return;
    }
    if (scope == RANDOM_INSIDE) {
        open_place(item_on_row(selection));
        count = current_count();
        if (count) selection = random_below(count);
    } else {
        u32 game;
        if (!catalog.entry_count) return;
        game = random_below(catalog.entry_count);
        if (selected_note()) pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
        active_system = catalog_entry_system(game);
        selection = game - catalog_system_first(active_system);
        view = VIEW_GAMES;
    }
    reset_selected_text_scroll();
    show_view();
    preserve_early_handoff_state();
}

static __attribute__((noinline, minsize)) void press_random(void) {
    u32 scope = random_scope();
    if (scope != RANDOM_NONE && view == VIEW_MENU && served_row(selected_node())) {
        (void)page_tell('X');
        return;
    }
    if (scope != RANDOM_NONE) random_pick(scope);
}

static __attribute__((noinline, minsize)) int select_current(void) {
    u32 item = item_on_row(selection);
    struct pending_launch_state launch = launch_of_item(item);
    struct pending_launch_state replaced = {PENDING_LAUNCH_NONE, 0U, 0U};
    int replacement_confirmed =
        pending_replacement == PENDING_REPLACEMENT_CONFIRM;
    int action = ACTION_NONE;
    int rendered = 0;
    int queued = 0;

    if (view == VIEW_ADD) return choose_add();
    if (view == VIEW_MENU && served_row(selected_node())) {
        (void)page_tell('A');
        return ACTION_NONE;
    }
    if (together && view == VIEW_GAMES && item < ITEM_MEDIA) {
        together_choose(item);
        return ACTION_NONE;
    }
    if (tile_waits(selection)) {
        hold_press(selection);
        return ACTION_NONE;
    }
    if (!replacement_confirmed && launch.kind != PENDING_LAUNCH_NONE &&
        pending_launch.kind != PENDING_LAUNCH_NONE &&
        !launch_is_pending(&launch)) {
        begin_pending_replacement();
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
        draw_status_update();
        preserve_early_handoff_state();
        return ACTION_NONE;
    }
    if (replacement_confirmed) dismiss_pending_replacement();

    if (item_is_locked(item)) { /* Recent can still name it */
        BIRD_PROFILE_CANCEL_SELECTION();
        rendered = 1;
    } else if (launch.kind != PENDING_LAUNCH_NONE) {
        /* Only this launcher can acknowledge the moved storage mounts.
         * Keep it alive and accepting input until that handoff completes. */
        int ready = storage_ready || (launch.kind == PENDING_LAUNCH_TOOL &&
                                      !STORAGE_ANCHOR_MARKER[0]);
        if (launch_is_pending(&launch)) {
            visibly_cancel_pending_launch("user-cancel");
            BIRD_PROFILE_CANCEL_SELECTION();
            rendered = 1;
        } else if (!ready) {
            if (replacement_confirmed) replaced = pending_launch;
            queue_pending_launch(launch.kind, launch.index,
                                 launch.active_index);
            selected_status = "QUEUED // STORAGE MOUNTING";
            queued = 1;
        } else {
            if (pending_launch.kind != PENDING_LAUNCH_NONE) {
                visibly_cancel_pending_launch(
                    replacement_confirmed ? "replacement-confirmed"
                                          : "direct-selection");
                rendered = 1;
            }
            action = start_launch(&launch);
        }
    } else if (row_is_muted(selection)) {
        BIRD_PROFILE_CANCEL_SELECTION();
        rendered = 1; /* nothing behind it */
    } else if (view == VIEW_MENU && selected_node() == MENU_NODE_MANAGE_APPEARANCE_RESET) {
        if (storage_ready) {
            if (!reset_armed) {
                reset_armed = 1U;
                draw_status_with(menu_word[WORD_RESET_ASK]);
            } else {
                u8 plain[MENU_TILES];
                reset_armed = 0U;
                for (u32 i = 0U; i < MENU_TILES; i++) plain[i] = (u8)(i + 1U);
                if (write_home(plain, MENU_TILES, 0, 0)) {
                    draw_status_with(menu_word[WORD_NOT_SAVED]);
                } else {
                    for (u32 i = 0U; i < MENU_TILES; i++) home_tile[i] = plain[i];
                    home_count = MENU_TILES;
#ifdef BIRD_TILE_WORD
                    remember_home_tiles();
#endif
                    draw_status_with(menu_word[WORD_RESET_DONE]);
                }
            }
            rendered = 1;
        }
    } else if (view == VIEW_MENU && selected_node() == MENU_NODE_MANAGE_APPEARANCE_TILES) {
        if (storage_ready) {
            (void)go_to_menu_page(0U, menu_row[0]);
            move_start(0);
            move_draw();
            rendered = 1;
        }
    } else if (on_language_row() && storage_ready) {
        launch = (struct pending_launch_state){PENDING_LAUNCH_TOOL, selected_node(), 0U};
        action = start_launch(&launch);
    } else if (view == VIEW_MENU && node_changes_here(selected_node())) {
        change_setting(1);
        rendered = 1;
    } else if (view == VIEW_MENU && selected_kind() == MENU_KIND_INFO) {
#ifdef BIRD_DEVICE_NO_STICKS
        if (storage_ready && !menu_lock && selected_node() == MENU_NODE_MANAGE_CONTROLS_KEYS_DPAD) {
            if (pad_update(PAD_CYCLE, 0) == PAD_BAD)
                draw_status_with(menu_word[WORD_NOT_SAVED]);
            else
                refresh_page_info();
        }
#endif
        rendered = 1;
    } else if (view == VIEW_MENU && selected_kind() == MENU_KIND_POWER) {
        if (pending_launch.kind != PENDING_LAUNCH_NONE) {
            visibly_cancel_pending_launch("terminal-action");
            BIRD_PROFILE_CANCEL_SELECTION();
            rendered = 1;
        }
        action = menu_node[selected_node()].target;
    } else if (item_exists(item)) {
        open_place(item);
        show_view();
        rendered = 1;
    }
    if (!rendered) {
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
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

/* A jump to a distant letter or a random game needs only its final row.
 * A page can wrap several times in a short list. */
static u32 moved_row(u32 row, u32 count, int direction, u32 steps) {
    if (steps > count) steps %= count;
    if (direction < 0) return (row < steps ? row + count : row) - steps;
    if (direction > 0) {
        row += steps;
        if (row >= count) row -= count;
    }
    return row;
}

static void stage_selection_move(struct navigation_batch *batch,
                                 int direction, u32 steps) {
    u32 count = current_count();
    const char *note = selected_note(), *action = selected_action();
    int favorite = selected_can_be_favorite();
    u32 random = random_scope();
    int edits = view == VIEW_MEDIA_CATEGORIES && on_collection_row();
    if (pending_launch.kind == PENDING_LAUNCH_NONE)
        BIRD_PROFILE_CANCEL_SELECTION();
    if (closing) closing_moved();
    if (!count) return;
    if (!batch->active) {
        batch->old_selection = selection;
        batch->old_first = viewport_first(view, selection);
        batch->event_count = 0U;
        batch->record_count = 0U;
        batch->active = 1;
    }
    selection = moved_row(selection, count, direction, steps);
    if (view == VIEW_MENU) {
        setting_failed = 0;
        if (page_state) selection = served_land(selection, direction);
    }
    if (action != selected_action() || favorite != selected_can_be_favorite() ||
        !random != !random_scope() ||
        (view == VIEW_MEDIA_CATEGORIES && edits != on_collection_row()))
        pending_render_invalid |= RENDER_INVALID_HELP;
    if (note != selected_note())
        pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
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
    chime(CHIME_MOVE);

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

static __attribute__((noinline, minsize)) void remember_origin(struct menu_place *origin) {
    if (page_state && view == VIEW_MENU && menu_page == page_node) /* it closes */
        (void)go_to_menu_page(menu_parent(page_node), page_node);
    origin->view = view;
    origin->selection = view == VIEW_MENU ? menu_row[selection] : selection;
    origin->active_system = active_system;
    origin->active_media_category = active_media_category;
    origin->media_section = media_section;
    origin->page = menu_page;
}

/* From its tile or a row. */
static __attribute__((noinline, minsize)) void open_recent(void) {
    remember_origin(&recent_origin);
    if (selected_note()) pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
    view = VIEW_RECENT;
    selection = 0U;
    selected_status = "RECENT";
}

/* Back to the row it was opened on. After a game that place is gone and the
 * origin is still its initial value, the Recent row. */
static __attribute__((noinline, minsize)) void return_to_place(const struct menu_place *origin) {
    u32 count;
    if (origin->view == VIEW_MENU) {
        u32 page = origin->page;
        if (origin->selection == MENU_NODE_RECENT)
            page = menu_parent(MENU_NODE_RECENT);
        (void)go_to_menu_page(page, origin->selection);
        return;
    }
    view = origin->view;
    active_system = origin->active_system;
    active_media_category = origin->active_media_category;
    media_section = origin->media_section;
    count = current_count();
    selection = origin->selection < count ? origin->selection
                : view == VIEW_SEARCH ? SEARCH_KEYS
                : count ? count - 1U : 0U;
    (void)leave_empty_list();
}

static void return_from_recent(void) {
    return_to_place(&recent_origin);
}

static __attribute__((noinline, minsize)) int go_back(void) {
    u32 node = view_node();
    if (pending_launch.kind == PENDING_LAUNCH_NONE)
        BIRD_PROFILE_CANCEL_SELECTION();
    if (view == VIEW_MENU && !menu_page) {
        selected_status = "DIRECT EVDEV INPUT READY";
        if (selection != 0U) {
            u32 old_selection = selection;
            selection = 0U;
            reset_selected_text_scroll();
            if ((menu_row_muted >> old_selection ^ menu_row_muted) & 1U)
                pending_render_invalid |= RENDER_INVALID_HELP;
            BIRD_PROFILE_RENDER(PROFILE_RENDER_SELECTION_MOVEMENT);
            draw_selection_update(old_selection, 0U);
        }
        preserve_early_handoff_state();
        return ACTION_NONE;
    }
    /* Nobody there to go back in its own page: the page is left. */
    if (page_state && page_backs && page_tell('B')) return ACTION_NONE;
    if (selected_note()) pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;
    if (view == VIEW_ADD) {
        close_add();
        preserve_early_handoff_state();
        return ACTION_NONE;
    }
    if (together && view == VIEW_MENU) {
        view = VIEW_GAMES;
        selection = together_from;
    } else if (view == VIEW_RECENT) {
        return_from_recent();
    } else if (view == VIEW_SEARCH && search_from_panel) {
        search_from_panel = 0;
        return_to_place(&search_origin);
    } else if (favorite_exit && (favorite_exit & 0xffffU) == view_code() &&
               favorite_exit >> 16 & EXIT_TO_HOME) {
        u32 row = (favorite_exit >> 16 & ~EXIT_TO_HOME) - 1U;
        (void)go_to_menu_page(MENU_NODE_HOME, 0U);
        selection = row < menu_row_count ? row : 0U;
        favorite_exit = 0U;
    } else if (favorite_exit && (favorite_exit & 0xffffU) == view_code()) {
        u32 rows;
        view = favorite_exit >> 16 & EXIT_TO_COLLECTION ? VIEW_COLLECTION
                                                        : VIEW_FAVORITES;
        selection = (favorite_exit >> 16 & ~EXIT_TO_COLLECTION) - 1U;
        rows = view == VIEW_COLLECTION ? load_open_collection() : favorite_rows();
        if (selection >= rows) selection = rows ? rows - 1U : 0U;
        favorite_exit = 0U;
        (void)leave_empty_list();
    } else if (view == VIEW_COLLECTION && open_section) {
        media_section = open_section;
        shelf_read_now();
        go_to_shelf_row(ITEM_COLLECTION | find_collection(open_name));
        (void)leave_empty_list();
    } else if (view == VIEW_COLLECTION) {
        read_collections();
        view = VIEW_COLLECTIONS;
        selection = find_collection(open_name);
        if (selection >= collection_count) selection = 0U;
        (void)leave_empty_list();
    } else if (view == VIEW_SEARCH && menu_lock == MENU_LOCK_KIDS) {
        (void)go_to_menu_page(MENU_NODE_HOME, 0U); /* never to Play */
    } else if (view == VIEW_GAMES && (node == MENU_NODE_PLAY_SYSTEMS || together) &&
               (menu_lock != MENU_LOCK_KIDS || favorite_exit)) {
        view = VIEW_SYSTEMS;
        selection = row_of_system(active_system);
    } else if (view == VIEW_MEDIA_ENTRIES &&
               (menu_lock != MENU_LOCK_KIDS || favorite_exit)) {
        shelf_read_now();
        go_to_shelf_row(ITEM_CATEGORY | active_media_category);
    } else {
        (void)go_to_menu_page(menu_parent(node), node);
    }
    selected_status = "DIRECT FRAMEBUFFER READY";
    show_view();
    preserve_early_handoff_state();
    return ACTION_NONE;
}

/* Back, and after Home's style or tiles changed, once the Appearance page is
 * left: the start archive is told, so that the next start's first picture is
 * already that Home. It is
 * themes.py's safe rewrite, asked for as an app is. */
static __attribute__((noinline, minsize)) int ask_home_note(int action) {
#ifdef BIRD_NO_HOME_NOTE /* A film or preview has nobody to start the menu again. */
    return action;
#endif
    if (!home_changed || action != ACTION_NONE ||
        (view == VIEW_MENU && menu_page == MENU_NODE_MANAGE_APPEARANCE))
        return action;
    if (write_app_request("home-style") < 0 || save_ui_resume() != 0) return action;
    home_changed = 0U;
    selected_status = "OPENING";
    return ACTION_OPEN_APP;
}

static __attribute__((noinline, minsize)) int handle_back(void) { return ask_home_note(go_back()); }

/* A mode the card has just told of: whatever is open or queued and is no longer
 * allowed closes. Kids start on Home. */
static __attribute__((noinline, minsize)) void apply_menu_lock(void) {
    int leave;
    lock_known = 1;
    menu_lock = read_menu_lock();
    if (!menu_lock) return;
    /* The old panel or game page was opened before the lock was known.
     * Its buttons may no longer apply to the menu underneath. */
    if (saver == SAVER_PANEL || saver == SAVER_DETAILS) stop_saver();
    leave = menu_lock == MENU_LOCK_KIDS ? view != VIEW_MENU || menu_page
                                        : node_is_locked(view_node());
    if (menu_lock == MENU_LOCK_KIDS ||
        (pending_launch.kind == PENDING_LAUNCH_TOOL &&
         node_is_locked(pending_launch.index)))
        visibly_cancel_pending_launch("menu-locked");
    if (!leave) return;
    (void)go_to_menu_page(MENU_NODE_HOME, 0U);
    show_view();
    preserve_early_handoff_state();
}

/* L1, L2, R1 and R2 held, then Select: lock the menu in the mode Settings >
 * System > Menu lock names, or unlock it. No code to forget, and nothing else uses it. */
#define LOCK_SHOULDERS (15UL << (H700_BTN_TL % 64))
static __attribute__((noinline, minsize)) void change_menu_lock(u32 next) {
    u32 previous = menu_lock;
    int failed;
    menu_lock = next;
    visibly_cancel_pending_launch("menu-locked");
    setting_failed = 0;
    (void)go_to_menu_page(MENU_NODE_HOME, 0U);
    show_view();
    failed = next ? store_setting(CARD_LOCK_TEMP, CARD_LOCK_PATH,
                                  next == MENU_LOCK_KIDS ? "kids" : "kiosk")
                  : fixed_unlink(CARD_LOCK_PATH) < 0 && read_menu_lock();
    log_text(failed ? "menu_lock result=failed\n" : "menu_lock result=ready\n");
    if (failed) {
        menu_lock = previous;
        (void)go_to_menu_page(MENU_NODE_HOME, 0U);
        show_view();
    }
    preserve_early_handoff_state();
}

static __attribute__((noinline, minsize)) void toggle_menu_lock(void) {
    u64 held[12] = {0};
    char code[CODE_LENGTH + 2U];
    if (!storage_ready ||
        sys_ioctl(input_fd, EVIOCGKEY_HELD, held) < 0 ||
        (held[H700_BTN_TL / 64] & LOCK_SHOULDERS) != LOCK_SHOULDERS)
        return;
    if (!menu_lock)
        change_menu_lock(read_setting(SETTING_LOCK_MODE) ? MENU_LOCK_KIDS
                                                         : MENU_LOCK_KIOSK);
    else if (read_lock_code(code))
        start_code(CODE_UNLOCK);
    else
        change_menu_lock(0U);
}

static void draw_code(void) {
    pending_render_invalid |= RENDER_INVALID_PENDING_STATUS | RENDER_INVALID_HELP;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    draw_status_update();
}

/* The word and a mark for each of the four presses. */
static __attribute__((noinline, minsize)) void write_code_note(void) {
    u32 length = append_text(code_note, 0U, menu_word[WORD_CODE]);
    code_note[length++] = ' ';
    for (u32 i = 0U; i < CODE_LENGTH; i++) {
        code_note[length++] = ' ';
        code_note[length++] = i < code_length ? '*' : '-';
    }
    code_note[length] = 0;
}

static __attribute__((noinline, minsize)) void start_code(u32 state) {
    /* Only Home and the menu's pages have the line it is written on. */
    if (view != VIEW_MENU) {
        (void)go_to_menu_page(MENU_NODE_HOME, 0U);
        show_view();
    }
    code_state = state;
    code_length = 0U;
    code_wrong = 0;
    write_code_note();
    draw_code();
}

/* Any four of the pad's ten buttons. Select or Menu gives up. */
static __attribute__((noinline, minsize)) void press_code(u16 code) {
    static const u16 button[10] = {BTN_EAST, BTN_SOUTH, BTN_NORTH, BTN_WEST,
                                   BTN_DPAD_UP, BTN_DPAD_DOWN, BTN_DPAD_LEFT,
                                   BTN_DPAD_RIGHT, H700_BTN_TL, H700_BTN_TR};
    char saved[CODE_LENGTH + 2U];
    u32 state = code_state, i = 0U;
    if (code != BTN_SELECT && code != BTN_MODE) {
        while (i < 10U && button[i] != code) i++;
        if (i == 10U) return;
        code_typed[code_length++] = (char)('A' + i);
        write_code_note();
        if (code_length < CODE_LENGTH) {
            draw_code();
            return;
        }
    }
    code_state = CODE_NONE;
    if (code_length < CODE_LENGTH) {
        draw_code();
        return;
    }
    code_typed[CODE_LENGTH] = 0;
    if (state == CODE_NEW) {
        setting_failed = store_setting(menu_setting[SETTING_LOCK_CODE].temp,
                                       menu_setting[SETTING_LOCK_CODE].path, code_typed) != 0;
        if (selected_kind() == MENU_KIND_SETTING &&
            menu_node[selected_node()].target == SETTING_LOCK_CODE)
            show_setting(selected_node(), read_setting(SETTING_LOCK_CODE));
    } else if (read_lock_code(saved)) {
        for (i = 0U; i < CODE_LENGTH && saved[i] == code_typed[i]; i++) {}
        if (i == CODE_LENGTH) {
            change_menu_lock(0U);
            return;
        }
        code_wrong = 1;
    }
    draw_code();
}

static void abandon_input(void) {
    if (input_fd >= 0) sys_close(input_fd);
    input_fd = -1;
}

#include "bird-quick.h"
#include "bird-level.h"
#include "bird-toast.h"
#include "bird-closing.h"
#include "bird-details.h"
#include "bird-page.h"

/* Left and right go down and up in value on a setting, and move elsewhere. */
__attribute__((noinline, minsize)) static int event_changes_setting(const struct input_event *event) {
    return event->type == EV_KEY && event->value == 1 &&
           (event->code == BTN_DPAD_LEFT || event->code == BTN_DPAD_RIGHT) &&
           view == VIEW_MENU && node_changes_here(selected_node());
}

/* L2 and R2 go to the first game of the last or the next letter. All that
 * doesn't start with a letter is one group. */
static __attribute__((noinline, minsize)) int view_is_by_name(void) {
    return view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES ||
           (view == VIEW_COLLECTION && open_by_name) ||
           (view == VIEW_MEDIA_CATEGORIES && !first_file_row());
}

static u32 initial_on_row(u32 row) {
    if (view == VIEW_GAMES)
        return (u8)catalog_entry_name(catalog_system_first(active_system) + row)[0];
    if (view == VIEW_MEDIA_ENTRIES)
        return (u8)catalog_media_entry_name(catalog_media_category_first(active_media_category) + row)[0];
    return (u8)item_name(item_on_row(row))[0];
}

__attribute__((noinline, minsize)) static u32 letter_on_row(u32 row) {
    u32 letter = initial_on_row(row) | 32U;
    return letter - 'a' < 26U ? letter : 0U;
}

static __attribute__((noinline, minsize)) u32 letter_steps(int direction) {
    u32 count = current_count();
    if (!count) return 0U;
    int forward = direction > 0;
    u32 first = forward ? selection : 0U;
    u32 end = forward || !selection ? count : selection;
    u32 letter = letter_on_row(forward ? first : end - 1U);
    u32 low = first, high = end;
    /* Walk short runs and any list whose order isn't known. */
    for (;;) {
        if (forward) low++;
        else high--;
        if (low == high || letter_on_row(forward ? low : high - 1U) != letter)
            return forward ? low - first : end - high;
        if (catalog.ordered_initials && high - low > 12U) break;
    }
    /* Find the first title with this initial (back) or the next one
     * (forward). Symbols can sort on either side of A through Z. When
     * there are no letters between them, they make one continuous run. */
    u32 cut = letter ? letter - 'a' + 'A' + (u32)forward : forward ? 'A' : 'Z' + 1U;
    while (low < high) {
        u32 mid = low + (high - low) / 2U;
        if (initial_on_row(mid) < cut) low = mid + 1U;
        else high = mid;
    }
    if (!letter && (forward ? low < end : low > first) &&
        !letter_on_row(forward ? low : low - 1U)) return end - first;
    return forward ? low - first : end - low;
}

/* In the theme the rows are a column: left and right mean something else. */

static int decode_navigation_event(const struct input_event *event,
                                   int *direction, u32 *steps) {
    *direction = 0;
    *steps = 0U;
    if (code_state) return NAVIGATION_EVENT_NONE; /* a press of the code */
    /* The search screen moves in two ways of its own (bird-search.h). */
    if (view == VIEW_SEARCH || view == VIEW_CHOICES) return NAVIGATION_EVENT_NONE;
#ifdef LOOK_MOVES
    if (event->type == EV_KEY && event->value == 1 && look_move(event->code, direction, steps))
        return *steps ? NAVIGATION_EVENT_MOVEMENT : NAVIGATION_EVENT_NONE;
#endif
    if (event_changes_setting(event)) return NAVIGATION_EVENT_NONE;
    if (event->type == EV_KEY && event->value == 1) {
        if ((!LOOK_OWNS_UP_DOWN && event->code == BTN_DPAD_UP) ||
            (!LOOK_OWNS_LEFT_RIGHT && event->code == BTN_DPAD_LEFT)) {
            *direction = -1;
            *steps = 1U;
            return NAVIGATION_EVENT_MOVEMENT;
        }
        if ((!LOOK_OWNS_UP_DOWN && event->code == BTN_DPAD_DOWN) ||
            (!LOOK_OWNS_LEFT_RIGHT && event->code == BTN_DPAD_RIGHT)) {
            *direction = 1;
            *steps = 1U;
            return NAVIGATION_EVENT_MOVEMENT;
        }
        if (!LOOK_OWNS_SHOULDERS && view_has_pages() &&
            (event->code == H700_BTN_TL || event->code == H700_BTN_TR)) {
            *direction = event->code == H700_BTN_TL ? -1 : 1;
            *steps = MENU_PAGE_ROWS;
            return NAVIGATION_EVENT_MOVEMENT;
        }
        if (view_is_by_name() &&
            (event->code == H700_BTN_TL2 || event->code == H700_BTN_TR2)) {
            *direction = event->code == H700_BTN_TL2 ? -1 : 1;
            *steps = letter_steps(*direction);
            return NAVIGATION_EVENT_MOVEMENT;
        }
    }
    return NAVIGATION_EVENT_NONE;
}

static int input_event_is_action_boundary(const struct input_event *event) {
    if (event->type != EV_KEY || event->value != 1) return 0;
    if (code_state || view == VIEW_SEARCH || view == VIEW_CHOICES) return 1;
    if (event->code == BTN_EAST || event->code == BTN_SOUTH ||
        event->code == BTN_MODE || event->code == BTN_SELECT ||
        event->code == BTN_START || event->code == LOOK_PAGE_BUTTON ||
        event_changes_setting(event))
        return 1;
    if (LOOK_OWNS_LEFT_RIGHT && (event->code == BTN_DPAD_LEFT || event->code == BTN_DPAD_RIGHT))
        return 1;
    if (LOOK_OWNS_UP_DOWN && (event->code == BTN_DPAD_UP || event->code == BTN_DPAD_DOWN))
        return 1;
    if (LOOK_OWNS_SHOULDERS && (event->code == H700_BTN_TL || event->code == H700_BTN_TR))
        return 1;
    if (LOOK_OWNS_X && event->code == BTN_WEST) return 1;
    if (event->code == BTN_WEST) return random_scope() != RANDOM_NONE;
    return event->code == BTN_NORTH &&
           (view == VIEW_ADD || selected_can_be_favorite() || selected_can_go_home());
}

#ifdef BIRD_PROFILE
static int bird_profile_event_may_start(const struct input_event *event) {
    return event->type == EV_KEY && event->value == 1;
}
#endif

static int handle_event(const struct input_event *event) {
    int direction;
    u32 steps;
    int navigation = decode_navigation_event(event, &direction, &steps);
    if (navigation == NAVIGATION_EVENT_MOVEMENT) {
        if (pending_replacement == PENDING_REPLACEMENT_CONFIRM)
            dismiss_pending_replacement();
#if LOOK_HOME_CAP
        u32 was = selection;
        move_selection(direction, steps);
        int step = home_page_step(event->code, was);
        if (step) {
            turn_home_page(event->code, step);
            show_view();
            preserve_early_handoff_state();
        }
#else
        move_selection(direction, steps);
#endif
        return 0;
    }

    if (event->type == EV_KEY && event->value == 1) {
        if (closing_exit_again(event->code)) return 0;
        if (closing && event->code == BTN_SOUTH && closing_waits()) {
            chime(CHIME_BACK);
            closing_take_back();
            return 0;
        }
        if (closing && event->code != BTN_EAST) closing_moved();
        if (code_state) {
            press_code(event->code);
            return 0;
        }
        code_wrong = 0;
        if (view == VIEW_SEARCH && search_input(event->code)) return 0;
        if (view == VIEW_CHOICES && event->code != BTN_MODE &&
            choices_input(event->code))
            return 0;
#ifdef BIRD_LOOK
        {
#if LOOK_HOME_CAP
            u32 was = selection;
#endif
            int redraw, done = look_press(event->code, &redraw);
#if LOOK_HOME_CAP
            int step = done == 1 ? home_page_step(event->code, was) : 0;
            if (step) turn_home_page(event->code, step), redraw = 1;
#endif
            if (done == 2) return handle_back();
            /* The look left an app request: the menu makes way for it. */
            if (done == ACTION_OPEN_APP) return done;
            if (done) {
                if (redraw) {
                    show_view();
                    preserve_early_handoff_state();
                }
                return 0;
            }
        }
#endif
        held_press = 0U;
        if (event->code == BTN_EAST) { /* A */
            chime(CHIME_SELECT); /* one datagram: nothing waits for it */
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
        if (event->code == BTN_SOUTH) { /* B */
            chime(CHIME_BACK);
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
        if (event_changes_setting(event)) {
            int way = event->code == BTN_DPAD_LEFT ? -1 : 1;
            /* Vibration steps like volume: Left and Right stop at the ends,
             * where A goes round. */
            if (selected_kind() != MENU_KIND_SETTING ||
                menu_node[selected_node()].target != SETTING_HAPTICS || !storage_ready ||
                read_setting(SETTING_HAPTICS) != (way < 0 ? 0U : menu_setting[SETTING_HAPTICS].count - 1U))
                change_setting(way);
            chime(CHIME_VALUE);
            preserve_early_handoff_state();
            return 0;
        }
        if (event->code == BTN_NORTH) { /* Y */
            if (view == VIEW_ADD) {
                close_add();
                preserve_early_handoff_state();
                return 0;
            }
            return selected_can_be_favorite() || selected_can_go_home() ? press_add()
                                                                        : 0;
        }
        if (event->code == BTN_WEST) { /* X */
            press_random();
            return 0;
        }
        if ((event->code == BTN_START || event->code == BTN_SELECT) && page_chord()) return 0;
        if (event->code == BTN_START) {
            choices_open();
            return 0;
        }
        if (event->code == LOOK_PAGE_BUTTON && details_row()) {
            /* Select with the four shoulders is the lock, not the page. */
            u64 held[12] = {0};
            if (event->code != BTN_SELECT ||
                (sys_ioctl(input_fd, EVIOCGKEY_HELD, held) >= 0 &&
                 !(held[H700_BTN_TL / 64] & LOCK_SHOULDERS))) {
                details_open();
                return 0;
            }
        }
        if (event->code == BTN_SELECT) {
            if (view == VIEW_ADD) close_add();
            toggle_menu_lock();
            return 0;
        }
        /* Comes when Menu is let go: menu_button(). */
        if (event->code == BTN_MODE) {
            (void)quick_open(0);
            return 0;
        }
    }
    return 0;
}

#include "bird-move.h"

static void finish_navigation_batch(struct navigation_batch *batch) {
    if (!batch->active) return;
    commit_navigation_batch(batch);
    BIRD_PROFILE_FINISH_EVENT();
}

static int dispatch_input_event(struct navigation_batch *batch,
                                const struct input_event *event) {
#ifdef BIRD_PROFILE
    struct bird_profile_event_start input_start;
    int input_start_captured = 0;
#endif
    int direction;
    u32 steps;
    int navigation;

    if (saver == SAVER_PANEL)
        return event->type == EV_KEY && event->value == 1 ? quick_press(event->code)
                                                          : ACTION_NONE;
    if (saver == SAVER_DETAILS)
        return event->type == EV_KEY && event->value == 1 ? details_press(event->code)
                                                          : ACTION_NONE;
    if (saver) {
        navigation = decode_navigation_event(event, &direction, &steps);
        if (navigation == NAVIGATION_EVENT_MOVEMENT ||
            (event->type == EV_KEY && event->value == 1)) {
            stop_saver();
        }
        return ACTION_NONE;
    }
    if (event->type == EV_KEY && event->value == 1 && clip_item != PICTURE_NOT_READ)
        clip_stop();
    if (__builtin_expect(move_mode, 0) && move_still()) {
        finish_navigation_batch(batch);
        move_input(event);
        /* A tile moved from its own Y page: the start hears of it at once. */
        return move_mode ? ACTION_NONE : ask_home_note(ACTION_NONE);
    }
#ifdef LOOK_STICK
    if (event->type != EV_KEY && look_stick(event)) {
        /* A choice made with the stick is someone here, as a button is. */
        menu_dim_deadline_ms = 0U;
        menu_sleep_ms = 0U;
        show_view();
        preserve_early_handoff_state();
        return ACTION_NONE;
    }
#endif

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
#if LOOK_HOME_CAP
        u32 was = selection;
        stage_selection_move(batch, direction, steps);
        int step = home_page_step(event->code, was);
        if (step) {
            /* The whole page is drawn, so the move itself is not. */
            batch->active = 0;
            turn_home_page(event->code, step);
            show_view();
            chime(CHIME_MOVE);
            preserve_early_handoff_state();
            BIRD_PROFILE_FINISH_EVENT();
            return ACTION_NONE;
        }
#else
        stage_selection_move(batch, direction, steps);
#endif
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

#ifndef LOOK_MENU_FIRST /* a look's own layer that Menu closes is open */
#define LOOK_MENU_FIRST 0
#endif

/* Menu acts when it is let go after a tap: not when it was held longer, and not
 * when another button or a brightness step came while it was down. Its panel is
 * drawn at the press, so it is there at once. */
static int handle_batched_input_event(struct navigation_batch *batch,
                                      const struct input_event *event) {
    struct input_event press;
    if (event->type != EV_KEY) return dispatch_input_event(batch, event);
    if (event->code != BTN_MODE) {
#ifdef BIRD_DEVICE_NO_STICKS
        /* Match the physical chord after the launcher's button mapping. */
        if (menu_armed && event->value == 1 && event->code == layout_code(button_layout, BTN_WEST)) {
            menu_cancel();
            if (storage_ready && !menu_lock && !code_state) {
                int next = pad_update(PAD_TOGGLE, 0);
                if (next == PAD_BAD)
                    toast_say(TOAST_WARNING, TOAST_STAY_MS, menu_word[WORD_NOT_SAVED]);
                else {
                    char line[TOAST_LINE];
                    u32 end = append_text(line, 0U, menu_node[MENU_NODE_MANAGE_CONTROLS_KEYS_DPAD].label);
                    (void)append_text(line, append_text(line, end, "  "), pad_label(next));
                    if (view == VIEW_MENU && menu_page == MENU_NODE_MANAGE_CONTROLS_KEYS)
                        refresh_page_info();
                    toast_say(TOAST_NOTICE, TOAST_STAY_MS, line);
                }
            }
            return ACTION_NONE;
        }
#endif
        if (event->value == 1) menu_cancel();
        return dispatch_input_event(batch, event);
    }
    /* A screensaver ends at the press, as with any button. */
    if (event->value == 1 && saver == SAVER_PICTURE) return dispatch_input_event(batch, event);
    if (event->value == 1) {
        menu_armed = 1;
        menu_down_ms = boot_ms();
        menu_down_us = event->sec * 1000000 + event->usec;
        if (!saver && !code_state && view != VIEW_SEARCH && view != VIEW_CHOICES &&
            view != VIEW_ADD && !LOOK_MENU_FIRST) {
            finish_navigation_batch(batch);
            (void)quick_open(1);
        }
        return ACTION_NONE;
    }
    if (event->value || !menu_armed) return ACTION_NONE;
    if (event->sec * 1000000 + event->usec - menu_down_us > (s64)MENU_TAP_MS * 1000)
        menu_cancel();
    if (!menu_armed) return ACTION_NONE;
    menu_armed = 0;
    if (quick_screen) {
        quick_present();
        return ACTION_NONE;
    }
    press = *event;
    press.value = 1;
    return dispatch_input_event(batch, &press);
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
 * ever faulted in, and only when it differs from the compiled catalogue. The
 * second half takes a newer list while the first is on the screen. */
static _Alignas(4096) u64
    catalog_runtime_storage[2][CATALOG_BINARY_MAX_BYTES / 8U];
static u32 catalog_runtime_slot; /* the one in use, or the next to fill */
static int catalog_load_attempted;
static u32 catalog_load_result; /* CATALOG_LOAD_MISSING */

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
    view->ordered_initials = header->reserved[0] == 1U;
    view->id_a = header->id_a;
    view->id_b = header->id_b;
    return 1;
}

typedef char catalog_view_word_check
    [sizeof(struct catalog_view) % 8U == 0U ? 1 : -1];

/* Word copy: freestanding builds have no memcpy for struct assignment. */
__attribute__((noinline, minsize)) static void catalog_set_view(const struct catalog_view *view) {
    const u64 *source = (const u64 *)view;
    volatile u64 *target = (volatile u64 *)&catalog;
    u32 index;
    for (index = 0U; index < sizeof(struct catalog_view) / 8U; index++)
        target[index] = source[index];
    u32 bytes = catalog_favorites_bytes();
    if (bytes > favorite_span) favorite_span = bytes;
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

/* Read and check the card catalogue into a slot that isn't in use. The common
 * case, a list whose identity is the known one, costs one open and one
 * 128-byte read. */
static __attribute__((noinline, minsize)) u32 catalog_read_card(
    u64 *storage, const struct catalog_view *known, struct catalog_view *view,
    u64 *bytes, const char **result) {
    struct catalog_file_header *header = (struct catalog_file_header *)storage;
    u8 *data = (u8 *)storage;
    u64 received;
    long fd;
    long count;
    u8 extra;

    *bytes = 0U;
    fd = fixed_open(LIBRARY_CATALOG_PATH, O_RDONLY);
    if (fd < 0) {
        *result = "missing";
        return CATALOG_LOAD_MISSING;
    }
    count = sys_read((int)fd, header, CATALOG_BINARY_HEADER_BYTES);
    if (count != (long)CATALOG_BINARY_HEADER_BYTES ||
        !catalog_header_magic_valid(header)) {
        sys_close((int)fd);
        *bytes = (u64)(count < 0 ? 0 : count);
        *result = "invalid-header";
        return CATALOG_LOAD_INVALID;
    }
    if (header->id_a == known->id_a && header->id_b == known->id_b) {
        sys_close((int)fd);
        *bytes = CATALOG_BINARY_HEADER_BYTES;
        *result = "compiled";
        return CATALOG_LOAD_SAME;
    }
    if (header->file_bytes < CATALOG_BINARY_HEADER_BYTES ||
        header->file_bytes > CATALOG_BINARY_MAX_BYTES) {
        sys_close((int)fd);
        *bytes = header->file_bytes;
        *result = "invalid-size";
        return CATALOG_LOAD_INVALID;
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
    *bytes = received;
    if (received != header->file_bytes || count != 0 ||
        !catalog_build_runtime_view(data, received, view)) {
        *result = "invalid";
        return CATALOG_LOAD_INVALID;
    }
    *result = "card";
    return CATALOG_LOAD_ADOPTED;
}

/* Once per process, while the compiled tables are still active. */
static __attribute__((noinline, minsize)) u32 catalog_load_runtime_once(void) {
    struct catalog_view view;
    const char *result;
    u64 bytes;

    if (catalog_load_attempted) return catalog_load_result;
    catalog_load_attempted = 1;
    catalog_load_result =
        catalog_read_card(catalog_runtime_storage[catalog_runtime_slot],
                          &catalog_embedded, &view, &bytes, &result);
    if (catalog_load_result == CATALOG_LOAD_ADOPTED) {
        catalog_set_view(&view);
        catalog_runtime_active = 1;
    }
    log_catalog_load(result, bytes);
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

/* An identical path under a different provider cannot inherit consent. */
__attribute__((noinline, minsize)) static u32 remap_game(const struct catalog_view *c, u32 old) {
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

static __attribute__((noinline, minsize)) u32 remap_media(const struct catalog_view *c, u32 category, u32 row) {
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

/* What this row holds, while the lists still use the old tables. */
static __attribute__((noinline, minsize)) u32 place_listed_item(const struct catalog_view *c,
                                                               const struct menu_place *place) {
    if (place->view == VIEW_MEDIA_CATEGORIES)
        return shelf_item(c, place->media_section, place->selection);
    if (place->view == VIEW_SEARCH && place->selection < search_count)
        return search_result[place->selection];
    if (place->view == VIEW_FAVORITES) return favorite_item(place->selection);
    if (place->view == VIEW_RECENT && place->selection < recent_shown())
        return recent_items[place->selection];
    if (place->view == VIEW_COLLECTION && place->selection < open_count)
        return open_items[place->selection];
    return ITEM_NONE;
}

static __attribute__((noinline, minsize)) u32 remap_item(const struct catalog_view *c, u32 item) {
    u32 index = item & ITEM_INDEX, found;
    if (item < ITEM_MEDIA) {
        found = remap_game(c, index);
        return found < catalog.entry_count ? found : ITEM_NONE;
    }
    if (item < ITEM_NODE) {
        u32 category = index < c->media_entry_count
                           ? c->media_entry_categories[index] : 0U;
        found = index < c->media_entry_count
                    ? remap_media(c, category,
                                  index - c->media_category_firsts[category])
                    : catalog.media_entry_count;
        return found < catalog.media_entry_count ? ITEM_MEDIA | found : ITEM_NONE;
    }
    if (item < ITEM_SYSTEM || (item >= ITEM_COLLECTION && item != ITEM_NONE)) return item;
    if (item < ITEM_CATEGORY) {
        if (index >= c->system_count) return ITEM_NONE;
        found = find_system_by_name(c->pool + c->system_name_offsets[index]);
        return found < catalog.system_count ? ITEM_SYSTEM | found : ITEM_NONE;
    }
    if (item == ITEM_NONE || index >= c->media_category_count) return ITEM_NONE;
    found = find_media_category_by_name(c->media_category_sections[index],
        c->pool + c->media_category_name_offsets[index]);
    return found < catalog.media_category_count ? ITEM_CATEGORY | found
                                                : ITEM_NONE;
}

/* Move a place from the old tables to the new ones. True if the very same
 * thing is still under it. */
static __attribute__((noinline, minsize)) int remap_place(
    const struct catalog_view *c, struct menu_place *place, u32 listed) {
    int retained = 0;
    if (place->view == VIEW_GAMES || place->view == VIEW_SYSTEMS) {
        u32 old = place->view == VIEW_GAMES ? place->active_system
                                            : system_on_row(c, place->selection);
        if (together) together_read();
        if (old < c->system_count) {
            u32 system = find_system_by_name(c->pool + c->system_name_offsets[old]);
            if (place->view == VIEW_SYSTEMS) {
                if (system < catalog.system_count) place->selection = row_of_system(system);
            } else {
                u32 match = place->selection < c->system_counts[old] ?
                    remap_game(c, c->system_firsts[old] + place->selection) : catalog.entry_count;
                if (match < catalog.entry_count) {
                    system = catalog_entry_system(match);
                    place->selection = match - catalog_system_first(system);
                    retained = 1;
                }
                if (system >= catalog.system_count) {
                    place->view = VIEW_SYSTEMS;
                    place->selection = system = 0;
                    if (old == ports_system(c)) {
                        place->view = VIEW_MENU;
                        place->page = MENU_NODE_PLAY_PORTS;
                        place->selection = MENU_NODE_PLAY_PORTS_INSTALLED;
                    }
                }
                place->active_system = system;
            }
        }
    } else if (place->view == VIEW_MEDIA_CATEGORIES) {
        u32 row = shelf_row_of(place->media_section, remap_item(c, listed));
        retained = row < shelf_rows(place->media_section);
        if (retained) place->selection = row;
    } else if (place->view == VIEW_MEDIA_ENTRIES) {
        u32 old = place->active_media_category;
        if (old < c->media_category_count) {
            u32 category = find_media_category_by_name(place->media_section,
                c->pool + c->media_category_name_offsets[old]);
            u32 match = remap_media(c, old, place->selection);
            if (match < catalog.media_entry_count) {
                category = catalog_media_entry_category(match);
                place->selection = match - catalog_media_category_first(category);
                retained = 1;
            }
            if (category >= catalog.media_category_count) {
                place->view = VIEW_MEDIA_CATEGORIES;
                place->selection = category = 0;
            }
            place->active_media_category = category;
        }
    } else if (listed != ITEM_NONE) {
        u32 match = remap_item(c, listed);
        if (place->view == VIEW_FAVORITES && !favorites_loaded && next_favorites_retry) {
            retry_favorite = match;
            return 0;
        }
        if (place->view == VIEW_SEARCH) {
            u32 first = 0U;
            for (u32 rank = 0U; first < search_count && rank < 3U; rank++) {
                u32 end = search_end[rank];
                u32 row = first + game_index_lower_bound(search_result + first, end - first, match);
                if (row < end && search_result[row] == match) {
                    place->selection = row;
                    return 1;
                }
                first = end;
            }
            return 0;
        }
        return select_listed_item(place, match);
    }
    return retained;
}

/* The tables were just swapped. Everything that holds an index follows its
 * path, so the same row stays selected even if rows came in above it. */
static __attribute__((noinline, minsize)) void follow_catalog_change(const struct catalog_view *c) {
    struct menu_place here = { view, selection, active_system,
                               active_media_category, media_section, menu_page };
    int searching = view == VIEW_SEARCH || (view == VIEW_RECENT && recent_origin.view == VIEW_SEARCH);
    int panel_search = searching && search_from_panel;
    /* The list rows still hold the numbers from the previous catalog. */
    u32 listed = place_listed_item(c, &here);
    u32 recent_listed = view == VIEW_RECENT ? place_listed_item(c, &recent_origin) : ITEM_NONE;
    u32 search_listed = panel_search ? place_listed_item(c, &search_origin) : ITEM_NONE;
    int retained;

    finished_read = 0; /* kept by number */
    shelf_known = 0U;
    if (shelf_shown) shelf_read();
    int kid_system = menu_lock == MENU_LOCK_KIDS && view == VIEW_GAMES &&
                     is_item_favorite(ITEM_SYSTEM | active_system);
    /* Both lists are kept as paths on the card. Read the new numbers
     * only after checking where the old list allowed a child to go. */
    if (favorites_loaded) {
        favorites_loaded = 0;
        load_favorites();
    } else if (retry_favorite != ITEM_NONE) {
        retry_favorite = remap_item(c, retry_favorite);
    }
    if (recent_loaded) load_recent();

    /* An empty card gets its line under the list. */
    if (!catalog.system_count)
        pending_render_invalid |= RENDER_INVALID_PENDING_STATUS;

    if (pending_launch.kind == PENDING_LAUNCH_GAME ||
        pending_launch.kind == PENDING_LAUNCH_MEDIA) {
        int game = pending_launch.kind == PENDING_LAUNCH_GAME;
        u32 found = game ? remap_game(c, pending_launch.index) :
            remap_media(c, pending_launch.active_index, pending_launch.index);
        if (found == (game ? catalog.entry_count : catalog.media_entry_count) ||
            (game && menu_lock == MENU_LOCK_KIDS && !kid_may_play(found))) {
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

    if (view == VIEW_MENU) here.selection = menu_row[selection];
    /* Search and Recent keep the list under them for B. Rebuild those
     * rows too, before looking up the new position of either highlight. */
    if (searching) search_run();
    if (view == VIEW_COLLECTION || (view == VIEW_RECENT && recent_origin.view == VIEW_COLLECTION) ||
        (panel_search && search_origin.view == VIEW_COLLECTION))
        (void)load_open_collection();
    retained = remap_place(c, &here, listed);
    (void)remap_place(c, &recent_origin, recent_listed);
    if (panel_search) (void)remap_place(c, &search_origin, search_listed);
    /* A on the game's page plays the highlighted row underneath it. */
    if (!retained && saver == SAVER_DETAILS) stop_saver();
    /* The page B leads back from may have another number now. */
    favorite_exit = 0U;
    /* The list above a missing system or album holds everything. A
     * favorite system may also have lost its star, or failed to load. */
    if (menu_lock == MENU_LOCK_KIDS &&
        (here.view != view || (kid_system && !is_item_favorite(ITEM_SYSTEM | here.active_system)))) {
        (void)go_to_menu_page(MENU_NODE_HOME, 0U);
        dismiss_pending_replacement();
        show_view();
        return;
    }
    if (here.view == VIEW_MENU && view != VIEW_MENU) {
        (void)go_to_menu_page(here.page, here.selection);
        dismiss_pending_replacement();
        show_view();
        return;
    }
    view = here.view;
    if (view != VIEW_MENU) selection = here.selection;
    active_system = here.active_system;
    active_media_category = here.active_media_category;
    reset_selected_text_scroll();
    if (!retained) dismiss_pending_replacement();
    if (view == VIEW_SEARCH) {
        if (selection >= search_count) selection = SEARCH_KEYS;
        BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
        draw_interactive_screen();
    } else if (leave_empty_list()) {
        show_view();
    } else if (view == VIEW_SYSTEMS || view == VIEW_GAMES ||
        view == VIEW_MEDIA_CATEGORIES || view == VIEW_MEDIA_ENTRIES ||
        view == VIEW_COLLECTIONS || view == VIEW_COLLECTION ||
        (view == VIEW_FAVORITES && (favorites_loaded || next_favorites_retry)) ||
        (view == VIEW_RECENT && recent_loaded)) {
        u32 count = current_count();
        if (selection >= count) selection = count ? count - 1U : 0U;
        /* The rows on screen came from the other catalogue. The backdrop
         * around them is still ours, and its source may be released. */
        BIRD_PROFILE_RENDER(PROFILE_RENDER_VIEW_CHANGE);
        draw_interactive_screen();
    } else if (pending_launch.kind == PENDING_LAUNCH_NONE &&
               (pending_render_invalid & RENDER_INVALID_PENDING_STATUS)) {
        draw_status_update();
    }
}

static void adopt_card_catalog_after_storage(void) {
    if (catalog_runtime_active) return;
    int moving = move_end(); /* before the numbers change */
    if (catalog_load_runtime_once() != CATALOG_LOAD_ADOPTED) {
        if (moving) draw_screen();
        return;
    }
    follow_catalog_change(&catalog_embedded);
    if (moving) draw_screen();
}

/* The card's list was replaced behind the open menu. The one on the screen
 * stays in use until the new one has passed every check. */
static __attribute__((noinline, minsize)) void refresh_card_catalog(void) {
    static struct catalog_view previous;
    struct catalog_view next;
    const u64 *from = (const u64 *)&catalog;
    volatile u64 *to = (volatile u64 *)&previous;
    u32 index;
    u32 slot = catalog_runtime_active ? catalog_runtime_slot ^ 1U : catalog_runtime_slot;
    u32 outcome;
    const char *result;
    u64 bytes;

    catalog_refresh_ms = 0U;
    outcome = catalog_read_card(catalog_runtime_storage[slot], &catalog, &next,
                                &bytes, &result);
    if (outcome != CATALOG_LOAD_ADOPTED) {
        if (outcome != CATALOG_LOAD_SAME) log_catalog_load(result, bytes);
        return;
    }
    int moving = move_end(); /* first: its numbers are the old list's */
    choices_leave(); /* after validation, before looking up the old row */
    if (view == VIEW_ADD) close_add();
    for (index = 0U; index < sizeof(previous) / 8U; index++) to[index] = from[index];
    catalog_set_view(&next);
    catalog_runtime_active = 1;
    catalog_runtime_slot = slot;
    log_catalog_load("card-changed", bytes);
    close_art();
    forget_pictures();
    follow_catalog_change(&previous);
    refresh_menu();
    if (moving) draw_screen(); /* the strip goes */
    preserve_early_handoff_state();
    if (previous.pool != catalog_embedded.pool)
        discard_pages(catalog_runtime_storage[slot ^ 1U],
                      sizeof(catalog_runtime_storage[0]));
}

/* What the next start opens by itself (docs/RECENT_GAMES.md). bird-standby
 * saved a game, switched off and left its path: go on there. With RESUME GAME
 * on ALWAYS and no note, the newest game of the recent log opens too. Never
 * with someone at the buttons, and with an empty battery and no charger it
 * waits for a later start (docs/LOW_BATTERY.md). */
/* Left by a start of the ALWAYS kind until a game is left for the menu. A game
 * that freezes the handheld is not opened a second time. */
#define RESUME_TRIED MENU_DIM_SETTING_DIRECTORY "/resume-tried"
#define RESUME_TRIED_TEMP RESUME_TRIED ".new"
#define RESUME_ALWAYS 1U /* the second choice in menu.tsv */
#define PLUG_IN_DARK 1U  /* the same, for Start on charger */

static int resume_waits_for_charge(void) {
#if BIRD_BATTERY_EMPTY
    if (battery_percent < 0) battery_percent = read_battery_percent();
    if (battery_percent >= 0 && battery_percent <= EMPTY_PERCENT && charging_state != 1) {
        log_text("resume_note result=kept battery=empty\n");
        return 1;
    }
#endif
    return 0;
}

static __attribute__((noinline, minsize)) int someone_at_the_buttons(void) {
    u64 held[12] = {0};
    if (menu_button_seen || pending_launch.kind != PENDING_LAUNCH_NONE) return 1;
    if (sys_ioctl(input_fd, EVIOCGKEY_HELD, held) >= 0)
        for (u32 i = 0U; i < 12U; i++)
            if (held[i]) return 1;
    return 0;
}

static __attribute__((noinline, minsize)) void open_at_start(u32 item) {
    struct pending_launch_state launch = launch_of_item(item);
    active_system = catalog_entry_system(item);
    selection = item - catalog_system_first(active_system);
    view = VIEW_GAMES;
    show_view();
    queue_pending_launch(launch.kind, launch.index, launch.active_index);
    log_text("resume_note result=queued\n");
}

/* The newest game opened, or ITEM_NONE: songs, films, books and apps are
 * passed over, and a game the card no longer has ends the search. */
static __attribute__((noinline, minsize)) u32 newest_game(void) {
    char text[RECENT_WINDOW];
    struct recent_line line[RECENT_LINES];
    u32 skipped, lines;
    long used = read_recent_tail(text, &skipped);
    if (used <= 0) return ITEM_NONE;
    lines = split_recent(text, (u32)used, skipped, line);
    for (u32 i = 0U; i < lines; i++) {
        const char *path = text + line[i].at;
        u32 item;
        if (*path != '/') continue;
        item = find_item(path, line[i].length);
        if (item < ITEM_MEDIA) return item;
        if (item == ITEM_NONE &&
            !line_starts(path, line[i].length, CATALOG_MEDIA_ROOT))
            break;
    }
    return ITEM_NONE;
}

/* A locked menu, anyone but the first player and a hidden recent list all end
 * in the menu. So does a mark that can't be written. */
static __attribute__((noinline, minsize)) void take_last_game(void) {
    char tried[2];
    u32 item;
    if (menu_lock || person_id[0] || !read_recent_limit()) return;
    if (read_small_file(RESUME_TRIED, tried, sizeof(tried)) >= 0) {
        log_text("resume_last result=skipped last_time=not-left\n");
        return;
    }
    if (someone_at_the_buttons() || resume_waits_for_charge()) return;
    item = newest_game();
    if (item >= ITEM_MEDIA) return;
    if (store_setting(RESUME_TRIED_TEMP, RESUME_TRIED, "1\n")) return;
    open_at_start(item);
}

/* Whether this start goes dark (docs/CHARGER_START.md): the row is off, the
 * cable alone made it, it is no restart after such a start, and no TV shows the
 * picture. The row is asked first: with it on, nothing asks the power chip
 * before a waiting game opens. */
static __attribute__((noinline, minsize)) int charger_goes_dark(void) {
    char text[48];
    long n;
    if (read_setting(SETTING_PLUG_IN) != PLUG_IN_DARK) return 0;
    n = read_small_file(CHARGER_START_REASON, text, sizeof(text));
    if (!charger_reason(text, n)) return 0;
    if (read_small_file(CHARGER_START_MARK, text, sizeof(text)) > 0) return 0;
    n = read_small_file("/sys/module/bird_tv/parameters/picture", text, sizeof(text));
    return n <= 0 || text[0] != 'c';
}

static __attribute__((noinline, minsize)) void take_resume_note(void) {
    static char line[CATALOG_PATH_MAX_BYTES + 2U];
    long count = read_small_file(RESUME_NOTE, line, sizeof(line));
    int always = read_setting(SETTING_RESUME_GAME) == RESUME_ALWAYS;
    u32 item;
    /* A charger start opens no game, neither the waiting one nor the last. */
    if ((count >= 0 || always) && charger_goes_dark()) {
        resume_waits = count >= 0;
        return;
    }
    if (count < 0) {
        if (always) take_last_game();
        return;
    }
    if (resume_waits_for_charge()) return;
    if (fixed_unlink(RESUME_NOTE) < 0) return;
    /* No end of line: the power went while it was written. */
    if (!count || line[count - 1] != '\n') return;
    line[--count] = 0;
    if (!count || someone_at_the_buttons()) return;
    item = find_item(line, (u32)count);
    if (item >= ITEM_MEDIA) return;
    if (always) (void)store_setting(RESUME_TRIED_TEMP, RESUME_TRIED, "1\n");
    open_at_start(item);
}

#ifdef BIRD_WELCOME_FIRST
#include "bird-welcome-first.h"
#endif

/* A new card carries this mark, and its first menu takes it and opens the
 * welcome (apps/welcome/README.md). Any other card pays one failed open a start.
 * Someone already at the buttons keeps the mark for the next start. */
#define WELCOME_MARK MENU_DIM_SETTING_DIRECTORY "/welcome"
static __attribute__((noinline, minsize)) void take_welcome(void) {
    char mark[2];
    if (read_small_file(WELCOME_MARK, mark, sizeof(mark)) < 0) return;
#ifdef BIRD_WELCOME_FIRST
    /* Behind a plain screen nobody is in the middle of anything. */
    if ((!welcome_screen && someone_at_the_buttons()) || menu_lock) return;
#else
    if (someone_at_the_buttons() || menu_lock) return;
#endif
    /* Gone before it opens: a welcome that fails never comes round again. */
    if (fixed_unlink(WELCOME_MARK) < 0) return;
    welcome_due = 1;
}

/* A start straight into a game: not in any build (bird-straight.h). */
#ifdef BIRD_STRAIGHT
#include "bird-straight.h"
#define STRAIGHT(...) __VA_ARGS__
#define STRAIGHT_BEGAN straight_began
#define STRAIGHT_TIMED_OUT straight_timed_out()
#else
#define STRAIGHT(...)
#define STRAIGHT_TIMED_OUT 0
#define STRAIGHT_BEGAN 0
#endif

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
     * exact acquisition of the complete storage tree; a normal root process
     * makes the same one from the already-mounted tree.
     */
    close_storage_anchors();
    acquire_storage_anchors_once();
    watch_card_catalog();
#ifdef BIRD_PROFILE
    storage_result = bird_profile_storage_open_result;
    config_result = bird_profile_config_open_result;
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
    /* Before anything queued can start. */
    if (!lock_known) {
        read_person();
        apply_menu_lock();
    }
    refresh_menu();
    LOOK(look_drew = (u8)look_frame();)
    /* This menu is the start's own, or it follows a game or a tool: then
     * the handheld got through. */
    if (STORAGE_READY_SIGNAL[0]) {
        take_resume_note();
        take_welcome();
    } else if (!STRAIGHT_TIMED_OUT) (void)fixed_unlink(RESUME_TRIED);
    STRAIGHT(straight_show_game();)
}

/* The frames have their games now: what A was pressed on is done. */
static __attribute__((noinline, minsize)) void do_held_press(void) {
    u32 row = held_press - 1U;
    struct pending_launch_state launch;
    held_press = 0U;
    refresh_menu();
    if (view != VIEW_MENU || menu_page || selection != row || !held_is_there(row)) return;
    launch = launch_of_item(item_on_row(row));
    /* As a press made before the card was there: started when it can be. */
    if (launch.kind == PENDING_LAUNCH_NONE) {
        (void)select_current();
        show_view();
    } else if (pending_launch.kind == PENDING_LAUNCH_NONE) {
        queue_pending_launch(launch.kind, launch.index, launch.active_index);
        pending_render_invalid |= RENDER_INVALID_PENDING_STATUS | RENDER_INVALID_HELP;
        draw_status_update();
    }
}

__attribute__((noinline, minsize)) static void load_favorites_and_update_view(void) {
    int had = favorites_loaded; /* a made Home reads them early */
    if (!storage_ready) return;
    read_card_menu();
    if (held_press && favorites_loaded) do_held_press();
    if (had) return;
    load_favorites();
    /* A kid may already have typed while the card was catching up.
     * These results are the starting point for the next letter. */
    if (favorites_loaded && menu_lock == MENU_LOCK_KIDS &&
        view == VIEW_SEARCH && search_length) {
        search_run();
        selection = SEARCH_KEYS;
        search_update(SEARCH_KEYS, search_key, 1);
        return;
    }
    if (favorites_loaded && view == VIEW_FAVORITES && favorite_rows()) {
        if (return_item != ITEM_NONE) go_to_return_row();
        if (selection >= favorite_rows()) selection = favorite_rows() - 1U;
        pending_render_invalid |= RENDER_INVALID_HELP;
        BIRD_PROFILE_RENDER(PROFILE_RENDER_FAVORITES_COMPLETION);
        draw_content_and_status_update();
        return;
    }
    refresh_menu();
}

__attribute__((noinline, minsize)) static void load_recent_and_update_view(void) {
    read_card_menu();
    load_recent();
    if (view != VIEW_RECENT || !recent_shown()) {
        refresh_menu();
        return;
    }
    if (return_item != ITEM_NONE) go_to_return_row();
    if (selection >= recent_shown()) selection = 0U;
    pending_render_invalid |= RENDER_INVALID_HELP; /* it may page now */
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    draw_content_and_status_update();
}

/* All that Home shows is read now. What this start's first picture should have
 * known is left for the supervisor: behind the menu themes.py writes it into the
 * start, for the next one. */
#define HOME_SEEN "/run/bird/home-quiet"
static __attribute__((noinline, minsize)) void home_is_known(void) {
    char text[128];
    u32 told = home_quiet, quiet = 1U, length = 0U;
    long fd;
    for (u32 root = 1U; root <= MENU_ROOTS; root++) {
        if (menu_node_leads_somewhere(root) || (root > MENU_TILES && root_has_no_tile(root)))
            continue;
        quiet |= 1U << root;
        if (length) text[length++] = ' ';
        length = append_text(text, length, menu_node[root].key + 5);
    }
    text[length++] = '\n';
    if (STORAGE_READY_SIGNAL[0] && !menu_lock && quiet != told &&
        (fd = fixed_create(HOME_SEEN, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644)) >= 0) {
        (void)write_exact((int)fd, text, length);
        sys_close((int)fd);
    }
    home_quiet = 0U;
    if (held_press) do_held_press();
    else if (told) refresh_menu();
}

/* The last of what the menu reads from the card at a start. */
__attribute__((noinline, minsize)) static void load_finished_and_update_view(void) {
    home_is_known();
    read_finished();
    if (!finished_count || (view != VIEW_GAMES && view != VIEW_RECENT &&
                            view != VIEW_FAVORITES && view != VIEW_COLLECTION))
        return;
    BIRD_PROFILE_RENDER(PROFILE_RENDER_STATUS);
    draw_content_and_status_update();
}

/* The built-in gamepad is always this node: the kernel numbers it before
 * /init runs and no other device can take the number
 * (docs/KERNEL_SPECIALIZATION.md, "Kernel entry to /init"). */
__attribute__((noinline, minsize)) static int try_fixed_input(void) {
    input_fd = (int)fixed_open(BIRD_DEVICE_INPUT_NODE, O_RDONLY | O_NONBLOCK);
    if (input_fd < 0) {
        input_fd = -1;
        return -1;
    }
    BIRD_PROFILE_INPUT_OPENED();
    input_ready_ms = boot_ms();
    return 0;
}

__attribute__((noinline, minsize)) static int input_event_name_matches(const char *name, u32 length) {
    static const char node[] = BIRD_DEVICE_INPUT_NODE;
    const char *expected = node + sizeof("/dev/input/") - 1U;

    return length >= sizeof(node) - (sizeof("/dev/input/") - 1U) &&
           string_equal(name, expected);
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

__attribute__((noinline, minsize)) static int wait_fixed_input_watch(int watch_fd) {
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

                    if (record_bytes > (u64)count - offset) return -1;
                    if (((event->mask & IN_Q_OVERFLOW) ||
                         ((event->mask & (IN_CREATE | IN_MOVED_TO)) &&
                          input_event_name_matches(event->name, event->len))) &&
                        try_fixed_input() == 0)
                        return 0;
                    offset += record_bytes;
                }
                if (offset != (u64)count) return -1;
            }
        }
    }
    return -1;
}

__attribute__((noinline, minsize)) static int open_fixed_input_poll_fallback(void) {
    u64 deadline = boot_ms() + DEVICE_WAIT_MS;

    while (boot_ms() < deadline) {
        if (try_fixed_input() == 0) return 0;
        sys_nanosleep(1000000L);
    }
    return -1;
}

/* On both boot and return the built-in gamepad is usually present: one open.
 * A miss needs a second try AFTER registration, to cover a node created
 * between the speculative open and inotify_add_watch. Leave the watch armed
 * across framebuffer setup only if still waiting for input. */
__attribute__((noinline, minsize)) static int preopen_fixed_input(int *pending_watch) {
    int input_watch_fd;

    *pending_watch = -1;
    if (try_fixed_input() == 0) return 1;
    input_watch_fd = open_fixed_input_watch();
    if (try_fixed_input() == 0) {
        if (input_watch_fd >= 0) sys_close(input_watch_fd);
        return 1;
    }
    *pending_watch = input_watch_fd;
    return 0;
}

__attribute__((noinline, minsize)) static int open_fixed_input(void) {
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

__attribute__((noinline, minsize)) static int try_fixed_framebuffer(void) {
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

__attribute__((noinline, minsize)) static int wait_fixed_framebuffer_watch(int watch_fd) {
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

__attribute__((noinline, minsize)) static int open_fixed_framebuffer_poll_fallback(void) {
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
    log_text("input " BIRD_DEVICE_INPUT_NODE " name=" BIRD_DEVICE_INPUT_NAME
             " map=mainline-h700 ready_boot_ms=");
    log_number(input_ready_ms);
    log_text("\n");
}

__attribute__((noinline, minsize)) static int reconnect_input(const char *reason) {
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
    if (result == FRAME_RECOVERY_REBUILT) return "rebuilt";
    if (result == FRAME_RECOVERY_INVALID) return "invalid";
    if (result == FRAME_RECOVERY_MISMATCH) return "mismatch";
    if (result == FRAME_RECOVERY_UNSUPPORTED) return "unsupported";
    if (result == FRAME_RECOVERY_CANDIDATE) return "candidate";
    return "absent";
}

#ifndef HANDOFF_ACTION_PATH
/* The first argument, only after a switch from game to game: the file of the
 * one played last (docs/GAME_SWITCH.md). What the menu saved is the place of
 * the first. The early launcher has no game behind it and leaves this out. */
static const char *switched_path;

static __attribute__((noinline, minsize)) int go_to_switched_game(void) {
    u32 item = find_item(switched_path, (u32)string_length(switched_path));
    if (item >= ITEM_MEDIA) return 0;
    if (view == VIEW_RECENT) {
        /* It heads that list now. */
        selection = 0U;
        return 1;
    }
    active_system = catalog_entry_system(item);
    selection = item - catalog_system_first(active_system);
    favorite_exit = 0U;
    view = VIEW_GAMES;
    return 1;
}
#endif

static void prepare_startup_resume(struct startup_work_state *work,
                                   struct frame_resume_state *frame,
                                   int fresh_run) {
    frame_recovery_snapshot_restored = 0;
#ifdef BIRD_TILE_WORD
    if (fresh_run) recall_home_tiles();
#endif
        /* Only the start's own menu has a card to wait for. */
#ifdef HANDOFF_ACTION_PATH
    if (fresh_run && built_home_note()) read_home_tiles();
#endif
    (void)go_to_menu_page(MENU_NODE_HOME, home_tile[0]);
    /* The initramfs starts exactly once on a new /run tmpfs. Only the
     * final-root launcher can inherit a checkpoint from another process. */
    if (fresh_run) {
        work->resume_loaded = 0;
        work->frame_recovery = framebuffer_path == FRAMEBUFFER_PATH_RG34XX_XRGB8888
                                   ? FRAME_RECOVERY_NONE : FRAME_RECOVERY_UNSUPPORTED;
        return;
    }
    work->resume_loaded = load_ui_resume();
#ifndef HANDOFF_ACTION_PATH
    if (switched_path && go_to_switched_game()) {
        /* The saved frame holds the first game's row and an older Recent. */
        work->frame_recovery = FRAME_RECOVERY_NONE;
        return;
    }
#endif
    work->frame_recovery = work->resume_loaded
                               ? read_frame_resume_candidate(frame)
                               : FRAME_RECOVERY_NONE;
}

static void log_frame_recovery(u32 result) {
    log_text("frame_recovery result=");
    log_text(frame_recovery_name(result));
    log_text(" snapshot=");
    log_text(frame_recovery_snapshot_restored ? "restored" : "none");
    log_text("\n");
}

__attribute__((noinline, minsize)) static int startup_work_pending(const struct startup_work_state *work) {
    return work->task < STARTUP_TASK_DONE;
}

static int can_rebuild_menu(u32 recovery) {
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
        log_text(STRAIGHT_BEGAN ? "\nblack_frame_visible boot_ms="
                                : "\nfirst_frame_visible boot_ms=");
        log_number(work->interactive_frame_ms);
        log_text(" input_ready=1 render=");
        log_text(work->frame_recovery == FRAME_RECOVERY_REBUILT
                     ? "rebuilt" : "full");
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
        open_menu_dim();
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
        read_menu_marks();
        break;
    case STARTUP_TASK_POWER_RENDER:
        if (charging_state != work->previous_charging ||
            battery_percent != work->previous_battery || menu_marks != displayed_marks) {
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
        if (work->frame_recovery == FRAME_RECOVERY_REBUILT)
            discard_return_pages();
        release_static_base();
        clear_frame_resume();
        break;
    default:
        work->task = STARTUP_TASK_DONE;
        return;
    }
    work->task++;
}

__attribute__((noinline, minsize)) static int service_startup_work_after_input_sample(
    struct startup_work_state *work, int exit_action,
    long input_terminal_result, int input_reconnect_required) {
    if (exit_action != ACTION_NONE || !startup_work_pending(work) ||
        !input_drain_allows_pending_dispatch(input_terminal_result,
                                             input_reconnect_required))
        return 0;
    service_startup_work_step(work);
    return 1;
}

/* True once per clean input sample at most, as with the other descriptors. */
__attribute__((noinline, minsize)) static int service_catalog_watch(short revents, int polled) {
    if (polled && revents) {
        _Alignas(8) char buffer[512];
        const char *name = LIBRARY_CATALOG_PATH;
        long count = poll_descriptor_failed(revents)
                         ? -1 : sys_read(catalog_watch_fd, buffer, sizeof(buffer));
        u64 offset = 0U;
        for (const char *at = name; *at; at++)
            if (*at == '/') name = at + 1;
        while (count > 0 &&
               offset + sizeof(struct inotify_event) <= (u64)count) {
            const struct inotify_event *event =
                (const struct inotify_event *)(buffer + offset);
            u64 size = sizeof(*event) + event->len;
            if (size > (u64)count - offset) break;
            if ((event->mask & IN_Q_OVERFLOW) ||
                (event->len && string_equal(event->name, name)))
                catalog_refresh_ms = boot_ms() + CATALOG_QUIET_MS;
            else if (event->len && string_equal(event->name, SECOND_CARD_STATE))
                refresh_page_info();
            offset += size;
        }
        if (count <= 0 && count != -EAGAIN && count != -EINTR) {
            sys_close(catalog_watch_fd);
            catalog_watch_fd = -1;
        }
        return 1;
    }
    if (!catalog_refresh_ms || boot_ms() < catalog_refresh_ms) return 0;
    refresh_card_catalog();
    return 1;
}

static u64 idle_background_poll_timeout(int startup_ready, u64 timeout_ms) {
    u64 deadline = 0U;
    u64 now;
    u64 retry_wait;
    if (!startup_ready || !timeout_ms) return 0U;
    /* A slide takes every turn, so other work waits for its end. Asking for no
     * wait on its behalf would spin from one step to the next. */
    if (beside == BESIDE_SLIDING) return timeout_ms;
    if ((!STORAGE_READY_SIGNAL[0] && !storage_probe_attempted) ||
        (power_event_fd < 0 && !power_event_disabled &&
         !next_power_event_retry) ||
        (storage_ready && (!recent_loaded || !finished_read || shelf_waits() ||
                           (!favorites_loaded && !next_favorites_retry))))
        return 0U;
    if (power_event_fd < 0 && !power_event_disabled)
        deadline = next_power_event_retry;
    if (storage_ready && !favorites_loaded &&
        (!deadline || next_favorites_retry < deadline))
        deadline = next_favorites_retry;
    if (catalog_refresh_ms && (!deadline || catalog_refresh_ms < deadline))
        deadline = catalog_refresh_ms;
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

__attribute__((noinline, minsize)) static int service_power_poll_event(short revents, int polled) {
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
        int light_changed = 0;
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
                else if (uevent_has(uevent, (u64)count, "SUBSYSTEM=backlight"))
                    light_changed = 1;
                continue;
            }
            if (count == -EINTR) continue;
            if (count < 0 && count != -EAGAIN)
                schedule_power_event_retry("read-error");
            break;
        }
        notice_menu_light();
        /* Menu is held for a volume key, to change the brightness: letting go
         * does nothing then. A press that lit a dimmed panel changes the light
         * itself: there only the level said by the button program counts
         * (level_show). */
        if (light_changed && menu_armed && !menu_press_woke) menu_cancel();
        if (power_changed) {
            charging_state = read_charging_state();
            battery_percent = read_battery_percent();
            read_menu_marks();
        }
        if (power_changed && (charging_state != previous ||
                              battery_percent != previous_percent || menu_marks != displayed_marks)) {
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
    if (storage_ready && !recent_loaded) {
        load_recent_and_update_view();
        return 1;
    }
    if (storage_ready && !finished_read) {
        load_finished_and_update_view();
        return 1;
    }
    if (storage_ready && shelf_waits()) {
        u32 item = item_on_row(selection);
        shelf_read();
        if (view == VIEW_MEDIA_CATEGORIES && shelf_shown) {
            go_to_shelf_row(item);
            draw_content_and_status_update();
        }
        return 1;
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

#ifdef BIRD_GOODBYE /* this build is that program, not the menu */
#include "bird-goodbye.h"
#endif

#if !defined(BIRD_HOST_TEST) && !defined(BIRD_GOODBYE)
/* Boot, the library index and other background work share four cores with
 * the menu. Real-time priority lets a press run at once instead of waiting
 * for a slice. The launcher sleeps between events and starts no children.
 * Audio threads stay far above it. A refusal leaves the normal policy. */
static void menu_priority(void) {
    static const int priority = 1;
    (void)syscall6(119, 0, SCHED_FIFO, (long)&priority, 0, 0, 0);
}
#endif

/* The loop's own code is compiled small (ACTIVE_PATH.md, the launcher's size):
 * it waits, then calls drawing and navigation, which are compiled for speed. */
__attribute__((minsize)) static int application(void) {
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
    STRAIGHT(straight_begin();)

    startup_work.started_ms = started;
    startup_work.boot_frame_reused = 0;
    /* A final-root launcher (every return from content) already has storage.
     * Select the card catalogue before any saved index is interpreted. The
     * early launcher adopts it at storage readiness instead. */
    if (!STORAGE_READY_SIGNAL[0]) {
        catalog_load_runtime_once();
        read_installed_apps();
    }
    prepare_startup_resume(&startup_work, &frame_resume, STORAGE_READY_SIGNAL[0]);
#ifdef BIRD_WELCOME_FIRST
    welcome_hold();
    if (welcome_screen) welcome_fly_begin(), (void)welcome_fly();
#endif
    if (!STORAGE_READY_SIGNAL[0]) closing_begin(); /* the first menu follows no game */
    frame_resume_snapshot_ready =
        startup_work.frame_recovery == FRAME_RECOVERY_CANDIDATE;
    if (!can_rebuild_menu(startup_work.frame_recovery)) {
        startup_work.boot_frame_reused = 0;
#ifdef BIRD_REUSE_UBOOT_FRAME
        if (startup_work.frame_recovery != FRAME_RECOVERY_CANDIDATE &&
#ifdef BIRD_STATIC_BASE_PATH
            !picture_colors.magic && /* the loader's frame has birdOS's */
#endif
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
    if (startup_work.frame_recovery == FRAME_RECOVERY_REBUILT) {
        BIRD_PROFILE_RENDER(PROFILE_RENDER_RECOVERY);
        draw_recovery_update();
    } else if (startup_base_ready) {
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
        draw_startup_menu_overlay(startup_work.boot_frame_reused);
    } else {
        BIRD_PROFILE_RENDER(PROFILE_RENDER_STARTUP_FULL);
        draw_screen();
    }
    startup_work.interactive_frame_ms = boot_ms();
    startup_work.marker_ms = boot_ms();
    startup_work.previous_charging = charging_state;
    startup_work.previous_battery = battery_percent;
    startup_work.task = STARTUP_TASK_PROFILE;
    /* Black with a game to come is not a drawn menu: its own mark. */
    if (STRAIGHT_BEGAN) { STRAIGHT(straight_mark_black();) }
    else mark_first_frame();
#if defined(HANDOFF_ACTION_PATH) && !defined(BIRD_HOST_TEST) && !defined(BIRD_GOODBYE)
    /* At boot the first card completion can need this CPU. Do not
     * outrank its worker while drawing the first frame. */
    menu_priority();
#endif

service_events:
    while (exit_action == ACTION_NONE) {
        struct pollfd polls[5];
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
        int catalog_index = -1;
        int level_index = -1;
        STRAIGHT(straight_check();)
#ifdef BIRD_WELCOME_FIRST
        if (welcome_screen) welcome_check();
        u64 fly_ms = (u64)-1;
        if (welcome_screen) {
            fly_ms = welcome_fly();
            if ((exit_action = welcome_turn()) != ACTION_NONE) break;
        }
#endif
        int startup_ready = !startup_work_pending(&startup_work);

        reset_navigation_batch(&navigation_batch);
        level_present();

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
        if (startup_ready && catalog_watch_fd >= 0) {
            catalog_index = (int)poll_count;
            polls[poll_count].fd = catalog_watch_fd;
            polls[poll_count].events = POLLIN;
            polls[poll_count].revents = 0;
            poll_count++;
        }
        if (startup_ready) {
            if (level_fd == -1) {
                level_open();
                toast_look = 1U; /* what came while a game was open */
            }
            if (level_fd >= 0) {
                level_index = (int)poll_count;
                polls[poll_count].fd = level_fd;
                polls[poll_count].events = POLLIN;
                polls[poll_count].revents = 0;
                poll_count++;
            }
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
            timeout_ms = menu_dim_poll_timeout(timeout_ms);
            if (!menu_dim_level && !saver) {
                timeout_ms = picture_poll_timeout(timeout_ms);
                timeout_ms = clip_poll_timeout(timeout_ms);
            }
            if (!menu_dim_level && !saver && beside != BESIDE_SLIDING)
                timeout_ms = selected_text_scroll_poll_timeout(timeout_ms);
            timeout_ms = saver_poll_timeout(timeout_ms);
            timeout_ms = level_poll_timeout(timeout_ms);
            if (toast_now.kind || toast_look) timeout_ms = toast_poll_timeout(timeout_ms);
            if (closing) timeout_ms = closing_timeout(timeout_ms);
            if (page_state) timeout_ms = page_poll_timeout(timeout_ms);
            timeout_ms = ahead_poll_timeout(timeout_ms);
            LOOK(timeout_ms = look_poll_timeout(timeout_ms);)
        }
        STRAIGHT(timeout_ms = straight_timeout(timeout_ms);)
#ifdef BIRD_WELCOME_FIRST
        if (welcome_screen) timeout_ms = welcome_timeout(timeout_ms);
        if (fly_ms < timeout_ms) timeout_ms = fly_ms;
#endif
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
        if (poll_result > 0) finish_slide();
        if (level_index >= 0 && (polls[level_index].revents & POLLIN)) level_receive();
        else if (level_up == LEVEL_BAR && boot_ms() >= level_until_ms) level_hide();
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
                if (button_layout && event.type == EV_KEY)
                    event.code = (u16)layout_code(button_layout, event.code);
                note_menu_input(&event);
                STRAIGHT(if (straight_press(&event)) continue;)
#ifdef BIRD_WELCOME_FIRST
                if (welcome_screen && event.type == EV_KEY) continue;
#endif
                LOOK(if (event.type == EV_KEY) look_input();)
                if (event.type == EV_KEY && event.value == 1) level_hide();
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
        if (closing && startup_ready && exit_action == ACTION_NONE) exit_action = closing_service();
        if (exit_action != ACTION_NONE && closing && closing_holds(0, exit_action)) exit_action = ACTION_NONE;
        if ((toast_now.kind || toast_look) && startup_ready) toast_service();
        if (page_state && startup_ready && exit_action == ACTION_NONE) exit_action = page_service();
        if (home_waits) { /* the presses are handled: now the new tiles */
            home_waits = 0U;
            refresh_menu();
            preserve_early_handoff_state();
        }
        LOOK(look_service();)
#ifdef LOOK_VIEWS
        if (look_view_unsaved && storage_ready) look_save_view();
#endif
        /* A look that moves may have drawn over the strip that says what A and
         * B do while something is carried: it goes back on top. */
        LOOK(if (__builtin_expect(move_mode, 0) && !saver) move_strip();)
        if (service_startup_work_after_input_sample(
                &startup_work, exit_action, count,
                input_reconnect_after_drain)) {
            continue;
        }
        if (startup_ready) service_ahead(poll_result);
        if (startup_ready && !menu_dim_level && !saver &&
            (service_pictures(poll_result) || service_clip(poll_result)))
            continue;
        if (startup_ready && service_saver(poll_result)) continue;
        if (startup_ready && service_menu_dim(poll_result)) continue;
        if (startup_ready && menu_sleep_due(poll_result)) {
            exit_action = ACTION_SLEEP;
            break;
        }
        if (startup_ready && !menu_dim_level && !saver &&
            service_selected_text_scroll())
            continue;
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
        if (startup_ready && exit_action == ACTION_NONE)
            (void)service_catalog_watch(
                catalog_index >= 0 ? polls[catalog_index].revents : 0,
                catalog_index >= 0);
    }

    end_ahead();
    /* What is kept and shown next is the menu, not the screensaver. */
    level_clear();
    stop_saver();
    /* Standby keeps the level of a dimmed menu, so it need not flash first. */
    if (!menu_sleep_ms) light_menu();
    if (action_preserves_frame(exit_action)) {
        save_return_row();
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

    chime(CHIME_GONE);
    log_text("exit reason=");
    if (exit_action == ACTION_LAUNCH) log_text("launch-request");
    else if (exit_action == ACTION_RECOVER) log_text("runtime-recovery");
    else if (exit_action == ACTION_OPEN_APP) log_text("app");
    else {
        for (u32 node = 1U; node < MENU_NODE_COUNT; node++)
            if ((menu_node[node].kind == MENU_KIND_OPEN ||
                 menu_node[node].kind == MENU_KIND_POWER) &&
                menu_node[node].target == exit_action) {
                log_text(menu_node[node].key);
                break;
            }
    }
    log_text(" boot_ms=");
    log_number(boot_ms());
    log_text("\n");
#ifndef HANDOFF_ACTION_PATH
    /* This frame is over. Retire its marker here, so the supervisor need not
     * run rm between the game and the next menu. The early launcher keeps
     * its marker: with the action file it proves a completed boot. */
    fixed_unlink(FIRST_FRAME_MARKER);
#endif
    if (power_event_fd >= 0) sys_close(power_event_fd);
    if (storage_signal_fd >= 0) sys_close(storage_signal_fd);
    if (catalog_watch_fd >= 0) sys_close(catalog_watch_fd);
    sys_close(input_fd);
    close_static_base();
    sys_munmap((void *)fb, fb_fix.smem_len);
    sys_close(fb_fd);
    if (config_dir_fd >= 0) sys_close(config_dir_fd);
    if (storage_dir_fd >= 0) sys_close(storage_dir_fd);
    if (power_dir_fd >= 0) sys_close(power_dir_fd);
    if (menu_dim_light_fd >= 0) sys_close(menu_dim_light_fd);
    if (backlight_dir_fd >= 0) sys_close(backlight_dir_fd);
    if (input_dir_fd >= 0) sys_close(input_dir_fd);
    if (runtime_dir_fd >= 0) sys_close(runtime_dir_fd);
    BIRD_PROFILE_EXIT_AND_EMIT();
    return exit_action;
}

#if !defined(BIRD_HOST_TEST) && !defined(BIRD_GOODBYE)
#ifdef HANDOFF_ACTION_PATH
__attribute__((noreturn, visibility("default"))) void _start(void) {
#else
/* Linux leaves the count of arguments on the stack, then their addresses. */
__asm__(".globl _start\n.type _start, %function\n_start:\n"
        "mov x0, sp\n\tb bird_start\n.size _start, . - _start\n");
__attribute__((noreturn, used, visibility("hidden"))) void bird_start(const u64 *stack);
void bird_start(const u64 *stack) {
#ifdef LOOK_TRY
    if (stack[0] == 3U && string_equal((const char *)stack[2], "--try")) sys_exit(look_try((const char *)stack[3]));
#endif
    if (stack[0] > 1U) switched_path = (const char *)stack[2];
    menu_priority();
#endif
    sys_exit(application());
}
#endif
