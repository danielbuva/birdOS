#!/bin/bash
# Build only. Keep the installed kernel and its recovery media untouched.
set -euo pipefail
recipe_patch_label() {
    printf 'Applying patch: %s\n' "$1" >&2
}
recipe_patch() {
    local file=$1
    shift
    recipe_patch_label "$file"
    patch "$@" <"$file"
}
# The source-preparation audit can source these exact functions without
# entering the production build or touching its paths.
if [[ ${BASH_SOURCE[0]} != "$0" ]]; then return 0; fi
export ARCH=arm64 CROSS_COMPILE=/work/root/host/bin/aarch64-birdos-linux-gnu-
export KBUILD_BUILD_USER=bird KBUILD_BUILD_HOST=rg34xxsp KBUILD_BUILD_VERSION=1
export KBUILD_BUILD_TIMESTAMP="2026-07-01 04:53:00 UTC" SOURCE_DATE_EPOCH=1782881580 LOCALVERSION=
# Linux keeps its settings as text in the image (IKCONFIG), and writes into them which Rust compiler and which pahole the
# computer has, used or not. The text gets another length then, and all addresses behind it move. So it finds neither, on any computer.
make() { command make RUSTC=/no-rustc PAHOLE=/no-pahole "$@"; }
# Keep the production paths and defaults. The explicit audit entry point
# stops before Kconfig and the compiler's kernel build.
recipe=/recipe
integration=/integration
contract=/contract
inputs=/inputs
work=/work
checks=/tmp
panel_rates=0
panel_light=0
# The panel's wake at driver start, on its own thread, or taken over from the loader,
# and the light 20 ms after the picture on the original panel, not 120. Filmed on A
# from memory, 2026-12-24 (docs/KERNEL_SPECIALIZATION.md#first-light). For the build after 18.
panel_early=1
# The HDMI, CEC and HDMI sound drivers as modules, not in the file every start reads
# (docs/HDMI.md#the-drivers-leave-the-image). Off until A has started with it.
hdmi_modules=0
# The panel's picture on a TV: the bird-tv module and the sound driver HDMI needs
# (docs/HDMI.md). Needs hdmi_modules. Off until someone has seen it on a TV.
tv_out=0
# Films on the H700 video decoder (docs/VIDEO_DECODE.md): the driver as a module, the
# film formats on the display plane and the decoder's device tree overlay. Off until a
# handheld has passed its checks. compose.sh, apps.sh and console.sh have the same switch.
video_decoder=0
prepare_only=0
case $# in
    0) ;;
    6|7)
        [[ $1 == --prepare-only && $2 == /* && $3 == /* &&
           $4 =~ ^[012]$ && $5 =~ ^[01]$ && $6 =~ ^[01]$ && ${7:-0} =~ ^[01]$ ]] || exit 2
        # tools/cloud/check-recipe.py verifies the immutable cache first.
        prepare_only=1
        inputs=$2
        work=$3
        panel_rates=$4
        panel_light=$5
        panel_early=$6
        tv_out=${7:-0} hdmi_modules=${7:-0}
        recipe=$(cd "$(dirname "$0")" && pwd -P)
        integration=$recipe/../../kernel/rocknix
        case ${BIRD_DEVICE:-} in
            '') contract=$recipe/../../launcher ;;
            rg35xxsp|rg35xxh|rgcubexx|rg28xx) contract=$recipe/../../devices/$BIRD_DEVICE ;;
            *) exit 2 ;;
        esac
        checks=$work/checks
        mkdir "$checks"
        ;;
    *) exit 2 ;;
esac
[ "$tv_out" = 0 ] || [ "$hdmi_modules" = 1 ]
out=$work/boot/linux
tree=$work/boot/kernel
mkdir -p "$work/boot"
mkdir "$tree" "$out"
cd "$tree"
tar xf "$inputs/boot/linux.tar.xz" --strip-components=1
mkdir vendor
tar xf "$inputs/patches.tgz" --strip-components=3 -C vendor --wildcards \
    '*/projects/ROCKNIX/packages/linux/patches/mainline/*.patch' \
    '*/projects/ROCKNIX/packages/linux/patches/7.0/*.patch' \
    '*/projects/ROCKNIX/devices/H700/patches/linux/*.patch' \
    '*/projects/ROCKNIX/devices/H700/linux/dts/*' \
    '*/projects/ROCKNIX/packages/linux-firmware/kernel-firmware/extra-firmware/panels/*'
for file in vendor/packages/linux/patches/{mainline,7.0}/*.patch vendor/devices/H700/patches/linux/*.patch; do
    # Native descriptors, input-core polling and PWM. BTN_MODE is a
    # dedicated GPIO here, so there is no ADC keyboard to redirect.
    # Keep dual routing with the checked H700 power transitions below.
    # The Qualcomm display driver and the perf tool are never built.
    case "$file" in
        */7.0/0010-msm-resource-cleanup.patch|*/7.0/9999-fix-rust-build-error.patch|\
        */mainline/0001-gpiolib-of-revert-api-changes-needed-for-joypad-driv.patch|\
        */mainline/0002-input-add-input-polldev-driver.patch|\
        */mainline/0003-pwm-add-pwm_set_period.patch|\
        */mainline/0004-input-adc-keys-redirect-keycode-316-to-rocknix-joypa.patch|\
        */H700/patches/linux/0151-phy-fix-OTG-host-mode.patch) continue ;;
    esac
    sha256sum "$file" >>"$out/patches"
    recipe_patch_label "$file"
    sed 's/@TARGET_CPU@/cortex-a53/g; s/@DEVICE@/H700/g' "$file" | patch -s -p1
done
test "$(wc -l <"$out/patches")" = 23
# Pin the post-vendor inputs. Recheck the shared W1C register on upgrades.
sha256sum -c - <<'EOF'
7c85440aafc2f67a7fe9acc3a430bac61000363ee851f7c4e6c97b1a4be96da7  include/linux/mfd/axp20x.h
b495655e586772b4032a53e24e4081b95db7d8b610ad8a59b63fee43154e7a0f  drivers/mfd/axp20x.c
b5ef8f486a36d205fba7856597147f41e7adc79d3f6529d726cd2d2d489a9716  drivers/power/supply/axp20x_battery.c
d2aed27b7d840743170a86d60616bdc0a54261bfbf4701c2d9f8c12aa6466185  drivers/power/supply/axp20x_usb_power.c
39d04e1f6da95165b9f196af2c83991e4fde15ab7513b121b117e536a5021cdb  drivers/phy/allwinner/phy-sun4i-usb.c
569f057d214352d9bb566b694d7272f4d1ed87adace2ba4e11e11ac1014e7a0f  drivers/clk/sunxi-ng/ccu-sun50i-h616.c
b351031ca4c506bc9a0b054d2686302d07075ad05e76d1bea18929a9c3c608bb  sound/soc/sunxi/sun4i-codec.c
f29ce3f732d40ad155d78a8b6d6f8e61524c307a0fa7535257add6119098bcba  drivers/dma/sun6i-dma.c
EOF
recipe_patch "$recipe/axp717.patch" -p1 --fuzz=0
recipe_patch "$recipe/h700-power.patch" -p1 --fuzz=0
cp "$recipe/axp717-charge.h" drivers/power/supply/
recipe_patch "$recipe/h700-usb.patch" -p1 --fuzz=0
recipe_patch "$recipe/h700-pll.patch" -p1 --fuzz=0
recipe_patch "$recipe/h700-clock-range.patch" -p1 --fuzz=0
recipe_patch "$recipe/h700-pll-search.patch" -p1 --fuzz=0
recipe_patch "$recipe/h700-codec.patch" -p1 --fuzz=0
# Linux restarts the chip itself: the loader's way can miss, and the handheld stays dark (docs/POWER_OFF.md).
recipe_patch "$recipe/restart-sure.patch" -p1 --fuzz=0
# The crackle in every game: a misread position stopped the sound (docs/AUDIO_SESSION.md).
recipe_patch "$recipe/h700-dma-position.patch" -p1 --fuzz=0
# Changing the brightness slept inside a spinlock, and could restart the handheld (docs/CRASH_LOG.md).
recipe_patch "$recipe/h700-pwm-lock.patch" -p1 --fuzz=0
# A graphics clock that is off never locks: 70 ms at every closed lid.
recipe_patch "$recipe/h700-pll-idle.patch" -p1 --fuzz=0
recipe_patch "$recipe/h700-uart.patch" -p1 --fuzz=0
# Drivers that start side by side could give the console's name to the Bluetooth port.
recipe_patch "$recipe/uart-number.patch" -p1 --fuzz=0
# Two fixes 7.0.y did not get before it ended (docs/UPSTREAM_SECURITY_REVIEW.md).
recipe_patch "$recipe/bluetooth-index-list.patch" -p1 --fuzz=0
recipe_patch "$recipe/rtw88-sdio-tx-padding.patch" -p1 --fuzz=0
# A warning with a trace at the first sound of some starts.
recipe_patch "$recipe/dma-pool-flag.patch" -p1 --fuzz=0
recipe_patch "$recipe/axp717-reason.patch" -p1 --fuzz=0
# The power key hold that starts the unit (docs/POWER_KEY.md).
recipe_patch "$recipe/axp717-power-key.patch" -p1 --fuzz=0
recipe_patch "$recipe/small-tables.patch" -p1 --fuzz=0
recipe_patch "$recipe/rodata-blocks.patch" -p1 --fuzz=0
# A mode that only moves the panel's front porches at the same clock is a
# retime: new totals in vertical blank, no panel off and on
# (docs/DISPLAY_REFRESH_PROPOSAL.md). The console records below are such modes.
recipe_patch "$recipe/h700-retime.patch" -p1 --fuzz=0
# Which panel a unit has is settled once, when its card is set up, so a start
# no longer reads the panel's ID (docs/PROVISIONING.md).
recipe_patch "$recipe/h700-panel-id.patch" -p1 --fuzz=0
# The in-game menu flashed at its first opening: its plane came up a refresh before its address counted.
recipe_patch "$recipe/h700-plane-address.patch" -p1 --fuzz=0
if [ "$video_decoder" = 1 ]; then
    recipe_patch "$recipe/h700-plane.patch" -p1 --fuzz=0
    recipe_patch "$recipe/h700-video.patch" -p1 --fuzz=0
    recipe_patch "$recipe/h700-video-plane.patch" -p1 --fuzz=0
fi
# First light: turn the original panel on 115 ms sooner. Off until someone has
# watched it (docs/KERNEL_SPECIALIZATION.md#first-light). Only the original
# panel ships, so a build that also ships the revised one must check that too.
[ "$panel_light" = 0 ] || recipe_patch "$recipe/h700-panel-light.patch" -p1 --fuzz=0
if [ "$panel_early" = 1 ]; then
    # It replaces the shorter wait: panel_mipi.wake_ms=5 is the same trial.
    [ "$panel_light" = 0 ]
    recipe_patch "$recipe/h700-panel-early.patch" -p1 --fuzz=0
    if [ -z "${BIRD_DEVICE:-}" ]; then
        recipe_patch "$recipe/h700-panel-clock.patch" -p1 --fuzz=0
        sed -n '/^static u32 panel_mipi_awake_age(/,/^}/p
                /^static u32 panel_mipi_loader_age(/,/^}/p
                /^static int panel_mipi_prepare(/,/^}/p' drivers/gpu/drm/panel/panel-mipi.c >"$checks/panel-age.inc"
        cc -std=c11 -Wall -Wextra -Werror -I"$checks" "$recipe/check-panel-clock.c" -o "$checks/check-panel-clock"
        "$checks/check-panel-clock"
    elif [ "$BIRD_DEVICE" = rg35xxsp ]; then
        recipe_patch "$recipe/h700-panel-rg35xxsp.patch" -p1 --fuzz=0
        sed -n '/^static bool panel_mipi_loader_woke(/,/^}/p
                /^static int panel_mipi_loader_reset(/,/^}/p
                /^static unsigned int trial_ms(/,/^}/p
                /^static int panel_mipi_enable(/,/^}/p
                /^static int panel_mipi_wake(/,/^}/p
                /^static int panel_mipi_prepare(/,/^}/p' drivers/gpu/drm/panel/panel-mipi.c >"$checks/panel-sp.inc"
        cc -std=c11 -Wall -Wextra -Werror -I"$checks" "$recipe/check-panel-rg35xxsp.c" -o "$checks/check-panel-sp"
        "$checks/check-panel-sp"
    fi
fi
# Run the resource paths from the actual patched driver.
phy=drivers/phy/allwinner/phy-sun4i-usb.c
sed -n '/ret = clk_prepare_enable(phy->clk);/,/if (phy->pmu && data->cfg->hci_phy_ctl_clear)/{
    /if (phy->pmu && data->cfg->hci_phy_ctl_clear)/!p
}' "$phy" >"$checks/phy-start.inc"
sed -n '/^static int sun4i_usb_phy_exit(/,/^}/{
    /if (data->cfg->needs_phy2_siddq/,/clk_disable_unprepare(phy->clk);/p
}' "$phy" >"$checks/phy-stop.inc"
cc -std=c11 -Wall -Wextra -Werror -I"$checks" "$recipe/check-phy.c" -o "$checks/check-phy"
"$checks/check-phy"
codec=sound/soc/sunxi/sun4i-codec.c
sed -n '/if (scodec->clk_request != clk_freq/,/^\t}$/p' "$codec" >"$checks/codec-rate.inc"
cc -std=c11 -Wall -Wextra -Werror -I"$checks" "$recipe/check-codec.c" -o "$checks/check-codec"
"$checks/check-codec"
if grep -E '[mu]sleep|[mu]delay' "$codec"; then exit 1; fi    # "set -e" passes over a command behind "!"
sed -n '/^static size_t sun6i_get_chan_size(/,/^}/p' drivers/dma/sun6i-dma.c >"$checks/dma-position.inc"
cc -std=c11 -Wall -Wextra -Werror -I"$checks" "$recipe/check-dma.c" -o "$checks/check-dma"
"$checks/check-dma"
rsync -a vendor/devices/H700/linux/dts/ arch/arm64/boot/dts/
for patch in exfat-dir-plug sun4i-panel-orientation omit-slab-sysfs; do
    recipe_patch "$integration/trim/$patch.patch" -p1 --fuzz=0
