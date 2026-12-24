/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Last time (tools/system/bird-recap.h) without RetroArch: its own file
 * functions, a plain file in place of a compressed one, and a clock the test
 * moves. test-bird-recap.py builds and runs it. */
#define BIRD_SAVE_RAW
#include <stdarg.h>
#include "bird-save.h"
#define BIRD_SAVE_RUN "run"
#define BIRD_RECAP_WORD "card/last-time"
#define PATH_MAX_LENGTH 4096
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof(*(a)))
#define RARCH_LOG(...) printf(__VA_ARGS__)
#define RETRO_VFS_FILE_ACCESS_READ 1
typedef int64_t retro_time_t;
typedef FILE rzipstream_t;
#define rzipstream_open(path, mode) fopen(path, "rb")
#define rzipstream_read(file, data, size) ((int64_t)fread(data, 1, size, file))
#define rzipstream_close fclose
#define bird_save_begin(path, compress) bird_save_begin(path, false)
#include "bird-recap.h"

#define CHECK(ok) do { if (!(ok)) { printf("%d: %s\n", __LINE__, #ok); return 1; } } while (0)
static uint32_t wide[2048 * 1024];

static unsigned value(unsigned n) { return (n * 37 + 11) & 0x1f; }

/* Picture n of one colour, as a core with this format hands it over. */
static void take(unsigned n, unsigned w, unsigned h, unsigned bytes, bool rgb1555)
{
   size_t i, pitch = w * bytes + 16;
   uint32_t v = value(n);
   for (i = 0; i < pitch * h / bytes; i++)
      if (bytes == 4)
         wide[i] = v << 19 | v << 11 | v << 3;
      else
         ((uint16_t*)wide)[i] = rgb1555 ? v << 10 | v << 5 | v : v << 11 | v << 6 | v;
   bird_recap_take(wide, w, h, pitch, bytes, rgb1555);
}

/* What the writer does with a claim. */
static void leave(uint32_t state)
{
   mkdir("run/claim", 0700);
   bird_recap_leave("run/claim");
   bird_recap_pass("run/claim", "card/Game.state.auto", state);
   rmdir("run/claim");    /* empty: nothing is left for the save to wait for */
   bird_recap_films();
   recap_ring = NULL;
   recap_from = 0;
   bird_recap_due = BIRD_FILM_EVERY;
}

static bool resume(uint32_t state, int days)
{
   uint8_t data[64] = {0};
   struct timespec when[2] = {{ time(NULL) - days * 86400 - 5, 0 }, { time(NULL) - days * 86400 - 5, 0 }};
   memcpy(data + 48, &state, 4);
   memcpy(data + 56, "END \0\0\0", 8);
   close(open("card/Game.state.auto", O_CREAT | O_WRONLY, 0600));
   utimensat(AT_FDCWD, "card/Game.state.auto", when, 0);
   bird_recap_read("card/Game.state.auto", data, sizeof(data));
   bird_recap_ready(true);
   return bird_recap_on();
}

