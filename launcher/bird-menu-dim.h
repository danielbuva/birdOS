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

/* How far one press goes, in percent, for volume and brightness. The person's
 * choice is a word in one of these files; no file means BIRD_STEP. */
#define BIRD_VOLUME_STEP_NAME "volume-step"
#define BIRD_BRIGHTNESS_STEP_NAME "brightness-step"
#define BIRD_STEP 5U

/* The step a file's text stands for: "2", "10", otherwise BIRD_STEP. */
static inline unsigned long bird_step_of(const char *text, long count) {
    while (count > 0 && (text[count - 1] == '\n' || text[count - 1] == ' ')) count--;
    if (count == 1 && text[0] == '2') return 2U;
    if (count == 2 && text[0] == '1' && text[1] == '0') return 10U;
    return BIRD_STEP;
}

/* One step of the brightness, for the keys and the quick panel: `step` percent,
 * finer at the bottom, never off. */
static inline unsigned long bird_brightness_step(unsigned long current,
                                                 unsigned long maximum, int direction,
                                                 unsigned long step) {
    unsigned long percent, target, raw;
    if (!maximum) return 0;
    percent = (current * 100U + maximum / 2U) / maximum;
    if (direction > 0) {
        if (percent < 1U) target = 1U;
        else if (percent < 3U) target = 3U;
        else if (percent < 5U) target = 5U;
        else target = percent + step;
        if (target > 100U) target = 100U;
    } else {
        if (percent > 5U) target = percent > step + 5U ? percent - step : 5U;
        else if (percent > 3U) target = 3U;
        else target = 1U;
    }
    raw = (target * maximum + 50U) / 100U;
    if (raw < 1U) raw = 1U;
    if (raw > maximum) raw = maximum;
    return raw;
}

static inline int menu_dim_turned_off(const char *record, long count) {
    return count == MENU_DIM_SETTING_BYTES &&
           record[0] == 'D' && record[1] == '1' && record[2] == '0';
}

#endif
