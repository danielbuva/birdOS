// SPDX-License-Identifier: GPL-3.0-or-later
/* A small performance display over a game, on a plane of the display engine
 * (docs/PERFORMANCE_DISPLAY.md): its own, or the frame's (bird-frame.h) where one
 * is chosen, as the panel has one plane above the game. The game's picture is never drawn on:
 * no GPU work and no waiting. The thread that draws the game only counts its
 * pictures and page flips. A second thread, at the lowest priority, wakes once
 * a second, reads the clocks, heat, memory and battery, and writes the text.
 * Off, nothing of it exists: no thread, no plane, no buffer.
 *
 * bird-stats.patch includes this in RetroArch's drm_ctx.c, after bird-frame.h,
 * whose plane search and picture it uses. check-stats.c includes it with a pretend
 * display. */
#ifndef BIRD_STATS_H
#define BIRD_STATS_H
#include <pthread.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <time.h>
#include "bird-stats-choice.h"

#define u8 uint8_t
#define u32 uint32_t
#define rectangle bird_stats_rectangle
static void bird_stats_rectangle(int x, int y, int w, int h, uint32_t colour);
#include "bird-label.h"
#undef rectangle
#undef u32
#undef u8

#ifndef BIRD_STATS_ROOT
#define BIRD_STATS_ROOT ""
#endif
#define BIRD_STATS_SYS BIRD_STATS_ROOT "/sys/"

/* The panel: its width, a line's height and the edge around the text. It sits
 * in the top right corner. */
enum { BIRD_STATS_W = 232, BIRD_STATS_LINE = 22, BIRD_STATS_EDGE = 4, BIRD_STATS_LINES = 5 };
#define BIRD_STATS_MAX_H (BIRD_STATS_LINES * BIRD_STATS_LINE + 2 * BIRD_STATS_EDGE)
/* A game's first second holds its start and its first pictures: what is late
 * there says nothing about play. */
#define BIRD_STATS_SETTLED 60
static const int bird_stats_rows[BIRD_STATS_LEVELS] = { 0, 1, 3, 5 };

/* What one second's reading holds. -1: unknown. */
struct bird_stats_reading
{
   int fps, slowest_ms, cpu_mhz, gpu_mhz, heat_c, free_mb, battery, centivolts;
   unsigned late;
   bool late_now;
};

static struct bird_stats
{
   /* Counted by the thread that draws the game, taken by the other. */
   unsigned pictures, late, longest_us;
   unsigned repeats;           /* refreshes the game itself asked to pass without a new picture */
   unsigned flips;             /* since the panel appeared, up to BIRD_STATS_SETTLED */
   unsigned sequence;          /* of the last page flip */
   int64_t flipped;            /* its time; 0: nothing to compare with */

   int level;                  /* 0: off */
   bool read;                  /* the choice has been read */
   bool shared;                /* drawn into the frame's picture: no plane, buffer or map of its own */
   int fd;
   uint32_t crtc, plane, fb, handle, pitch;
   uint16_t *map;
   size_t size;

   pthread_t thread;
   pthread_mutex_t lock;       /* over opening and closing */
   pthread_mutex_t wake_lock;
   pthread_cond_t wake;
   bool running, quit;
} bird_stats = { .fd = -1, .lock = PTHREAD_MUTEX_INITIALIZER, .wake_lock = PTHREAD_MUTEX_INITIALIZER };

/* ---- Counting, on the thread that draws the game ---- */

/* A new picture from the game, not one shown again. */
static inline void bird_stats_picture(bool fresh)
{
   if (bird_stats.level && fresh)
      __atomic_add_fetch(&bird_stats.pictures, 1, __ATOMIC_RELAXED);
}

/* The game ran and said its picture stays (30 pictures a second in a 60 Hz
 * game): the refreshes that one takes are not late. */
static inline void bird_stats_repeat(unsigned every)
{
   if (bird_stats.level)
      bird_stats.repeats += every;
}

