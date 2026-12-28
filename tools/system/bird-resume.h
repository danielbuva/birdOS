/* Included once by tasks/task_save.c after its task types. */
enum bird_resume_phase bird_resume;
static retro_task_t *resume_task;
static load_task_data_t *resume_data;
static bool bird_resume_applying;
#ifdef HAVE_PIPEWIRE
extern bool pwire_resumed;
#endif
static char resume_path[PATH_MAX_LENGTH]; /* empty for an entry state */

static void bird_resume_discard(load_task_data_t *data)
{
   if (data)
   {
      bird_pair_free(data->pair);
      free(data->data);
      free(data);
   }
}

static void bird_resume_reset(void)
{
   bird_resume_discard(resume_data);
   resume_data = NULL;
   resume_task = NULL;
   bird_resume = BIRD_RESUME_IDLE;
}

/* Called by the main thread, including during shutdown. Never touch a
 * core here. A late callback from another content session owns only its
 * old buffer. A failed read must not turn into permission to overwrite. */
static void bird_resume_read(retro_task_t *task, void *task_data,
      void *user_data, const char *error)
{
   load_task_data_t *data = (load_task_data_t*)task_data;
   (void)user_data;
   pending_loads--;
   if (task != resume_task)
   {
      bird_resume_discard(data);
      return;
   }

   resume_task = NULL;
   if (error || !data || !data->data || data->size <= 0 ||
         data->bytes_read != data->size)
   {
      bird_resume_discard(data);
      data = NULL;
   }
   resume_data = data;
   bird_resume = BIRD_RESUME_READY;
}

/* The completion callback can run while the core is closing. Consume
 * the payload only from a live core iteration after the warmup. */
static void content_load_state_cb(retro_task_t*, void*, void*, const char*);

static void bird_resume_notice(const char *msg)
{
   runloop_msg_queue_push(msg, strlen(msg), 1, 360, true, NULL,
         MESSAGE_QUEUE_ICON_DEFAULT, MESSAGE_QUEUE_CATEGORY_WARNING);
}

/* People who just play shouldn't hear about a recovery that worked. Only
 * our own test builds show it, so any new release name stays quiet. The
 * log has it either way. Read only after a recovery. */
static bool bird_resume_testing(void)
{
   char line[4096], *at;
   FILE *file = fopen("/proc/cmdline", "r");
   bool ok = file && fgets(line, sizeof(line), file);
   if (file)
      fclose(file);
   return ok && (at = strstr(line, " bird_release=")) &&
         (!strncmp(at + 14, "dev-", 4) || !strncmp(at + 14, "source-", 7));
}

/* Play continues from the battery save already in the core. Move the
 * state to a slot first, so this decision happens once. */
static void bird_resume_keep(enum bird_pair_result why)
{
   char msg[160];
   settings_t *settings = config_get_ptr();
   int first, slot;
   if (bird_state_pending(resume_path))
   {
      /* It is still on its way to the card. The save at the end of this
       * session follows it there and moves it to a slot first. */
      bird_keep_later();
      RARCH_WARN("[State] The resume point couldn't be used. It moves to a state slot on exit.\n");
      bird_resume_reset();
      return;
   }
   first = bird_keep_slot();
   slot  = bird_state_refused(resume_path, first);
   if (slot < 0)
      return;
   if (first > 0 && slot >= first)   /* an earlier one is no place to go on from */
      configuration_set_int(settings, settings->ints.state_slot, slot);
   snprintf(msg, sizeof(msg), !slot ? "The resume point couldn't be loaded." : why == BIRD_PAIR_BATTERY_NEWER ?
         "Started from your in-game save. The resume point didn't match and is in state slot %d." :
         "The resume point couldn't be loaded. It is kept in state slot %d.", slot);
   RARCH_WARN("[State] %s\n", msg);
   bird_resume_reset();
   if (!bird_resume_testing())
      return;
   RARCH_LOG("[State] Shown on screen in this test build.\n");
   bird_resume_notice(msg);
}

void bird_resume_apply(void)
{
   load_task_data_t *data = resume_data;
   struct bird_pair *pair = data ? data->pair : NULL;
   enum bird_pair_result why = pair ? bird_pair_result(pair) : BIRD_PAIR_DAMAGED;
   resume_data = NULL;
   bird_resume = BIRD_RESUME_FAILED;
   if (data && !pair)
   {
      content_load_state_cb(NULL, data, NULL, NULL);
      if (bird_resume == BIRD_RESUME_FAILED)
         core_reset();   /* it can change before it refuses */
   }
   else if (data && why <= BIRD_PAIR_OTHER_WRITER)
   {
      /* A chosen slot can hold older bytes than the cartridge on disk.
       * If the core refuses it, reset with the cartridge we started from. */
      struct bird_record *before = bird_record_capture();
      if (!before)
      {
         bird_resume_discard(data);
         goto failed;
      }
      data->pair = NULL;
      bird_pair_load(pair);
      bird_resume_applying = true;
      bird_resume_core(true);
      content_load_state_cb(NULL, data, NULL, NULL);
      bird_resume_core(false);
      bird_resume_applying = false;
      if (bird_resume == BIRD_RESUME_IDLE && !bird_pair_loaded(pair))
      {
         /* The core accepted a private branch, but its cartridge cannot
          * be protected. Leave the source files intact for a retry. */
         core_reset();
         bird_record_restore(before);
         bird_record_free(before);
         bird_pair_free(pair);
         bird_resume = BIRD_RESUME_FAILED;
         goto failed;
      }
      if (bird_resume != BIRD_RESUME_IDLE)
      {
         /* A core can change before it refuses. Start it again with the
          * battery it had, not whatever the refused state left there. */
         core_reset();
         bird_record_restore(before);
         why = BIRD_PAIR_DAMAGED;
      }
      bird_record_free(before);
      bird_pair_free(pair);
   }
   else
      bird_resume_discard(data);
   if (bird_resume == BIRD_RESUME_IDLE)
   {
      RARCH_LOG("[State] Resume applied.\n");
#ifdef HAVE_PIPEWIRE
      pwire_resumed = true; /* how its sound begins: bird-pipewire.patch */
#endif
   }
   if (bird_resume == BIRD_RESUME_FAILED && *resume_path)
      bird_resume_keep(why);
failed:
   bird_recap_ready(bird_resume == BIRD_RESUME_IDLE); /* bird-recap.h */
   if (bird_resume == BIRD_RESUME_FAILED)
   {
      const char *msg = msg_hash_to_str(MSG_FAILED_TO_LOAD_STATE);
      RARCH_ERR("[State] Resume rejected. Preserving the automatic state.\n");
      if (config_get_ptr()->bools.notification_show_save_state)
         bird_resume_notice(msg);
   }
}
