// SPDX-License-Identifier: GPL-3.0-or-later
/* One game's saves over a random order of events, for replay.py. The game, its
 * core and the card's free space are made up. Everything that saves, resumes
 * and writes is birdOS's own code: bird-pair.h, bird-close.h, bird-handover.h,
 * bird-resume.h and the queue of bird-save-queue.h.
 * Built a second time with -DSMALL the game runs in the small player: what stands
 * around those files is then its own play-saves.h, not the few lines here that
 * do as RetroArch does. The handheld takes either for each start.
 * usage: record SEED STEPS SMALL-RECORD [slots], in an empty folder. A line per event:
 * what happened, then what is on the card, in RAM and in the game. */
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
#include <sys/mman.h>
#include <sys/param.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <zlib.h>

/* The order of model.blood's actions (replay.blood, act()). */
enum { START, PLAY, IN_GAME, LEAVE, LEAVE_SYNC, CRASH, WRITE_OK, WRITE_FAIL, FILL_0, FILL_1, FILL_2,
       BATTERY_DIES, POWER_OFF, INTERVAL, LEAVE_CUT, WRITE_CUT, SYNC_CUT, LEAVE_LATE, RETRY };
/* Those of slots.blood (replay.blood, slot_act()). */
enum { S_START = 100, S_PLAY, S_SAVE, S_PERIOD, S_KEEP, S_LOAD, S_UNDO, S_LEAVE, S_KILL, S_FREE, S_FULL, S_NO_LOAD, S_BACK };

/* ---- The card: too full for a state (1) or for anything (2). A cut ends the
 * process at one of its steps, as a kill does. A full card may still hold the
 * room for saves (bird-room.h). Whoever takes it makes the card free: `took`. ---- */
static struct { int full, cut, stuck, took; } *sim;
static int settling = -1, go = -1;

static void step(void)
{
   if (sim->cut && !--sim->cut)
      _exit(77);
}

static ssize_t sim_write(int fd, const void *data, size_t n)
{
   char link[64], name[4096];
   ssize_t length;
   struct stat st;
   step();
   snprintf(link, sizeof(link), "/proc/self/fd/%d", fd);
   length = readlink(link, name, sizeof(name) - 1);
   if (length > 0 && sim->full)
   {
      name[length] = 0;
      if (strstr(name, "/card/") && (sim->full == 2 || (!fstat(fd, &st) && st.st_size + n > 1024)))
      {
         errno = ENOSPC;
         return -1;
      }
   }
   return write(fd, data, n);
}
static int sim_rename(const char *a, const char *b) { step(); return rename(a, b); }
static int sim_unlink(const char *a)
{
   bool room = strstr(a, "/room-for-saves");
   step();
   if (unlink(a))
      return -1;
   if (room && sim->full)
      sim->full = 0, sim->took = 1;
   return 0;
}
static int sim_free(struct statvfs *fs)
{
   memset(fs, 0, sizeof(*fs));
   fs->f_frsize = 1 << 20;
   fs->f_bavail = sim->full ? 0 : 1000;
   return 0;
}
static int sim_fsync(int fd) { (void)fd; step(); return 0; }
/* bird_state_settle() sleeps, and a save that took the room: let the writer have its turn, unless it is stuck. */
static int sim_usleep(unsigned us)
{
   char c = 'w';
   (void)us;
   if (settling < 0 || sim->stuck)
      return 0;
   assert(write(settling, &c, 1) == 1 && read(go, &c, 1) == 1);
   return 0;
}
#define write sim_write
#define rename sim_rename
#define unlink sim_unlink
#define fsync sim_fsync
#define usleep sim_usleep
#define fstatvfs(fd, fs) sim_free(fs)
#define statvfs(path, fs) sim_free(fs)
#define BIRD_SAVE_ROOM "card/Bird/room-for-saves"
#define BIRD_SAVE_GIVEN "given"
#define ROOM_GIVEN "given"
#define SAVE_DATA "card"