/* A page flip: the refresh it happened in and its time. every is how often a
 * picture is meant to be shown; 0 when the game is not waiting for the panel
 * (fast forward). A refresh beyond that had no new picture: it is late. A
 * repeat can be asked for before the flip of the picture it repeats is
 * collected, so what this flip doesn't use is left for the next. */
static inline void bird_stats_flip(unsigned sequence, int64_t ns, unsigned every)
{
   int64_t gap;
   if (!bird_stats.level)
      return;
   gap = ns - bird_stats.flipped;
   /* The first flip, or the first after a pause or the lid. */
   if (bird_stats.flipped && gap < 1000000000LL)
   {
      unsigned refreshes = sequence - bird_stats.sequence;
      unsigned due       = every + bird_stats.repeats;
      bird_stats.repeats = due > refreshes ? due - refreshes : 0;
      if (bird_stats.repeats > 2 * every)
         bird_stats.repeats = 2 * every;
      if (every && refreshes > due && refreshes < 120 && bird_stats.flips >= BIRD_STATS_SETTLED)
         __atomic_add_fetch(&bird_stats.late, refreshes - due, __ATOMIC_RELAXED);
      if (gap / 1000 > __atomic_load_n(&bird_stats.longest_us, __ATOMIC_RELAXED))
         __atomic_store_n(&bird_stats.longest_us, (unsigned)(gap / 1000), __ATOMIC_RELAXED);
   }
   else
      bird_stats.repeats = 0;
   if (bird_stats.flips < BIRD_STATS_SETTLED)
      bird_stats.flips++;
   bird_stats.sequence = sequence;
   bird_stats.flipped  = ns;
}

/* ---- Reading and writing the panel, on the other thread ---- */

static long long bird_stats_number(const char *path, const char *key)
{
   char text[1024], *at = text;
   ssize_t n;
   int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
   if (fd < 0)
      return -1;
   n = read(fd, text, sizeof(text) - 1);
   close(fd);
   if (n <= 0)
      return -1;
   text[n] = 0;
   if (key)
   {
      if (!(at = strstr(text, key)))
         return -1;
      at += strlen(key);
   }
   at += strspn(at, " \t");
   return *at >= '0' && *at <= '9' ? strtoll(at, NULL, 10) : -1;
}

/* The battery is behind a slow bus: it is asked every fifth time only. */
static void bird_stats_sample(struct bird_stats_reading *r, int level, unsigned turn)
{
   long long value;
   if (level >= BIRD_STATS_MEDIUM)
   {
      value = bird_stats_number(BIRD_STATS_SYS "devices/system/cpu/cpufreq/policy0/scaling_cur_freq", NULL);
      r->cpu_mhz = value < 0 ? -1 : (int)(value / 1000);
      value = bird_stats_number(BIRD_STATS_SYS "devices/platform/soc/1800000.gpu/devfreq/1800000.gpu/cur_freq", NULL);
      r->gpu_mhz = value < 0 ? -1 : (int)(value / 1000000);
      value = bird_stats_number(BIRD_STATS_SYS "class/thermal/thermal_zone0/temp", NULL);
      r->heat_c = value < 0 ? -1 : (int)((value + 500) / 1000);
      if (turn % 5 == 0)
      {
         r->battery = (int)bird_stats_number(BIRD_STATS_SYS "class/power_supply/battery/capacity", NULL);
         r->centivolts = -1;
         if (level >= BIRD_STATS_LARGE &&
             (value = bird_stats_number(BIRD_STATS_SYS "class/power_supply/battery/voltage_now", NULL)) >= 0)
            r->centivolts = (int)((value + 5000) / 10000);
      }
   }
   if (level >= BIRD_STATS_LARGE)
   {
      value = bird_stats_number(BIRD_STATS_ROOT "/proc/meminfo", "MemAvailable:");
      r->free_mb = value < 0 ? -1 : (int)(value / 1024);
   }
}

static void bird_stats_value(char *out, size_t size, const char *form, int value)
{
   if (value < 0)
      snprintf(out, size, "-");
   else
      snprintf(out, size, form, value);
}

