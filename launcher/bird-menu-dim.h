/* Menu dimming, shared by the launcher, the volume keys, standby and bird-dim.
 *
 * While the menu is dimmed, MENU_DIM_RECORD holds the raw brightness to go
 * back to. Whoever unlinks it must write that level, so exactly one of them
 * does, without a lock. A missing record means the panel is at its own level. */
#ifndef BIRD_MENU_DIM_H
#define BIRD_MENU_DIM_H

#define MENU_DIM_DIRECTORY "/run/bird"
#define MENU_DIM_NAME "menu-dim"
#define MENU_DIM_RECORD MENU_DIM_DIRECTORY "/" MENU_DIM_NAME
#define MENU_DIM_AFTER_MS 60000UL
/* The lowest level the brightness keys reach, about 1 percent. */
#define MENU_DIM_RAW 25U

/* The user's choice, kept on the card. No record means on. */
#define MENU_DIM_SETTING_DIRECTORY "/storage/bird-data/Bird/state"
#define MENU_DIM_SETTING MENU_DIM_SETTING_DIRECTORY "/menu-dim"
#define MENU_DIM_SETTING_BYTES 3

static inline int menu_dim_turned_off(const char *record, long count) {
    return count == MENU_DIM_SETTING_BYTES &&
           record[0] == 'D' && record[1] == '1' && record[2] == '0';
}

#endif
