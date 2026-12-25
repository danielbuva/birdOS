// SPDX-License-Identifier: GPL-3.0-or-later
/* Go back to any second (docs/GO_BACK.md), without RetroArch: every moment that
 * bird-back.h offers must be the one that was played, byte for byte, with its
 * picture. test-go-back.py runs it with the small core below, which can also
 * misbehave. With a core's library and a game it does the same with those:
 *
 *   gcc -std=gnu11 -O2 -I LIBRETRO_COMMON/include check-back.c -o check-back -lz -ldl -pthread -rdynamic
 *   check-back [CORE.so GAME [SECONDS [SEED]]]
 *
 * -rdynamic lends the core our clock. With BACK_TOY the part for real cores is left out. */
#define _GNU_SOURCE
#include "bird-back.h"
#include <dlfcn.h>
#include <stdarg.h>
#include <stdio.h>

#ifndef LONG
#define LONG 30   /* minutes */
#endif

static struct back b;
static struct { uint32_t frame; uint64_t state, picture; } *truth;
static size_t truths;
static uint32_t seed = 7;
static uint16_t held, avoid;
static int64_t wall = 1000000000;
static unsigned pixel = 2, asked_twice;
static int64_t spent, spent_most;

static uint32_t any(uint32_t n)
{
   seed ^= seed << 13;
   seed ^= seed >> 17;
   seed ^= seed << 5;
   return seed % n;
}

#define CHECK(ok) do { if (!(ok)) { printf("line %d: %s\n", __LINE__, #ok); exit(1); } } while (0)

/* ------------------------------------------------------------ what a core is given */

static uint16_t real_pad(unsigned port) { asked_twice++; return port ? 0 : held; }

static int16_t pads(unsigned port, unsigned device, unsigned idx, unsigned id)
{
   if (port >= BACK_PADS || (device & RETRO_DEVICE_MASK) != RETRO_DEVICE_JOYPAD || idx)
      return 0;
   uint16_t pad = back_pad(&b, port, real_pad);
   return id == RETRO_DEVICE_ID_JOYPAD_MASK ? (int16_t)pad : id < 16 ? pad >> id & 1 : 0;
}

time_t time(time_t *t)
{
   time_t now = b.on ? back_time(&b, wall) : wall;
   if (t)
      *t = now;
   return now;
}

static void video(const void *data, unsigned w, unsigned h, size_t pitch)
{
   back_see(&b, data, w, h, pitch);
}

/* ------------------------------------------------------------ a core of its own */

static struct { uint32_t a, b, frame; int64_t clock; uint8_t ram[60000]; } toy;
static uint8_t toy_battery[8192];
static uint16_t toy_screen[64 * 48];
static uint32_t toy_hidden;     /* what a bad core forgets to save */
static bool toy_bad;

static void toy_run(void)
{
   unsigned i;
   uint16_t pad = pads(0, RETRO_DEVICE_JOYPAD, 0, RETRO_DEVICE_ID_JOYPAD_MASK);
   if (!(toy.frame % 7))
      toy.clock = time(NULL);
   toy.a = toy.a * 1103515245 + 12345 + pad + (uint32_t)toy.clock;
   for (i = 0; i < 40; i++)
      toy.ram[(toy.a >> 8) % sizeof(toy.ram) / 41 * (i + 1)] += toy.a >> (i & 31);
   if (pad & 1 && !(toy.a & 0x3000))
      toy_battery[(toy.a >> 16) % sizeof(toy_battery) * (toy.frame % 4000) / 4000]++;
   toy.a += toy_battery[toy.frame % sizeof(toy_battery)];
   if (toy_bad && toy_hidden++ % 5000 == 4999)
      toy.a ^= toy_hidden;
   toy.frame++;
   /* Else the picture is the one before, now and then for many seconds. */
   if (toy.a & 0x300 && toy.frame / 700 % 5 != 3)
   {
      for (i = 0; i < 64 * 48; i++)
         toy_screen[i] = (uint16_t)(toy.a + i * toy.frame);
      video(toy_screen, 64, 48, 128);
   }
   else
      video(NULL, 64, 48, 128);
}
static bool toy_save(void *data, size_t size) { memcpy(data, &toy, size); return true; }
static bool toy_load(const void *data, size_t size) { memcpy(&toy, data, size); return true; }
static void *toy_memory(unsigned id, size_t *size)
{
   /* Up to the last byte that isn't blank, as one real core counts. */
   *size = id ? 0 : sizeof(toy_battery);
   while (*size && toy_battery[*size - 1] == 0xff)
      --*size;
   return id ? NULL : toy_battery;
}

