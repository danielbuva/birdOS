// SPDX-License-Identifier: GPL-3.0-or-later
/* The in-game menu, RetroArch's side (docs/GAME_MENU.md). bird-menu.patch includes
 * this in runloop.c. bird-fixed-controls sends "BIRD_MENU game" when Menu was tapped,
 * and "BIRD_MENU guide" for Menu and Y. The core isn't called while the menu is open:
 * the main thread waits here, between two frames, where the hotkeys act too.
 *
 * In play this is one comparison a frame. */
#ifndef BIRD_MENU_H
#define BIRD_MENU_H
#include <sys/stat.h>
#include <time.h>
#define MENU_HOST
#include "bird-game-menu.h"
/* Each of these brings its own row. */
#if __has_include("bird-stats-choice.h")
#include "bird-stats-choice.h"
#endif

/* drm_ctx.c */
int bird_menu_panel_open(void);
bool bird_menu_panel_show(int x, int y, int w, int h);
void bird_menu_panel_close(void);

#ifndef BIRD_LOCK
#define BIRD_LOCK "/storage/bird-data/Bird/state/lock"
#endif

/* The small player (apps/player) became this program because somebody chose ALL
 * SETTINGS there. The first look tells, so an ordinary game asks once and never again. */
#define BIRD_MENU_WISH "BIRD_ALL_SETTINGS"
enum { BIRD_MENU_NOT, BIRD_MENU_GAME, BIRD_MENU_GUIDE, BIRD_MENU_FIRST, BIRD_MENU_SETTINGS };
static int bird_menu_wanted = BIRD_MENU_FIRST;

bool command_bird_menu(command_t *cmd, const char *arg)
{
   (void)cmd;
   bird_menu_wanted = !strcmp(arg, "guide") ? BIRD_MENU_GUIDE : BIRD_MENU_GAME;
   return true;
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
         menu_age(old, sizeof(old), "REPLACES THE ONE SAVED", st.st_mtime);
      }
      menu_row(m, "save", "SAVE STATE", fresh ? "NEW" : slot, fresh ? "k" : "k<",
            fresh ? "KEEPS THE OLDER ONES" : exists ? old : "THIS PLACE IS FREE");
      menu_row(m, "load", "LOAD STATE", slot, exists ? "k<" : "k<x", exists ? note : "NOTHING SAVED HERE");
      if (!content_undo_load_buf_is_empty())
         menu_row(m, "unload", "UNDO LOAD", "", "k", "BACK TO WHERE YOU WERE BEFORE LOADING");
      if (!content_undo_save_buf_is_empty())
         menu_row(m, "unsave", "UNDO SAVE", "", "k", "BRINGS BACK THE STATE THAT WAS REPLACED");
   }
   if (bird_song_can())
      menu_row(m, "song", "KEEP THIS SONG", "", "k", "PUTS IT IN LISTEN");
#ifdef BIRD_STATS
   menu_row(m, "stats", "PERFORMANCE", bird_stats_names[bird_stats_level(path_get(RARCH_PATH_CONTENT))],
         "<", "SPEED AND LOAD WHILE YOU PLAY THIS GAME");
#endif
#if __has_include("bird-zoom.h")
   menu_row(m, "zoom", "ZOOM", bird_zoom_name(&bird_zoom), "<", "MENU AND D-PAD MOVE IT, MENU AND R3 CHANGE IT");
#endif
   menu_row(m, "reset", "RESTART GAME", "", "!", "WHAT ISN'T SAVED IN THE GAME IS LOST");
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
         video_driver_apply_state_changes();
      return;
   }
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
   else if (!strcmp(id, "unload"))
      command_event(CMD_EVENT_UNDO_LOAD_STATE, NULL);
   else if (!strcmp(id, "unsave"))
      command_event(CMD_EVENT_UNDO_SAVE_STATE, NULL);
   else if (!strcmp(id, "reset"))
      command_event(CMD_EVENT_RESET, NULL);
   else if (!strcmp(id, "settings") && access(BIRD_LOCK, F_OK))
      command_event(CMD_EVENT_MENU_TOGGLE, NULL);
   else if (!strcmp(id, "song"))
      bird_song_keep();
}

/* False: no picture for it, or no program. */
static bool bird_menu_run(runloop_state_t *runloop_st, settings_t *settings, bool guide)
{
   struct menu_host m;
   char text[MENU_MESSAGE], picked[16] = "", *id;
   const char *content = path_get(RARCH_PATH_CONTENT);
   int panel, i;
   bool audio, ok, ending, quit = false, seen = false;
   /* The other thread may still be at the last picture, and at its frame's plane. */
   video_thread_wait_idle();
#ifdef BIRD_STATS
   bird_stats_hide();
#endif
   if ((panel = bird_menu_panel_open()) < 0)
      return false;
   ok = menu_start(&m, panel);
   close(panel);
   if (!ok)
   {
      bird_menu_panel_close();
      return false;
   }
   command_event(CMD_EVENT_RUMBLE_STOP, NULL);
   audio = command_event(CMD_EVENT_AUDIO_STOP, NULL);
   if (content && *content)
   {
      /* A game inside an archive goes by the archive's name. */
      int n = snprintf(text, sizeof(text), "game\t%s", content);
      if (n > 0 && n < (int)sizeof(text))
      {
         text[strcspn(text, "#")] = '\0';
         menu_send(&m, text);
      }
   }
   if (guide)
      menu_send(&m, "guide");
   bird_menu_rows(&m, settings);
   for (;;)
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
         int part[4];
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

/* At the top of the main loop, only when it was asked for. */
static void bird_menu_open(runloop_state_t *runloop_st, settings_t *settings)
{
   bool guide, wish, locked;
   if (bird_menu_wanted == BIRD_MENU_FIRST)
   {
      bird_menu_wanted = getenv(BIRD_MENU_WISH) ? BIRD_MENU_SETTINGS : BIRD_MENU_NOT;
      unsetenv(BIRD_MENU_WISH);
      if (!bird_menu_wanted)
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
   locked = !access(BIRD_LOCK, F_OK);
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
#endif