#define PATH_MAX_LENGTH 4096
#define BIRD_SAVE_RUN "run"
#define BIRD_RUN "run"
enum { RAM_SIZE = 512, STATE_SIZE = 4096 };
static uint8_t ram[RAM_SIZE], machine[STATE_SIZE];   /* the cartridge and the console */
static bool has_battery, ram_in_state;
static char game[4096], battery_file[4096], slot_file[4096];

/* Nothing that gets smaller when packed: a state must not fit where only a battery does.
 * An unused cartridge is blank. */
static void fill(uint8_t *to, size_t size, uint8_t mark)
{
   uint32_t x = mark * 2654435761u;
   for (size_t i = 0; i < size; i++, x = x * 1664525 + 1013904223)
      to[i] = mark || to == machine ? (uint8_t)(x >> 24) : 0;
   to[0] = mark;
}

static void console_load(const uint8_t *body)
{
   memcpy(machine, body, STATE_SIZE);
   if (has_battery && ram_in_state)
      memcpy(ram, body + 1024, RAM_SIZE);
}
static void console_reset(void) { fill(machine, sizeof(machine), 0); }
static void console_save(uint8_t *body)
{
   memcpy(body, machine, STATE_SIZE);
   if (has_battery && ram_in_state)
      memcpy(body + 1024, ram, RAM_SIZE);
}

#ifdef SMALL
static bool play_talks;
#include "play-saves.h"
static void play_say(const char *text, unsigned ms) { (void)text; (void)ms; }
static bool pad_rumble(unsigned port, enum retro_rumble_effect effect, uint16_t strength)
{ (void)port; (void)effect; (void)strength; return false; }
static size_t state_size(void) { return STATE_SIZE; }
static bool state_save(void *to, size_t n) { console_save(to); return n == STATE_SIZE; }
static bool state_load_core(const void *from, size_t n) { console_load(from); return n == STATE_SIZE; }
static size_t memory_size(unsigned id) { return id || !has_battery ? 0 : RAM_SIZE; }
static void *memory_data(unsigned id) { return id || !has_battery ? NULL : ram; }
static void nothing_to_do(void) {}

static void begin_game(void)
{
   static char content[4096], card[4096];
   core.info.library_name = "Model";
   core.info.library_version = "1";
   core.serialize_size = state_size;
   core.serialize = state_save;
   core.unserialize = state_load_core;
   core.get_memory_size = memory_size;
   core.get_memory_data = memory_data;
   core.reset = console_reset;
   core.unload_game = core.deinit = nothing_to_do;
   *strrchr(strcpy(card, game), '/') = 0;
   snprintf(content, sizeof(content), "%.4000s/game.gb", card);
   assert(bird_save_start() && saves_open(content, card, card));
   battery_load();
   fill(machine, sizeof(machine), ram[0]);      /* it goes on from its own save */
   resume_begin();                              /* bird-play.c, warm_up() */
   resume_join();
   if (bird_resume_waiting())
      bird_resume_apply();
   bird_autosave_resume();
}

static void leave_game(bool sync)
{
   setenv("BIRD_SAVE_WRITER", sync ? "0" : "1", 1);
   bird_save_closing();
   saves_close(true);
}
static void interval(void) {}
static void game_saved(void)
{
   /* The ten seconds are over, and a second later the game has not written again. */
   for (int i = 0; i < 2; i++)
   {
      battery.next = 0;
      if (battery.pictures)
         battery.pictures = 1;
      battery_step();
      battery_join();
   }
}
static void slot_keep(void) { slot_save(0); slot_finish(true); }
static bool slot_open(bool undo)
{
   void *data = NULL;
   int64_t size = 0;
   if (undo)
      return state_load(undo_load.data, undo_load.size, true, true);
   assert(rzipstream_read_file(slot_file, &data, &size));
   bool ok = state_load(data, size, false, false);
   free(data);
   return ok;
}
#else
/* ---- What RetroArch gives them ---- */
#define RETRO_VFS_FILE_ACCESS_READ 0
#define RETRO_VFS_FILE_ACCESS_WRITE 1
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
{ mem->id = 0; type->type = 0; type->path = battery_file; return i < files.size && core_get_memory(mem); }
#define core_reset console_reset

