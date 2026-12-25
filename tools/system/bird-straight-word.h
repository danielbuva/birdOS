/* SPDX-License-Identifier: GPL-2.0-or-later */
/* "The next start goes into a game", one word in the clock chip (docs/MENU.md,
 * docs/RECENT_GAMES.md). The high half is fixed and the low half comes from the
 * release name, so a new build, one gone back to, or another card in the same
 * handheld shows the menu. Freestanding: the menu program and bird-standby. */
#ifndef BIRD_STRAIGHT_WORD_H
#define BIRD_STRAIGHT_WORD_H
#define BIRD_CLOCK_PAGE 0x07000000UL /* its 4 KB page, through /dev/mem */
#define BIRD_STRAIGHT_AT 0x100U      /* this word */
#define BIRD_TRIAL_AT 0x11cU         /* the loader's one try for a new build */
#define BIRD_STRAIGHT_HALF 0x4247U

/* The word for the release named on the kernel's line, or 0 without one. */
static inline unsigned int bird_straight_word(const char *cmdline)
{
   static const char key[] = "bird_release=";
   unsigned int i, j, hash = 2166136261U; /* FNV-1a */
   for (i = 0; cmdline[i]; i++) {
      if (i && cmdline[i - 1] != ' ')
         continue;
      for (j = 0; key[j] && cmdline[i + j] == key[j]; j++)
         ;
      if (key[j])
         continue;
      for (i += j, j = i; cmdline[j] && cmdline[j] != ' ' && cmdline[j] != '\n'; j++)
         hash = (hash ^ (unsigned char)cmdline[j]) * 16777619U;
      return j == i ? 0U : BIRD_STRAIGHT_HALF << 16 | ((hash ^ hash >> 16) & 0xffffU);
   }
   return 0U;
}
#endif
