/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Keep this song (tools/system/bird-song.h) with a pretend core whose sound is a
 * number that goes up by one each frame. test-bird-recap.py builds and runs it. */
#define main recap_main
#include "recap-host.c"
#undef main
#include <pthread.h>
#include <zlib.h>
#define BIRD_SONG_WORD "card/keep-song"
#define BIRD_SONG_LISTEN "card/LISTEN"
#define RARCH_ERR RARCH_LOG
#define RETRO_DEVICE_ID_JOYPAD_B 0
#define RETRO_DEVICE_ID_JOYPAD_A 8
#define RETRO_HW_FRAME_BUFFER_VALID ((void*)-1)
enum { RARCH_PATH_CONTENT, RARCH_PATH_CORE };
typedef struct { void *data; const void *data_const; size_t size; } retro_ctx_serialize_info_t;
typedef int16_t (*input)(unsigned, unsigned, unsigned, unsigned);
static struct { struct { void (*retro_set_input_state)(input); } current_core; } runloop;
#define runloop_state_get_ptr() (&runloop)
typedef pthread_t sthread_t;
static sthread_t *sthread_create(void (*run)(void*), void *data)
{
   static pthread_t thread;
   return pthread_create(&thread, NULL, (void*(*)(void*))(void*)run, data) ? NULL : &thread;
}
#define sthread_join(thread) pthread_join(*(thread), NULL)
static const char *paths[2];
#define path_get(which) paths[which]
static const char *path_basename(const char *path)
{
   const char *slash = strrchr(path, '/');
   return slash ? slash + 1 : path;
}
static bool core_info_current_supports_savestate(void) { return true; }
static struct { uint32_t tune, pad[999]; } core;
static size_t core_serialize_size(void) { return sizeof(core); }
static bool core_serialize(retro_ctx_serialize_info_t *info) { memcpy(info->data, &core, sizeof(core)); return true; }
static bool core_unserialize(retro_ctx_serialize_info_t *info) { memcpy(&core, info->data_const, sizeof(core)); return info->size == sizeof(core); }
static input asked;
static void set_input(input who) { asked = who; }
bool bird_song_on(void);
#include "bird-song.h"

static int songs(void)
{
   static uint16_t screen[160 * 200];
   const uint32_t a = 1 << RETRO_DEVICE_ID_JOYPAD_A, b = 1 << RETRO_DEVICE_ID_JOYPAD_B;
   const void *data = screen;
   size_t pitch = 400;
   unsigned i;
   FILE *f;
   mkdir("run", 0700);
   mkdir("card", 0700);
   paths[0] = "/storage/roms/SNES/Sets/A Game! (USA) [b1].zip";
   paths[1] = "/usr/lib/libretro/snes9x_libretro.so";
   core.tune = 1000;
   CHECK(!bird_song_can() && !bird_song_keep());
   f = fopen("card/keep-song", "w"); fputs("on\n", f); fclose(f);
   CHECK(bird_song_can() && bird_song_keep() && bird_song_keep());
   core.tune = 5;   /* the game went on: the song has the moment */
   bird_song_wait();
   CHECK(!access("card/LISTEN/Game songs/A Game! 1.song", F_OK) && !access("card/LISTEN/Game songs/A Game! 2.song", F_OK));
   CHECK(!access(BIRD_SONG_KEPT, F_OK));
   paths[0] = "/storage/roms/N64/x.z64";     CHECK(!bird_song_can());
   paths[0] = "/storage/roms/SNESX/x.sfc";   CHECK(!bird_song_can());
   paths[0] = "/storage/roms/SNES";          CHECK(!bird_song_can());
   paths[0] = "/storage/roms2/SNES/x.sfc";   CHECK(!bird_song_can());
   paths[0] = "/storage/roms/SNES/(x).sfc";  CHECK(bird_song_can());

   /* Playing. The first two frames belong to the core. */
   setenv("BIRD_SONG", "card/LISTEN/Game songs/A Game! 1.song", 1);
   for (int round = 0; round < 4; round++)
   {
      free(song.state); free(song.packed);
      memset(&song, 0, sizeof(song));
      song.path = getenv("BIRD_SONG");
      asked = NULL;
      runloop.current_core.retro_set_input_state = set_input;
      if (round == 2)
         paths[1] = "/usr/lib/libretro/snes9x2010_libretro.so";
      if (round == 3)
      {
         paths[1] = "/usr/lib/libretro/snes9x_libretro.so";
         f = fopen(song.path, "r+"); fseek(f, -3, SEEK_END); fputc('x', f); fclose(f);
      }
      core.tune = 0;
      CHECK(bird_song_turn(b, 1) && !song.ready);
      CHECK(bird_song_picture(&data, 160, 144, &pitch, 2) && data == screen);
      CHECK(bird_song_turn(b, 2) && song.ready && asked && !asked(0, 1, 0, 0));
      CHECK(song.refused == (round > 1));
      if (round > 1)
      {
         CHECK(bird_song_turn(a, 3) && !bird_song_turn(b, 3));
         continue;
      }
      if (!round)
      {
         CHECK(core.tune == 1000);
         CHECK(bird_song_picture(&data, 160, 144, &pitch, 2) && data == song.frame && pitch == 320);
         data = screen; pitch = 400;
         CHECK(!bird_song_picture(&data, 160, 144, &pitch, 2));
         for (i = 0; i < 100; i++) { core.tune++; CHECK(bird_song_turn(0, 2)); }
         CHECK(core.tune == 1100);
         core.tune++;
         CHECK(bird_song_turn(a, 2) && song.note.loop == 101 && core.tune == 1000 && song.draw);
      }
      /* The end is in the file, so the second round has it as well. */
      for (i = 0; i < 1010; i++) { core.tune++; CHECK(bird_song_turn(0, 2) && core.tune < 1101); }
      CHECK(core.tune == 1000 && song.note.loop == 101);
   }
   puts("songs ok");
   return 0;
}

int main(void) { return songs(); }
