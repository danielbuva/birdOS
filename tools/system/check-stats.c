// SPDX-License-Identifier: GPL-3.0-or-later
/* A pretend display and a pretend /sys for bird-stats.h: which level a game
 * gets, what is counted, what the panel says, that it takes a plane of its own or
 * shares the frame's, as there is one above the game, and that nothing happens
 * when it is off. test-bird-stats.py builds and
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
static int card_fd;
#define BIRD_FRAME_CHOICES frames
#define BIRD_STATS_CHOICES choices
#include "bird-frame.h"
#ifdef EXPECTED_WIDTH
_Static_assert(BIRD_PIP_PANEL_W == EXPECTED_WIDTH, "selected panel");
#endif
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

enum { CRTC = 50, GAME = 31, PRIMARY = 32, ABOVE = 33 };
static struct
{
   unsigned calls;
   uint32_t fb, next_fb;      /* what the plane above the game shows */
   int x, y, w, h;            /* what it was last set to */
   unsigned live, dropped;    /* dropped: a buffer went while it was shown */
   bool refuse;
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
   static uint32_t ids[] = { GAME, PRIMARY, ABOVE };
   static drmModePlaneRes res = { .count_planes = 3, .planes = ids };
   return &res;
}
void drmModeFreePlaneResources(drmModePlaneRes *res) {}
drmModePlane *drmModeGetPlane(int fd, uint32_t id)
{
   static uint32_t formats[] = { DRM_FORMAT_RGBA4444 };
   static drmModePlane plane;
   plane = (drmModePlane){ .plane_id = id, .possible_crtcs = 1, .formats = formats, .count_formats = 1,
      .fb_id = id == PRIMARY ? 1 : id == ABOVE ? fake.fb : 0 };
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
/* As the kernel does: a plane that still shows it goes dark. */
int drmModeRmFB(int fd, uint32_t fb)
{
   if (fake.fb == fb)
      fake.fb = 0, fake.dropped++;
   return 0;
}
int drmModeSetPlane(int fd, uint32_t plane, uint32_t crtc, uint32_t fb, uint32_t flags,
      int32_t x, int32_t y, uint32_t w, uint32_t h,
      uint32_t sx, uint32_t sy, uint32_t sw, uint32_t sh)
{
   fake.calls++;
   assert(plane == ABOVE);
   if (fb && fake.refuse)
      return -1;
   fake.fb = fb;
   if (fb)
   {
      assert(x >= 0 && y >= 0 && x + w <= BIRD_PIP_PANEL_W && y + h <= 480);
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
   bird_stats_step_at(card_fd, CRTC, w, h, menu, "/storage/roms/GB/Tetris (World).gb");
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
   FILE *card = tmpfile();
   CHECK(card && !ftruncate(fileno(card), ((BIRD_PIP_PANEL_W * 2 + 63) & ~63) * 480));
   card_fd = fileno(card);

   /* The narrowest line wins; junk and other games change nothing. */
   CHECK(bird_stats_level(game) == BIRD_STATS_OFF);
   write_file(choices, "small *\njunk\nhuge GB\nmedium GB\nlarge GB/Tetris (World).gb\noff SNES\n");
   CHECK(bird_stats_level(game) == BIRD_STATS_LARGE);
   CHECK(bird_stats_level("/storage/roms/GB/Tetris (World).gb#x.gb") == BIRD_STATS_LARGE);
   CHECK(bird_stats_level("/storage/roms/GB/Alleyway.gb") == BIRD_STATS_MEDIUM);
   CHECK(bird_stats_level("/storage/roms/SNES/a.sfc") == BIRD_STATS_OFF);
   CHECK(bird_stats_level("/storage/roms/MD/a.md") == BIRD_STATS_SMALL);
   CHECK(bird_stats_level("/elsewhere/a.gb") == BIRD_STATS_OFF);

   /* For this game: only its own line changes. For all: "*" and its own go. Junk stays. */
   CHECK(bird_stats_set(game, BIRD_STATS_SMALL, true));
   CHECK(!strcmp(read_file(choices),
         "small *\njunk\nhuge GB\nmedium GB\noff SNES\nsmall GB/Tetris (World).gb\n"));
   CHECK(bird_stats_set(game, BIRD_STATS_MEDIUM, false));
   CHECK(!strcmp(read_file(choices), "junk\nhuge GB\nmedium GB\noff SNES\nmedium *\n"));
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
      step(false, BIRD_PIP_PANEL_W, 480);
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

   /* Each level on the pretend display, alone and in a frame's picture. */
   for (i = 0; i < 2 * (BIRD_STATS_LEVELS - 1); i++)
   {
      struct bird_view view = { 40, 24, BIRD_PIP_PANEL_W - 80, 432, BIRD_PIP_PANEL_W, 480, 160, 144 };
      const bool shared = i >= BIRD_STATS_LEVELS - 1;
      const uint16_t *text;
      unsigned pitch;
      int height;
      level = i % (BIRD_STATS_LEVELS - 1) + 1;
      height = bird_stats_rows[level] * 22 + 8;
      CHECK(bird_stats_set(game, level, true));
      bird_stats_reload();
      bird_frame_close();
      bird_frame.chosen = 0;
      if (shared)
         write_file(frames, "shell off *\n");
      /* The frame may be there first, or come with the same picture. */
      if (shared && level == BIRD_STATS_SMALL)
      {
         CHECK(bird_frame_read(game));
         bird_frame_step_at(card_fd, CRTC, &view, false);
         CHECK(fake.fb);
      }
      step(false, BIRD_PIP_PANEL_W, 480);
      bird_frame_step_at(card_fd, CRTC, &view, false);
      CHECK(bird_stats.running && bird_stats.shared == shared && fake.fb && fake.live == 1);
      if (shared)
         CHECK(!bird_stats.map && fake.w == BIRD_PIP_PANEL_W && fake.h == 480 && fake.fb == bird_frame.fb);
      else
         CHECK(fake.w == BIRD_STATS_W && fake.h == height && fake.x == BIRD_PIP_PANEL_W - BIRD_STATS_W - 4 && fake.y == 4);
      pitch = shared ? bird_frame.pitch : bird_stats.pitch;
      text  = shared ? bird_frame.map + 4 * pitch + BIRD_PIP_PANEL_W - BIRD_STATS_W - 4 : bird_stats.map;

      /* 60 refreshes a second, one of them without a new picture twice over. */
      {
         int64_t at = bird_stats_now();
         unsigned sequence = 100;
         int n;
         /* A game's start is not counted, play is. */
         for (n = 0; n < 126; n++)
         {
            sequence += n == 20 || n == 80 ? 3 : 1;
            bird_stats_picture(n != 90);
            bird_stats_flip(sequence, at + (int64_t)(sequence - 100) * 16666667LL, 1);
         }
         CHECK(bird_stats.late == 2);
         /* A pause, then fast forward: neither is late. */
         bird_stats_flip(sequence + 600, at + 20000000000LL, 1);
         bird_stats_flip(sequence + 605, at + 20080000000LL, 0);
         CHECK(bird_stats.late == 2);
         /* 30 pictures a second and 20: every run between two of them says that
          * the picture stays. That is no late picture, one more refresh is. The
          * word can also come before the flip of the picture that stays. */
         for (n = 0; n < 240; n++)
         {
            int stays = n < 120 ? 1 : 2, early = n % 7 == 3;
            sequence += 1 + stays + (n == 50 || n == 200);
            if (n % 7 != 4)
               bird_stats_repeat(stays);
            if (early)
               bird_stats_repeat(stays);
            bird_stats_flip(sequence, at + 21000000000LL + (int64_t)(sequence - 100) * 16666667LL, 1);
         }
         CHECK(bird_stats.late == 4);
         /* The same pace without the word: the emulator didn't make it. */
         for (n = 0; n < 10; n++)
         {
            sequence += 2;
            bird_stats_flip(sequence, at + 21000000000LL + (int64_t)(sequence - 100) * 16666667LL, 1);
         }
         CHECK(bird_stats.late == 14);
      }
      wait_ms(1300);
      CHECK(!__atomic_load_n(&bird_stats.pictures, __ATOMIC_RELAXED));
      /* The panel on the plane is the one drawn: something white on it. */
      {
         int white = 0, x, y;
         for (y = 0; y < height; y++)
            for (x = 0; x < BIRD_STATS_W; x++)
            {
               CHECK(text[(size_t)y * pitch + x] == bird_stats_canvas[y * BIRD_STATS_W + x]);
               white += (text[(size_t)y * pitch + x] & 15) == 15;
            }
         CHECK(white > 50);
         /* The frame goes on right beside it. */
         if (shared)
            CHECK((bird_frame.map[(size_t)(height + 4) * pitch + BIRD_PIP_PANEL_W - 4] & 15) || height + 4 < BIRD_FRAME_TOP + BIRD_FRAME_FADE);
      }
      if (argc > 1)
      {
         /* The text alone, or the whole panel with the frame around the game. */
         const uint16_t *from = shared ? bird_frame.map : text;
         int w = shared ? BIRD_PIP_PANEL_W : BIRD_STATS_W, h = shared ? 480 : height, x, y;
         char path[900];
         FILE *file;
         snprintf(path, sizeof(path), "%s/stats-%s%s.ppm", argv[1], shared ? "frame-" : "", bird_stats_names[level]);
         CHECK((file = fopen(path, "wb")));
         fprintf(file, "P6 %d %d 255\n", w, h);
         for (y = 0; y < h; y++)
            for (x = 0; x < w; x++)
            {
               unsigned p = from[(size_t)y * pitch + x], a = p & 15, c;
               /* Over a mid blue, as a game's sky might be. */
               static const unsigned sky[3] = { 0x80, 0xc0, 0xf8 };
               for (c = 0; c < 3; c++)
                  fputc((p >> (12 - 4 * c) & 15) * 17 + sky[c] * (15 - a) / 15, file);
            }
         fclose(file);
      }

      /* The menu takes the whole panel; a TV gets nothing. Both end the thread
       * and take the text away, with the frame if it is there. */
      step(true, BIRD_PIP_PANEL_W, 480);
      bird_frame_step_at(card_fd, CRTC, &view, true);
      CHECK(!bird_stats.running && !fake.fb && fake.live == shared);
      step(false, BIRD_PIP_PANEL_W, 480);
      bird_frame_step_at(card_fd, CRTC, &view, false);
      CHECK(bird_stats.running && fake.fb);
      step(false, 1280, 720);
      CHECK(!bird_stats.running && (shared || !fake.fb));
      /* Off while the frame stays: the frame is whole where the text was. */
      if (shared)
      {
         wait_ms(50);
         bird_frame_step_at(card_fd, CRTC, &view, false);
         CHECK(fake.fb && !bird_frame.guest.w && !memcmp(text, (uint16_t[8]){0}, 16));
      }
      /* Zoomed there is no frame, but the text stays. */
      step(false, BIRD_PIP_PANEL_W, 480);
      bird_frame_step_at(card_fd, CRTC, &view, true);
      CHECK(bird_stats.running && fake.fb && fake.w == BIRD_STATS_W && fake.h == height);
      /* The frame's plane is refused: the text gets its own, or is off. */
      if (shared && level == BIRD_STATS_LARGE)
      {
         fake.refuse = true;
         bird_frame_step_at(card_fd, CRTC, &view, false);
         CHECK(bird_frame.chosen < 0);
         fake.refuse = false;
         CHECK(fake.dropped == 1);
         fake.dropped = 0;
         step(false, BIRD_PIP_PANEL_W, 480);
         CHECK(bird_stats.running && !bird_stats.shared && fake.fb && fake.w == BIRD_STATS_W);
      }
      /* The display is given back, the frame first. */
      bird_frame_close();
      bird_stats_hide();
      CHECK(!bird_stats.running && !fake.fb && !fake.live && !bird_frame.guest.w && !fake.dropped);
   }

   /* Changed in the menu: off after the reload, and nothing left behind. */
   CHECK(bird_stats_set(game, BIRD_STATS_OFF, true));
   bird_stats_reload();
   step(false, BIRD_PIP_PANEL_W, 480);
   CHECK(!bird_stats.running && !fake.live);

   /* No free plane: it says so once and stays off. */
   fake.fb = 99;
   CHECK(bird_stats_set(game, BIRD_STATS_SMALL, true));
   bird_stats_reload();
   step(false, BIRD_PIP_PANEL_W, 480);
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
   fclose(card);
   puts("PASS");
   return 0;
}
