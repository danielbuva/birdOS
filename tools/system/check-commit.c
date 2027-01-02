// SPDX-License-Identifier: GPL-3.0-or-later
/* Three ways a closing state could be lost, each on birdOS's own bird-pair.h,
 * bird-close.h and bird-handover.h, with what tools/save-model/record.c makes
 * up around them. Run in an empty folder. */
#include <assert.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/param.h>
#include <sys/resource.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <zlib.h>


/* A kill, counted in the steps that reach the card or RAM. */
static int *cut;
static void step(void)
{
   if (*cut && !--*cut)
      _exit(77);
}
static ssize_t sim_write(int fd, const void *data, size_t n) { step(); return write(fd, data, n); }
static char game[4096];
static int refuse;   /* this many states the card won't take */
static int sim_rename(const char *a, const char *b)
{
   step();
   if (refuse && !strcmp(b, game))
   {
      refuse--;
      errno = EIO;
      return -1;
   }
   return rename(a, b);
}
static int sim_unlink(const char *a) { step(); return unlink(a); }
static bool refuse_folder;
static int sim_fsync(int fd)
{
   struct stat st;
   step();
   if (refuse_folder && !fstat(fd, &st) && S_ISDIR(st.st_mode))
   {
      errno = EIO;
      return -1;
   }
   return 0;
}
/* The card is exFAT, which keeps 10 ms of a date. */
static int sim_futimens(int fd, const struct timespec at[2])
{
   struct timespec t[2] = { at[0], at[1] };
   t[0].tv_nsec -= t[0].tv_nsec % 10000000;
   t[1].tv_nsec -= t[1].tv_nsec % 10000000;
   return futimens(fd, t);
}
static int sim_usleep(unsigned us) { (void)us; return 0; }   /* nobody else gets a turn */
static bool one_block;
static int sim_fstatvfs(int fd, struct statvfs *fs)
{
   int ret = fstatvfs(fd, fs);
   if (!ret && one_block)
      fs->f_bavail = 1;
   return ret;
}
#define fstatvfs sim_fstatvfs
#define write sim_write
#define rename sim_rename
#define unlink sim_unlink
#define fsync sim_fsync
#define futimens sim_futimens
#define usleep sim_usleep

/* ---- What RetroArch gives them ---- */
#define BIRD_SAVE_RAW
#define BIRD_SAVE_RUN "run"
#define BIRD_RUN "run"
#define PATH_MAX_LENGTH 4096
#define RETRO_VFS_FILE_ACCESS_READ 0
#define RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY 9
#define RETRO_MEMORY_SAVE_RAM 0
#define RARCH_PATH_CONTENT 0
#define RUNLOOP_FLAG_USE_SRAM 1
#define ARRAY_SIZE(a) (sizeof(a) / sizeof(*(a)))
#define RARCH_LOG(...) ((void)0)
#define RARCH_WARN(...) ((void)0)
#define RARCH_ERR(...) ((void)0)
#define msg_hash_to_str(id) ""
#define configuration_set_int(s, var, value) ((void)(s), (var) = (value))
#define runloop_msg_queue_push(msg, ...) ((void)(msg))
#define strlcat(to, from, n) strncat(to, from, (n) - strlen(to) - 1)

enum { RAM_SIZE = 512, STATE_SIZE = 4096 };
static uint8_t ram[RAM_SIZE], machine[STATE_SIZE];   /* the cartridge and the console */
static bool has_battery, ram_in_state;

typedef struct { void *data; size_t size; unsigned id; } retro_ctx_memory_info_t;
struct ram_type { const char *path; int type; };
struct retro_system_info { const char *library_name, *library_version; };
typedef struct {
   struct { bool save_file_compression, savestate_file_compression, block_sram_overwrite, savestate_auto_index, notification_show_save_state; } bools;
   struct { unsigned savestate_max_keep; } uints;
   struct { int state_slot; } ints;
} settings_t;
static settings_t options;
static struct { const char *savefile_dir; unsigned flags; void *lib_handle; } runloop = { "", 1, NULL };
struct string_list { size_t size; struct { char *data; struct { int i; } attr; } elems[1]; };
static struct string_list files, *task_save_files = &files;
static char battery[4096];
#define config_get_ptr() (&options)
#define runloop_state_get_ptr() (&runloop)
#define path_get(what) ""
#define path_basename(path) (path)
#define runloop_environment_cb(...) ((void)0)

