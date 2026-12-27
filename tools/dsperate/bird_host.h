// SPDX-License-Identifier: GPL-3.0-or-later
/* birdOS around a game: what its button service says while DSperate owns the panel (the volume, a word, "open the
 * menu"), and birdOS's own menu above the game. Built only with DSPERATE_BIRDOS, the folder with birdOS's
 * game-menu.h, bird-menu-plane.h and bird-plane-find.h. */
#ifndef BIRD_HOST_H
#define BIRD_HOST_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

/* The socket bird-kiosk listens on for the games it shows. Nobody else has it while DSperate runs. -1: no socket. */
int bird_host_listen(void);

enum bird_said { BIRD_NOTHING, BIRD_LEVEL, BIRD_WORDS, BIRD_MENU, BIRD_GUIDE };
/* The next thing said, without waiting. text: the label of a level ("Volume"), or the words. */
enum bird_said bird_host_hear(int socket, char *text, size_t size, int *percent);

/* A locked handheld has no menu of the emulator's own (birdOS docs/MENU.md). */
bool bird_host_locked(void);

struct bird_menu {
  int drm, width, height;              /* the panel's file, and its size */
  uint32_t crtc;
  const char *game;                    /* the file that is open */
  bool guide;                          /* go straight to the guide */
  bool states;                         /* save states can be made and loaded now */
  int slot;                            /* in and out: the place for them, 0 to 9 */
  int fast;                            /* fast forward is 1 on, 0 off, -1 not to be had */
  const char *fast_note;               /* the buttons for it, or "" */
  void (*slot_path)(void *self, int slot, char *path, size_t size);
  bool (*ending)(void *self);          /* the game was asked to end */
  void *self;
};
/* birdOS's menu, until it is closed. False: it cannot be shown here. picked: "", "save", "load", "fast", "reset",
 * "settings", or "quit": the player leaves, and nothing of the game is to be seen or heard any more. The machine has
 * to stand still and its last picture has to be on the panel. */
bool bird_host_menu(struct bird_menu *menu, char picked[16]);

#ifdef __cplusplus
}
#endif
#endif