done
# A rename to a shorter name left a wrong checksum on the card.
recipe_patch "$recipe/exfat-rename.patch" -p1 --fuzz=0
# A power cut while a save was replaced could leave no save of its name.
recipe_patch "$recipe/exfat-replace.patch" -p1 --fuzz=0
# One while a new file was synced could leave it on blocks that the next file gets too.
recipe_patch "$recipe/exfat-new-file.patch" -p1 --fuzz=0
# One after a file was deleted or emptied could bring its name back on such blocks. On for the
# build after 20: A's times are the same with and without (docs/HANDHELD_CHECKS.md, P4b).
deleted_names=1
[ "$deleted_names" = 0 ] || recipe_patch "$recipe/exfat-deleted-name.patch" -p1 --fuzz=0
# One while a file or a folder got its second piece could cut off what it already held.
recipe_patch "$recipe/exfat-chain-first.patch" -p1 --fuzz=0
# Looking at a folder on the data partition reads 4 KB first, not 128 (docs/SD_CARD.md#folders-on-the-data-partition).
# On for the build after 20, with the next two: from memory on A applications were ready at
# 300 ms instead of 380 (medians of 8), the menu as before.
folder_pages=1
[ "$folder_pages" = 0 ] || recipe_patch "$recipe/exfat-folder-pages.patch" -p1 --fuzz=0
# Where the pieces of a large file lie is read ahead, not one 512-byte block at a time: SYSTEM opens
# sooner on a card where it lies in pieces (docs/SD_CARD.md#a-large-file-in-many-pieces). Off, not tried on a handheld.
chain_ahead=0
[ "$chain_ahead" = 0 ] || recipe_patch "$recipe/exfat-chain-ahead.patch" -p1 --fuzz=0
# A file that gets its whole length at once lies in one piece when there is room for it. Both stay off once
# the updater places SYSTEM itself, which also helps with an update installed under an older kernel.
one_piece=0
[ "$one_piece" = 0 ] || recipe_patch "$recipe/exfat-one-piece.patch" -p1 --fuzz=0
# A folder on the data partition is opened without a walk through all of it, which only counted the folders
# inside: docs/SD_CARD.md#a-folder-read-only-to-count-it. On for build 25: 16 starts on A by turns,
# bird-ready 9.5 ms sooner at the storage and applications done 10.4 ms sooner.
folder_links=1
[ "$folder_links" = 0 ] || recipe_patch "$recipe/exfat-folder-links.patch" -p1 --fuzz=0
# Attaching SYSTEM and bird.sqfs without reading BIRD's whole FAT: docs/SD_CARD.md.
loop_read_only=1
[ "$loop_read_only" = 0 ] || recipe_patch "$recipe/loop-read-only.patch" -p1 --fuzz=0
# Counts the writes that the SD card refused for good, and wakes bird-init, which says so in the
# menu: docs/SD_CARD.md#a-card-that-refuses-writes.
write_errors=1
[ "$write_errors" = 0 ] || recipe_patch "$recipe/card-write-errors.patch" -p1 --fuzz=0
# The data partition's map of free space is read when somebody writes, not when the card is opened:
# docs/SD_CARD.md#the-map-of-free-space. The same switch stands in early.sh. Only with
# write_errors: a write refused for want of the map is told from a worn card by that count. On for build 25.
map_later=1
[ "$map_later" = 0 ] || { [ "$write_errors" = 1 ]; recipe_patch "$recipe/exfat-map-later.patch" -p1 --fuzz=0; }
# A forced read-only remount can leave the clusters of an open,
# unlinked file behind. Use Linux's rule for retaining the warning.
# No extra check at mount or on the ordinary shutdown path.
exfat_remount=1
[ "$exfat_remount" = 0 ] || recipe_patch "$recipe/exfat-review-remount-dirty.patch" -p1 --fuzz=0
# /storage opens without reading ext4's list of deleted open files, when it was closed
# cleanly and the list is empty: docs/STORAGE.md#storage-without-orphan_file.
closed_list=1
[ "$closed_list" = 0 ] || recipe_patch "$recipe/ext4-closed-list.patch" -p1 --fuzz=0
# And without a write that it waits for: docs/STORAGE.md#storage-without-a-write-when-it-opens.
# On for build 25: 24 starts on A by turns, /storage 2.6 ms sooner. Goes on and off with write_errors.
late_super=1
[ "$late_super" = 0 ] || { [ "$closed_list$write_errors" = 11 ]; recipe_patch "$recipe/ext4-late-super.patch" -p1 --fuzz=0; }
# Drivers that start side by side counted the users of a pin bank's supply wrong.
recipe_patch "$recipe/sunxi-pin-supply.patch" -p1 --fuzz=0
# A pin asked for before the pin driver was ready was given back without having been taken.
recipe_patch "$recipe/sunxi-pin-ready.patch" -p1 --fuzz=0
# A program that ended while the graphics chip still worked for it could have a buffer freed twice.
recipe_patch "$recipe/panfrost-gone-buffer.patch" -p1 --fuzz=0
# The loader's processor voltage stayed until the first change of speed, for a game chosen early all the time.
recipe_patch "$recipe/cpu-first-volts.patch" -p1 --fuzz=0
python3 "$integration/transform-sunxi-mmc-deferred-wifi.py" drivers/mmc/host/sunxi-mmc.c --defer-sd
python3 "$integration/transform-arm64-fixed-xor.py" arch/arm64/include/asm/xor.h
python3 "$integration/transform-dw-uart-fixed-type.py" drivers/tty/serial/8250/8250_dw.c
# Two squashfs decompressors, each about 0.6 MB once used. More did not read
# SYSTEM faster in the slow-card guest (docs/SD_CARD.md).
multi=fs/squashfs/decompressor_multi.c
sed -i 's/^#define MAX_DECOMPRESSOR\t(num_online_cpus() \* 2)$/#define MAX_DECOMPRESSOR\t2/' "$multi"
grep -Pqx '#define MAX_DECOMPRESSOR\t2' "$multi"
# What a start and a game hardly run, built for size: about 0.4 of 5.6 MB that every
# start reads before the menu, 42 ms for each MB. Only what is linked into the kernel, not
# modules such as Wi-Fi's. The start itself runs no more instructions. The patch lists by
# directory and file what keeps -O2. On for the build after 20: eight starts from memory and a
# game on A were as before (docs/KERNEL_SPECIALIZATION.md#rarely-run-parts-for-size).
small_parts=1
[ "$small_parts" = 0 ] || recipe_patch "$recipe/small-parts.patch" -p1 --fuzz=0
# With nameless=1 a crash log says which module an address lies in. A kernel with names compiles none of it.
recipe_patch "$recipe/module-place.patch" -p1 --fuzz=0
# Linux may start while the card still copies the early archive, if the loader
# and the selector say so (kernel/bird-boot/README.md): the menu about 15 ms sooner
# (A, 24's kernel from memory, 5 starts with it and 4 without). On since build 25, whose selector says bird.unfinished=1
# bird.archive=late. Those words may only come with a kernel that has this. A loader
# that waits itself leaves no mark, and then nothing here waits.
late_archive=1
if [ "$late_archive" = 1 ]; then
    recipe_patch "$recipe/late-archive.patch" -p1 --fuzz=0
