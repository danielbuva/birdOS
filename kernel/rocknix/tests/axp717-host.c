/* Simulate AXP717 W1C hardware. The driver and worker bodies are
 * extracted by test-source-system.sh from the build inputs. */
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bird-battery-policy.h"

typedef unsigned char u8;
typedef unsigned long long u64;
#define NSEC_PER_SEC 1000000000ULL
#define BIT(n) (1u << (n))
#define GENMASK(h,l) ((BIT((h)+1) - 1) & ~(BIT(l) - 1))
#define AXP717_ON_INDICATE 0
#define AXP717_PMU_FAULT 8
#define AXP717_MODULE_EN_CONTROL_2 0x19
#define AXP717_ADC_CH_EN_CONTROL 0xc0
#define AXP717_BATT_V_H 0xc4
#define AXP717_CHRG_ENABLE 2
#define AXP717_VSYS_V_POWEROFF 0x24
#define AXP717_PWR_OP_BATT_PRESENT 8
#define AXP717_PWR_STATUS_VBUS_GOOD 32
#define AXP717_PMU_FAULT_VBUS 32
#define AXP717_PMU_FAULT_VSYS 8
#define AXP717_BATT_UVLO_2_5V 4
#define AXP717_BATT_OVER_TEMP 2
#define AXP717_BATT_UNDER_TEMP 1
#define AXP717_BAT_VMIN_MIN_UV 2600000
#define AXP717_BAT_VMIN_MAX_UV 3300000
#define AXP717_BAT_VMIN_STEP 100000
#define AXP717_V_OFF_MASK 0x70
#define FIELD_GET(mask,x) (((x) & (mask)) >> 4)
#define FIELD_PREP(mask,x) (((x) << 4) & (mask))
#include "mask.inc"
enum { POWER_SUPPLY_PROP_HEALTH, POWER_SUPPLY_PROP_VOLTAGE_MIN,
       POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR, POWER_SUPPLY_PROP_STATUS };
enum { POWER_SUPPLY_STATUS_CHARGING, POWER_SUPPLY_STATUS_DISCHARGING,
       POWER_SUPPLY_STATUS_NOT_CHARGING };
enum { POWER_SUPPLY_CHARGE_BEHAVIOUR_AUTO, POWER_SUPPLY_CHARGE_BEHAVIOUR_INHIBIT_CHARGE };
enum { POWER_SUPPLY_HEALTH_GOOD, POWER_SUPPLY_HEALTH_UNKNOWN, POWER_SUPPLY_HEALTH_DEAD,
       POWER_SUPPLY_HEALTH_HOT, POWER_SUPPLY_HEALTH_COLD, POWER_SUPPLY_HEALTH_OVERVOLTAGE };

struct axp20x_batt_ps { int regmap, charge_lock; unsigned review_mask; u64 review_ns; };
struct value { int intval; };
static struct axp20x_batt_ps hw;
static int fault, source, cutoff, module, channels, fail_read = -1, fail_write;
static int reads, acks, relatch, adc[] = {3800, 5000, 4100};
static u64 ns;
static void mutex_lock(int *lock) { assert(!*lock); *lock = 1; }
static void mutex_unlock(int *lock) { assert(*lock); *lock = 0; }
static u64 ktime_get_boottime_ns(void) { return ns; }
static unsigned get_unaligned_be16(const u8 *p) { return p[0] * 256u + p[1]; }
static int regmap_read(int map, int addr, unsigned *to) {
    if (addr == 8) reads++;
    if (addr == fail_read) return -EIO;
    switch (addr) {
    case 0: *to = source; break;
    case 8: *to = fault; break;
    case 0x19: *to = module; break;
    case 0x24: *to = cutoff; break;
    case 0xc0: *to = channels; break;
    default: assert(0);
    }
    return 0;
}
static int regmap_bulk_read(int map, int addr, u8 *to, size_t n) {
    assert(addr == 0xc4 && n == 6);
    if (addr == fail_read) return -EIO;
    for (int i = 0; i < 3; ++i) {
        to[2*i] = (adc[i] >> 8) | 0xc0;
        to[2*i+1] = adc[i] & 255;
    }
    return 0;
}
static int regmap_write(int map, int addr, int v) {
    assert(hw.charge_lock && !(module & 2) && addr == 8);
    assert(v && !(v & ~0x2c) && v == (fault & 0x2f));
    if (fail_write) return -EIO;
    ++acks;
    fault = (fault & ~v) | relatch;
    return 0;
}
static int regmap_update_bits(int map, int addr, int mask, int v) {
    if (fail_write) return -EIO;
    if (addr == 0x19) {
        assert(hw.charge_lock && mask == 2);
        module = (module & ~mask) | (v & mask);
        return 0;
    }
    assert(addr == 0x24 && mask == 0x70);
    cutoff = (cutoff & ~mask) | (v & mask);
    return 0;
}
#include "axp717-charge.h"
static int usb(struct axp20x_batt_ps *power, struct value *val) {
    int ret;
    unsigned v;
    switch (POWER_SUPPLY_PROP_HEALTH) {
#include "usb.inc"
    }
    return -EINVAL;
}
static int battery(struct axp20x_batt_ps *axp20x_batt, struct value *val, int prop) {
    int ret;
    unsigned reg;
    switch (prop) {
#include "battery.inc"
    }
    return -EINVAL;
}
#include "cutoff.inc"
static int set(struct axp20x_batt_ps *axp20x_batt, int prop, int arg) {
    struct value v = {arg}, *val = &v;
    switch (prop) {
#include "gate.inc"
    }
    return -EINVAL;
}
static unsigned input;
struct input_control { int regmap, curr_lim_fld, input_lock; };
static int regmap_field_read(int field, unsigned *to) { *to = input; return 0; }
static int regmap_field_write(int field, unsigned code) { input = code; return 0; }
static int set_input(int intval) {
    struct input_control control = {0}, *power = &control;
    unsigned observed, faults, target;
    int ret;
    mutex_lock(&power->input_lock);
#include "input.inc"
}

