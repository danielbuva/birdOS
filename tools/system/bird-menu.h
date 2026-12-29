// SPDX-License-Identifier: GPL-3.0-or-later
/* The in-game menu, RetroArch's side (docs/GAME_MENU.md). bird-menu.patch includes
 * this in runloop.c. bird-fixed-controls sends "BIRD_MENU game" when Menu was tapped,
 * and "BIRD_MENU guide" for Menu and Y. The core isn't called while the menu is open:
 * the main thread waits here, between two frames, where the hotkeys act too.
 *
 * In play this is one comparison a frame.
 *
 * "BIRD_MENU ready" comes when Menu goes down and "BIRD_MENU no" when it turns out to be
 * for something else (docs/GAME_MENU.md, "Ready before the release"). */
#ifndef BIRD_MENU_H
#define BIRD_MENU_H
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <stddef.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <time.h>
#define MENU_HOST
#include "bird-game-menu.h"
/* Each of these brings its own row. */
#if __has_include("bird-stats-choice.h")
#include "bird-stats-choice.h"
#endif

#if __has_include("bird-kept.h")
#include "bird-kept.h"
/* Which of the in-game saves the row shows, the newest first, and its place on the card. */
static int bird_menu_save, bird_menu_save_place;
#endif

/* drm_ctx.c */
int bird_menu_panel_open(void);
bool bird_menu_panel_show(int x, int y, int w, int h);
bool bird_menu_panel_free(void);
void bird_menu_panel_close(void);
#if __has_include("bird-pip.h")
#include <spawn.h>
#include <sys/wait.h>
#include "bird-pip.h"
void bird_pip_wake(void);   /* bird-frame.h, in drm_ctx.c */
#endif

#ifndef BIRD_LOCK
#define BIRD_LOCK "/storage/bird-data/Bird/state/lock"
#endif

static bool bird_menu_locked(void)
{
   return !access(BIRD_LOCK, F_OK) || errno != ENOENT;
}

#ifndef BIRD_SHORTCUTS      /* somebody's own buttons, bird-session.h */
#define BIRD_SHORTCUTS "/storage/bird-data/Bird/state/shortcuts"
#endif

/* The small player (apps/player) became this program because somebody chose ALL
 * SETTINGS there. The first look tells, so an ordinary game asks once and never again. */
#define BIRD_MENU_WISH "BIRD_ALL_SETTINGS"
enum { BIRD_MENU_NOT, BIRD_MENU_GAME, BIRD_MENU_GUIDE, BIRD_MENU_FIRST, BIRD_MENU_SETTINGS, BIRD_MENU_PIP,
   BIRD_MENU_WATCH /* a video window's player runs (docs/PIP.md) */, BIRD_MENU_READY };
static int bird_menu_wanted = BIRD_MENU_FIRST;
/* ALL SETTINGS was opened from our menu, so B on its first page leads back to it. */
static bool bird_menu_from;
/* FAST FORWARD was chosen. runloop.c takes it for one press of its button (bird-menu.patch). */
bool bird_menu_fast;
/* The row the menu opens on, or NULL for the first. */
static const char *bird_menu_at;

static void bird_menu_drop(void);

bool command_bird_menu(command_t *cmd, const char *arg)
{
   (void)cmd;
   if (!strcmp(arg, "ready"))
   {
      if (!bird_menu_wanted)
         bird_menu_wanted = BIRD_MENU_READY;
      return true;
   }
   if (!strcmp(arg, "no"))
   {
      if (bird_menu_wanted == BIRD_MENU_READY)
         bird_menu_wanted = BIRD_MENU_NOT;
      bird_menu_drop();
      return true;
   }
   bird_menu_wanted = !strcmp(arg, "guide") ? BIRD_MENU_GUIDE :
         !strcmp(arg, "pip") ? BIRD_MENU_PIP : BIRD_MENU_GAME;
   return true;
}

/* B in RetroArch's menu, `depth` pages deep: its main page and the quick menu are the
 * two we showed, so B there goes back to ours. menu_driver.c asks (bird-menu.patch). */