static int films(void)
{
   unsigned i, wait, shown, w, h;
   const uint16_t *frame;
   retro_time_t now;

   /* Off, damaged and unknown words take no memory and look only once. */
   for (i = 0; i < 3; i++)
   {
      FILE *f = i ? fopen("card/last-time", "w") : NULL;
      if (f) { fputs(i == 1 ? "off\n" : "once\n", f); fclose(f); }
      bird_recap_due = 0;
      take(0, 160, 144, 2, false);
      CHECK(!recap_ring && bird_recap_due == INT_MAX && access(BIRD_RECAP_RING, F_OK));
   }
   FILE *f = fopen("card/last-time", "w"); fputs("on\n", f); fclose(f);
   recap_from = 7;
   leave(8);
   CHECK(access("card/Game.state.auto.film", F_OK));

   /* 60 pictures: the newest 48, each in its own size and format. */
   for (i = 0; i < 60; i++)
      if (i % 3 == 0) take(i, 160, 144, 2, false);
      else if (i % 3 == 1) take(i, 256, 224, 4, false);
      else take(i, 640, 480, 2, true);
   CHECK(bird_recap_due == BIRD_FILM_EVERY && recap_ring->taken == 60);
   CHECK(recap_ring->size[1].w == 182 && recap_ring->size[1].h == 160);
   leave(100);
   CHECK(access(BIRD_RECAP_RING, F_OK));

   /* Not within the week, not for another state, not in the future. */
   CHECK(!resume(100, 6) && recap_from == 100);
   CHECK(!resume(101, 9));
   CHECK(!resume(100, -3));

   /* Buttons held since the menu don't end it. All pictures come, in order. */
   for (w = 160, h = 144; w; h = w == 160 ? 480 : 0, w = w == 160 ? 640 : 0)
   {
      CHECK(resume(100, 8));
      for (now = 1000, shown = 0; bird_recap_on() && now < 20000000; now += wait * 1000 + 1)
         if ((frame = bird_recap_step(now, now < 500000 ? 0x100 : 0, w, h, 2, false, true, &wait)))
         {
            unsigned v = value(12 + shown);
            CHECK(frame[0] == (v << 11 | v << 6 | v) || frame[0] == (v << 11 | v << 6 | v >> 4 << 5 | v));
            CHECK(frame[(size_t)w * h - 1] == 0);  /* the band of the line */
            shown++;
         }
      CHECK(shown == 48 && now > 5900000 && now < 6200000);
      free(recap_frame);
      recap_frame = NULL;
   }

   /* A press ends it at once, and the game waits until it is let go. */
   CHECK(resume(100, 8));
   bird_recap_step(1000, 0, 320, 240, 4, false, false, &wait);
   CHECK(bird_recap_on() && wait <= 8);
   CHECK(!bird_recap_step(9000, 1, 320, 240, 4, false, false, &wait) && bird_recap_on());
   CHECK(!bird_recap_step(900000, 1, 320, 240, 4, false, false, &wait) && bird_recap_on());
   CHECK(!bird_recap_step(904000, 0, 320, 240, 4, false, false, &wait) && !bird_recap_on());
   /* A stuck button holds it for a second. */
   CHECK(resume(100, 8));
   bird_recap_step(1000, 0, 320, 240, 4, false, false, &wait);
   bird_recap_step(9000, 1, 320, 240, 4, false, false, &wait);
   bird_recap_step(1010000, 1, 320, 240, 4, false, false, &wait);
   CHECK(!bird_recap_on());
   /* A state the core refused plays nothing. */
   CHECK(resume(100, 8));
   recap.showing = false;
   bird_recap_read("card/Game.state.auto", "", 0);
   bird_recap_ready(false);
   CHECK(!bird_recap_on() && !recap_film && !recap_from);

   /* A short session keeps the end of the film before it. */
   CHECK(!resume(100, 1));
   for (i = 60; i < 65; i++)
      take(i, 160, 144, 2, false);
   leave(200);
   CHECK(resume(200, 8) && recap_film->taken == 48);
   CHECK((recap_film->pixels[0] & 0x1f) == value(17));
   recap.showing = false;
   /* One that ended before its first picture as well. */
   recap_from = 200;
   leave(300);
   CHECK(resume(300, 8) && recap_film->taken == 48);
   recap.showing = false;
   /* The writer again after a kill, and a session from another state. */
   recap_from = 200;
   leave(300);
   CHECK(resume(300, 8));
   recap.showing = false;
   recap_from = 0;
   take(1, 160, 144, 2, false);
   leave(400);
   CHECK(!resume(400, 8));   /* one picture is no film */

   /* Damage means no film, and never more. */
   for (i = 0; i < 48; i++)
      take(i, 160, 144, 2, false);
   leave(500);
   {
      struct stat st;
      static uint8_t whole[1 << 22];
      size_t n;
      f = fopen("card/Game.state.auto.film", "rb");
      n = fread(whole, 1, sizeof(whole), f);
      fclose(f);
      CHECK(!stat("card/Game.state.auto.film", &st) && (size_t)st.st_size == n);
      for (i = 0; i < 240; i++)
      {
         f = fopen("card/Game.state.auto.film", "wb");
         whole[i % 216] ^= 0xff;
         fwrite(whole, 1, i < 216 ? n : (n * (i - 216) / 24), f);
         whole[i % 216] ^= 0xff;
         fclose(f);
         /* The unused words may differ. A size may too, as long as nothing
          * reads past the end: on the card zlib's checksum tells. */
         CHECK(!resume(500, 8) || (i >= 12 && i < 16) || (i >= 20 && i < 216));
         for (now = 1; bird_recap_on(); now += 200000)
            bird_recap_step(now, 0, 64, 64, 2, false, false, &wait);
      }
   }
   puts("films ok");
   return 0;
}

/* A real film as pictures: recap-host show FILM WIDTH HEIGHT OUT */
static int show(char **arg)
{
   unsigned w = atoi(arg[1]), h = atoi(arg[2]), wait;
   retro_time_t now;
   FILE *f = fopen(arg[0], "rb"), *out = fopen(arg[3], "wb");
   uint32_t state;
   const void *frame;
   fseek(f, 8, SEEK_SET);
   if (fread(&state, 4, 1, f) != 1) return 1;
   fclose(f);
   arg[0][strlen(arg[0]) - 5] = 0;
   recap_film = bird_film_open(arg[0], state);
   bird_recap_ready(true);
   for (now = 1; bird_recap_on(); now += 8000)
      if ((frame = bird_recap_step(now, 0, w, h, 4, false, true, &wait)))
         fwrite(frame, 4, (size_t)w * h, out);
   return fclose(out);
}

int main(int argc, char **argv)
{
   if (argc == 6)
      return show(argv + 2);
   if (argc == 2)      /* what one picture costs: count its instructions */
   {
      unsigned n = atoi(argv[1]);
      take(0, 256, 224, 2, false);
      while (n--)
         bird_recap_take(wide, 256, 224, 528, 2, false);
      return !recap_ring;
   }
   return films();
}