/* ------------------------------------------------------------ a real one */
#ifndef BACK_TOY

static struct
{
   void (*run)(void);
   size_t (*serialize_size)(void);
   bool (*serialize)(void*, size_t), (*unserialize)(const void*, size_t);
   void *(*get_memory_data)(unsigned);
   size_t (*get_memory_size)(unsigned);
} lib;

static void quiet(enum retro_log_level level, const char *text, ...) { (void)level; (void)text; }
static bool environment(unsigned cmd, void *data)
{
   switch (cmd)
   {
      case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
         pixel = *(enum retro_pixel_format*)data == RETRO_PIXEL_FORMAT_XRGB8888 ? 4 : 2;
         return true;
      case RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
         ((struct retro_log_callback*)data)->log = quiet;
         return true;
      case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
      case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
         *(const char**)data = "/tmp";
         return true;
      case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE:
         *(bool*)data = false;
         return true;
      case RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE:
         if (data)
            *(int*)data = 3;
         return true;
      case RETRO_ENVIRONMENT_GET_CAN_DUPE:
         *(bool*)data = true;
         return true;
      case RETRO_ENVIRONMENT_GET_INPUT_BITMASKS:
         return true;
      default:
         return false;
   }
}
static void nothing(void) {}
static void sample(int16_t l, int16_t r) { (void)l; (void)r; }
static size_t samples(const int16_t *data, size_t frames) { (void)data; return frames; }
static bool real_save(void *data, size_t size) { return lib.serialize(data, size); }
static bool real_load(const void *data, size_t size) { return lib.unserialize(data, size); }
static void *real_memory(unsigned id, size_t *size)
{
   void *p = lib.get_memory_data(id);
   *size = p ? lib.get_memory_size(id) : 0;
   return p;
}

static double real_start(const char *core, const char *game)
{
   struct retro_system_av_info info = { 0 };
   struct retro_system_info name = { 0 };
   struct retro_game_info load = { .path = game };
   void *h = dlopen(core, RTLD_NOW), *rom;
   FILE *f = fopen(game, "rb");
   if (!h || !f)
   {
      printf("can't open %s\n", h ? game : dlerror());
      exit(2);
   }
#define GET(name) *(void**)&lib.name = dlsym(h, "retro_" #name)
#define DO(name) ((__typeof__(&retro_##name))dlsym(h, "retro_" #name))
   GET(run); GET(serialize_size); GET(serialize); GET(unserialize); GET(get_memory_data); GET(get_memory_size);
   DO(set_environment)(environment);
   DO(set_video_refresh)(video);
   DO(set_audio_sample)(sample);
   DO(set_audio_sample_batch)(samples);
   DO(set_input_poll)(nothing);
   DO(set_input_state)(pads);
   DO(init)();
   fseek(f, 0, SEEK_END);
   load.size = ftell(f);
   rewind(f);
   load.data = rom = malloc(load.size + 1);
   if (fread(rom, 1, load.size, f) != load.size || !DO(load_game)(&load))
   {
      printf("SKIP the core doesn't take this game\n");
      exit(77);
   }
   fclose(f);
   DO(get_system_av_info)(&info);
   DO(get_system_info)(&name);
   if (!strcmp(name.library_name, "Gambatte") || !strcmp(name.library_name, "Nestopia"))
      avoid = 1 << RETRO_DEVICE_ID_JOYPAD_X | 1 << RETRO_DEVICE_ID_JOYPAD_Y |
         1 << RETRO_DEVICE_ID_JOYPAD_L | 1 << RETRO_DEVICE_ID_JOYPAD_R;
   return info.timing.fps;
}

#endif

/* ------------------------------------------------------------ the test */