fi
# Code that no start runs before the first mount arrives after the jump, behind the early archive in the same
# file (docs/KERNEL_SPLIT.md#version-a-as-built): the menu 40 to 60 ms sooner (estimate). The patch alone changes
# nothing. The two files are made at the end of this script. On for build 38.
kernel_split=1
if [ "$kernel_split" = 1 ]; then
    [ "$late_archive" = 1 ]
    recipe_patch "$recipe/kernel-split.patch" -p1 --fuzz=0
fi
# BusyBox, its C library and the card's repair program arrive with that code, behind the blocks that a start needs before
# its menu (docs/KERNEL_SPLIT.md#the-archive-in-two): about 16 ms less to read before Linux unpacks the early archive (estimate).
# early.sh runs before this script then, updates.py leaves them out of the card's archive, and the small /init
# (kernel/rocknix/stock-root/bird-early-init.c) starts the menu and unpacks them. 15 starts on C from memory, 2026-12-28.
archive_in_two=1
[ "$archive_in_two" = 0 ] || [ "$kernel_split" = 1 ]
# What a start runs between Linux's own maps and its other cores leaves KERNEL too. START's second core unpacks it while Linux
# already runs (docs/KERNEL_SPLIT.md#while-linux-starts): 176 KB less to read before that, 6 ms sooner at the menu (estimate).
# start.sh goes by this switch. On for build 38.
middle_part=1
if [ "$middle_part" = 1 ]; then
    [ "$archive_in_two" = 1 ]
    recipe_patch "$recipe/middle-part.patch" -p1 --fuzz=0
fi
# Extra code and tables up to this total in KiB. Zero keeps the usual boundary.
middle_room=0
# Let the second core unpack tables first used by the middle part. Off.
middle_tables=0
# The native continuation makes a reader group and waits for a
# child to exec. Keep their code in reach by the first mount.
onward_order=0
# SYSTEM unpacks about a third faster with zstd's two busiest functions written for
# this processor (docs/CORTEX_A53.md#system-unpacks-faster): a first N64 game 78 ms
# sooner on A, starts as before. An AArch64 builder also runs the comparison.
zstd_registers=1
if [ "$zstd_registers" = 1 ]; then
    cp -r lib/zstd "$checks/zstd-before"
    recipe_patch "$recipe/zstd-registers.patch" -p1 --fuzz=0
    # A third loop, for the late code of a split kernel: it lies far from what it was packed against.
    [ "$kernel_split" = 0 ] || recipe_patch "$recipe/zstd-ahead.patch" -p1 --fuzz=0
    [ "$(uname -m)" != aarch64 ] || PATH=/work/root/host/bin:$PATH bash "$recipe/check-zstd.sh" . "$checks/zstd-before" lib/zstd
fi
# Copying and clearing ask memory for more at once (docs/CORTEX_A53.md#copies-that-ask-early).
# Measured on A together with zstd_registers. The C library has its own half in compose.sh.
copy_ahead=1
if [ "$copy_ahead" = 1 ]; then
    cp -r arch/arm64/lib "$checks/copy-before"
    recipe_patch "$recipe/copy-ahead.patch" -p1 --fuzz=0
    [ "$(uname -m)" != aarch64 ] || PATH=/work/root/host/bin:$PATH bash "$recipe/check-copy.sh" . "$checks/copy-before" arch/arm64/lib
fi
# RetroArch's six overlays on /storage without a write to it at each start
# (docs/KERNEL_SPECIALIZATION.md#overlays-without-a-write).
known_upper=1
if [ "$known_upper" = 1 ]; then
    recipe_patch "$recipe/overlay-known-upper.patch" -p1 --fuzz=0
fi
# Test kernels only, in no build: bird_delay= on the command line makes one step of
# the start slower (docs/LINUX_BEFORE_MENU.md#which-cuts-can-pay).
delay_test=0
if [ "$delay_test" = 1 ]; then
    recipe_patch "$recipe/bird-delay.patch" -p1 --fuzz=0
fi
# Test kernels only, in no build: one line in the log says how long each part takes
# before Linux's own clock runs (docs/LINUX_BEFORE_MENU.md#where-the-time-goes).
early_marks=0
if [ "$early_marks" = 1 ]; then
    recipe_patch "$recipe/early-marks.patch" -p1 --fuzz=0
fi
# Test kernels only, in no build: one line in the log for each wait until /init runs
# (tools/a53/bird-waits.py adds them up).
boot_waits=0
if [ "$boot_waits" = 1 ]; then
    recipe_patch "$recipe/boot-waits.patch" -p1 --fuzz=0
fi
# Slow code in Linux's own start, written again with the same results: matching
# drivers to devices, texts of events nobody listens to, page records, names in
# the device tree and files in /sys (docs/LINUX_BEFORE_MENU.md#slow-code).
# start_code=1 turns all six on. On: the menu comes 20 ms sooner on A (110 ms, n=6
# against 9, from memory, 2026-12-24), 12 of them from the page records. tree_sum
# and the last form of tree_names came later and still need their first starts there.
start_code=1
driver_match=$start_code
quiet_events=$start_code
page_records=$start_code
tree_names=$start_code
tree_sum=$start_code
sysfs_activate=$start_code
[ "$driver_match" = 0 ] || recipe_patch "$recipe/driver-match.patch" -p1 --fuzz=0
[ "$quiet_events" = 0 ] || recipe_patch "$recipe/quiet-events.patch" -p1 --fuzz=0
[ "$page_records" = 0 ] || recipe_patch "$recipe/page-records.patch" -p1 --fuzz=0
[ "$tree_names" = 0 ] || recipe_patch "$recipe/tree-names.patch" -p1 --fuzz=0
[ "$tree_sum" = 0 ] || recipe_patch "$recipe/tree-sum.patch" -p1 --fuzz=0
[ "$sysfs_activate" = 0 ] || recipe_patch "$recipe/sysfs-activate.patch" -p1 --fuzz=0
# Two more, on their own because they change more than speed: /sys/kernel/irq is
# gone (nothing of ours reads it, about 5 million instructions), and a table of random
# numbers is filled beside the start, which pays only once the wait for the power chip is gone (power_chip_first below).
interrupt_files_off=1
packet_numbers=1
[ "$interrupt_files_off" = 0 ] || recipe_patch "$recipe/no-interrupt-files.patch" -p1 --fuzz=0
[ "$packet_numbers" = 0 ] || recipe_patch "$recipe/packet-numbers.patch" -p1 --fuzz=0
# No search for links between devices, 4 ms sooner to the menu on A (n=5 each,
# docs/LINUX_BEFORE_MENU.md, row 3). fw_devlink=rpm on the command line brings it back.
links_off=1
if [ "$links_off" = 1 ]; then
    links=drivers/base/core.c
    sed -i 's/^static u32 fw_devlink_flags = FW_DEVLINK_FLAGS_RPM;$/static u32 fw_devlink_flags;/' "$links"
    grep -qx 'static u32 fw_devlink_flags;' "$links"
fi
# Probe the power chip beside the initcalls instead of after them.
recipe_patch "$recipe/boot-order.patch" -p1 --fuzz=0
# Linux finds TF1's card with shorter pauses, 16 ms sooner to storage and 20 to applications on A (docs/BOOT_STAGES.md).
card_find=1
[ "$card_find" = 0 ] || recipe_patch "$recipe/card-find.patch" -p1 --fuzz=0
# Linux takes over the card as the loader left it instead of beginning again, about 14 ms to storage and
# applications with the split kernel (estimate, docs/BOOT_STAGES.md). Needs card_find.
card_kept=1
[ "$card_kept" = 0 ] || recipe_patch "$recipe/card-kept.patch" -p1 --fuzz=0
# The memory card at 1.8 V: docs/CARD_1V8.md. An experiment, on for build 38. This is the only switch: with 1, and card_kept, START
# takes the card to 1.8 V and 150 MHz before it reads the kernel (start.sh, card.py). Without card_kept a start is as
# before, and the card is switched only when somebody writes to /sys/block/mmcblk0/signal_1v8. Nothing in birdOS does.
card_1v8=1
[ "$card_1v8" = 0 ] || recipe_patch "$recipe/card-1v8.patch" -p1 --fuzz=0
[ "$card_1v8" = 0 ] || recipe_patch "$recipe/card-1v8-tuning.patch" -p1 --fuzz=0
# With both, and a START that has switched the card already (CARD18=1), Linux goes on with it at 1.8 V.
[ "$card_1v8$card_kept" != 11 ] || recipe_patch "$recipe/card-1v8-start.patch" -p1 --fuzz=0
# The split kernel reads its late code from that card itself.
[ "$card_1v8$card_kept$kernel_split" != 111 ] || recipe_patch "$recipe/card-1v8-split.patch" -p1 --fuzz=0
# Before a restart that it orders, Linux notes that the card is at 1.8 V. One that the ROM can't read then is asked once and no more.
[ "$card_1v8$card_kept" != 11 ] || recipe_patch "$recipe/card-1v8-restart.patch" -p1 --fuzz=0
# The same Linux twice: whole as KERNEL, which U-Boot starts too, and split as FAST beside it, which START takes
# (kernel/bird-boot/README.md#both-kernels-in-one-build). Any start that doesn't end leads to the whole one. start.sh and card.py go by
# this switch. The whole one is 4.3 MB on the card. On for build 38.
both_kernels=1
if [ "$both_kernels" = 1 ]; then
    [ "$middle_part" = 1 ]
    recipe_patch "$recipe/both-kernels.patch" -p1 --fuzz=0
