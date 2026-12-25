/* Exercise the real main-thread handoff with a synthetic core. */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "resume-api.h"
#include "pair-api.h"

typedef int retro_task_t;
typedef struct {
   void *data;
   int size;
   int bytes_read;
   struct bird_pair *pair;
} load_task_data_t;

typedef struct {
   struct { bool notification_show_save_state; } bools;
   struct { int state_slot; } ints;
} settings_t;
static settings_t config;
static int notifications, consumed;
static unsigned pending_loads;
static bool accept;
static enum bird_pair_result verdict;
static int loaded, restored, kept, resets, free_slot, pairs;
/* Stand in for save.c. Its own checks run the real frontend. */
enum bird_pair_result bird_pair_result(const struct bird_pair *pair) { assert(pair); return verdict; }
void bird_pair_load(const struct bird_pair *pair) { assert(pair && !loaded); loaded = 1; }
static bool no_hold;
bool bird_pair_loaded(const struct bird_pair *pair)
{
   assert(pair && loaded == 1);
   loaded = 2;
   return !no_hold;
}
void bird_pair_free(struct bird_pair *pair) { pairs -= pair != NULL; }
static bool no_copy;
struct bird_record *bird_record_capture(void)
{
   assert(!loaded);
   return no_copy ? NULL : (struct bird_record*)&config;
}
void bird_record_restore(const struct bird_record *record) { assert(record && resets); restored++; }
void bird_record_free(struct bird_record *record) { (void)record; }
static int flagged;
void bird_resume_core(bool loading) { assert(flagged != loading); flagged = loading; }
static void core_reset(void) { resets++; }
int bird_keep_slot(void) { return free_slot; }
static bool pending, later;
bool bird_state_pending(const char *path) { assert(!strcmp(path, "Game.state.auto")); return pending; }
void bird_keep_later(void) { later = true; }
static int already;   /* the slot an earlier start put it in */
int bird_state_refused(const char *path, int slot)
{
   assert(!strcmp(path, "Game.state.auto") && slot == free_slot);
   kept++;
   return already ? already : slot ? abs(slot) : -1;
}
#define config_get_ptr() (&config)
#define configuration_set_int(s, var, value) ((void)(s), (var) = (value))
#define RARCH_ERR(...) ((void)0)
#define RARCH_WARN(...) ((void)0)
#define RARCH_LOG(...) ((void)0)
#define PATH_MAX_LENGTH 4096
#define msg_hash_to_str(id) "failed"
#define runloop_msg_queue_push(msg, ...) do { assert(*(msg)); notifications++; } while (0)
#define HAVE_PIPEWIRE
bool pwire_resumed; /* the sound driver's */
static int films; /* bird-recap.h */
static void bird_recap_ready(bool loaded) { films += loaded; }
#include "bird-resume.h"

static void content_load_state_cb(retro_task_t *task, void *record,
      void *user_data, const char *error)
{
   load_task_data_t *data = record;
   assert(!task && !user_data && !error && !resume_data && !resume_task);
   assert(data->size == 8 && data->bytes_read == 8 && data->data);
   consumed++;
   if (accept)
      bird_resume_reset();
   bird_resume_discard(data);
}

static load_task_data_t *sample(int bytes)
{
   load_task_data_t *data = calloc(1, sizeof(*data));
   assert(data);
   data->data = malloc(8);
   assert(data->data);
   data->size = 8;
   data->bytes_read = bytes;
   return data;
}

static void request(retro_task_t *task)
{
   assert(!bird_resume_waiting() && !resume_data && !resume_task);
   pending_loads++;
   resume_task = task;
   bird_resume = BIRD_RESUME_READING;
   assert(bird_resume_waiting());
}