bool bird_menu_back(size_t depth)
{
   if (!bird_menu_from || depth > 2)
      return false;
   bird_menu_from   = false;
   bird_menu_at     = "settings";
   bird_menu_wanted = BIRD_MENU_GAME;
   command_event(CMD_EVENT_MENU_TOGGLE, NULL);
   return true;
}

/* The game stands still, so a changed picture has to be asked for. Twice, as one
 * picture may still wait to be shown. */
static void bird_menu_redraw(void)
{
   video_driver_cached_frame();
   video_driver_cached_frame();
}

/* ---- Picture in picture (docs/PIP.md) ---- */
#ifdef BIRD_PIP_H

static struct bird_pip_shared *bird_pip_window;
static pid_t bird_pip_child;
/* The game was muted for the video's sound, not by the person. */
static bool bird_pip_muted;

/* One sound at a time: the video's, or with Y the game's. */
static void bird_pip_sound(bool video)
{
   audio_driver_state_t *audio = audio_state_get_ptr();
   if (video && !audio->mute_enable)
      audio->mute_enable = bird_pip_muted = true;
   else if (!video && bird_pip_muted)
      audio->mute_enable = bird_pip_muted = false;
}

/* However the player ended, the game is heard again. */
static void bird_pip_reap(void)
{
   if (bird_pip_child <= 0 || !waitpid(bird_pip_child, NULL, WNOHANG))
      return;
   bird_pip_child = 0;
   bird_pip_sound(false);
}

/* The window that is open, or NULL. */
static struct bird_pip_shared *bird_pip_open_now(void)
{
   bird_pip_reap();
   if (!bird_pip_alive(bird_pip_window))
   {
      bird_pip_unmap(bird_pip_window);
      bird_pip_window = bird_pip_map(false);
   }
   return bird_pip_alive(bird_pip_window) ? bird_pip_window : NULL;
}

static void bird_pip_start(void)
{
   extern char **environ;
   char *const arguments[] = { (char *)"bird-pip", NULL };
   posix_spawn_file_actions_t files;
   if (posix_spawn_file_actions_init(&files))
      return;
   /* It gets none of the game's files, the display least of all. */
   if (!posix_spawn_file_actions_addclosefrom_np(&files, 3)
         && !posix_spawn(&bird_pip_child, BIRD_PIP_PROGRAM, &files, NULL, arguments, environ))
   {
      static const char hint[] = "Menu + A: move the video";
      bird_pip_wake();
      bird_pip_sound(true);
      runloop_msg_queue_push(hint, sizeof(hint) - 1, 1, 240, true, NULL,
            MESSAGE_QUEUE_ICON_DEFAULT, MESSAGE_QUEUE_CATEGORY_INFO);
   }
   posix_spawn_file_actions_destroy(&files);
}

/* Menu + A: the buttons move the window and the game waits. This program only
 * shows its last picture again, which puts the video's newest one on top
 * (bird-frame.h). bird-pip clears focus when the person goes back. */
static void bird_pip_focus(runloop_state_t *runloop_st)
{
   struct bird_pip_shared *p = bird_pip_open_now();
   bool audio;
   if (!p)
   {
      bird_pip_sound(false);
      return;
   }
#ifdef HAVE_NETWORKING
   /* Netplay began after the window was opened: the game can't stand still for one person. */
   if (!netplay_driver_ctl(RARCH_NETPLAY_CTL_ALLOW_PAUSE, NULL))
      return;
#endif
   /* The same press paused the game, as Menu + A does without a window. */
   command_event(CMD_EVENT_UNPAUSE, NULL);
   video_thread_wait_idle();
   bird_pip_wake();
   command_event(CMD_EVENT_RUMBLE_STOP, NULL);
   audio = command_event(CMD_EVENT_AUDIO_STOP, NULL);
   p->focus = 1;
   /* Asked for again each time: a player that crashed only counts as gone once it is waited for. */
   while ((p = bird_pip_open_now()) && p->focus && !frontend_driver_get_signal_handler_state())
   {
      video_driver_cached_frame();
      poll(NULL, 0, 8);
   }
   if (p)
      p->focus = 0;
   bird_menu_redraw();
   if (!frontend_driver_get_signal_handler_state())
   {
      if (audio)
         command_event(CMD_EVENT_AUDIO_START, NULL);
      bird_pip_sound(p && !p->game_sound);
   }
   runloop_st->frame_time_last   = 0;
   runloop_st->core_runtime_last = cpu_features_get_time_usec();
}
#endif

