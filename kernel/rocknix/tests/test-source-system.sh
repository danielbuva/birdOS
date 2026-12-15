#!/bin/bash
# No source archives, SDK, container engine, vault or hardware required.
set -euo pipefail
cd "$(dirname "$0")/../../.."
dir=tools/system
for script in "$dir"/*.sh; do bash -n "$script"; done
awk '
    NF != 3 || length($1) != 64 || $1 !~ /^[a-f0-9]+$/ { exit 1 }
    $2 !~ /^[a-z][a-z0-9.-]+$/ || seen[$2]++ { exit 1 }
    $3 !~ /^https:\/\// { exit 1 }
    /codeload.github.com/ && (length($NF) < 40 || substr($NF,length($NF)-39) !~ /^[a-f0-9]+$/) { exit 1 }
    END { if (!seen["freeaptx.tgz"] || !seen["ldacbt.tgz"] || !seen["libldac.tgz"] || !seen["fdk-aac.tgz"]) exit 1 }
    END { if (!seen["buildroot.tar.xz"] || !seen["patches.tgz"] || !seen["luajit.tgz"] || !seen["vulkan-headers.tgz"] || !seen["dbussy.tgz"] || !seen["overlays.tgz"] || !seen["joypads.tgz"]) exit 1 }
' "$dir/sources"
awk '
    NF != 2 || length($1) != 64 || $1 !~ /^[a-f0-9]+$/ { exit 1 }
    $2 !~ /^[a-zA-Z0-9_-]+\/[a-zA-Z0-9_.-]+$/ || seen[$2]++ { exit 1 }
    END { if (NR != 13) exit 1 }
' "$dir/ports.sha256"
for option in PACKAGE_SEATD_DAEMON SYSTEM_BIN_SH_BASH PACKAGE_ALSA_UTILS_APLAY PACKAGE_JQ PACKAGE_XMLSTARLET PACKAGE_SDL2_X11 aarch64 cortex_a53 TOOLCHAIN_BUILDROOT_GLIBC TOOLCHAIN_BUILDROOT_CXX \
    DOWNLOAD_FORCE_CHECK_HASHES REPRODUCIBLE INIT_SYSTEMD PACKAGE_XKEYBOARD_CONFIG \
    PACKAGE_MESA3D_GALLIUM_DRIVER_PANFROST PACKAGE_MESA3D_GALLIUM_DRIVER_KMSRO \
    PACKAGE_WLROOTS_XWAYLAND PACKAGE_WIREPLUMBER PACKAGE_PIPEWIRE PACKAGE_SBC \
    PACKAGE_SDL2_KMSDRM PACKAGE_IWD PACKAGE_NETWORK_MANAGER PACKAGE_COREUTILS; do
    grep -qx "BR2_$option=y" "$dir/rg34xx_sp_defconfig"
done
grep -qx '# BR2_TARGET_ENABLE_ROOT_LOGIN is not set' "$dir/rg34xx_sp_defconfig"
for applet in STAT UDHCPD; do grep -qx "CONFIG_$applet=y" "$dir/busybox.fragment"; done
export BIRD_SOURCE_DIR
BIRD_SOURCE_DIR=$(mktemp -d)
trap 'rm -rf "$BIRD_SOURCE_DIR"' EXIT
# Keep the reader alive through trailing record padding without hiding
# a truncated member or an unsuccessful producer.
(
    sed -n '/^extract_guest() {$/,/^}$/p' "$dir/build.sh" >"$BIRD_SOURCE_DIR/extract"
    cd "$BIRD_SOURCE_DIR"
    source ./extract
    guest=$PWD/guest
    mkdir "$guest"
    dd if=/dev/zero of=sample bs=4096 count=2 2>/dev/null
    COPYFILE_DISABLE=1 tar cf stream.tar sample
    { cat stream.tar; dd if=/dev/zero bs=65536 count=64 2>/dev/null; } | extract_guest
    cmp sample "$guest/sample"
    if { cat stream.tar; exit 13; } | extract_guest; then exit 1; fi
    if head -c 1024 stream.tar | extract_guest 2>/dev/null; then exit 1; fi
)
# Source-only replay carries archives, never pre-existing Buildroot locks.
(
    mkdir -p "$BIRD_SOURCE_DIR/sdk/cache/cairo"
    printf sample >"$BIRD_SOURCE_DIR/sdk/cache/cairo/input.tar"
    printf extra >"$BIRD_SOURCE_DIR/sdk/cache/cairo/undeclared"
    printf '%064d  cairo/input.tar\n' 0 >"$BIRD_SOURCE_DIR/ports.sha256"
    sed -n '/^mkdir cache$/,/^done <\/recipe\/ports.sha256$/p' "$dir/port-libs.sh" |
        sed -e 's|/base/cache|$PWD/sdk/cache|g' -e 's|/recipe/ports.sha256|ports.sha256|' \
        >"$BIRD_SOURCE_DIR/stage-cache"
    cd "$BIRD_SOURCE_DIR"
    bash -eu stage-cache
    test cache/cairo/input.tar -ef sdk/cache/cairo/input.tar
    test ! -e cache/cairo/undeclared
    : >cache/cairo/.lock
    test ! -e sdk/cache/cairo/.lock
)
# Exercise the patched kernel cases without ever touching a real PMIC.
(
    cd "$BIRD_SOURCE_DIR"
    patch="$OLDPWD/$dir/axp717.patch"
    grep -Fqx $'+\tregmap_reg_range(AXP717_INPUT_CUR_LIMIT_CTRL, AXP717_INPUT_CUR_LIMIT_CTRL),' "$patch"
    grep -Fqx $'+\tregmap_reg_range(AXP717_MODULE_EN_CONTROL_2, AXP717_MODULE_EN_CONTROL_2),' "$patch"
    cat >pmic.c <<'EOF'
#include <assert.h>
#include <errno.h>
#include <limits.h>
#define AXP717_ON_INDICATE 0
#define AXP717_PMU_FAULT 8
#define AXP717_MODULE_EN_CONTROL_2 0x19
#define AXP717_CHRG_ENABLE 2
#define AXP717_VSYS_V_POWEROFF 0x24
#define AXP717_PWR_STATUS_VBUS_GOOD 32
#define AXP717_PMU_FAULT_VBUS 32
#define AXP717_PMU_FAULT_VSYS 8
#define AXP717_BATT_PMU_FAULT_MASK 7
#define AXP717_BATT_UVLO_2_5V 4
#define AXP717_BATT_OVER_TEMP 2
#define AXP717_BATT_UNDER_TEMP 1
#define AXP717_BAT_VMIN_MIN_UV 2600000
#define AXP717_BAT_VMIN_MAX_UV 3300000
#define AXP717_BAT_VMIN_STEP 100000
#define AXP717_V_OFF_MASK 0x70
#define FIELD_GET(mask,x) (((x) & (mask)) >> 4)
#define FIELD_PREP(mask,x) (((x) << 4) & (mask))
enum { POWER_SUPPLY_PROP_HEALTH, POWER_SUPPLY_PROP_VOLTAGE_MIN, POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR };
enum { POWER_SUPPLY_CHARGE_BEHAVIOUR_AUTO, POWER_SUPPLY_CHARGE_BEHAVIOUR_INHIBIT_CHARGE };
enum { POWER_SUPPLY_HEALTH_GOOD, POWER_SUPPLY_HEALTH_UNKNOWN, POWER_SUPPLY_HEALTH_DEAD,
       POWER_SUPPLY_HEALTH_HOT, POWER_SUPPLY_HEALTH_COLD, POWER_SUPPLY_HEALTH_OVERVOLTAGE };
static int fault, vbus, cutoff, module, fail;
struct axp20x_batt_ps { int regmap; };
struct value { int intval; };
#define regmap_read(map,addr,to) (fail == 1 ? -EIO : (*(to) = read_reg(addr), 0))
static int read_reg(int addr) {
    if (addr == 0x19) return module;
    assert(addr == 0 || addr == 8 || addr == 0x24);
    return addr == 8 ? fault : addr == 0 ? vbus : cutoff;
}
static int regmap_write(int map, int addr, int v) {
    assert(addr == 8 && v && !(v & ~fault));
    if (fail == 2) return -EIO;
    fault &= ~v;
    return 0;
}
static int regmap_update_bits(int map, int addr, int mask, int v) {
    if (addr == 0x19) {
        assert(mask == 2);
        if (fail == 2) return -EIO;
        module = (module & ~mask) | (v & mask);
        return 0;
    }
    assert(addr == 0x24 && mask == 0x70);
    cutoff = (cutoff & ~mask) | (v & mask);
    return 0;
}
static int usb(struct axp20x_batt_ps *power, struct value *val) {
    int ret, v;
    switch (POWER_SUPPLY_PROP_HEALTH) {
EOF
    sed -n '/^+++ b.*usb_power.c$/,/^--- / { /^+[^+]/ { s/^+//; p; }; }' "$patch" >>pmic.c
    cat >>pmic.c <<'EOF'
    }
    return -EINVAL;
}
static int battery(struct axp20x_batt_ps *axp20x_batt, struct value *val, int prop) {
    int ret, reg;
    switch (prop) {
EOF
    sed -n '/^+++ b.*battery.c$/,/^+static int/ { /^+.*case POWER_SUPPLY_PROP_STATUS:/d; /^+[^+s]/ { s/^+//; p; }; }' "$patch" >>pmic.c
    printf '    }\n    return -EINVAL;\n}\n' >>pmic.c
    sed -n '/^+static int axp717_set_voltage_min_design/,/^+}/ { s/^+//; p; }' "$patch" >>pmic.c
    cat >>pmic.c <<'EOF'
static int set_behaviour(struct axp20x_batt_ps *axp20x_batt, struct value *val) {
    switch (POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR) {
EOF
    sed -n '/^+static int axp717_set_voltage_min_design/,$ {
        /^+.*case POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR:/,/^+.*case POWER_SUPPLY_PROP_STATUS:/ {
            /case POWER_SUPPLY_PROP_STATUS:/d; /^+/ { s/^+//; p; }
        }
    }' "$patch" >>pmic.c
    cat >>pmic.c <<'EOF'
    }
    return -EINVAL;
}
int main(void) {
    struct axp20x_batt_ps ps = {0};
    struct value v;
    for (int bits = 0; bits < 256; ++bits) {
        module = bits;
        assert(!battery(&ps, &v, POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR));
        assert(v.intval == !(bits & 2));
        v.intval = 0;
        assert(!set_behaviour(&ps, &v) && module == (bits | 2));
        v.intval = 1;
        assert(!set_behaviour(&ps, &v) && module == (bits & ~2));
        for (v.intval = 2; v.intval < 5; ++v.intval)
            assert(set_behaviour(&ps, &v) == -EINVAL && module == (bits & ~2));
        fault = bits;
        for (int expected = bits;;) {
            assert(!battery(&ps, &v, POWER_SUPPLY_PROP_HEALTH));
            assert(v.intval == (expected & 4 ? POWER_SUPPLY_HEALTH_DEAD :
                expected & 2 ? POWER_SUPPLY_HEALTH_HOT :
                expected & 1 ? POWER_SUPPLY_HEALTH_COLD : POWER_SUPPLY_HEALTH_GOOD));
            if (!(expected & 7)) break;
            expected &= ~(expected & 4 ? 4 : expected & 2 ? 2 : 1);
            assert(fault == expected);
        }
        for (vbus = 0; vbus <= 32; vbus += 32) {
            fault = bits;
            assert(!usb(&ps, &v));
            assert(v.intval == (bits & 40 ? POWER_SUPPLY_HEALTH_OVERVOLTAGE :
                vbus ? POWER_SUPPLY_HEALTH_GOOD : POWER_SUPPLY_HEALTH_UNKNOWN));
            assert(fault == (bits & ~40));
        }
        for (int n = 0; n <= 7; ++n) {
            cutoff = bits;
            int voltage = 2600000 + n * 100000;
            assert(!axp717_set_voltage_min_design(&ps, voltage));
            assert(cutoff == ((bits & ~0x70) | (n << 4)));
            assert(!battery(&ps, &v, POWER_SUPPLY_PROP_VOLTAGE_MIN) && v.intval == voltage);
        }
    }
    const int invalid[] = {INT_MIN, 2599999, 2600001, 2750000, 3300001, INT_MAX};
    cutoff = 0x63;
    for (unsigned i = 0; i < sizeof(invalid)/sizeof(*invalid); ++i) {
        assert(axp717_set_voltage_min_design(&ps, invalid[i]) == -EINVAL && cutoff == 0x63);
    }
    fail = 1;
    assert(battery(&ps, &v, POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR) == -EIO);
    fail = 2;
    v.intval = 0;
    assert(set_behaviour(&ps, &v) == -EIO);
    fault = 0xff;
    for (fail = 1; fail <= 2; ++fail) {
        assert(usb(&ps, &v) == -EIO && battery(&ps, &v, POWER_SUPPLY_PROP_HEALTH) == -EIO);
        assert(fault == 0xff);
    }
}
EOF
    cc -std=c11 -Wall -Werror pmic.c -o pmic
    ./pmic
)
# Use the new IRQ and limit paths against register fields. Include the
# consumer's own notification in the event stream to exercise coalescing.
(
    cd "$BIRD_SOURCE_DIR"
    patch="$OLDPWD/$dir/h700-power.patch"
    worker="$OLDPWD/launcher/bird-powerstate.c"
    cat >gauge.c <<'EOF'
#include <assert.h>
#include <errno.h>
#include <stddef.h>
typedef unsigned long u64;
typedef int irqreturn_t;
#define IRQ_HANDLED 1
#define AXP717_BATT_PERCENT_DATA 0xa4
struct axp20x_usb_power { int max_input_cur, input_lock, curr_lim_fld; };
struct axp20x_batt_ps { int regmap, batt, last_soc; };
static int err, notifications, locks, writes;
static unsigned input, soc;
static void mutex_lock(int *lock) { assert(!*lock && !locks); *lock = ++locks; }
static void mutex_unlock(int *lock) { assert(*lock && locks == 1); *lock = --locks; }
static int regmap_field_read(int field, unsigned *value) {
    assert(field == 0x17 && locks == 1);
    if (err == 1) return -EIO;
    *value = input;
    return 0;
}
static int regmap_field_write(int field, unsigned value) {
    assert(field == 0x17 && locks == 1 && input > value);
    if (err == 2) return -EIO;
    input = value;
    ++writes;
    return 0;
}
static int regmap_read(int map, int reg, unsigned *value) {
    assert(map == 1 && reg == 0xa4);
    if (err == 1) return -EIO;
    *value = soc;
    return 0;
}
static void power_supply_changed(int supply) { assert(supply == 2); ++notifications; }
EOF
    sed -n '/^+static int axp717_bound_input/,/^+}/s/^+//p
            /^+static irqreturn_t axp717_soc_irq/,/^+}/s/^+//p' "$patch" >>gauge.c
    sed -n '/^static int string_equal_bounded/,/^}/p
            /^enum { SUPPLY/,/^static int receive_events/ { /^static int receive_events/!p; }' "$worker" >>gauge.c
    cat >>gauge.c <<'EOF'
int main(void) {
    struct axp20x_usb_power usb = {1500000, 0, 0x17};
    struct axp20x_batt_ps batt = {1, 2, -1};
    for (unsigned code = 0; code < 64; ++code) {
        input = code;
        writes = 0;
        assert(axp717_bound_input(&usb) == (code > 28));
        assert(input == (code > 28 ? 28 : code));
        assert(!axp717_bound_input(&usb) && !locks && writes == (code > 28));
    }
    input = 38;
    for (err = 1; err <= 2; ++err) {
        assert(axp717_bound_input(&usb) == -EIO && input == 38 && !locks);
    }
    err = 0;
    usb.max_input_cur = 0;
    assert(!axp717_bound_input(&usb) && input == 38);
    usb.max_input_cur = 99999;
    assert(axp717_bound_input(&usb) == -EINVAL && input == 38);
    usb.max_input_cur = 524999;
    assert(axp717_bound_input(&usb) == 1 && input == 8);
    for (soc = 0; soc <= 100; ++soc) {
        assert(axp717_soc_irq(1, &batt) == IRQ_HANDLED);
        assert(axp717_soc_irq(1, &batt) == IRQ_HANDLED);
        assert(notifications == (int)soc + 1);
    }
    for (; soc < 256; ++soc) axp717_soc_irq(1, &batt);
    err = 1;
    soc = 68;
    axp717_soc_irq(1, &batt);
    assert(notifications == 101);
    err = 0;
    axp717_soc_irq(1, &batt);
    assert(notifications == 102);

    const char event[] = "change@\0SUBSYSTEM=power_supply\0POWER_SUPPLY_NAME=battery\0"
                         "POWER_SUPPLY_ONLINE=0\0POWER_SUPPLY_CAPACITY=68";
    const char fake[] = "SUBSYSTEM=input\0POWER_SUPPLY_NAME=battery";
    const char usb_event[] = "SUBSYSTEM=power_supply\0POWER_SUPPLY_NAME=axp20x-usb\0"
                             "POWER_SUPPLY_ONLINE=0";
    int flags = power_event(event, sizeof(event));
    assert(flags == (SUPPLY | BATTERY_EVENT));
    assert(!power_event(fake, sizeof(fake)));
    assert(power_event(usb_event, sizeof(usb_event)) == (SUPPLY | USB_EVENT | REMOVAL));
    assert(gauge_changed(flags, 68, 69) && gauge_changed(flags, 70, 69));
    assert(!gauge_changed(flags, 70, 70) && !gauge_changed(SUPPLY, 68, 69));
    assert(!gauge_changed(flags, -1, 68) && !gauge_changed(flags, 101, 68));
}
EOF
    cc -std=c11 -Wall -Wextra -Wno-unused-parameter -Werror gauge.c -o gauge
    ./gauge
)
# Exercise the actual dual-route decisions with simulated ID, power
# and ADC reads. A refcount imbalance must fail even on error paths.
(
    cd "$BIRD_SOURCE_DIR"
    patch="$OLDPWD/$dir/h700-usb.patch"
    cat >vbus.c <<'EOF'
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#define POWER_SUPPLY_PROP_VOLTAGE_NOW 1
union power_supply_propval { int intval; };
struct sun4i_usb_phy { int *vbus; bool regulator_on; };
struct sun4i_usb_phy_data {
    struct sun4i_usb_phy phys[1];
    int id_det;
    int *vbus_power_supply;
};
static int uv, voltage_error, id_after, vbus_after, fail, changes, votes, reads;
static int power_supply_get_property(int *supply, int prop, union power_supply_propval *v) {
    assert(supply == &uv && prop == POWER_SUPPLY_PROP_VOLTAGE_NOW);
    reads++;
    v->intval = *supply;
    return voltage_error;
}
static int regulator_enable(int *v) {
    assert(v == &votes && !*v);
    changes++;
    if (!fail) (*v)++;
    return fail;
}
static int regulator_disable(int *v) {
    assert(v == &votes && *v == 1);
    changes++;
    if (!fail) (*v)--;
    return fail;
}
#define sun4i_usb_phy0_get_id_det(d) (id_after)
#define sun4i_usb_phy0_get_vbus_det(d) (vbus_after)
EOF
    sed -n '/^+static int sun4i_usb_phy0_drive/,/^+}/s/^+//p' "$patch" >>vbus.c
    cat >>vbus.c <<'EOF'
int main(void) {
    struct sun4i_usb_phy_data d = { .phys[0].vbus = &votes, .id_det = -1 };
    assert(sun4i_usb_phy0_drive(&d, 0, 0) == -ENODEV);
    d.vbus_power_supply = &uv;
    for (int id = -1; id <= 2; ++id)
        for (int v = -1; v <= 2; ++v) {
            if (!id && !v) continue;
            int ok = (id == 0 || id == 1) && (v == 0 || v == 1);
            assert((sun4i_usb_phy0_drive(&d, id, v) == 0) == ok);
        }
    assert(!reads && !changes);
    voltage_error = -EIO;
    assert(sun4i_usb_phy0_drive(&d, 0, 0) == -EIO);
    voltage_error = 0;
    int unsafe[] = { -1, 800000, 4800000, 5250000 };
    for (unsigned i = 0; i < sizeof(unsafe) / sizeof(*unsafe); i++) {
        uv = unsafe[i];
        assert(sun4i_usb_phy0_drive(&d, 0, 0) == -EAGAIN);
    }
    uv = 0;
    for (int level = -1; level <= 1; level += 2) {
        id_after = level;
        assert(sun4i_usb_phy0_drive(&d, 0, 0) == -EAGAIN);
        id_after = 0;
        vbus_after = level;
        assert(sun4i_usb_phy0_drive(&d, 0, 0) == -EAGAIN);
        vbus_after = 0;
    }
    assert(!changes && !votes && !d.phys[0].regulator_on);
    fail = -EIO;
    assert(sun4i_usb_phy0_drive(&d, 0, 0) == -EIO && !d.phys[0].regulator_on);
    fail = 0;
    assert(!sun4i_usb_phy0_drive(&d, 0, 0) && d.phys[0].regulator_on);
    d.id_det = 0;
    assert(!sun4i_usb_phy0_drive(&d, 0, 0) && changes == 2);
    fail = -EIO;
    assert(sun4i_usb_phy0_drive(&d, 1, 0) == -EIO && d.phys[0].regulator_on);
    fail = 0;
    assert(!sun4i_usb_phy0_drive(&d, 0, 1) && !d.phys[0].regulator_on);
    assert(!sun4i_usb_phy0_drive(&d, 0, 0) && !votes && changes == 4);
    d.id_det = 1;
    assert(!sun4i_usb_phy0_drive(&d, 0, 0) && votes);
    assert(sun4i_usb_phy0_drive(&d, -EIO, 0) == -EIO && !votes);
    assert(!sun4i_usb_phy0_drive(&d, 0, 0) && votes);
    assert(!sun4i_usb_phy0_drive_off(&d.phys[0]) && !votes);
}
EOF
    cc -std=c11 -Wall -Wextra -Werror vbus.c -o vbus
    ./vbus
)
# Exercise the same settings and timeout decisions on both host platforms.
# Real chroot tests also execute the entire AArch64 worker in the guest.
(
    cd "$BIRD_SOURCE_DIR"
    worker="$OLDPWD/$dir/bird-standby.c"
    cat >standby.c <<'EOF'
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <limits.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#define CONFIG "./system.cfg"
#define POWER "/mock"
#define SYSTEMCTL "systemctl"
static const char *status;
static int online, service;
static bool native;
static bool exists(const char *path) {
    assert(!strcmp(path, "/run/bird-powerstate/charge-ready"));
    return native;
}
static int value(const char *path) {
    assert(!strcmp(path, "/mock/axp20x-usb/online"));
    return online;
}
static bool get(const char *path, char *out, size_t size) {
    assert(!strcmp(path, "/mock/battery/status"));
    return status && (size_t)snprintf(out, size, "%s", status) < size;
}
#define run(ms,cancel,cmd,action,quiet,unit) \
    (assert(cancel && ms > 0 && !strcmp(cmd, "systemctl") && !strcmp(action, "is-active") && \
            !strcmp(quiet, "--quiet") && !strcmp(unit, "bird-charge-limit.service")), service)
EOF
    sed -n -e '/^enum policy /,/^};/p' -e '/^static int number(/,/^}/p' \
        -e '/^struct snapshot {/,/^};/p' -e '/^static bool wake_input(/,/^}/p' \
        -e '/^static struct settings settings(/,/^}/p' -e '/^static bool protected(/,/^}/p' \
        "$worker" >>standby.c
    cat >>standby.c <<'EOF'
static struct snapshot saved, disk;
static int pad_index = -1, grabs[64], retries;
static bool verified, writable;
static bool internal_pad(int fd) {
    assert(fd == 9);
    return verified;
}
static bool remember(void) {
    if (!writable) return false;
    disk = saved;
    return true;
}
static ssize_t store(int fd, const char *text, size_t len, off_t offset) {
    assert(disk.interval && disk.event == 4);
    if (retries) { retries--; return len; }
    return pwrite(fd, text, len, offset);
}
#define pwrite store
EOF
    sed -n -e '/^static int poll_value(/,/^}/p' -e '/^static bool sticks(/,/^}/p' "$worker" |
        sed 's|/sys/class/input/event%u/device/poll|./event%u|' >>standby.c
    cat >>standby.c <<'EOF'
static void interval(int expected, const char *replace) {
    int fd = open("event4", O_RDWR | O_CREAT, 0600);
    assert(fd >= 0 && poll_value(fd) == expected);
    if (replace) {
        assert(!ftruncate(fd, 0));
        assert(write(fd, replace, strlen(replace)) == (ssize_t)strlen(replace));
    }
    close(fd);
}
static void check_sticks(void) {
    assert(wake_input("axp20x-pek") && wake_input("gpio-keys-lid"));
    assert(!wake_input("H700 Gamepad") && !wake_input("external"));
    interval(-1, "10\n");
    assert(sticks(false) && !saved.interval);
    pad_index = 4;
    assert(sticks(false) && !saved.interval);
    grabs[4] = 10;
    assert(!sticks(false) && !saved.interval);
    verified = true;
    assert(!sticks(false) && !saved.interval); /* snapshot failed */
    writable = true;
    interval(10, "0\n");
    assert(sticks(false) && !saved.interval);
    interval(0, "11\n");
    assert(!sticks(false) && !saved.interval);
    interval(11, "10\n");
    retries = 2; /* installed callback rewrote the old interval */
    assert(sticks(false) && !retries && disk.interval == 10);
    interval(0, NULL);
    pad_index = -1;
    grabs[4] = 0;
    saved = disk; /* a fresh worker recovers after a crash */
    assert(sticks(true));
    interval(10, "6\n");
    assert(sticks(true));
    interval(6, NULL);
    assert(!rename("event4", "disconnected"));
    assert(sticks(true));
    interval(-1, "0\n");
    assert(sticks(true));
    interval(0, NULL); /* a different controller at the same index */
}
int main(void) {
    check_sticks();
    struct settings s = settings();
    assert(s.enabled && s.timed && s.park && s.dpms && s.delay == 900 && s.running == 900);
    FILE *f = fopen(CONFIG, "w");
    assert(f);
    fputs("system.suspendmode=off\nsystem.suspend.enable_timed_shutdown=0\n"
          "system.suspend.park_cores=0\nsystem.suspend.dpms=0\nsystem.shutdown_delay=-1\n"
          "system.shutdown_delay_running_game=27\nextra.key=value=more\n", f);
    assert(!fclose(f));
    s = settings();
    assert(s.enabled && !s.timed && !s.park && !s.dpms && s.delay == 900 && s.running == 27);
    f = fopen(CONFIG, "a");
    assert(f);
    fputs("system.suspendmode=mem\nsystem.shutdown_delay=0\n", f);
    assert(!fclose(f));
    s = settings();
    assert(!s.enabled && s.delay == 0 && s.running == 27);
    for (online = -1; online < 3; online++) {
        for (int p = STOCK; p <= NATIVE; p++) {
            status = NULL; assert(protected(p));
            status = "Charging"; assert(protected(p));
            status = "Unknown"; assert(protected(p));
            status = "truncated"; assert(protected(p));
            status = "Not charging";
            native = true;
            service = 0;
            assert(protected(p) == (online < 0 || online > 1 || (online && p != STOCK)));
            service = -1;
            assert(protected(p) == (online < 0 || online > 1 || (online && p != STOCK)));
            service = 3;
            native = false;
            assert(protected(p) == (online < 0 || online > 1));
        }
    }
}
EOF
    cc -std=gnu11 -Wall -Wextra -Werror standby.c -o standby
    ./standby
)
# Exercise the recipe's actual cursor expression with an unsigned DS address.
(
    cd "$BIRD_SOURCE_DIR"
    transform=$(awk -F"'" '/sed -i .*fpMC->fseek/ {print $2}' "$OLDPWD/$dir/cores.sh")
    test -n "$transform"
    sed "$transform" >cursor.c <<'EOF'
#include <assert.h>
#include <stdio.h>
static unsigned position;
static void seek(unsigned addr, int origin) {
    assert(origin == SEEK_SET);
    position = addr;
}
static void ensure(unsigned addr) {
    struct { void (*fseek)(unsigned, int); } memory = {seek}, *fpMC = &memory;
    fpMC->fseek(addr-1, SEEK_SET);
}
int main(void) {
    ensure(512); assert(position == 511);
    ensure(0); assert(position == 0);
    ensure(1); assert(position == 0);
    ensure(65536); assert(position == 65535);
}
EOF
    cc -Wall -Werror cursor.c -o cursor
    ./cursor
)
# The real generated tables are tested inside apps.sh. Keep a small stand-in
# so the direct reader and handoff can also run without any source archives.
(
    cd "$BIRD_SOURCE_DIR"
    cat >bird_defaults.h <<'EOF'
static const char *const bird_hotkeys[][2] = {{"input_enable_hotkey_btn", "10"}};
static const char *const bird_paths[][2] = {{"libretro_directory", "/tmp/cores"}};
static const char bird_no_analog[] = "n64", bird_no_runahead[] = "n64", bird_no_rewind[] = "n64";
static const char *const bird_ratios[] = {"4/3", "16/9", "", "", "", "", "", "", "", "", "",
                                           "", "", "", "", "", "", "", "", "", "", "", "core"};
EOF
    cc -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror -I. "$OLDPWD/$dir/check-session.c" -o session
    ./session
    sed -n '/^+enum bird_resume_phase$/,/^+}$/s/^+//p' "$OLDPWD/$dir/bird-resume.patch" >resume-api.h
    cc -std=c11 -Wall -Wextra -Werror -I. "$OLDPWD/$dir/check-resume.c" -o resume
    ./resume
    cc -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror "$OLDPWD/$dir/check-save.c" -o save
    mkdir empty
    (cd empty && ../save)
    runner=$OLDPWD/kernel/rocknix/stock-root/run-content.sh
    sed -n -e '/^retroarch_save_profile() {$/,/^}$/p' -e '/^retroarch_binary() {$/,/^}$/p' \
        -e '/^set_retroarch_key() {$/,/^}$/p' -e '/^prepare_retroarch_osd() {$/,/^}$/p' \
        -e '/^run_selected() {$/,/^}$/p' "$runner" |
        sed -e 's|/storage/bird-data|data|g' -e 's|/storage/roms/bezels|bezels|g' \
            -e 's|/storage/\.config/retroarch|retroarch|g' >direct.sh
    source ./direct.sh
    SESSION_MODE=content KIND=1 BIRD_EMULATOR=retroarch BIRD_PLATFORM=gb BIRD_CORE=gambatte
    CONTENT='/storage/roms/GB/A & B.gb' RUN_CONTENT=/flash/bird/run-content.sh
    RETROARCH_CONFIG=base.cfg OSD_TARGET=osd
    get_setting() { :; }
    run_managed() { printf '%s\n' "$@" >launched; }
    mkdir -p data/Bird/state retroarch/config/Gambatte
    echo bird-saves-v1 >data/Bird/state/save-profile
    echo 'config_save_on_exit = "false"' >base.cfg
    prepare_retroarch_osd
    run_selected
    grep -Fxq -- --retroarch launched
    BIRD_ARCH_READER=$(declare -f get_setting)
    J_CONF=/storage/.config/system/configs/system.cfg
    prepare_retroarch_osd
    run_selected
    grep -Fxq -- --retroarch launched
    touch retroarch/config/Gambatte/Gambatte.opt
    J_CONF=/storage/custom/profile.cfg prepare_retroarch_osd
    run_selected
    grep -Fxq -- --retroarch launched
    prepare_retroarch_osd
    run_selected
    printf '%s\n' /usr/bin/retroarch --bird-session gb gambatte "$CONTENT" \
        'data/Saves/GB/A & B.gb' 'data/States/gambatte/GB/A & B.gb' >expected
    cmp launched expected
    test -d 'data/Saves/GB/A & B.gb' && test -d 'data/States/gambatte/GB/A & B.gb'
    test ! -e .retroarch.cfg
    for BIRD_CORE in gpsp desmume pcsx_rearmed32; do
        run_selected
        grep -Fxq /usr/bin/retroarch32 launched
    done
    BIRD_CORE=pcsx_rearmed
    run_selected
    grep -Fxq /usr/bin/retroarch launched
    rm launched
    echo future >data/Bird/state/save-profile
    if run_selected; then exit 1; fi
    test ! -e launched
    echo bird-saves-v1 >data/Bird/state/save-profile
    touch bezels
    run_selected
    grep -Fxq -- --retroarch launched
    rm bezels
    get_setting() { echo custom; }
    prepare_retroarch_osd
    run_selected
    grep -Fxq -- --retroarch launched
    BIRD_ARCH_READER=$(declare -f get_setting)
    for extra in 'input_player2_joypad_index = "0"' '  input_player1_b_btn = "1"' \
        ' config_save_on_exit = "true"' $'#include\t"extra.cfg"' '#reference "user.cfg"'; do
        printf '%s\n' 'config_save_on_exit = "false"' "$extra" >base.cfg
        prepare_retroarch_osd
        run_selected
        grep -Fxq -- --retroarch launched
    done
)
# Compile the actual shortcut predicate against disposable user directories.
# Even a hidden entry, missing upperdir or custom search path must keep scoring.
(
    cd "$BIRD_SOURCE_DIR"
    cat >check.c <<'EOF'
#include <assert.h>
#include <dirent.h>
#include <errno.h>
#include <stdbool.h>
#include <string.h>
#include <sys/stat.h>
typedef struct {
    const char *dir_autoconfig;
    struct { unsigned vid, pid; const char *name, *phys, *joypad_driver; } device_info;
} autoconfig_handle_t;
#define BIRD_PAD_NAME "H700 Gamepad"
#define BIRD_PAD_VID 0x484b
#define BIRD_PAD_PID 0x14df
#define BIRD_PAD_DRIVER "udev"
EOF
    sed -n '/^+static bool bird_internal_pad/,/^+}/ { s/^+//; s|"/storage/joypads"|"upper"|; p; }' \
        "$OLDPWD/$dir/h700-pad.patch" >>check.c
    cat >>check.c <<'EOF'
int main(void) {
    autoconfig_handle_t pad = { "/tmp/joypads", { 0x484b, 0x14df, "H700 Gamepad", "rocknix-singleadc-joypad/input0", "udev" } };
    assert(!bird_internal_pad(&pad));
    assert(!mkdir("upper", 0700));
    assert(bird_internal_pad(&pad));
    pad.device_info.phys = "usb/accessory";
    assert(!bird_internal_pad(&pad));
    pad.device_info.phys = "rocknix-singleadc-joypad/input0";
    pad.device_info.joypad_driver = "sdl2";
    assert(!bird_internal_pad(&pad));
    pad.device_info.joypad_driver = "udev";
    pad.device_info.pid++;
    assert(!bird_internal_pad(&pad));
    pad.device_info.pid--;
    pad.device_info.name = "other";
    assert(!bird_internal_pad(&pad));
    pad.device_info.name = "H700 Gamepad";
    pad.dir_autoconfig = "/custom";
    assert(!bird_internal_pad(&pad));
    pad.dir_autoconfig = "/tmp/joypads";
    assert(!mkdir("upper/.custom", 0700));
    assert(!bird_internal_pad(&pad));
}
EOF
    cc -std=c11 -Wall -Werror check.c -o check
    ./check
)
echo partial >"$BIRD_SOURCE_DIR/buildroot.tar.xz"
for mode in check base apps clients system system-test system-packs system-packs-test update-test native-update-test boot-test armhf apps-armhf system-multilib system-multilib-test reader providers port-libs system-full system-full-test native-apps system-native system-native-test; do
    if "$dir/build.sh" "$mode" >"$BIRD_SOURCE_DIR/log" 2>&1; then exit 1; fi
    grep -q 'buildroot.tar.xz: FAILED' "$BIRD_SOURCE_DIR/log"
