/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Last time (docs/LAST_TIME.md): a game that was left alone for a week starts
 * with a short film of how the last session ended. Included by save.c, which has
 * the card's file functions. kernel/rocknix/tests/recap-host.c includes it too.
 *
 * While a game runs, every EVERY pictures one small copy goes into a ring in
 * /run/bird, a plain mapped file, so nothing is left to do when the game ends:
 * the exit moves the file into its claim. Once the state is on the card and the
 * menu is back, a process that nobody waits for writes the film beside it. A
 * power off drops what isn't written. The film names the state it belongs to.
 * Any other state plays no film.
 *
 * Pictures, not the emulator run again: that takes no second core, and what the
 * person saw is what they get.
 *
 * Off unless the card has Bird/state/last-time with the word "on". A game asks
 * for that when the first picture is due, never while it starts. */
#include <dirent.h>
#include <limits.h>
#include <signal.h>
#include <stddef.h>
#include <sys/mman.h>
#include <time.h>
#ifndef BIRD_RECAP_WORD
#define BIRD_RECAP_WORD "/storage/bird-data/Bird/state/last-time"
#endif
#ifndef BIRD_RECAP_RING
#define BIRD_RECAP_RING BIRD_SAVE_RUN "/recap"
#endif
#define BIRD_RECAP_END ".film"

enum
{
   BIRD_FILM       = 48,       /* pictures */
   BIRD_FILM_W     = 240,
   BIRD_FILM_H     = 160,
   BIRD_FILM_EVERY = 150,      /* 2.5 s of play, so a film covers two minutes */
   BIRD_FILM_MS    = 125,      /* and takes six seconds */
   BIRD_FILM_LEAST = 8,        /* less isn't worth waiting for */
   BIRD_FILM_AWAY  = 7 * 24 * 3600
};

struct bird_film
{
   char tag[8];
   uint32_t state;      /* the state it belongs to, by its checksum */
   uint32_t from;       /* ring only: the state this session went on from */
   uint32_t taken;      /* ring: pictures so far. Card: pictures in the file */
   uint32_t reserved;
   struct { uint16_t w, h; } size[BIRD_FILM];
   /* Slots of W x H on the ring, one after the other on the card. RGB565. */
   uint16_t pixels[];
};
#define BIRD_FILM_SLOT ((size_t)BIRD_FILM_W * BIRD_FILM_H)
#define BIRD_FILM_RING (sizeof(struct bird_film) + BIRD_FILM * BIRD_FILM_SLOT * 2)
#define BIRD_FILM_TAG "BIRDFLM1"

/* Pictures until one is due. The only thing a game pays for. */
int bird_recap_due = BIRD_FILM_EVERY;
static struct bird_film *recap_ring;
static int recap_fd = -1;
static uint32_t recap_from;
static void *recap_frame;    /* the film's picture at the core's size */

/* A setting with one word: on. */
static bool bird_word_on(const char *path)
{
   char word[8];
   int fd = open(path, O_RDONLY | O_CLOEXEC);
   ssize_t n = fd < 0 ? 0 : read(fd, word, sizeof(word));
   if (fd >= 0)
      close(fd);
   return n >= 2 && !memcmp(word, "on", 2) && (n == 2 || word[2] == '\n');
}