static void core_get_system_info(struct retro_system_info *info)
{ info->library_name = "Model"; info->library_version = "1"; }
static bool core_get_memory(retro_ctx_memory_info_t *mem)
{ mem->data = mem->id ? NULL : ram; mem->size = mem->id ? 0 : RAM_SIZE; return true; }
static bool content_get_memory(retro_ctx_memory_info_t *mem, struct ram_type *type, unsigned i)
{ mem->id = 0; type->type = 0; type->path = battery; return i < files.size && core_get_memory(mem); }
static void core_reset(void) { memset(machine, 0, sizeof(machine)); }

static bool read_whole(const char *path, void **data, int64_t *length)
{
   struct stat st;
   int fd = open(path, O_RDONLY);
   *data = NULL;
   if (fd < 0)
      return false;
   assert(!fstat(fd, &st) && (*data = malloc(st.st_size + 1)));
   *length = read(fd, *data, st.st_size);
   close(fd);
   return *length == st.st_size;
}
#define rzipstream_read_file read_whole
#define filestream_read_file read_whole

typedef struct intfstream_internal { char path[PATH_MAX_LENGTH]; } intfstream_t;
static intfstream_t *intfstream_open_rzip_file(const char *path, int mode)
{
   static intfstream_t stream;
   (void)mode;
   snprintf(stream.path, sizeof(stream.path), "%s", path);
   return access(path, F_OK) ? NULL : &stream;
}
/* Any digest does: 64 digits that differ when the bytes do. */
static void sha256_hash(char *out, const uint8_t *data, size_t size)
{
   uint32_t a = (uint32_t)crc32_z(0, data, size), b = (uint32_t)adler32_z(1, data, size);
   snprintf(out, 65, "%08x%08x%08x%08x%08x%08x%08x%08x", a, b, a ^ b, a + b, ~a, ~b, a, b);
}

#include "pair-api.h"
static bool dump_to_file_desperate(const void *data, size_t n, unsigned type)
{ (void)data; (void)n; (void)type; return false; }
struct bird_image { uint32_t size, width, height, pitch, out_width, out_height, format, bgr24; };
struct screenshot_task_state;
static bool bird_thumbnail_describe(struct screenshot_task_state *s, const char *p, struct bird_image *i)
{ (void)s; (void)p; (void)i; return false; }
static bool bird_thumbnail_pack(struct screenshot_task_state *s, struct bird_image *i, int fd)
{ (void)s; (void)i; (void)fd; return false; }
static bool bird_thumbnail_write(const char *p, const struct bird_image *i, const void *d, const char *n)
{ (void)p; (void)i; (void)d; (void)n; return false; }

#include "bird-save.h"
#include "bird-pair.h"
#define bird_recap_leave(claim) ((void)0) /* bird-recap.h, see check-handover.py */
#define bird_recap_pass(claim, path, state) ((void)0)
#define bird_recap_films() 0
#include "bird-handover.h"


static void fill(uint8_t *to, size_t size, uint8_t mark)
{
   for (size_t i = 0; i < size; i++)
      to[i] = mark ? (uint8_t)(mark * 7 + i * 13) : 0;
   to[0] = mark;
}

struct state { char magic[8], tag[4]; uint32_t length; uint8_t body[STATE_SIZE]; char end[8]; };

static struct state *serialize(void)
{
   struct state *s = calloc(1, sizeof(*s));
   memcpy(s->magic, "RASTATE\1", 8);
   memcpy(s->tag, "MEM ", 4);
   s->length = STATE_SIZE;
   memcpy(s->body, machine, STATE_SIZE);
   if (has_battery && ram_in_state)
      memcpy(s->body + 1024, ram, RAM_SIZE);
   memcpy(s->end, "END \0\0\0", 8);
   return s;
}


static char folder[4096];

/* One game session that saves before leaving, in a process of its own. `full`
 * stops the card taking a state, `hand` leaves it to the writer instead. */
