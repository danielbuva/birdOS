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
    END { if (!seen["buildroot.tar.xz"] || !seen["patches.tgz"] || !seen["luajit.tgz"] || !seen["vulkan-headers.tgz"] || !seen["overlays.tgz"] || !seen["joypads.tgz"]) exit 1 }
' "$dir/sources"
awk '
    NF != 2 || length($1) != 64 || $1 !~ /^[a-f0-9]+$/ { exit 1 }
    $2 !~ /^[a-zA-Z0-9_-]+\/[a-zA-Z0-9_.-]+$/ || seen[$2]++ { exit 1 }
    END { if (NR != 15) exit 1 }
' "$dir/ports.sha256"
for option in PACKAGE_SEATD_DAEMON SYSTEM_BIN_SH_BASH PACKAGE_ALSA_UTILS_APLAY PACKAGE_JQ PACKAGE_XMLSTARLET PACKAGE_SDL2_X11 aarch64 cortex_a53 TOOLCHAIN_BUILDROOT_GLIBC TOOLCHAIN_BUILDROOT_CXX \
    DOWNLOAD_FORCE_CHECK_HASHES REPRODUCIBLE INIT_SYSTEMD PACKAGE_XKEYBOARD_CONFIG \
    PACKAGE_MESA3D_GALLIUM_DRIVER_PANFROST PACKAGE_MESA3D_GALLIUM_DRIVER_KMSRO \
    PACKAGE_WLROOTS PACKAGE_WIREPLUMBER PACKAGE_PIPEWIRE PACKAGE_SBC \
    PACKAGE_SDL2_KMSDRM PACKAGE_IWD PACKAGE_NETWORK_MANAGER PACKAGE_COREUTILS; do
    grep -qx "BR2_$option=y" "$dir/rg34xx_sp_defconfig"