/* Undo load: from memory, or `path` from before this session. False: nothing to undo. */
static bool bird_menu_unload(char *path, size_t room, char *note, size_t length)
{
   *path = 0;
   strlcpy(note, "BACK TO WHERE YOU WERE BEFORE LOADING", length);
   if (!content_undo_load_buf_is_empty())
      return true;
#ifdef BIRD_KEPT_H
   {
      char automatic[PATH_MAX_LENGTH];
      struct stat st;
      if (runloop_get_savestate_path(automatic, sizeof(automatic), -1)
            && bird_beside_auto(path, room, automatic, "unload") && !stat(path, &st))
      {
         menu_age(note, length, "BACK TO WHERE YOU WERE", st.st_mtime);
         return true;
      }
   }
#else
   (void)room;
#endif
   return false;
}

/* The resume point that this session, begun at the title screen, didn't go on from. */
static bool bird_menu_left(char *path, size_t room)
{
#ifdef BIRD_KEPT_H
   char automatic[PATH_MAX_LENGTH];
   return runloop_get_savestate_path(automatic, sizeof(automatic), -1)
         && bird_title_left(path, room, automatic);
#else
   (void)path; (void)room;
   return false;
#endif
}

static void bird_menu_rows(const struct menu_host *m, const settings_t *settings)
{
   if (core_info_current_supports_savestate())
   {
      char path[PATH_MAX_LENGTH], slot[16], note[64], old[64];
      struct stat st;
      int number  = settings->ints.state_slot;
      bool fresh  = settings->bools.savestate_auto_index;
      bool exists = runloop_get_savestate_path(path, sizeof(path), number) && !stat(path, &st) && st.st_size;
      if (number < 0)
         strlcpy(slot, "AUTO", sizeof(slot));
      else
         snprintf(slot, sizeof(slot), "%d", number);
      if (exists)
      {
         menu_age(note, sizeof(note), "SAVED", st.st_mtime);
         menu_replaces(old, sizeof(old), st.st_mtime);
      }
      if (bird_menu_left(path, sizeof(path)))
      {
         char left[64] = "WHERE YOU LEFT THIS GAME";
         if (!stat(path, &st))
            menu_age(left, sizeof(left), "WHERE YOU WERE", st.st_mtime);
         menu_row(m, "left", "LAST POSITION", "", "k", left);
      }
      menu_row(m, "save", "SAVE STATE", fresh ? "NEW" : slot, fresh ? "k" : "k<",
            fresh ? "OLDER SAVES ARE KEPT" : exists ? old : "THIS SLOT IS EMPTY");
      menu_row(m, "load", "LOAD STATE", slot, exists ? "k<" : "k<x", exists ? note : "THIS SLOT IS EMPTY");
      if (bird_menu_unload(path, sizeof(path), note, sizeof(note)))
         menu_row(m, "unload", "UNDO LOAD", "", *path ? "k!" : "k", note);
      if (!content_undo_save_buf_is_empty())
         menu_row(m, "unsave", "UNDO SAVE", "", "k", "RESTORES THE PREVIOUS SAVE STATE");
   }
#ifdef BIRD_KEPT_H
   {
      struct bird_game_save saves[BIRD_GAME_SAVES];
      char place[32], note[64];
      int count = access(BIRD_KEPT_ROW, F_OK) ? 0 : bird_game_saves(saves);
      if (count)
      {
         bird_menu_save       = (bird_menu_save % count + count) % count;
         bird_menu_save_place = saves[bird_menu_save].place;
         snprintf(place, sizeof(place), kit_word("%d OF %d"), bird_menu_save + 1, count);
         menu_age(note, sizeof(note), "SAVED", saves[bird_menu_save].written);
         menu_row(m, "games", "IN-GAME SAVES", place, count > 1 ? "<!" : "!", note);
      }
   }
#endif
   if (!runloop_state_get_ptr()->fastmotion_override.current.inhibit_toggle)
      menu_row(m, "fast", "FAST FORWARD", runloop_state_get_ptr()->flags & RUNLOOP_FLAG_FASTMOTION ? "ON" : "OFF", "k",
            access(BIRD_SHORTCUTS, F_OK) ? "GAME SHORTCUT: MENU + R2" : "");
   if (bird_song_can())
      menu_row(m, "song", "KEEP THIS SONG", "", "k", "ADDS IT TO LISTEN");
#ifdef BIRD_STATS
   menu_row(m, "stats", "SHOW STATS", bird_stats_names[bird_stats_level(path_get(RARCH_PATH_CONTENT))],
         "<", "FPS AND SYSTEM INFO ON SCREEN");
#endif
#if __has_include("bird-zoom.h")
   menu_row(m, "zoom", "ZOOM", bird_zoom_name(&bird_zoom), "<", MENU_ZOOM_NOTE);
#endif
#ifdef BIRD_PIP_H
   if (bird_pip_open_now())
      menu_row(m, "pip", "VIDEO WINDOW", "ON", "", "MENU + A MOVES IT. A HERE CLOSES IT");
   else if (bird_pip_room(path_get(RARCH_PATH_CONTENT)) && bird_pip_offered())
      menu_row(m, "pip", "VIDEO WINDOW", "", "", "PLAYS YOUR LAST VIDEO OVER THE GAME");
#endif
   menu_row(m, "reset", "RESTART GAME", "", "!", "UNSAVED PROGRESS WILL BE LOST");
   menu_row(m, "settings", "ALL SETTINGS", "", "", "PICTURE, BUTTONS, CHEATS, DISCS, THIS SYSTEM'S OPTIONS");
   menu_send(m, "go");
}