#define BATTERY "battery/"
#define USB "usb/"
#define BATTERY_STATUS BATTERY "status"
#define CHARGE_BEHAVIOUR BATTERY "charge_behaviour"
#define CHARGE_FAULTS BATTERY "charge_faults"
enum input_mode { LIMIT_ONLY, NORMAL_INPUT, PREFER_BATTERY };
static struct {
    int saved_input, behaviour, enabled, online, last_capacity, faults;
    struct battery_settings settings;
} charge;
static int capacity, mode_seen, reviews, inject;
static int get_health(int bat) {
    struct value v;
    if (bat ? battery(&hw, &v, POWER_SUPPLY_PROP_HEALTH) : usb(&hw, &v)) return -1;
    return v.intval;
}
static int value_is(const char *path, const char *expected) {
    if (!strcmp(path, BATTERY "present")) return (source & 8) && !strcmp(expected, "1");
    assert(!strcmp(expected, "Good"));
    return get_health(!strcmp(path, BATTERY "health")) == POWER_SUPPLY_HEALTH_GOOD;
}
static int read_integer(const char *path) {
    if (!strcmp(path, USB "online")) return 1;
    assert(!strcmp(path, CHARGE_FAULTS));
    return axp717_charge_faults(&hw);
}
static void disconnected(void) { assert(0); }
static int apply_input(int mode) { mode_seen = mode; return 0; }
static int path_absent(const char *path) { return 0; }
static int charger_control(void) {
    struct value v;
    return battery(&hw, &v, POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR) ? -1 : !v.intval;
}
static int write_text(const char *path, const char *v) {
    if (!strcmp(path, BATTERY "uevent")) return 0;
    if (!strcmp(path, CHARGE_FAULTS)) {
        ++reviews;
        char *end;
        unsigned mask = (unsigned)strtoul(v, &end, 10);
        assert(!strcmp(end, "\n") && (int)mask == (fault & 0x2f));
        return axp717_review_faults(&hw, mask);
    }
    assert(!strcmp(path, CHARGE_BEHAVIOUR));
    fault |= inject;
    return set(&hw, POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR, strcmp(v, "auto\n") != 0);
}
static void log_text(const char *msg) {}
static void log_number(u64 n) {}
#include "worker.inc"