done
grep -qx '# BR2_TARGET_ENABLE_ROOT_LOGIN is not set' "$dir/rg34xx_sp_defconfig"
for applet in STAT UDHCPD; do grep -qx "CONFIG_$applet=y" "$dir/busybox.fragment"; done
export BIRD_SOURCE_DIR
BIRD_SOURCE_DIR=$(mktemp -d)
trap 'rm -rf "$BIRD_SOURCE_DIR"' EXIT
# Check the two fixed codec routes without needing a sound card.
(
    root=$BIRD_SOURCE_DIR/audio
    mkdir -p "$root"/{conf,units,mixer/paths,mixer/profile-sets}
    sh "$dir/audio.sh" "$root/units" "$root/conf" "$root/mixer/profile-sets"
    # One audio process (docs/AUDIO_SESSION.md): WirePlumber's config keeps
    # only the Bluetooth instance, and nothing is left for a main instance.
    grep -Fxq '  bluetooth = {' "$root/conf/90-bird.conf"
    grep -Fxq '    hardware.bluetooth = required' "$root/conf/90-bird.conf"
    # support.settings waits for ever unless something publishes them.
    grep -Fxq '    metadata.sm-settings = required' "$root/conf/90-bird.conf"
    if grep -Eq 'main = |monitor\.alsa' "$root/conf/90-bird.conf"; then exit 1; fi
    grep -Fxq 'paths-output = bird-speaker bird-headphones' "$root/mixer/profile-sets/bird-codec.conf"
    for route in speaker headphones; do
        amp=off
        if [[ $route = speaker ]]; then amp=on; fi
        awk -v amp="$amp" '
            /^\[/ { section=$0 }
            section=="[Element DAC]" && $0=="switch = on" { dac++ }
            section=="[Element Line Out]" && $0=="switch = mute" { mute++ }
            section=="[Element Line Out]" && $0=="volume = merge" { volume++ }
            section=="[Element Speaker]" && $0=="switch = " amp { speaker++ }
            section=="[Jack Headphone]" && $0=="state.plugged = " (amp=="on" ? "no" : "yes") { jack++ }
            END { exit !(dac==1 && mute==1 && volume==1 && speaker==1 && jack==1) }
        ' "$root/mixer/paths/bird-$route.conf"
    done
)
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
# Exercise the patched getters, gates, recovery and the actual policy
# together. No real PMIC, sysfs, netlink or platform kernel needed.
(
    cd "$BIRD_SOURCE_DIR"
    patch="$OLDPWD/$dir/axp717.patch"
    worker="$OLDPWD/launcher/bird-powerstate.c"
    grep -Fqx $'+\tregmap_reg_range(AXP717_INPUT_CUR_LIMIT_CTRL, AXP717_INPUT_CUR_LIMIT_CTRL),' "$patch"
    grep -Fqx $'+\tregmap_reg_range(AXP717_MODULE_EN_CONTROL_2, AXP717_MODULE_EN_CONTROL_2),' "$patch"
    grep -Fqx $'+\tregmap_reg_range(AXP717_ADC_CH_EN_CONTROL, AXP717_ADC_CH_EN_CONTROL),' "$patch"
    sed -n '/^+#define AXP717_CHARGE_FAULTS/s/^+//p' "$patch" >mask.inc
    sed -n '/^+++ b.*usb_power.c$/,/^--- / { /^+[^+]/s/^+//p; }' "$patch" >usb.inc
    sed -n '/^+ATTRIBUTE_GROUPS/,/^+static int/ {
        /^+.*case POWER_SUPPLY_PROP_STATUS:/d
        /^+[[:space:]]/s/^+//p
    }' "$patch" >battery.inc
    sed -n '/^+static int axp717_set_voltage_min_design/,/^+}/s/^+//p' "$patch" >cutoff.inc
    sed -n '/^+static int axp717_set_voltage_min_design/,$ {
        /^+.*case POWER_SUPPLY_PROP_CHARGE_BEHAVIOUR:/,/^@@/s/^+//p
    }' "$patch" >gate.inc
    sed -n '/^+.*mutex_lock(&power->input_lock)/,/^+.*return ret;/ {
        /^+.*target = (intval/,/^+.*return ret;/s/^+//p
    }' "$OLDPWD/$dir/h700-power.patch" >input.inc
    sed -n '/^static int string_equal_bounded/,/^}/p
            /^static int healthy_supplies/,/^}/p
            /^static int write_number/,/^}/p
            /^static int update_charger/,/^}/p
            /^enum { SUPPLY/,/^static int receive_events/ { /^static int receive_events/!p; }' "$worker" >worker.inc
    cc -std=c11 -Wall -Wextra -Wno-unused-parameter -Werror -I. -I"$OLDPWD/$dir" -I"$OLDPWD/launcher" \
        "$OLDPWD/kernel/rocknix/tests/axp717-host.c" -o pmic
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
# The codec must never hold a stream for its amplifier, and must search
# for a clock only when the rate moved.
(
    cd "$BIRD_SOURCE_DIR"
    patch="$OLDPWD/$dir/h700-codec.patch"
    grep -q '^-.*msleep(700);$' "$patch"
    ! grep -Eq '^\+.*[mu](sleep|delay)\(' "$patch" || false
    sed -n '/^+	if (scodec->clk_request != clk_freq/,/^+	}$/s/^+//p' "$patch" >codec-rate.inc
    test -s codec-rate.inc
    cc -std=c11 -Wall -Wextra -Werror -I. "$OLDPWD/$dir/check-codec.c" -o check-codec
    ./check-codec
)
# Setting the brightness must not sleep inside a spinlock: the PWM core's mutex is enough.
grep -Fq 'recipe_patch "$recipe/h700-pwm-lock.patch" -p1 --fuzz=0' "$dir/kernel.sh"
test "$(grep -c '^-.*spin' "$dir/h700-pwm-lock.patch")" = 6
! grep '^+.*spin' "$dir/h700-pwm-lock.patch" || false
# A PLL that nobody uses is off, and never locks: the wait has to be skipped.
grep -Fq 'recipe_patch "$recipe/restart-sure.patch" -p1 --fuzz=0' "$dir/kernel.sh"
grep -Fq '+	watchdog_set_restart_priority(&sunxi_wdt->wdt_dev, 200);' "$dir/restart-sure.patch"
grep -Fq 'recipe_patch "$recipe/h700-pll-idle.patch" -p1 --fuzz=0' "$dir/kernel.sh"
grep -Fq '+	if (!clk_hw_is_enabled(&pll->common->hw))' "$dir/h700-pll-idle.patch"
# A pin is refused until the pin driver is ready, or it is given back without having been taken.
grep -Fq 'recipe_patch "$recipe/sunxi-pin-ready.patch" -p1 --fuzz=0' "$dir/kernel.sh"
grep -Fq '+	pctl->chip->request = sunxi_pinctrl_gpio_request;' "$dir/sunxi-pin-ready.patch"
# A buffer whose last user is gone is not taken up again by the graphics chip's fault handler.
grep -Fq 'recipe_patch "$recipe/panfrost-gone-buffer.patch" -p1 --fuzz=0' "$dir/kernel.sh"
grep -Fq '+			if (!kref_get_unless_zero(&mapping->refcount))' "$dir/panfrost-gone-buffer.patch"
grep -Fq 'recipe_patch "$recipe/hang-guard.patch" -p1 --fuzz=0' "$dir/kernel.sh"
grep -Fq 'recipe_patch "$recipe/cpu-first-volts.patch" -p1 --fuzz=0' "$dir/kernel.sh"
grep -Fq '+	queue_work(system_dfl_wq, &first_volts);' "$dir/cpu-first-volts.patch"
grep -Fq '+	if (!policy->governor || strcmp(policy->governor->name, "performance"))' "$dir/cpu-first-volts.patch"
# The sound engine's position must be right at a block's end, where Linux 7.0.11's is not.
(
    cd "$BIRD_SOURCE_DIR"
    for side in + -; do
        sed -n "/^@@/,\$s/^[ $side]//p" "$OLDPWD/$dir/h700-dma-position.patch" |
            sed -n '/^static size_t sun6i_get_chan_size(/,/^}/p' >dma-position.inc
        cc -std=c11 -Wall -Wextra -Werror -I. "$OLDPWD/$dir/check-dma.c" -o "check-dma$side"
    done
    ./check-dma+
    ! ./check-dma- || false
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
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>
#define CONFIG "./system.cfg"
#define STAY_ON "./stay-on"
#define POWER "/mock"
#define SYSTEMCTL "systemctl"
static const char *status, *tv;
static int online, service;
static bool native;
static bool exists(const char *path) {
    assert(!strcmp(path, "/run/bird-powerstate/charge-ready"));
    return native;
}
static int charge = 50;
static int value(const char *path) {
    if (!strcmp(path, "/mock/battery/capacity"))
        return charge;
    assert(!strcmp(path, "/mock/axp20x-usb/online"));
    return online;
}
static bool get(const char *path, char *out, size_t size) {
    if (!strcmp(path, "/sys/module/bird_tv/parameters/picture"))
        return tv && (size_t)snprintf(out, size, "%s", tv) < size;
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
        -e '/^static bool hdmi(/,/^}/p' -e '/^static bool stay_on(/,/^}/p' "$worker" >>standby.c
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
/* An app holds the lock, shared with others, and only while it lives. */
static void check_stay_on(void) {
    assert(!stay_on());
    int fd = open(STAY_ON, O_RDWR | O_CREAT, 0600);
    assert(fd >= 0 && !stay_on() && !flock(fd, LOCK_SH) && stay_on());
    charge = 10;
    assert(!stay_on());
    charge = -1;
    assert(!stay_on());
    charge = 50;
    close(fd);
    assert(!stay_on());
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
    check_stay_on();
    check_sticks();
    assert(!hdmi()); /* the panel's display tree has no connector */
    tv = "disconnected";
    assert(!hdmi());
    tv = "connected";
    assert(hdmi());
    struct settings s = settings();
    assert(s.enabled && s.timed && s.park && s.dpms && s.deep && s.delay == 900 && s.running == 900);
    FILE *f = fopen(CONFIG, "w");
    assert(f);
    fputs("system.suspendmode=off\nsystem.suspend.enable_timed_shutdown=0\n"
          "system.suspend.park_cores=0\nsystem.suspend.dpms=0\nsystem.shutdown_delay=-1\n"
          "system.suspend.deep=0\nsystem.shutdown_delay_running_game=27\nextra.key=value=more\n", f);
    assert(!fclose(f));
    s = settings();
    assert(s.enabled && !s.timed && !s.park && !s.dpms && !s.deep && s.delay == 900 && s.running == 27);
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
# The real generated tables are tested inside apps.sh. Keep a small stand-in
# so the direct reader and handoff can also run without any source archives.
(
    cd "$BIRD_SOURCE_DIR"
    cat >bird_defaults.h <<'EOF'
static const char *const bird_buttons[] = {"input_save_state_btn", "input_load_state_btn"};
static const char *const bird_paths[][2] = {{"libretro_directory", "/tmp/cores"}};
static const char bird_no_analog[] = "n64", bird_no_runahead[] = "n64", bird_no_rewind[] = "n64";
static const char *const bird_ratios[] = {"4/3", "16/9", "", "", "", "", "", "", "", "", "",
                                           "", "", "", "", "", "", "", "", "", "", "", "core"};
EOF
    cc -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror -I. -I"$OLDPWD/apps/achievements/emulator" "$OLDPWD/$dir/check-session.c" -o session
    ./session
    # The handheld's own buttons are bound without a file. They follow the same rules.
    python3 - "$OLDPWD/$dir/h700-pad.patch" <<'PYTHON'
import pathlib, sys
assert b"+         bird_bind_pad(port);\n+         bird_pad_bound(port);\n" in pathlib.Path(sys.argv[1]).read_bytes()
PYTHON
    sed -n '/^+enum bird_resume_phase$/,/^+}$/s/^+//p' "$OLDPWD/$dir/bird-resume.patch" >resume-api.h
    sed -n '/^+enum bird_pair_result$/,/^+void bird_slot_end/s/^+//p' "$OLDPWD/$dir/bird-pair.patch" >pair-api.h
    cc -std=c11 -Wall -Wextra -Werror -I. "$OLDPWD/$dir/check-resume.c" -o resume
    ./resume
    cc -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror "$OLDPWD/$dir/check-save.c" -o save
    mkdir empty
    (cd empty && ../save)
    if printf '#include <zlib.h>\n#include <features.h>\n#ifndef __GLIBC__\n#error needs glibc\n#endif\n' | cc -E -x c - >/dev/null 2>&1; then
        cc -O2 -fno-builtin -Wall -Wextra -Werror -DBIRD_SAVE_RUN='"run"' -Wl,--wrap=write,--wrap=fsync,--wrap=close,--wrap=rename \
            "$OLDPWD/$dir/drastic-save.c" "$OLDPWD/$dir/check-drastic-save.c" -ldl -lz -o check-drastic
        mkdir drastic
        (cd drastic && ../check-drastic)
        cc -std=gnu11 -D_GNU_SOURCE -Wall -Wextra -Werror -Wno-unused-function \
            -Wno-missing-field-initializers "$OLDPWD/$dir/check-claims.c" -lz -o claims
        mkdir claimed
        (cd claimed && ../claims)
        mkdir -p commit-stubs/dynamic
        touch commit-stubs/{dynamic/dylib.h,lrc_hash.h,configuration.h,core_option_manager.h}
        cc -std=gnu11 -D_GNU_SOURCE -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-parameter \
            -Wno-missing-field-initializers -Icommit-stubs -I. -I"$OLDPWD/$dir" "$OLDPWD/$dir/check-commit.c" \
            -lz -o commit
        mkdir committed
        (cd committed && ../commit)
        sed -n -e '/^#define BIRD_POINT/p' -e '/^template <class Each> static bool BirdNames(/,/^static int BirdOpen(/{/^static int/!p}' \
            -e '/^void BirdLeave(/,/^}$/p' "$OLDPWD/$dir/bird-psp-resume.h" >psp-point.h
        mkdir -p Common/Crypto   # BirdPending asks nothing of the hash
        printf '%s\n' '#include <cstdint>' 'struct sha256_context {};' \
            'void sha256_starts(sha256_context *), sha256_update(sha256_context *, const uint8_t *, size_t),' \
            '    sha256_finish(sha256_context *, uint8_t *);' >Common/Crypto/sha256.h
        c++ -std=gnu++17 -Wall -Wextra -Werror -Wno-unused-function -I. -I"$OLDPWD/$dir" \
            "$OLDPWD/$dir/check-claims-psp.cpp" -o claims-psp
        mkdir claimed-psp
        (cd claimed-psp && ../claims-psp)
        cc -std=gnu11 -Wall -Wextra -Werror -Wno-unused-function -Wno-missing-field-initializers \
            "$OLDPWD/$dir/check-openbor-pair.c" -o openbor-pair
        mkdir saved-openbor
        (cd saved-openbor && ../openbor-pair)
    else
        echo 'skip - DraStic stdio adapter needs glibc and zlib headers'
    fi
    runner=$OLDPWD/kernel/rocknix/stock-root/run-content.sh
    sed -n -e '/^retroarch_save_profile() {$/,/^}$/p' \
        -e '/^missing_disc_file() {/,/^}$/p' \
        -e '/^set_retroarch_key() {$/,/^}$/p' -e '/^prepare_retroarch_osd() {$/,/^}$/p' \
        -e '/^run_selected() {$/,/^}$/p' "$runner" |
        sed -e 's|/storage/bird-data|data|g' -e 's|/storage/roms/bezels|bezels|g' \
            -e 's|/storage/\.config/retroarch|retroarch|g' -e 's|/usr/bin/bird-scope carry|true|' >direct.sh
    source ./direct.sh
    SESSION_MODE=content KIND=1 BIRD_EMULATOR=retroarch BIRD_PLATFORM=gb BIRD_CORE=gambatte
    CONTENT='/storage/roms/GB/A & B.gb' RUN_CONTENT=/flash/bird/run-content.sh
    RETROARCH_CONFIG=base.cfg OSD_TARGET=osd
    get_setting() { :; }
    missing_bios() { false; }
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
    # Every archive is there, empty: one that is missing stops the recipe.
    export BIRD_SOURCE_DIR=$stub/downloads
    for list in =sources providers/=providers.sources x86/=x86.lock providers/compat/=compat.lock; do
        awk -v into="${list%%=*}" '!/^#/ {print into $2}' "$dir/${list#*=}"
    done |
        while read -r file; do
            mkdir -p "$BIRD_SOURCE_DIR/$(dirname "$file")"
            : >"$BIRD_SOURCE_DIR/$file"
        done
    for mode in native-apps providers; do
        PATH="$stub:$PATH" "$dir/build.sh" "$mode" | awk '$2 ~ /^providers\/[^\/]*$/ {print $2}' >"$stub/$mode"
    done
    awk '{print "providers/" $2}' "$dir/providers.sources" | cmp - "$stub/providers"
    grep -Ev '/(PortMaster.zip|PortMaster-GUI.tgz|drastic.tar.gz|box64.tgz|box86.tgz|compat.tar.gz|koreader.zip|openal-soft.tgz|gptokeyb.tgz|gptokeyb2.tgz|7zip-24.09.tar.gz|sdl2imgshow.tgz)$' \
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
        assert name in entries and re.fullmatch("[A-Za-z0-9_/-]+", path)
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
sed '/^#include <linux/d; /^static int setup_sticks/,$d' "$dir/h700-gamepad.c" >"$BIRD_SOURCE_DIR/pad-under-test.c"
for board in launcher devices/rg35xxsp; do
    cc -std=gnu11 -O2 -Wall -Werror -I"$board" -I"$BIRD_SOURCE_DIR" "$dir/check-gamepad.c" -lm -o "$BIRD_SOURCE_DIR/check-gamepad"
    "$BIRD_SOURCE_DIR/check-gamepad"
done
grep -Fq 'input_ff_create_memless(input, NULL, play_effect)' "$dir/h700-gamepad.c"
grep -Fq 'input_set_poll_interval(pad->input, 3);' "$dir/h700-gamepad.c"
grep -Fq 'input_setup_polling(pad->input, poll_sticks);' "$dir/h700-gamepad.c"
grep -Fq 'cp "$recipe/h700-gamepad.c" "$driver"' "$dir/kernel.sh"
# console.sh rechecks the final DTB that kernel.sh pins. A stale copy stops
# every SYSTEM build.
dtb=$(sed -n 's/^    tree_sha=\([0-9a-f]\{64\}\)$/\1/p' "$dir/kernel.sh" | head -1)  # without the video decoder
test "${#dtb}" = 64
grep -Fqx "$dtb  /work/boot/linux/sun50i-h700-anbernic-rg34xx-sp.dtb" "$dir/console.sh"
# The panel-only and SD transforms take that same tree.
for tool in make-hdmi-off-dtb.py make-sd-only-dtb.py; do grep -Fq "\"$dtb\"" "$dir/../../kernel/rocknix/trim/$tool"; done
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
sp = api["identity"](Path("devices/rg35xxsp/bird-device-contract.h").read_text())
assert sp["NO_STICKS"] and not board["NO_STICKS"]
sp_tree = dts.replace("amux-count = <4>", "amux-count = <0>").replace("invert-absrx;", "")
api["check_board"](sp_tree, sp)
for tree, target in ((sp_tree, board), (dts, sp), (sp_tree.replace("<317>", "<316>"), sp)):
    try:
        api["check_board"](tree, target)
    except ValueError:
        pass
    else:
        raise AssertionError("accepted mismatched stick wiring or button map")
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
assert langs["selection"]("es,he") == ({"C", "es", "he"}, {"en_US", "es_ES", "es_LA", "he_IL"})
assert langs["selection"]("lt,el,gl,nb,bg") == (
    {"C","lt_LT","el","gl","nb_NO","bg_BG"}, {"en_US","lt-LT","gr_EL","gl_ES","no_NO","bg_BG"})
assert langs["selection"]("eo,az,da,ro-MD") == ({"C","eo","da","ro_MD"}, {"en_US","az_AZ","da_DK","ro_RO"})
assert len(langs["CATALOGS"]) == 54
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
for name in ("PREPARE", "ENTER", "SPARE", "MOUNTED", "CHECK", "SETTINGS"):
    subprocess.run(["bash", "-n"], input=guest[name], check=True)
import gzip
import tempfile
with tempfile.TemporaryDirectory() as folder:
    img, archive = (Path(folder) / name for name in ("disk", "archive"))
    data = bytes(range(256)) * 4098
    img.write_bytes(data + bytes(512))
    guest["append_spare"](archive, img, len(data))
    expected = guest["record"]("card.img", data) + guest["record"]("TRAILER!!!")
    assert gzip.decompress(archive.read_bytes()) == expected + bytes(-len(expected) % 512)
    link = img.with_suffix(".link")
    link.symlink_to(img)
    for path, used in [(link, 512), (img, 0), (img, 513), (img, len(data) + 512)]:
        try:
            guest["append_spare"](archive, path, used)
        except ValueError:
            continue
        raise AssertionError((path, used))
    assert img.read_bytes() == data + bytes(512)
packs = runpy.run_path(str(root / "packs.py"))
providers = packs["split"].providers()
assert len(providers) == 139 and providers["usr/bin/mpv"] == "mpv"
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
assert len(updates["SEED"]) == 64
assert "storage_seed.py --tree defaults --source STORAGE" in (root / "image.sh").read_text()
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
                    fixture["display"](card / "dtb.img", dtb, mode)
                except ValueError:
                    assert not transform.called
                    continue
                raise AssertionError(mode)
            fixture["display"](card / "dtb.img", dtb, mode)
            assert (card / "dtb.img").read_bytes() == (b"board" if mode == "on" else b"panel")
            assert volume.read_bytes() == (fixture["STOCK"] / volume.name).read_bytes()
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
# The final root omits the reviewed system generators only. A new one
# needs a decision even if it would have done nothing in a headless VM.
(
    sed -n '/^drop_generators() {$/,/^}$/p' "$dir/units.sh" >"$BIRD_SOURCE_DIR/generators"
    cd "$BIRD_SOURCE_DIR"
    . ./generators
    mkdir known
    touch known/systemd-{debug,fstab,getty,gpt-auto,run,ssh,system-update,tpm2}-generator
    cp -R known changed
    touch changed/new-generator
    if drop_generators changed 2>/dev/null; then exit 1; fi
    test -f changed/new-generator
    drop_generators known
    test ! -e known
)
# Programs of a manager that is gone, and data nothing on the device reads.
(
    recipe=$(cd "$dir" && pwd)/prune.sh
    tree=$BIRD_SOURCE_DIR/prune
    lib=usr/lib/systemd
    shared=$lib/libsystemd-shared-256.so
    mkdir -p "$tree" && cd "$tree"
    # Stand in for readelf: a fixture program lists its own dependencies.
    printf '#!/bin/sh\nshift\ncat "$@"\n' >"$BIRD_SOURCE_DIR/readelf"
    chmod 755 "$BIRD_SOURCE_DIR/readelf"
    fill() {
        rm -rf "$tree"/*
        mkdir -p etc "$lib" usr/bin usr/sbin usr/lib/udev/rules.d \
            usr/share/keymaps/i386 usr/share/consoletrans usr/share/unimaps usr/share/consolefonts/partialfonts \
            usr/lib/python3.12/{ensurepip,turtledemo} usr/share/{hwdata,fonts/dejavu,libinput}
        for file in usr/bin/{udevadm,systemd-hwdb,journalctl,loginctl,busctl,systemd-cat,systemd-id128,systemd-notify} \
            "$lib"/systemd-{resolved,timesyncd,rfkill,journald,logind,sysctl,shutdown,executor}; do
            echo " 0x1 (NEEDED)             Shared library: [libsystemd-shared-256.so]" >"$file"
            chmod 755 "$file"
        done
        for file in usr/bin/other "$lib/systemd" "$shared"; do echo 'Library soname: [libsystemd-shared-256.so]' >"$file"; done
        chmod 755 "$lib/systemd"
        ln -s ../../bin/udevadm "$lib/systemd-udevd"
        ln -s ../lib/systemd/systemd usr/bin/systemctl
        ln -s systemd-cat usr/bin/systemd-alias
        ln -s /storage/later usr/bin/unrelated
        touch usr/lib/libnss_systemd.so.2 usr/lib/libnss_resolve.so.2
        printf '%s\n' 'passwd:         files systemd' 'group:          files [SUCCESS=merge] systemd' \
            'shadow:         files systemd' 'hosts:          resolve [!UNAVAIL=return] files myhostname dns' >etc/nsswitch.conf
        for rule in $(sed -n '/^for rule in/,/; do$/p' "$recipe" | tr -d '\\;' | sed 's/for rule in//;s/ do$//') 60-evdev; do
            touch "usr/lib/udev/rules.d/$rule.rules"
        done
        touch usr/lib/udev/{ata_id,scsi_id,cdrom_id,dmi_memory_id,fido_id,iocost,mtd_probe,v4l_id}
        touch usr/share/consolefonts/{default8x16.psfu.gz,partialfonts/none.psfu.gz,other.psfu.gz}
        touch usr/bin/{chvt,kbdinfo,psfxtable,rctest,spa-inspect,pw-cat,bsdtar,socat} usr/sbin/{genl,tc,iw} \
            usr/lib/libnl-{3,genl-3}.so.200
        touch usr/lib/python3.12/{turtle.pyc,ensurepip/bundled.whl} usr/share/hwdata/{pci,pnp,usb}.ids \
            usr/share/fonts/dejavu/DejaVu{Serif,Serif-Bold,Sans,SansMono,Sans-ExtraLight}.ttf
        touch usr/share/libinput/{10-generic-keyboard,10-generic-mouse,50-system-asus}.quirks
        ln -s pw-cat usr/bin/pw-play
    }
    prune() { sh "$recipe" "$BIRD_SOURCE_DIR/readelf"; }
    fill
    prune
    test "$(ls "$lib" | tr '\n' ' ')" = \
        'libsystemd-shared-256.so systemd systemd-resolved systemd-rfkill systemd-sysctl systemd-timesyncd systemd-udevd '
    test "$(ls usr/bin | tr '\n' ' ')" = 'other systemctl systemd-hwdb udevadm unrelated '
    test "$(sed 's/:  */:/' etc/nsswitch.conf | head -3 | tr '\n' ' ')" = 'passwd:files group:files shadow:files '
    grep -qF 'resolve [!UNAVAIL=return] files myhostname dns' etc/nsswitch.conf
    test "$(ls usr/lib)" = "$(printf 'libnss_resolve.so.2\npython3.12\nsystemd\nudev')"
    test -z "$(ls usr/lib/python3.12)"
    test "$(ls usr/lib/udev | tr '\n' ' ')" = 'ata_id rules.d scsi_id '
    test "$(ls usr/lib/udev/rules.d)" = 60-evdev.rules
    test "$(find usr/share -type f | LC_ALL=C sort)" = "$(printf 'usr/share/%s\n' consolefonts/default8x16.psfu.gz \
        fonts/dejavu/DejaVuSans.ttf fonts/dejavu/DejaVuSansMono.ttf hwdata/pnp.ids \
        libinput/10-generic-keyboard.quirks)"
    test -z "$(ls usr/sbin)"
    # Something left still links to a library that goes, or a set has no file left.
    fill; echo ' 0x1 (NEEDED) Shared library: [libnl-3.so.200]' >usr/lib/libuser.so.1
    if prune >/dev/null 2>&1; then exit 1; fi
    fill; rm usr/bin/bsdtar
    if prune >/dev/null 2>&1; then exit 1; fi
    # A renamed rule, a helper with another caller or a missing kept program.
    fill; rm usr/lib/udev/rules.d/70-camera.rules
    if prune 2>/dev/null; then exit 1; fi
    fill; echo 'PROGRAM="v4l_id"' >usr/lib/udev/rules.d/61-new.rules
    if prune >/dev/null 2>&1; then exit 1; fi
    fill; echo 'RUN+="/usr/lib/systemd/systemd-shutdown --now"' >usr/lib/udev/rules.d/61-new.rules
    if prune 2>/dev/null; then exit 1; fi
    fill; rm "$lib/systemd-resolved"
    if prune 2>/dev/null; then exit 1; fi
    test -e usr/bin/journalctl
)
# Compare a clean util-linux build and a bytecode-only reinstall.
(
    mkdir "$BIRD_SOURCE_DIR/mountlib"
    sed -n '/^mountlib=/,/^fi$/p' "$dir/console.sh" >"$BIRD_SOURCE_DIR/mountlib/prune"
    cd "$BIRD_SOURCE_DIR/mountlib"
    lib=usr/lib/python3.12/site-packages/libmount
    cache=$lib/__pycache__/__init__.cpython-312.pyc
    mkdir -p "$lib/__pycache__"
    echo original >"$lib/__init__.pyc"
    echo different >"$cache"
    if bash -eu prune >/dev/null; then exit 1; fi
    grep -qx different "$cache"
    cp "$lib/__init__.pyc" "$cache"
    bash -eu prune
    test ! -e "$lib/__pycache__"
    bash -eu prune
    grep -qx original "$lib/__init__.pyc"
)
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
        test -f usr/lib/libSDL2_mixer.so && test -f usr/lib/libvorbisenc.so || false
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
python3 -B "$dir/check-drastic.py" "$dir/start_drastic.sh"
# A failed seed must not mark the profile configured or replace existing files.
sed -e "s|/storage|$BIRD_SOURCE_DIR/storage|g" -e "s|/usr/config|$BIRD_SOURCE_DIR/defaults|g" \
    -e 's/^sync$/:/' "$dir/userconfig.sh" >"$BIRD_SOURCE_DIR/seed"
mkdir -p "$BIRD_SOURCE_DIR/storage/.config"
echo retained >"$BIRD_SOURCE_DIR/storage/.config/settings"
if bash "$BIRD_SOURCE_DIR/seed" 2>/dev/null; then exit 1; fi
test ! -e "$BIRD_SOURCE_DIR/storage/.configured"
if command -v rsync >/dev/null; then
    mkdir -p "$BIRD_SOURCE_DIR/defaults/PortMaster/release"
    mkdir -p "$BIRD_SOURCE_DIR/defaults/"{drastic/config,ppsspp/{assets/lang,PSP}}
    echo controls >"$BIRD_SOURCE_DIR/defaults/drastic/config/drastic.cfg"
    echo Einstellungen >"$BIRD_SOURCE_DIR/defaults/ppsspp/assets/lang/de_DE.ini"
    echo psp >"$BIRD_SOURCE_DIR/defaults/ppsspp/PSP/ppsspp.ini"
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
    test ! -e "$cfg/drastic/drastic"
    grep -qx controls "$cfg/drastic/config/drastic.cfg"
    # PPSSPP finds its assets in SYSTEM, so no copy can fall behind.
    grep -qx psp "$cfg/ppsspp/PSP/ppsspp.ini"
    test ! -e "$cfg/ppsspp/assets"
    echo de_DE >"$cfg/ppsspp/language"
    echo saved >"$cfg/PortMaster/user-setting"
    echo later >"$BIRD_SOURCE_DIR/defaults/later"
    bash "$BIRD_SOURCE_DIR/seed"
    grep -qx de_DE "$cfg/ppsspp/language"
    grep -qx saved "$cfg/PortMaster/user-setting"
    test ! -e "$BIRD_SOURCE_DIR/storage/.config/later"
    mv "$BIRD_SOURCE_DIR/storage" "$BIRD_SOURCE_DIR/linked"
    mkdir -p "$cfg"/{drastic,ppsspp/assets/lang}
    echo prior >"$cfg/drastic/drastic"
    echo custom >"$cfg/ppsspp/assets/lang/de_DE.ini"
    bash "$BIRD_SOURCE_DIR/seed"
    grep -qx prior "$cfg/drastic/drastic"
    grep -qx custom "$cfg/ppsspp/assets/lang/de_DE.ini"
fi
for option in arm ARM_EABIHF cortex_a53 PACKAGE_LIBPCAP PACKAGE_PIPEWIRE PACKAGE_SDL2_KMSDRM PACKAGE_LIBXKBCOMMON DOWNLOAD_FORCE_CHECK_HASHES; do
    grep -qx "BR2_$option=y" "$dir/armhf_defconfig"
done
awk '
    NF != 3 || length($1) != 64 || $1 !~ /^[a-f0-9]+$/ || seen[$2]++ { exit 1 }
    $2 !~ /^[A-Za-z0-9][A-Za-z0-9._-]+$/ || $3 !~ /^https:\/\// { exit 1 }
    END { if (!seen["ppsspp-2.0.2.tar.xz"] || !seen["ppsspp-sdl3-3.4.18.tar.gz"] ||
              !seen["koreader.zip"] || !seen["PortMaster.zip"] || !seen["compat.tar.gz"]) exit 1 }
' "$dir/providers.sources"
archive=$(awk '$1=="archive"{print $3}' kernel/rocknix/stock-root/portmaster-provider.manifest.tsv)
grep -q "^$archive PortMaster.zip " "$dir/providers.sources"
# Ports get the device and the connected pads without asking another program.
fixture=$BIRD_SOURCE_DIR/control
mkdir "$fixture"
pad=1900f6a24b480000df14000000010000
other=030000005e0400008e02000010010000
printf '%s\n' '# comment' "$pad,H700 Gamepad,a:b1,b:b0," "$other,Pad,a:b0," "$other,Second,a:b9," >"$fixture/db"
printf 'MemTotal:  997356 kB\nMemFree: 1 kB\n' >"$fixture/meminfo"
printf '#!/bin/sh\necho %s\necho %s\n' "$pad" "$other" >"$fixture/list-guid"
chmod +x "$fixture/list-guid"
bash -n "$dir/portmaster-control.txt"
sed -e '/^\. \/etc\/profile$/d' -e "s|^controlfolder=.*|controlfolder=$fixture|" -e "s|/proc/meminfo|$fixture/meminfo|" \
    -e "s|^SDLDBUSERFILE=.*|SDLDBUSERFILE=$fixture/db|" -e "s|/dev/input/js|$fixture/js|" \
    -e "s|/usr/bin/list-guid|$fixture/list-guid|" -e "s|/tmp/gamecontrollerdb.txt|$fixture/out|" \
    -e "s|/proc/sys/kernel/osrelease|$fixture/osrelease|" \
    "$dir/portmaster-control.txt" >"$fixture/control.txt"
for version in 0.1.15 0.2.0; do
    printf '%s\n' '[ -z "$DEVICE_INFO_VERSION" ] || return' "DEVICE_INFO_VERSION=\"$version\"" \
        'DEVICE_NAME=probed' >"$fixture/device_info.txt"
    for pads in 1 2; do
        rm -f "$fixture/js1"
        [ "$pads" = 1 ] || touch "$fixture/js1"
        env -u DEVICE_INFO_VERSION bash -c ". '$fixture/control.txt'; get_controls
            echo \"\$DEVICE_NAME \$DEVICE_RAM \$ANALOG_STICKS\"; printf %s \"\$sdl_controllerconfig\"" >"$fixture/seen"
        { if [ "$version" = 0.1.15 ]; then echo 'RG34XX-SP 1 2'; else echo 'probed  2'; fi
          sed -n "2,$((pads + 1))p" "$fixture/db"; } | cmp - "$fixture/seen"
        sed -n "2,$((pads + 1))p" "$fixture/db" | cmp - "$fixture/out"
    done
done
# The version PortMaster updates itself to looks at the whole system when it is
# sourced, and calls every port incompatible when the abilities are missing.
printf '%s\n' '# text' 'export DEVICE_INFO_VERSION="0.2.9"' 'touch "$controlfolder/probed"' >"$fixture/device_info.txt"
echo 'PM_LIBRARY_PATH=$controlfolder/libs.aarch64' >"$fixture/funcs.txt"
printf 2026.12.16-1557 >"$fixture/version"
echo 7.0.11-bird >"$fixture/osrelease"
for swap in 0 498000; do
    printf 'MemTotal:  997356 kB\nSwapTotal: %s kB\n' "$swap" >"$fixture/meminfo"
    env -u DEVICE_INFO_VERSION bash -c ". '$fixture/control.txt'; get_controls
        echo \"\$DEVICE_INFO_VERSION \$PM_VERSION \$DEVICE_KERNEL_VERSION \$DEVICE_RAM_MB \$DEVICE_HAS_ZRAM \$LD_LIBRARY_PATH\"
        printenv DEVICE_CAPABILITIES" >"$fixture/seen"
    [ "$swap" = 0 ] && zram=N || zram=Y
    printf '%s\n' "0.2.9 2026.12.16-1557 7.0.11 1024 $zram /usr/lib/compat/:$fixture/libs.aarch64" \
        '1gb 3:2 720x480 aarch64 analog_0 analog_1 analog_2 opengl power restore rumble wide' | cmp - "$fixture/seen"
    test ! -e "$fixture/probed"
done
# A port still finds the Vulkan add-on after get_controls, and before all else.
VK_DRIVER_FILES=/run/bird/apps/vulkan-1/lib/driver.json bash -c \
    ". '$fixture/control.txt'; get_controls; echo \"\$LD_LIBRARY_PATH\"" >"$fixture/seen"
echo "/run/bird/apps/vulkan-1/lib:/usr/lib/compat/:$fixture/libs.aarch64" | cmp - "$fixture/seen"

# PortMaster's helpers get everything but a pkill to end the game with.
for helper in GPTOKEYB GPTOKEYB2; do
    env -u DEVICE_INFO_VERSION bash -c ". '$fixture/control.txt'; set -- \$$helper game
        [ \"\$1 \$2\" = 'env PATH=/none' ] && [ \"\${*: -2}\" = '-1 game' ]"
done
if env PATH=/none /bin/sh -c "pkill -9 'game'" 2>"$fixture/seen"; then exit 1; fi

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
# PortMaster's own restart of the menu is left out; its other calls are not.
mkdir "$fixture/bin"
printf '#!/bin/sh\necho "$*" >>"%s/calls"\n' "$fixture" >"$fixture/bin/systemctl"
printf '#!/bin/bash\n$ESUDO systemctl restart oga_events\n$ESUDO systemctl restart ${UI_SERVICE}\n' \
    >"$fixture/PortMaster.sh"
chmod +x "$fixture/bin/systemctl" "$fixture/PortMaster.sh"
PATH=$fixture/bin:$PATH UI_SERVICE=essway.service ESUDO= bash "$fixture/start"
test "$(cat "$fixture/calls")" = 'restart oga_events'

awk '
    NF != 3 || length($1) != 64 || $1 !~ /^[a-f0-9]+$/ || seen[$2]++ { exit 1 }
    $2 !~ /^[A-Za-z0-9][A-Za-z0-9._-]+$/ || $3 !~ /^https:\/\// { exit 1 }
    END { if (NR != 45 || !seen["reader-luajit.tar"] || !seen["reader-mupdf.tar"] ||
             !seen["crengine.tgz"] || !seen["reader-spore.rock"]) exit 1 }
' "$dir/reader.sources"
awk '
    NF != 3 || length($1) != 64 || $1 !~ /^[a-f0-9]+$/ || seen[$2]++ { exit 1 }
    $3 !~ /^https:\/\// { exit 1 }
    $2 == "box86.tgz" && ($3 !~ /^https:\/\/codeload.github.com\// || substr($3,length($3)-39) !~ /^[a-f0-9]+$/) { exit 1 }
    END { if (NR != 3 || !seen["box86.tgz"] || !seen["providers/openal-soft.tgz"] || !seen["bzip2.tgz"]) exit 1 }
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

stock = runpy.run_path(str(card.INTEGRATION / "release_verify.py"))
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

# A download folder of an older build holds other bytes under the same name. Only a
# fetch replaces them, and only by the locked ones.
(
    old=$BIRD_SOURCE_DIR/downloads
    mkdir -p "$old/bin"
    printf '#!/bin/bash\necho curl >>calls\nprintf %%s "$SERVED" >"${@: -1}"\n' >"$old/bin/curl"
    chmod +x "$old/bin/curl"
    cd "$old"
    # As build.sh runs it: the first wrong checksum ends everything.
    { echo 'set -euo pipefail; cmd=$1 hash=$2 inputs=$PWD'
      sed -n '/^archive() {$/,/^}$/p' "$OLDPWD/$dir/build.sh"
      echo 'archive "$hash" lib.tar https://x'; } >run.sh
    export PATH=$old/bin:$PATH
    hash=$(printf new | shasum -a 256 | cut -d' ' -f1)
    if bash run.sh reader "$hash" >log 2>&1; then exit 1; fi
    grep -Fq "$old/lib.tar is not downloaded yet" log
    [[ ! -e calls ]]
    printf old >lib.tar
    if SERVED=new bash run.sh reader "$hash" >/dev/null 2>&1; then exit 1; fi
    [[ $(cat lib.tar) = old && ! -e calls ]]
    if SERVED=bad bash run.sh fetch-reader "$hash" >/dev/null 2>&1; then exit 1; fi
    [[ $(cat lib.tar) = old ]]
    for again in 1 2; do
        SERVED=new bash run.sh fetch-reader "$hash" >/dev/null
        [[ $(cat lib.tar) = new && $(wc -l <calls) -eq 2 ]]
    done
)
# The guest's PID 1 is compiled beside its recipe only: each header from outside has to be handed in.
init=$(sed -n '/^init_check() {/,/^}/p' "$dir/build.sh")
while read -r header; do
    grep -qF ":/contract/$header:ro" <<<"$init" || { echo "init_check lacks $header" >&2; exit 1; }
done < <(sed -n 's/^#if __has_include("\([^"]*\)").*/\1/p' "$dir/bird-init.c")