done
# Record the requested archives without a builder, network or local caches.
# The reduced build must still check every source for PPSSPP and OpenBOR.
(
    stub=$BIRD_SOURCE_DIR/stub
    mkdir "$stub"
    printf '#!/bin/sh\ncat\n' >"$stub/shasum"
    printf '#!/bin/sh\nexit 0\n' >"$stub/docker"
    chmod +x "$stub/"*
    for mode in native-apps providers; do
        PATH="$stub:$PATH" "$dir/build.sh" "$mode" | awk '$2 ~ /^providers\// {print $2}' >"$stub/$mode"
    done
    awk '{print "providers/" $2}' "$dir/providers.sources" | cmp - "$stub/providers"
    grep -Ev '/(PortMaster.zip|PortMaster-GUI.tgz|drastic.tar.gz|box64.tgz|box86.tgz|compat.tar.gz|koreader.zip)$' \
        "$stub/providers" | cmp - "$stub/native-apps"
)
# A defconfig request silently ignored by Kconfig is not a build.
cp "$dir/rg34xx_sp_defconfig" "$BIRD_SOURCE_DIR/config"
sed '/BR2_PACKAGE_XKEYBOARD_CONFIG/d' "$BIRD_SOURCE_DIR/config" >"$BIRD_SOURCE_DIR/resolved"
bash "$dir/check-config.sh" "$BIRD_SOURCE_DIR/config" "$BIRD_SOURCE_DIR/config"
if bash "$dir/check-config.sh" "$BIRD_SOURCE_DIR/config" "$BIRD_SOURCE_DIR/resolved" 2>"$BIRD_SOURCE_DIR/log"; then
    exit 1