static int leave(int n, int mark, int at, bool hand, bool keep)
{
   int status;
   pid_t child = fork();
   assert(child >= 0);
   if (!child)
   {
      struct state *s;
      struct bird_record *record;
      bool ok;
      char id[33];
      snprintf(id, sizeof(id), "%032x", n);
      setenv("INVOCATION_ID", id, 1);
      setenv("BIRD_SAVE_WRITER", hand ? "1" : "0", 1);
      assert(bird_save_start());
      bird_save_closing();
      fill(machine, sizeof(machine), mark);
      s = serialize();
      assert((record = bird_record_capture()));
      record->keep = keep;
      record->slot = 1;
      bird_exit_owns_ram();
      assert(bird_record_publish(record, true));
      *cut = at;
      ok = hand && bird_record_handover(game, s, sizeof(*s), record, false, NULL);
      if (!ok)
         ok = bird_state_commit(game, s, sizeof(*s), record, false, true);
      *cut = 0;
      if (!ok)
         bird_save_failed();
      _exit(bird_save_finish() ? 0 : 74);
   }
   assert(waitpid(child, &status, 0) == child && WIFEXITED(status));
   nanosleep(&(struct timespec){ 0, 20000000 }, NULL);  /* claim times differ */
   return WEXITSTATUS(status);
}

/* A session that saves again and again: a state for each letter, a big one as
 * it closes, which `hand` leaves to the writer. The card refuses the first
 * `refused` of them. cut[1] counts the saves that are over. */
static int play(int n, const char *letters, int refused, int at, bool hand)
{
   int status;
   pid_t child = fork();
   assert(child >= 0);
   cut[1] = 0;
   if (!child)
   {
      char id[33];
      bool ok = false;
      snprintf(id, sizeof(id), "%032x", n);
      setenv("INVOCATION_ID", id, 1);
      setenv("BIRD_SAVE_WRITER", hand ? "1" : "0", 1);
      assert(bird_save_start());
      refuse = refused;
      *cut   = at;
      for (; *letters; letters++, cut[1]++)
      {
         bool closing = *letters < 'a';
         struct state *s;
         struct bird_record *record;
         if (closing)
            bird_save_closing();
         fill(machine, sizeof(machine), *letters | 32);
         s = serialize();
         assert((record = bird_record_capture()));
         assert(bird_record_publish(record, closing));
         ok = closing && bird_record_handover(game, s, sizeof(*s), record, false, NULL);
         if (!ok)
            ok = (closing ? bird_state_commit : bird_record_commit)(game, s, sizeof(*s), record, false, closing);
         assert(ok || refused);
         nanosleep(&(struct timespec){ 0, 2000000 }, NULL);
      }
      *cut = 0;
      if (!ok)
         bird_save_failed();
      _exit(bird_save_finish() ? 0 : 74);
   }
   assert(waitpid(child, &status, 0) == child && WIFEXITED(status));
   return WEXITSTATUS(status);
}

/* The mark of the state a start would load. */
static int resumes(void)
{
   intfstream_t *stream = bird_state_open(game);
   void *data;
   int64_t n;
   int mark;
   if (!stream)
      return 0;
   assert(read_whole(stream->path, &data, &n));
   mark = ((struct state*)data)->body[0];
   free(data);
   return mark;
}

/* The writer, in a process of its own, with a card that takes nothing. */
static void fail_writer(int n)
{
   char id[33];
   int status;
   pid_t child = fork();
   assert(child >= 0);
   if (!child)
   {
      struct rlimit small = { 1024, 1024 };
      snprintf(id, sizeof(id), "%032x", n);
      assert(!setrlimit(RLIMIT_FSIZE, &small));
      _exit(bird_write_save(id));
   }
   assert(waitpid(child, &status, 0) == child && WIFEXITED(status) && WEXITSTATUS(status) == 74);
}

static void fresh(void)
{
   assert(!chdir(folder) && !system("rm -rf run card") && !mkdir("run", 0700) && !mkdir("card", 0700));
}

/* The short file was copied before the last run ended. A failed replacement
 * must leave both files alone. A new copy can give its space back. */
static void short_battery(void)
{
   const char *kept = "card/game.state.auto.bird-1";
   assert(bird_save_buffer(game, "old", 3, false));
   assert(bird_save_copy(game, kept, NULL));
   refuse = 1;
   assert(!bird_ram_write(game, "later", 5, false, NULL, false));
   assert(!refuse && bird_save_same(game, kept));
   refuse_folder = true;
   assert(!bird_ram_write(game, "later", 5, false, NULL, false));
   refuse_folder = false;
   assert(bird_save_same(game, kept));
   assert(!unlink(kept));
   refuse = 1;
   assert(!bird_ram_write(game, "later", 5, false, NULL, false));
   assert(!refuse && bird_absent(kept));
   assert(bird_ram_write(game, "later", 5, false, NULL, false));
   void *data;
   int64_t size;
   assert(read_whole(kept, &data, &size) && size == 3 && !memcmp(data, "old", 3));
   free(data);
   assert(read_whole(game, &data, &size) && size == 5 && !memcmp(data, "later", 5));
   free(data);
   assert(!unlink(game) && !mkdir(game, 0700));
   assert(!bird_ram_write(game, "later", 5, false, NULL, false) && !rmdir(game));
}

