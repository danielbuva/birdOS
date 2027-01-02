#!/bin/bash
# Runs under Buildroot fakeroot on the disposable squashfs staging tree.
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
# Shared production and audit source preparation; called in the target tree.
console_script_hashes() {
    cat <<'EOF'
dfad070cd8c9b3cff3064354241b6901b9aa144c429439a63a1a5f63a398e8fd  usr/bin/setsettings.sh
e259844cb4f70f615fd96530380a602bf52dca64c9ce3447879439b4069f0fce  etc/profile.d/001-functions
EOF
}
# The same generated model literal that native bird-run uses. Resolve the
# selected contract at build time, without a runtime device-name lookup.
console_quirk_device() {
    local contract=$1 model
    model=$(sed -n 's/^#define BIRD_DEVICE_MODEL "\([A-Za-z0-9 -]*\)"$/\1/p' "$contract")
    [[ $model == Anbernic\ * && $model != *$'\n'* ]] || return 1
    printf "export QUIRK_DEVICE='%s'\n" "$model" >etc/profile.d/002-autostart
}
console_prepare_scripts() {
    local recipe=$1 runner=$2 contract=$3
    console_quirk_device "$contract"
    sed -i -e '/^function wait_lock()/,/^}/d' -e '/^function del_setting()/,/^}/d' \
        -e '/^function sort_settings()/,/^}/d' -e '/^function set_setting()/,/^}/d' etc/profile.d/001-functions
    # In the upstream title-aware lookup substitute only the bare key. Title,
    # platform and system matches still win and an empty session falls through.
    recipe_patch "$recipe/netplay.patch" -d etc/profile.d -p1 --fuzz=0
    cat "$recipe/retroarch-settings.sh" >>etc/profile.d/001-functions
    recipe_patch "$recipe/settings.patch" -d usr/bin -p1 --fuzz=0
    python3 -B "$recipe/wrapper.py" usr/bin/runemu.sh "$runner" usr/bin/setsettings.sh
    bash -n usr/bin/runemu.sh
    bash -n usr/bin/setsettings.sh
    bash -n etc/profile.d/001-functions
}
# The source-preparation audit can source these exact functions without
# entering the production build or touching its paths.
if [[ ${BASH_SOURCE[0]} != "$0" ]]; then return 0; fi
[[ $# = 2 && $1 == /work/root/build/buildroot-fs/squashfs/target ]] || exit 2
[[ $2 == console || $2 == console-packs || $2 == console-native || $2 == console-full || $2 == console-multilib ]] || exit 2
cd "$1"
units=usr/lib/systemd/system
vendor=$BIRD_IMAGE_DIR
systemd=$vendor/sysutils/systemd
busy=$vendor/sysutils/busybox
scripts=$vendor/rocknix/sources/scripts
ra=$vendor/emulators/libretro/retroarch
sdk=/work/root/host/aarch64-birdos-linux-gnu/sysroot
host=/work/root/host/bin

# The bytecode-only root imports libmount/__init__.pyc. A clean util-linux
# build can also leave the very same bytes under Python's source cache.
mountlib=usr/lib/python3.12/site-packages/libmount
cached=$mountlib/__pycache__/__init__.cpython-312.pyc
if [[ -f $cached ]]; then
    cmp "$mountlib/__init__.pyc" "$cached"
    rm "$cached"
    rmdir "$mountlib/__pycache__"
fi

# Buildroot purges X11 locales. Restore the UTF-8 mapping and the text
# source used when a keyboard owner's Compose file includes "%L".
xlocale=usr/share/X11/locale
xdata=$sdk/$xlocale
install -Dm644 "$xdata/en_US.UTF-8/Compose" "$xlocale/en_US.UTF-8/Compose"
grep '^en_US\.UTF-8/Compose' "$xdata/compose.dir" >"$xlocale/compose.dir"
awk '$2 == "en_US.UTF-8"' "$xdata/locale.alias" >"$xlocale/locale.alias"

want() {
    test -f "$units/$2"
    mkdir -p "$units/$1.wants"
    ln -sfn "../$2" "$units/$1.wants/$2"
}

# Early init moves real mounts onto these paths. Do not remount / rw.
mkdir -p flash storage usr/lib/openssh usr/config/retroarch etc/alsa/conf.d
: >etc/fstab
sed -i -E '/^root:/s|:/root:/bin/(ba)?sh$|:/storage:/bin/bash|' etc/passwd
grep -q '^root:x:0:0:.*:/storage:/bin/bash$' etc/passwd
grep -q '^root:[!*]' etc/shadow
version=$(cat /recipe/VERSION)
cat >usr/lib/os-release <<EOF
NAME=birdOS
ID=birdos
VERSION_ID=$version
PRETTY_NAME="birdOS $version"
# PortMaster reads these quoted fields to choose mod_ROCKNIX and H700 controls.
OS_NAME="ROCKNIX"
OS_VERSION="source"
OS_BUILD="development"
HW_DEVICE="H700"
HW_ARCH="aarch64"
HW_CPU="Allwinner H700"
DISTRO_DEVICE="H700"
EOF
ln -s /storage/roms roms
ln -s /storage/.config/system system
rmdir opt media
ln -s /storage/.opt opt
ln -s /var/media media
ln -sfn /storage/.cache/systemd-machine-id etc/machine-id
# PID 1 may apply presets when machine-id is absent. Never populate or
# disable the user's wants through the writable system.d link.
echo 'ignore *' >usr/lib/systemd/system-preset/00-bird.preset
for dir in logind resolved sleep timesyncd; do
    ln -s "/storage/.config/$dir.conf.d" "etc/systemd/$dir.conf.d"
done
ln -s /storage/.config/modprobe.d etc/modprobe.d
# By itself the resolver tells everyone on the Wi-Fi this handheld's name, on
# two ports nothing here needs open. Looking up .local names keeps working.
mkdir -p usr/lib/systemd/resolved.conf.d
printf '%s\n' '[Resolve]' LLMNR=resolve MulticastDNS=resolve >usr/lib/systemd/resolved.conf.d/00-bird.conf
ln -s ../libexec/iwd usr/lib/iwd
ln -s ../../libexec/sftp-server usr/lib/openssh/sftp-server
install -m644 "$vendor/network/networkmanager/config/NetworkManager.conf" etc/NetworkManager/
# Only NetworkManager assigns addresses. Buildroot's IWD defaults start
# a second DHCP client. Preserve the reference profile and state locations.
install -m644 "$vendor/network/iwd/sources/main.conf" etc/iwd/
grep -qx EnableNetworkConfiguration=false etc/iwd/main.conf
install -m644 "$vendor/network/iwd/tmpfiles.d/z_03_iwd.conf" \
    "$vendor/network/openssh/tmpfiles.d/z_04_openssh.conf" usr/lib/tmpfiles.d/
# Only the rename belongs to udev. USB creation and key policy belong to birdOS.
grep '^ACTION=.*NAME="gadget"$' "$vendor/rocknix/udev.d/80-usbgadget.rules" >usr/lib/udev/rules.d/80-usbgadget.rules

# Keep preset links out of writable storage. Select the wants below instead.
find etc/systemd/system -type l -delete
find etc/systemd/system -depth -type d -empty -delete
ln -sT /storage/.config/system.d etc/systemd/system
while IFS=$'\t' read -r kind source path mode hash; do
    [[ $kind == file ]]
    echo "$hash  /bird/$source" | sha256sum -c -
    install -m "$mode" "/bird/$source" "$path"
done </integration/hermetic-system-overrides.tsv
# Source cards build the matching worker. Preserve existing user units
# and keep the stock image's command line and verified base unit intact.
mkdir -p "$units/powerstate.service.d"
cat >"$units/powerstate.service.d/charge.conf" <<'EOF'
[Service]
ExecStart=
ExecStart=/flash/bird/bird-powerstate --charge-policy
RuntimeDirectory=bird-powerstate
RuntimeDirectoryMode=0700
EOF
while IFS=$'\t' read -r kind path rest; do
    [[ $kind == mask ]]
    ln -sfn /dev/null "$path"
done </integration/hermetic-system-masks.tsv
ln -sfn rocknix.target "$units/default.target"
install -m644 "$vendor/rocknix/system.d/hdmi-hotplug.path" "$vendor/sysutils/system-utils/system.d/video.service" \
    "$vendor/network/sixaxis/system.d/sixaxis@.service" "$busy/system.d/var.mount" \
    "$systemd"/system.d/{userconfig,machine-id}.service "$units/"
install -m755 /recipe/userconfig.sh usr/bin/userconfig-setup
install -m644 "$systemd/tmpfiles.d/z_01_rocknix.conf" usr/lib/tmpfiles.d/
want local-fs.target var.mount
want sysinit.target machine-id.service
want sysinit.target userconfig.service
want rocknix.target rocknix-autostart.service
sh /recipe/coldplug.sh "$units"
ln -sfn NetworkManager.service "$units/dbus-org.freedesktop.NetworkManager.service"
ln -sfn systemd-resolved.service "$units/dbus-org.freedesktop.resolve1.service"

# On the ordinary path libudev can read the immutable database directly.
# Keep user rule compilation in a private mount namespace. During that
# oneshot /etc/udev is /run, matching the cache helper's destination.
cp -a --no-preserve=ownership /work/root/target/usr/lib/udev/hwdb.d usr/lib/udev/
# Only names for lspci-style listings. Input quirks, seats and power stay.
# This makes the database 0.2 instead of 12 MB, and a rebuild for user
# rules, which holds a copy in RAM, just as small.
(cd usr/lib/udev/hwdb.d && rm 20-{OUI,acpi-vendor,bluetooth-vendor-product,pci-classes,pci-vendor-model,usb-vendor-model}.hwdb \
    80-ieee1394-unit-function.hwdb)
install -m644 "$systemd"/hwdb.d/{10-adc-keys,20-joypad,70-local-keyboard}.hwdb usr/lib/udev/hwdb.d/
"$host/systemd-hwdb" update --strict --usr --root="$PWD"
ln -sT /storage/.config/hwdb.d etc/udev/hwdb.d
ln -s /run/hwdb.bin etc/udev/hwdb.bin
install -m755 "$sdk/usr/bin/systemd-hwdb" usr/bin/
sed -e '/^ConditionNeedsUpdate=/d' -e '/^ConditionPathExists=/d' \
    -e '/^\[Service\]/a BindPaths=/run:/etc/udev\nExecStartPre=/bin/ln -sfn /storage/.config/hwdb.d /run/hwdb.d' \
    "$sdk/$units/systemd-hwdb-update.service" >"$units/systemd-hwdb-update.service"
want sysinit.target systemd-hwdb-update.service
rmdir etc/udev/rules.d
ln -s /storage/.config/udev.rules.d etc/udev/rules.d

base=usr/lib/kernel-overlays/base/lib
mkdir -p "$base"/{modules,firmware/{rtl_bt,rtw88}}
rsync -a --no-owner --no-group --exclude=build /work/boot/linux/lib/modules/ "$base/modules/"
test -s "$base/modules/7.0.11/modules.dep.bin"
install -m644 /inputs/boot/rtl8821cs_fw.bin "$base/firmware/rtl_bt/"
install -m644 /inputs/boot/rtl8761b_config.bin "$base/firmware/rtl_bt/rtl8821cs_config.bin"
install -m644 /inputs/boot/rtw8821c_fw.bin "$base/firmware/rtw88/"
install -m644 /inputs/boot/LICENCE.rtlwifi_firmware.txt "$base/firmware/"
install -m644 "$vendor"/regdb/regulatory.db{,.p7s} "$base/firmware/"
install -m644 "$vendor/regdb/LICENSE" "$base/firmware/LICENSE.wireless-regdb"
for item in modules firmware; do ln -s "/run/kernel-overlays/$item" "usr/lib/$item"; done
sed '/^USER_FIRMWARE_DIR=/r /recipe/overlay-base.sh' "$busy/scripts/kernel-overlays-setup" >usr/sbin/kernel-overlays-setup
# On an ordinary card /init makes this script's one link itself (bird-hand-over.c),
# without looking at the script. Other bytes here: read them, then both sides change.
echo 'b115765a044add3a0fd707a6e6179bcdac8c963420218accb60367e2712f2d7f  usr/sbin/kernel-overlays-setup' | sha256sum -c --quiet
chmod 755 usr/sbin/kernel-overlays-setup

# Socket activation and the same root session as the fixed volume worker.
sed -i 's/^ExecStart=seatd -g seat$/ExecStart=\/usr\/bin\/seatd -u root/' "$units/seatd.service"
grep -qx 'ExecStart=/usr/bin/seatd -u root' "$units/seatd.service"
want multi-user.target seatd.service
install -m644 "$vendor"/audio/pipewire/system.d/pipewire-pulse.* "$units/"
for name in pipewire wireplumber wireplumber@; do
    sed -i -e 's/^User=pipewire$/User=root/' -e '/^\[Service\]/a Environment=HOME=/storage XDG_RUNTIME_DIR=/var/run/0-runtime-dir DBUS_SESSION_BUS_ADDRESS=unix:path=/run/dbus/system_bus_socket' "$units/$name.service"
done
for name in pipewire pipewire-pulse pipewire-manager; do
    sed -i 's/^SocketUser=pipewire$/SocketUser=root/;s/^SocketGroup=pipewire$/SocketGroup=root/' "$units/$name.socket"
    want sockets.target "$name.socket"
done
want multi-user.target pipewire.service
want multi-user.target pipewire-pulse.service
want pipewire.service wireplumber.service
for conf in 50-pipewire.conf 99-pipewire-default.conf; do
    ln -s "/usr/share/alsa/alsa.conf.d/$conf" etc/alsa/conf.d/
done
ln -s /storage/.config/wireplumber etc/wireplumber
wp=usr/share/wireplumber/wireplumber.conf.d
awk -v dir="$wp" '
    /^  cat >.*\/89-.*\.conf << *EOF$/ {
        split($0, parts, "/"); split(parts[length(parts)], dest, " ")
        path=dir "/" dest[1]; next
    }
    path && /^EOF$/ { close(path); path=""; count++; next }
    path { print >path }
    END { if (path || count != 5) exit 1 }
' "$vendor/audio/wireplumber/package.mk"
sh /recipe/audio.sh "$units" "$wp" usr/share/alsa-card-profile/mixer/profile-sets

install -m644 "$busy/config/profile" etc/profile
install -m644 "$vendor"/rocknix/profile.d/* "$busy/profile.d/098-busybox" \
    "$vendor"/wayland/compositor/sway/profile.d/050-sway.conf "$vendor"/wayland/util/wlr-randr/profile.d/010-wlr-randr \
    "$vendor/hardware/quirks/profile.d/999-export" etc/profile.d/
# Keep pairing state in the existing writable directory. Never restore
# an archive over newer live bonds or start discovery at boot.
echo 'd /storage/.cache/bluetooth 0700 root root - -' >usr/lib/tmpfiles.d/bird-bluetooth.conf
# bird-bluetooth loads the radio's driver when Bluetooth is switched on.
echo 'blacklist hci_uart' >usr/lib/modprobe.d/bird-bluetooth.conf
# With on_demand=1 (kernel.sh) IPv6 is a module. Any program that asks for it loads it, but the
# network services look for it once when they start, so it comes with the first network device.
printf 'softdep %s pre: ipv6\n' cfg80211 usbnet >usr/lib/modprobe.d/bird-network.conf
# kernel.sh's video_decoder. The device is there from the start, so nothing may load its
# driver by itself: only the player will (docs/VIDEO_DECODE.md).
video_decoder=0
[ "$video_decoder" = 0 ] || echo 'blacklist sunxi-cedrus' >usr/lib/modprobe.d/bird-video.conf
sed -i '/^StateDirectory=bluetooth$/a BindPaths=/storage/.cache/bluetooth:/var/lib/bluetooth' "$units/bluetooth.service"
grep -qx 'BindPaths=/storage/.cache/bluetooth:/var/lib/bluetooth' "$units/bluetooth.service"
sed -i -e 's/^#FastConnectable.*/FastConnectable=true/' -e 's/^#AutoEnable.*/AutoEnable=true/' etc/bluetooth/main.conf
# Reports go from the radio to the game inside the kernel (CONFIG_BT_HIDP).
# BlueZ's default sends each through bluetoothd. Low Energy controllers have
# no kernel path and always go that way, through uhid.
sed -i 's/^#UserspaceHID=.*/UserspaceHID=false/' etc/bluetooth/input.conf
grep -qx UserspaceHID=false etc/bluetooth/input.conf

# Only the scripts a birdOS path still runs (retired-imports.tsv lists the rest).
install -m755 "$scripts"/{runemu.sh,suspendmode,setsettings.sh,volume,chksysconfig,brightness,rocknix-fake-suspend} \
    "$vendor/hardware/quirks/platforms/H700/bin/ledcontrol" usr/bin/
# Model identity is fixed by this DTB. Avoid reading and filtering it on
# every login, standalone emulator start and settings cache miss.
{
    cat <<'EOF'
85892a40d9be4ba8e21f6a854405998468728dc5ea3a0c4499530713b2eac79d  /work/boot/linux/sun50i-h700-anbernic-rg34xx-sp.dtb
EOF
    console_script_hashes
} | sha256sum -c -
console_contract=/contract/bird-device-contract.h
if [[ -f /contract/panel.h ]]; then console_contract=/contract/panel.h; fi
console_prepare_scripts /recipe /bird/run-content.sh "$console_contract"
install -m644 "$ra"/sources/H700/* usr/config/retroarch/
# Seed the same first-use choice as set_gambatte during the existing
# missing-defaults copy. An older card can still create it on first launch.
mkdir -p usr/config/retroarch/config/Gambatte
printf '%s\n' 'gambatte_gbc_color_correction = "disabled"' >usr/config/retroarch/config/Gambatte/Gambatte.opt
install -m644 "$vendor"/emulators/libretro/{beetle-supafaust,flycast,parallel-n64}-lr/config/*.opt usr/config/retroarch/
install -Dm644 /inputs/hiscore.dat usr/config/retroarch/savefiles/mame/hi/hiscore.dat
mkdir -p usr/config/{gptokeyb,SDL-GameControllerDB}
tar -xOf /inputs/hotkey.tgz --wildcards '*/configs/default.gptk' >usr/config/gptokeyb/default.gptk
# Every SDL program reads this list at its start and uses the lines for Linux: a third of it.
{
    cat "$vendor/apps/gamecontrollerdb/config/gamecontrollerdb.txt"
    tar -xOf /inputs/controllers.tgz --wildcards '*/gamecontrollerdb.txt'
} | grep -F platform:Linux >usr/config/SDL-GameControllerDB/gamecontrollerdb.txt
install -Dm644 "$vendor/multimedia/mpv/config/input.conf" usr/config/mpv/input.conf
cp -a --no-preserve=ownership "$vendor/rocknix/config/system" usr/config/
install -m644 "$ra/tmpfiles.d/retroarch-userdirs.conf" usr/lib/tmpfiles.d/
for mount in "$ra"/system.d/tmp-*.mount "$ra"/retroarch-joypads/system.d/tmp-*.mount; do
    install -m644 "$mount" "$units/"
    want rocknix.target "$(basename "$mount")"
done
sed -i 's/@DEVICENAME@/H700/g' usr/config/system/configs/system.cfg
sha256sum -c - <<'EOF'
5ce139195e1ccfc1819488dbdd04ce304fd0a9af5eed06c38204a5097e7bb38a  usr/config/system/configs/system.cfg
87f04079223553c25e12cd805e556c796c0ba7ada4e386f85d5e19063a3dc193  usr/config/retroarch/retroarch.cfg
9fcd61793158e0468cfbfc2a000fc5673b8289b4bd57c66e8818ecbb90021b78  usr/config/retroarch/retroarch-core-options.cfg
3abe51174cb25a874428bafaa0ca91f23704a19c841e85db29369ab280d11763  usr/bin/suspendmode
0cc0e6d9a64fb345ef8e905de1a126fed242bde1816c52b48144728add883142  usr/bin/rocknix-fake-suspend
EOF
mkdir -p usr/share/{libretro-database,retroarch-overlays,common-shaders,glsl-shaders,slang-shaders}
# The worker consumes the active policy, including a private guarded
# copy selected before the user's mount. Validate all three inputs,
# without shipping a second set of scripts for the old startup path.
python3 -B - <<'PY_CHECK'
from hashlib import sha256
from pathlib import Path
import runpy

source = Path("usr/bin/rocknix-fake-suspend").read_bytes()
guard = runpy.run_path("/integration/usb-screen-off-charge.py")["transform_policy"]
pins = Path("/bird/bird-suspend.sh").read_text().splitlines()
for key, data in (("stock", source), ("policy", guard(source)), ("native", guard(source, True))):
    if pins.count(f"{key}_sha={sha256(data).hexdigest()}") != 1:
        raise SystemExit(f"unreviewed standby input: {key}")
PY_CHECK
mkdir -p usr/share/libretro
cp -a --no-preserve=ownership /work/apps/root/usr/. usr/
# Scope ownership is common to every provider. Keep the client next to
# the exact systemd ABI, outside the early launcher and selectable packs.
mkdir -p /tmp/scope
panel=()
if [[ -f /contract/panel.h ]]; then panel=(-include /recipe/selected-panel.h); fi
scope_flags=(-DBIRD_NO_SYSTEMD)
if [[ $2 == console-packs ]]; then scope_flags+=(-DBIRD_SPLIT); fi
bash /recipe/content-tuples.sh /bird/run-content.sh >/tmp/scope/content-tuples.h
bash /recipe/content-tuples.sh /bird/run-content.sh others >/tmp/scope/content-others.h
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    "${scope_flags[@]}" "${panel[@]}" -I/tmp/scope -I/kit/launcher -o usr/bin/bird-scope /recipe/bird-scope.c
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    -o usr/bin/bird-gain /recipe/bird-gain.c -lpulse
# Our own player for the light consoles (apps/player/README.md), off without its file.
BIRD_RECIPE=/recipe BIRD_LIBDEFLATE=/work/apps/libdeflate/build \
    sh /kit/apps/player/build.sh usr/bin/bird-play "$host/aarch64-birdos-linux-gnu-gcc" "${panel[@]}" -mcpu=cortex-a53 -O2 \
    -s -fpie -pie -Wl,-z,relro,-z,now
# The menu's sounds and music (docs/MENU.md). Started only when chosen.
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    -fno-asynchronous-unwind-tables -fno-unwind-tables \
    -o usr/bin/bird-chime /recipe/bird-chime.c -lpulse
# Settings > Applications (docs/APPS.md). Idle until it is opened.
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    "${panel[@]}" -I/kit/apps/kit -I/kit/launcher -o usr/bin/bird-store /recipe/bird-store.c \
    /kit/apps/kit/bird-kit.c /kit/apps/kit/qrcodegen.c
# The welcome of a new card (apps/welcome/README.md). Opened once, by its menu.
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    "${panel[@]}" -I/kit/apps/kit -I/kit/launcher -o usr/bin/bird-welcome /kit/apps/welcome/welcome.c \
    /kit/apps/welcome/voice.c /kit/apps/kit/bird-kit.c /kit/apps/kit/qrcodegen.c -lm -ldl -lpthread
# One message on the panel, for run-content.sh: a game's BIOS file is missing.
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    "${panel[@]}" -I/kit/apps/kit -I/kit/launcher -o usr/bin/bird-ask /kit/apps/kit/bird-ask.c \
    /kit/apps/kit/bird-kit.c /kit/apps/kit/qrcodegen.c
# Play > Multiplayer (docs/NETPLAY.md). Idle until its row is opened.
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    -DKIT_PAGE "${panel[@]}" -I/kit/apps/kit -I/kit/launcher -o usr/bin/bird-together /recipe/bird-together.c \
    /kit/apps/kit/bird-kit.c /kit/apps/kit/qrcodegen.c
install -m755 /recipe/bird-link.sh usr/bin/bird-link
install -m755 /recipe/emulators.py usr/bin/bird-emulators
# The last 30 seconds of a game (docs/CLIPS.md): the recorder, which runs beside
# a game only while the setting is on, and the saver, which a button starts.
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -O2 -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now -D_REENTRANT \
    -isystem "$sdk/usr/include/spa-0.2" -isystem "$sdk/usr/include/pipewire-0.3" \
    -o usr/bin/bird-clip /recipe/bird-clip.c -lpipewire-0.3
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -O2 -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    -o usr/bin/bird-clip-save /recipe/bird-clip-save.c -lavformat -lavcodec -lavutil
# The Bluetooth link's relay. bird-link starts it for one session.
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now -o usr/bin/bird-linkd /recipe/bird-linkd.c
# Settings > Profiles (docs/PLAYERS.md). Runs from its row, and once behind the menu
# when someone other than the first person plays.
profile_panel=("${panel[@]}")
if (( ${#panel[@]} )); then profile_panel+=(-DKIT_PROFILE_LIST); fi
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    -DKIT_PAGE "${profile_panel[@]}" -I/kit/apps/kit -I/kit/launcher -o usr/bin/bird-players /recipe/bird-players.c \
    /kit/apps/kit/bird-kit.c /kit/apps/kit/qrcodegen.c
# A game starts with another emulator than last time (docs/SAVE_CARRY.md).
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    "${panel[@]}" -I/kit/apps/kit -I/kit/apps/player -I/kit/launcher -I/kit/tools/phone -I/tmp/scope -o usr/bin/bird-carry /recipe/bird-carry.c \
    /kit/apps/kit/bird-kit.c /kit/apps/kit/qrcodegen.c -lz
# PDF, EPUB and picture guides: bird-page, a program of its own, from the MuPDF
# source the reader stage already pins (apps/guide). The download stays out.
# BIRD_GUIDE_PAGES=0 leaves it out, should this step fail: text guides still work.
if [[ ${BIRD_GUIDE_PAGES:-1} = 1 && -f /inputs/providers/reader-mupdf.tar ]]; then
    mkdir /tmp/mupdf
    (cd /tmp/mupdf && "$host/cmake" -E tar xf /inputs/providers/reader-mupdf.tar)
    CC="$host/aarch64-birdos-linux-gnu-gcc" bash /kit/apps/guide/page.sh usr/share/bird/guide /tmp/mupdf/mupdf-*-source
    rm -rf /tmp/mupdf
else
    echo "Game guides: no bird-page in this image, text guides only" >&2
fi
# "Download guide" runs this with the system's python3. StrategyWiki's list of
# titles stays out until they agree, so it asks Wikibooks alone (apps/guide).
install -Dm644 /kit/apps/guide/get.py usr/share/bird/guide/get.py
# The menu inside a game (docs/GAME_MENU.md). It starts when Menu is tapped, with
# the game's guide reader compiled in (apps/guide).
menu_flags=(/kit/apps/guide/guide.c -lm)
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now -ffunction-sections -fdata-sections -Wl,--gc-sections \
    -I/recipe "${panel[@]}" -I/kit/apps/kit -I/kit/launcher -I/kit/tools/phone -o usr/bin/bird-game-menu /kit/apps/game-menu/game-menu.c \
    /kit/apps/notes/notes.c /kit/apps/patches/patches.c /kit/apps/kit/bird-kit.c /kit/apps/kit/qrcodegen.c "${menu_flags[@]}"
# The audio session, a module of the PipeWire daemon (docs/AUDIO_SESSION.md).
# bird-init's table starts "pipewire -c bird.conf", the one audio process.
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -Wno-unused-parameter -Wno-missing-field-initializers \
    -s -fPIC -shared -fvisibility=hidden -D_REENTRANT -Wl,-z,relro,-z,now \
    -isystem "$sdk/usr/include/spa-0.2" -isystem "$sdk/usr/include/pipewire-0.3" \
    -o usr/lib/pipewire-0.3/libpipewire-module-bird-audio.so /recipe/bird-audio.c -lpipewire-0.3
install -m644 /recipe/bird-pipewire.conf usr/share/pipewire/bird.conf
# A client (RetroArch, ALSA programs) has no use for D-Bus either, and would load it at each start.
sed -i 's/^context\.properties = {$/&\n    support.dbus     = false/' usr/share/pipewire/client.conf
[ "$(grep -c '^    support\.dbus     = false$' usr/share/pipewire/client.conf)" = 1 ]
# The Bluetooth switch and pairing (docs/BLUETOOTH.md).
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    "${panel[@]}" -isystem "$sdk/usr/include/dbus-1.0" -isystem "$sdk/usr/lib/dbus-1.0/include" -I/contract -I/kit/launcher \
    -o usr/bin/bird-bluetooth /recipe/bird-bluetooth.c -ldbus-1
# The same switch and lock for the one-shot, without the screen or the bus client.
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    "${panel[@]}" -isystem "$sdk/usr/include/dbus-1.0" -isystem "$sdk/usr/lib/dbus-1.0/include" -I/contract -I/kit/launcher \
    -DBIRD_BLUETOOTH_START_ONLY=1 -o usr/bin/bird-bluetooth-start /recipe/bird-bluetooth.c
# Games from patches (docs/PATCHES.md). Here and not in bird/, which every start reads and hashes.
install -Dm644 /kit/bird-patch.py usr/share/bird/bird-patch.py
# Tools > Import saves (docs/DATA_V1.md). The supervisor runs it with the
# system's python3; a card made without that choice leaves the folder out.
install -d usr/lib/bird-import usr/lib/bird-saves
install -m644 /import/import_screen.py usr/lib/bird-import/
# Every card has this: saves of another system on a second card (docs/SECOND_CARD.md).
install -m644 /import/import_os_saves.py /import/other_saves.py /import/other_lists.py /import/relocate.py usr/lib/bird-saves/
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    -fno-asynchronous-unwind-tables -fno-unwind-tables \
    -I/contract -I/kit/launcher "${panel[@]}" -o usr/bin/bird-standby /recipe/bird-standby.c
# Screen limits (docs/PLAYTIME.md). Runs only with that app and a limit set.
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    "${panel[@]}" -I/kit/apps/kit -I/kit/apps/playtime -o usr/bin/bird-playlimit \
    /recipe/bird-playlimit.c /kit/apps/kit/bird-kit.c /kit/apps/kit/qrcodegen.c
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    -fno-asynchronous-unwind-tables -fno-unwind-tables \
    -I/contract -I/kit/launcher "${panel[@]}" -o usr/bin/bird-crashlog /recipe/bird-crashlog.c
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    -fno-asynchronous-unwind-tables -fno-unwind-tables \
    -I/contract -o usr/bin/bird-dim /recipe/bird-dim.c
# One file each, without shared libraries.
source /recipe/alone.sh
alone_prepare
# Their only library goes with them.
install -Dm644 "$alone_musl/COPYRIGHT" usr/share/licenses/musl/COPYRIGHT
# A game's memory in pieces of 64 KB (docs/CORTEX_A53.md#memory-in-larger-pieces). Off until
# whole starts and full memory have been tried with it.
large_pieces=0
[ "$large_pieces" = 0 ] || pieces=-DBIRD_LARGE_PIECES
alone -Os ${pieces:+"$pieces"} -o usr/bin/bird-ready /recipe/bird-ready.c
# Wi-Fi for an app's job and the form on the phone (docs/TRANSFER.md). An idle
# file: no app, no run.
mkdir -p /tmp/phone
python3 -B /phone/make-ask.py /tmp/phone/ask.generated.h
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    -fno-asynchronous-unwind-tables -fno-unwind-tables -ffunction-sections -fdata-sections -Wl,--gc-sections \
    -I/tmp/phone -I/phone "${panel[@]}" -I/kit/apps/kit -o usr/bin/bird-phone /phone/bird-phone.c \
    /kit/apps/kit/bird-kit.c /kit/apps/kit/qrcodegen.c
# Sound that goes on after its app is left (docs/MUSIC.md). An idle file until
# something is handed to it.
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now -I/recipe \
    -o usr/bin/bird-music /kit/tools/music/bird-music.c
# bird-init is PID 1 (docs/SUPERVISOR.md). The same program answers
# systemctl and systemd-run; bird-dev replays the recorded device set and
# runs udevd only around device events. bird-scope picks its native backend.
# input_scan_time=1: a port with its own SDL finds the buttons although the
# clock starts at 1970 (docs/SUPERVISOR.md). Off until tried on A.
input_scan_time=0
alone -O2 -I/contract $([ "$input_scan_time" = 0 ] || echo -DINPUT_SCAN_TIME) \
    $([[ ${BIRD_ALPHA_PARTS:-} != 1 ]] || echo -DBIRD_PARTS) \
    -o usr/lib/systemd/systemd /recipe/bird-init.c
for link in usr/bin/systemctl usr/bin/systemd-run usr/sbin/bird-init; do
    rm -f "$link"
    ln -s ../lib/systemd/systemd "$link"
done
alone -O2 -o usr/bin/bird-dev /recipe/bird-dev.c
for file in usr/lib/systemd/systemd usr/bin/bird-ready usr/bin/bird-dev; do
    segments=$("$host/aarch64-birdos-linux-gnu-readelf" -lW "$file")
    if [[ $segments = *INTERP* ]]; then exit 1; fi
done
# Never advertise the profile shortcut with a pre-integration SDK volume.
# Check before moving the frontend into an optional pack.
check_session() {
    LC_ALL=C grep -aFq -- '--bird-session' "$1" || {
        echo "Rebuild $1 with the source session protocol" >&2
        exit 1
    }
}
check_session usr/bin/retroarch
bash /recipe/assets.sh "$vendor"
# The notices of what this image carries, one file a part, for Settings > System >
# Information > Licenses. Read by nothing else.
"$host/aarch64-birdos-linux-gnu-gcc" -mcpu=cortex-a53 -Os -std=gnu11 \
    -Wall -Wextra -Werror -s -fpie -pie -Wl,-z,relro,-z,now \
    "${panel[@]}" -I/kit/apps/kit -I/kit/launcher -o usr/bin/bird-licenses /recipe/bird-licenses.c \
    /kit/apps/kit/bird-kit.c /kit/apps/kit/qrcodegen.c
notices=(--tree "Buildroot=/work/root/legal-info/licenses" --tree "birdOS apps stage=/work/apps/licenses")
case $2 in
    console-native|console-full|console-multilib)
        notices+=(--require-all --tree "Buildroot extensions=/work/root/extension-legal-info/licenses") ;;
esac
case $2 in console-full|console-multilib) notices+=(--tree "port libraries=/work/port-libs/licenses") ;; esac
[[ $2 != console-multilib ]] || notices+=(--tree "Buildroot (32-bit)=/armhf/root/legal-info/licenses")
/usr/bin/python3 -B /recipe/licenses.py usr/share/bird-licenses --inputs /inputs "${notices[@]}" \
    --front /recipe/credits.txt --front /own/LICENSING.md --front /own/LICENSE
for core in /work/cores/core-*; do cp -a --no-preserve=ownership "$core/usr/." usr/; done
# image.sh made them for this driver.
if [[ -d $vendor/n64-ready ]]; then install -Dm644 -t usr/lib/n64-ready "$vendor"/n64-ready/*.foz; fi
test "$(find usr/lib/libretro -name '*_libretro.so' | wc -l)" = "$(awk '$4=="."{n++} END{print n}' /recipe/cores.lock)"
for file in usr/bin/{retroarch,mpv,bird-kiosk,evtest,nm-online,iwctl,pactl,wpctl} \
    usr/lib/{openssh/sftp-server,iwd,systemd/systemd} usr/sbin/{ip,sshd,rfkill,NetworkManager}; do
    test -x "$file" || { echo "Missing console dependency $file" >&2; exit 1; }
done
test "$(readlink "$units/sshd.service")" = /dev/null
if [ ! -e usr/bin/xmlstarlet ] && [ -x usr/bin/xml ]; then ln -s xml usr/bin/xmlstarlet; fi
for file in usr/bin/{aplay,xmlstarlet,jq} usr/sbin/udhcpd; do
    test -x "$file" || { echo "Missing console helper $file" >&2; exit 1; }
done
test "$(readlink usr/bin/sh)" = bash
if [[ $2 != console && $2 != console-packs ]]; then
    if [[ $2 = console-native ]]; then
        cp -a --no-preserve=ownership /work/native-apps/root/. .
    else
        cp -a --no-preserve=ownership /work/providers/root/. .
        cp -a --no-preserve=ownership /work/dsperate/root/. .
        # Only explicit legacy library users see these versions. Never add
        # compat to the global loader cache or the base SDK.
        cp -a --no-preserve=ownership /work/port-libs/lib/. usr/lib/compat/
        # A port that sets its own library path leaves out compat, so what
        # ports expect everywhere is in the base. No birdOS program loads it.
        for file in bin/zip lib/{libopenal.so.1,libSDL2_gfx-1.0.so.0}; do
            test ! -e "usr/$file"
            cp --no-preserve=ownership "/work/port-libs/base/$file" "usr/$file"
        done
        for name in libcom_err.so.2 liblzma.so.5 libogg.so.0 libopus.so.0; do
            test "$(readlink "usr/lib/compat/$name")" = "../$name"
            test "usr/lib/compat/$name" -ef "usr/lib/$name"
        done
        # The x86-64 shell asks Box64 for the split terminfo ABI.
        test -e usr/lib/libncurses.so.6
        ln -s libncurses.so.6 usr/lib/libtinfo.so.6
        for file in usr/bin/{box64,start_portmaster.sh} \
            usr/config/{drastic/config/drastic.cfg,PortMaster/release/PortMaster.zip}; do test -s "$file"; done
        # Share identical payloads through SquashFS. The provider stage
        # already checked this configurator archive against the pinned tree.
        (cd usr/config/PortMaster/release
         test ! -e PortMaster
         unzip -q PortMaster.zip
         test -x PortMaster/gptokeyb && test -d PortMaster/pylibs && test -d PortMaster/resources || exit 1
         rm PortMaster.zip
         # PortMaster's first opening is sooner with its program compiled.
         "$host/python3" -B /recipe/portmaster-seed.py PortMaster pycache)
        install -Dm644 /recipe/portmaster-usercustomize.py usr/lib/bird-portmaster/usercustomize.py
    fi
    cp -a --no-preserve=ownership /work/reader/root/. .
    for file in usr/bin/{ppsspp,OpenBOR,oga_controls}; do test -s "$file"; done
    test -x usr/lib/koreader/luajit && test -s usr/lib/koreader/reader.lua || exit 1
    python3 -B /recipe/languages.py "$(<"$vendor/languages")"
    # First use copies the settings. PPSSPP reads its assets from SYSTEM.
    # Hard links share file bodies in SquashFS.
    mkdir usr/share/ppsspp-defaults
    cp -al usr/config/ppsspp/PSP usr/share/ppsspp-defaults/
    sed -i 's|^SOURCE_DIR="/usr/config/ppsspp"$|SOURCE_DIR="/usr/share/ppsspp-defaults"|' usr/bin/start_ppsspp.sh
    grep -Fxq 'SOURCE_DIR="/usr/share/ppsspp-defaults"' usr/bin/start_ppsspp.sh
    # The defaults are a link once PPSSPP is a part. Copy the files, also over such a link (bird-psp-ready.h).
    sed -i -e 's/^if \[ ! -d "${CONF_DIR}" \]$/if [ -L "${CONF_DIR}" ] || [ ! -d "${CONF_DIR}" ]/' \
        -e 's/^  cp -rf ${SOURCE_DIR} ${CONF_DIR}$/  rm -f ${CONF_DIR}\n  cp -rfL ${SOURCE_DIR} ${CONF_DIR}/' usr/bin/start_ppsspp.sh
    grep -Fxq 'if [ -L "${CONF_DIR}" ] || [ ! -d "${CONF_DIR}" ]' usr/bin/start_ppsspp.sh
    grep -Fxq '  cp -rfL ${SOURCE_DIR} ${CONF_DIR}' usr/bin/start_ppsspp.sh
    # Pictures are skipped only when the game falls behind, FrameSkip of them at most, and the
    # sound comes from PPSSPP 2's own mixer: 1.20 wrote its older one into every card's file.
    sed -i -e 's/^\tif \[ "${ASKIP}" = "1" \]; then$/\tif [ "${ASKIP}" != "0" ]; then/' \
        -e "/^  #Graphics Backend$/i\\\\tsed -i '/^AudioSyncMode =/c\\\\AudioSyncMode = 0' \${CONF_DIR}/\${PPSSPP_INI}\\n" usr/bin/start_ppsspp.sh
    grep -Fq '"${ASKIP}" != "0"' usr/bin/start_ppsspp.sh
    grep -Fq 'c\AudioSyncMode = 0' usr/bin/start_ppsspp.sh
fi

sh /recipe/prune.sh "$host/aarch64-birdos-linux-gnu-readelf"

# Buildroot installs optional SDL and codec libraries into the shared
# target. Project just the selected providers onto this fakeroot copy.
# Full port environments need all the extension ABIs, including dlopen.
select_provider_libs() {
    local stem removed=
    local omit=(SDL2_image SDL2_mixer SDL2_net vorbisenc)
    case $1 in
        console-full|console-multilib) return 0 ;;
        console-native) ;; # PPSSPP uses SDL_ttf. OpenBOR uses Ogg, Vorbis and VPX.
        console|console-packs) omit+=(SDL2_ttf ogg vorbis vorbisfile vpx) ;;
        *) return 1 ;;
    esac
    for stem in "${omit[@]}"; do
        rm -f "usr/lib/lib$stem.so" "usr/lib/lib$stem.so."* \
            "usr/lib/lib$stem-2.0.so" "usr/lib/lib$stem-2.0.so."*
        removed+=${removed:+|}$stem
    done
    # Check before packing, including literal dlopen names in scripts.
    # Keep grep errors distinct from a clean scan.
    if LC_ALL=C grep -ralE "lib($removed)(-2[.]0)?[.]so([.]|[^[:alnum:]_]|$)" usr; then
        echo "A selected provider still references an excluded extension ABI" >&2
        return 1
    else
        [[ $? = 1 ]]
    fi
}
select_provider_libs "$2"
if [[ $2 == console-packs ]]; then
    PATH="$host:$PATH" python3 -B /project/tools/system/packs.py
fi
if [[ $2 == console-multilib ]]; then
    cp -a --no-preserve=ownership /armhf/compat/root/. .
    # One offline cache. The loader selects the matching ELF class.
    printf '%s\n' /usr/lib32 /usr/lib32/pulseaudio >etc/ld.so.conf
    "$sdk/sbin/ldconfig" -r "$PWD" -X
    "$sdk/sbin/ldconfig" -r "$PWD" -p >"$vendor/loader.txt"
    grep -q 'libc.so.6 (libc6,hard-float) => /usr/lib32/libc.so.6' "$vendor/loader.txt"
    grep -q 'libc.so.6 (libc6,AArch64)' "$vendor/loader.txt"
fi
if [[ $2 != console-packs ]]; then
    # Split roots already have both identities in the verified pack.tsv.
    # Fixed roots need only one small read for the selected game.
    mkdir -p usr/lib/bird/core-id
    for binary in usr/lib/libretro/*_libretro.so; do
        name=${binary##*/}
        metadata=${binary%.so}.info
        [[ -s $binary && ! -L $binary && -s $metadata && ! -L $metadata ]]
        first=$(sha256sum <"$binary")
        second=$(sha256sum <"$metadata")
        printf '%s_%s\n' "${first%% *}" "${second%% *}" >"usr/lib/bird/core-id/${name%_libretro.so}"
    done
fi
# A program's start asks its libraries for every symbol, one library after the other. The most
# asked ones first: 1.6 ms less for RetroArch and 2.6 for PPSSPP on B, of `--version` alone
# (docs/CORTEX_A53.md#programs-find-their-libraries-sooner). All 40 programs passed on B, but no game start got measurably shorter: off.
library_order=0
[ "$library_order" = 0 ] || python3 -B /recipe/library-order.py . --write
# What bird-ready has in memory before a first game: these files, the program of the game
# played last, by its folder ("GB /usr/lib/libretro/gambatte_libretro.so"), and the kiosk's.
mkdir -p usr/lib/bird
{
    python3 -B /recipe/start-blocks.py . </recipe/first-game.txt
    sed -nE 's|^ *\{ "([^"]+)", "[^"]*", "([^"]+)", "retroarch",.*|\1 /usr/lib/libretro/\2_libretro.so|p' /tmp/scope/content-tuples.h
} >usr/lib/bird/first-game
grep -q '^/usr/bin/retroarch 0-' usr/lib/bird/first-game
grep -q '^PSP /usr/bin/ppsspp 0-' usr/lib/bird/first-game
sed -nE 's|^([A-Za-z0-9_+-]+ )?(/[^ ]*).*|\2|p' usr/lib/bird/first-game |
    while read -r file; do [[ $file == /storage/* || -e .$file || -L .$file ]]; done
# No build holds a file of DraStic: the person adds their own copy (docs/DSPERATE.md).
python3 -B /recipe/check-no-drastic.py .
sh /recipe/units.sh "$units"
# bird-init mounts these itself; its table must say what ROCKNIX's units say.
while read -r _ where _ options _; do
    grep -qF "{ \"$where\", \"${options#X-mount.mkdir,}\" }" /recipe/bird-init.h
done <"$units/bird-mounts.fstab"
# Nor does it look up its folders' owners or the modules' device nodes.
sed -nE 's/^    \{ "[^"]*", 0[0-7]+, ([0-9]+), ([0-9]+) \}, \/\* ([a-z-]+).*/\3:x:\1:\2:/p' \
    /recipe/bird-init.h | sort -u >/tmp/bird-owners
[ "$(wc -l </tmp/bird-owners)" = 2 ]
[ "$(grep -cE '", 0[0-7]+, [0-9]+, [0-9]+ \}' /recipe/bird-init.h)" = 3 ]
while read -r owner; do grep -q "^$owner" etc/passwd; done </tmp/bird-owners
diff <(sed -nE 's/^    \{ "\/dev\/([^"]*)", ([0-9]+), ([0-9]+), 0[0-7]+ \},$/\1 c\2:\3/p' /recipe/bird-init.h | sort) \
    <(awk '!/^#/ { print $2, $3 }' usr/lib/kernel-overlays/base/lib/modules/7.0.11/modules.devname | sort)
[ "$(wc -l <"$units/bird-mounts.fstab")" = "$(grep -c '^    { "/tmp/[a-z]*", "lowerdir=' /recipe/bird-init.h)" ]
if [[ ${BIRD_ALPHA_PARTS:-} == 1 ]]; then
    [[ $2 = console-multilib && $vendor = /work/console-multilib-alpha-parts ]]
    PATH="$host:$PATH" python3 -B /recipe/alpha-parts.py "$PWD" \
        --split-to "$vendor/packs" --release "${BIRD_ALPHA_RELEASE:?missing source build label}" \
        --writer /project/configurator/build-packs.py
fi
find . -type f -print0 | sort -z | xargs -0 sha256sum >"$vendor/manifest.sha256"
