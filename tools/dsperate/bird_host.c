// SPDX-License-Identifier: GPL-3.0-or-later
#define _GNU_SOURCE
#include "bird_host.h"

#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#define MENU_HOST
#include "game-menu.h"
#include "bird-menu-plane.h"

#ifndef BIRD_LOCK
#define BIRD_LOCK "/storage/bird-data/Bird/state/lock"
#endif
#define SOCKET_NAME "bird-kiosk-osd"
#define SLOTS 10

int bird_host_listen(void) {
  struct sockaddr_un address = {.sun_family = AF_UNIX};
  int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
  if (fd < 0) return -1;
  /* An abstract name: a zero, then its bytes without an end. */
  memcpy(address.sun_path + 1, SOCKET_NAME, sizeof(SOCKET_NAME) - 1);
  if (bind(fd, (const struct sockaddr *)&address, offsetof(struct sockaddr_un, sun_path) + sizeof(SOCKET_NAME))) {
    close(fd);
    return -1;
  }
  return fd;
}

enum bird_said bird_host_hear(int socket, char *text, size_t size, int *percent) {
  char said[64], label[16];
  ssize_t n;
  if (socket < 0) return BIRD_NOTHING;
  while ((n = recv(socket, said, sizeof(said) - 1, MSG_DONTWAIT)) > 0) {
    said[n] = 0;
    said[strcspn(said, "\n")] = 0;
    if (!strcmp(said, "MENU")) return BIRD_MENU;
    if (!strcmp(said, "GUIDE")) return BIRD_GUIDE;
    if (!strncmp(said, "NEXT ", 5) || !strncmp(said, "STAY ", 5)) {
      snprintf(text, size, "%s", said);
      return BIRD_WORDS;
    }
    if (sscanf(said, "%15s %d", label, percent) == 2 && (!strcmp(label, "Volume") || !strcmp(label, "Brightness"))) {
      *percent = *percent < 0 ? 0 : *percent > 100 ? 100 : *percent;
      snprintf(text, size, "%s", label);
      return BIRD_LEVEL;
    }
  }
  return BIRD_NOTHING;
}

bool bird_host_locked(void) { return !access(BIRD_LOCK, F_OK); }

static void send_rows(const struct menu_host *m, const struct bird_menu *menu) {
  if (menu->states) {
    char path[4096] = "", slot[16], old[64], note[64];
    struct stat st;
    menu->slot_path(menu->self, menu->slot, path, sizeof(path));
    bool there = !stat(path, &st) && st.st_size;
    snprintf(slot, sizeof(slot), "%d", menu->slot);
    if (there) {
      menu_replaces(old, sizeof(old), st.st_mtime);
      menu_age(note, sizeof(note), "SAVED", st.st_mtime);
    }
    menu_row(m, "save", "SAVE STATE", slot, "k<", there ? old : "THIS SLOT IS EMPTY");
    menu_row(m, "load", "LOAD STATE", slot, there ? "k<" : "k<x", there ? note : "THIS SLOT IS EMPTY");
  }
  if (menu->fast >= 0) menu_row(m, "fast", "FAST FORWARD", menu->fast ? "ON" : "OFF", "k", menu->fast_note);
  if (menu->states) menu_row(m, "reset", "RESTART GAME", "", "!", "UNSAVED PROGRESS WILL BE LOST");
  menu_row(m, "settings", "ALL SETTINGS", "", "", "PICTURE, BUTTONS, CHEATS, THIS GAME'S OPTIONS");
  menu_send(m, "go");
}

bool bird_host_menu(struct bird_menu *menu, char picked[16]) {
  struct menu_host m;
  char text[MENU_MESSAGE], *id;
  bool seen = false;
  picked[0] = 0;
  int panel = bird_menu_plane_open(menu->drm, menu->crtc, menu->width, menu->height);
  if (panel < 0) return false;
  bool ok = menu_start(&m, panel);
  close(panel);
  if (!ok) {
    bird_menu_plane_close();
    return false;
  }
  int n = snprintf(text, sizeof(text), "game\t%s", menu->game);
  if (n > 0 && n < (int)sizeof(text)) menu_send(&m, text);
  if (menu->guide) menu_send(&m, "guide");
  send_rows(&m, menu);
  for (;;) {
    struct pollfd p = {m.socket, POLLIN, 0};
    int part[4];
    /* A power off, or Select and Start, ends the game from outside. The time limit is for a signal that comes just
     * before the wait. */
    if (menu->ending(menu->self)) break;
    if (poll(&p, 1, 100) <= 0) continue;
    if (!menu_hear(&m, text, sizeof(text), &id)) break;
    if (!strcmp(text, "show")) {
      if (!seen) menu_hold(true);
      if (!menu_part(id, part) || !bird_menu_plane_show(part[0], part[1], part[2], part[3])) break;
      seen = true;
    } else if (!strcmp(text, "left") || !strcmp(text, "right")) {
      menu->slot = (menu->slot + (*text == 'l' ? SLOTS - 1 : 1)) % SLOTS;
      send_rows(&m, menu);
    } else if (!strcmp(text, "pick")) {
      snprintf(picked, 16, "%s", id);
      break;
    } else if (!strcmp(text, "quit")) {
      strcpy(picked, "quit");
      break;
    }
  }
  menu_end(&m);
  bird_menu_plane_close();
  menu_hold(false);
  return seen;
}