/* A pause can catch a save between sectors. Even a recent ordinary copy
 * or a visible but unsynced earlier file cannot authorize replacement. */
static void paused_battery(void)
{
   const char *paused = "card/game.state.auto.paused-1";
   void *data;
   int64_t size;
   assert(bird_save_buffer(game, "first", 5, false));
   bird_hurry = true;     /* suppress all optional copies */
   one_block = true;
   assert(!bird_ram_write(game, "later", 5, false, NULL, true));
   assert(bird_absent(paused));
   assert(read_whole(game, &data, &size) && size == 5 && !memcmp(data, "first", 5));
   free(data);
   one_block = false;
   /* A later copy must keep the original 10 ms exFAT timestamp even
    * if the folder sync after publication fails. */
   nanosleep(&(struct timespec){ 0, 20000000 }, NULL);
   refuse_folder = true;
   assert(!bird_ram_write(game, "later", 5, false, NULL, true));
   assert(bird_save_same(game, paused));
   /* The earlier copy is visible now. It still needs its directory sync. */
   assert(!bird_ram_write(game, "later", 5, false, NULL, true));
   assert(bird_save_same(game, paused));
   refuse_folder = false;
   refuse = 1;
   assert(!bird_ram_write(game, "later", 5, false, NULL, true));
   assert(!refuse && bird_save_same(game, paused));
   assert(bird_ram_write(game, "later", 5, false, NULL, true));
   assert(read_whole(paused, &data, &size) && size == 5 && !memcmp(data, "first", 5));
   free(data);
   assert(read_whole(game, &data, &size) && size == 5 && !memcmp(data, "later", 5));
   free(data);
   assert(bird_absent("card/game.state.auto.paused-2"));
   bird_hurry = false;

   /* Exercise the actual load worker, including its session bookkeeping. */
   strcpy(battery, "card/Game.srm");
   files.size = 1;
   files.elems[0].data = battery;
   has_battery = true;
   for (int once = 0; once < 2; once++)
   {
      const char *saved = "card/Game.srm.before-1";
      uint8_t mark[RAM_SIZE], newest[RAM_SIZE];
      struct bird_game_save list[BIRD_GAME_SAVES];
      int count;
      fresh();
      bird_pair_reset();
      fill(mark, sizeof(mark), 'A');
      assert(bird_ram_write(battery, mark, sizeof(mark), false, NULL, false));
      if (once)
      {
         fill(mark, sizeof(mark), 'B');
         assert(bird_ram_write(battery, mark, sizeof(mark), false, NULL, true));
         assert(bird_absent(saved));
      }
      fill(newest, sizeof(newest), 'N');
      assert(bird_ram_write(battery, newest, sizeof(newest), false, NULL, false));
      bird_replaces();
      bird_unload_wait();
      assert(bird_save_same(battery, saved));
      fill(mark, sizeof(mark), 'o');
      assert(bird_ram_write(battery, mark, sizeof(mark), false, NULL, false));
      for (int session = 0; session < (once ? 1 : 4); session++)
      {
         if (!once)
            bird_pair_reset();
         for (int i = 0; i < 3; i++)
         {
            fill(mark, sizeof(mark), 'p' + 3 * session + i);
            assert(bird_ram_write(battery, mark, sizeof(mark), false, NULL, true));
            assert(read_whole(saved, &data, &size) && size == RAM_SIZE && !memcmp(data, newest, RAM_SIZE));
            free(data);
            assert(bird_absent("card/Game.srm.before-2"));
         }
      }
      assert(bird_absent("card/Game.srm.paused-3"));
      count = bird_game_saves(list);
      int seen = 0;
      for (int i = 0; i < count; i++)
         if (list[i].place > BIRD_BEFORE + BIRD_WAS)
         {
            assert(list[i].place < BIRD_GAME_SAVES);
            assert(bird_game_save_apply(list[i].place));
            seen++;
         }
      assert(seen == 2 && bird_game_save_apply(1) && !memcmp(ram, newest, RAM_SIZE));
   }
   bird_pair_reset();
   has_battery = false;
   files.size = 0;
   files.elems[0].data = NULL;
   battery[0] = 0;
}