/* The text of each line. */
static void bird_stats_text(const struct bird_stats_reading *r, int level, char lines[BIRD_STATS_LINES][40])
{
   char a[12], b[12];
   int n = 0;
   bird_stats_value(a, sizeof(a), "%d", r->fps);
   snprintf(lines[n++], 40, "%s FPS  %u LATE", a, r->late > 99999 ? 99999 : r->late);
   if (level >= BIRD_STATS_LARGE)
   {
      bird_stats_value(a, sizeof(a), "%d", r->slowest_ms);
      snprintf(lines[n++], 40, "SLOWEST %s MS", a);
   }
   if (level >= BIRD_STATS_MEDIUM)
   {
      bird_stats_value(a, sizeof(a), "%d", r->cpu_mhz);
      bird_stats_value(b, sizeof(b), "%d", r->gpu_mhz);
      snprintf(lines[n++], 40, "CPU %s GPU %s", a, b);
      bird_stats_value(a, sizeof(a), "%d", r->heat_c);
      if (level >= BIRD_STATS_LARGE)
      {
         bird_stats_value(b, sizeof(b), "%d", r->free_mb);
         snprintf(lines[n++], 40, "%s C  MEM %s MB", a, b);
         bird_stats_value(b, sizeof(b), "%d%%", r->battery);
         if (r->centivolts < 0)
            snprintf(lines[n++], 40, "BAT %s", b);
         else
            snprintf(lines[n++], 40, "BAT %s  %d.%02d V", b, r->centivolts / 100, r->centivolts % 100);
      }
      else
      {
         bird_stats_value(b, sizeof(b), "%d%%", r->battery);
         snprintf(lines[n++], 40, "%s C  BAT %s", a, b);
      }
   }
}

/* The panel in memory, copied to the plane whole. Only one thread draws. */
static uint16_t bird_stats_canvas[BIRD_STATS_MAX_H * BIRD_STATS_W];

static void bird_stats_rectangle(int x, int y, int w, int h, uint32_t colour)
{
   uint16_t pixel = bird_frame_pixel(colour, 15);
   int i, j;
   for (j = y; j < y + h && j >= 0 && j < BIRD_STATS_MAX_H; j++)
      for (i = x; i < x + w && i >= 0 && i < BIRD_STATS_W; i++)
         bird_stats_canvas[j * BIRD_STATS_W + i] = pixel;
}

static int bird_stats_height(int level)
{
   return bird_stats_rows[level] * BIRD_STATS_LINE + 2 * BIRD_STATS_EDGE;
}

static void bird_stats_draw(const struct bird_stats_reading *r, int level)
{
   char lines[BIRD_STATS_LINES][40];
   int i, height = bird_stats_height(level);
   uint16_t back = bird_frame_pixel(0, 11);
   for (i = 0; i < height * BIRD_STATS_W; i++)
      bird_stats_canvas[i] = back;
   bird_stats_text(r, level, lines);
   for (i = 0; i < bird_stats_rows[level]; i++)
      label_bytes(2 * BIRD_STATS_EDGE, BIRD_STATS_EDGE + 2 + i * BIRD_STATS_LINE,
            (const uint8_t*)lines[i], (int)strlen(lines[i]), 2, !i && r->late_now ? 0xffd24a : 0xffffff);
}

static void bird_stats_put(int height)
{
   uint16_t *to   = bird_stats.map;
   unsigned pitch = bird_stats.pitch;
   int y;
   if (bird_stats.shared)
   {
      /* The game's thread waits for this only when it gives the frame back. */
      pthread_mutex_lock(&bird_frame_lock);
      pitch = bird_frame.pitch;
      to    = bird_frame.map ? bird_frame.map + (size_t)bird_frame.guest.y * pitch + bird_frame.guest.x : NULL;
   }
   for (y = 0; to && y < height; y++)
      memcpy(to + (size_t)y * pitch, bird_stats_canvas + (size_t)y * BIRD_STATS_W, BIRD_STATS_W * 2);
   if (bird_stats.shared)
      pthread_mutex_unlock(&bird_frame_lock);
}

static int64_t bird_stats_now(void)
{
   struct timespec now;
   clock_gettime(CLOCK_MONOTONIC, &now);
   return now.tv_sec * 1000000000LL + now.tv_nsec;
}

