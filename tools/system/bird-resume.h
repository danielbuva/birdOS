/* Included once by tasks/task_save.c after its task types. */
enum bird_resume_phase bird_resume;
static retro_task_t *resume_task;
static load_task_data_t *resume_data;

static void bird_resume_discard(load_task_data_t *data)
{
   if (data)
   {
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

void bird_resume_apply(void)
{
   load_task_data_t *data = resume_data;
   resume_data = NULL;
   bird_resume = BIRD_RESUME_FAILED;
   if (data)
      content_load_state_cb(NULL, data, NULL, NULL);
   if (bird_resume == BIRD_RESUME_FAILED)
   {
      const char *msg = msg_hash_to_str(MSG_FAILED_TO_LOAD_STATE);
      RARCH_ERR("[State] Resume rejected. Preserving the automatic state.\n");
      if (config_get_ptr()->bools.notification_show_save_state)
         runloop_msg_queue_push(msg, strlen(msg), 1, 60, true, NULL,
               MESSAGE_QUEUE_ICON_DEFAULT, MESSAGE_QUEUE_CATEGORY_ERROR);
   }
}