/* Places 0 to 9 go round. Somebody with more of them, or with automatic
 * numbers, walks along all. */
static void bird_menu_slot(settings_t *settings, int by)
{
   int slot  = settings->ints.state_slot;
   bool more = settings->bools.savestate_auto_index || slot > 9;
   slot += by;
   if (slot < 0)
      slot = more ? 0 : 9;
   else if (slot > (more ? 999 : 9))
      slot = more ? 999 : 0;
   configuration_set_int(settings, settings->ints.state_slot, slot);
}

static void bird_menu_turn(settings_t *settings, const char *id, int by)
{
#ifdef BIRD_STATS
   if (!strcmp(id, "stats"))
   {
      const char *content = path_get(RARCH_PATH_CONTENT);
      int levels = (int)ARRAY_SIZE(bird_stats_names);
      bird_stats_set(content, (bird_stats_level(content) + by + levels) % levels, true);
      return;
   }
#endif
#if __has_include("bird-zoom.h")
   if (!strcmp(id, "zoom"))
   {
      if (bird_zoom_word(&bird_zoom, by < 0 ? "back" : "next"))
      {
         video_driver_apply_state_changes();
         bird_menu_redraw();
      }
      return;
   }
#endif
#ifdef BIRD_KEPT_H
   if (!strcmp(id, "games"))
      bird_menu_save -= by;   /* left is older, as with the slots */
#endif
   if (!strcmp(id, "save") || !strcmp(id, "load"))
      bird_menu_slot(settings, by);
}

