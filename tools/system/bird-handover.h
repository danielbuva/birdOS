/* Saves finished behind the menu (docs/RETURN_PATH.md). Included by save.c.
 *
 * A closing game leaves its automatic state in RAM, in its own claim, and
 * publishes `job` there last. "retroarch --bird-write-save ID" writes the
 * claim to the card later, without a core, display or settings. It may be
 * killed at any point and run again. Whoever owns the claim, the card always
 * holds the old state or the complete new one. */
#include <dirent.h>
#include <signal.h>
#include <sys/file.h>
#include <sys/mman.h>

struct bird_job
{
   char tag[8];
   uint32_t crc;        /* of everything after it */
   uint32_t compress;
   uint32_t keep;       /* move the state it replaces to a slot */
   int32_t slot;
   uint64_t size;       /* of 0.data */
   struct bird_image image;
};

/* The 64-bit writer also takes jobs from the 32-bit frontend. */
typedef char bird_job_layout[sizeof(struct bird_job) == 64 ? 1 : -1];

#define BIRD_JOB_CRC(job) ((uint32_t)crc32_z(0, (const Bytef*)&(job)->compress, \
      sizeof(*(job)) - offsetof(struct bird_job, compress)))

static bool bird_claim_id(const char *id)
{
   return strlen(id) == 32 && strspn(id, "0123456789abcdef") == 32;
}

/* A whole small file, or -1. */
static ssize_t bird_claim_read(const char *claim, const char *name, void *data, size_t room)
{
   char file[96];
   ssize_t n;
   int fd;
   snprintf(file, sizeof(file), "%s/%s", claim, name);
   if ((fd = open(file, O_RDONLY | O_CLOEXEC | O_NOFOLLOW)) < 0)
      return -1;
   n = read(fd, data, room);
   close(fd);
   return n;
}

/* The newest state for this path that only RAM has whole: one still on its way
 * to the card, or with `waiting` false also one the card would not take, which
 * is newer than the file until a later state gets there. */
static bool bird_claim_find(const char *path, char claim[64], bool waiting)
{
   struct timespec newest = {0};
   size_t length = strlen(path);
   bool found    = false;
   DIR *dir      = opendir(BIRD_SAVE_RUN);
   struct dirent *e;
   while (dir && (e = readdir(dir)))
   {
      char name[64], file[96], target[PATH_MAX_LENGTH + 1];
      struct stat st;
      if (strncmp(e->d_name, "unsaved-", 8) || !bird_claim_id(e->d_name + 8))
         continue;
      snprintf(name, sizeof(name), BIRD_SAVE_RUN "/unsaved-%.32s", e->d_name + 8);
      snprintf(file, sizeof(file), "%s/job", name);
      if (lstat(file, &st))
      {
         if (waiting)
            continue;
         snprintf(file, sizeof(file), "%s/superseded", name);
         if (!access(file, F_OK))
            continue;
         /* The writer's `failed`, or the copy kept when saving on exit failed. */
         snprintf(file, sizeof(file), "%s/failed", name);
         if (lstat(file, &st))
         {
            snprintf(file, sizeof(file), "%s/0.data", name);
            if (lstat(file, &st))
               continue;
         }
      }
      snprintf(file, sizeof(file), "%s/0.path", name);
      if (lstat(file, &st))
         continue;
      if ((found && (st.st_mtim.tv_sec < newest.tv_sec ||
                  (st.st_mtim.tv_sec == newest.tv_sec && st.st_mtim.tv_nsec < newest.tv_nsec))))
         continue;
      if (bird_claim_read(name, "0.path", target, sizeof(target)) != (ssize_t)length ||
            memcmp(target, path, length))
         continue;
      newest = st.st_mtim;
      memcpy(claim, name, sizeof(name));
      found  = true;
   }
   if (dir)
      closedir(dir);
   return found;
}

void bird_keep_later(void)
{
   bird_keep_auto = true;
}

bool bird_state_pending(const char *path)
{
   char claim[64];
   return bird_claim_find(path, claim, true);
}

bool bird_state_held(const char *path)
{
   char claim[64];
   return bird_claim_find(path, claim, false);
}

/* No state in RAM, and certainly none on the card: nothing to go on from. */
bool bird_state_none(const char *path)
{
   return !bird_state_held(path) && bird_absent(path);
}

/* Only one process may replace a state at a time. Older bytes must not land
 * on top of newer ones. */
bool bird_state_settle(const char *path)
{
   int i;
   for (i = 0; bird_state_pending(path); i++)
   {
      if (i == 750)
         return false;
      usleep(20000);
   }
   return true;
}

bool bird_record_commit(const char *path, const void *state, size_t size,
      struct bird_record *record, bool compress, bool worker);