/* Packed files as RetroArch has them, from the small player: check-player.py compares the two. */
#include "play-files.h"
#include "play-sha256.h"

#include "pair-api.h"
#include "resume-api.h"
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
/* The film beside a state (docs/LAST_TIME.md) is no progress and fails no save. */
#define bird_recap_leave(claim) ((void)0)
#define bird_recap_pass(claim, path, state) ((void)0)
#define bird_recap_films() 0
#define bird_recap_ready(loaded) ((void)0)
#include "bird-handover.h"

typedef int retro_task_t;
typedef struct { void *data; int size, bytes_read; struct bird_pair *pair; } load_task_data_t;
static unsigned pending_loads;
#include "bird-resume.h"

/* The writer as bird-scope starts it, which here is a call in a new process. */
#define SECOND 1000000
#define CGROUP_SLICE "run/cgroup"
#define OSD "run/osd"
static const bool native = false;
static int64_t now_us(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000LL + t.tv_nsec / 1000; }
static int pidfd_open(pid_t pid, unsigned flags) { return (int)syscall(SYS_pidfd_open, pid, flags); }
static bool native_path(const char *a, const char *b, char *c, size_t n) { (void)a; (void)b; (void)c; (void)n; return false; }
static pid_t spawn(char *const argv[])
{
   pid_t pid = fork();
   if (!pid)
      _exit(bird_write_save(argv[2]));
   return pid;
}
/* The writer is this program, no part to attach (bird-part.h). */
static int part_ready(const char *name) { (void)name; return 0; }
#include "bird-save-queue.h"

/* ---- A state: progress and, in most games, the cartridge ---- */
struct state { char magic[8], tag[4]; uint32_t length; uint8_t body[STATE_SIZE]; char end[8]; };

static void content_load_state_cb(retro_task_t *task, void *record, void *user, const char *error)
{
   load_task_data_t *data = record;
   const struct state *state = data->data;
   (void)task; (void)user; (void)error;
   console_load(state->body);
   bird_resume_reset();
   bird_resume_discard(data);
}

static struct state *serialize(void)
{
   struct state *s = calloc(1, sizeof(*s));
   memcpy(s->magic, "RASTATE\1", 8);
   memcpy(s->tag, "MEM ", 4);
   s->length = STATE_SIZE;
   console_save(s->body);
   memcpy(s->end, "END \0\0\0", 8);
   return s;
}

/* What a file holds: progress, battery and the battery it replaced. */
static bool look(const char *path, int *ver, int *bat)
{
   void *data;
   int64_t n;
   bool bad, there = rzipstream_read_file(path, &data, &n);
   *ver = *bat = 0;
   if (there)
   {
      const struct bird_head *head = bird_head_find(data, n, &bad);
      const struct bird_part *part = bird_part_find(head, 0);
      assert(!bad && head);
      *ver = ((struct state*)data)->body[0];
      if (part)
         *bat = bird_part_data(part, data)[0];
   }
   free(data);
   return there;
}

/* ---- The game ---- */
static void begin_game(void)
{
   intfstream_t *stream;
   void *disk;
   size_t size;
   assert(bird_save_start());
   bird_pair_reset();
   fill(ram, sizeof(ram), 0);
   if (has_battery && bird_ram_read(battery_file, &disk, &size))
   {
      if (size == RAM_SIZE)
         memcpy(ram, disk, size);
      free(disk);
   }
   /* Without a state the game goes on from its own save. */
   fill(machine, sizeof(machine), ram[0]);
   if ((stream = bird_state_open(game)))
   {
      static retro_task_t task;
      load_task_data_t *data = calloc(1, sizeof(*data));
      int64_t n = 0;
      strcpy(resume_path, game);
      pending_loads++;
      resume_task = &task;
      bird_resume = BIRD_RESUME_READING;
      assert((data->data = intfstream_take(stream, &n)));
      data->size = data->bytes_read = (int)n;
      data->pair = bird_pair_new();
      bird_pair_check(data->pair, data->data, n);
      bird_resume_read(&task, data, NULL, NULL);
      bird_resume_apply();
   }
}

