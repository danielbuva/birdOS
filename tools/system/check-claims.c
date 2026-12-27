// SPDX-License-Identifier: GPL-2.0-or-later
/* A state the card would not take stays in RAM. The next start reads it, and
 * stops reading it once a later state has reached the card. The real claim,
 * writer and lookup code of bird-close.h and bird-handover.h, with a synthetic
 * record. Run in an empty folder. */
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/param.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include <zlib.h>

#define BIRD_SAVE_RUN "run"
#define BIRD_SAVE_RAW
#define PATH_MAX_LENGTH 4096
#define RETRO_VFS_FILE_ACCESS_READ 0
#define RARCH_LOG(...) ((void)0)
#define RARCH_ERR(...) ((void)0)
typedef struct intfstream_internal { char path[PATH_MAX_LENGTH]; } intfstream_t;
static intfstream_t *intfstream_open_rzip_file(const char *path, int mode)
{
   static intfstream_t stream;
   (void)mode;
   snprintf(stream.path, sizeof(stream.path), "%s", path);
   return access(path, F_OK) ? NULL : &stream;
}

#include "bird-save.h"

/* What bird-pair.h gives the writer. */
struct bird_tail { uint32_t crc, reserved; uint8_t end[8]; };
struct bird_record { uint8_t block[sizeof(struct bird_tail)]; size_t length; bool keep; int slot; };
struct bird_image { uint32_t size, width, height, pitch, out_width, out_height, format, bgr24; };
struct screenshot_task_state;
static bool bird_keep_auto;
static struct { const void *state; size_t size; uLong crc; int fd; } bird_early = { NULL, 0, 0, -1 };
static void bird_early_drop(void) { bird_early.state = NULL; }
static bool bird_thumbnail_describe(struct screenshot_task_state *s, const char *p, struct bird_image *i)
{ (void)s; (void)p; i->size = 1; return true; }
static bool bird_thumbnail_pack(struct screenshot_task_state *s, struct bird_image *i, int fd)
{ (void)s; (void)i; (void)fd; return false; }
static bool bird_thumbnail_write(const char *p, const struct bird_image *i, const void *d, const char *n)
{ (void)p; (void)i; (void)d; (void)n; return false; }
/* bird-pair.h's: the slot gets a copy, and a card without room refuses it. */
int bird_state_keep_copy(const char *path, int slot, const char *note)
{
   char to[PATH_MAX_LENGTH + 16];
   snprintf(to, sizeof(to), "%s%d", path, slot);
   return bird_save_copy(path, to, note) ? slot : -1;
}
/* A start's part, which check-commit.c tries. */
int bird_state_keep(const char *path, int slot) { (void)path; (void)slot; return -1; }
static int bird_state_slot(const char *path, const char *from, int slot, bool copy, const char *note)
{ (void)path; (void)from; (void)slot; (void)copy; (void)note; return -1; }
/* The test's states are whole already: "RASTATE" first, the tail last. */
static bool bird_record_seal(const void *state, size_t *length, struct bird_record *record)
{
   struct bird_tail *tail = (struct bird_tail*)record->block;
   record->length = sizeof(*tail);
   memcpy(tail->end, "END \0\0\0", 8);
   tail->reserved = 0;
   tail->crc = (uint32_t)crc32_z(0, state, *length);
   return true;
}

#include "bird-close.h"
/* bird-recap.h. check-handover.py tries a session with a film. */
#define bird_recap_leave(claim) ((void)0)
#define bird_recap_pass(claim, path, state) ((void)0)
#define bird_recap_films() 0
#include "bird-handover.h"

bool bird_record_commit(const char *path, const void *state, size_t size,
      struct bird_record *record, bool compress, bool worker)
{ (void)path; (void)state; (void)size; (void)record; (void)compress; (void)worker; return false; }

static char state[8192], game[PATH_MAX_LENGTH];
static bool keep_next;

/* One game session leaving, its claim named by `n`. A process of its own, as
 * the save lock is held until the game is gone. */