static void properties(void) {
    struct value v;
    for (int bits = 0; bits < 256; ++bits) {
        fault = 0;
        source = 40;
        module = bits;
        assert(!battery(&hw, &v, POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR));
        assert(v.intval == !(bits & 2));
        assert(!set(&hw, POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR, 0) && module == (bits | 2));
        assert(!set(&hw, POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR, 1) && module == (bits & ~2));
        for (int i = 2; i < 5; ++i) {
            assert(set(&hw, POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR, i) == -EINVAL);
            assert(module == (bits & ~2));
        }
        fault = bits;
        for (source = 0; source <= 32; source += 32) {
            for (int first = 0; first < 2; ++first) {
                for (int i = 0; i < 2; ++i) {
                    int bat = first ^ i;
                    int expected = bat ? (bits & 4 ? POWER_SUPPLY_HEALTH_DEAD :
                        bits & 2 ? POWER_SUPPLY_HEALTH_HOT :
                        bits & 1 ? POWER_SUPPLY_HEALTH_COLD : POWER_SUPPLY_HEALTH_GOOD) :
                        (bits & 40 ? POWER_SUPPLY_HEALTH_OVERVOLTAGE :
                        source ? POWER_SUPPLY_HEALTH_GOOD : POWER_SUPPLY_HEALTH_UNKNOWN);
                    assert(get_health(bat) == expected && fault == bits);
                    assert(axp717_charge_faults(&hw) == (bits & 0x2f));
                }
            }
        }
        source = 40;
        int blocked = (bits & 0x2f) ? -EBUSY : 0;
        assert(set(&hw, POWER_SUPPLY_PROP_STATUS, POWER_SUPPLY_STATUS_CHARGING) == blocked);
        assert(set(&hw, POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR, 0) == blocked);
        assert(!!(module & 2) == !blocked);
        assert(!set(&hw, POWER_SUPPLY_PROP_STATUS, POWER_SUPPLY_STATUS_NOT_CHARGING));
        input = 0;
        assert(set_input(500000) == blocked && input == (blocked ? 0u : 8u));
        input = 38;
        assert(!set_input(500000) && input == 8);
        for (int n = 0; n <= 7; ++n) {
            cutoff = bits;
            int voltage = 2600000 + n * 100000;
            assert(!axp717_set_voltage_min_design(&hw, voltage));
            assert(cutoff == ((bits & ~0x70) | (n << 4)));
            assert(!battery(&hw, &v, POWER_SUPPLY_PROP_VOLTAGE_MIN) && v.intval == voltage);
        }
    }
    const int invalid[] = {INT_MIN, 2599999, 2600001, 2750000, 3300001, INT_MAX};
    cutoff = 0x63;
    for (unsigned i = 0; i < sizeof(invalid)/sizeof(*invalid); ++i)
        assert(axp717_set_voltage_min_design(&hw, invalid[i]) == -EINVAL && cutoff == 0x63);
    fail_read = 0x19;
    assert(charger_control() == -1);
    fail_read = 8;
    assert(get_health(0) == -1 && get_health(1) == -1 && fault == 0xff);
    assert(set(&hw, POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR, 0) == -EIO);
    input = 0;
    assert(set_input(500000) == -EIO && !input);
    input = 38;
    assert(!set_input(500000) && input == 8);
    fail_read = -1;
    fail_write = 1;
    assert(set(&hw, POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR, 1) == -EIO);
    fail_write = 0;
    assert(!acks);
}

static void reset(int bits) {
    hw = (struct axp20x_batt_ps){0};
    charge.settings = (struct battery_settings){70, 0};
    charge.enabled = charge.faults = 0;
    charge.online = 1;
    capacity = charge.last_capacity = 68;
    source = 40;
    channels = 13;
    fault = bits;
    module = acks = reviews = reads = relatch = 0;
    ns = 0;
}

static void event_race(int bit, int delivered) {
    static const char *names[] = {"Good", "Unknown", "Dead", "Hot", "Cold", "Over voltage"};
    reset(bit | 0x10); /* unrelated DCDC evidence must survive */
    int bat = bit < 8;
    char msg[256];
    /* Linux reads HEALTH while constructing the packet. Another observer
     * can read it before the worker, even if the packet is never queued. */
    int health = get_health(bat);
    assert(health > 0);
    int n = snprintf(msg, sizeof msg, "SUBSYSTEM=power_supply%cPOWER_SUPPLY_NAME=%s%c"
                     "POWER_SUPPLY_HEALTH=%s%cPOWER_SUPPLY_CAPACITY=68", 0,
                     bat ? "battery" : "axp20x-usb", 0, names[health], 0);
    assert(n > 0 && (size_t)n < sizeof msg);
    int flags = delivered ? power_event(msg, n+1) : 0;
    assert((!!((flags & USB_EVENT) || gauge_changed(flags, 68, 68))) == delivered);
    assert(get_health(bat) == health && !healthy_supplies());
    assert(update_charger(gauge_changed(flags, capacity, 68)));
    assert(!charger_control() && mode_seen == LIMIT_ONLY && reviews == 1);
    assert(get_health(bat) == health && fault == (bit | 0x10) && !acks);
    ns += 9*NSEC_PER_SEC;
    assert(update_charger(0) && !charger_control() && !acks);
    ns += NSEC_PER_SEC;
    assert(update_charger(0) && !charger_control() && mode_seen == LIMIT_ONLY);
    if (bit & 3) {
        assert(!acks && fault == (bit | 0x10));
        assert(update_charger(0) && !charger_control());
    } else {
        assert(acks == 1 && fault == 0x10);
        assert(update_charger(0) && charger_control() && mode_seen == NORMAL_INPUT);
    }
    /* A 70% cutoff needs neither a good fault register nor an ack. */
    module = 2;
    capacity = 70;
    reads = reviews = 0;
    fail_read = 8;
    assert(update_charger(1) && !charger_control() && !reads && !reviews);
    fail_read = -1;
    capacity = 69;
    assert(update_charger(1) && !charger_control());
}