fi
grep -q BR2_PACKAGE_XKEYBOARD_CONFIG "$BIRD_SOURCE_DIR/log"

# The reviewed install surface is also the source build surface.
python3 -B - <<'PY'
from pathlib import Path
import re
base = Path("tools/system")
entries = set()
sources = set()
for row in (base/"cores.lock").read_text().splitlines():
    sha, name, package, path, repo, revision = row.split()
    assert re.fullmatch("[0-9a-f]{64}", sha)
    assert re.fullmatch("[0-9a-f]{40}", revision)
    assert re.fullmatch("[A-Za-z0-9._-]+/[A-Za-z0-9._-]+", repo)
    assert re.fullmatch("[a-z0-9_]+", name)
    assert re.fullmatch("[a-z0-9_-]+", package)
    if path == ".":
        assert name not in entries
        entries.add(name)
        source = name
    else:
        assert name in entries and re.fullmatch("[a-z0-9_/-]+", path)
        assert not path.startswith("/")
        source = name + "-" + Path(path).name
    assert source not in sources
    sources.add(source)
policy = Path("kernel/rocknix/system-prune.tsv").read_text().splitlines()
assert entries == {line.split()[1] for line in policy if line.startswith("keep-core\t")}
sizes = Path("configurator/pack-sizes.tsv").read_text().splitlines()
assert {f"core-{name.replace('_', '-')}" for name in entries} == {
    line.split()[0] for line in sizes if line.startswith("core-")
}
PY
mkdir -p "$BIRD_SOURCE_DIR/core"
echo damaged >"$BIRD_SOURCE_DIR/core/gambatte.tgz"
if "$dir/build.sh" fetch-cores gambatte >"$BIRD_SOURCE_DIR/log" 2>&1; then exit 1; fi
grep -q 'gambatte.tgz: FAILED' "$BIRD_SOURCE_DIR/log"
for name in unsupported '../source' 'gambatte puae2021'; do
    if "$dir/build.sh" cores "$name"; then exit 1; else test "$?" = 2; fi
