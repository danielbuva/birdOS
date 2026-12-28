#!/bin/bash
# A kernel with bug checkers, for the emulated board only.
#
#     tools/cloud/debug-kernel/build.sh PREPARED OUT asan|kcsan|locks [plant]
#
# PREPARED is the source tree that `tools/system/kernel.sh --prepare-only`
# leaves in WORK/boot/kernel: the release's source and patches. OUT becomes a
# copy of it, configured as the release is and then given the checkers.
# `plant` adds bugs on purpose (plant.c). CROSS_COMPILE and JOBS may be set.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
repo=$here/../../..
[ $# -ge 3 ] && [[ $3 == asan || $3 == kcsan || $3 == locks ]] || { sed -n 2,11p "$0" >&2; exit 2; }
prepared=$(cd "$1" && pwd -P)
out=$2
export ARCH=arm64 CROSS_COMPILE=${CROSS_COMPILE:-aarch64-linux-gnu-}
[ ! -e "$out" ] || { echo "$out exists" >&2; exit 1; }
cp -a "$prepared" "$out"
out=$(cd "$out" && pwd -P)
config=$(mktemp -d)
trap 'rm -rf "$config"' EXIT
cd "$out"
# The release's configuration, by the recipe's own lines.
{
    echo 'set -euo pipefail'
    printf 'recipe=%q integration=%q contract=%q out=%q\n' \
        "$repo/tools/system" "$repo/kernel/rocknix" "$repo/launcher" "$config"
    # Its switches stand further up.
    sed -n 's/^\(hdmi_modules\|tv_out\|video_decoder\|trial_watchdog\|a53_plain\|hang_guard\)=\([01]\)$/\1=\2/p' "$repo/tools/system/kernel.sh"
    # The linker may not drop what a checker looks for by its place.
    echo drop_unreached=0
    sed -n '/^cp \/integration\/trim\/expected\/tier1-none.config/,/^cp .config "\$out\/config"/p' \
        "$repo/tools/system/kernel.sh" |
        # A checker's report needs the function names.
        sed 's,/integration/,$integration/,g; s,/recipe/,$recipe/,g; s/^nameless=1$/nameless=0/'
} >"$config/release.sh"
bash "$config/release.sh" >/dev/null
scripts/kconfig/merge_config.sh -m .config "$here/$3.config" >/dev/null
make -s olddefconfig
for option in $(sed -n 's/^\(CONFIG_[A-Z0-9_]*\)=y$/\1/p' "$here/$3.config"); do
    grep -qx "$option=y" .config || { echo "$option did not stay on" >&2; exit 1; }
done
# The clock code tries its lock before it waits for it, so a caller that may not sleep
# is reported only while another program holds that lock. Report it every time.
sed -i '/^static void clk_prepare_lock(void)$/{n;s/^{$/{\n\tmight_sleep();/}' drivers/clk/clk.c
[ "$(grep -A2 '^static void clk_prepare_lock(void)$' drivers/clk/clk.c | tail -1)" = $'\tmight_sleep();' ]
if [ "${4:-}" = plant ]; then
    cp "$here/plant.c" drivers/misc/bird-plant.c
    echo 'obj-y += bird-plant.o' >>drivers/misc/Makefile
fi
make -j"${JOBS:-4}" DTC_FLAGS=-@ Image
dt=allwinner/sun50i-h700-anbernic-rg34xx-sp.dtb
make -s DTC_FLAGS=-@ "$dt"
# With the overlays the release adds.
overlays=()
for overlay in crashlog vdd-dram uart1-pull cpu-cooling cpu-volts; do
    scripts/dtc/dtc -q -@ -I dts -O dtb -o "$config/$overlay.dtbo" "$repo/tools/system/$overlay.dtso"
    overlays+=("$config/$overlay.dtbo")
done
scripts/dtc/fdtoverlay -i "arch/arm64/boot/dts/$dt" -o board.dtb "${overlays[@]}"
echo "Built $out/arch/arm64/boot/Image and $out/board.dtb"