static void bird_menu_pick(const char *id)
{
   if (!strcmp(id, "save"))
      command_event(CMD_EVENT_SAVE_STATE, NULL);
   else if (!strcmp(id, "load"))
      command_event(CMD_EVENT_LOAD_STATE, NULL);
   else if (!strcmp(id, "unload") && !content_undo_load_buf_is_empty())
      command_event(CMD_EVENT_UNDO_LOAD_STATE, NULL);
#ifdef BIRD_KEPT_H
   else if (!strcmp(id, "unload"))
   {
      char path[PATH_MAX_LENGTH], note[64];
      if (bird_menu_unload(path, sizeof(path), note, sizeof(note)))
         content_load_state(path, false, -1);
   }
   else if (!strcmp(id, "left"))
   {
      char path[PATH_MAX_LENGTH];
      if (bird_menu_left(path, sizeof(path)))
         content_load_state(path, false, -1);
   }
   else if (!strcmp(id, "games"))
   {
      static const char no[] = "This in-game save couldn't be loaded.";
      if (!content_load_game_save(bird_menu_save_place))
         runloop_msg_queue_push(no, sizeof(no) - 1, 1, 180, true, NULL,
               MESSAGE_QUEUE_ICON_DEFAULT, MESSAGE_QUEUE_CATEGORY_WARNING);
      bird_menu_save = 0;
   }
#endif
   else if (!strcmp(id, "unsave"))
      command_event(CMD_EVENT_UNDO_SAVE_STATE, NULL);
   else if (!strcmp(id, "fast"))
      bird_menu_fast = true;
   else if (!strcmp(id, "reset"))
      command_event(CMD_EVENT_RESET, NULL);
   else if (!strcmp(id, "settings") && !bird_menu_locked())
   {
      /* Its quick menu, wherever it was left the last time. */
      menu_driver_ctl(RARCH_MENU_CTL_SET_PENDING_QUICK_MENU, NULL);
      command_event(CMD_EVENT_MENU_TOGGLE, NULL);
      bird_menu_from = true;
   }
   else if (!strcmp(id, "song"))
      bird_song_keep();
#ifdef BIRD_PIP_H
   else if (!strcmp(id, "pip"))
   {
      if (bird_pip_open_now())
      {
         kill(bird_pip_window->pid, SIGTERM);
         bird_pip_sound(false);
      }
      else
         bird_pip_start();
   }
#endif
}

/* ---- Ready before the release ----
 *
 * When Menu goes down, the menu's program starts and draws while the game goes on. A
 * thread waits here for the release, which bird-fixed-controls says to BIRD_MENU_NOW, and
 * puts the menu on the panel at once: the main loop may have to end a frame first. The
 * thread is there only while Menu is held. */
#ifndef BIRD_MENU_NOW
#define BIRD_MENU_NOW "bird-menu-now"      /* an abstract name */
#endif
static struct
{
   struct menu_host m;
   pthread_t thread;
   int now, part[4];
   bool on, told, drawn, seen, gone;
} bird_menu_early;

static void *bird_menu_waits(void *unused)
{
   char text[MENU_MESSAGE], *id;
   (void)unused;
   while (!bird_menu_early.seen && !bird_menu_early.gone)
   {
      struct pollfd p[2] = { { bird_menu_early.now, POLLIN, 0 },
         { bird_menu_early.drawn ? -1 : bird_menu_early.m.socket, POLLIN, 0 } };
      if (poll(p, 2, -1) < 0)
         break;
      if (p[0].revents)
      {
         if (recv(bird_menu_early.now, text, sizeof(text), 0) <= 0)
            break;                         /* bird_menu_early_end */
         menu_send(&bird_menu_early.m, "now");
         bird_menu_early.told = true;
      }
      if (p[1].revents)
      {
         bird_menu_early.drawn = menu_hear(&bird_menu_early.m, text, sizeof(text), &id)
               && !strcmp(text, "show") && menu_part(id, bird_menu_early.part);
         bird_menu_early.gone  = !bird_menu_early.drawn;
      }
      if (bird_menu_early.told && bird_menu_early.drawn)
      {
         int *part = bird_menu_early.part;
         menu_hold(true);
         bird_menu_early.seen = bird_menu_panel_show(part[0], part[1], part[2], part[3]);
         bird_menu_early.gone = !bird_menu_early.seen;
      }
   }
   return NULL;
}

/* From here on only this thread has to do with it. */
static void bird_menu_early_end(void)
{
   shutdown(bird_menu_early.now, SHUT_RDWR);
   pthread_join(bird_menu_early.thread, NULL);
   close(bird_menu_early.now);
   bird_menu_early.on = false;
}

