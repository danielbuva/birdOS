/* Refused captures must never become rewind history.
 * Built in a patched RetroArch tree against the real state_manager.c. */
#include <assert.h>
#include <stdbool.h>
#include <stdlib.h>
static bool no_memory;
static void *test_malloc(size_t size) { return no_memory ? NULL : malloc(size); }
#define malloc test_malloc
#define HAVE_BSV_MOVIE
#include "state_manager.c"
#undef malloc

enum { SIZE = 4096 };
static unsigned char now;
static int restored, restores;
static int rejected, reset, reversed, checkpoints, rollbacks, pauses;
static bool movie;
static int movie_steps;
static enum { WORKS, REFUSES, PARTIAL } capture;

struct bird_record { int battery; };
static struct bird_record before;
struct bird_record *bird_record_capture(void) { checkpoints++; return &before; }
void bird_record_free(struct bird_record *record) { assert(record == &before); }
void bird_record_restore(const struct bird_record *record) { assert(record == &before); }
void bird_autosave_pause(void) { assert(!pauses); pauses++; }
void bird_autosave_resume(void) { assert(pauses); pauses--; }
bool bird_rewind_accept(struct bird_record *record) { assert(record == &before); return true; }
void bird_rewind_rollback(struct bird_record *record) { assert(record == &before); rollbacks++; }
void bird_restore_failed(void) { reset++; }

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
   if (rejected)
   {
      rejected--;
      return false;
   }
   return true;
}

size_t content_get_serialized_size_rewind(void) { return SIZE; }
static core_info_t info;
bool core_info_get_current_core(core_info_t **core) { *core = &info; return true; }
bool core_info_current_supports_rewind(void) { return true; }
bool audio_driver_has_callback(void) { return false; }
void audio_driver_setup_rewind(void) { reversed++; }
void audio_driver_frame_is_reverse(void) {}
void audio_driver_sample(int16_t l, int16_t r) { (void)l; (void)r; }
void audio_driver_sample_rewind(int16_t l, int16_t r) { (void)l; (void)r; }
size_t audio_driver_sample_batch(const int16_t *d, size_t n) { (void)d; return n; }
size_t audio_driver_sample_batch_rewind(const int16_t *d, size_t n) { (void)d; return n; }
void bsv_movie_frame_rewind(void) { assert(movie); movie_steps++; }
bool retroarch_ctl(enum rarch_ctl_state state, void *data)
{
   (void)data;
   return movie && state == RARCH_CTL_BSV_MOVIE_IS_INITED;
}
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
   checkpoints = rollbacks = reset = reversed = rejected = 0;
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

/* Dense changes, a single matching word between differences, and long
 * runs on either side of the 16-bit skip and count limits. */
static void codec(size_t size)
{
   state_manager_t *ring = state_manager_new(size, size * 3);
   uint8_t *patch;
   size_t i, step, encoded;
   assert(ring);
   patch = ring->data;
   for (step = 1; step <= size / 2; step *= 2)
   {
      memset(ring->thisblock, 0, size);
      for (i = step - 1; i < size / 2; i += step)
         ((uint16_t*)ring->thisblock)[i] = 0xabcd;
      memset(ring->nextblock, 0, size);
      encoded = state_manager_raw_compress(ring->thisblock, ring->nextblock, size, patch);
      assert(encoded && encoded <= state_manager_raw_maxsize(size));
      state_manager_raw_decompress(patch, ring->nextblock);
      assert(!memcmp(ring->thisblock, ring->nextblock, size));
   }
   state_manager_free(ring);
   free(ring);
}

/* Compare every returned frame to its authored bytes after wrapping,
 * partial pops and new branches. Keep the oracle outside the ring. */
static void ring_test(size_t capacity)
{
   unsigned char frames[160][SIZE];
   state_manager_t *ring = state_manager_new(SIZE, capacity);
   const void *out;
   unsigned n, count = 0;
   assert(ring);
   for (n = 1; n <= 150; n++)
   {
      unsigned i;
      void *in;
      if (n % 13 == 0)
         for (i = 0; count && i < 3; i++)
         {
            assert(state_manager_pop(ring, &out));
            assert(!memcmp(out, frames[--count], SIZE));
         }
      if (count && (n % 7 != 0))
         memcpy(frames[count], frames[count - 1], SIZE);
      else
         memset(frames[count], n, SIZE);
      for (i = n % 3; i < SIZE; i += (n & 1) ? 4 : 127)
         frames[count][i] = n;
      state_manager_push_where(ring, &in);
      memcpy(in, frames[count++], SIZE);
      state_manager_push_do(ring);
      assert(ring->entries && ring->entries <= count);
      if (count != ring->entries)
      {
         memmove(frames, frames + count - ring->entries, ring->entries * SIZE);
         count = ring->entries;
      }
   }
   assert(count >= 2);
   while (count)
   {
      assert(state_manager_pop(ring, &out));
      assert(!memcmp(out, frames[--count], SIZE));
   }
   assert(!ring->entries && !state_manager_pop(ring, &out));
   state_manager_free(ring);
   free(ring);
}

int main(void)
{
   static struct retro_core_t core;
   int how;
   size_t one = state_manager_raw_maxsize(SIZE) + 2 * sizeof(uint32_t);
   assert(!state_manager_new(SIZE, one - 1));
   codec(SIZE);
   codec(512 * 1024);
   ring_test(one);
   ring_test(one + 1);
   ring_test(2 * one - 1);
   ring_test(2 * one);
   ring_test(4 * one + 19);
   ring_test(160000);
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

   /* A refused step anywhere in a hold goes back to its original
    * checkpoint. No reversed audio for an unaccepted frame. */
   begin(WORKS);
   frame(2, WORKS);
   frame(3, WORKS);
   now = 4;
   back(3);
   rejected = 1;
   back(4);
   assert(checkpoints == 1 && rollbacks == 1 && reversed == 1 && !reset && !pauses);
   step(true);
   assert(restores == 3 && !rewind_state.state->has_frame);

   begin(WORKS);
   frame(2, WORKS);
   rejected = 2;
   step(true);
   assert(restores == 2 && rollbacks == 1 && reset == 1 && !reversed && !pauses);
   begin(WORKS);
   frame(2, PARTIAL);
   rejected = 1;
   step(true);
   assert(restores == 1 && rollbacks == 1 && reset == 1 && !reversed && !pauses);
   /* A recording may truncate its file as it steps back. The second
    * restore must not discard another movie frame or skip over the edit. */
   movie = true;
   begin(WORKS);
   frame(2, WORKS);
   frame(3, WORKS);
   now = 4;
   back(3);
   now = 9;
   rejected = 1;
   back(9);
   assert(movie_steps == 1 && reversed == 1 && checkpoints == 2 && rollbacks == 1);
   assert(!reset && !pauses);
   movie = false;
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
