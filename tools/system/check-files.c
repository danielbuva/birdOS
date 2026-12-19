/* A small core for check-files.py. Like some real ones it keeps its own save
 * file and also puts that progress in states. Build with -DNAME, -DFILE_NAME
 * and -DLATE, which writes the file on close instead of during play.
 * -DSYSTEM keeps it in the system folder, as Flycast's shared cards are. */
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "libretro.h"

#ifndef SYSTEM
#define SYSTEM 0
#endif

static struct { uint32_t frames, saved, data[254]; } now;
static retro_environment_t env;
static retro_video_refresh_t video;
static retro_input_poll_t poll;
static char path[4096];
static unsigned session;
static uint16_t pixels[160 * 144];

static void put(void)
{
   int fd = open(path, O_WRONLY | O_CREAT, 0600);
   for (unsigned i = 0; i < 254; i++)
      now.data[i] = now.saved;
   if (fd < 0 || write(fd, now.data, sizeof(now.data)) != sizeof(now.data))
      fprintf(stderr, "can't write %s\n", path);
   if (fd >= 0)
      close(fd);
}

void retro_set_environment(retro_environment_t f) { env = f; }
void retro_set_video_refresh(retro_video_refresh_t f) { video = f; }
void retro_set_audio_sample(retro_audio_sample_t f) { (void)f; }
void retro_set_audio_sample_batch(retro_audio_sample_batch_t f) { (void)f; }
void retro_set_input_poll(retro_input_poll_t f) { poll = f; }
void retro_set_input_state(retro_input_state_t f) { (void)f; }
void retro_init(void) {}
void retro_deinit(void) {}
unsigned retro_api_version(void) { return RETRO_API_VERSION; }
void retro_set_controller_port_device(unsigned p, unsigned d) { (void)p; (void)d; }
void retro_reset(void) {}
void retro_get_system_info(struct retro_system_info *i)
{
   memset(i, 0, sizeof(*i));
   i->library_name = NAME;
   i->library_version = "1";
   i->valid_extensions = "tst|zip";
   i->block_extract = true;
   i->need_fullpath = true;
}
void retro_get_system_av_info(struct retro_system_av_info *i)
{
   memset(i, 0, sizeof(*i));
   i->geometry.base_width = i->geometry.max_width = 160;
   i->geometry.base_height = i->geometry.max_height = 144;
   i->timing.fps = 60;
   i->timing.sample_rate = 48000;
}
void retro_run(void)
{
   poll();
   now.frames++;
   /* The player saves once in each session. */
   if (++session == 16)
   {
      now.saved++;
      if (!LATE)
         put();
   }
   video(pixels, 160, 144, 320);
}
size_t retro_serialize_size(void) { return sizeof(now); }
bool retro_serialize(void *p, size_t n) { memcpy(p, &now, sizeof(now)); return n >= sizeof(now); }
bool retro_unserialize(const void *p, size_t n)
{
   if (n < sizeof(now))
      return false;
   memcpy(&now, p, sizeof(now));
   if (!LATE)
      put(); /* as DeSmuME does */
   return true;
}
bool retro_load_game(const struct retro_game_info *g)
{
   const char *dir;
   int fd;
   (void)g;
   if (!env(SYSTEM ? RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY :
         RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY, &dir) || !dir)
      return false;
   snprintf(path, sizeof(path), "%s/%s", dir, FILE_NAME);
   for (char *p = path + strlen(dir) + 1; (p = strchr(p, '/')); *p++ = '/')
   {
      *p = '\0';
      mkdir(path, 0700);
   }
   if ((fd = open(path, O_RDONLY)) >= 0)
   {
      if (read(fd, now.data, sizeof(now.data)) == sizeof(now.data))
         now.saved = now.data[0];
      close(fd);
   }
   return true;
}
void retro_unload_game(void) { if (LATE) put(); }
bool retro_load_game_special(unsigned t, const struct retro_game_info *i, size_t n) { (void)t; (void)i; (void)n; return false; }
unsigned retro_get_region(void) { return RETRO_REGION_NTSC; }
void *retro_get_memory_data(unsigned id) { (void)id; return NULL; }
size_t retro_get_memory_size(unsigned id) { (void)id; return 0; }
void retro_cheat_reset(void) {}
void retro_cheat_set(unsigned i, bool e, const char *c) { (void)i; (void)e; (void)c; }