done

# Source guests exercise the same overlay generator without accepting
# a release authority or any caller-provided module in its place.
overlay=kernel/rocknix/build-stock-root-early-initramfs.sh
mkdir "$BIRD_SOURCE_DIR/linux"
touch "$BIRD_SOURCE_DIR/linux/modules.builtin"
if sh "$overlay" --source-overlay "$BIRD_SOURCE_DIR" 2>"$BIRD_SOURCE_DIR/error"; then exit 1; fi
grep -q 'missing built-in joypad' "$BIRD_SOURCE_DIR/error"
echo kernel/drivers/input/joystick/rocknix-singleadc-joypad.ko >"$BIRD_SOURCE_DIR/linux/modules.builtin"
if BIRD_KERNEL_AUTHORITY=source-trim1 sh "$overlay" --source-overlay "$BIRD_SOURCE_DIR" 2>"$BIRD_SOURCE_DIR/error"; then exit 1; fi
grep -q 'cannot select a release kernel' "$BIRD_SOURCE_DIR/error"
test ! -e "$BIRD_SOURCE_DIR/overlay"
python3 -B "$dir/check-boot.py" --help >/dev/null
awk '
    NF != 3 || length($1) != 64 || $1 !~ /^[a-f0-9]+$/ || seen[$2]++ { exit 1 }
    $2 !~ /^[A-Za-z0-9._-]+$/ || $3 !~ /^https:\/\// { exit 1 }
    END { if (!seen["linux.tar.xz"] || !seen["uboot.tgz"] || !seen["atf.tgz"] ||
             seen["joypad.tgz"] || !seen["regdb.tar.xz"] || !seen["LICENCE.rtlwifi_firmware.txt"]) exit 1 }