/* The menu isn't wanted after all. Its program has taken nothing yet, so it needn't be asked. */
static void bird_menu_early_forget(void)
{
   int status;
   close(bird_menu_early.m.socket);
   kill(bird_menu_early.m.pid, SIGKILL);
   waitpid(bird_menu_early.m.pid, &status, 0);
   if (bird_menu_early.seen)
      menu_hold(false);
   bird_menu_panel_close();
}

static void bird_menu_drop(void)
{
   if (!bird_menu_early.on)
      return;
   bird_menu_early_end();
   bird_menu_early_forget();
}

static void bird_menu_game(const struct menu_host *m)
{
   char text[MENU_MESSAGE];
   const char *content = path_get(RARCH_PATH_CONTENT);
   if (content && *content)
   {
      /* A game inside an archive goes by the archive's name. */
      int n = snprintf(text, sizeof(text), "game\t%s", content);
      if (n > 0 && n < (int)sizeof(text))
      {
         text[strcspn(text, "#")] = '\0';
         menu_send(m, text);
      }
   }
}

/* Only where a tap would open the menu, and where the game has nothing on its plane. */
static bool bird_menu_early_can(runloop_state_t *runloop_st)
{
   if (  !(runloop_st->flags & RUNLOOP_FLAG_CORE_RUNNING) || (runloop_st->flags & RUNLOOP_FLAG_SHUTDOWN_INITIATED)
       || runloop_st->current_core_type == CORE_TYPE_DUMMY || (menu_state_get_ptr()->flags & MENU_ST_FLAG_ALIVE)
       || bird_resume_waiting() || bird_recap_on() || bird_song_on() || frontend_driver_get_signal_handler_state()
       || !bird_menu_panel_free())
      return false;
#ifdef HAVE_NETWORKING
   if (!netplay_driver_ctl(RARCH_NETPLAY_CTL_ALLOW_PAUSE, NULL))
      return false;
#endif
#ifdef BIRD_PIP_H
   if (bird_pip_child > 0)
      return false;
#endif
#ifdef BIRD_STATS
   if (bird_stats_level(path_get(RARCH_PATH_CONTENT)))
      return false;
#endif
   return true;
}

static void bird_menu_prepare(runloop_state_t *runloop_st, settings_t *settings)
{
   struct sockaddr_un name = { .sun_family = AF_UNIX };
   sigset_t all, before;
   int panel;
   bool ok;
   bird_menu_drop();
   if (!bird_menu_early_can(runloop_st) || (panel = bird_menu_panel_open()) < 0)
      return;
   memset(&bird_menu_early, 0, sizeof(bird_menu_early));
   ok = menu_start(&bird_menu_early.m, panel);
   close(panel);
   if (!ok)
   {
      bird_menu_panel_close();
      return;
   }
   menu_send(&bird_menu_early.m, "wait");
   bird_menu_game(&bird_menu_early.m);
   bird_menu_rows(&bird_menu_early.m, settings);
   memcpy(name.sun_path + 1, BIRD_MENU_NOW, sizeof(BIRD_MENU_NOW) - 1);
   bird_menu_early.now = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
   /* A request to end is for the main thread, which may be asleep in a poll. */
   sigfillset(&all);
   pthread_sigmask(SIG_SETMASK, &all, &before);
   bird_menu_early.on = bird_menu_early.now >= 0
         && !bind(bird_menu_early.now, (struct sockaddr*)&name,
               (socklen_t)(offsetof(struct sockaddr_un, sun_path) + sizeof(BIRD_MENU_NOW)))
         && !pthread_create(&bird_menu_early.thread, NULL, bird_menu_waits, NULL);
   pthread_sigmask(SIG_SETMASK, &before, NULL);
   if (bird_menu_early.on)
      return;
   if (bird_menu_early.now >= 0)
      close(bird_menu_early.now);
   bird_menu_early_forget();
}

/* Nothing happened between the press and here that changes what the menu says. The release
 * may have come before the program had drawn: the rest is as always then. */
