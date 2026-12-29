// SPDX-License-Identifier: GPL-3.0-or-later
/* Which games show the performance display, and how much of it
 * (docs/PERFORMANCE_DISPLAY.md). Plain C: the display (bird-stats.h) reads it
 * and the in-game menu changes it. One choice a line, "<level> <scope>": the
 * scope is "*" (every game), a folder of ROMS, or folder/file of one game.
 * No file: no display. */
#ifndef BIRD_STATS_CHOICE_H
#define BIRD_STATS_CHOICE_H
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#define BIRD_STATS 1

#ifndef BIRD_STATS_CHOICES
#define BIRD_STATS_CHOICES "/storage/bird-data/Bird/state/perf-look"
#endif

enum { BIRD_STATS_OFF, BIRD_STATS_SMALL, BIRD_STATS_MEDIUM, BIRD_STATS_LARGE, BIRD_STATS_LEVELS };
static const char *const bird_stats_names[BIRD_STATS_LEVELS] = { "off", "small", "medium", "large" };

/* In RetroArch, defined in drm_ctx.c by bird-stats.patch. hide() frees the
 * display's plane until the next picture; reload() also reads the choice
 * again, for after the menu changed it. */
void bird_stats_hide(void);
void bird_stats_reload(void);

/* "folder/file" under /roms/, without the member of an archive. */
static inline bool bird_stats_title(const char *content, char *title, size_t size)
{
   const char *at = content ? strstr(content, "/roms/") : NULL, *slash, *end;
   if (!at)
      return false;
   at += 6;
   if (!(slash = strchr(at, '/')) || slash == at)
      return false;
   if (!(end = strchr(slash, '#')))
      end = slash + strlen(slash);
   if ((size_t)(end - at) >= size || memchr(at, '\n', (size_t)(end - at)))
      return false;
   memcpy(title, at, (size_t)(end - at));
   title[end - at] = 0;
   return true;
}

/* One line of the file into its level and scope. */
static inline int bird_stats_line(char *line, const char **scope)
{
   size_t n = strlen(line), word;
   int level;
   while (n && (line[n - 1] == '\n' || line[n - 1] == '\r'))
      line[--n] = 0;
   word = strcspn(line, " ");
   if (!line[word] || !line[word + 1])
      return -1;
   *scope = line + word + 1;
   for (level = 0; level < BIRD_STATS_LEVELS; level++)
      if (strlen(bird_stats_names[level]) == word && !memcmp(line, bird_stats_names[level], word))
         return level;
   return -1;
}

/* The level for a game: its own line, then its folder's, then "*". */
static inline int bird_stats_level(const char *content)
{
   char title[600], line[640];
   const char *scope;
   int best = BIRD_STATS_OFF, rank = 0;
   size_t folder;
   FILE *file;
   if (!bird_stats_title(content, title, sizeof(title)) || !(file = fopen(BIRD_STATS_CHOICES, "re")))
      return BIRD_STATS_OFF;
   folder = strcspn(title, "/");
   while (fgets(line, sizeof(line), file))
   {
      int level = bird_stats_line(line, &scope), this_rank;
      if (level < 0)
         continue;
      this_rank = !strcmp(scope, title) ? 3
         : strlen(scope) == folder && !memcmp(scope, title, folder) ? 2
         : !strcmp(scope, "*") ? 1 : 0;
      if (this_rank && this_rank >= rank)
      {
         rank = this_rank;
         best = level;
      }
   }
   fclose(file);
   return best;
}

/* For this game, or for every game (which also drops this game's own line).
 * The file is replaced whole, and a line that says nothing here stays in it as
 * it is. One that is there but can't be read is left alone. */
static inline bool bird_stats_set(const char *content, int level, bool this_game)
{
   char title[600], line[640], copy[640];
   char temporary[640];
   const char *scope;
   FILE *from, *to;
   bool ok, whole = true;
   int c = 0;
   if (level < 0 || level >= BIRD_STATS_LEVELS || !bird_stats_title(content, title, sizeof(title)))
      return false;
   snprintf(temporary, sizeof(temporary), "%s.new", BIRD_STATS_CHOICES);
   if (!(from = fopen(BIRD_STATS_CHOICES, "re")) && errno != ENOENT)
      return false;
   if (!(to = fopen(temporary, "we")))
   {
      if (from)
         fclose(from);
      return false;
   }
   while (from && c != EOF)
   {
      size_t n = 0;
      bool starts = whole;
      while (n < sizeof(line) - 1 && (c = getc(from)) != EOF)
         if ((line[n++] = (char)c) == '\n')
            break;
      line[n] = 0;
      whole = c == '\n';
      memcpy(copy, line, n + 1);
      if (starts && (whole || c == EOF) && strlen(line) == n && bird_stats_line(copy, &scope) >= 0 &&
          (!strcmp(scope, title) || (!this_game && !strcmp(scope, "*"))))
         continue;
      fwrite(line, 1, n, to);
      if (c == EOF && (n || !starts))
         putc('\n', to);
   }
   ok = !from || !ferror(from);
   if (from)
      ok = !fclose(from) && ok;
   if (!ok)
   {
      fclose(to);
      unlink(temporary);
      return false;
   }
   fprintf(to, "%s %s\n", bird_stats_names[level], this_game ? title : "*");
   ok = !fflush(to) && !fsync(fileno(to)) && !ferror(to);
   ok = !fclose(to) && ok;
   if (ok)
      ok = !rename(temporary, BIRD_STATS_CHOICES);
   if (!ok)
      unlink(temporary);
   return ok;
}
#endif