' "$dir/boot.sources"
# Compile the same callbacks as the built-in driver without kernel headers.
sed '/^#include <linux/d; /^static int setup_buttons/,$d' "$dir/h700-gamepad.c" >"$BIRD_SOURCE_DIR/pad-under-test.c"
cc -std=gnu11 -O2 -Wall -Werror -Ilauncher -I"$BIRD_SOURCE_DIR" "$dir/check-gamepad.c" -lm -o "$BIRD_SOURCE_DIR/check-gamepad"
"$BIRD_SOURCE_DIR/check-gamepad"
grep -Fq 'input_ff_create_memless(input, NULL, play_effect)' "$dir/h700-gamepad.c"
grep -Fq 'input_set_poll_interval(pad->input, 10);' "$dir/h700-gamepad.c"
grep -Fq 'input_setup_polling(pad->input, poll_sticks);' "$dir/h700-gamepad.c"
grep -Fq 'cp /recipe/h700-gamepad.c "$driver"' "$dir/kernel.sh"
! grep -Eq 'input-polldev.h|joypad_input_g|miyoo' "$dir/h700-gamepad.c" || exit 1
python3 -B - <<'PY'
import runpy
from pathlib import Path
api = runpy.run_path("tools/system/h700-pad.py")
board = api["identity"](Path("launcher/bird-device-contract.h").read_text())
assert (board["NAME"], board["BUS"], board["VENDOR"], board["PRODUCT"],
        board["VERSION"], board["EV_BITMAP"], board["ABS_BITMAP"]) == (
            "H700 Gamepad", 25, 18507, 5343, 256, 0x20000b, 0x1b)
