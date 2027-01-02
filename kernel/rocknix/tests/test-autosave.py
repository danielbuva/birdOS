#!/usr/bin/env python3
"""RetroArch's autosave as bird-pair.patch leaves it: a battery save is written once the game is
through with it, one that never stops is written too, and leaving writes what is there.
The thread's own function runs against a made-up game on a made-up clock. RetroArch itself is
tried by tools/system/check-pairs.py in the build container."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CC = os.environ.get("CC", "cc")
if not shutil.which(CC):
    print("SKIP: needs a C compiler")
    sys.exit(77)
PATCH = Path(__file__).resolve().parents[3] / "tools/system/bird-pair.patch"
new = "".join(line[1:] + "\n" for line in PATCH.read_text().splitlines() if line[:1] in ("+", " ", ""))
start = new.index("/* A game can go on for hours while its card takes nothing.")
function = new[start:new.index("\n}\n", new.index("static void autosave_thread(void *data)", start)) + 3]
header = PATCH.with_name("bird-save.h").read_text()
first = header.index("struct bird_ram_watch {")
function = header[first:header.index("\n}", header.index("static inline bool bird_ram_repeats(")) + 2] + "\n" + function

PROGRAM = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef int slock_t, scond_t;
typedef struct autosave
{
   void *buffer; const void *retro_buffer; char *path;
   slock_t *lock, *cond_lock; scond_t *cond;
   size_t bufsize; unsigned interval; uint8_t dirty; bool quit, discard, compress, retry;
} autosave_t;
static inline void bird_autosave_tick(autosave_t *save);
#define RARCH_LOG(...) ((void)0)
#define RARCH_ERR(...) ((void)0)
#define MESSAGE_QUEUE_ICON_DEFAULT 0
#define MESSAGE_QUEUE_CATEGORY_ERROR 1
#define MESSAGE_QUEUE_CATEGORY_INFO 0
static char told[256];
#define runloop_msg_queue_push(msg, ...) ((void)strcat(strcat(told, msg), "/"))
static void slock_lock(slock_t *l) { assert(!*l); *l = 1; }
static void slock_unlock(slock_t *l) { assert(*l); *l = 0; }

/* The game: 60 pictures a second. From picture `from` on it writes its card, a sector a picture, as often as
 * `saves` says. `still`: pictures in which it stands, as behind the menu. `end`: when it is left. What is 0 never comes. */
enum { SECTORS = 64, SIZE = SECTORS * 128 + 3 };
static struct { unsigned from, saves, still_from, still_to, end, refused_to, slow, counters, every; bool discard, retry; } game;
static unsigned picture, made, writes, tries, protected, at[64];
static unsigned char card[SIZE], file[SIZE], earlier[SIZE];
static autosave_t save;

static bool whole(const unsigned char *p)
{
   for (unsigned i = 1; i < SIZE; i++)
      if (p[i] != *p)
         return false;
   return true;
}
static bool bird_ram_write(const char *path, const void *data, size_t size, bool compress, char *old, bool protect)
{
   assert(size == SIZE && data == save.buffer && !save.cond_lock[0] && !save.lock[0]);
   tries++;
   if (picture < game.refused_to)
      return false;
   if (protect)
   {
      memcpy(earlier, file, size);
      protected++;
   }
   memcpy(file, data, size);
   if (game.slow && !game.counters && !protect)
      assert(whole(file));
   if (game.counters)
      for (unsigned i = 2; i + 1 < SIZE; i++)
         assert(file[i] == file[1]);
   at[writes++ % 64] = picture;
   return true;
}
static bool scond_wait_timeout(scond_t *cond, slock_t *lock, int64_t us)
{
   assert(*lock && us > 0 && us <= 10000000);
   for (int64_t n = us * 60 / 1000000; n; n--)
   {
      if (++picture == game.end)
      {
         save.quit = true;
         save.discard = game.discard;
         break;
      }
      if (game.still_from && picture >= game.still_from && picture < game.still_to)
         continue;
      unsigned frame = picture - (picture >= game.still_to ? game.still_to - game.still_from : 0);
      if (game.every && frame > 600 && (frame - 600) % game.every)
         continue;
      if (frame >= game.from && made < game.saves * SECTORS &&
            (!game.slow || (frame - game.from) % game.slow == 0))
      {
         unsigned sector = made % SECTORS;
         memset(card + sector * 128, made / SECTORS + 1, sector == SECTORS - 1 ? 131 : 128);
         made++;
      }
      if (game.counters & 1) card[0] = (unsigned char)(picture / 2);
      if (game.counters & 2) card[SIZE - 1] = (unsigned char)(picture / 2);
      bird_autosave_tick(&save);
   }
   return true;
}
""" + function + r"""
static void run(void)
{
   static slock_t locks[2]; static scond_t cond; static unsigned char copy[SIZE];
   picture = made = writes = tries = protected = 0;
   *told = 0;
   memset(earlier, 0xa5, SIZE); memset(card, 0, SIZE); memset(file, 0, SIZE); memset(copy, 0, SIZE);
   save = (autosave_t){ .buffer = copy, .retro_buffer = card, .lock = locks, .cond_lock = locks + 1, .cond = &cond,
                        .bufsize = SIZE, .interval = 10, .retry = game.retry };
   autosave_thread(&save);
   assert(!locks[0] && !locks[1]);
}
#define GAME(...) (game = (__typeof__(game)){ __VA_ARGS__ }, run())

int main(void)
{
   /* Wherever the ten seconds end in a save, and whenever the power goes after that. */
   for (unsigned from = 500; from <= 700; from++)
   {
      GAME(.from = from, .saves = 1, .end = 2000, .discard = true);
      assert(writes == 1 && whole(file) && *file == 1);
      assert(at[0] >= from + 63 && at[0] <= from + 63 + 720);
   }
   /* It never stops: every ten seconds all the same, and the first time eight later. */
   GAME(.from = 1, .saves = 1000, .end = 3000, .discard = true);
   assert(writes == 4 && at[0] == 1080 && at[1] == 1680 && at[2] == 2280 && at[3] == 2880);
   GAME(.end = 3000);
   assert(!tries);
   /* A load that failed to publish the battery restarts the writer with the
    * current bytes already in its buffer. The game need not change them. */
   GAME(.retry = true, .refused_to = 1200, .end = 2000, .discard = true);
   assert(tries == 2 && writes == 1 && at[0] == 1200);
   /* Left in any moment: what the game holds is written, unless the end does it itself. */
   for (unsigned end = 560; end <= 760; end++)
   {
      GAME(.from = 580, .saves = 1, .end = end);
      assert(!memcmp(file, card, SIZE) && writes == (end > 580));
      GAME(.from = 580, .saves = 1, .end = end, .discard = true);
      assert(whole(file));
   }
   /* It stands behind the menu in the middle of a save. A short look there is waited out. */
   GAME(.from = 580, .saves = 1, .still_from = 610, .still_to = 910, .end = 2000, .discard = true);
   assert(writes == 1 && whole(file) && *file == 1 && at[0] <= 1080);
   assert(!protected);
   /* A complete save, then the menu indefinitely. Power loss skips the
    * closing flush. Seven checks are too early, eight are enough. */
   GAME(.from = 500, .saves = 1, .still_from = 601, .still_to = 9999, .end = 1080, .discard = true);
   assert(!tries);
   GAME(.from = 500, .saves = 1, .still_from = 601, .still_to = 9999, .end = 3000, .discard = true);
   assert(writes == 1 && whole(file) && *file == 1 && at[0] <= 1080);
   assert(protected == 1 && at[0] == 1080 && whole(earlier) && !*earlier);
   GAME(.from = 500, .saves = 1, .still_from = 601, .still_to = 9999, .end = 3000);
   assert(writes == 1 && protected == 1 && at[0] == 1080);
   /* The menu may already be open when the first comparison is due. */
   GAME(.from = 500, .saves = 1, .still_from = 570, .still_to = 9999, .end = 1081, .discard = true);
   assert(writes == 1 && protected == 1 && at[0] == 1080 && whole(file) && *file == 1);
   /* A refused publication must keep requiring the earlier copy. */
   GAME(.from = 500, .saves = 1, .still_from = 601, .still_to = 9999, .end = 3000,
         .refused_to = 1200, .discard = true);
   assert(tries == 2 && writes == 1 && protected == 1 && at[0] == 1680);
   /* After a refusal the same bytes can be written normally only once
    * enough game frames have confirmed them. A short resume is not enough. */
   GAME(.from = 500, .saves = 1, .still_from = 601, .still_to = 1650, .end = 1800,
         .refused_to = 1200, .discard = true);
   assert(tries == 2 && writes == 1 && protected == 1 && whole(file) && *file == 1);
   GAME(.from = 500, .saves = 1, .still_from = 601, .still_to = 1600, .end = 1800,
         .refused_to = 1200, .discard = true);
   assert(tries == 2 && writes == 1 && !protected && whole(file) && *file == 1);
   /* One frame each check is slow progress, even below the comparison threshold. */
   GAME(.from = 580, .saves = 1, .every = 60, .end = 2000, .discard = true);
   assert(!tries);
   /* The last ten pictures may have finished the save or stopped part
    * way through. Preserve the earlier file and take the latest bytes. */
   for (unsigned from = 538; from <= 600; from++)
   {
      GAME(.from = from, .saves = 1, .still_from = 611, .still_to = 2011, .end = 2000, .discard = true);
      assert(writes == 1 && at[0] == 1140 && !memcmp(file, card, SIZE));
      assert(protected == 1 && whole(earlier) && !*earlier);
      GAME(.from = from, .saves = 1, .still_from = 611, .still_to = 2011, .end = 3200, .discard = true);
      assert(writes == 1 + (from + 63 > 610) && whole(file) && *file == 1);
      assert(protected == 1 && whole(earlier) && !*earlier);
   }
   /* Each sector takes up to half a second. The eighth look still finds
    * the game writing new sectors. No partial save, even for one interval. */
   for (unsigned step = 10; step <= 30; step++)
   {
      GAME(.from = 580, .saves = 1, .slow = step, .end = 1082, .discard = true);
      assert(!writes);
      GAME(.from = 580, .saves = 1, .slow = step, .end = 3333, .discard = true);
      assert(writes == 1 && whole(file) && *file == 1);
      /* A pause just after a look can leave only one frame before the
       * next look. A paused snapshot must retain the earlier save,
       * and the game must finish saving after the menu closes. */
      for (unsigned halt = 601; halt <= 1170; halt += 3)
      {
         GAME(.from = 580, .saves = 1, .slow = step, .still_from = halt,
               .still_to = halt + 1411, .end = 6000, .discard = true);
         assert(writes == 1 + protected && whole(file) && *file == 1);
         assert(!protected || (whole(earlier) && !*earlier));
      }
      /* A counter at either or both ends of the very same file. */
      for (unsigned mask = 1; mask <= 3; mask++)
      {
         GAME(.from = 580, .saves = 1, .slow = step, .counters = mask, .end = 3333, .discard = true);
         assert(writes && file[1] == 1);
      }
   }
   /* Refused: tried every ten seconds and told once, then told that it is there. */
   GAME(.from = 100, .saves = 1, .end = 6000, .refused_to = 3000, .discard = true);
   assert(tries == 5 && writes == 1 && whole(file));
   assert(!strcmp(told, "The card didn't store this game's save. Trying again./This game's save is on the card now./"));
   puts("ok");
}
"""

with tempfile.TemporaryDirectory(prefix="bird-autosave-") as tmp:
    source, tool = Path(tmp, "autosave.c"), Path(tmp, "autosave")
    source.write_text(PROGRAM)
    subprocess.run([CC, "-std=gnu11", "-O1", "-g", "-Wall", "-Werror", "-fsanitize=address,undefined",
                    "-fno-sanitize-recover=all", source, "-o", tool], check=True)
    assert subprocess.check_output([tool], text=True) == "ok\n"
print("ok: whole saves, a game that never stops, leaving, a protected pause, a card that refuses")