int main(void)
{
   retro_task_t old = 1, next = 2;
   request(&old);
   bird_resume_reset(); /* cancelled before read */
   request(&next);
   bird_resume_read(&old, sample(8), NULL, NULL);
   assert(resume_task == &next && bird_resume == BIRD_RESUME_READING);
   bird_resume_read(&next, sample(8), NULL, NULL);
   assert(bird_resume_waiting() && !consumed && resume_data);
   bird_resume_reset(); /* cancelled before the first playable frame */
   assert(!consumed && !resume_data && !bird_resume_waiting());

   for (int i = 0; i < 4; i++)
   {
      config.bools.notification_show_save_state = i != 1;
      request(&next);
      bird_resume_read(&next, i == 0 ? NULL : sample(i == 1 ? 7 : 8),
            NULL, i == 2 ? "cancelled" : NULL);
      assert(bird_resume == BIRD_RESUME_READY && !resume_task);
      bird_resume_apply();
      assert(!resume_data && bird_resume == BIRD_RESUME_FAILED);
      bird_resume_reset();
   }
   assert(consumed == 1 && notifications == 3 && !pwire_resumed);
   accept = true;
   request(&next);
   bird_resume_read(&next, sample(8), NULL, NULL);
   bird_resume_apply();
   assert(bird_resume == BIRD_RESUME_IDLE && consumed == 2 && notifications == 3 && pwire_resumed);
   bird_resume_reset();

   /* An automatic state with a battery verdict. */
   for (int i = 0; i < 16; i++)
   {
      bool fits = (verdict = i & 3) <= BIRD_PAIR_OTHER_WRITER;
      int before = consumed;
      accept = i < 8;
      free_slot = i == 12 ? 0 : i & 4 ? 7 : -999;
      config.ints.state_slot = loaded = restored = kept = resets = notifications = 0;
      strcpy(resume_path, "Game.state.auto");
      request(&next);
      bird_resume_read(&next, sample(8), NULL, NULL);
      resume_data->pair = (struct bird_pair*)&old;
      pairs = 1;
      pwire_resumed = false;
      bird_resume_apply();
      assert(!flagged && consumed - before == fits && !pairs && !resume_data);
      assert(pwire_resumed == (fits && accept));
      if (fits && accept)
         assert(loaded == 2 && !kept && !resets && bird_resume == BIRD_RESUME_IDLE);
      else
      {
         assert(kept == 1 && resets == fits && restored == fits);
         /* Quiet here, outside a test build, unless the state is stuck. */
         assert(notifications == !free_slot);
         /* Without a free name the state stays and nothing replaces it. */
         assert(bird_resume == (free_slot ? BIRD_RESUME_IDLE : BIRD_RESUME_FAILED));
         assert(config.ints.state_slot == (free_slot > 0 ? 7 : 0));
      }
      bird_resume_reset();
   }
   /* Its copy is in an earlier slot already. New ones still go on after the newest. */
   free_slot = 7;
   config.ints.state_slot = 6;
   already = 2;
   accept = false;
   strcpy(resume_path, "Game.state.auto");
   request(&next);
   bird_resume_read(&next, sample(8), NULL, NULL);
   resume_data->pair = (struct bird_pair*)&old;
   pairs = 1;
   bird_resume_apply();
   assert(bird_resume == BIRD_RESUME_IDLE && config.ints.state_slot == 6);
   already = 0;
   loaded = 0;
   /* The last session's writer has not run. Only the next one may move it. */
   pending = accept = true;
   verdict = BIRD_PAIR_BATTERY_NEWER;
   kept = 0;
   request(&next);
   bird_resume_read(&next, sample(8), NULL, NULL);
   resume_data->pair = (struct bird_pair*)&old;
   pairs = 1;
   bird_resume_apply();
   assert(later && !kept && !pairs && bird_resume == BIRD_RESUME_IDLE);
   pending = false;
   /* With no rollback copy the core and automatic state stay untouched. */
   no_copy = true;
   verdict = BIRD_PAIR_MATCH;
   loaded = restored = kept = resets = consumed = 0;
   request(&next);
   bird_resume_read(&next, sample(8), NULL, NULL);
   resume_data->pair = (struct bird_pair*)&old;
   pairs = 1;
   bird_resume_apply();
   assert(bird_resume == BIRD_RESUME_FAILED && !resume_data && !pairs);
   assert(!loaded && !restored && !kept && !resets && !consumed);
   /* Acceptance without space for a held cartridge is not a safe load. */
   bird_resume_reset();
   no_copy = false;
   no_hold = accept = true;
   request(&next);
   bird_resume_read(&next, sample(8), NULL, NULL);
   resume_data->pair = (struct bird_pair*)&old;
   pairs = 1;
   bird_resume_apply();
   assert(bird_resume == BIRD_RESUME_FAILED && !resume_data && !pairs);
   assert(loaded == 2 && restored == 1 && !kept && resets == 1 && consumed == 1);
   assert(!pending_loads);
   return 0;
}
