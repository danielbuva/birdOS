#!/bin/bash
# Cross-build one PipeWire and WirePlumber pair for audio_guest.py, close to
# SYSTEM's options but against Ubuntu's arm64 libraries. No root needed.
#   pipewire_build.sh WORK 1.2.8 0.5.5      the tree is WORK/tree-1.2.8
#   pipewire_build.sh WORK 1.6.12 0.5.14    with tools/system/pipewire-*.patch
# Needs apt-get, dpkg-deb, git, meson, ninja, pkg-config, glib's tools and
# aarch64-linux-gnu-gcc-14. About 3 GB in WORK; delete it when done.
set -euo pipefail
work=$(realpath -m "$1") pw=$2 wp=$3
recipe=$(cd "$(dirname "$0")/../system" && pwd)
arch=aarch64-linux-gnu sdk=$work/sdk
mkdir -p "$work"
cd "$work"

if [ ! -f "$sdk/ready" ]; then
    rm -rf "$sdk" apt
    mkdir -p "$sdk"/usr/{bin,sbin,lib} apt/state/lists/partial apt/cache/archives/partial \
        apt/etc/apt.conf.d apt/etc/preferences.d
    for d in bin sbin lib; do ln -s "usr/$d" "$sdk/$d"; done
    : >apt/status
    echo "deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://ports.ubuntu.com/ubuntu-ports plucky main universe" \
        >apt/etc/sources.list
    cat >apt/apt.conf <<X
APT::Architecture "arm64"; APT::Architectures { "arm64"; };
Dir::State "$work/apt/state"; Dir::State::status "$work/apt/status";
Dir::Cache "$work/apt/cache"; Dir::Etc "$work/apt/etc";
APT::Install-Recommends "false"; Debug::NoLocking "true"; APT::Sandbox::User "root";
X
    export APT_CONFIG=$work/apt/apt.conf
    apt-get update -qq
    apt-get install -y -d -qq libc6-dev linux-libc-dev libasound2-dev libudev-dev libsystemd-dev \
        systemd-dev libdbus-1-dev libpulse-dev libglib2.0-dev libbluetooth-dev libsbc-dev libopus-dev \
        libfdk-aac-dev libfreeaptx-dev libldacbt-enc-dev libldacbt-abr-dev libusb-1.0-0-dev \
        libsndfile1-dev libreadline-dev libncurses-dev libssl-dev liblua5.4-dev >/dev/null
    for deb in apt/cache/archives/*.deb; do dpkg-deb -x "$deb" "$sdk"; done
    rm -rf apt
    touch "$sdk/ready"
fi

cross() {   # cross SYSROOT >FILE
    cat <<X
[binaries]
c = ['$arch-gcc-14','--sysroot=$1']
cpp = ['$arch-g++-14','--sysroot=$1']
ar = '$arch-ar'
strip = '$arch-strip'
pkg-config = 'pkg-config'
glib-mkenums = '/usr/bin/glib-mkenums'
glib-genmarshal = '/usr/bin/glib-genmarshal'
[built-in options]
c_args = ['-mcpu=cortex-a53','-O2','-D_FORTIFY_SOURCE=1']
cpp_args = ['-mcpu=cortex-a53','-O2']
c_link_args = ['-Wl,-Bsymbolic-functions','-Wl,-rpath-link,$1/usr/lib/$arch','-Wl,-rpath-link,$1/usr/lib/$arch/pulseaudio']
[properties]
sys_root = '$1'
pkg_config_libdir = '$1/usr/lib/$arch/pkgconfig:$1/usr/share/pkgconfig'
needs_exe_wrapper = true
[host_machine]
system = 'linux'
cpu_family = 'aarch64'
cpu = 'cortex-a53'
endian = 'little'
X
}
build() {   # build SOURCE CROSS OUT OPTION...
    meson setup "$1/build" "$1" --cross-file "$2" --prefix=/usr --libdir="lib/$arch" \
        --buildtype=release -Db_pie=false "${@:4}"
    ninja -C "$1/build"
    DESTDIR=$3 meson install -C "$1/build" >/dev/null
}
off() { printf -- '-D%s=disabled\n' "$@"; }

rm -rf "pipewire-$pw" "wireplumber-$wp" "tree-$pw" "sdk-$pw"
git clone -q --depth 1 -b "$pw" https://github.com/PipeWire/pipewire "pipewire-$pw"
git clone -q --depth 1 -b "$wp" https://github.com/PipeWire/wireplumber "wireplumber-$wp"
systemd=libsystemd
if [ "$pw" = 1.2.8 ]; then
    systemd=systemd
else
    for patch in "$recipe"/pipewire-{alloca,midi,tables,no-bus}.patch; do patch -d "pipewire-$pw" -p1 --fuzz=0 <"$patch"; done
fi
cross "$sdk" >cross.txt
mapfile -t unused < <(off docs man tests examples installed_tests gstreamer systemd-user-service vulkan \
    avb roc libcanberra libmysofa libffado flatpak snap avahi pipewire-jack jack bluez5-backend-native-mm \
    bluez5-codec-lc3 bluez5-codec-lc3plus ffmpeg pw-cat-ffmpeg pipewire-v4l2 v4l2 libcamera lv2 x11 \
    x11-xfixes sdl2 echo-cancel-webrtc selinux)
build "pipewire-$pw" cross.txt "$work/tree-$pw" "${unused[@]}" "-D$systemd=enabled" \
    -Dspa-plugins=enabled '-Dsession-managers=[]' -Dlegacy-rtkit=false -Dbluez5=enabled \
    -Dbluez5-codec-aac=enabled -Dbluez5-codec-ldac=enabled -Dbluez5-codec-aptx=enabled -Dbluez5-codec-opus=enabled

# WirePlumber builds against that PipeWire and joins its tree.
cp -al "$sdk" "sdk-$pw"
cp -a --remove-destination "tree-$pw"/usr/{include,lib} "sdk-$pw/usr/"
cross "$work/sdk-$pw" >"cross-$pw.txt"
build "wireplumber-$wp" "cross-$pw.txt" "$work/tree-$pw" -Ddoc=disabled -Dtests=false -Delogind=disabled \
    -Dsystem-lua=true -Dsystem-lua-version=5.4 -Dintrospection=disabled -Dsystemd=enabled \
    -Dsystemd-system-service=false -Dsystemd-user-service=false
rm -rf "sdk-$pw"
echo "$work/tree-$pw"