fi
# The card's reader no longer takes the first core from the start, and an idle core unpacks the second archive's files before /init
# asks (docs/LINUX_BEFORE_MENU.md#threads-that-stood-in-the-way): 1 to 3 ms at the menu, about 5 more at applications (estimates).
# Off until a handheld has tried it.
files_ahead=0
if [ "$files_ahead" = 1 ]; then
    [ "$middle_part$card_1v8$card_kept" = 111 ]
    recipe_patch "$recipe/files-ahead.patch" -p1 --fuzz=0
fi
# Leave the first gaps in the card's reads for the mounts. Only the thread that reads code nobody has
# asked for waits, until about 125 ms. May save 1 to 3 ms at storage or cause a miss. Off.
start_reads_first=0
if [ "$start_reads_first" = 1 ]; then
    [ "$kernel_split$card_1v8$card_kept" = 111 ]
    recipe_patch "$recipe/start-reads-first.patch" -p1 --fuzz=0
fi
# Wake each unpacker when its first block passes the check. Only the two
# independent blocks use this signal. Off.
first_blocks_ready=0
if [ "$first_blocks_ready" = 1 ]; then
    [ "$kernel_split" = 1 ]
    recipe_patch "$recipe/first-blocks-ready.patch" -p1 --fuzz=0
fi
# Recheck an absent boot card and bound the retries while Linux still
# needs it for code. Let PID 1 close DATA on a background failure.
# The whole kernel remains the fallback even if the close cannot finish.
split_card_guard=1
if [ "$split_card_guard" = 1 ]; then
    [ "$kernel_split$card_kept$card_1v8$both_kernels" = 1111 ]
    recipe_patch "$recipe/split-card-guard.patch" -p1 --fuzz=0
    recipe_patch "$recipe/split-card-count.patch" -p1 --fuzz=0
    recipe_patch "$recipe/split-card-close.patch" -p1 --fuzz=0
fi
# A new state of the processor is told to each core in turn, and the start waits for the answer. That thread goes first now.
# Same page, up to 3 ms (estimate). Off until a handheld has tried it.
notices_first=0
[ "$notices_first" = 0 ] || recipe_patch "$recipe/notices-first.patch" -p1 --fuzz=0
# For Linux's first 0.3 s a core with nothing to do stays awake and takes a task that waits behind another one, instead of finding it at the
# next tick, up to 3.3 ms later. 1 to 3 ms at the menu, 10 in some starts (estimate). Off until a handheld has tried it.
idle_looks=0
[ "$idle_looks" = 0 ] || recipe_patch "$recipe/idle-looks.patch" -p1 --fuzz=0
# Four cuts between the jump and the menu, tried on A one by one
# (docs/LINUX_BEFORE_MENU.md#four-cuts-that-wait-for-a). With tree_files_late one start in eight was late.
# The last two need page_records.
tree_files_late=0
power_chip_first=1
early_records=1
records_beside=1
[ "$tree_files_late" = 0 ] || recipe_patch "$recipe/tree-files-late.patch" -p1 --fuzz=0
[ "$power_chip_first" = 0 ] || recipe_patch "$recipe/power-chip-first.patch" -p1 --fuzz=0
[ "$early_records" = 0 ] || recipe_patch "$recipe/early-records.patch" -p1 --fuzz=0
[ "$records_beside" = 0 ] || recipe_patch "$recipe/records-beside.patch" -p1 --fuzz=0
# Add the platform devices while the first core finishes setting up memory.
# Up to 2 ms at the menu (estimate). Check who runs in between in every link.
devices_beside=0
if [ "$devices_beside" = 1 ]; then
    [ "$power_chip_first" = 1 ] && [ "$records_beside" = 1 ] || exit 1
    recipe_patch "$recipe/devices-beside.patch" -p1 --fuzz=0
fi
# Avoid asking every core for pages when the contiguous range is already free.
# Up to 1 ms at the menu (estimate).
free_range=0
[ "$free_range" = 0 ] || recipe_patch "$recipe/free-range.patch" -p1 --fuzz=0
# Test kernels only, with early_marks=1: the entry, the bounce buffer and the page allocator apart.
early_spans=0
[ "$early_spans" = 0 ] || recipe_patch "$recipe/early-spans.patch" -p1 --fuzz=0
# A driver that comes before the pin controller is tried again. Its error line went out on the
# serial port at 115,200 baud, 7 ms of standing still on A in every start. On for build 23
# (docs/LINUX_BEFORE_MENU.md#a-line-on-the-serial-port).
quiet_retry=1
[ "$quiet_retry" = 0 ] || recipe_patch "$recipe/quiet-retry.patch" -p1 --fuzz=0
# Drivers that missed the pin controller are tried again beside the other initcalls, on another
# core, and not after them all while the boot core waits (docs/LINUX_BEFORE_MENU.md#drivers-that-are-tried-twice).
retry_early=1
[ "$retry_early" = 0 ] || recipe_patch "$recipe/retry-early.patch" -p1 --fuzz=0
# Four longer reads of the power chip instead of 24 short ones, while the boot core waits for it
# (docs/LINUX_BEFORE_MENU.md#fewer-questions-to-the-power-chip). It only reads.
power_chip_blocks=1
[ "$power_chip_blocks" = 0 ] || recipe_patch "$recipe/power-chip-blocks.patch" -p1 --fuzz=0
# 45 of the 84 messages to it repeated an acknowledgment. It leaves writes out and adds none
# (docs/LINUX_BEFORE_MENU.md#acknowledged-once). On for build 38. Build 33 had it, on all three units.
power_chip_acks=1
[ "$power_chip_acks" = 0 ] || recipe_patch "$recipe/power-chip-acks.patch" -p1 --fuzz=0
# Six pieces, on for build 23 after complete starts in the emulator, files_later for build 25
# (docs/LINUX_BEFORE_MENU.md#what-a-start-does-with-names and docs/KERNEL_SPECIALIZATION.md#bytes-before-the-menu). Files in /dev are made beside the start,
# not one by one in front of it. Names take fewer steps (needs driver_match and sysfs_activate).
# A driver and a device without a string in common are told apart by one test. Four in ten names in
# /sys are made 100 ms after /init has started, and bird-init waits for them. Atomics and device
# reads come only in the form a Cortex-A53 has. The linker drops what nothing refers to.
nodes_beside=1
start_names=1
driver_bits=1
files_later=1
a53_plain=1
drop_unreached=1
[ "$nodes_beside" = 0 ] || recipe_patch "$recipe/nodes-beside.patch" -p1 --fuzz=0
[ "$start_names" = 0 ] || recipe_patch "$recipe/start-names.patch" -p1 --fuzz=0
[ "$driver_bits" = 0 ] || recipe_patch "$recipe/driver-bits.patch" -p1 --fuzz=0
if [ "$files_later" = 1 ]; then
    [ "$tree_files_late" = 0 ] || { echo "files_later and tree_files_late move the same files" >&2; exit 1; }
    recipe_patch "$recipe/files-later.patch" -p1 --fuzz=0
fi
# The tree's folders come then too, and all of it 20 ms after /init has started: bird-init waited 4 to 7 ms for it in each start.
# About 1 ms at the menu, 6 at applications (estimates). Off until a handheld has tried it.
tree_later=0
if [ "$tree_later" = 1 ]; then
    [ "$files_later" = 1 ]
    recipe_patch "$recipe/tree-later.patch" -p1 --fuzz=0
fi
# The same 20 ms as tree_later, without moving any folders. Off.
# PID 1 still reads files_later before starting any service.
files_sooner=0
if [ "$files_sooner$tree_later" = 10 ]; then
    [ "$files_later" = 1 ]
    recipe_patch "$recipe/files-sooner.patch" -p1 --fuzz=0
fi
# USB, the crypto unit and the temperature sensor are probed as /init begins, and bird-init waits for them as for those files.
# 3 ms at the menu (estimate). Off until a handheld has tried it.
probe_later=0
if [ "$probe_later" = 1 ]; then
    [ "$files_later" = 1 ]
    recipe_patch "$recipe/probe-later.patch" -p1 --fuzz=0
fi
# The log's first tables are 459 KB of zeros in Linux's file. Without them bird-boot unpacks a seventh less: 0.3 ms with the card at
# 3.3 V, up to 0.9 at 1.8 V (E). B starts with these four since 2026-12-28.
log_tables=1
[ "$log_tables" = 0 ] || recipe_patch "$recipe/log-tables.patch" -p1 --fuzz=0
# Before Linux's clock runs. The device tree is unpacked in one walk instead of asking for every tag anew (tree_once),
# a table is sorted at build time, memory records are copied and a buffer isn't cleared (less_early). 7.2 million instructions
# become 4.2, 2.1 ms (E). Needs start_names.
tree_once=1
less_early=1
[ "$tree_once" = 0 ] || recipe_patch "$recipe/tree-once.patch" -p1 --fuzz=0
[ "$less_early" = 0 ] || recipe_patch "$recipe/less-early.patch" -p1 --fuzz=0
# Half of what drivers ask the device tree for is not there. A node knows that at once: about 1 ms (E). Needs tree_once.
absent_names=1
if [ "$absent_names" = 1 ]; then
    [ "$tree_once" = 1 ]
    recipe_patch "$recipe/absent-names.patch" -p1 --fuzz=0
fi
[ "$a53_plain" = 0 ] || recipe_patch "$recipe/a53-plain.patch" -p1 --fuzz=0
[ "$drop_unreached" = 0 ] || recipe_patch "$recipe/drop-unreached.patch" -p1 --fuzz=0
# The card's KERNEL is two halves for two cores (kernel/bird-boot/pair.py), 14% less to read,
# and Linux takes over the core that helped the loader unpack it. On for build 26. 0 goes back to
# zstd, with halves=0 in start.sh. Only a loader whose U-Boot has the item small-kernel can start
# such a build after a fault, so offline.py's LOADERS names no other.
held_core=1
[ "$held_core" = 0 ] || recipe_patch "$recipe/held-core.patch" -p1 --fuzz=0
# Both halves with zstd (kernel/bird-boot/README.md#halves-that-unpack-sooner): 9% more to read, but unpacked in two thirds
# of the time. Only for a card that START has switched to 1.8 V. start.sh follows this switch. On for build 38.
zstd_halves=1
packer=$inputs/boot/brotli.tgz
if [ "$zstd_halves" = 1 ]; then
    [ "$held_core$zstd_registers" = 11 ]
    packer=zstd