static void leave_game(int n, char mark, bool rescue)
{
   struct bird_record record = { .keep = keep_next, .slot = 1 };
   char id[33];
   snprintf(id, sizeof(id), "%032x", n);
   setenv("INVOCATION_ID", id, 1);
   setenv("BIRD_SAVE_WRITER", "1", 1);
   assert(bird_save_start());
   bird_save_closing();
   memset(state, mark, sizeof(state));
   memcpy(state, "RASTATE\1", 8);
   if (rescue)
      assert(bird_rescue(0, game, state, sizeof(state), NULL, 0, false));
   else
      assert(bird_record_handover(game, state, sizeof(state), &record, false, NULL));
   unlink(bird_saving);
   usleep(20000); /* claim times must differ */
}

static void leave(int n, char mark, bool rescue)
{
   int status;
   pid_t child = fork();
   assert(child >= 0);
   if (!child)
   {
      leave_game(n, mark, rescue);
      _exit(0);
   }
   assert(waitpid(child, &status, 0) == child && !status);
}

/* The writer, also a process of its own. `full` stops every write at 1 KiB. */
static int write_claim(int n, bool full)
{
   int status;
   char id[33];
   pid_t child = fork();
   assert(child >= 0);
   if (!child)
   {
      struct rlimit small = { 1024, 1024 };
      snprintf(id, sizeof(id), "%032x", n);
      if (full && setrlimit(RLIMIT_FSIZE, &small))
         _exit(99);
      _exit(bird_write_save(id));
   }
   assert(waitpid(child, &status, 0) == child && WIFEXITED(status));
   return WEXITSTATUS(status);
}

/* The clock was set back by an hour before this session ended. */
static void clock_set_back(int n)
{
   static const char *const files[] = { "job", "0.data" };
   int i;
   for (i = 0; i < 2; i++)
   {
      char file[96];
      struct stat st;
      snprintf(file, sizeof(file), "run/unsaved-%032x/%s", n, files[i]);
      if (!stat(file, &st))
      {
         struct timespec at[2] = { st.st_mtim, st.st_mtim };
         at[0].tv_sec = at[1].tv_sec -= 3600;
         assert(!utimensat(AT_FDCWD, file, at, 0));
      }
   }
}

/* The state a start would load: its mark. */
static char resumes(void)
{
   intfstream_t *path = bird_state_open(game);
   char data[9] = {0};
   int fd;
   if (!path)
      return 0;
   assert((fd = open(path->path, O_RDONLY)) >= 0 && read(fd, data, 9) == 9);
   close(fd);
   return data[8];
}