static void *bird_stats_run(void *arg)
{
   struct bird_stats_reading r = { -1, -1, -1, -1, -1, -1, -1, -1, 0, false };
   int level = bird_stats.level;
   int64_t before = 0, now;
   unsigned turn;
   struct timespec until;
   /* Behind everything else: a game that needs the core gets it. */
   setpriority(PRIO_PROCESS, (id_t)syscall(SYS_gettid), 19);
   prctl(PR_SET_NAME, "bird-stats");
   pthread_mutex_lock(&bird_stats.wake_lock);
   for (turn = 0; !bird_stats.quit; turn++)
   {
      unsigned pictures, late, longest;
      pthread_mutex_unlock(&bird_stats.wake_lock);
      now      = bird_stats_now();
      pictures = __atomic_exchange_n(&bird_stats.pictures, 0, __ATOMIC_RELAXED);
      longest  = __atomic_exchange_n(&bird_stats.longest_us, 0, __ATOMIC_RELAXED);
      late     = __atomic_load_n(&bird_stats.late, __ATOMIC_RELAXED);
      /* The first turn has no second behind it. */
      if (before && now > before)
      {
         r.fps        = (int)((pictures * 1000000000LL + (now - before) / 2) / (now - before));
         r.slowest_ms = longest ? (int)((longest + 500) / 1000) : -1;
      }
      r.late_now = late != r.late;
      r.late     = late;
      before     = now;
      bird_stats_sample(&r, level, turn);
      bird_stats_draw(&r, level);
      bird_stats_put(bird_stats_height(level));
      clock_gettime(CLOCK_MONOTONIC, &until);
      until.tv_sec++;
      pthread_mutex_lock(&bird_stats.wake_lock);
      while (!bird_stats.quit &&
             !pthread_cond_timedwait(&bird_stats.wake, &bird_stats.wake_lock, &until));
   }
   pthread_mutex_unlock(&bird_stats.wake_lock);
   return arg;
}

/* ---- The plane ---- */

/* The thread ends, the plane goes dark and everything is given back. */
static void bird_stats_shut(void)
{
   if (bird_stats.running)
   {
      pthread_mutex_lock(&bird_stats.wake_lock);
      bird_stats.quit = true;
      pthread_cond_signal(&bird_stats.wake);
      pthread_mutex_unlock(&bird_stats.wake_lock);
      pthread_join(bird_stats.thread, NULL);
      pthread_cond_destroy(&bird_stats.wake);
      bird_stats.running = false;
   }
   /* The frame draws itself where the text was with the next picture. */
   if (bird_stats.shared)
      memset(&bird_frame.guest, 0, sizeof(bird_frame.guest));
   if (bird_stats.plane && bird_stats.fb)
      drmModeSetPlane(bird_stats.fd, bird_stats.plane, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0);
   if (bird_stats.map)
      munmap(bird_stats.map, bird_stats.size);
   if (bird_stats.fb)
      drmModeRmFB(bird_stats.fd, bird_stats.fb);
   if (bird_stats.handle)
      drmIoctl(bird_stats.fd, DRM_IOCTL_MODE_DESTROY_DUMB,
            &(struct drm_mode_destroy_dumb){ .handle = bird_stats.handle });
   bird_stats.map     = NULL;
   bird_stats.fb      = bird_stats.handle = bird_stats.plane = 0;
   bird_stats.fd      = -1;
   bird_stats.shared  = false;
   bird_stats.flipped = 0;
}