fi
# Two kernels were only ever tried with these, and card.py couldn't tell a START for the other kind.
[ "$both_kernels" = 0 ] || [ "$zstd_halves" = 1 ]
# Only FAST and the middle part use the small frames. Even the largest
# whole kernel stays one checked zstd frame for START and U-Boot below.
four_cores=0
if [ "$four_cores" = 1 ]; then
    [ "$both_kernels$kernel_split$middle_part$zstd_halves" = 1111 ]
    packer=frames
fi
# order.py moves single functions, which drop_unreached compiles.
[ "$kernel_split" = 0 ] || [ "$drop_unreached$held_core" = 11 ]
# These drivers probe on the other cores (docs/BOOT_TECHNIQUES.md#drivers-side-by-side). None of them hands out a number a program knows:
# buttons, sound, display, serial ports and USB keep their turn, or their numbers would
# depend on who is first. driver_async_probe= on the command line brings the old order back.
# On for build 20: on A with build 19 from memory the menu came 7 ms and applications 10 ms
# sooner (medians of 8), every device as before. The watchdog's driver stays in line: a trial
# from memory can't try it.
drivers_beside=1
# The graphics chip too. It is card0 and the display card1 whoever comes first (boot-order.patch).
# On for build 25. driver_async_probe= with the list above goes back on any kernel.
graphics_beside=1
# And the serial ports. Their numbers are fixed (uart-number.patch), and with this patch Bluetooth's on the serial bus is too.
# 1 to 2 ms at the menu (estimate). Off until a handheld has tried it.
serial_beside=0
[ "$serial_beside" = 0 ] || recipe_patch "$recipe/serial-beside.patch" -p1 --fuzz=0
# The network's own start, 31 functions without a device, on another core as well. 3 to 4 ms at the menu (estimate).
# Off until a handheld has tried it.
network_beside=0
[ "$network_beside" = 0 ] || recipe_patch "$recipe/network-beside.patch" -p1 --fuzz=0
# And sound and the buttons, with a fixed number for each input. Up to 5 ms at the menu (estimate). Needs retry_early, which has
# the headphone socket wait for its number. TV mode has a second sound card, whose number nothing fixes yet.
# Off until a handheld has tried it.
inputs_beside=0
if [ "$inputs_beside" = 1 ]; then
    [ "$retry_early$hdmi_modules" = 10 ]
    recipe_patch "$recipe/input-numbers.patch" -p1 --fuzz=0
fi
if [ "$drivers_beside" = 1 ]; then
    beside=sun50i-h616-pinctrl,sun6i-dma,armv8-pmu,sun8i-ce,axp20x-adc,sun8i-thermal
    beside+=,sunxi-mmc,panel-mipi,spi_gpio,sun50i-de2-bus,sunxi-de2-clks
    [ "$graphics_beside" = 0 ] || beside+=,panfrost
    [ "$serial_beside" = 0 ] || beside+=,dw-apb-uart
    [ "$inputs_beside" = 0 ] || beside+=,sun4i-codec,gpio-keys,rocknix-singleadc-joypad
    sed -i "s/^static char async_probe_drv_names\[ASYNC_DRV_NAMES_MAX_LEN\];$/static char async_probe_drv_names[ASYNC_DRV_NAMES_MAX_LEN] = \"$beside\";/" \
        drivers/base/dd.c
    grep -q "^static char async_probe_drv_names.*\"$beside\";$" drivers/base/dd.c
fi
# Linux's watchdog driver stops the loader's running watchdog. It comes last, after the wait for
# all other drivers (late_initcall), so one that hangs beside it still restarts the handheld.
wdt=drivers/watchdog/sunxi_wdt.c
sed -i 's/^module_platform_driver(sunxi_wdt_driver);$/static int __init sunxi_wdt_init(void)\n{\n\treturn platform_driver_register(\&sunxi_wdt_driver);\n}\nlate_initcall_sync(sunxi_wdt_init);/' "$wdt"
grep -qx 'late_initcall_sync(sunxi_wdt_init);' "$wdt"
# A new build's one try keeps that watchdog until the build says it is up
# (docs/LOADER_SAFETY.md). The updater arms that try.
trial_watchdog=1
[ "$trial_watchdog" = 0 ] || recipe_patch "$recipe/trial-watchdog.patch" -p1 --fuzz=0
# A core that hangs while a game runs restarts the handheld (docs/HANG_GUARD.md). Off: no
# handheld has tried it. hang_guard_test=1, for that trial only, adds a file that hangs a core.
hang_guard=0
hang_guard_test=0
[ "$hang_guard" = 0 ] || recipe_patch "$recipe/hang-guard.patch" -p1 --fuzz=0
if [ "$hang_guard_test" != 0 ]; then
    [ "$hang_guard" != 0 ]
    echo 'CFLAGS_bird-hang.o += -DBIRD_HANG_TEST' >>kernel/Makefile
fi
joy=drivers/input/joystick
# Keep the v1 manifest name and built-in identity. The independent
# source is reviewed alongside the polling and button consumers.
driver=$joy/rocknix-singleadc-joypad.c
cp "$recipe/h700-gamepad.c" "$driver"
cp "$contract/bird-device-contract.h" "$joy"
echo 'obj-y += rocknix-singleadc-joypad.o' >>"$joy/Makefile"
# The video engine's encoder for clips (docs/CLIPS.md). A module that only the
# recorder loads, so a start and a game without clips never see it.
cp "$recipe/bird-clip-ve.c" "$recipe/bird-clip-ve.h" "$recipe/bird-clip-regs.h" drivers/misc/
echo 'obj-m += bird-clip-ve.o' >>drivers/misc/Makefile
mkdir external-firmware
cp -a vendor/packages/linux-firmware/kernel-firmware/extra-firmware/panels external-firmware/
# Console refresh records, opt-in (dani, 2026-12-22). Each console rate a
# RetroArch core reports can get its own record after the panel's own, never
# preferred, so the menu, the kiosk and fbdev stay at 60 Hz and only a game
# at that rate takes it (bird-refresh.patch, docs/DISPLAY_REFRESH_PROPOSAL.md):
# GB, GBC and GBA (mGBA, Gambatte); SNES (snes9x); Mega Drive and Sega CD
# (Genesis Plus GX); DS, and the PC Engine core's 59.82; 50 Hz PAL (Nestopia,
# PCSX ReARMed, snes9x PAL); PAL Mega Drive. Each record keeps the 26 MHz
# clock and moves only the front porches, so h700-retime.patch switches with
# new totals and the panel on. panel_rates=1 was watched on A at every rate
# (docs/HANDHELD_CHECKS.md B5) and stays off until launch and return are
# measured (B5d). Only the original panel gets records; nobody has watched
# them on the revised one, which lists 60 Hz only.
# panel_rates=2 is the 120 Hz trial (B5c): the original panel also lists 120 Hz,
# so it gets every record at twice the clock too (the same totals, 119.457 Hz
# for GBA, 100.003 for PAL), and h700-reclock.patch runs both clocks from one
# parent rate, so 60 and 120 Hz also switch with the panel on.
original=external-firmware/panels/anbernic,rg34xx-sp-panel.panel
revised=external-firmware/panels/anbernic,rg34xx-sp-v2-panel.panel
[ "$panel_rates" != 2 ] || recipe_patch "$recipe/h700-reclock.patch" -p1 --fuzz=0
if [ "$panel_rates" != 0 ]; then
    for hz in 16777216/280896 21477272/357366 53693175/896040 33513982/560190 50 \
        53203424/1070460; do
        python3 -B "$recipe/panel-timing.py" trial "$original" "$hz" "$original.new"
        mv "$original.new" "$original"
        [ "$panel_rates" = 2 ] || continue
        python3 -B "$recipe/panel-timing.py" trial "$original" "$hz" "$original.new" --index 1 --times 2
        mv "$original.new" "$original"
    done
fi
case $panel_rates in
    0) original_sha=929432ef1971f7332c8bd3cad6837c1bb6d0a8d5f7176e206e1eea554a8b2c09 ;;
    1) original_sha=e5cfba44b0c0d6a0f306b9789e4fd320167d6231bf5cbc42318ced2c20f3a744 ;;
    2) original_sha=57a3bdf925bbe36e17cd2d9d46ee894322974d29a40777a9632bec3b9fd57ab8 ;;
    *) exit 2 ;;
esac
sha256sum -c - <<EOF
$original_sha  $original
3ecd82f153a07ce86097a6cf3326484b235a9d6c5556e5ad56299a490096d3c2  $revised
EOF
# After every other display patch: it adds to the same files.
[ "$tv_out" = 0 ] || recipe_patch "$recipe/h700-tv.patch" -p1 --fuzz=0
if [ "$prepare_only" = 1 ]; then
    echo "Kernel source preparation passed (panel_rates=$panel_rates panel_light=$panel_light panel_early=$panel_early tv_out=$tv_out)"
    exit 0
fi
# Layout trial: all early userspace goes into the external archive.
cp /integration/trim/expected/tier1-none.config .config
scripts/config --set-str INITRAMFS_SOURCE "" --disable KEYBOARD_ADC --undefine INPUT_POLLDEV
# Controllers this board does not have, and initramfs formats we never pack.
# The external archive is gzip. Keep both RG34XX-SP panel revisions.
absent='RD_BZIP2 RD_LZMA RD_XZ RD_LZO RD_LZ4 RD_ZSTD MMC_ARMMMCI USB_SNP_UDC_PLAT USB_BDC_UDC
    PL330_DMA PL320_MBOX ARM_PL172_MPMC ARM_MHU ARM_MHU_V2 ARM_SCPI_PROTOCOL
    ARM_CORESIGHT_PMU_ARCH_SYSTEM_PMU PINCTRL_SINGLE IOMMU_IO_PGTABLE_DART'