/* tasks/task_save.c, bird_exit_save() and bird_exit_write(). */
static void leave_game(bool sync)
{
   struct state *s;
   struct bird_record *record;
   bool published, written;
   setenv("BIRD_SAVE_WRITER", sync ? "0" : "1", 1);
   bird_save_closing();
   /* A state that failed blocks saving over it. */
   s = bird_resume == BIRD_RESUME_IDLE ? serialize() : NULL;
   assert((record = bird_record_capture()));
   bird_exit_owns_ram();
   /* A core that writes files as it closes: copied beside that (bird-early.patch). */
   if (s && ram_in_state)
      bird_state_early(s, sizeof(*s));
   published = bird_record_publish(record, true);
   written = !s;
   if (published && s)
      written = bird_record_handover(game, s, sizeof(*s), record, true, NULL);
   if (!written)
      written = bird_state_commit(game, s, sizeof(*s), record, true, true);
   if (!published || !written)
      bird_save_failed();
   bird_save_finish();
}

/* bird_auto_save(path, false): the state RetroArch can save every few minutes. */
static void interval(void)
{
   struct state *s;
   struct bird_record *record;
   if (bird_resume != BIRD_RESUME_IDLE || bird_state_pending(game))
      return;
   s = serialize();
   if ((record = bird_record_capture()))
   {
      bird_record_publish(record, false);
      bird_record_commit(game, s, sizeof(*s), record, true, false);
   }
   bird_record_free(record);
   free(s);
}

/* save.c, autosave_thread(): from a start or a load on, only what the game changes. */
static uint8_t looked[RAM_SIZE];
static bool again;
static void game_saved(void)
{
   if (!again && !memcmp(looked, ram, sizeof(ram)))
      return;
   memcpy(looked, ram, sizeof(ram));
   again = !bird_ram_write(battery_file, ram, sizeof(ram), false, NULL, false);
}
static void writer_anew(bool retry)
{
   memcpy(looked, ram, sizeof(ram));
   again = retry && !bird_ram_held(0, ram, sizeof(ram));
}

static void slot_keep(void)
{
   struct state *s = serialize();
   struct bird_save *save = bird_save_begin(slot_file, true);
   assert(bird_save_end(save, bird_save_chunk(save, s, sizeof(*s)), NULL));
   free(s);
}
/* tasks/task_save.c, bird_load_manual(). */
static struct state *undo_load;
static bool slot_open(bool undo)
{
   void *data = undo_load;
   int64_t n = sizeof(*undo_load);
   struct state *candidate = serialize();
   struct bird_record *before = bird_slot_begin();
   bool back = undo && !bird_slot_was_held(NULL, 0);
   if (!before)
   {
      free(candidate);
      writer_anew(true);
      return false;
   }
   if (undo)
      bird_slot_undo_battery();
   else
      assert(rzipstream_read_file(slot_file, &data, &n) && bird_slot_battery(data, n));
   console_load(((struct state*)data)->body);
   assert(bird_slot_hold());
   free(data);
   if (!undo)
      free(undo_load);
   undo_load = candidate;
   bird_slot_end(before, true);
   writer_anew(back && !bird_slot_restored());
   return true;
}
#endif
#undef write
#undef rename
#undef unlink
#undef fsync
#undef usleep
#undef fstatvfs
#undef statvfs

