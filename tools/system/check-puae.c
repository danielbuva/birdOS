/* Link to the core's objects. Suppress CPU progress only in this test,
 * with a real request pending. The next request must still restore RAM. */
#define BIRD_DIRECT_CORE
#define main probe_main
#include "core-probe.c"
#undef main
#include <assert.h>

extern int savestate_state;
extern struct zfile *retro_deserialize_file, *savestate_file;
extern bool libretro_runloop_active;

static unsigned stall, calls;
int __real_m68k_go(int, int);
int __wrap_m68k_go(int quit, int resume)
{
   if (!stall)
      return __real_m68k_go(quit, resume);
   assert(savestate_state && retro_deserialize_file && !libretro_runloop_active);
   if (stall == 2)
      savestate_file = retro_deserialize_file; /* reader has claimed it */
   ++calls;
   return 0;
}

static void closed(void)
{
   assert(!savestate_state && !retro_deserialize_file && !savestate_file);
   assert(libretro_runloop_active);
}

static uint8_t *marker(void)
{
   uint8_t *ram = retro_get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
   assert(ram && retro_get_memory_size(RETRO_MEMORY_SYSTEM_RAM) > 0x7200);
   return ram + 0x7180;
}

int main(int argc, char **argv)
{
   assert(argc == 2);
   struct retro_game_info game = {.path = argv[1]};
   provide_defaults = true;
   retro_set_environment(environment);
   retro_set_video_refresh(refresh);
   retro_set_audio_sample(sample);
   retro_set_audio_sample_batch(batch);
   retro_set_input_poll(poll_input);
   retro_set_input_state(input);
   retro_init();
   retro_deinit(); /* user backed out before choosing a game */
   retro_set_environment(environment);
   retro_init();
   assert(retro_load_game(&game));
   struct retro_system_av_info av = {0};
   retro_get_system_av_info(&av);
   for (frame = 0; frame < 200; ++frame)
      run_frame(retro_run);

   size_t size = retro_serialize_size();
   void *state = calloc(1, size);
   const char tag[] = "bird-1234";
   memcpy(marker(), tag, sizeof(tag));
   assert(size && state && retro_serialize(state, size));
   *marker() = 0;
   assert(!retro_unserialize(state, 7));
   assert(!retro_unserialize(state, 80));
   assert(!retro_unserialize(state, size / 2));
   assert(!*marker());
   closed();
   for (unsigned phase = 1; phase <= 2; ++phase)
   {
      *marker() = 0;
      calls = 0;
      stall = phase;
      assert(!retro_unserialize(state, size));
      stall = 0;
      assert(calls == 50 && !*marker());
      closed();
      retro_run();
      assert(memcmp(marker(), tag, sizeof(tag)));
      assert(retro_unserialize(state, size));
      closed();
      assert(!memcmp(marker(), tag, sizeof(tag)));
   }
   free(state);
   retro_unload_game();
   retro_deinit();
   clear_defaults();
   puts("PASS PUAE teardown, pending and claimed timeouts, retry with RAM");
   return 0;
}