profile = b'input_device = "H700 Gamepad"\ninput_driver = "udev"\ninput_vendor_id = "18507"\ninput_product_id = "5343"\n'
api["check_profile"](profile, board)
try:
    api["check_profile"](profile.replace(b'18507', b'18508'), board)
except ValueError:
    pass
else:
    raise AssertionError("mismatched birdArch profile accepted")
# Pinned H700 wiring and live evdev observations. The full kernel build
# checks the actual dtc result, including every button, against this ABI.
codes = (304, 305, 307, 308, 310, 311, 312, 313, 314, 315, 316, 317, 318, 544, 545, 546, 547)
props = {"joypad-product": 5343, "joypad-vendor": 18507, "joypad-revision": 256,
         "poll-interval": 10, "amux-count": 4, "button-adc-scale": 2, "button-adc-fuzz": 32,
         "button-adc-flat": 32, "button-adc-deadzone": 128, "rumble-boost-strong": 0,
         "rumble-boost-weak": 0, "amux-channel-mapping": "0 2 1 3"}
axes = ("x", "y", "rx", "ry")
props.update({f"abs_{axis}-{sign}-tuning": 70 for axis in axes for sign in "pn"})
dts = '\tjoypad: rocknix-singleadc-joypad {\n\t\tjoypad-name = "H700 Gamepad";\n'
dts += ''.join(f"\t\t{k} = <{v}>;\n" for k, v in props.items())
dts += ''.join(f"\t\tinvert-abs{axis};\n" for axis in axes)
dts += ''.join(f"\t\t\tlinux,code = <{key}>;\n" for key in codes) + '\t};\n'
api["check_board"](dts, board)
for a, b in (("5343", "0"), ("0 2 1 3", "0 1 2 3"), ("316", "317"), ("547", "548"),
             ("invert-absrx;", ""), ("<70>", "<80>"), ("<32>", "<31>"), ("<10>", "<1>")):
    try:
        api["check_board"](dts.replace(a, b), board)
    except ValueError:
        pass
    else:
        raise AssertionError(f"board drift accepted {a} -> {b}")
PY
for flag in video-wayland pulseaudio; do
    grep -q "^+.*--enable-$flag" "$dir/buildroot.patch"
done
python3 -B "$dir/check-system.py" --help >/dev/null
if python3 -B "$dir/check-system.py" "$BIRD_SOURCE_DIR" --handoff --overrides 2>"$BIRD_SOURCE_DIR/error"; then exit 1; fi
grep -q 'complete source fixture only' "$BIRD_SOURCE_DIR/error"
python3 -B - <<'PY'
import runpy
import subprocess
from pathlib import Path
root = Path("tools/system")
langs = runpy.run_path(str(root / "languages.py"))
assert langs["selection"]("all") is None
assert langs["selection"]("en") == ({"C"}, {"en_US"})
assert langs["selection"]("es,he") == ({"C", "es", "he"}, {"en_US", "es_ES", "es_LA", "he_IL", "he_IL_invert"})
assert langs["selection"]("lt,el,gl,nb,bg") == (
    {"C","lt_LT","el","gl","nb_NO","bg_BG"}, {"en_US","lt-LT","gr_EL","gl_ES","no_NO","bg_BG"})
assert langs["selection"]("eo,az,da,ro-MD") == ({"C","eo","da","ro_MD"}, {"en_US","az_AZ","da_DK","ro_RO"})
assert len(langs["CATALOGS"]) == 52
for bad in ("", "en,", "es,es", "all,fr", "../es", "*", "ja/es"):
    try:
        langs["selection"](bad)
    except ValueError:
        continue
    raise AssertionError(bad)
import tempfile
with tempfile.TemporaryDirectory() as folder:
    rootfs = Path(folder)
    usr = rootfs / "usr"
    ko = usr / "lib/koreader"
    ini = usr / "config/ppsspp/assets/lang"
    ini.mkdir(parents=True)
    (ko / "frontend/ui").mkdir(parents=True)
    main = ko / "reader.lua"
    main.write_text("    _.changeLang(lang_locale)")
    menu = ko / "frontend/ui/language.lua"
    menu.write_text("".join(f'    self:genLanguageSubItem("{k}"),\n' for k in ["C","es","fr"]))
    for k in ("es", "fr"):
        path = ko / "l10n" / k
        path.mkdir(parents=True)
        (path / "koreader.po").write_text(k)
    for code in ("es_ES", "es_LA", "fr_FR", "en_US"):
        (ini / (code + ".ini")).write_text(code)
    (ini / "README.md").write_text("retain")
    (rootfs / "preference").write_text("fr")
    original = main.read_text()
    langs["compose"](usr, "all")
    assert "lang_locale = 'C'" in main.read_text()
    main.write_text(original)
    assert len(list(ini.glob("*.ini"))) == 4
    try:
        langs["compose"](usr, "ja")
    except ValueError:
        pass
    else:
        raise AssertionError("accepted missing pinned catalog")
    assert main.read_text() == original
    langs["compose"](usr, "es")
    assert {f.stem for f in ini.glob("*.ini")} == {"es_ES", "es_LA", "en_US"}
    assert (ini / "README.md").read_text() == "retain"
    assert (rootfs / "preference").read_text() == "fr"
    assert not (ko / "l10n/fr").exists() and '"fr"' not in menu.read_text()
    assert '"C"' in menu.read_text() and '"es"' in menu.read_text() and "false" in main.read_text()
    # Build the complete pair of menus and exercise the update guard.
    reader, psp = langs["selection"](",".join(langs["CATALOGS"]))
    visible = (reader - {"be", "da", "id", "ms"}) | {"vi_VN"}
    menu.write_text("".join(f'    self:genLanguageSubItem("{k}"),\n' for k in sorted(visible)))
    for k in reader - {"C"}:
        path = ko / "l10n" / k
        path.mkdir(exist_ok=True)
        (path / "koreader.po").touch()
    for k in psp:
        (ini / (k + ".ini")).touch()
    langs["check_repertoire"](usr)
    (ini / "unmapped.ini").touch()
    try:
        langs["check_repertoire"](usr)
    except ValueError:
        pass
    else:
        raise AssertionError("silently pruned an unmapped provider language")
    (ini / "unmapped.ini").unlink()
    langs["filter_catalogs"](usr, ko, *langs["selection"]("be,az,eo"))
    assert (ko / "l10n/be/koreader.po").is_file() and '"be"' not in menu.read_text()
    assert '"eo"' in menu.read_text() and '"C"' in menu.read_text()
    assert {f.stem for f in ini.glob("*.ini")} == {"en_US","az_AZ","be_BY"}
guest = runpy.run_path(str(root / "check-system.py"))
for name in ("PREPARE", "ENTER", "CHECK", "SETTINGS"):
    subprocess.run(["bash", "-n"], input=guest[name], check=True)
packs = runpy.run_path(str(root / "packs.py"))
providers = packs["split"].providers()
assert len(providers) == 71 and providers["usr/bin/mpv"] == "mpv"
assert packs["components"].resolve(["movies", "music"])[1] == ["mpv"]
for options in (["hdmi"], ["sys-unknown"]):
    try:
        packs["components"].resolve(options)
    except ValueError:
        continue
    raise AssertionError(options)
