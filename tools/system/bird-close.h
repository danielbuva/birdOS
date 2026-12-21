/* A managed foreground writer claims RAM before it can lose data.
 * Only a completed write may release the claim. No card or menu work. */
#include <limits.h>
#ifndef BIRD_SAVE_RUN
#define BIRD_SAVE_RUN "/run/bird"
#endif
static char bird_pending[64], bird_saving[64];
static bool bird_failed, bird_handed;

bool bird_save_start(void)
{
   const char *id = getenv("INVOCATION_ID");
   if (!id)
      return true;
   if (strlen(id) != 32 || strspn(id, "0123456789abcdef") != 32)
      return false;
   snprintf(bird_pending, sizeof(bird_pending), BIRD_SAVE_RUN "/unsaved-%s", id);
   return !mkdir(bird_pending, 0700);
}

/* A large state takes seconds to compress. Tell bird-scope that this
 * process is saving, not stuck, so it does not kill it halfway. */
void bird_save_closing(void)
{
   int fd;
   if (!*bird_pending)
      return;
   snprintf(bird_saving, sizeof(bird_saving), BIRD_SAVE_RUN "/saving-%s", getenv("INVOCATION_ID"));
   fd = open(bird_saving, O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
   if (fd >= 0)
      close(fd);
}

void bird_save_failed(void)
{
   bird_failed = true;
}

bool bird_save_finish(void)
{
   if (*bird_saving)
      unlink(bird_saving);
   /* A handed-over claim now belongs to its writer. */
   if (!*bird_pending || (!bird_failed && (bird_handed || !rmdir(bird_pending))))
      return true;
   fprintf(stderr, "Bird save incomplete. Check %s before shutting down.\n", bird_pending);
   return false;
}

/* Keep an ordinary encoded copy in RAM only on error. The destination
 * is evidence for repair, never authority to overwrite a later save. */
static inline bool bird_rescue_write(unsigned part, const char *path, const void *data,
      size_t length, const void *tail, size_t extra, bool compress)
{
   char file[96];
   struct bird_save *save;
   bool ok;
   if (!*bird_pending)
      return false;
   snprintf(file, sizeof(file), "%s/%u.path", bird_pending, part);
   if (!bird_save_buffer(file, path, strlen(path), false))
      return false;
   snprintf(file, sizeof(file), "%s/%u.data", bird_pending, part);
   save = bird_save_begin(file, compress);
   ok = (!length || bird_save_chunk(save, data, length)) &&
         (!extra || bird_save_chunk(save, tail, extra));
   return bird_save_end(save, ok, NULL);
}

static inline bool bird_rescue(unsigned part, const char *path, const void *data,
      size_t length, const void *tail, size_t extra, bool compress)
{
   char file[96];
   if (!*bird_pending)
      return false;
   /* A second close in one frontend must preserve the first attempt. */
   for (;; part++)
   {
      snprintf(file, sizeof(file), "%s/%u.path", bird_pending, part);
      if (access(file, F_OK))
      {
         if (errno != ENOENT)
            return false;
         break;
      }
      if (part == UINT_MAX)
         return false;
   }
   return bird_rescue_write(part, path, data, length, tail, extra, compress);
}
