/* RetroArch's side of the in-game menu (tools/system/bird-menu.h) with a RetroArch that only
 * writes down what it is asked. argv: what the menu's program does (MENU_PROGRAM is this file). */
#define _GNU_SOURCE
#include <errno.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#define PATH_MAX_LENGTH 4096
#define RARCH_WARN(...) fprintf(stderr, __VA_ARGS__)
#define RUNLOOP_FLAG_CORE_RUNNING 1
#define RUNLOOP_FLAG_SHUTDOWN_INITIATED 2
#define RUNLOOP_FLAG_FASTMOTION 4
#define MENU_ST_FLAG_ALIVE 1
#define BIRD_LOCK (getenv("MENU_TEST_LOCK") ? getenv("MENU_TEST_LOCK") : "/nothing")
enum { CORE_TYPE_DUMMY = 1, RARCH_PATH_CONTENT };
enum event {
   CMD_EVENT_SAVE_STATE, CMD_EVENT_LOAD_STATE, CMD_EVENT_UNDO_LOAD_STATE, CMD_EVENT_UNDO_SAVE_STATE, CMD_EVENT_RESET,
   CMD_EVENT_MENU_TOGGLE, CMD_EVENT_RUMBLE_STOP, CMD_EVENT_AUDIO_STOP, CMD_EVENT_AUDIO_START,
   CMD_EVENT_UNPAUSE
};
#define RARCH_MENU_CTL_SET_PENDING_QUICK_MENU 0
static const char *const names[] = { "save", "load", "unload", "unsave", "reset", "toggle", "still", "quiet", "sound",
   "unpause" };
typedef struct { int unused; } command_t;
typedef struct { struct { int state_slot; } ints; struct { bool savestate_auto_index; } bools; } settings_t;
typedef struct { unsigned flags; int current_core_type; int64_t frame_time_last, core_runtime_last; struct { struct { bool inhibit_toggle; } current; } fastmotion_override; } runloop_state_t;
struct menu_state { unsigned flags; };

static struct menu_state menu_state;
static runloop_state_t runloop = { .flags = RUNLOOP_FLAG_CORE_RUNNING };
static runloop_state_t *runloop_state_get_ptr(void) { return &runloop; }
static volatile sig_atomic_t asked;
static void on_signal(int number) { (void)number; asked = 1; }
static int frontend_driver_get_signal_handler_state(void) { return asked; }
static struct menu_state *menu_state_get_ptr(void) { return &menu_state; }
static bool command_event(enum event what, void *data) { (void)data; printf("%s ", names[what]); return true; }
static const char *path_get(int what) { (void)what; return "/storage/roms/GB/Game.gb"; }
static int64_t cpu_features_get_time_usec(void) { return 1; }
static bool core_info_current_supports_savestate(void) { return true; }
static bool runloop_get_savestate_path(char *path, size_t size, int slot) { (void)path; (void)size; (void)slot; return false; }
static bool content_undo_load_buf_is_empty(void) { return true; }
static bool content_undo_save_buf_is_empty(void) { return true; }
static bool bird_song_can(void) { return false; }
static bool bird_song_on(void) { return false; }
static void bird_song_keep(void) { }
static bool bird_resume_waiting(void) { return false; }
static bool bird_recap_on(void) { return false; }
static void video_thread_wait_idle(void) { }
static void video_driver_cached_frame(void) { printf("frame "); }
static bool menu_driver_ctl(int what, void *data) { (void)data; return !what; }
#define configuration_set_int(settings, name, value) ((name) = (value))
size_t strlcpy(char *to, const char *from, size_t size) { return (size_t)snprintf(to, size, "%s", from); }

typedef struct { bool mute_enable; } audio_driver_state_t;
static audio_driver_state_t audio_state;
static inline audio_driver_state_t *audio_state_get_ptr(void) { return &audio_state; }
#define runloop_msg_queue_push(...) ((void)hint)

#include "bird-menu.h"

