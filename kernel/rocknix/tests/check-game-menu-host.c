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
#define MENU_ST_FLAG_ALIVE 1
#define BIRD_LOCK "/nothing"
enum { CORE_TYPE_DUMMY = 1, RARCH_PATH_CONTENT };
enum event {
   CMD_EVENT_SAVE_STATE, CMD_EVENT_LOAD_STATE, CMD_EVENT_UNDO_LOAD_STATE, CMD_EVENT_UNDO_SAVE_STATE, CMD_EVENT_RESET,
   CMD_EVENT_MENU_TOGGLE, CMD_EVENT_RUMBLE_STOP, CMD_EVENT_AUDIO_STOP, CMD_EVENT_AUDIO_START
};
#define RARCH_MENU_CTL_SET_PENDING_QUICK_MENU 0
static const char *const names[] = { "save", "load", "unload", "unsave", "reset", "toggle", "still", "quiet", "sound" };
typedef struct { int unused; } command_t;
typedef struct { struct { int state_slot; } ints; struct { bool savestate_auto_index; } bools; } settings_t;
typedef struct { unsigned flags; int current_core_type; int64_t frame_time_last, core_runtime_last; } runloop_state_t;
struct menu_state { unsigned flags; };

static struct menu_state menu_state;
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

#include "bird-menu.h"

int bird_menu_panel_open(void) { return memfd_create("panel", MFD_CLOEXEC); }
bool bird_menu_panel_show(int x, int y, int w, int h) { printf("show "); return x + y + w + h; }
void bird_menu_panel_close(void) { printf("hide "); }

/* The menu's program: draws, then does what it was told and presses Select and Start as the real one does. */
static int program(const char *what)
{
   char text[MENU_MESSAGE];
   ssize_t n;
   while ((n = recv(MENU_SOCKET_FD, text, sizeof(text) - 1, 0)) > 0)
   {
      if (!strcmp(what, "at") && n > 3 && !memcmp(text, "at\t", 3))
         dprintf(1, " %.*s ", (int)n - 3, text + 3);
      if (n == 2 && !memcmp(text, "go", 2))
         break;
   }
   (void)!send(MENU_SOCKET_FD, "show\t0\t0\t720\t480", 17, 0);
   usleep(20000);
   if (!strcmp(what, "end"))                       /* Select and Start from outside, or a power off */
      kill(getppid(), SIGTERM);
   else if (!strcmp(what, "save"))
      (void)!send(MENU_SOCKET_FD, "pick\tsave", 9, 0);
   else if (!strcmp(what, "settings"))
      (void)!send(MENU_SOCKET_FD, "pick\tsettings", 13, 0);
   else if (strcmp(what, "close") && strcmp(what, "at"))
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

int main(int argc, char **argv)
{
   char text[16];
   runloop_state_t runloop = { .flags = RUNLOOP_FLAG_CORE_RUNNING };
   settings_t settings = { .ints = { 0 } };
   struct timespec from, to;
   if (argc < 2)
      return program(getenv("DOES"));
   signal(SIGTERM, on_signal);
   snprintf(text, sizeof(text), "%d", (int)getpid());
   setenv("GAME", text, 1);
   setenv("DOES", argv[1], 1);
   setvbuf(stdout, NULL, _IONBF, 0);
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
   printf("%s%ld\n", asked ? "over " : "", (to.tv_sec - from.tv_sec) * 1000 + (to.tv_nsec - from.tv_nsec) / 1000000);
   return 0;
}
