/* Build check against the exact core objects. Each call is one session:
 * check-ngp DIR [wADDR=VAL | RADDR+PAGES=VAL | eADDR=VAL | s | c | f
 *                | pNAME | lNAME | rNAME | xNAME | k]...
 * w and R program flash pages, e expects a byte, s requires a state round
 * trip, c requires a short snapshot to fail, f blocks the final write.
 * p publishes a state, l loads one, r resumes one as the frontend does at
 * startup and x requires that resume to fail. k is a power cut. */
#include <assert.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <unistd.h>
#include <libretro.h>

extern int retro_bird_resume;

uint8_t loadB(uint32_t address);
void storeB(uint32_t address, uint8_t data);

static const char *dir;
static bool env(unsigned cmd, void *data)
{
   if (cmd == RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY || cmd == RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY)
   {
      *(const char**)data = dir;
      return true;
   }
   return cmd == RETRO_ENVIRONMENT_SET_PIXEL_FORMAT;
}
static void video(const void *a, unsigned b, unsigned c, size_t d) { (void)a; (void)b; (void)c; (void)d; }
static void audio(int16_t a, int16_t b) { (void)a; (void)b; }
static size_t batch(const int16_t *a, size_t n) { (void)a; return n; }
static void poll_input(void) { }
static int16_t input(unsigned a, unsigned b, unsigned c, unsigned d) { (void)a; (void)b; (void)c; (void)d; return 0; }

static void program(unsigned address, unsigned value)
{
   storeB(0x202AAA, 0);
   storeB(address, value);
}

int main(int argc, char **argv)
{
   static uint8_t rom[0x200000];
   struct retro_game_info game = {"test.ngp", rom, sizeof(rom), NULL};
   size_t first;
   int i;
   assert(argc > 1);
   dir = argv[1];
   rom[0x1c] = 0x40;
   rom[0x1e] = 0x20;
   memcpy(rom + 0x24, "Flash Check ", 12);
   rom[0x100] = 0x10;
   retro_set_environment(env);
   retro_set_video_refresh(video);
   retro_set_audio_sample(audio);
   retro_set_audio_sample_batch(batch);
   retro_set_input_poll(poll_input);
   retro_set_input_state(input);
   retro_init();
   if (!retro_load_game(&game))
      return 2;
   first = retro_serialize_size();
   for (i = 2; i < argc; i++)
   {
      const char *a = argv[i];
      unsigned x, v, n, j;
      if (*a == 'w' && sscanf(a + 1, "%x=%x", &x, &v) == 2)
         program(x, v);
      else if (*a == 'R' && sscanf(a + 1, "%x+%x=%x", &x, &n, &v) == 3)
         for (j = 0; j < n; j++)
            program(x + j * 256, v);
      else if (*a == 'e' && sscanf(a + 1, "%x=%x", &x, &v) == 2)
      {
         if (loadB(x) != v)
         {
            fprintf(stderr, "%s: read %02x\n", a, loadB(x));
            return 1;
         }
      }
      else if (*a == 's')
      {
         size_t size = retro_serialize_size();
         void *state = malloc(size);
         if (!state || !retro_serialize(state, size) || !retro_unserialize(state, size))
            return 3;
         free(state);
      }
      else if (strchr("plrx", *a))
      {
         static uint8_t state[1 << 20];
         char path[4096];
         size_t size = retro_serialize_size();
         FILE *file;
         snprintf(path, sizeof(path), "%s/%s", dir, a + 1);
         if (!(file = fopen(path, *a == 'p' ? "wb" : "rb")))
            return 6;
         if (*a == 'p')
         {
            if (size > sizeof(state) || !retro_serialize(state, size) || fwrite(state, 1, size, file) != size)
               return 7;
         }
         else
         {
            bool ok;
            size = fread(state, 1, sizeof(state), file);
            retro_bird_resume = *a != 'l';
            ok = retro_unserialize(state, size);
            retro_bird_resume = 0;
            if (ok != (*a != 'x'))
            {
               fprintf(stderr, "%s: loaded %d\n", a, ok);
               return 8;
            }
         }
         fclose(file);
      }
      else if (*a == 'k')
         _exit(0);
      else if (*a == 'c')
      {
         void *state = malloc(first);
         if (!state || retro_serialize(state, first))
            return 4;
         free(state);
      }
      else if (*a == 'f')
      {
         struct rlimit none = {0, 0};
         signal(SIGXFSZ, SIG_IGN);
         if (setrlimit(RLIMIT_FSIZE, &none))
            return 5;
      }
      else
         return 64;
   }
   retro_unload_game();
   retro_deinit();
   return 0;
}