int bird_menu_panel_open(void) { return memfd_create("panel", MFD_CLOEXEC); }
bool bird_menu_panel_show(int x, int y, int w, int h) { printf("show "); return x + y + w + h; }
static bool plane_taken;            /* a frame around the game, or the performance display */
bool bird_menu_panel_free(void) { return !plane_taken; }
void bird_menu_panel_close(void) { printf("hide "); }

/* The menu's program: draws, then does what it was told and presses Select and Start as the real one does. */
static int program(const char *what)
{
   char text[MENU_MESSAGE];
   ssize_t n;
   bool waits = false;
   while ((n = recv(MENU_SOCKET_FD, text, sizeof(text) - 1, 0)) > 0)
   {
      if (!strcmp(what, "at") && n > 3 && !memcmp(text, "at\t", 3))
         dprintf(1, " %.*s ", (int)n - 3, text + 3);
      waits |= n == 4 && !memcmp(text, "wait", 4);
      if (n == 2 && !memcmp(text, "go", 2))
         break;
   }
   if (waits && !strcmp(what, "slow"))
      usleep(60000);
   if (waits && !strcmp(what, "dies"))
      return 1;
   (void)!send(MENU_SOCKET_FD, "show\t0\t0\t720\t480", 17, 0);
   if (waits && (recv(MENU_SOCKET_FD, text, sizeof(text), 0) != 3 || memcmp(text, "now", 3)))
      return 1;
   if (waits)
      dprintf(1, "now ");
   usleep(20000);
   if (!strcmp(what, "end"))                       /* Select and Start from outside, or a power off */
      kill(getppid(), SIGTERM);
   else if (!strcmp(what, "save"))
      (void)!send(MENU_SOCKET_FD, "pick\tsave", 9, 0);
   else if (!strcmp(what, "settings"))
      (void)!send(MENU_SOCKET_FD, "pick\tsettings", 13, 0);
   else if (!strcmp(what, "fast"))
      (void)!send(MENU_SOCKET_FD, "pick\tfast", 9, 0);
   else if (strcmp(what, "close") && strcmp(what, "at") && strcmp(what, "slow") && strcmp(what, "dies"))
   {
      (void)!send(MENU_SOCKET_FD, "quit\t", 5, 0);
      if (!strcmp(what, "quit") && !fork())        /* the buttons take a while to become a request */
      {
         close(MENU_SOCKET_FD);
         usleep(30000);
         kill(atoi(getenv("GAME")), SIGTERM);
         _exit(0);
      }
      return 0;
   }
   usleep(!strcmp(what, "end") ? 300000 : 0);
   return 0;
}

#ifdef BIRD_PIP_H
void bird_pip_wake(void) { }

/* The video window's player: refuses its video, or crashes once it has the buttons, or stays. */
static int player(const char *what)
{
   struct bird_pip_shared *p;
   if (!strcmp(what, "refuses") || !(p = bird_pip_map(true)))
      return 1;
   p->pid   = getpid();
   p->magic = BIRD_PIP_MAGIC;
   while (strcmp(what, "crashes") || !p->focus)
      usleep(1000);
   return raise(SIGKILL);
}

static int window(const char *what, runloop_state_t *runloop, settings_t *settings)
{
   int i;
   bird_menu_wanted = BIRD_MENU_NOT;
   setenv("DOES", what, 1);
   bird_menu_pick("pip");
   printf("mute%d ", audio_state.mute_enable);
   for (i = 0; i < 2000 && strcmp(what, "refuses") && !bird_pip_open_now(); i++)
      usleep(1000);
   if (!strcmp(what, "crashes"))
      command_bird_menu(NULL, "pip");
   if (!strcmp(what, "stays"))                    /* and the menu can't open */
   {
      unlink(MENU_PROGRAM);
      command_bird_menu(NULL, "game");
   }
   bird_menu_open(runloop, settings);             /* one round of the main loop, then more of them */
   for (i = 0; i < 200 && bird_menu_wanted; i++, usleep(1000))
      bird_menu_open(runloop, settings);
   printf("mute%d ", audio_state.mute_enable);
   if (bird_pip_open_now())
   {
      printf("covered%d ", bird_pip_window->covered);
      kill(bird_pip_window->pid, SIGKILL);
      for (i = 0; i < 2000 && bird_menu_wanted; i++, usleep(1000))
         bird_menu_open(runloop, settings);
      printf("mute%d ", audio_state.mute_enable);
   }
   printf("wanted%d\n", bird_menu_wanted);
   return 0;
}
#endif