/* A plane of its own, just as big as the text. */
static bool bird_stats_plane(int fd, uint32_t crtc, int x, int y, int height)
{
   struct drm_mode_create_dumb dumb = { .width = BIRD_STATS_W, .height = height, .bpp = 16 };
   struct drm_mode_map_dumb map = {0};
   uint32_t offsets[4] = {0};
   void *pixels;
   if (!(bird_stats.plane = bird_frame_find(fd, crtc, DRM_FORMAT_RGBA4444)) || drmIoctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &dumb))
      return false;
   bird_stats.handle = map.handle = dumb.handle;
   bird_stats.pitch  = dumb.pitch / 2;
   bird_stats.size   = dumb.size;
   if (drmModeAddFB2(fd, BIRD_STATS_W, height, DRM_FORMAT_RGBA4444, (uint32_t[4]){ dumb.handle },
            (uint32_t[4]){ dumb.pitch }, offsets, &bird_stats.fb, 0) ||
         drmIoctl(fd, DRM_IOCTL_MODE_MAP_DUMB, &map) ||
         (pixels = mmap(NULL, bird_stats.size, PROT_READ | PROT_WRITE, MAP_SHARED,
               fd, map.offset)) == MAP_FAILED)
      return false;
   bird_stats.map = (uint16_t*)pixels;
   memset(bird_stats.map, 0, bird_stats.size);
   return !drmModeSetPlane(fd, bird_stats.plane, crtc, bird_stats.fb, 0, x, y, BIRD_STATS_W, height,
         0, 0, (uint32_t)BIRD_STATS_W << 16, (uint32_t)height << 16);
}

static bool bird_stats_open(int fd, uint32_t crtc, int screen_w, int screen_h, bool shared)
{
   int height = bird_stats_height(bird_stats.level);
   int x = screen_w - BIRD_STATS_W - BIRD_STATS_EDGE, y = BIRD_STATS_EDGE;
   pthread_condattr_t clock;
   bird_stats.fd     = fd;
   bird_stats.crtc   = crtc;
   bird_stats.shared = shared;
   if (shared)
   {
      /* Before the thread's first text. The frame's step shows it. */
      if (!bird_frame_ready(fd, crtc, screen_w, screen_h))
         return false;
      bird_frame.guest = (struct bird_box){ x, y, BIRD_STATS_W, height };
   }
   else if (!bird_stats_plane(fd, crtc, x, y, height))
      return false;
   bird_stats.pictures = bird_stats.late = bird_stats.longest_us = bird_stats.flips = 0;
   bird_stats.quit     = false;
   pthread_condattr_init(&clock);
   pthread_condattr_setclock(&clock, CLOCK_MONOTONIC);
   pthread_cond_init(&bird_stats.wake, &clock);
   pthread_condattr_destroy(&clock);
   bird_stats.running = !pthread_create(&bird_stats.thread, NULL, bird_stats_run, NULL);
   if (!bird_stats.running)
      pthread_cond_destroy(&bird_stats.wake);
   return bird_stats.running;
}

/* Before each picture goes to the panel, before the frame's own step, which
 * shows the text where the two share a picture. */
static void bird_stats_step_at(int fd, uint32_t crtc, int screen_w, int screen_h, bool menu,
      const char *content)
{
   bool shared;
   if (!bird_stats.read)
   {
      if (!content || !*content)
         return;
      bird_stats.level = bird_stats_level(content);
      bird_stats.read  = true;
   }
   if (!bird_stats.level || bird_plane_held)
      return;
   shared = bird_frame_read(content);
   pthread_mutex_lock(&bird_stats.lock);
   /* RetroArch's menu draws on the whole panel; a TV has other sizes. */
   if (menu || fd < 0 || screen_w != BIRD_PIP_PANEL_W || screen_h != 480)
      bird_stats_shut();
   else if (bird_stats.fd != fd || bird_stats.crtc != crtc || bird_stats.shared != shared)
   {
      bird_stats_shut();
      if (!bird_stats_open(fd, crtc, screen_w, screen_h, shared))
      {
         fprintf(stderr, "Bird performance display: no plane for it.\n");
         bird_stats_shut();
         bird_stats.level = BIRD_STATS_OFF;
      }
   }
   pthread_mutex_unlock(&bird_stats.lock);
}

/* Also before the display is given back. */
void bird_stats_hide(void)
{
   pthread_mutex_lock(&bird_stats.lock);
   bird_stats_shut();
   pthread_mutex_unlock(&bird_stats.lock);
}

void bird_stats_reload(void)
{
   bird_stats_hide();
   bird_stats.read  = false;
   bird_stats.level = BIRD_STATS_OFF;
}
#endif
