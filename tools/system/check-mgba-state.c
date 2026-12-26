/* Linked to the built core around its real libretro entry points. The flash
 * commands stand in for the guest. Check which battery the frontend would
 * write after a state was loaded, refused or overwritten. */
#undef NDEBUG
#include "src/platform/libretro/libretro.c"
#include <assert.h>

static uint32_t rom[0x40000];

static bool env(unsigned cmd, void *data)
{
   if (cmd == RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY || cmd == RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY)
   {
      *(const char**)data = "/nonexistent";
      return true;
   }
   return cmd == RETRO_ENVIRONMENT_SET_PIXEL_FORMAT;
}
static void video(const void *a, unsigned b, unsigned c, size_t d) { (void)a; (void)b; (void)c; (void)d; }
static void audio(int16_t a, int16_t b) { (void)a; (void)b; }
static size_t batch(const int16_t *a, size_t n) { (void)a; return n; }
static void poll_input(void) { }
static int16_t input(unsigned a, unsigned b, unsigned c, unsigned d) { (void)a; (void)b; (void)c; (void)d; return 0; }

static struct GBASavedata *chip(void) { return &((struct GBA*)core->board)->memory.savedata; }
static void program(unsigned address, int value)
{
   GBASavedataWriteFlash(chip(), 0x5555, 0xAA);
   GBASavedataWriteFlash(chip(), 0x2AAA, 0x55);
   GBASavedataWriteFlash(chip(), 0x5555, 0xA0);
   GBASavedataWriteFlash(chip(), address, value);
}
static int game(void) { return GBASavedataReadFlash(chip(), 0x100); }
static int file(void) { return ((uint8_t*)retro_get_memory_data(RETRO_MEMORY_SAVE_RAM))[0x100]; }
static void run(int frames) { while (frames--) retro_run(); }

static void start(int battery, const char *title)
{
   struct retro_game_info info = {"test.gba", rom, sizeof(rom), NULL};
   unsigned i;
   for (i = 0; i < sizeof(rom) / 4; i++)
      rom[i] = 0xEAFFFFFE; /* branch to itself */
   memcpy((char*)rom + 0xA0, title, 16);
   ((uint8_t*)rom)[0xB2] = 0x96;
   retro_set_environment(env);
   retro_set_video_refresh(video);
   retro_set_audio_sample(audio);
   retro_set_audio_sample_batch(batch);
   retro_set_input_poll(poll_input);
   retro_set_input_state(input);
   retro_init();
   assert(retro_load_game(&info));
   memset(savedata, 0xff, 0x20000);
   ((uint8_t*)savedata)[0x100] = battery;
   run(3);
   GBASavedataForceType(chip(), GBA_SAVEDATA_FLASH1M);
}
static void stop(void) { retro_unload_game(); retro_deinit(); }
static void *snapshot(size_t *size)
{
   void *state = malloc(*size = retro_serialize_size());
   assert(state && retro_serialize(state, *size));
   return state;
}

int main(void)
{
   size_t size, other_size;
   void *old, *other;
   int wait;
   start(0x10, "GAMEONE     AAAA");
   old = snapshot(&size);
   stop();
   start(0x77, "OTHERGAME   BBBB");
   other = snapshot(&other_size);
   stop();

   /* Quit any number of frames after the game saved over a state. */
   for (wait = 0; wait < 20; wait++)
   {
      start(0x10, "GAMEONE     AAAA");
      assert(retro_unserialize(old, size));
      program(0x100, 0x20);
      run(wait);
      /* The chip still reports busy in the frame that programmed it. */
      assert(file() == 0x20 && (!wait || game() == 0x20));
      stop();
   }
   /* An older state alone leaves the newer battery. */
   start(0x50, "GAMEONE     AAAA");
   assert(retro_unserialize(old, size));
   run(60);
   assert(game() == 0x10 && file() == 0x50);
   /* A save over it counts, even if another load follows at once. */
   program(0x100, 0x60);
   assert(retro_unserialize(old, size));
   run(60);
   assert(game() == 0x10 && file() == 0x60);
   stop();
#ifdef BIRD_REST_TAG
   /* With mgba-rest.patch: a build without it reads a new state just like this, up to
    * its own part, and its states are as long as that part. Each opens the other's. */
   {
      struct VFile *vf = VFileFromConstMemory(old, size);
      void *again = malloc(size);
      start(0x50, "GAMEONE     AAAA");
      assert(mCoreLoadStateNamed(core, vf, SAVESTATE_RTC));
      vf->close(vf);
      run(60);
      assert(game() == 0x10);
      program(0x100, 0x60);
      assert(retro_unserialize(old, size - BIRD_REST_SIZE));
      run(60);
      assert(game() == 0x10);
      assert(retro_unserialize(old, size) && retro_serialize(again, size) &&
         !memcmp((char*)again + size - BIRD_REST_SIZE, (char*)old + size - BIRD_REST_SIZE, BIRD_REST_SIZE));
      free(again);
      stop();
   }
#endif
   /* Another game's state changes nothing. */
   start(0x50, "GAMEONE     AAAA");
   assert(!retro_unserialize(other, other_size) && game() == 0x50);
   program(0x200, 1);
   run(30);
   assert(game() == 0x50 && file() == 0x50);
   stop();
   free(old);
   free(other);
   return 0;
}
