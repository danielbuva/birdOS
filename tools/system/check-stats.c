// SPDX-License-Identifier: GPL-3.0-or-later
/* A pretend display and a pretend /sys for bird-stats.h: which level a game
 * gets, what is counted, what the panel says, which plane it takes beside the
 * frame and that nothing happens when it is off. test-bird-stats.py builds and
 * runs it. With a folder as its argument it also writes the panel at each
 * level there (PPM). */
#include <assert.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static char choices[512], frames[512], root[400];
static int fd_zero;
#define BIRD_FRAME_CHOICES frames
#define BIRD_STATS_CHOICES choices
#include "bird-frame.h"
/* The header joins its paths at build time; here the root is only known now. */
static int open_under_root(const char *path, int flags);
#define open open_under_root
#include "bird-stats.h"
#undef open

static int open_under_root(const char *path, int flags)
{
   char full[900];
   snprintf(full, sizeof(full), "%s%s", root, path);
   return open(full, flags);
}

enum { CRTC = 50, GAME = 31, PRIMARY = 32, LOW = 33, HIGH = 34 };
static struct
{
   unsigned calls;
   uint32_t fb[2], next_fb;   /* what LOW and HIGH show */
   int x, y, w, h;            /* what HIGH was last set to */
   unsigned live;
   bool one_plane;
} fake = { .next_fb = 10 };

int drmSetClientCap(int fd, uint64_t cap, uint64_t value) { fake.calls++; return 0; }
drmModeRes *drmModeGetResources(int fd)
{
   static uint32_t crtc = CRTC;
   static drmModeRes res = { .count_crtcs = 1, .crtcs = &crtc };
   return &res;
}
void drmModeFreeResources(drmModeRes *res) {}
drmModePlaneRes *drmModeGetPlaneResources(int fd)
{
   static uint32_t ids[] = { GAME, PRIMARY, LOW, HIGH };
   static drmModePlaneRes res = { .count_planes = 4, .planes = ids };
   res.count_planes = fake.one_plane ? 3 : 4;
   return &res;
}
void drmModeFreePlaneResources(drmModePlaneRes *res) {}
drmModePlane *drmModeGetPlane(int fd, uint32_t id)
{
   static uint32_t formats[] = { DRM_FORMAT_RGBA4444 };
   static drmModePlane plane;
   plane = (drmModePlane){ .plane_id = id, .possible_crtcs = 1, .formats = formats, .count_formats = 1,
      .fb_id = id == PRIMARY ? 1 : id >= LOW ? fake.fb[id - LOW] : 0 };
   return &plane;
}
void drmModeFreePlane(drmModePlane *plane) {}
static uint64_t values[2];
drmModeObjectProperties *drmModeObjectGetProperties(int fd, uint32_t id, uint32_t type)
{
   static uint32_t props[] = { 1, 2 };
   static drmModeObjectProperties all = { .count_props = 2, .props = props, .prop_values = values };
   values[0] = id == PRIMARY ? DRM_PLANE_TYPE_PRIMARY : DRM_PLANE_TYPE_OVERLAY;
   values[1] = id - GAME;
   return &all;
}
void drmModeFreeObjectProperties(drmModeObjectProperties *all) {}
drmModePropertyRes *drmModeGetProperty(int fd, uint32_t id)
{
   static drmModePropertyRes one;
   one = (drmModePropertyRes){ .prop_id = id };
   strcpy(one.name, id == 1 ? "type" : "zpos");
   return &one;
}
void drmModeFreeProperty(drmModePropertyRes *one) {}
int drmIoctl(int fd, unsigned long request, void *data)
{
   fake.calls++;
   if (request == DRM_IOCTL_MODE_CREATE_DUMB)
   {
      struct drm_mode_create_dumb *dumb = data;
      dumb->handle = 7;
      dumb->pitch = (dumb->width * 2 + 63) & ~63u;
      dumb->size = (uint64_t)dumb->pitch * dumb->height;
      fake.live++;
   }
   else if (request == DRM_IOCTL_MODE_DESTROY_DUMB)
      fake.live--;
   return 0;
}
int drmModeAddFB2(int fd, uint32_t w, uint32_t h, uint32_t format, const uint32_t handles[4],
      const uint32_t pitches[4], const uint32_t offsets[4], uint32_t *fb, uint32_t flags)
{
   assert(format == DRM_FORMAT_RGBA4444);
   *fb = fake.next_fb++;
   return 0;
}
int drmModeRmFB(int fd, uint32_t fb) { return 0; }
int drmModeSetPlane(int fd, uint32_t plane, uint32_t crtc, uint32_t fb, uint32_t flags,
      int32_t x, int32_t y, uint32_t w, uint32_t h,
      uint32_t sx, uint32_t sy, uint32_t sw, uint32_t sh)
{
   fake.calls++;
   assert(plane == LOW || plane == HIGH);
   fake.fb[plane - LOW] = fb;
   if (fb && plane == HIGH)
   {
      assert(x >= 0 && y >= 0 && x + w <= 720 && y + h <= 480);
      fake.x = x, fake.y = y, fake.w = w, fake.h = h;
   }
   return 0;
}

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "line %d: %s\n", __LINE__, #x); exit(1); } } while (0)