int main(void)
{
   signal(SIGXFSZ, SIG_IGN);
   assert(!mkdir("run", 0700) && getcwd(game, sizeof(game) - 32));
   strcat(game, "/game.state.auto");

   leave(1, 'a', false);
   assert(resumes() == 'a');
   assert(!write_claim(1, false) && resumes() == 'a');

   /* The card fills. The start must not fall back to the older file. */
   leave(2, 'b', false);
   assert(write_claim(2, true) == 74);
   assert(resumes() == 'b' && "a state the card would not take is still the newest");
   assert(!bird_state_pending(game) && "nothing waits for it");
   assert(bird_state_settle(game));

   /* Play on: the next one waits, then reaches the card. */
   leave(3, 'c', false);
   assert(resumes() == 'c');
   assert(!write_claim(3, false) && resumes() == 'c' && "a failed copy must not come back");
   assert(!access("run/unsaved-00000000000000000000000000000002/superseded", F_OK));
   assert(!access("run/unsaved-00000000000000000000000000000002/0.data", F_OK) && "kept for rescue");

   /* A later claim that fails is not hidden by an earlier one that lands. */
   leave(4, 'd', false);
   leave(5, 'e', false);
   assert(!write_claim(4, false) && write_claim(5, true) == 74);
   assert(resumes() == 'e');

   /* The copy kept when saving before leaving fails. */
   leave(6, 'f', true);
   assert(resumes() == 'f' && !bird_state_pending(game));
   leave(7, 'g', false);
   assert(!write_claim(7, false) && resumes() == 'g' && "the file again");
   /* Keeping the state in a slot copies it first: both are whole. */
   {
      char slot[PATH_MAX_LENGTH + 16], data[9];
      struct stat before, after;
      int fd;
      snprintf(slot, sizeof(slot), "%s1", game);
      assert(!stat(game, &before));
      keep_next = true;
      leave(8, 'h', false);
      assert(!write_claim(8, false) && resumes() == 'h');
      assert((fd = open(slot, O_RDONLY)) >= 0 && read(fd, data, 9) == 9 && data[8] == 'g');
      close(fd);
      assert(!stat(slot, &after) && after.st_mtim.tv_sec == before.st_mtim.tv_sec &&
            after.st_mtim.tv_nsec == before.st_mtim.tv_nsec);
      /* No room for the copy: the old state stays, the new one in RAM. */
      assert(!unlink(slot));
      leave(9, 'i', false);
      assert(write_claim(9, true) == 74 && resumes() == 'i');
      assert(access(slot, F_OK));
      assert((fd = open(game, O_RDONLY)) >= 0 && read(fd, data, 9) == 9 && data[8] == 'h');
      close(fd);
   }

   /* The clock goes back while the card refuses a state. The later session is still the later one. */
   keep_next = false;
   leave(10, 'j', false);
   assert(write_claim(10, true) == 74 && resumes() == 'j');
   leave(11, 'k', false);
   {
      struct timespec now;
      struct stat st;
      assert(!stat("run/unsaved-0000000000000000000000000000000b/0.path", &st) && !clock_gettime(CLOCK_BOOTTIME, &now));
      assert(st.st_mtim.tv_sec <= now.tv_sec && now.tv_sec - st.st_mtim.tv_sec < 60 && "dated since power-on");
   }
   clock_set_back(11);
   assert(resumes() == 'k' && "the clock doesn't decide which state is newer");
   assert(!write_claim(11, false) && resumes() == 'k' && "nor whether the refused one still counts");
   assert(!access("run/unsaved-0000000000000000000000000000000a/superseded", F_OK));
   leave(12, 'l', true);
   clock_set_back(12);
   assert(resumes() == 'l');

   /* A battery save lies in the claim, and then a state finds no room in RAM. What the state left
    * there goes, the save stays. An ordinary exit doesn't get here: see bird_claim_clear(). */
   {
      int status;
      pid_t child = fork();
      struct bird_record record = { .slot = 1 };
      char data[5] = {0};
      int fd;
      assert(child >= 0);
      if (!child)
      {
         setenv("INVOCATION_ID", "0000000000000000000000000000000d", 1);
         setenv("BIRD_SAVE_WRITER", "1", 1);
         assert(bird_save_start());
         bird_save_closing();
         memset(state, 'm', sizeof(state));
         memcpy(state, "RASTATE\1", 8);
         assert(bird_rescue(1, "/a/game.srm", "save", 4, NULL, 0, false));
         assert(!bird_record_handover(game, state, sizeof(state), &record, false, (void*)state));
         unlink(bird_saving);
         _exit(0);
      }
      assert(waitpid(child, &status, 0) == child && !status);
      assert((fd = open("run/unsaved-0000000000000000000000000000000d/1.data", O_RDONLY)) >= 0 &&
            read(fd, data, 4) == 4 && !strcmp(data, "save"));
      close(fd);
      assert(!access("run/unsaved-0000000000000000000000000000000d/1.path", F_OK));
      assert(access("run/unsaved-0000000000000000000000000000000d/0.data", F_OK) &&
            access("run/unsaved-0000000000000000000000000000000d/0.path", F_OK));
      assert(resumes() == 'l');
   }
   puts("claims: ok");
   return 0;
}