static bool bird_menu_early_take(struct menu_host *m, bool guide)
{
   if (!bird_menu_early.on)
      return false;
   bird_menu_early_end();
   if (guide || bird_menu_at || bird_menu_early.gone)
   {
      bird_menu_early_forget();
      return false;
   }
   *m = bird_menu_early.m;
   if (!bird_menu_early.told)
      menu_send(m, "now");
   return true;
}

/* False: no picture for it, or no program. */
static bool bird_menu_run(runloop_state_t *runloop_st, settings_t *settings, bool guide)
{
   struct menu_host m;
   char text[MENU_MESSAGE], picked[16] = "", *id;
   int panel, i, part[4];
   bool audio, ok, ending, unseen = false, quit = false, seen = false, early = bird_menu_early_take(&m, guide);
   if (early && !(seen = bird_menu_early.seen) && bird_menu_early.drawn)
   {
      memcpy(part, bird_menu_early.part, sizeof(part));
      menu_hold(true);
      seen   = bird_menu_panel_show(part[0], part[1], part[2], part[3]);
      unseen = !seen;
   }
   /* The other thread may still be at the last picture, and at its frame's plane. */
   video_thread_wait_idle();
#ifdef BIRD_STATS
   bird_stats_hide();
#endif
   if (!early)
   {
      if ((panel = bird_menu_panel_open()) < 0)
         return false;
      ok = menu_start(&m, panel);
      close(panel);
      if (!ok)
      {
         bird_menu_panel_close();
         return false;
      }
   }
#ifdef BIRD_PIP_H
   if (bird_pip_open_now())
      bird_pip_window->covered = 1;
#endif
   command_event(CMD_EVENT_RUMBLE_STOP, NULL);
   audio = command_event(CMD_EVENT_AUDIO_STOP, NULL);
   if (!early)
      bird_menu_game(&m);
   if (guide)
      menu_send(&m, "guide");
   if (bird_menu_at)
   {
      snprintf(text, sizeof(text), "at\t%s", bird_menu_at);
      menu_send(&m, text);
      bird_menu_at = NULL;
      /* RetroArch's own menu is still the picture behind ours. */
      bird_menu_redraw();
   }
   if (!early)
      bird_menu_rows(&m, settings);
   while (!unseen)
   {
      struct pollfd p = { m.socket, POLLIN, 0 };
      /* A power off or Select+Start ends the game from outside. The time limit is
       * for a signal that comes just before the wait. */
      if (frontend_driver_get_signal_handler_state())
         break;
      if (poll(&p, 1, 500) <= 0)
         continue;
      if (!menu_hear(&m, text, sizeof(text), &id))
         break;
      if (!strcmp(text, "show"))
      {
         if (!seen)
            menu_hold(true);
         if (menu_part(id, part) && bird_menu_panel_show(part[0], part[1], part[2], part[3]))
            seen = true;
         else
            break;
      }
      else if (!strcmp(text, "left") || !strcmp(text, "right"))
      {
         bird_menu_turn(settings, id, *text == 'l' ? -1 : 1);
         bird_menu_rows(&m, settings);
      }
      else if (!strcmp(text, "pick"))
      {
         strlcpy(picked, id, sizeof(picked));
         break;
      }
      else if (!strcmp(text, "quit"))
         quit = true;
   }
   menu_end(&m);
   menu_hold(false);
#ifdef BIRD_PIP_H
   if (bird_pip_window)
      bird_pip_window->covered = 0;
#endif
   /* Quit presses Select and Start for the person. The request to end comes a moment later. */
   for (i = 0; quit && i < 100 && !frontend_driver_get_signal_handler_state(); i++)
      poll(NULL, 0, 5);
   /* A game that ends isn't seen or heard again. The menu stays on the panel until the
    * launcher's picture is under it (drm_ctx.c). */
   ending = frontend_driver_get_signal_handler_state();
   if (!ending)
   {
      bird_menu_panel_close();
#ifdef BIRD_STATS
      bird_stats_reload();
#endif
      if (audio)
         command_event(CMD_EVENT_AUDIO_START, NULL);
   }
   /* The time in the menu is no time in the game. */
   runloop_st->frame_time_last   = 0;
   runloop_st->core_runtime_last = cpu_features_get_time_usec();
   if (*picked)
      bird_menu_pick(picked);
   return seen;
}