static void play(int in, int out)
{
   uint8_t cmd[2], ack[4] = { 'k' };
   settling = out;
   go = in;
   begin_game();
#ifndef SMALL
   writer_anew(false);
#endif
   for (bool ok = true;;)
   {
      /* One step after another: `sim` belongs to whoever moves. */
      bird_unload_wait();
      ack[1] = machine[0];
      ack[2] = ram[0];
      ack[3] = (bird_held_count && bird_held[0].size && !memcmp(bird_held[0].data, ram, RAM_SIZE)) | (ok ? 0 : 2);
      ok = true;
      assert(write(out, ack, 4) == 4);
      if (read(in, cmd, 2) != 2)
         _exit(0);
      switch (cmd[0])
      {
         case PLAY:
            fill(machine, sizeof(machine), cmd[1]);
            break;
         case IN_GAME:
            fill(ram, sizeof(ram), machine[0]);
            game_saved();
            break;
         case INTERVAL: interval(); break;
         case S_SAVE: fill(machine, sizeof(machine), cmd[1]); fill(ram, sizeof(ram), cmd[1]); break;
         case S_PERIOD: game_saved(); break;
         case S_KEEP: slot_keep(); break;
         case S_LOAD: case S_UNDO: ok = slot_open(cmd[0] == S_UNDO); break;
         case LEAVE_CUT: case SYNC_CUT: sim->cut = cmd[1]; leave_game(cmd[0] == SYNC_CUT); _exit(0);
         case LEAVE: case LEAVE_SYNC: case LEAVE_LATE:
            sim->stuck = cmd[0] == LEAVE_LATE;
            leave_game(cmd[0] != LEAVE);
            _exit(0);
         default: _exit(0);
      }
   }
}