# Accounting nobody reads here. bird-init and bird-scope use cgroup2 only to
# find, freeze and kill processes and never enable a controller, yet every
# page fault, file write and context switch paid for these. Nothing maps huge
# pages from hugetlbfs, shares pages through KSM, or adds and retires RAM.
# docs/IDLE_MEMORY.md has the measurements.
absent+=' MEMCG BLK_CGROUP CGROUP_HUGETLB CGROUP_PIDS CGROUP_PERF CGROUP_CPUACCT PSI TASKSTATS
    HUGETLBFS KSM MEMORY_HOTPLUG MEMORY_FAILURE BLK_DEV_INTEGRITY PAGE_POOL_STATS'
# bird-init does not use autofs or cgroup BPF. libudev's handle path may
# still be used during hotplug; Q6 tracks when FHANDLE is safe to remove.
absent+=' AUTOFS_FS CGROUP_BPF'
# The first packet filter of a boot makes the BPF compiler set
# aside 2 MB for its output. The interpreter runs these few small filters.
absent+=' BPF_JIT'
# The card keeps mq-deadline, the default for one hardware queue. Nothing
# selects another scheduler.
absent+=' MQ_IOSCHED_KYBER IOSCHED_BFQ'
# Unpack SYSTEM straight into the page cache. The upstream default sends every
# page fault through one shared buffer and holds it during the card read, so
# programs starting together waited for each other (docs/SD_CARD.md).
absent+=' SQUASHFS_FILE_CACHE SQUASHFS_COMPILE_DECOMP_SINGLE'
# Normal boot-audit cuts (review candidate; see BOOT_AUDIT_DEPENDENCIES.md).
# Remaining isolated groups stay opt-in so each change can be attributed.
absent+=' COMMON_CLK_VC3 COMMON_CLK_VC5'
absent+=' KEYBOARD_GPIO_POLLED JOYSTICK_ADC'
absent+=' PLATFORM_MHU'
absent+=' ARM_SUN8I_A33_MBUS_DEVFREQ'
boot_cut_group=none
case "$boot_cut_group" in
    none) ;;
    sdam) absent+=' NVMEM_SPMI_SDAM' ;;
    mdio) absent+=' MDIO_SUN4I' ;;
    thermal) absent+=' THERMAL_MMIO' ;;
    devfreq-event) absent+=' PM_DEVFREQ_EVENT' ;;
    devfreq-passive) absent+=' DEVFREQ_GOV_PASSIVE' ;;
    *) echo "unknown boot cut group: $boot_cut_group" >&2; exit 2 ;;
esac
for option in $absent; do scripts/config --disable "$option"; done
scripts/config --enable SQUASHFS_FILE_DIRECT --enable SQUASHFS_COMPILE_DECOMP_MULTI
scripts/config --set-str EXTRA_FIRMWARE \
    "panels/anbernic,rg34xx-sp-panel.panel panels/anbernic,rg34xx-sp-v2-panel.panel"
# Another handheld, chosen at build time (devices/README.md). Its screen's commands go in beside ours.
case ${BIRD_DEVICE:-} in
    '') ;;
    rg35xxsp)
        # The same file as START (kernel/uboot-fast/panel/files.py).
        echo '2251794f1454376faac2c50438a517c1ef76501509b6f4d505a2c5d64bcf6e4f  external-firmware/panels/anbernic,rg35xx-sp-v2-panel.panel' | sha256sum -c -
        scripts/config --set-str EXTRA_FIRMWARE \
            "$(scripts/config --state EXTRA_FIRMWARE) panels/anbernic,rg35xx-sp-v2-panel.panel" ;;
    rg35xxh)
        # Which of the two its screen is has to be read from a unit, so both go in.
        printf '%s\n' '9aaee6fe776a45cc83596bc8df76184c2f3fba8be1b551b2b8224b5bc347afaa  external-firmware/panels/anbernic,rg35xx-plus-panel.panel' \
            'f7d3f0cd98be93c95e2af2361f8f309871ae6aea4f9374c1843ac1ca35a7f699  external-firmware/panels/anbernic,rg35xx-plus-rev6-panel.panel' | sha256sum -c -
        scripts/config --set-str EXTRA_FIRMWARE \
            "$(scripts/config --state EXTRA_FIRMWARE) panels/anbernic,rg35xx-plus-panel.panel panels/anbernic,rg35xx-plus-rev6-panel.panel" ;;
    rgcubexx)
        echo 'c8f38b80281e3d90dc68a6bd2c92ccc235e85c3cb4c2ef6db8606b7cf37658d7  external-firmware/panels/anbernic,rgcubexx-panel.panel' | sha256sum -c -
        scripts/config --set-str EXTRA_FIRMWARE \
            "$(scripts/config --state EXTRA_FIRMWARE) panels/anbernic,rgcubexx-panel.panel" ;;
    rg28xx)
        echo '178895af5eb14e3cd0ddfbc18d86278d30376f3a535a5bab96e06bf5658f7248  external-firmware/panels/anbernic,rg28xx-panel.panel' | sha256sum -c -
        scripts/config --set-str EXTRA_FIRMWARE \
            "$(scripts/config --state EXTRA_FIRMWARE) panels/anbernic,rg28xx-panel.panel" ;;
    *) echo "unknown device: $BIRD_DEVICE" >&2; exit 2 ;;
esac
# Most of early memory setup is one record for each RAM page. Let a kernel
# thread finish them beside the rest of the boot.
[ "$trial_watchdog" = 0 ] || scripts/config --set-val WATCHDOG_OPEN_TIMEOUT 90
[ "$hang_guard" = 0 ] || scripts/config --enable SOFTLOCKUP_DETECTOR --disable SOFTLOCKUP_DETECTOR_INTR_STORM \
    --set-val BOOTPARAM_SOFTLOCKUP_PANIC 0 --enable HARDLOCKUP_DETECTOR --enable HARDLOCKUP_DETECTOR_PREFER_BUDDY \
    --disable BOOTPARAM_HARDLOCKUP_PANIC --disable DETECT_HUNG_TASK
scripts/config --enable DEFERRED_STRUCT_PAGE_INIT
# Keep the kernel's last words across a restart. The RAM backend is a module
# that the deferred device replay loads, never on the way to the menu.
scripts/config --module PSTORE_RAM --enable PSTORE_CONSOLE
# BlueZ hands Bluetooth Low Energy controllers to games through this. Only
# bird-bluetooth loads it, when Bluetooth is switched on.
scripts/config --module UHID
# Nothing loads the module yet: console.sh blacklists it, so no start pays for it.
if [ "$video_decoder" = 1 ]; then
    scripts/config --module MEDIA_SUPPORT --enable MEDIA_SUPPORT_FILTER \
        --enable MEDIA_PLATFORM_SUPPORT --enable MEDIA_PLATFORM_DRIVERS \
        --enable V4L_MEM2MEM_DRIVERS --enable STAGING --enable STAGING_MEDIA \
        --enable VIDEO_SUNXI --module VIDEO_SUNXI_CEDRUS
fi
# The kernel's own names and the exports no module of this build uses: about 0.5
# of 5.9 MB that every start reads before the menu. Crash logs then hold
# addresses, and kernel-names.py puts the names back from the lists that this
# build keeps beside its Image. BUG and WARN lose their file and line the same way. MODVERSIONS
# stays: a kernel tried from memory must not load modules that don't fit it.
# Modules from outside, which start those trials, name what they need in kept-symbols.txt.
# On for build 23 (docs/KERNEL_SPECIALIZATION.md#names-and-unused-exports).
nameless=1
if [ "$nameless" = 1 ]; then
    absent+=' KALLSYMS DEBUG_BUGVERBOSE'
    for option in KALLSYMS DEBUG_BUGVERBOSE; do scripts/config --disable "$option"; done
    sed 's/[[:space:]]*#.*//; /^$/d' "$recipe/kept-symbols.txt" >bird-kept-symbols
    scripts/config --enable TRIM_UNUSED_KSYMS --set-str UNUSED_KSYMS_WHITELIST bird-kept-symbols
fi
# Two doors into the kernel that nothing on the card uses: programs for the kernel's
# own machine (bpf) and io_uring. Packet and seccomp filters stay. About 0.3 MB of the
# packed Image. On for build 23
# (docs/KERNEL_SPECIALIZATION.md#rarely-run-parts-for-size).
unused_calls_off=1
if [ "$unused_calls_off" = 1 ]; then
    absent+=' BPF_SYSCALL IO_URING'
    for option in BPF_SYSCALL IO_URING; do scripts/config --disable "$option"; done
fi
# Random numbers from the H700's own generator, ready before PID 1 starts
# (docs/KERNEL_SPECIALIZATION.md#random-numbers-before-pid-1).
trng=1
if [ "$trng" = 1 ]; then
    for option in CRYPTO_DEV_SUN8I_CE CRYPTO_DEV_SUN8I_CE_TRNG; do scripts/config --enable "$option"; done
fi
# No start needs them: the panel's tree switches HDMI off, and only bird-tv turns it on.
if [ "$hdmi_modules" = 1 ]; then
    absent+=' CEC_GPIO CEC_CORE DRM_DW_HDMI_AHB_AUDIO DRM_DW_HDMI_GP_AUDIO'
    for option in CEC_GPIO DRM_DW_HDMI_AHB_AUDIO DRM_DW_HDMI_GP_AUDIO; do scripts/config --disable "$option"; done
    for option in DRM_SUN8I_DW_HDMI DRM_DW_HDMI DRM_DW_HDMI_I2S_AUDIO SND_SOC_HDMI_CODEC; do
        scripts/config --module "$option"
    done
fi
if [ "$tv_out" = 1 ]; then
    for option in DRM_SUN4I_BIRD_TV SND_SUN50I_H616_AHUB_HDMI SND_SIMPLE_CARD; do scripts/config --module "$option"; done
fi
# Three-level page tables, one step less on a deep TLB miss and two pages less
# for each process. Off until B has played on it
# (docs/KERNEL_SPECIALIZATION.md#three-level-page-tables).
va39=0
make olddefconfig
if [ "$va39" = 1 ]; then
    cp .config .config.va48
    scripts/kconfig/merge_config.sh -m .config /integration/trim/bird-va39.config
    make olddefconfig
    scripts/diffconfig .config.va48 .config | sed 's/^ //; s/ -> / /; s/ /\t/g' |
        diff <(grep -v '^#' /integration/trim/expected/va39.tsv) -