static uint64_t picture_sum(const void *data, unsigned w, unsigned h, size_t pitch)
{
   uint64_t sum = (uint64_t)w << 32 | h;
   unsigned y;
   for (y = 0; data && y < h; y++)
      sum = sum * 31 + back_sum((const uint8_t*)data + y * pitch, (size_t)w * pixel);
   return sum;
}

static uint8_t *scratch;
static void note(void)
{
   CHECK(back_take(&b, scratch));
   truth = realloc(truth, (truths + 1) * sizeof(*truth));
   truth[truths].frame     = b.now;
   truth[truths].state     = back_sum(scratch, b.whole);
   /* 0: the core repeats one from before the last look back. */
   truth[truths++].picture = b.seen ? picture_sum(b.seen, b.seen_w, b.seen_h, b.seen_pitch) : 0;
}

/* Each frame is noted, so all that is offered can be compared. */
static void play(unsigned frames, bool states)
{
   while (frames--)
   {
      if (!any(12))
         held = any(4096) & (any(5) ? ~avoid : 0xffff);
      if (!any(40))
         wall++;
      b.core.run();
      back_frame(&b);
      note();
      if (states && back_due(&b) && any(10))
      {
         int64_t t;
         back_collect(&b, true);        /* here the game is much faster than its clock */
         t = back_ns();
         back_state(&b);
         t = back_ns() - t;
         spent += t;
         if (spent_most < t)
            spent_most = t;
      }
   }
}

/* To a frame where one can look back. A game that no longer reads the pad never lets go
 * of a button that counts frames: there the record has ended. */
static bool settle(void)
{
   unsigned frames = 0;
   while (b.gap || back_counts(&b, b.pad))
   {
      if (frames++ > 60 * 60)
         return false;
      play(1, true);
   }
   return true;
}

static unsigned offered, longest;
/* The moment that is wanted now, waited for as the menu does it. */
static struct back_moment *wait_for(void)
{
   struct back_moment *m;
   int64_t t = back_ns();
   unsigned ms;
   uint64_t sum;
   while (!(m = back_ready(&b)) && b.wanted != b.present)
      back_work(&b, 8000000);
   ms = (back_ns() - t) / 1000000;
   longest = ms > longest ? ms : longest;
   if (m)
   {
      size_t i = 0, last;
      while (i < truths && truth[i].frame != m->frame)
         i++;
      CHECK(i < truths);
      CHECK(back_sum(m->state, b.whole) == truth[i].state);
      /* The picture of a state is the next one the core draws. */
      if (m->picture)
      {
         sum = picture_sum(m->picture, m->w, m->h, (size_t)m->w * pixel);
         for (last = i + 12; i < truths && i < last && truth[i].picture && truth[i].picture != sum; i++) {}
         CHECK(i < truths && i < last);
      }
      else
         CHECK(m->still && i + 1 < truths && truth[i].picture == truth[i + 1].picture);
      offered++;
   }
   return m;
}

static void same_present(uint64_t before)
{
   CHECK(back_take(&b, scratch));
   CHECK(back_sum(scratch, b.whole) == before);
}

static const struct retro_game_geometry shape = { 64, 48, 64, 48, 1.3f };

/* Walk back to the beginning, forth again, then leave. */
static unsigned walk(int by)
{
   uint64_t before;
   unsigned found = offered;
   uint32_t last;
   if (!settle())
      return 0;
   CHECK(back_take(&b, scratch));
   before = back_sum(scratch, b.whole);
   CHECK(back_open(&b, pixel, &shape));
   do
   {
      last = b.wanted;
      back_step(&b, -by);
      CHECK(b.wanted <= last);
      wait_for();
      if (!any(3))
         back_work(&b, 3000000);
   } while (b.wanted < last);
   while (b.wanted != b.present)
   {
      last = b.wanted;
      back_step(&b, any(2) ? by : 1);
      CHECK(b.wanted > last);
      wait_for();
      if (any(2))
         back_step(&b, -1), wait_for(), back_step(&b, 2), wait_for();
   }
   CHECK(back_leave(&b));
   same_present(before);
   b.seen = NULL;
   return offered - found;
}