static void bird_menu_asked(runloop_state_t *runloop_st, settings_t *settings)
{
   bool guide, wish, locked;
   if (bird_menu_wanted == BIRD_MENU_FIRST)
   {
      bird_menu_wanted = getenv(BIRD_MENU_WISH) ? BIRD_MENU_SETTINGS : BIRD_MENU_NOT;
      unsetenv(BIRD_MENU_WISH);
      if (!bird_menu_wanted)
         return;
   }
   if (bird_menu_wanted == BIRD_MENU_PIP)
   {
      bird_menu_wanted = BIRD_MENU_NOT;
      if ((runloop_st->flags & RUNLOOP_FLAG_CORE_RUNNING) && !(menu_state_get_ptr()->flags & MENU_ST_FLAG_ALIVE))
      {
#ifdef BIRD_PIP_H
         bird_pip_focus(runloop_st);
#endif
      }
      return;
   }
   guide = bird_menu_wanted == BIRD_MENU_GUIDE;
   wish  = bird_menu_wanted == BIRD_MENU_SETTINGS;
   if (!(runloop_st->flags & RUNLOOP_FLAG_CORE_RUNNING) && !(menu_state_get_ptr()->flags & MENU_ST_FLAG_ALIVE))
      return;
   /* The game goes on from its last state in a moment. Then the menu opens. */
   if (bird_resume_waiting())
      return;
   if (bird_recap_on())
      return;
   bird_menu_wanted = BIRD_MENU_NOT;
   if (!bird_menu_at)
      bird_menu_from = false;
   /* A song in Listen is no game. */
   if (bird_song_on())
      return;
   if (runloop_st->current_core_type == CORE_TYPE_DUMMY || (runloop_st->flags & RUNLOOP_FLAG_SHUTDOWN_INITIATED))
      return;
   /* RetroArch's own menu is open: Menu closes it, as it closes ours. */
   if (menu_state_get_ptr()->flags & MENU_ST_FLAG_ALIVE)
   {
      if (!wish)
         command_event(CMD_EVENT_MENU_TOGGLE, NULL);
      return;
   }
   locked = bird_menu_locked();
   if (wish)
   {
      if (!locked)
         command_event(CMD_EVENT_MENU_TOGGLE, NULL);
      return;
   }
#ifdef HAVE_NETWORKING
   /* Another person is in this game. It can't stand still for one of them. */
   if (!netplay_driver_ctl(RARCH_NETPLAY_CTL_ALLOW_PAUSE, NULL))
   {
      if (!locked)
         command_event(CMD_EVENT_MENU_TOGGLE, NULL);
      return;
   }
#endif
   if (!bird_menu_run(runloop_st, settings, guide) && !locked
         && !frontend_driver_get_signal_handler_state())
   {
      RARCH_WARN("[Menu] No in-game menu, RetroArch's own instead.\n");
      command_event(CMD_EVENT_MENU_TOGGLE, NULL);
   }
}

/* At the top of the main loop, only when it was asked for or a video window's player runs. */
static void bird_menu_open(runloop_state_t *runloop_st, settings_t *settings)
{
   if (bird_menu_wanted == BIRD_MENU_READY)
   {
      bird_menu_wanted = BIRD_MENU_NOT;
      bird_menu_prepare(runloop_st, settings);
   }
   else if (bird_menu_wanted != BIRD_MENU_WATCH)
   {
      bird_menu_asked(runloop_st, settings);
      /* It didn't open after all. */
      bird_menu_drop();
   }
#ifdef BIRD_PIP_H
   bird_pip_reap();
   if (!bird_menu_wanted && bird_pip_child > 0)
      bird_menu_wanted = BIRD_MENU_WATCH;
   else if (bird_menu_wanted == BIRD_MENU_WATCH && !bird_pip_child)
      bird_menu_wanted = BIRD_MENU_NOT;
#endif
}
#endif
