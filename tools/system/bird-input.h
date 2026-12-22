/* SPDX-License-Identifier: GPL-3.0-or-later */
/* birdOS: what a frame may skip when only the built-in buttons are there.
 *
 * The built-in pad is always there. Everything else is an event: the drivers
 * note it here when a pad, keyboard or mouse opens or closes and when a key
 * goes down, so a frame asks nobody. Another driver leaves the values below,
 * and then every frame does what it always did. */
#ifndef BIRD_INPUT_H
#define BIRD_INPUT_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

struct bird_inputs
{
   uint32_t pads;    /* one bit for each open pad */
   bool keys;        /* a keyboard, volume or power key is down */
   bool pointers;    /* a mouse, touchpad or light gun is open */
};
#define BIRD_INPUTS_ALL {UINT32_MAX, true, true}

extern struct bird_inputs bird_inputs;

/* No key and no pointer: only a pad can be pressed. */
static inline bool bird_pads_only(void)
{
   return !bird_inputs.keys && !bird_inputs.pointers;
}

static inline bool bird_any_set(const void *data, size_t size)
{
   const unsigned char *p = (const unsigned char*)data;
   unsigned char any = 0;
   while (size--)
      any |= *p++;
   return any != 0;
}

/* Players up to the last one who holds an open pad. pad_of is each player's
 * pad. Player one always counts. */
static inline unsigned bird_players(const unsigned *pad_of, unsigned most)
{
   if (!bird_pads_only())
      return most;
   while (most > 1 && (pad_of[most - 1] > 31 ||
            !(bird_inputs.pads >> pad_of[most - 1] & 1)))
      most--;
   return most;
}

#endif