int main(void)
{
   int at, status = 77, killed = 0;
   assert((cut = mmap(NULL, 2 * sizeof(*cut), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0)) != MAP_FAILED);
   signal(SIGXFSZ, SIG_IGN);
   assert(getcwd(folder, sizeof(folder)));
   strcpy(game, folder);
   strcat(game, "/card/game.state.auto");

   fresh();
   short_battery();
   fresh();
   paused_battery();

   /* "Keep" with nothing on the card yet. */
   fresh();
   assert(!leave(1, 'a', 0, false, true) && resumes() == 'a');
   assert(!access(game, F_OK) && !system("test -z \"$(ls run | grep unsaved)\""));

   /* Killed anywhere in "save before leaving", with an older state that the
    * card would not take still in RAM: never that older one once the new one
    * is on the card, and never after the leave has ended. */
   for (at = 1; status == 77; at++, killed++)
   {
      void *data;
      int64_t n;
      fresh();
      assert(!leave(1, 'b', 0, true, false));
      fail_writer(1);
      assert(resumes() == 'b');
      status = leave(2, 'c', at, false, false);
      assert(status == 77 || !status);
      if (read_whole(game, &data, &n))
      {
         assert(((struct state*)data)->body[0] == 'c');
         assert(resumes() == 'c' && "the older state in RAM must not win");
         free(data);
      }
      else
         assert(resumes() == 'b' || resumes() == 'c');
   }
   assert(killed > 4 && resumes() == 'c');
   assert(!system("test ! -e run/unsaved-00000000000000000000000000000002"));

   /* States saved at an interval, while an older one that the card would not take
    * waits in RAM. The game may be killed anywhere, and the card may refuse the
    * first of them too: a start goes on from the last one that was saved. */
   static const struct { const char *letters; int refused, status; bool hand; } plays[] = {
      { "klm", 0, 0, false }, { "klM", 0, 0, false }, { "klM", 0, 0, true },
      { "klm", 2, 0, false }, { "klM", 2, 0, false }, { "klM", 2, 0, true },
      { "klm", 3, 74, false }, { "kL", 2, 74, true }, { "K", 1, 74, false }, { "K", 0, 0, true },
   };
   for (unsigned i = 0; i < sizeof(plays) / sizeof(*plays); i++)
      for (at = 1, status = 77, killed = 0; status == 77; at++, killed++)
      {
         const char *letters = plays[i].letters;
         char order[8]       = "j";
         struct stat st;
         int now;
         strcat(order, letters);
         fresh();
         assert(!leave(1, 'j', 0, true, false));
         fail_writer(1);
         status = play(2, letters, plays[i].refused, at, plays[i].hand);
         now    = resumes();
         if (now != (order[cut[1]] | 32) && (status != 77 || now != (order[cut[1] + 1] | 32)))
         {
            fprintf(stderr, "%s, %d refused, killed at step %d after %d saves: a start goes on from %c\n",
                  letters, plays[i].refused, at, cut[1], now);
            return 1;
         }
         if (status == 77)
            continue;
         assert(killed > 4 && cut[1] == (int)strlen(letters) && status == plays[i].status);
         /* Nothing stays in RAM that the card has. */
         assert(!lstat("run/unsaved-00000000000000000000000000000002/0.data", &st) ==
               (status || !lstat("run/unsaved-00000000000000000000000000000002/job", &st)));
      }

   /* An earlier state still on its way when the wait gives up. */
   fresh();
   assert(!leave(1, 'd', 0, true, false));
   assert(leave(2, 'e', 0, false, false) == 74);
   assert(access(game, F_OK) && resumes() == 'e' && "the closing state stays in RAM");

   /* A start can't use the copy in RAM. It goes to a slot, once, also when the next start
    * begins its search above that slot or the player has saved since, and nothing on the
    * card stands in the way of the next state. */
   fresh();
   assert(!leave(1, 'f', 0, true, false));
   fail_writer(1);
   assert(bird_state_refused(game, 1) == 1 && bird_state_refused(game, 1) == 1);
   assert(bird_state_refused(game, 2) == 1 && bird_state_refused(game, 9) == 1);
   assert(!system("cmp card/game.state1 run/unsaved-*1/0.data && test $(ls card | wc -l) = 1"));
   assert(!leave(2, 'g', 0, false, false) && resumes() == 'g');
   puts("commit: ok");
   return 0;
}
