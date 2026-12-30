/* Compile-time terminal grid and keyboard dimensions. */
#ifndef BIRD_TERMINAL_LAYOUT_H
#define BIRD_TERMINAL_LAYOUT_H
#include "../kit/bird-kit.h"

#define KEY_ROW 28
#define KEYS_Y (KIT_H - 5 * (KEY_ROW + 6))
#define COLUMNS 90 /* existing maximum, unchanged at both 720 and 640 wide */
#define ROWS (KIT_H / 16)

static inline int terminal_rows(bool keyboard, int help, bool small)
{
    return ((keyboard ? KEYS_Y : KIT_H) - help) / (small ? 16 : 24);
}
#endif