/* bird-fixed-controls: Menu was let go. False: nobody waits for it. */
static bool let_go(void)
{
   struct sockaddr_un name = { .sun_family = AF_UNIX };
   int fd = socket(AF_UNIX, SOCK_DGRAM, 0);
   bool ok;
   memcpy(name.sun_path + 1, BIRD_MENU_NOW, strlen(BIRD_MENU_NOW));
   ok = sendto(fd, "now", 3, 0, (struct sockaddr*)&name,
         (socklen_t)(offsetof(struct sockaddr_un, sun_path) + 1 + strlen(BIRD_MENU_NOW))) == 3;
   close(fd);
   return ok;
}

/* Menu goes down, and then: "tap", "guide" for Menu and Y, "no" for another button,
 * "lost" if the word to the thread is, "taken" if the game uses the plane. */
static int held(const char *then, const char *what, runloop_state_t *runloop, settings_t *settings)
{
   setenv("DOES", what, 1);
   bird_menu_wanted = BIRD_MENU_NOT;
   plane_taken = !strcmp(then, "taken");
   command_bird_menu(NULL, "ready");
   bird_menu_open(runloop, settings);             /* the next round of the main loop */
   usleep(strcmp(what, "slow") ? 40000 : 0);      /* the game goes on */
   printf("up%d ", bird_menu_wanted);
   if (!strcmp(then, "no") || !strcmp(then, "guide"))
      command_bird_menu(NULL, "no");
   else if (strcmp(then, "lost"))
      printf("heard%d ", let_go());
   usleep(strcmp(what, "slow") ? 40000 : 0);
   printf("loop ");
   if (strcmp(then, "no"))
   {
      command_bird_menu(NULL, strcmp(then, "guide") ? "game" : "guide");
      bird_menu_open(runloop, settings);
   }
   printf("left%d heard%d\n", waitpid(-1, NULL, WNOHANG) >= 0, let_go());
   return 0;
}

int main(int argc, char **argv)
{
   char text[16];
   settings_t settings = { .ints = { 0 } };
   struct timespec from, to;
#ifdef BIRD_PIP_H
   if (!strcmp(argv[0], "bird-pip"))
      return player(getenv("DOES"));
   if (argc == 3)
      return window(argv[2], &runloop, &settings);
#endif
   if (argc < 2)
      return program(getenv("DOES"));
   signal(SIGTERM, on_signal);
   snprintf(text, sizeof(text), "%d", (int)getpid());
   setenv("GAME", text, 1);
   setenv("DOES", argv[1], 1);
   setvbuf(stdout, NULL, _IONBF, 0);
   if (argc == 3)
      return held(argv[1], argv[2], &runloop, &settings);
   command_bird_menu(NULL, "game");
   clock_gettime(CLOCK_MONOTONIC, &from);
   bird_menu_open(&runloop, &settings);
   clock_gettime(CLOCK_MONOTONIC, &to);
   /* B in ALL SETTINGS: not from a deeper page, then back to our menu on that row. */
   if (!strcmp(argv[1], "settings"))
   {
      bool deep = bird_menu_back(3), first = bird_menu_back(2), again = bird_menu_back(2);
      printf("deep%d first%d again%d ", deep, first, again);
      fflush(stdout);
      setenv("DOES", "at", 1);
      bird_menu_open(&runloop, &settings);
   }
   if (bird_menu_fast)
      printf("faster ");
   printf("%s%ld\n", asked ? "over " : "", (to.tv_sec - from.tv_sec) * 1000 + (to.tv_nsec - from.tv_nsec) / 1000000);
   return 0;
}
