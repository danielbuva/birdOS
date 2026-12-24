/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Loading screens as fast as the processor can.
 *
 * A console's disc drive is emulated at its real speed, and so is the wait for it. A core
 * that has a drive says after every run whether the game is waiting for data. While it
 * does, and no sound, no new picture and no button has come for a moment, nobody can tell
 * how fast the machine's time passes. So the frontend runs ahead until one of them comes.
 * The machine sees the same drive at the same speed: nothing about a game changes. */
#ifndef BIRD_LOADS_H
#define BIRD_LOADS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#ifdef __ARM_FEATURE_CRC32
#include <arm_acle.h>
#endif

/* const bool *: the game waits for its disc. For birdOS's own cores only. */
#define BIRD_ENVIRONMENT_LOADING 0x20b1d /* RETRO_ENVIRONMENT_PRIVATE and a number */

#define BIRD_LOADS_WAIT  30 /* runs: a pause between two reads is still the same load */
#define BIRD_LOADS_CALM   8 /* runs with nothing new before time may go faster */
#define BIRD_LOADS_HANDS 60 /* runs at the usual speed after a button came or went */

struct bird_loads
{
   int wait;         /* runs left in which a load is going on */
   int calm;         /* runs with nothing new, below 0 after a button */
   bool heard, seen; /* sound or a new picture in this run */
   bool ahead;       /* time goes faster because of us */
   uint32_t hands, held; /* what the core read of the buttons in this run and the last */
   bool shown;       /* picture holds the last one's sum */
   uint64_t picture;
};

extern struct bird_loads bird_loads;
void bird_loads_speed(bool ahead);

static inline void bird_loads_told(struct bird_loads *l, bool waiting)
{
   if (waiting)
      l->wait = BIRD_LOADS_WAIT;
   else if (l->wait)
      l->wait--;
}

static inline void bird_loads_button(struct bird_loads *l, unsigned which, int16_t state)
{
   l->hands = (l->hands ^ which ^ (uint16_t)state) * 0x01000193u;
}

/* Silence may have an offset and the last bit's noise. */
static inline void bird_loads_sound(struct bird_loads *l, const int16_t *data, size_t frames)
{
   size_t i;
   int least = INT16_MAX, most = INT16_MIN;
   if (!l->wait || l->heard)
      return;
   for (i = 0; i < frames * 2; i++)
   {
      least = data[i] < least ? data[i] : least;
      most  = data[i] > most  ? data[i] : most;
   }
   l->heard = frames && most - least > 4;
}

static inline uint64_t bird_loads_sum(const void *data, size_t line, unsigned height, size_t pitch)
{
   const uint8_t *from = (const uint8_t*)data;
   uint64_t sum = line ^ ((uint64_t)height << 32);
   size_t i;
   uint64_t eight;
   for (; height; height--, from += pitch)
      for (i = 0; i < line; i += 8)
      {
         size_t left = line - i;
         eight = 0;
         if (left >= 8)
            memcpy(&eight, from + i, 8);
         else
            memcpy(&eight, from + i, left);
#ifdef __ARM_FEATURE_CRC32
         sum = __crc32d((uint32_t)sum, eight);
#else
         sum = (sum ^ eight) * 0x9e3779b97f4a7c15u;
         sum ^= sum >> 32;
#endif
      }
   return sum;
}

/* data: NULL for the picture before again. known: false for one only the GPU has. */
static inline void bird_loads_picture(struct bird_loads *l, const void *data, bool known,
      size_t line, unsigned height, size_t pitch)
{
   uint64_t sum;
   if (!l->wait)
      l->shown = false;
   else if (!known)
      l->seen = true;
   else if (data)
   {
      sum        = bird_loads_sum(data, line, height, pitch);
      l->seen    = l->seen || !l->shown || sum != l->picture;
      l->picture = sum;
      l->shown   = true;
   }
}

/* After a run. True: time may go faster in the next one. */
static inline bool bird_loads_calm(struct bird_loads *l)
{
   if (l->hands != l->held)
      l->calm = -BIRD_LOADS_HANDS;
   else if (l->calm < 0)
      l->calm++;
   else if (!l->wait || l->heard || l->seen)
      l->calm = 0;
   else if (l->calm < BIRD_LOADS_CALM)
      l->calm++;
   l->heard = l->seen = false;
   l->held  = l->hands;
   l->hands = 0;
   return l->calm == BIRD_LOADS_CALM;
}

#endif