static void recovery(void) {
    reset(32);
    module = 2;
    assert(axp717_review_faults(&hw, 32) == -EBUSY);
    assert(update_charger(0) && !charger_control() && !reviews);
    assert(update_charger(0) && reviews == 1 && !acks);
    ns += 31*NSEC_PER_SEC;
    assert(update_charger(0) && !acks); /* stale */
    ns += 10*NSEC_PER_SEC;
    fault |= 8;
    assert(axp717_review_faults(&hw, 32) == -EAGAIN && !hw.review_mask);
    assert(axp717_review_faults(&hw, 40) == -EAGAIN);
    ns += 10*NSEC_PER_SEC;
    fail_write = 1;
    assert(axp717_review_faults(&hw, 40) == -EIO && !acks && !hw.review_mask);
    fail_write = 0;
    assert(update_charger(0) && !acks);
    ns += 10*NSEC_PER_SEC;
    relatch = 1;
    assert(update_charger(0) && acks == 1 && fault == 1);
    assert(update_charger(0) && !charger_control());
    assert(axp717_review_faults(&hw, 1) == -EINVAL);
    assert(axp717_review_faults(&hw, 0) == -EINVAL);
    assert(axp717_review_faults(&hw, 16) == -EINVAL);
    assert(fault == 1);
    reset(0);
    inject = 8; /* fault between health check and the actual command */
    assert(!update_charger(0) && !charger_control() && fault == 8 && mode_seen == LIMIT_ONLY);
    inject = 0;
    int invalid[] = {0x19, 0, 8, 0xc0, 0xc4};
    for (unsigned i = 0; i < sizeof invalid / sizeof *invalid; ++i) {
        assert(axp717_review_faults(&hw, 8) == -EAGAIN);
        ns += 10*NSEC_PER_SEC;
        fail_read = invalid[i];
        assert(axp717_review_faults(&hw, 8) == -EIO && !hw.review_mask);
        fail_read = -1;
    }
    int *field[] = {&source, &source, &source, &channels, &adc[0], &adc[0], &adc[1],
                    &adc[1], &adc[2], &adc[2]};
    int bad[] = {8, 32, 42, 9, 3399, 4201, 4749, 5251, 3399, 4801};
    for (unsigned i = 0; i < sizeof bad / sizeof *bad; ++i) {
        int saved = *field[i];
        assert(axp717_review_faults(&hw, 8) == -EAGAIN && hw.review_mask);
        ns += 10*NSEC_PER_SEC;
        *field[i] = bad[i];
        assert(axp717_review_faults(&hw, 8) == (field[i] == &source ? -EBUSY : -EAGAIN));
        assert(!hw.review_mask);
        *field[i] = saved;
    }
    assert(!acks && fault == 8 && !hw.charge_lock);
    reset(0);
    for (source = 0; source < 256; ++source) {
        module = 0;
        int ready = (source & 42) == 40;
        assert(set(&hw, POWER_SUPPLY_PROP_STATUS, POWER_SUPPLY_STATUS_CHARGING) ==
               (ready ? 0 : -EBUSY));
        assert(charger_control() == ready);
        assert(!axp717_charge(&hw, false));
    }
}
int main(void) {
    properties();
    for (int bit = 1; bit <= 32; bit *= 2)
        if (bit != 16)
            for (int seen = 0; seen <= 1; ++seen)
                event_race(bit, seen);
    recovery();
    puts("ok - passive health, dropped events, independent cutoff and guarded fault recovery");
}
