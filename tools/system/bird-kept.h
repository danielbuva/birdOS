/* SPDX-License-Identifier: GPL-3.0-or-later */
/* What a person can go back to in a game, beside the numbered states (docs/DATA_V1.md,
 * "What a game keeps to go back to"). bird-pair.h does it; RetroArch (tasks/task_save.c,
 * bird-menu.h) and the small player (play-saves.h) ask for it through this.
 *
 *   NAME.srm.before-1..6   in-game saves from before a loaded state
 *   NAME.srm.was-1..4      in-game saves from ordinary play
 *   NAME.srm.paused-1..2   in-game saves from before a paused snapshot
 *   NAME.state.unload      the machine and the in-game save from before the last load
 *   NAME.state.left        the resume point that a start at the title screen left behind */
#ifndef BIRD_KEPT_H
#define BIRD_KEPT_H
#include <fcntl.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

struct bird_record;

/* Append the pause places. Existing saved-place numbers keep their meaning. */
enum { BIRD_BEFORE = 6, BIRD_WAS = 4, BIRD_PAUSED = 2,
       BIRD_GAME_SAVES = 1 + BIRD_BEFORE + BIRD_WAS + BIRD_PAUSED };
enum { BIRD_SLOT_LEFT = 1000 };  /* where bird_record_commit() keeps a state: NAME.state.left */

/* ---- In-game saves ---- */

struct bird_game_save
{
   time_t written;      /* when the game wrote it */
   int place;           /* 0: the file itself, held back by a loaded state */
};

/* Newest first. Looks at names and dates only, so a menu can ask. */
int bird_game_saves(struct bird_game_save list[BIRD_GAME_SAVES]);
/* Into the core and on the card. The game starts again from it. The caller is between
 * bird_slot_begin() and bird_slot_end(). */
bool bird_game_save_apply(int place);
/* What the core holds is the save now, whatever a loaded state left held back. */
bool bird_slot_restored(void);
/* Going back to this state, or to Undo load's own (NULL), leads to a moment at which the
 * file was held back itself. Then it still is, and bird_slot_restored() is not asked for. */
bool bird_slot_was_held(const void *state, size_t size);

/* ---- Undo load ---- */

/* The path of NAME.state.auto with another ending. */
static inline bool bird_beside_auto(char *path, size_t room, const char *automatic, const char *ending)
{
   size_t n = strlen(automatic);
   return n > 5 && !strcmp(automatic + n - 5, ".auto") &&
         (size_t)snprintf(path, room, "%.*s.%s", (int)(n - 5), automatic, ending) < room;
}
static inline bool bird_is_unload(const char *path)
{
   size_t n = strlen(path);
   return n > 7 && !strcmp(path + n - 7, ".unload");
}
/* Puts it on the card in the background. `state` stays the caller's: it is let go with
 * bird_unload_free() and with nothing else. */
void bird_unload_keep(const char *automatic, const void *state, size_t size,
      const struct bird_record *before);
/* Is the background still reading it? Then its memory can't be used for another state. */
bool bird_unload_busy(const void *state);
void bird_unload_free(void *state);
void bird_unload_wait(void);

/* ---- Starting at the title screen ---- */

/* The resume point stays unread. The first state that takes its place moves it to
 * NAME.state.left. */
void bird_title_start(void);
/* Did this session begin there? Then the state it could have gone on from, or false. */
bool bird_title_left(char *path, size_t room, const char *automatic);
/* A short look at the title screen: nothing to keep, and the resume point stays as it is. */
bool bird_title_glance(void);

/* The row for the in-game saves shows while this file is there: it still has to be tried on
 * a handheld. The copies are kept without it. */
#ifndef BIRD_KEPT_ROW
#define BIRD_KEPT_ROW "/storage/bird-data/Bird/dev/in-game-saves"
#endif

#ifndef BIRD_TITLE_STATE
#define BIRD_TITLE_STATE "/storage/bird-data/Bird/state/"
#endif
#ifndef BIRD_TITLE_ROMS
#define BIRD_TITLE_ROMS "/storage/roms/"
#endif

static inline size_t bird_title_read(const char *path, char *text, size_t room)
{
   int fd = open(path, O_RDONLY | O_CLOEXEC);
   ssize_t n = fd < 0 ? 0 : read(fd, text, room - 1);
   if (fd >= 0)
      close(fd);
   text[n > 0 ? n : 0] = 0;
   return n > 0 ? (size_t)n : 0;
}

/* Does this game open at its title screen? Its own line in play-choices decides, then its
 * system's, then the setting for all games (docs/MENU.md, "Emulator and power"). */
static inline bool bird_title_wanted(const char *content)
{
   static char text[65536];
   const char *line, *next, *folder;
   char system[96];
   size_t name, length;
   int own = -1, all = -1;
   if (!content || strncmp(content, BIRD_TITLE_ROMS, sizeof(BIRD_TITLE_ROMS) - 1))
      return false;
   folder = content + sizeof(BIRD_TITLE_ROMS) - 1;
   name   = strcspn(content, "#");       /* a game inside an archive goes by the archive */
   length = (size_t)snprintf(system, sizeof(system), "system:%.*s", (int)strcspn(folder, "/"), folder);
   bird_title_read(BIRD_TITLE_STATE "play-choices", text, sizeof(text));
   for (line = text; *line && length < sizeof(system); line = next)
   {
      size_t whole = strcspn(line, "\n"), field = strcspn(line, "\t\n");
      const char *at = line;
      int tabs, *to;
      next = line + whole + (line[whole] != 0);
      to   = field == name && !memcmp(line, content, name) ? &own :
             field == length && !memcmp(line, system, length) ? &all : NULL;
      for (tabs = 0; to && tabs < 4 && at < line + whole; at++)
         tabs += *at == '\t';
      if (!to || tabs < 4)
         continue;
      if (!strncmp(at, "title", 5) && strchr("\t\n", at[5]))
         *to = 1;
      else if (!strncmp(at, "resume", 6) && strchr("\t\n", at[6]))
         *to = 0;
   }
   if (own < 0)
      own = all;
   if (own >= 0)
      return own;
   bird_title_read(BIRD_TITLE_STATE "game-start", text, sizeof(text));
   return !strncmp(text, "title", 5) && (!text[5] || text[5] == '\n');
}
#endif