fi
# Without support for processor features the Cortex-A53 does not have. Pointer
# authentication alone puts two instructions that do nothing into almost every
# function. On for build 23
# (docs/CORTEX_A53.md#a-kernel-for-this-processor-only).
only_a53=1
if [ "$only_a53" = 1 ]; then
    cp .config .config.any
    scripts/kconfig/merge_config.sh -m .config /integration/trim/bird-only-a53.config
    make olddefconfig
    scripts/diffconfig .config.any .config | sed -E 's/^-([^ ]+) (.*)/\1 \2 -> gone/; s/^ //; s/ -> / /; s/ /\t/g' | LC_ALL=C sort |
        diff <(grep -v '^#' /integration/trim/expected/only-a53.tsv) -
fi
# Parts nobody uses before the menu come as modules, when first asked for. Off, see
# docs/KERNEL_SPECIALIZATION.md#bytes-before-the-menu.
on_demand=0
if [ "$on_demand" = 1 ]; then
    cp .config .config.before
    scripts/kconfig/merge_config.sh -m .config /integration/trim/bird-on-demand.config
    make olddefconfig
    scripts/diffconfig .config.before .config | sed -E 's/^-([^ ]+) (.*)/\1 \2 -> gone/; s/^ //; s/ -> / /; s/ /\t/g' | LC_ALL=C sort |
        diff <(grep -v '^#' /integration/trim/expected/on-demand.tsv) -
fi
# Parts that nothing on this handheld can use: hardware the board doesn't have and doors no program opens. See
# docs/KERNEL_SPECIALIZATION.md#bytes-before-the-menu. The address translator's driver stays, though no device is behind it:
# the display's reads pass through that block, and without a driver Linux may switch its clock off.
unused_parts_off=1
if [ "$unused_parts_off" = 1 ]; then
    cp .config .config.before
    scripts/kconfig/merge_config.sh -m .config /integration/trim/bird-unused.config
    make olddefconfig
    if grep -E "^($(sed -n 's/^# \(CONFIG_[A-Z0-9_]*\) is not set$/\1/p' /integration/trim/bird-unused.config | paste -sd'|'))=" .config; then
        exit 1
    fi
    # Nothing else may go with them. on_demand has taken some already, so only names count.
    scripts/diffconfig .config.before .config | sed -E 's/^[-+ ]([^ ]+) .*/\1/' | LC_ALL=C sort |
        LC_ALL=C comm -23 - <(grep -v '^#' /integration/trim/expected/unused-parts.txt) >.config.other
    [ ! -s .config.other ] || { cat .config.other; exit 1; } >&2
fi
[ "$a53_plain" = 0 ] || scripts/config --enable ARM64_CORTEX_A53_CAPS
[ "$drop_unreached" = 0 ] || scripts/config --enable LD_DEAD_CODE_DATA_ELIMINATION
if [ "$a53_plain$drop_unreached" != 00 ]; then
    make olddefconfig
    [ "$a53_plain" = 0 ] || grep -qx CONFIG_ARM64_CORTEX_A53_CAPS=y .config
    [ "$drop_unreached" = 0 ] || grep -qx CONFIG_LD_DEAD_CODE_DATA_ELIMINATION=y .config
fi
# The same settings give the same bytes. The last one says that the compiler has its own libc, as the pinned one does.
for option in RUSTC_VERSION=0 PAHOLE_VERSION=0 CC_CAN_LINK=y; do
    grep -qx "CONFIG_$option" .config || { echo "CONFIG_$option is missing: this computer's tools got into Linux's settings" >&2; exit 1; }
done
grep -qx CONFIG_DEFERRED_STRUCT_PAGE_INIT=y .config
grep -qx CONFIG_PSTORE_RAM=m .config
grep -qx CONFIG_UHID=m .config
[ "$video_decoder" = 0 ] || grep -qx CONFIG_VIDEO_SUNXI_CEDRUS=m .config
if [ "$trial_watchdog" != 0 ]; then
    grep -qx CONFIG_WATCHDOG_OPEN_TIMEOUT=90 .config
    # The build has to be able to stop it, and to write the clock chip's word, whose
    # page a driver owns.
    grep -qx CONFIG_WATCHDOG_HANDLE_BOOT_ENABLED=y .config
    grep -qx CONFIG_DEVMEM=y .config
    for option in WATCHDOG_NOWAYOUT IO_STRICT_DEVMEM; do
        if grep -x "CONFIG_$option=y" .config; then exit 1; fi
    done
fi
if [ "$hang_guard" != 0 ]; then
    grep -qx CONFIG_SOFTLOCKUP_DETECTOR=y .config
    grep -qx CONFIG_HARDLOCKUP_DETECTOR_BUDDY=y .config
    if grep -Ex 'CONFIG_(SOFTLOCKUP_DETECTOR_INTR_STORM|BOOTPARAM_HARDLOCKUP_PANIC|DETECT_HUNG_TASK)=y' .config; then exit 1; fi
fi
grep -qx CONFIG_PSTORE_CONSOLE=y .config
# cgroup2 itself owns cgroup.freeze and cgroup.kill. Emulators may still ask
# for transparent huge pages.
for option in CGROUPS FHANDLE TRANSPARENT_HUGEPAGE LRU_GEN \
    MQ_IOSCHED_DEADLINE SQUASHFS_FILE_DIRECT SQUASHFS_COMPILE_DECOMP_MULTI; do
    grep -qx "CONFIG_$option=y" .config
done
for option in KEYBOARD_ADC INPUT_POLLDEV $absent; do
    ! grep -q "^CONFIG_$option=" .config || { echo "$option is still enabled" >&2; exit 1; }
done
[ "$trng" = 0 ] || grep -qx CONFIG_CRYPTO_DEV_SUN8I_CE_TRNG=y .config
if [ "$hdmi_modules" = 1 ]; then
    for option in DRM_DISPLAY_HELPER DRM_SUN8I_DW_HDMI DRM_DW_HDMI DRM_DW_HDMI_I2S_AUDIO SND_SOC_HDMI_CODEC; do
        grep -qx "CONFIG_$option=m" .config
    done
fi
if [ "$tv_out" = 1 ]; then
    for option in DRM_SUN4I_BIRD_TV SND_SUN50I_H616_AHUB_HDMI SND_SIMPLE_CARD; do grep -qx "CONFIG_$option=m" .config; done
fi
if [ "$nameless" = 1 ]; then
    grep -qx CONFIG_TRIM_UNUSED_KSYMS=y .config
    grep -qx 'CONFIG_UNUSED_KSYMS_WHITELIST="bird-kept-symbols"' .config
fi
# Bug checkers are for the guest (tools/cloud/debug-kernel). Each of them slows
# every start and every frame, so none may reach a kernel that ships.
checkers='KASAN|KCSAN|KMSAN|UBSAN|KFENCE|LOCKDEP|PROVE_LOCKING|LOCK_STAT|DEBUG_ATOMIC_SLEEP|DEBUG_SPINLOCK'
checkers+='|DEBUG_MUTEXES|DEBUG_LIST|DEBUG_SG|DEBUG_OBJECTS|DEBUG_PAGEALLOC|DEBUG_KMEMLEAK|DMA_API_DEBUG|SLUB_DEBUG_ON'
if grep -E "^CONFIG_($checkers)=" .config >&2; then
    echo "a bug checker is on in the release kernel" >&2
    exit 1
fi
cp .config "$out/config"
dt=allwinner/sun50i-h700-anbernic-rg34xx-sp.dtb
# The revised panel's tree. A card carries it when PANEL2 in card.py is 1.
revised=allwinner/sun50i-h700-anbernic-rg34xx-sp-v2-panel.dtb
# The RG SP's. Only a trial card carries it, when PANEL2 is 2.
sister=allwinner/sun50i-h700-bird-rg-sp.dtb
cp "$recipe/$(basename "$sister" .dtb).dts" arch/arm64/boot/dts/allwinner/
make -j4 DTC_FLAGS=-@ "$dt" "$revised" "$sister"
sha256sum -c - <<EOF
f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31  arch/arm64/boot/dts/$dt
4920d5051d5d139d33cb655bdaeae24071a32889302dd7f539a8938cb0cdde91  arch/arm64/boot/dts/$revised
a6660c4793e3451e96aa99c615c34c5782938af1388fcda316295126a721e6c1  arch/arm64/boot/dts/$sister
EOF
# Reserve the crash log window (docs/CRASH_LOG.md) and keep the DRAM supply
# the loader chose for this unit's RAM (docs/LPDDR3.md).
# UART1 gets the pull-ups Bluetooth needs (docs/BLUETOOTH.md). The CPU slows
# at its passive trips before the critical one (docs/GAMING_THERMAL_PROPOSAL.md)
# and gets the voltages its maker gives this chip (docs/GAMING_STACK.md).
overlays="crashlog vdd-dram uart1-pull cpu-cooling cpu-volts"
[ "$video_decoder" = 0 ] || overlays="$overlays h700-video"
blobs=
for overlay in $overlays; do
    scripts/dtc/dtc -q -@ -I dts -O dtb -o "/tmp/$overlay.dtbo" "/recipe/$overlay.dtso"
    blobs="$blobs /tmp/$overlay.dtbo"
done
for tree in "$dt" "$revised" "$sister"; do
    scripts/dtc/fdtoverlay -i "arch/arm64/boot/dts/$tree" -o "$out/${tree##*/}" $blobs
done
if [ "$video_decoder" = 0 ]; then
    tree_sha=85892a40d9be4ba8e21f6a854405998468728dc5ea3a0c4499530713b2eac79d
    revised_sha=b318ffaa4ffe0540e1ced431f9c1cb64c2c86bbb46415d7791989b7eb21f43a9
else
    tree_sha=c533c6dca33ab8ed4494e0545ee75a9d56d9ed055d80ddc9b7bfe0110f4a70dc
    revised_sha=bd262c657f807b27d2f4c3d1ab2454792a62186cedc4f46c756839509d6112ab
fi
echo "$tree_sha  $out/${dt##*/}" | sha256sum -c -
echo "$revised_sha  $out/${revised##*/}" | sha256sum -c -
case ${BIRD_DEVICE:-} in
    rg35xxsp) other=allwinner/sun50i-h700-anbernic-rg35xx-sp-v2-panel.dtb ;;
    rg35xxh) other=allwinner/sun50i-h700-anbernic-rg35xx-h.dtb ;;
    rgcubexx) other=allwinner/sun50i-h700-anbernic-rgcubexx.dtb ;;
    rg28xx) other=allwinner/sun50i-h700-anbernic-rg28xx.dtb ;;
    *) other= ;;