import sys
sys.path.insert(0, str(root))
updates = runpy.run_path(str(root / "updates.py"))
assert updates["KERNEL"] not in {row[0] for row in updates["offline"].PAIRINGS}
builder = updates["INTEGRATION"] / "build-stock-root-compat.sh"
assert "STORAGE_SHA=" + updates["SEED"] in builder.read_text().splitlines()
fixture = runpy.run_path(str(root / "card.py"))
import tempfile
from unittest.mock import patch
with tempfile.TemporaryDirectory() as work:
    card = Path(work)
    (card / "bird").mkdir()
    player = card / "bird/bird-mpv-player.sh"
    player.write_bytes((fixture["STOCK"] / player.name).read_bytes())
    fixture["native_player"](player)
    installed = player.read_text()
    assert installed.count("--bird-positions") == 1
    assert "--input-conf=/flash/bird/mpv-input.conf" in installed
    assert "mpv-pos.so" not in installed and "--watch-later-dir=" not in installed
    subprocess.run(["bash", "-n", player], check=True)
    try:
        fixture["native_player"](player)
    except ValueError:
        pass
    else:
        raise AssertionError("stale player wrapper accepted")
    runner = card / "bird/run-content.sh"
    runner.write_bytes((fixture["STOCK"] / runner.name).read_bytes())
    updates["bind_native"](runner)
    script = runner.read_text()
    assert script.count("&& bird_prepare_provider && start_display_and_services") == 1
    assert 'prepare_koreader_port_script || return 1' not in script
    policy = script[script.index("bird_reader_available() {"):script.index("run_selected() {")]
    # Make the reader's alias check deterministic on case-sensitive hosts.
    policy = policy.replace("/storage/roms/Ports", "./ports").replace("/storage/roms/ports", "./ports")
    subprocess.run(["bash", "-eu"], cwd=card, check=True, input=(policy + """
    SESSION_MODE=portmaster BIRD_EMULATOR=
    if bird_prepare_provider; then exit 1; fi
    SESSION_MODE=content KIND=1
    for BIRD_EMULATOR in retroarch ppsspp OpenBOR; do bird_prepare_provider; done
    for BIRD_EMULATOR in drastic portmaster ''; do
        if bird_prepare_provider; then exit 1; fi
    done
    KIND=3
    if bird_prepare_provider; then exit 1; fi
    KIND=6
    bird_prepare_provider
    KIND=7 KOREADER_NATIVE=. KOREADER_PORT_SOURCE=./ports/KOReader.sh
    mkdir ports
    if bird_prepare_provider; then exit 1; fi
    touch luajit
    chmod +x luajit
    bird_prepare_provider
    ln -s absent ports/KOReader.sh
    if bird_prepare_provider; then exit 1; fi
    unlink ports/KOReader.sh
    mkdir ports/koreader
    if bird_prepare_provider; then exit 1; fi
    """).encode())
    volume = card / "bird/bird-volume.sh"
    dtb = card / "original"
    dtb.write_bytes(b"board")
    for mode in ("off", "on", "invalid"):
        volume.write_bytes((fixture["STOCK"] / volume.name).read_bytes())
        with patch("subprocess.run") as transform:
            transform.side_effect = lambda cmd, check: cmd[-1].write_bytes(b"panel")
            if mode == "invalid":
                try:
                    fixture["display"](card, dtb, mode)
                except ValueError:
                    assert not transform.called
                    continue
                raise AssertionError(mode)
            fixture["display"](card, dtb, mode)
            assert (card / "dtb.img").read_bytes() == (b"board" if mode == "on" else b"panel")
            assert ("/usr/bin/hdmi_sense || exit 1" in volume.read_text()) == (mode == "on")
for name in fixture["dev"]["RUNTIME_FILES"]:
    assert (fixture["STOCK"] / name).is_file(), name
PY
# Exercise the inserted fast path as the early shell does, including a
# pre-existing runtime and the original builder's two override mechanisms.
for mode in empty module firmware other existing missing; do
    (
        root="$BIRD_SOURCE_DIR/$mode"
        SYSTEM_OVERLAYS_DIR=$root/system
        RUNTIME_DIR=$root/runtime
        OVERLAY_CONFIG_DIR=$root/overlay
        USER_FIRMWARE_DIR=$root/firmware
        KVER=7.0.11
        mkdir -p "$SYSTEM_OVERLAYS_DIR/base/lib/modules/$KVER" \
            "$SYSTEM_OVERLAYS_DIR/base/lib/firmware" "$OVERLAY_CONFIG_DIR" "$USER_FIRMWARE_DIR"
        case $mode in
            module) echo /test >"$OVERLAY_CONFIG_DIR/test.conf" ;;
            firmware) echo override >"$USER_FIRMWARE_DIR/test.bin" ;;
            other) echo ignored >"$OVERLAY_CONFIG_DIR/README" ;;
            existing) mkdir "$RUNTIME_DIR" ;;
            missing) KVER=unknown ;;
        esac
        . "$dir/overlay-base.sh"
        touch "$root/fallback"
    )
    case $mode in
        empty|other)
            test -d "$BIRD_SOURCE_DIR/$mode/runtime/modules/7.0.11"
            test ! -e "$BIRD_SOURCE_DIR/$mode/fallback" ;;
        *)
            test -e "$BIRD_SOURCE_DIR/$mode/fallback"
            test ! -L "$BIRD_SOURCE_DIR/$mode/runtime" ;;
    esac
done
# No touching real /storage or running the image hook from the host.
for profile in console console-full; do
    if bash "$dir/console.sh" "$BIRD_SOURCE_DIR" "$profile"; then exit 1; else test "$?" = 2; fi
done
(
    mkdir -p "$BIRD_SOURCE_DIR/sdk/usr/lib" "$BIRD_SOURCE_DIR/sdk/usr/bin"
    sed -n '/^select_provider_libs() {/,/^}/p' "$dir/console.sh" >"$BIRD_SOURCE_DIR/sdk/select"
    cd "$BIRD_SOURCE_DIR/sdk"
    . ./select
    touch usr/lib/{libvpx.so.12,libSDL2_mixer-2.0.so.0.600.3,libSDL2_ttf.so,libvorbisenc.so,libogg.so.0,liboggextra.so}
    ln -s libSDL2_mixer-2.0.so.0.600.3 usr/lib/libSDL2_mixer.so
    for p in console-full console-multilib; do
        select_provider_libs "$p"
        test -f usr/lib/libSDL2_mixer.so && test -f usr/lib/libvorbisenc.so
    done
    select_provider_libs console-native
    test ! -L usr/lib/libSDL2_mixer.so
    test ! -e usr/lib/libSDL2_mixer-2.0.so.0.600.3
    test ! -e usr/lib/libvorbisenc.so
    test -f usr/lib/libvpx.so.12
    test -f usr/lib/libogg.so.0
    test -f usr/lib/libSDL2_ttf.so
    printf 'ELF\000libvpx.so.12\000more' >usr/bin/consumer
    if select_provider_libs console-packs >/dev/null 2>&1; then exit 1; fi
    rm usr/bin/consumer
    for p in console console-packs; do
        select_provider_libs "$p"
        test ! -e usr/lib/libvpx.so.12
        test ! -e usr/lib/libogg.so.0
        test ! -e usr/lib/libSDL2_ttf.so
        test -f usr/lib/liboggextra.so
    done
)
test ! -e "$BIRD_SOURCE_DIR/storage"
# A failed seed must not mark the profile configured or replace existing files.
sed -e "s|/storage|$BIRD_SOURCE_DIR/storage|g" -e "s|/usr/config|$BIRD_SOURCE_DIR/defaults|g" \
    -e 's/^sync$/:/' "$dir/userconfig.sh" >"$BIRD_SOURCE_DIR/seed"
mkdir -p "$BIRD_SOURCE_DIR/storage/.config"
echo retained >"$BIRD_SOURCE_DIR/storage/.config/settings"
if bash "$BIRD_SOURCE_DIR/seed" 2>/dev/null; then exit 1; fi
test ! -e "$BIRD_SOURCE_DIR/storage/.configured"
if command -v rsync >/dev/null; then
    mkdir -p "$BIRD_SOURCE_DIR/defaults/PortMaster/release"
    lang=ppsspp/assets/lang
    mkdir -p "$BIRD_SOURCE_DIR/defaults/$lang"
    echo Einstellungen >"$BIRD_SOURCE_DIR/defaults/$lang/de_DE.ini"
    echo data >"$BIRD_SOURCE_DIR/defaults/PortMaster/release/PortMaster.zip"
    echo stock >"$BIRD_SOURCE_DIR/defaults/settings"
    echo new >"$BIRD_SOURCE_DIR/defaults/missing"
    bash "$BIRD_SOURCE_DIR/seed"
    test -e "$BIRD_SOURCE_DIR/storage/.configured"
    test ! -e "$BIRD_SOURCE_DIR/storage/.config/PortMaster/release"
    grep -qx retained "$BIRD_SOURCE_DIR/storage/.config/settings"
    grep -qx new "$BIRD_SOURCE_DIR/storage/.config/missing"
    # Compose the available resources independently of the preferences.
    cfg=$BIRD_SOURCE_DIR/storage/.config
    test -L "$cfg/$lang"
    grep -qx Einstellungen "$cfg/$lang/de_DE.ini"
    echo de_DE >"$cfg/ppsspp/language"
    echo saved >"$cfg/PortMaster/user-setting"
    mv "$BIRD_SOURCE_DIR/defaults" "$BIRD_SOURCE_DIR/all"
    mkdir -p "$BIRD_SOURCE_DIR/defaults/$lang"
    echo Settings >"$BIRD_SOURCE_DIR/defaults/$lang/en_US.ini"
    bash "$BIRD_SOURCE_DIR/seed"
    test ! -e "$cfg/$lang/de_DE.ini"
    grep -qx Settings "$cfg/$lang/en_US.ini"
    mv "$BIRD_SOURCE_DIR/defaults" "$BIRD_SOURCE_DIR/limited"
    mv "$BIRD_SOURCE_DIR/all" "$BIRD_SOURCE_DIR/defaults"
    echo later >"$BIRD_SOURCE_DIR/defaults/later"
    bash "$BIRD_SOURCE_DIR/seed"
    grep -qx Einstellungen "$cfg/$lang/de_DE.ini"
    grep -qx de_DE "$cfg/ppsspp/language"
    grep -qx saved "$cfg/PortMaster/user-setting"
    test ! -e "$BIRD_SOURCE_DIR/storage/.config/later"
    mv "$BIRD_SOURCE_DIR/storage" "$BIRD_SOURCE_DIR/linked"
    mkdir -p "$cfg/$lang"
    echo custom >"$cfg/$lang/de_DE.ini"
    bash "$BIRD_SOURCE_DIR/seed"
    test ! -L "$cfg/$lang"
    grep -qx custom "$cfg/$lang/de_DE.ini"
