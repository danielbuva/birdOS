/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * A start from the charger goes dark and only charges (docs/CHARGER_START.md).
 * No build does this yet. No libc: the menu and bird-powerstate use it too.
 */
#ifndef BIRD_CHARGER_START_H
#define BIRD_CHARGER_START_H

#ifndef BIRD_CHARGER_START
#define BIRD_CHARGER_START 0   /* 1 turns it on */
#endif

#define CHARGER_START_REASON "/sys/bus/i2c/devices/0-0034/power_reason"
#define CHARGER_START_CABLE "/sys/class/power_supply/axp20x-usb/online"
/* Made at a start the cable made, removed by bird-init at power off. A restart
 * keeps the power chip's record, and finds this. */
#define CHARGER_START_MARK "/storage/bird-data/Bird/state/charger-start"
/* There while a reading says the battery is empty (docs/LOW_BATTERY.md). A power off then with the cable in, or
 * from a start the cable made, leaves the mark as a guard: the next start the cable makes is ordinary, so this
 * one can't go round on a weak charger. */
#define CHARGER_START_EMPTY "/run/bird/battery-empty"
/* There while a start the cable made has not been woken by hand (bird-standby). */
#define CHARGER_START_SLEEPER "/run/bird/standby.charger"

/* A mark that starts with this is the guard. It stays through every further empty power off, whatever the
 * cable reads by then, and through restarts. It goes with a reading above CHARGER_START_CHARGED percent that
 * does not say empty, or with a power off with a battery that isn't. */
#define CHARGER_START_GUARD 'e'
#define CHARGER_START_CHARGED 10

/* Whether a power off keeps or makes the guard. */
static inline int charger_guards(int empty, int cable, int sleeper, int guarded) {
    return empty && (cable || sleeper || guarded);
}

/* Whether the cable alone switched the power chip on (REG 20H bit 2). With the
 * power button held too, another bit is set and this is an ordinary start. */
static inline int charger_reason(const char *text, long length) {
    static const char cable[] = "on 0x04 ";
    if (length < (long)sizeof(cable) - 1) return 0;
    for (unsigned i = 0; i < sizeof(cable) - 1; i++)
        if (text[i] != cable[i]) return 0;
    return 1;
}

#endif