/* The state of a closing game. It waits for an earlier one still on its way,
 * and when that takes too long it stays in RAM, where the next start reads it. */
bool bird_state_commit(const char *path, const void *state, size_t size,
      struct bird_record *record, bool compress, bool worker)
{
   bool ok = false;
   if (bird_state_settle(path))
      ok = bird_record_commit(path, state, size, record, compress, worker);
   else if (*bird_pending && bird_record_seal(state, &size, record) &&
         !bird_rescue(0, path, state, size, record->block, record->length, compress))
      RARCH_ERR("[State] Failed to retain a RAM recovery copy.\n");
   bird_early_drop();
   return ok;
}

/* A resume never waits for the writer. An open file outlives the claim. If
 * the claim goes between the two steps, its state is already on the card. */
struct intfstream_internal *bird_state_open(const char *path)
{
   char claim[64], file[96];
   int i;
   for (i = 0; i < 2 && bird_claim_find(path, claim, false); i++)
   {
      intfstream_t *stream;
      snprintf(file, sizeof(file), "%s/0.data", claim);
      if ((stream = intfstream_open_rzip_file(file, RETRO_VFS_FILE_ACCESS_READ)))
      {
         RARCH_LOG("[State] Resuming from the copy in RAM.\n");
         return stream;
      }
   }
   return intfstream_open_rzip_file(path, RETRO_VFS_FILE_ACCESS_READ);
}

/* The state a start could not use goes to a slot. When that was a copy in RAM, the file
 * is an older one or not there, and the next save may replace both: 0 if no slot took it.
 * An earlier start may have put the same copy in a slot below `bound` already.
 * Below 0 the file must stay where it is. */
int bird_state_refused(const char *path, int bound)
{
   char claim[64], file[96], name[PATH_MAX_LENGTH + 4];
   int slot;
   if (!bird_claim_find(path, claim, false))
      return bird_state_keep(path, bound);
   snprintf(file, sizeof(file), "%s/0.data", claim);
   for (slot = bound; --slot > 0;)
   {
      snprintf(name, sizeof(name), "%.*s%d", (int)(strlen(path) - 5), path, slot);
      if (bird_save_same(file, name))
         return slot;
   }
   slot = bird_state_slot(path, file, bound, true, NULL);
   return slot < 0 ? 0 : slot;
}

static bool bird_ram_spare(uint64_t need)
{
   char line[128];
   unsigned long long kib = 0;
   FILE *info = fopen("/proc/meminfo", "r");
   while (info && fgets(line, sizeof(line), info))
      if (sscanf(line, "MemAvailable: %llu", &kib) == 1)
         break;
   if (info)
      fclose(info);
   return kib * 1024 >= need * 2;
}

/* Empty a claim. Without `all`, a battery save (part 1 or later) stays: it is there because the
 * card refused it. An exit whose own save was refused hands no state over, so this is a safeguard. */
static void bird_claim_clear(const char *claim, bool all)
{
   struct dirent *e;
   DIR *dir = opendir(claim);
   while (dir && (e = readdir(dir)))
      if ((*e->d_name != '.' || !strncmp(e->d_name, ".bird-save-", 11)) &&
            (all || *e->d_name < '1' || *e->d_name > '9'))
         unlinkat(dirfd(dir), e->d_name, 0);
   if (dir)
      closedir(dir);
}

/* Some cores write files while they close, and the state names those files, so
 * its record can only follow them. The state itself is final before that. This
 * runs beside the closing: checksum and copy to RAM, which is nearly all of the
 * work. The file has no name until bird_early_name(), so a game that is killed
 * meanwhile leaves nothing behind. */
void bird_state_early(const void *state, size_t size)
{
   enum { STEP = 65536 };   /* read once from memory, then from the cache */
   const uint8_t *p   = (const uint8_t*)state;
   const char *writer = getenv("BIRD_SAVE_WRITER");
   uLong crc          = 0;
   size_t done;
   int fd             = -1;
   if (size < 24 || (size & 7))
      return;
   size -= 8;   /* the record takes the place of the end block */
   if (writer && !strcmp(writer, "1") && *bird_saving && *bird_pending && bird_ram_spare(size))
      fd = open(bird_pending, O_TMPFILE | O_RDWR | O_CLOEXEC, 0600);
   for (done = 0; done < size;)
   {
      size_t n = MIN(size - done, STEP), sent = 0;
      crc      = crc32_z(crc, p + done, n);
      while (fd >= 0 && sent < n)
      {
         ssize_t k = write(fd, p + done + sent, n - sent);
         if (k > 0)
            sent += k;
         else if (k == 0 || errno != EINTR)
         {
            close(fd);
            fd = -1;
         }
      }
      done += n;
   }
   bird_early.state = state;
   bird_early.size  = size;
   bird_early.crc   = crc;
   bird_early.fd    = fd;
}