static bool bird_recap_begin(void)
{
   void *map;
   if (!bird_word_on(BIRD_RECAP_WORD))
      return false;
   unlink(BIRD_RECAP_RING);   /* of a game that crashed */
   recap_fd = open(BIRD_RECAP_RING, O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
   if (recap_fd < 0)
      return false;
   map = ftruncate(recap_fd, BIRD_FILM_RING) || posix_fallocate(recap_fd, 0, sizeof(struct bird_film)) ?
      MAP_FAILED : mmap(NULL, BIRD_FILM_RING, PROT_READ | PROT_WRITE, MAP_SHARED, recap_fd, 0);
   if (map == MAP_FAILED)
   {
      unlink(BIRD_RECAP_RING);
      return false;
   }
   recap_ring = (struct bird_film*)map;
   memcpy(recap_ring->tag, BIRD_FILM_TAG, 8);
   recap_ring->from = recap_from;
   return true;
}

/* One small copy of the core's picture. Main thread, only when one is due and
 * only for cores that draw with the CPU. bytes: 2 or 4 for a pixel. */
void bird_recap_take(const void *data, unsigned w, unsigned h, size_t pitch,
      unsigned bytes, bool rgb1555)
{
   unsigned to_w = w, to_h = h, slot, x, y;
   uint32_t step, sx, sy;
   uint16_t *out;
   bird_recap_due = BIRD_FILM_EVERY;
   /* The game has drawn since the film, so nothing shows this any more. */
   free(recap_frame);
   recap_frame = NULL;
   if (!recap_ring && !bird_recap_begin())
   {
      bird_recap_due = INT_MAX;
      return;
   }
   if (!w || !h || w > 4096 || h > 4096)
      return;
   /* The same step both ways, so the shape stays. 16.16 */
   step = 1 << 16;
   if (w > BIRD_FILM_W)
      step = (w << 16) / BIRD_FILM_W;
   if (h > BIRD_FILM_H && (h << 16) / BIRD_FILM_H > step)
      step = (h << 16) / BIRD_FILM_H;
   if (step > 1 << 16)
   {
      to_w = MIN(((uint64_t)w << 16) / step, BIRD_FILM_W);
      to_h = MIN(((uint64_t)h << 16) / step, BIRD_FILM_H);
      if (!to_w || !to_h)
         return;
   }
   slot = recap_ring->taken % BIRD_FILM;
   out  = recap_ring->pixels + slot * BIRD_FILM_SLOT;
   /* Memory for one picture at a time, so no frame pays for all of them, and
    * asked for here: writing into a full /run would end the game. */
   if (recap_ring->taken < BIRD_FILM && posix_fallocate(recap_fd,
            (char*)out - (char*)recap_ring, BIRD_FILM_SLOT * 2))
      return;
   for (y = 0, sy = step / 2; y < to_h; y++, sy += step)
   {
      const uint8_t *row = (const uint8_t*)data + (sy >> 16) * pitch;
      if (bytes == 4)
         for (x = 0, sx = step / 2; x < to_w; x++, sx += step)
         {
            uint32_t p = ((const uint32_t*)row)[sx >> 16];
            *out++ = (p >> 8 & 0xf800) | (p >> 5 & 0x7e0) | (p >> 3 & 0x1f);
         }
      else if (rgb1555)
         for (x = 0, sx = step / 2; x < to_w; x++, sx += step)
         {
            uint16_t p = ((const uint16_t*)row)[sx >> 16];
            *out++ = (p << 1 & 0xffc0) | (p & 0x1f);
         }
      else
         for (x = 0, sx = step / 2; x < to_w; x++, sx += step)
            *out++ = ((const uint16_t*)row)[sx >> 16];
   }
   recap_ring->size[slot].w = to_w;
   recap_ring->size[slot].h = to_h;
   recap_ring->taken++;
}

/* The closing game's film goes with its state. One that was left before its
 * first picture hands on the film of the state it started from. */
static void bird_recap_leave(const char *claim)
{
   char file[96];
   bool early = recap_from && bird_recap_due > 0 && bird_recap_due <= BIRD_FILM_EVERY;
   if (!recap_ring && !(early && bird_recap_begin()))
      return;
   snprintf(file, sizeof(file), "%s/recap", claim);
   if (!rename(BIRD_RECAP_RING, file))
      recap_ring = NULL;
}

/* A game that left nothing behind takes its ring along. */
void bird_recap_drop(void)
{
   if (recap_ring)
      unlink(BIRD_RECAP_RING);
   recap_ring = NULL;
}

static bool bird_film_ok(const struct bird_film *film)
{
   uint32_t i;
   if (memcmp(film->tag, BIRD_FILM_TAG, 8))
      return false;
   for (i = 0; i < MIN(film->taken, (uint32_t)BIRD_FILM); i++)
      if (!film->size[i].w || film->size[i].w > BIRD_FILM_W ||
            !film->size[i].h || film->size[i].h > BIRD_FILM_H)
         return false;
   return true;
}

static size_t bird_film_pixels(const struct bird_film *film, uint32_t i)
{
   return (size_t)film->size[i].w * film->size[i].h;
}

/* The film of this state, whole, or NULL. */
static struct bird_film *bird_film_open(const char *path, uint32_t state)
{
   char file[PATH_MAX_LENGTH + 8];
   struct bird_film *film;
   rzipstream_t *zip;
   size_t size = 0;
   uint32_t i;
   if ((size_t)snprintf(file, sizeof(file), "%s" BIRD_RECAP_END, path) >= sizeof(file) ||
         !(zip = rzipstream_open(file, RETRO_VFS_FILE_ACCESS_READ)))
      return NULL;
   if ((film = (struct bird_film*)malloc(BIRD_FILM_RING)) &&
         rzipstream_read(zip, film, sizeof(*film)) == (int64_t)sizeof(*film) &&
         film->state == state && film->taken <= BIRD_FILM && bird_film_ok(film))
   {
      for (i = 0; i < film->taken; i++)
         size += bird_film_pixels(film, i) * 2;
      if (size && rzipstream_read(zip, film->pixels, size) == (int64_t)size)
      {
         rzipstream_close(zip);
         return film;
      }
   }
   free(film);
   rzipstream_close(zip);
   return NULL;
}

/* The writer, once the state is on the card: the ring leaves the claim, with the
 * state and the path it belongs to. That is a write and a rename in RAM, so
 * neither a power off nor the next save waits for a film. */
static void bird_recap_pass(const char *claim, const char *path, uint32_t state)
{
   char file[96], to[96];
   struct timespec now;
   struct stat st;
   size_t n = strlen(path);
   int fd;
   snprintf(file, sizeof(file), "%s/recap", claim);
   if ((fd = open(file, O_WRONLY | O_CLOEXEC | O_NOFOLLOW)) < 0)
      return;
   clock_gettime(CLOCK_BOOTTIME, &now);
   snprintf(to, sizeof(to), BIRD_SAVE_RUN "/film-%011lld%09ld", (long long)now.tv_sec, now.tv_nsec);
   /* A run that was cut may have added the path already. */
   if (!fstat(fd, &st) && (uint64_t)st.st_size >= BIRD_FILM_RING && !ftruncate(fd, BIRD_FILM_RING) &&
         pwrite(fd, &state, sizeof(state), offsetof(struct bird_film, state)) == sizeof(state) &&
         pwrite(fd, path, n, BIRD_FILM_RING) == (ssize_t)n)
      rename(file, to);
   close(fd);
}

/* Only a film's own process has this, for TERM: a power off gets the card back
 * at once, and what was written of the film is gone. */
static char recap_stage[PATH_MAX_LENGTH + 32];
static void bird_recap_stop(int number)
{
   (void)number;
   if (*recap_stage)
      unlink(recap_stage);
   _exit(0);
}

/* The packed film from RAM to the card, in pieces small enough that TERM never
 * waits for more than one. */
static bool bird_recap_land(const char *from, const char *to)
{
   static char data[65536];
   struct bird_save *save;
   sigset_t term, before;
   off_t at = 0;
   ssize_t n = -1;
   bool ok;
   int fd = open(from, O_RDONLY | O_CLOEXEC);
   sigemptyset(&term);
   sigaddset(&term, SIGTERM);
   sigprocmask(SIG_BLOCK, &term, &before);
   if ((save = bird_save_begin(to, false)))
      snprintf(recap_stage, sizeof(recap_stage), "%s", save->stage);
   sigprocmask(SIG_SETMASK, &before, NULL);
   ok = save && fd >= 0;
   while (ok && (n = read(fd, data, sizeof(data))) > 0)
   {
      ok  = bird_save_chunk(save, data, n) && !sync_file_range(save->fd, at, n,
            SYNC_FILE_RANGE_WAIT_BEFORE | SYNC_FILE_RANGE_WRITE | SYNC_FILE_RANGE_WAIT_AFTER);
      at += n;
   }
   ok = bird_save_end(save, ok && !n && at, NULL);
   *recap_stage = 0;
   if (fd >= 0)
      close(fd);
   return ok;
}

/* One waiting ring to its film. A short session keeps the end of the film of the
 * state it went on from. */
static void bird_recap_write(const char *waiting)
{
   char path[PATH_MAX_LENGTH], file[PATH_MAX_LENGTH + 8], packed[96];
   struct bird_film head, *ring, *old = NULL;
   struct bird_save *save;
   struct stat st;
   uint32_t have, first, keep = 0, i;
   const uint16_t *pixels;
   ssize_t n;
   bool ok;
   int fd;
   if ((fd = open(waiting, O_RDONLY | O_CLOEXEC | O_NOFOLLOW)) < 0)
      return;
   n    = pread(fd, path, sizeof(path) - 1, BIRD_FILM_RING);
   ring = n > 0 && !fstat(fd, &st) && (uint64_t)st.st_size == BIRD_FILM_RING + (uint64_t)n ? (struct bird_film*)
      mmap(NULL, BIRD_FILM_RING, PROT_READ, MAP_PRIVATE, fd, 0) : (struct bird_film*)MAP_FAILED;
   close(fd);
   if (ring == (struct bird_film*)MAP_FAILED)
      return;
   path[n] = 0;
   if (!bird_film_ok(ring))
      goto done;
   have  = MIN(ring->taken, (uint32_t)BIRD_FILM);
   first = ring->taken - have;
   if (have < BIRD_FILM && ring->from)
   {
      if ((old = bird_film_open(path, ring->from)))
         keep = MIN(old->taken, BIRD_FILM - have);
      else if ((old = bird_film_open(path, ring->state)))
         goto done;  /* written before this was cut */
   }
   if (!(have + keep) || snprintf(file, sizeof(file), "%s" BIRD_RECAP_END, path) >= (int)sizeof(file))
      goto done;
   memset(&head, 0, sizeof(head));
   memcpy(head.tag, BIRD_FILM_TAG, 8);
   head.state = ring->state;
   head.taken = have + keep;
   for (i = 0; i < keep; i++)
      head.size[i] = old->size[old->taken - keep + i];
   for (i = 0; i < have; i++)
      head.size[keep + i] = ring->size[(first + i) % BIRD_FILM];
   snprintf(packed, sizeof(packed), BIRD_SAVE_RUN "/packed-film");
   save = bird_save_begin(packed, true);
   ok   = bird_save_chunk(save, &head, sizeof(head));
   if (keep)
   {
      for (pixels = old->pixels, i = 0; i < old->taken - keep; i++)
         pixels += bird_film_pixels(old, i);
      for (; ok && i < old->taken; i++)
      {
         ok = bird_save_chunk(save, pixels, bird_film_pixels(old, i) * 2);
         pixels += bird_film_pixels(old, i);
      }
   }
   for (i = 0; ok && i < have; i++)
   {
      uint32_t slot = (first + i) % BIRD_FILM;
      ok = bird_save_chunk(save, ring->pixels + slot * BIRD_FILM_SLOT,
            bird_film_pixels(ring, slot) * 2);
   }
   if (!bird_save_end(save, ok, NULL) || !bird_recap_land(packed, file))
      fprintf(stderr, "Bird save: no film for %s\n", path);
   unlink(packed);
done:
   free(old);
   munmap(ring, BIRD_FILM_RING);
}

/* `retroarch --bird-write-save films`, seconds after a game and with no save
 * waiting (bird-save-queue.h). Oldest first. Whatever happens to it, no
 * progress is in here. */
static int bird_recap_films(void)
{
   struct dirent **list;
   int i, n, lock = open(BIRD_SAVE_RUN "/films.lock", O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
   struct flock whole = { .l_type = F_WRLCK, .l_whence = SEEK_SET };
   /* Another one is at it. What it doesn't see waits for the next game's end.
    * This kind of lock names its holder, for who has to stop it: bird-players.c. */
   if (lock < 0)
      return 0;
   if (fcntl(lock, F_SETLK, &whole))
   {
      close(lock);
      return 0;
   }
   signal(SIGTERM, bird_recap_stop);
   n = scandir(BIRD_SAVE_RUN, &list, NULL, alphasort);
   for (i = 0; i < n; i++)
   {
      char file[96];
      if (!strncmp(list[i]->d_name, "film-", 5) && strlen(list[i]->d_name) == 25)
      {
         snprintf(file, sizeof(file), BIRD_SAVE_RUN "/%.32s", list[i]->d_name);
         bird_recap_write(file);
         unlink(file);
      }
      free(list[i]);
   }
   if (n >= 0)
      free(list);
   close(lock);
   return 0;
}

/* ---- The next start ---- */

static struct bird_film *recap_film;
static struct
{
   uint32_t at;               /* the next picture */
   const uint16_t *pixels;    /* its place */
   retro_time_t next;         /* when it is due */
   unsigned held;             /* buttons that were down already */
   bool showing, leaving;
} recap;

/* In the thread that reads the state, after it has all of it. A game played
 * within the week costs one stat. */
void bird_recap_read(const char *path, const void *state, size_t size)
{
   struct stat st;
   const uint8_t *tail = (const uint8_t*)state + size - 16;
   time_t now = time(NULL);
   if (size < 24 || memcmp(tail + 8, "END \0\0\0", 8))
      return;
   memcpy(&recap_from, tail, 4);
   if (stat(path, &st) || now < st.st_mtime || now - st.st_mtime < BIRD_FILM_AWAY ||
         !bird_word_on(BIRD_RECAP_WORD))
      return;
   recap_film = bird_film_open(path, recap_from);
   if (recap_film && recap_film->taken < BIRD_FILM_LEAST)
   {
      free(recap_film);
      recap_film = NULL;
   }
}

/* Main thread: the state is in the core, or it was refused. */
void bird_recap_ready(bool resumed)
{
   if (!resumed)
   {
      recap_from = 0;
      free(recap_film);
      recap_film = NULL;
   }
   if (!recap_film)
      return;
   memset(&recap, 0, sizeof(recap));
   recap.pixels  = recap_film->pixels;
   recap.held    = ~0u;
   recap.showing = true;
   RARCH_LOG("[State] Last time: %u pictures.\n", (unsigned)recap_film->taken);
}

/* While true the game waits and no menu opens over it. */
bool bird_recap_on(void)
{
   return recap.showing;
}

/* 5 x 7 letters, the top row first. Only those that the lines here
 * and in bird-song.h need. */
static const struct { char c; uint8_t row[7]; } bird_letters[] = {
   {'A', {14, 17, 17, 31, 17, 17, 17}}, {'B', {30, 17, 17, 30, 17, 17, 30}},
   {'C', {14, 17, 16, 16, 16, 17, 14}}, {'D', {30, 17, 17, 17, 17, 17, 30}},
   {'E', {31, 16, 16, 30, 16, 16, 31}}, {'H', {17, 17, 17, 31, 17, 17, 17}},
   {'I', {14, 4, 4, 4, 4, 4, 14}},      {'K', {17, 18, 20, 24, 20, 18, 17}},
   {'L', {16, 16, 16, 16, 16, 16, 31}}, {'M', {17, 27, 21, 21, 17, 17, 17}},
   {'N', {17, 25, 21, 19, 17, 17, 17}}, {'O', {14, 17, 17, 17, 17, 17, 14}},
   {'P', {30, 17, 17, 30, 16, 16, 16}}, {'R', {30, 17, 17, 30, 20, 18, 17}},
   {'S', {15, 16, 16, 14, 1, 1, 30}},   {'T', {31, 4, 4, 4, 4, 4, 4}},
   {'U', {17, 17, 17, 17, 17, 17, 14}}, {'Y', {17, 17, 10, 4, 4, 4, 4}},
   {':', {0, 4, 4, 0, 4, 4, 0}},        {'\'', {4, 4, 8, 0, 0, 0, 0}},
   {'.', {0, 0, 0, 0, 0, 12, 12}}
};

static void bird_dot(void *frame, size_t at, unsigned bytes, uint32_t value)
{
   if (bytes == 4)
      ((uint32_t*)frame)[at] = value;
   else
      ((uint16_t*)frame)[at] = value;
}

/* A line of text on a black band at the bottom of a tight w x h frame. */
void bird_recap_line(void *frame, unsigned w, unsigned h, unsigned bytes, const char *text)
{
   unsigned scale = MAX(1, h / 144), length = strlen(text), x, y, i, k;
   unsigned band  = 11 * scale, wide = length * 6 * scale - scale;
   if (wide + 2 * scale > w || band * 3 > h)
      return;
   memset((uint8_t*)frame + (size_t)(h - band) * w * bytes, 0, (size_t)band * w * bytes);
   for (i = 0; i < length; i++)
      for (k = 0; k < ARRAY_SIZE(bird_letters); k++)
         if (bird_letters[k].c == text[i])
            for (y = 0; y < 7 * scale; y++)
               for (x = 0; x < 5 * scale; x++)
                  if (bird_letters[k].row[y / scale] >> (4 - x / scale) & 1)
                     bird_dot(frame, (size_t)(h - band + 2 * scale + y) * w +
                           (w - wide) / 2 + i * 6 * scale + x, bytes, bytes == 4 ? 0xffffff : 0xffff);
}

/* The small picture as large as the core's own, so nothing about the screen
 * changes between the film and the game. */
static void bird_recap_draw(void *frame, unsigned w, unsigned h, unsigned bytes,
      bool rgb1555, const uint16_t *small, unsigned from_w, unsigned from_h)
{
   uint32_t step_x = (from_w << 16) / w, step_y = (from_h << 16) / h, sx, sy;
   unsigned x, y;
   for (y = 0, sy = step_y / 2; y < h; y++, sy += step_y)
   {
      const uint16_t *row = small + (size_t)(sy >> 16) * from_w;
      size_t at = (size_t)y * w;
      for (x = 0, sx = step_x / 2; x < w; x++, sx += step_x)
      {
         uint32_t p = row[sx >> 16];
         if (bytes == 4)
            p = (p & 0xf800) << 8 | (p & 0xe000) << 3 | (p & 0x7e0) << 5 | (p & 0x600) >> 1 |
               (p & 0x1f) << 3 | (p & 0x1c) >> 2;
         else if (rgb1555)
            p = (p >> 1 & 0x7fe0) | (p & 0x1f);
         bird_dot(frame, at + x, bytes, p);
      }
   }
}

/* One turn of the main loop while the film shows. buttons: what is down now.
 * w and h: the core's picture. Returns the frame to show or NULL, and the time
 * to sleep in *wait. A press ends the film, and the game waits until that button is
 * let go, so it never gets it. A stuck button holds it for a second. */
const void *bird_recap_step(retro_time_t now, unsigned buttons, unsigned w, unsigned h,
      unsigned bytes, bool rgb1555, bool upright, unsigned *wait)
{
   const void *show = NULL;
   *wait = 0;
   if (!w || !h || (!recap_frame && !(recap_frame = malloc((size_t)w * h * bytes + 1))))
      goto over;
   if (recap.held == ~0u)
      recap.held = buttons;
   if (recap.leaving)
   {
      if (!buttons || now >= recap.next)
         goto over;
      *wait = 4;
      return NULL;
   }
   if (buttons & ~recap.held)
   {
      recap.leaving = true;
      recap.next    = now + 1000000;
      *wait = 4;
      return NULL;
   }
   recap.held &= buttons;
   if (now >= recap.next)
   {
      const struct bird_film *film = recap_film;
      if (recap.at == film->taken)
         goto over;
      bird_recap_draw(recap_frame, w, h, bytes, rgb1555, recap.pixels,
            film->size[recap.at].w, film->size[recap.at].h);
      if (upright)
         bird_recap_line(recap_frame, w, h, bytes, recap.at % 16 < 8 ? "LAST TIME" : "ANY BUTTON: PLAY");
      recap.pixels += bird_film_pixels(film, recap.at++);
      recap.next = now + BIRD_FILM_MS * 1000;
      show = recap_frame;
   }
   /* Short, so the button that ends it is felt at once. */
   *wait = MIN(8, (recap.next - now) / 1000);
   return show;
over:
   /* The frame stays until the game has drawn: a screenshot may still read it. */
   free(recap_film);
   recap_film    = NULL;
   recap.showing = false;
   return NULL;
}