/* Pick a moment as the menu does: the present first, then the other one. */
static void go(int seconds)
{
   struct back_moment *m;
   uint8_t *there = malloc(b.whole);
   uint32_t old, frame;
   if (!settle())
   {
      free(there);
      return;
   }
   CHECK(back_open(&b, pixel, &shape));
   back_step(&b, -seconds);
   m = wait_for();
   CHECK(m && b.wanted == m->frame);
   memcpy(there, m->state, b.whole);
   frame = m->frame;
   old   = b.present;
   CHECK(back_leave(&b));
   CHECK(back_put(&b, there));
   back_went(&b);
   b.seen = NULL;
   play(100 + any(500), true);
   if (!settle())
   {
      free(there);
      return;
   }
   /* What was given up is still there, up to its last frame. */
   CHECK(back_near(&b, old, -1) == old && back_near(&b, frame, -1) == frame);
   CHECK(back_open(&b, pixel, &shape));
   b.wanted = old;
   m = wait_for();
   CHECK(m && m->frame == old);
   CHECK(back_leave(&b));
   b.seen = NULL;
   free(there);
}

int main(int c, char **v)
{
   struct back_core core = { toy_run, toy_save, toy_load, toy_memory };
   size_t size = sizeof(toy);
   double fps  = 60;
   unsigned i, length = c > 3 ? atoi(v[3]) : 60, found;
   if (c > 4)
      seed = atoi(v[4]) * 2654435761u | 1;
   setvbuf(stdout, NULL, _IOLBF, 0);
#ifndef BACK_TOY
   if (c > 2)
   {
      fps  = real_start(v[1], v[2]);
      core = (struct back_core){ lib.run, real_save, real_load, real_memory };
      for (i = 0; i < 60; i++)
         core.run();
      size = lib.serialize_size();
      if (!size)
      {
         printf("SKIP no states\n");
         return 77;
      }
   }
#endif
   memset(toy_battery, 0xff, sizeof(toy_battery));
   CHECK(back_start(&b, &core, size, fps));
   b.avoid = avoid;
   scratch = malloc(b.whole);
   play(length * b.second, true);
   CHECK(b.count >= length / BACK_EVERY - 2);
   found = walk(1);
   printf("%u moments of %u seconds, all as played\n", found, length);
   if (c <= 2)
      CHECK(found > 100 && !b.states[0].bad);
   else
      for (i = 0; i < b.count; i++)
         if (b.states[i].bad)
            printf("  not offered: after %u s\n", b.states[i].frame / b.second);
   play(3, true);
   walk(3);
   if (c <= 2)
   {
      /* A break: nothing leads over it, both sides stay. */
      play(200, true);
      toy.a ^= 77;
      back_break(&b);
      play(900, true);
      CHECK(walk(1) > 100);
      /* No time for a state, for a while. */
      play(1500, false);
      walk(4);
   }
   for (i = 0; i < (c > 2 ? 2 : 4); i++)
   {
      play(any(900) + (c > 2 ? 400 : 700), true);
      if (c <= 2 || !b.states[b.count - 2].bad)
         go(1 + any(9));
   }
   printf("size %zu, %u states, packed %zu, state %.3f ms, at most %.3f, wait at most %u ms\n", b.whole, b.count,
         b.held / b.count, spent / 1e6 / b.count, spent_most / 1e6, longest);
   if (c <= 2)
   {
      /* A core that forgets something: what isn't exact is not offered. */
      unsigned bad = 0;
      back_stop(&b);
      truths  = 0;
      toy_bad = true;
      CHECK(back_start(&b, &core, size, fps));
      play(120 * 60, true);
      found = walk(1);
      for (i = 0; i < b.count; i++)
         bad += b.states[i].bad;
      CHECK(bad && bad < b.count / 2 && found > 100);
      printf("a bad core: %u of %u stretches refused, %u moments, all as played\n", bad, b.count - 1, found);
      toy_bad = false;
      back_stop(&b);
      truths = 0;
      /* A long session in little room. */
      CHECK(back_start(&b, &core, size, fps));
      play(LONG * 60 * 60, true);
      CHECK(b.held <= BACK_ROOM);
      found = walk(29);
      printf("%u minutes: %zu KB, %u moments, first at %u s\n", LONG, b.held >> 10, found,
            back_near(&b, 0, 1) / b.second);
   }
   back_stop(&b);
   free(scratch);
   free(truth);
   return 0;
}