/* Add the record and give the file its name, in the order of bird_rescue_write(). */
static bool bird_early_name(const char *path, const struct bird_record *record)
{
   char from[48], file[96];
   size_t sent = 0;
   while (sent < record->length)
   {
      ssize_t n = write(bird_early.fd, record->block + sent, record->length - sent);
      if (n > 0)
         sent += n;
      else if (n == 0 || errno != EINTR)
         return false;
   }
   snprintf(file, sizeof(file), "%s/0.path", bird_pending);
   if (!bird_save_buffer(file, path, strlen(path), false) || !bird_claim_date(file))
      return false;
   snprintf(from, sizeof(from), "/proc/self/fd/%d", bird_early.fd);
   snprintf(file, sizeof(file), "%s/0.data", bird_pending);
   return !linkat(AT_FDCWD, from, AT_FDCWD, file, AT_SYMLINK_FOLLOW);
}

static bool bird_handover(const char *path, const void *state, size_t size,
      struct bird_record *record, bool compress, struct screenshot_task_state *thumbnail)
{
   struct bird_job job = {{0}};
   char file[96];
   struct bird_save *save;
   const char *writer = getenv("BIRD_SAVE_WRITER");
   bool early, ok;
   /* bird_saving: only the final exit, whose owner starts the writer. */
   if (!writer || strcmp(writer, "1") || !*bird_saving || !*bird_pending || *path != '/')
      return false;
   snprintf(file, sizeof(file), "%s/0.path", bird_pending);
   if (!access(file, F_OK) || !bird_record_seal(state, &size, record))
      return false;
   early        = bird_early.fd >= 0 && bird_early.state == state && bird_early.size == size;
   memcpy(job.tag, "BIRDJOB1", 8);
   job.compress = compress;
   job.keep     = record->keep;
   job.slot     = record->slot;
   job.size     = (uint64_t)size + record->length;
   if (thumbnail && !bird_thumbnail_describe(thumbnail, path, &job.image))
      return false;
   if (!bird_ram_spare((early ? record->length : job.size) + job.image.size))
      return false;
   ok = early ? bird_early_name(path, record) :
         bird_rescue_write(0, path, state, size, record->block, record->length, false);
   if (ok && job.image.size)
   {
      snprintf(file, sizeof(file), "%s/pixels", bird_pending);
      save = bird_save_begin(file, false);
      ok   = save && bird_thumbnail_pack(thumbnail, &job.image, save->fd);
      ok   = bird_save_end(save, ok, NULL);
   }
   if (ok)
      bird_recap_leave(bird_pending);
   job.crc = BIRD_JOB_CRC(&job);
   snprintf(file, sizeof(file), "%s/job", bird_pending);
   if (ok && bird_save_buffer(file, &job, sizeof(job), false))
      return bird_handed = true;
   bird_claim_clear(bird_pending, false);
   return false;
}

/* Leave the state to a writer. False means the caller must save it. */
bool bird_record_handover(const char *path, const void *state, size_t size,
      struct bird_record *record, bool compress, struct screenshot_task_state *thumbnail)
{
   bool ok = bird_handover(path, state, size, record, compress, thumbnail);
   bird_early_drop();
   return ok;
}

bool bird_save_handed(void)
{
   return bird_handed;
}

int bird_state_keep_copy(const char *path, int slot, const char *note);