esac
if [ -n "$other" ]; then
    make -j4 DTC_FLAGS=-@ "$other"
    scripts/dtc/fdtoverlay -i "arch/arm64/boot/dts/$other" -o "$out/${other##*/}" $blobs
fi
pad_tree=$dt
if [ "${BIRD_DEVICE:-}" = rg35xxsp ]; then
    pad_tree=$other
fi
scripts/dtc/dtc -q -I dtb -O dts "$out/${pad_tree##*/}" |
    python3 -B /recipe/h700-pad.py --check-board /contract/bird-device-contract.h
make -j4 DTC_FLAGS=-@ Image modules
# Equal-priority clock callbacks run in registration order. Inspect the
# linked probe too, since the virtual machine has no H700 clock controller.
order=$("${CROSS_COMPILE}objdump" --disassemble=sun50i_h616_ccu_probe vmlinux |
    sed -n 's/.*<ccu_\(pll\|mux\)_notifier_register>$/\1/p' | paste -sd ' ' -)
test "$order" = 'pll mux pll mux' || { echo "check H616 notifier order ($order)" >&2; exit 1; }
if [ "$drop_unreached" = 1 ]; then
    # The same last link once more, to name what the linker left out: functions, constants and variables may go.
    # A table that Linux finds by its place may not, whichever linker this is (docs/KERNEL_SPECIALIZATION.md).
    flags=$(sed -n 's/^savedcmd_vmlinux.unstripped := [^"]*"[^"]*" "\([^"]*\)" "\([^"]*--gc-sections[^"]*\)" .*/\1 \2/p' .vmlinux.unstripped.cmd)
    test -n "$flags"
    # shellcheck disable=SC2086
    "${CROSS_COMPILE}ld" $flags --print-gc-sections --script=arch/arm64/kernel/vmlinux.lds -o "$checks/vmlinux.again" \
        --whole-archive vmlinux.a .vmlinux.export.o init/version-timestamp.o --no-whole-archive \
        --start-group arch/arm64/lib/lib.a lib/lib.a --end-group 2>"$checks/unreached"
    unlink "$checks/vmlinux.again"
    sed -n "s/.*removing unused section '\([^']*\)' in file .*/\1/p" "$checks/unreached" | sort | uniq -c |
        awk '{n += $1}
            $2 ~ /^\.(init\.)?(text|rodata|data|bss)(\.[^.].*)?$/ || $2 ~ /^\.(exit|noinstr|ref|cpuidle)\.text$/ {next}
            # kernel-split.patch puts the exit code of each file in its own section.
            $2 ~ /^\.exit\.text\.[^.]/ {next}
            $2 ~ /^\.(comment|export_symbol|exitcall\.exit|discard\..*|data\.\.(once|read_mostly|ro_after_init))$/ {next}
            {print "the linker dropped " $2 ", which nothing names"; bad = 1}
            END {print n + 0 " sections left out"; exit bad || n < 1000}' >&2
fi
cp arch/arm64/boot/Image System.map Module.symvers "$out/"
# Modules from outside this build, which start trials from memory, still have to load.
sed 's/[[:space:]]*#.*//; /^$/d' "$recipe/kept-symbols.txt" |
    awk 'NR == FNR {has[$2] = 1; next} !($1 in has) {print "the kernel lacks " $1 " from kept-symbols.txt"; bad = 1}
        {n++} END {exit bad || !n}' Module.symvers - >&2
if [ "$only_a53" = 1 ]; then
    # Poly1305 for WireGuard has one pair written by hand. It does nothing on this processor.
    for file in vmlinux $(find . -name '*.ko' ! -name libpoly1305.ko); do
        signed=$("${CROSS_COMPILE}objdump" -d "$file" | grep -cE '\b(paciasp|autiasp)\b' || true)
        test "$signed" = 0 || { echo "$file still signs return addresses" >&2; exit 1; }
    done
fi
make INSTALL_MOD_PATH="$out" INSTALL_MOD_STRIP=1 modules_install
cp "$driver" "$out/"
cp "$out/lib/modules/7.0.11/modules.builtin" "$out/"
grep -Fxq kernel/drivers/input/joystick/rocknix-singleadc-joypad.ko "$out/modules.builtin"
# bird-early.sh writes the backlight without waiting for its driver.
grep -Fxq kernel/drivers/video/backlight/pwm_bl.ko "$out/modules.builtin"
unlink "$out/lib/modules/7.0.11/build"
# A zstd frame is 42 ms of reading less per MB, and the loader decodes it while
# it reads. The check adds the frame's checksum, which the loader verifies. With
# held_core the card's KERNEL is smaller still, and this frame is only compared
# with it. The LZ4 frame stays for the guest's test firmware.
/work/root/host/bin/lz4 -9 -T1 "$out/Image" "$out/Image.lz4"
zstd=/work/root/host/bin/zstd
[ -x "$zstd" ] || zstd=$(command -v zstd)
"$zstd" --version
"$zstd" -q -19 -T1 --check "$out/Image" -o "$out/Image.zst"
"$zstd" -q -t "$out/Image.zst"
test "$(stat -c %s "$out/Image.zst")" -lt "$(stat -c %s "$out/Image.lz4")"
# What turns the addresses of a crash log back into names. release.sh keeps it beside the signed build.
mkdir "$out/names"
cp System.map "$out/names/"
python3 -B "$recipe/kernel-names.py" --modules "$out/lib/modules/7.0.11" >"$out/names/modules.map"
if [ "$kernel_split" = 1 ]; then
    # The same objects linked once more, late code last. Check its patch sites before packing. Image stays
    # whole, for the guests. The addresses of a crash log are those of the card's kernel.
    # zstd alone: beside it lies a pkg-config for the handheld's libraries, and a program that the
    # kernel builds for this computer (extract-cert) would be linked with those.
    mkdir "$checks/zstd-only" "$checks/pyelftools"
    ln -s "$zstd" "$checks/zstd-only/zstd"
    export PATH="$checks/zstd-only:$PATH"
    tar -xzf "$inputs/boot/pyelftools.tgz" -C "$checks/pyelftools" --strip-components=1
    export PYTHONPATH="$checks/pyelftools"
    middle_flags=()
    if [ "$middle_part" = 1 ]; then middle_flags+=("--middle=$middle_room"); fi
    if [ "$middle_tables" = 1 ]; then middle_flags+=(--middle-tables); fi
    if [ "$onward_order" = 1 ]; then middle_flags+=(--onward); fi
    python3 -B /tools/kernel-split/order.py "${middle_flags[@]}" . "$checks/ordered" timed
    python3 -B /tools/kernel-split/audit-settled.py "$checks/ordered/timed/vmlinux"
    second=()
    if [ "$archive_in_two" = 1 ]; then
        second=(--second /work/boot/early/base.cpio.gz)
        # What updates.py goes by: which early archive the late code brings.
        sha256sum </work/boot/early/base.cpio.gz | cut -d' ' -f1 >"$out/names/second-archive"
    fi
    python3 -B /tools/kernel-split/split.py ${second[@]+"${second[@]}"} --halves "$packer" "$checks/ordered/timed" "$checks/split"
    "${CROSS_COMPILE}nm" -n "$checks/ordered/timed/vmlinux" | sed -f scripts/mksysmap >"$out/names/System.map"
    # updates.py puts late-code behind a finished early archive.
    cp "$checks/split/KERNEL" "$checks/split/late-code" "$out/names/"
    [ "$middle_part" = 0 ] || cp "$checks/split/middle" "$out/names/"
fi
if [ "$both_kernels" = 1 ]; then
    # Linked once more, whole, with the archive's second part inside, because no late code brings that here. A list of our own takes the
    # place of Linux's, which makes /dev/console, so that one comes first. What the split link reads is put back afterwards.
    mv "$out/names/KERNEL" "$out/names/FAST"
    mkdir "$checks/plain"
    cp -p vmlinux System.map arch/arm64/boot/Image usr/initramfs_data.o usr/initramfs_inc_data "$checks/plain/"
    mv Module.symvers "$checks/plain/"
    usr/gen_init_cpio -t "$SOURCE_DATE_EPOCH" usr/default_cpio_list >"$checks/inside.cpio"
    gzip -dc /work/boot/early/base.cpio.gz >>"$checks/inside.cpio"
    make -j4 DTC_FLAGS=-@ CONFIG_INITRAMFS_SOURCE="$checks/inside.cpio" Image
    cmp usr/initramfs_inc_data "$checks/inside.cpio"
    # The same objects, so SYSTEM's modules fit both: what each may use, and in which form, is the same list, made anew.
    cmp Module.symvers "$checks/plain/Module.symvers"
    # One frame with a checksum, which U-Boot and START both read. Not Brotli: START would need another decoder for it.
    "$zstd" -q -19 -T1 --check arch/arm64/boot/Image -o "$out/names/KERNEL"
    "$zstd" -q -t "$out/names/KERNEL"
    cp System.map "$out/names/System.map.whole"
    cp -p "$checks/plain/vmlinux" "$checks/plain/System.map" .
    cp -p "$checks/plain/Image" arch/arm64/boot/
    cp -p "$checks/plain/initramfs_data.o" "$checks/plain/initramfs_inc_data" usr/
fi
if [ "$devices_beside" = 1 ]; then
    python3 -B "$recipe/devices-beside.py" System.map "$out/names/"System.map*
fi
cd "$out"
# The card's file lies with its own names: build.sh hands that folder on as a whole.
if [ "$held_core" = 0 ]; then
    cp Image.zst names/KERNEL
elif [ "$kernel_split" = 0 ]; then
    PATH="$(dirname "$zstd"):$PATH" python3 -B /kernel/bird-boot/pair.py "$packer" Image names/KERNEL
fi
fast=KERNEL
[ "$both_kernels" = 0 ] || fast=FAST
[ "$held_core" = 0 ] || test "$(stat -c %s "names/$fast")" -lt "$(stat -c %s Image.zst)"
(cd names && sha256sum $(printf '%s\n' KERNEL "$fast" | sort -u) >KERNEL.sha256)
sha256sum Image Image.lz4 Image.zst *.dtb config