static void put(const char *path, const char *text)
{
   char full[900], *at;
   FILE *file;
   snprintf(full, sizeof(full), "%s%s", root, path);
   for (at = full + strlen(root) + 1; (at = strchr(at, '/')); at++)
   {
      *at = 0;
      mkdir(full, 0700);
      *at = '/';
   }
   CHECK((file = fopen(full, "w")));
   fputs(text, file);
   fclose(file);
}

static void write_file(const char *path, const char *text)
{
   FILE *file = fopen(path, "w");
   CHECK(file);
   fputs(text, file);
   fclose(file);
}

static const char *read_file(const char *path)
{
   static char text[2048];
   FILE *file = fopen(path, "r");
   size_t n = file ? fread(text, 1, sizeof(text) - 1, file) : 0;
   text[n] = 0;
   if (file)
      fclose(file);
   return text;
}

static void step(bool menu, int w, int h)
{
   bird_stats_step_at(fd_zero, CRTC, w, h, menu, "/storage/roms/GB/Tetris (World).gb");
}

static void wait_ms(int ms)
{
   nanosleep(&(struct timespec){ ms / 1000, (ms % 1000) * 1000000L }, NULL);
}

int main(int argc, char **argv)
{
   const char *tmp = getenv("TMPDIR"), *game = "/storage/roms/GB/Tetris (World).gb";
   char lines[BIRD_STATS_LINES][40];
   struct bird_stats_reading r;
   int level, i;
   snprintf(root, sizeof(root), "%s/bird-stats-check.%d", tmp ? tmp : "/tmp", (int)getpid());
   CHECK(!mkdir(root, 0700));
   snprintf(choices, sizeof(choices), "%s/perf-look", root);
   snprintf(frames, sizeof(frames), "%s/picture-look", root);
   fd_zero = (open)("/dev/zero", O_RDWR);
   CHECK(fd_zero >= 0);

   /* The narrowest line wins; junk and other games change nothing. */
   CHECK(bird_stats_level(game) == BIRD_STATS_OFF);
   write_file(choices, "small *\njunk\nhuge GB\nmedium GB\nlarge GB/Tetris (World).gb\noff SNES\n");
   CHECK(bird_stats_level(game) == BIRD_STATS_LARGE);
   CHECK(bird_stats_level("/storage/roms/GB/Tetris (World).gb#x.gb") == BIRD_STATS_LARGE);
   CHECK(bird_stats_level("/storage/roms/GB/Alleyway.gb") == BIRD_STATS_MEDIUM);
   CHECK(bird_stats_level("/storage/roms/SNES/a.sfc") == BIRD_STATS_OFF);
   CHECK(bird_stats_level("/storage/roms/MD/a.md") == BIRD_STATS_SMALL);
   CHECK(bird_stats_level("/elsewhere/a.gb") == BIRD_STATS_OFF);

   /* For this game: only its own line changes. For all: "*" and its own go. */
   CHECK(bird_stats_set(game, BIRD_STATS_SMALL, true));
   CHECK(!strcmp(read_file(choices),
         "small *\nmedium GB\noff SNES\nsmall GB/Tetris (World).gb\n"));
   CHECK(bird_stats_set(game, BIRD_STATS_MEDIUM, false));
   CHECK(!strcmp(read_file(choices), "medium GB\noff SNES\nmedium *\n"));
   CHECK(!bird_stats_set(game, BIRD_STATS_LEVELS, true));
   CHECK(!bird_stats_set("/elsewhere/a.gb", 1, true));

   put("/sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq", "1416000\n");
   put("/sys/devices/platform/soc/1800000.gpu/devfreq/1800000.gpu/cur_freq", "600000000\n");
   put("/sys/class/thermal/thermal_zone0/temp", "58400\n");
   put("/sys/class/power_supply/battery/capacity", "64\n");
   put("/sys/class/power_supply/battery/voltage_now", "3823000\n");
   put("/proc/meminfo", "MemTotal: 1000000 kB\nMemAvailable:     421888 kB\n");

   /* Off: one failed open of the choices, nothing else, ever. */
   remove(choices);
   fake.calls = 0;
   for (i = 0; i < 1000; i++)
   {
      step(false, 720, 480);
      bird_stats_picture(true);
      bird_stats_flip(i, 1000000000LL + i * 16666667LL, 1);
   }
   CHECK(!fake.calls && !fake.live && !bird_stats.running);
   CHECK(!bird_stats.pictures && !bird_stats.late && !bird_stats.flipped);

   /* The text of each level, and unknown values. */
   r = (struct bird_stats_reading){ 60, 17, 1416, 600, 58, 412, 64, 382, 3, false };
   bird_stats_text(&r, BIRD_STATS_LARGE, lines);
   CHECK(!strcmp(lines[0], "60 FPS  3 LATE"));
   CHECK(!strcmp(lines[1], "SLOWEST 17 MS"));
   CHECK(!strcmp(lines[2], "CPU 1416 GPU 600"));
   CHECK(!strcmp(lines[3], "58 C  MEM 412 MB"));
   CHECK(!strcmp(lines[4], "BAT 64%  3.82 V"));
   bird_stats_text(&r, BIRD_STATS_MEDIUM, lines);
   CHECK(!strcmp(lines[1], "CPU 1416 GPU 600") && !strcmp(lines[2], "58 C  BAT 64%"));
   r = (struct bird_stats_reading){ -1, -1, -1, -1, -1, -1, -1, -1, 0, false };
   bird_stats_text(&r, BIRD_STATS_LARGE, lines);
   CHECK(!strcmp(lines[0], "- FPS  0 LATE") && !strcmp(lines[4], "BAT -"));

   /* Each level on the pretend display, beside a frame. */
   write_file(frames, "shell off *\n");
   for (level = BIRD_STATS_SMALL; level < BIRD_STATS_LEVELS; level++)
   {
      struct bird_view view = { 40, 24, 640, 432, 720, 480, 160, 144 };
      CHECK(bird_stats_set(game, level, true));
      bird_stats_reload();
      /* The frame was first: it lets go of the high plane and takes the low. */
      if (level == BIRD_STATS_SMALL)
      {
         CHECK(bird_frame_read(game));
         bird_frame_step_at(fd_zero, CRTC, &view, false);
         CHECK(fake.fb[1] && !fake.fb[0]);
      }
      step(false, 720, 480);
      bird_frame_step_at(fd_zero, CRTC, &view, false);
      CHECK(bird_stats.running && bird_stats.plane == HIGH && bird_frame.plane == LOW);
      CHECK(fake.fb[0] && fake.fb[1] && fake.live == 2);
      CHECK(fake.w == BIRD_STATS_W && fake.h == bird_stats_rows[level] * 22 + 8);
      CHECK(fake.x == 720 - BIRD_STATS_W - 4 && fake.y == 4);

      /* 60 refreshes a second, one of them without a new picture twice over. */
      {
         int64_t at = bird_stats_now();
         unsigned sequence = 100;
         for (i = 0; i < 66; i++)
         {
            sequence += i == 20 ? 3 : 1;
            bird_stats_picture(i != 30);
            bird_stats_flip(sequence, at + (int64_t)(sequence - 100) * 16666667LL, 1);
         }
         CHECK(bird_stats.late == 2);
         /* A pause, then fast forward: neither is late. */
         bird_stats_flip(sequence + 600, at + 20000000000LL, 1);
         bird_stats_flip(sequence + 605, at + 20080000000LL, 0);
         CHECK(bird_stats.late == 2);
      }
      wait_ms(1300);
      CHECK(!__atomic_load_n(&bird_stats.pictures, __ATOMIC_RELAXED));
      /* The panel on the plane is the one drawn: something white on it. */
      {
         int white = 0, x, y;
         for (y = 0; y < (int)fake.h; y++)
            for (x = 0; x < BIRD_STATS_W; x++)
               white += (bird_stats.map[(size_t)y * bird_stats.pitch + x] & 15) == 15;
         CHECK(white > 50);
      }
      if (argc > 1)
      {
         char path[900];
         FILE *file;
         int x, y;
         snprintf(path, sizeof(path), "%s/stats-%s.ppm", argv[1], bird_stats_names[level]);
         CHECK((file = fopen(path, "wb")));
         fprintf(file, "P6 %d %d 255\n", BIRD_STATS_W, fake.h);
         for (y = 0; y < (int)fake.h; y++)
            for (x = 0; x < BIRD_STATS_W; x++)
            {
               unsigned p = bird_stats.map[(size_t)y * bird_stats.pitch + x], a = p & 15, c;
               /* Over a mid blue, as a game's sky might be. */
               static const unsigned sky[3] = { 0x80, 0xc0, 0xf8 };
               for (c = 0; c < 3; c++)
                  fputc((p >> (12 - 4 * c) & 15) * 17 + sky[c] * (15 - a) / 15, file);
            }
         fclose(file);
      }

      /* The menu takes the whole panel; a TV gets nothing. Both give the plane
       * back and end the thread. */
      step(true, 720, 480);
      CHECK(!bird_stats.running && !fake.fb[1] && fake.live == 1);
      step(false, 720, 480);
      CHECK(bird_stats.running && fake.fb[1]);
      step(false, 1280, 720);
      CHECK(!bird_stats.running && !fake.fb[1]);
      step(false, 720, 480);
      bird_stats_hide();
      /* Opening closed the frame, which comes back with its next picture. */
      CHECK(!bird_stats.running && !fake.fb[1] && !fake.live);
   }

   /* Changed in the menu: off after the reload, and nothing left behind. */
   CHECK(bird_stats_set(game, BIRD_STATS_OFF, true));
   bird_stats_reload();
   step(false, 720, 480);
   CHECK(!bird_stats.running && !fake.live);

   /* No free plane: it says so once and stays off. */
   bird_frame_close();
   CHECK(!fake.live);
   fake.one_plane = true;
   fake.fb[0] = 99;
   CHECK(bird_stats_set(game, BIRD_STATS_SMALL, true));
   bird_stats_reload();
   step(false, 720, 480);
   CHECK(!bird_stats.running && !bird_stats.level && !fake.live);

   /* What one second costs the other thread. */
   {
      int64_t at;
      r = (struct bird_stats_reading){ 60, 17, 1416, 600, 58, 412, 64, 382, 3, false };
      at = bird_stats_now();
      for (i = 0; i < 2000; i++)
      {
         bird_stats_sample(&r, BIRD_STATS_LARGE, 0);
         bird_stats_draw(&r, BIRD_STATS_LARGE);
      }
      printf("one second's work on this computer: %lld us\n",
            (long long)((bird_stats_now() - at) / 2000 / 1000));
   }
   {
      char command[500];
      snprintf(command, sizeof(command), "rm -rf '%s'", root);
      CHECK(!system(command));
   }
   puts("PASS");
   return 0;
}