/* The writer. No settings, core or driver exists in this process. */
static int bird_job_run(const char *claim)
{
   struct bird_job job;
   char file[96], path[PATH_MAX_LENGTH + 1], stage[PATH_MAX_LENGTH + 32];
   struct bird_save *save;
   struct stat st;
   uint8_t *data = (uint8_t*)MAP_FAILED;
   const struct bird_tail *tail;
   ssize_t n = bird_claim_read(claim, "job", &job, sizeof(job));
   bool ok   = false;
   int fd;
   if (n < 0 && errno == ENOENT)
      return 0;
   if (n != sizeof(job) || memcmp(job.tag, "BIRDJOB1", 8) || job.crc != BIRD_JOB_CRC(&job) ||
         job.size < 24 + sizeof(*tail) || job.size > INT32_MAX)
      goto done;
   n = bird_claim_read(claim, "0.path", path, sizeof(path));
   if (n < 2 || n >= PATH_MAX_LENGTH || *path != '/' || memchr(path, 0, n))
      goto done;
   path[n] = 0;
   snprintf(file, sizeof(file), "%s/0.data", claim);
   if ((fd = open(file, O_RDONLY | O_CLOEXEC | O_NOFOLLOW)) < 0)
      goto done;
   if (!fstat(fd, &st) && (uint64_t)st.st_size == job.size)
      data = (uint8_t*)mmap(NULL, job.size, PROT_READ, MAP_PRIVATE, fd, 0);
   close(fd);
   if (data == MAP_FAILED)
      goto done;
   tail = (const struct bird_tail*)(data + job.size - sizeof(*tail));
   if (memcmp(data, "RASTATE\1", 8) || memcmp(tail->end, "END \0\0\0", 8) ||
         tail->crc != (uint32_t)crc32_z(0, data, job.size - sizeof(*tail)))
      goto done;
   /* A killed writer leaves one unfinished file beside the state. */
   n = bird_claim_read(claim, "stage", stage, sizeof(stage) - 1);
   if (n > 0)
   {
      const char *leaf;
      stage[n] = 0;
      leaf     = strrchr(stage, '/');
      if (leaf && !strncmp(leaf, "/.bird-save-", 12))
         unlink(stage);
   }
   snprintf(file, sizeof(file), "%s/kept", claim);
   if (job.keep && access(file, F_OK))
   {
      /* Without room for the copy the old state stays, and this one in RAM.
       * The copy names its unfinished file where the state's will be. */
      char note[96];
      snprintf(note, sizeof(note), "%s/stage", claim);
      if (lstat(path, &st) ? errno != ENOENT : bird_state_keep_copy(path, job.slot, note) < 0)
         goto done;
      if (!bird_save_buffer(file, "1", 1, false))
         goto done;
   }
   snprintf(file, sizeof(file), "%s/stage", claim);
   save = bird_save_begin(path, job.compress);
   bird_save_note(save, file);
   ok = bird_save_end(save, bird_save_chunk(save, data, job.size), NULL);
   if (ok && job.image.size)
   {
      char note[96];
      void *pixels = MAP_FAILED;
      memcpy(note, file, sizeof(note));
      snprintf(file, sizeof(file), "%s/pixels", claim);
      fd = open(file, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
      if (fd >= 0 && !fstat(fd, &st) && (uint64_t)st.st_size == job.image.size)
         pixels = mmap(NULL, job.image.size, PROT_READ, MAP_PRIVATE, fd, 0);
      if (fd >= 0)
         close(fd);
      if (pixels == MAP_FAILED || !bird_thumbnail_write(path, &job.image, pixels, note))
         fprintf(stderr, "Bird save: no thumbnail for %s\n", path);
   }
   if (ok)
   {
      bird_recap_pass(claim, path, tail->crc);
      /* This claim goes only when no older one can come back. */
      snprintf(file, sizeof(file), "%s/0.path", claim);
      ok = !lstat(file, &st) && bird_claim_supersede(path, &st.st_mtim, NULL);
   }
done:
   if (data != MAP_FAILED)
      munmap(data, job.size);
   if (!ok)
   {
      char failed[96];
      snprintf(file, sizeof(file), "%s/job", claim);
      snprintf(failed, sizeof(failed), "%s/failed", claim);
      rename(file, failed);
      fprintf(stderr, "Bird save incomplete. Check %s before shutting down.\n", claim);
      return 74;
   }
   return 0;
}

int bird_write_save(const char *id)
{
   char claim[64], done[64], file[96];
   struct dirent *e;
   DIR *dir;
   int lock, result;
   if (!strcmp(id, "films"))
      return bird_recap_films();
   if (!bird_claim_id(id))
      return 2;
   signal(SIGTERM, SIG_IGN);
   lock = open(BIRD_SAVE_RUN "/save-writer.lock", O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
   while (lock >= 0 && flock(lock, LOCK_EX))
      if (errno != EINTR)
         return 74;
   if (lock < 0)
      return 74;
   snprintf(claim, sizeof(claim), BIRD_SAVE_RUN "/unsaved-%s", id);
   snprintf(file, sizeof(file), "%s/job", claim);
   if (!access(file, F_OK))
   {
      if ((result = bird_job_run(claim)))
         return result;
      /* One step, so a shutdown check never sees half a claim. */
      snprintf(done, sizeof(done), BIRD_SAVE_RUN "/done-%s", id);
      if (rename(claim, done))
         return 74;
   }
   if ((dir = opendir(BIRD_SAVE_RUN)))
   {
      while ((e = readdir(dir)))
         if (!strncmp(e->d_name, "done-", 5) && bird_claim_id(e->d_name + 5))
         {
            snprintf(done, sizeof(done), BIRD_SAVE_RUN "/done-%.32s", e->d_name + 5);
            bird_claim_clear(done, true);
            rmdir(done);
         }
      closedir(dir);
   }
   return 0;
}