static void share(int fd)
{
   sim = mmap(NULL, sizeof(*sim), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
   assert(sim != MAP_FAILED && getcwd(game, sizeof(game) - 40));
   signal(SIGPIPE, SIG_IGN);
   strcpy(battery_file, game);
   strcat(game, "/card/game.state.auto");
   strcat(battery_file, "/card/game.srm");
   *strrchr(strcpy(slot_file, game), '.') = 0;
}

#ifdef SMALL
int main(int argc, char **argv)     /* IN OUT SIM HAS-BATTERY RAM-IN-STATE */
{
   assert(argc == 6);
   share(atoi(argv[3]));
   has_battery = atoi(argv[4]);
   ram_in_state = atoi(argv[5]);
   play(atoi(argv[1]), atoi(argv[2]));
}
#else

/* ---- The handheld ---- */
static int live, livebat, liveheld, to_game = -1, from_game = -1;
static pid_t running;
static int shared;
static const char *small_record;
static bool in_small;

struct claim { int st, ver, bat; long game; };

static int later(const void *a, const void *b)
{
   return ((const struct claim*)a)->game - ((const struct claim*)b)->game;
}

static int claims(struct claim *list)
{
   DIR *dir = opendir("run");
   struct dirent *e;
   int n = 0;
   while ((e = readdir(dir)))
   {
      static const char *const marks[] = { "job", "failed", "0.data" };
      char name[600];
      struct stat st;
      int k;
      if (strncmp(e->d_name, "unsaved-", 8))
         continue;
      for (k = 0; k < 3; k++)
      {
         snprintf(name, sizeof(name), "run/%s/%s", e->d_name, marks[k]);
         if (!lstat(name, &st))
            break;
      }
      if (k == 3)
         continue;
      assert(n < 8);
      snprintf(name, sizeof(name), "run/%s/0.data", e->d_name);
      assert(look(name, &list[n].ver, &list[n].bat));
      list[n].st = k + 1;
      snprintf(name, sizeof(name), "run/%s/superseded", e->d_name);
      if (k && !access(name, F_OK))
         list[n].st = 4;
      /* Nobody reads a copy without its path. */
      snprintf(name, sizeof(name), "run/%s/0.path", e->d_name);
      if (access(name, F_OK))
         list[n].st = 4;
      /* start_game() counts the games in this name. The dates are the code's business. */
      list[n].game = strtol(e->d_name + 8, NULL, 16);
      n++;
   }
   closedir(dir);
   qsort(list, n, sizeof(*list), later);
   return n;
}

static int battery_now(void)
{
   void *data;
   int64_t n;
   int mark = rzipstream_read_file(battery_file, &data, &n) && n == RAM_SIZE ? *(uint8_t*)data : 0;
   free(data);
   return mark;
}

/* A new line. A save that took the room did it on a card that a person might as well have made free
 * just before: from there on nothing may be different. So the model is told exactly that. */
static void line(int freed, char *text)
{
   static char last[400] = "";
   if (sim->took)
      printf("%d%s", freed, last);
   sim->took = 0;
   fputs(text, stdout);
   strcpy(last, strchr(text, ' '));
}

/* The card gets full, or free. At times the room is still held, as on a card that had plenty before. */
static void fill_card(int how, bool room)
{
   sim->full = how;
   if (how && room)
      close(open(BIRD_SAVE_ROOM, O_WRONLY | O_CREAT | O_CLOEXEC, 0600));
}

static void say(int what)
{
   char text[400];
   struct claim list[8];
   struct dirent *e;
   int n = claims(list), ver, bat, slot = 0, i;
   bool file = look(game, &ver, &bat);
   DIR *dir = opendir("card");
   while ((e = readdir(dir)))
      if (!strncmp(e->d_name, "game.state", 10) && e->d_name[10] >= '0' && e->d_name[10] <= '9')
      {
         char name[300];
         int v, b;
         snprintf(name, sizeof(name), "card/%s", e->d_name);
         if (look(name, &v, &b) && v > slot)
            slot = v;
      }
   closedir(dir);
   int at = sprintf(text, "%d %d %d %d %d %d %d", what, file, ver, bat, battery_now(), slot, n);
   for (i = 0; i < 2; i++)
      at += sprintf(text + at, " %d %d %d", i < n ? list[i].st : 0, i < n ? list[i].ver : 0, i < n ? list[i].bat : 0);
   sprintf(text + at, " %d %d %d\n", running > 0, running > 0 ? live : 0, running > 0 ? livebat : 0);
   line(FILL_0, text);
}

/* The oldest waiting state goes to the card. `cut` ends the writer on the way. */
static bool write_one(int cut)
{
   char id[33], job[80];
   if (!next_save(id))
      return false;
   snprintf(job, sizeof(job), "run/unsaved-%s/job", id);
   sim->cut = cut;
   bool ok = write_save(id);
   sim->cut = 0;
   say(!access(job, F_OK) ? WRITE_CUT : ok ? WRITE_OK : WRITE_FAIL);
   return true;
}

/* Until the game has done what it was told, or has ended. */
static void wait_game(void)
{
   uint8_t ack[3];
   char c;
   while (read(from_game, &c, 1) == 1)
   {
      if (c == 'k')
      {
         assert(read(from_game, ack, 3) == 3);
         live = ack[0];
         livebat = ack[1];
         liveheld = ack[2];
         return;
      }
      write_one(0);
      assert(write(to_game, "g", 1) == 1);
   }
   close(to_game);
   close(from_game);
   waitpid(running, NULL, 0);
   running = 0;
}

static void tell(int what, int arg)
{
   uint8_t cmd[2] = { (uint8_t)what, (uint8_t)arg };
   assert(write(to_game, cmd, 2) == 2);
   wait_game();
}

static void start_game(int n, bool small)
{
   int in[2], out[2];
   char id[33];
   snprintf(id, sizeof(id), "%032x", n);
   setenv("INVOCATION_ID", id, 1);
   in_small = small;
   assert(!pipe2(in, O_CLOEXEC) && !pipe2(out, O_CLOEXEC));
   fflush(stdout);
   if (!(running = fork()))
   {
      close(in[1]);
      close(out[0]);
      if (small)
      {
         char a[12], b[12], c[12];
         snprintf(a, sizeof(a), "%d", dup(in[0]));
         snprintf(b, sizeof(b), "%d", dup(out[1]));
         snprintf(c, sizeof(c), "%d", dup(shared));
         execl(small_record, small_record, a, b, c, has_battery ? "1" : "0", ram_in_state ? "1" : "0", NULL);
         _exit(99);
      }
      play(in[0], out[1]);
   }
   close(in[0]);
   close(out[1]);
   to_game = in[1];
   from_game = out[0];
   wait_game();
   assert(running);
}

/* After a battery that died, or the empty claim of a game that crashed. */
static void clear(bool all)
{
   assert(!system(all ? "rm -rf run/*" : "find run -mindepth 1 -maxdepth 1 -name 'unsaved-*' -empty -delete"));
}

/* What the battery file held after the last step, when no file has it any more. */
static int gone_save(void)
{
   static int held;
   int now = battery_now(), gone = held && now != held ? held : 0;
   DIR *dir = gone ? opendir("card") : NULL;
   struct dirent *e;
   while (dir && (e = readdir(dir)))
      if (!strncmp(e->d_name, "game.srm.", 9))
      {
         char name[300];
         void *data = NULL;
         int64_t n = 0;
         snprintf(name, sizeof(name), "card/%s", e->d_name);
         if (rzipstream_read_file(name, &data, &n) && n == RAM_SIZE && *(uint8_t*)data == gone)
            gone = 0;
         free(data);
      }
   if (dir)
      closedir(dir);
   held = now;
   return gone;
}

static void say_slots(int what)
{
   char text[400];
   void *data = NULL;
   int64_t n;
   int ver, bat;
   bool file = look(game, &ver, &bat), slot = rzipstream_read_file(slot_file, &data, &n);
   sprintf(text, "%d %d %d %d %d %d %d %d %d %d %d %d %d\n", what - S_START, file, ver, bat, battery_now(), slot,
          slot ? ((struct state*)data)->body[0] : 0, slot && ram_in_state ? ((struct state*)data)->body[1024] : 0,
          running > 0, running > 0 ? live : 0, running > 0 ? livebat : 0, running > 0 && (liveheld & 1), gone_save());
   line(S_FREE - S_START, text);
   free(data);
}

/* Older slots loaded and undone, in either player. Each state reaches the card, or the game was killed. */
static void slots(unsigned seed, int steps)
{
   int made = 0, n = 0, older = 0;
   bool undo = false;
   printf("%d\n", ram_in_state);
   while (steps--)
   {
      int pick = rand_r(&seed) % 100, what;
      usleep(2000);
      if (!running)
      {
         undo = false;
         /* A person puts back what the card held before the last game. */
         if (older && older < battery_now() && pick < 20)
         {
            uint8_t back[RAM_SIZE];
            FILE *file = fopen(battery_file, "wb");
            fill(back, sizeof(back), older);
            assert(file && fwrite(back, 1, sizeof(back), file) == sizeof(back) && !fclose(file));
            say_slots(S_BACK);
         }
         older = battery_now();
         start_game(++n, rand_r(&seed) % 2);
         say_slots(S_START);
         continue;
      }
      if (pick < 34 && made == 200)
         break;
      what = pick < 20 ? S_PLAY : pick < 34 ? S_SAVE : pick < 50 ? S_PERIOD : pick < 60 ? S_KEEP : pick < 72 ? S_LOAD : pick < 78 ? S_UNDO :
             pick < 90 ? S_LEAVE : pick < 94 ? S_KILL : sim->full ? S_FREE : S_FULL;
      if ((sim->full && access(BIRD_SAVE_ROOM, F_OK) && (what == S_KEEP || what == S_LEAVE)) || (what == S_LOAD && access(slot_file, F_OK)) || (what == S_UNDO && !undo))
         continue;
      if (what == S_FREE || what == S_FULL)
         fill_card(what == S_FULL ? 2 : 0, !(rand_r(&seed) % 3));
      else if (what == S_LEAVE)
      {
         tell(rand_r(&seed) % 2 ? LEAVE : LEAVE_SYNC, 0);
         char id[33];
         while (next_save(id))
            assert(write_save(id));
      }
      else
         tell(what == S_KILL ? CRASH : what == S_PLAY ? PLAY : what, what <= S_SAVE ? ++made : 0);
      if (what == S_KILL)
         clear(false);
      if (what == S_LOAD || what == S_UNDO)
      {
         undo |= !(liveheld & 2);
         what = liveheld & 2 ? S_NO_LOAD : what;
      }
      say_slots(what);
   }
}

int main(int argc, char **argv)
{
   assert(argc == 4 || argc == 5);
   small_record = argv[3];
   unsigned seed = (unsigned)atoi(argv[1]) * 2654435761u;
   int steps = atoi(argv[2]), made = 0, n = 0;
   shared = memfd_create("sim", MFD_CLOEXEC);
   assert(!ftruncate(shared, sizeof(*sim)) && !mkdir("run", 0700) && !mkdir("card", 0700) && !mkdir("card/Bird", 0700));
   share(shared);
   for (int i = 0; i < 9; i++)
      rand_r(&seed); /* near seeds start alike */
   has_battery = rand_r(&seed) % 4;
   ram_in_state = rand_r(&seed) % 2;
   int trouble = rand_r(&seed) % 3;
   if (argc == 5)
      has_battery = true;
   files.size = has_battery;
   files.elems[0].data = battery_file;
   if (argc == 5)
   {
      slots(seed, steps);
      if (running)
         tell(CRASH, 0);
      return 0;
   }
   printf("%d\n", has_battery);
   while (steps--)
   {
      struct claim list[8];
      char id[33], own[64];
      int count = claims(list), pick = rand_r(&seed) % 100;
      bool waiting = next_save(id);
      usleep(5000); /* the times of claims must differ */
      if (pick < 30 && waiting)
      {
         write_one(trouble && pick < 8 ? 1 + rand_r(&seed) % 12 : 0);
         continue;
      }
      if (pick >= 90 && trouble)
      {
         int how = rand_r(&seed) % (trouble + 1);
         if (how == sim->full)
            continue;
         fill_card(how, !(rand_r(&seed) % 3));
         say(FILL_0 + how);
         continue;
      }
      if (pick >= 87 && trouble)
      {
         if (running)
            tell(CRASH, 0);
         clear(true);
         say(BATTERY_DIES);
         continue;
      }
      if (!running)
      {
         if (pick >= 80 && pick < 84)
         {
            bool failed = false;
            for (int i = 0; i < count; i++)
               failed |= list[i].st == 2;
            if (failed)
            {
               requeue_failed();
               say(RETRY);
            }
         }
         else if (pick >= 84 && !count)
            say(POWER_OFF);
         else if (count < 2)
         {
            start_game(++n, rand_r(&seed) % 2);
            say(START);
         }
         continue;
      }
      if (pick < 50)
      {
         if (made == 200)
            break;
         tell(PLAY, ++made);
         say(PLAY);
      }
      else if (pick < 60 && has_battery && live != livebat)
      {
         tell(IN_GAME, 0);
         say(IN_GAME);
      }
      else if (pick < 64 && !in_small)
      {
         tell(INTERVAL, 0);
         say(INTERVAL);
      }
      else if (pick >= 82)
      {
         tell(CRASH, 0);
         clear(false);
         say(CRASH);
      }
      else
      {
         int what = pick < 65 && trouble ? LEAVE_CUT : pick < 69 && trouble && !waiting ? SYNC_CUT : pick < 66 ? LEAVE_LATE :
                    pick < 72 && !waiting ? LEAVE_SYNC : LEAVE;
         if (what == LEAVE_LATE && !waiting)
            what = LEAVE_SYNC;
         tell(what, 1 + rand_r(&seed) % 40);
         sim->cut = sim->stuck = 0;
         snprintf(id, sizeof(id), "%032x", n);
         snprintf(own, sizeof(own), "run/unsaved-%s", id);
         bool over = in_small && what == LEAVE_SYNC && access(own, F_OK);
         clear(false);
         say(what);
         /* ALL SETTINGS: everything is on the card, and RetroArch goes on in the same process. */
         if (over && count < 2 && rand_r(&seed) % 2)
         {
            start_game(n, false);
            say(START);
         }
      }
   }
   if (running)
      tell(CRASH, 0);
   return 0;
}
#endif
