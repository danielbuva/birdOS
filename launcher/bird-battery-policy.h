/* Fixed on-disk record shared by Tools > Battery and the H700 power owner. */
#ifndef BIRD_BATTERY_POLICY_H
#define BIRD_BATTERY_POLICY_H

#define BATTERY_STATE "/storage/bird-data/Bird/state"
#define BATTERY_POLICY_NAME "battery-policy"
#define BATTERY_POLICY_PATH BATTERY_STATE "/" BATTERY_POLICY_NAME
#define BATTERY_POLICY_READY "/run/bird-battery-policy/ready"
#define BATTERY_NATIVE_READY "/run/bird-powerstate/charge-ready"

struct battery_settings {
    unsigned char limit;
    unsigned char passthrough;
};

static inline int decode_battery_settings(struct battery_settings *settings,
                                           const unsigned char *record, long count) {
    if (count != 4 || record[0] != 'B' || record[1] != '1' ||
        record[2] < 50U || record[2] > 100U || record[2] % 5U || record[3] > 1U)
        return 0;
    settings->limit = record[2];
    settings->passthrough = record[3];
    return 1;
}

/* Keep the last decision inside the two-point band, including across
 * unplug. Unknown at service startup means leave the hardware as found. */
static inline int charge_enabled(struct battery_settings settings,
                                 int percent, int previous) {
    if (settings.passthrough || (settings.limit < 100 && percent >= settings.limit))
        return 0;
    if (settings.limit == 100 || percent <= settings.limit - 2)
        return 1;
    return previous;
}

/* The charge voltage to leave in the power chip at power off, when nothing of
 * ours runs. It offers 4.0, 4.1 and 4.2 V, about 73, 85 and 100 percent
 * (tools/system/README.md), so most limits round down. */
static inline int off_charge_uv(struct battery_settings settings) {
    if (settings.passthrough || settings.limit <= 85) return 4000000;
    return settings.limit < 100 ? 4100000 : 4200000;
}

#endif
