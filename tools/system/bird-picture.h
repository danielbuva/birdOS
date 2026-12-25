/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The picture of the last game left, kept as plain pixels for a start that goes
 * straight into it (docs/RECENT_GAMES.md, "The last picture"). Called by the save
 * writer behind the menu, after the state and its thumbnail are on the card, with
 * the pixels that the thumbnail was made from. The menu program shows it in a
 * -DBIRD_STRAIGHT build only (launcher/bird-straight.h).
 *
 * Off unless the card has Bird/dev/resume-picture. Only the first player's, with
 * the menu unlocked. No sync: a lost or torn file is a start without a picture.
 *
 * The file, little-endian: struct bird_picture, then width x height pixels of
 * RGB565, the top row first. */
#ifndef BIRD_PICTURE_H
#define BIRD_PICTURE_H
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#ifndef BIRD_PICTURE_STATE
#define BIRD_PICTURE_STATE "/storage/bird-data/Bird/state/"
#endif
#ifndef BIRD_PICTURE_SWITCH
#define BIRD_PICTURE_SWITCH "/storage/bird-data/Bird/dev/resume-picture"
#endif
#define BIRD_PICTURE_FILE BIRD_PICTURE_STATE "resume-picture"
#define BIRD_PICTURE_TEMP BIRD_PICTURE_STATE "resume-picture.new"
#define BIRD_PICTURE_MAGIC 0x32504742U /* "BGP2" */

/* libretro's pixel formats. */
enum { BIRD_PICTURE_0RGB1555, BIRD_PICTURE_XRGB8888, BIRD_PICTURE_RGB565 };
enum { BIRD_PICTURE_WIDE = 320, BIRD_PICTURE_HIGH = 240, BIRD_PICTURE_MOST = 4096 };

struct bird_picture
{
   uint32_t magic;
   uint16_t width, height;         /* of the pixels that follow */
   uint16_t out_width, out_height; /* as the game was shown */
   /* The state these pixels belong to, as it was just written. A start shows
    * the picture only while the file still has this size and date. */
   uint32_t state_size, state_time;
   char state[236];                /* its path, ".../Game.state.auto" */
};

/* @pixels as the thumbnail holds them: the bottom row first, rows packed. */
static inline bool bird_picture_write(const char *state_path, unsigned format, bool bgr24,
      unsigned width, unsigned height, unsigned out_width, unsigned out_height,
      const void *pixels)
{
   struct stat written;
   unsigned bytes = bgr24 ? 3 : format == BIRD_PICTURE_XRGB8888 ? 4 : 2, step = 1, x, y;
   struct bird_picture head;
   uint16_t *out;
   size_t size;
   bool ok;
   int fd;
   if (access(BIRD_PICTURE_SWITCH, F_OK))
      return false;
   /* Another player or a locked menu: the file that is there goes too. */
   if (!access(BIRD_PICTURE_STATE "player", F_OK) || !access(BIRD_PICTURE_STATE "lock", F_OK))
   {
      unlink(BIRD_PICTURE_FILE);
      return false;
   }
   if (!width || !height || width > BIRD_PICTURE_MOST || height > BIRD_PICTURE_MOST ||
         strlen(state_path) >= sizeof(head.state) || stat(state_path, &written))
      return false;
   while (width / step > BIRD_PICTURE_WIDE || height / step > BIRD_PICTURE_HIGH)
      step++;
   memset(&head, 0, sizeof(head));
   head.magic      = BIRD_PICTURE_MAGIC;
   head.width      = width / step;
   head.height     = height / step;
   head.out_width  = out_width;
   head.out_height = out_height;
   head.state_size = (uint32_t)written.st_size;
   head.state_time = (uint32_t)written.st_mtime;
   strcpy(head.state, state_path);
   size = (size_t)head.width * head.height * sizeof(*out);
   if (!size || !(out = (uint16_t*)malloc(size)))
      return false;
   for (y = 0; y < head.height; y++)
   {
      const uint8_t *row = (const uint8_t*)pixels + (size_t)(height - 1 - y * step) * width * bytes;
      for (x = 0; x < head.width; x++)
      {
         const uint8_t *p = row + (size_t)x * step * bytes;
         uint32_t v = 0;
         memcpy(&v, p, bytes); /* little-endian, so BGR24 reads as XRGB8888 */
         if (bgr24 || format == BIRD_PICTURE_XRGB8888)
            v = ((v >> 8) & 0xf800) | ((v >> 5) & 0x07e0) | ((v >> 3) & 0x001f);
         else if (format == BIRD_PICTURE_0RGB1555)
            v = ((v << 1) & 0xffc0) | ((v >> 4) & 0x0020) | (v & 0x001f);
         out[y * head.width + x] = (uint16_t)v;
      }
   }
   fd = open(BIRD_PICTURE_TEMP, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
   ok = fd >= 0 && write(fd, &head, sizeof(head)) == (ssize_t)sizeof(head) &&
        write(fd, out, size) == (ssize_t)size;
   if (fd >= 0 && close(fd))
      ok = false;
   free(out);
   if (ok)
      ok = !rename(BIRD_PICTURE_TEMP, BIRD_PICTURE_FILE);
   if (!ok)
      unlink(BIRD_PICTURE_TEMP);
   return ok;
}
#endif