fi
for option in arm ARM_EABIHF cortex_a53 PACKAGE_LIBPCAP PACKAGE_PIPEWIRE PACKAGE_SDL2_KMSDRM PACKAGE_LIBXKBCOMMON DOWNLOAD_FORCE_CHECK_HASHES; do
    grep -qx "BR2_$option=y" "$dir/armhf_defconfig"
done
awk '
    NF != 3 || length($1) != 64 || $1 !~ /^[a-f0-9]+$/ || seen[$2]++ { exit 1 }
    $2 !~ /^[A-Za-z0-9][A-Za-z0-9._-]+$/ || $3 !~ /^https:\/\// { exit 1 }
    END { if (!seen["ppsspp.tgz"] || !seen["psp-OpenXR-SDK.tgz"] || !seen["drastic.tar.gz"] ||
              !seen["koreader.zip"] || !seen["PortMaster.zip"] || !seen["compat.tar.gz"]) exit 1 }
' "$dir/providers.sources"
archive=$(awk '$1=="archive"{print $3}' kernel/rocknix/stock-root/portmaster-provider.manifest.tsv)
grep -q "^$archive PortMaster.zip " "$dir/providers.sources"
# Only prepare-ports owns installation. Even a broken local directory must
# survive cancellation, missing preparation, and mismatched checkpoints.
fixture=$BIRD_SOURCE_DIR/port
mkdir "$fixture"
sed -e '/^\. \/etc\//d' -e "s|/storage/roms/ports/PortMaster|$fixture|g" \
    -e "s|/run/bird/ports-ready|$fixture/ready|g" -e 's/^set_kill .*$/true/' \
    "$dir/start_portmaster.sh" >"$fixture/start"
printf '#!/bin/sh\necho launched >>seen\nexit 19\n' >"$fixture/PortMaster.sh"
chmod +x "$fixture/PortMaster.sh"
echo personal >"$fixture/data"
echo valid >"$fixture/.bird-release-complete"
for state in missing mismatch incomplete; do
    case $state in
        missing) touch "$fixture/pugwash" ;;
        mismatch) echo old >"$fixture/ready" ;;
        incomplete) mv "$fixture/pugwash" "$fixture/disabled"; echo valid >"$fixture/ready" ;;
    esac
    if bash "$fixture/start"; then exit 1; else test "$?" = 1; fi
    test ! -e "$fixture/seen"
    grep -qx personal "$fixture/data"
done
mv "$fixture/disabled" "$fixture/pugwash"
if bash "$fixture/start"; then exit 1; else test "$?" = 19; fi
test "$(cat "$fixture/seen")" = launched

awk '
    NF != 3 || length($1) != 64 || $1 !~ /^[a-f0-9]+$/ || seen[$2]++ { exit 1 }
    $2 !~ /^[A-Za-z0-9][A-Za-z0-9._-]+$/ || $3 !~ /^https:\/\// { exit 1 }
    END { if (NR != 45 || !seen["reader-luajit.tar"] || !seen["reader-mupdf.tar"] ||
             !seen["crengine.tgz"] || !seen["reader-spore.rock"]) exit 1 }
' "$dir/reader.sources"
awk '
    NF != 3 || length($1) != 64 || $1 !~ /^[a-f0-9]+$/ || seen[$2]++ { exit 1 }
    $3 !~ /^https:\/\/codeload.github.com\// || substr($3,length($3)-39) !~ /^[a-f0-9]+$/ { exit 1 }
    END { if (NR != 3 || !seen["box86.tgz"] || !seen["gpsp.tgz"] || !seen["desmume.tgz"]) exit 1 }
' "$dir/armhf.sources"
# Check both sides of the private manifest without a compiled system.
python3 -B - "$dir" "$BIRD_SOURCE_DIR" <<'PY'
from pathlib import Path
import hashlib
import runpy
import shutil
import subprocess
import sys

sys.path.insert(0, sys.argv[1])
import card
import updates

stock = runpy.run_path(str(card.INTEGRATION / "dev-release-tool.py"))
source = card.dev
names = list(card.INPUT_PATHS)
assert "linux/config" in names and "linux/rocknix-singleadc-joypad.c" in names
assert not any("PortMaster" in key for key in names)
assert source["EXPECTED_INPUTS"] == set(names)
assert "PortMaster.zip" in stock["EXPECTED_INPUTS"] == updates.offline.REQUIRED_INPUTS
assert updates.offline.INPUT_SETS[0] == stock["EXPECTED_INPUTS"]
root = Path(sys.argv[2]) / "source-test"
(root / "bird").mkdir(parents=True)
hook = root / "post-flash.sh"
shutil.copyfile(card.STOCK / hook.name, hook)
card.bind_inputs(hook)
text = hook.read_text()
check = text[text.index("split_runtime_batch() {"):text.index("# The immutable release loader")]
script = r'''
set -eu
bird_release_step() { :; }
sha256_file() { shasum -a256 "$@" | awk '{print $1}'; }
bytes_file() { for path in "$@"; do wc -c <"$path" | tr -d ' '; done; }
BIRD_RELEASES_ROOT=$1 BIRD_RELEASE=source-test
BIRD_LOADER_MANIFEST=$1/source-test/deploy-manifest.tsv
BIRD_LOADER_HOOK=$1/source-test/post-flash.sh
BIRD_LOADER_HOOK_ACTUAL_BYTES=$(bytes_file "$BIRD_LOADER_HOOK")
BIRD_LOADER_HOOK_ACTUAL_SHA=$(sha256_file "$BIRD_LOADER_HOOK")
''' + check + '\nverify_release_runtime\n'
manifest = root / "deploy-manifest.tsv"
contract = "bird/bird-device-contract.tsv"
for name in ["mount-storage.sh", contract]:
    (root / name).write_text("test\n")
def digest(name):
    return hashlib.sha256((root / name).read_bytes()).hexdigest()
def check_keys(keys, wanted, reference=False):
    rows = ["schema\tbird-deploy-v1", "release\tsource-test", "target-mode-policy\tfat-capability",
            f"source-commit\t{'b'*40}\tclean", f"artifact\tdevice-contract\t{contract}\t{digest(contract)}",
            f"artifact\tcatalog\tlauncher/catalog.generated.h\t{'c'*64}"]
    rows += [f"input\t{key}\t644\t1\t{'a'*64}\tstage" for key in keys]
    rows += [f"file\t{f}\t644\t{(root/f).stat().st_size}\t{digest(f)}"
             for f in [hook.name, "mount-storage.sh", contract]]
    manifest.write_text("\n".join(rows) + "\n")
    for module, ok in [(source, wanted), (stock, reference)]:
        try:
            module["parse_manifest"](manifest, "source-test")
        except module["DevError"]:
            assert not ok, keys
        else:
            assert ok, keys
    result = subprocess.run(["bash", "-c", script, "_", root.parent])
    assert (result.returncode == 0) == wanted, keys
check_keys(names, True)
for i in range(len(names)):
    check_keys(names[:i] + names[i+1:], False)
check_keys(names + ["source-kernel-trim1-lz4.tsv"], False)
check_keys(names + ["PortMaster.zip"], False)
check_keys(names + names[:1], False)
check_keys(sorted(stock["EXPECTED_INPUTS"]), False, True)
PY
