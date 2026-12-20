/* Refused captures must never become rewind history.
 * Built in a patched RetroArch tree against the real state_manager.c. */
#include <assert.h>
#include <stdbool.h>
#include <stdlib.h>
static bool no_memory;
static void *test_malloc(size_t size) { return no_memory ? NULL : malloc(size); }
#define malloc test_malloc
#include "state_manager.c"
#undef malloc

enum { SIZE = 4096 };
static unsigned char now;
static int restored, restores;
static enum { WORKS, REFUSES, PARTIAL } capture;

bool content_serialize_state_rewind(void *buffer, size_t size)
{
   unsigned char *out = buffer;
   assert(size == SIZE);
   if (capture == REFUSES)
      return false;
   memcpy(out, "RASTATE\1", 8);
   memset(out + 8, now, capture == PARTIAL ? 100 : size - 8);
   return capture == WORKS;
}

bool content_deserialize_state(const void *buffer, size_t size)
{
   const unsigned char *in = buffer;
   size_t i;
   assert(size == SIZE && !memcmp(in, "RASTATE\1", 8));
   for (i = 8; i < size; i++)
      assert(in[i] == in[8]);
   restored = in[8];
   restores++;
   return true;
}

size_t content_get_serialized_size_rewind(void) { return SIZE; }
static core_info_t info;
bool core_info_get_current_core(core_info_t **core) { *core = &info; return true; }
bool core_info_current_supports_rewind(void) { return true; }
bool audio_driver_has_callback(void) { return false; }
void audio_driver_setup_rewind(void) {}
void audio_driver_frame_is_reverse(void) {}
void audio_driver_sample(int16_t l, int16_t r) { (void)l; (void)r; }
void audio_driver_sample_rewind(int16_t l, int16_t r) { (void)l; (void)r; }
size_t audio_driver_sample_batch(const int16_t *d, size_t n) { (void)d; return n; }
size_t audio_driver_sample_batch_rewind(const int16_t *d, size_t n) { (void)d; return n; }
bool retroarch_ctl(enum rarch_ctl_state state, void *data) { (void)state; (void)data; return false; }
const char *msg_hash_to_str(enum msg_hash_enums msg) { (void)msg; return ""; }
void RARCH_LOG(const char *fmt, ...) { (void)fmt; }
void RARCH_WARN(const char *fmt, ...) { (void)fmt; }
void RARCH_ERR(const char *fmt, ...) { (void)fmt; }
void runloop_msg_queue_push(const char *msg, size_t len, unsigned prio,
      unsigned duration, bool flush, char *title, enum message_queue_icon icon,
      enum message_queue_category category)
{
   (void)msg; (void)len; (void)prio; (void)duration;
   (void)flush; (void)title; (void)icon; (void)category;
}
#undef strlcpy
size_t strlcpy_retro__(char *to, const char *from, size_t size)
{
   size_t n = strlen(from);
   if (size) { size_t c = n < size ? n : size - 1; memcpy(to, from, c); to[c] = 0; }
   return n;
}

static struct state_manager_rewind_state rewind_state;

static void step(bool pressed)
{
   static struct retro_core_t core;
   char msg[128];
   unsigned time;
   state_manager_check_rewind(&rewind_state, &core, pressed, 1, false,
         msg, sizeof(msg), &time);
}

static void frame(int value, int how)
{
   now     = value;
   capture = how;
   step(false);
}

static void begin(int how)
{
   static struct retro_core_t core;
   state_manager_event_deinit(&rewind_state, &core);
   memset(&rewind_state, 0, sizeof(rewind_state));
   now      = 1;
   capture  = how;
   restores = 0;
   state_manager_event_init(&rewind_state, 1 << 20);
   assert(rewind_state.state);
   step(false); /* Only arms the hotkey. */
}

static void back(int want)
{
   restored = -1;
   step(true);
   assert(restored == want);
}

int main(void)
{
   static struct retro_core_t core;
   int how;
   for (how = REFUSES; how <= PARTIAL; how++)
   {
      /* A failure after good frames. */
      begin(WORKS);
      frame(2, WORKS);
      frame(3, WORKS);
      frame(4, how);
      frame(5, how);
      back(3); back(2); back(1);

      /* Good frames continue after it. */
      begin(WORKS);
      frame(2, how);
      frame(3, WORKS);
      back(3); back(1);

      /* A failure after a rewind keeps the older history. */
      begin(WORKS);
      frame(2, WORKS);
      frame(3, WORKS);
      back(3);
      frame(4, how);
      back(2); back(1);

      /* The first capture fails. */
      begin(how);
      frame(2, WORKS);
      back(2);
   }
   /* Nothing was ever captured. */
   begin(REFUSES);
   frame(2, REFUSES);
   step(true);
   step(true);
   assert(!restores);

   /* Reset and state load invalidate both the chain of differences and
    * the repeated frame kept for holding the key past its start. */
   begin(WORKS);
   frame(2, WORKS);
   frame(3, WORKS);
   back(3);
   {
      state_manager_t *ring = rewind_state.state;
      state_manager_clear(&rewind_state, &core);
      assert(rewind_state.state == ring && !ring->entries);
      assert(!(rewind_state.flags & STATE_MGR_REWIND_ST_FLAG_FRAME_IS_REVERSED));
   }
   frame(9, PARTIAL);
   step(true);
   assert(restores == 1);
   frame(10, WORKS);
   back(10);
   back(10);
   state_manager_clear(&rewind_state, &core);
   step(true);
   assert(restores == 3);
   restores = 0;

   /* No memory for the history. Init must leave rewind off, not crash. */
   state_manager_event_deinit(&rewind_state, &core);
   memset(&rewind_state, 0, sizeof(rewind_state));
   no_memory = true;
   state_manager_event_init(&rewind_state, 1 << 20);
   assert(!rewind_state.state);
   step(false);
   step(true);
   assert(!restores);
   return 0;
}
