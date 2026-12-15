/* Exercise the real main-thread handoff with a synthetic core. */
#include <assert.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include "resume-api.h"

typedef int retro_task_t;
typedef struct {
   void *data;
   int size;
   int bytes_read;
} load_task_data_t;

static struct {
   struct { bool notification_show_save_state; } bools;
} settings;
static int notifications, consumed;
static bool accept;
#define config_get_ptr() (&settings)
#define RARCH_ERR(...) ((void)0)
#define msg_hash_to_str(id) "failed"
#define runloop_msg_queue_push(msg, ...) do { assert(*(msg)); notifications++; } while (0)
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
      settings.bools.notification_show_save_state = i != 1;
      request(&next);
      bird_resume_read(&next, i == 0 ? NULL : sample(i == 1 ? 7 : 8),
            NULL, i == 2 ? "cancelled" : NULL);
      assert(bird_resume == BIRD_RESUME_READY && !resume_task);
      bird_resume_apply();
      assert(!resume_data && bird_resume == BIRD_RESUME_FAILED);
      bird_resume_reset();
   }
   assert(consumed == 1 && notifications == 3);
   accept = true;
   request(&next);
   bird_resume_read(&next, sample(8), NULL, NULL);
   bird_resume_apply();
   assert(bird_resume == BIRD_RESUME_IDLE && consumed == 2 && notifications == 3);
   return 0;
}
