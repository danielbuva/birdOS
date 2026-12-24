# SPDX-License-Identifier: GPL-2.0-or-later
# Optional source-build handover shortcut. Only the existing reviewed
# kernel-overlays-setup fast case may be performed here. Never interpret
# user overlay configuration outside the final root; any ambiguity goes
# through the original chroot script.

bird_overlay_base() {
    local root="$1" p digest kver base=/usr/lib/kernel-overlays/base/lib
    local script=/usr/sbin/kernel-overlays-setup
    [ -d "$root" ] && [ ! -L "$root" ] || return 1
    # Before chroot, an absolute symlink could resolve somewhere other
    # than it will in SYSTEM. Require actual directories on both paths.
    for p in usr usr/lib usr/lib/kernel-overlays usr/lib/kernel-overlays/base \
             usr/lib/kernel-overlays/base/lib usr/lib/kernel-overlays/base/lib/modules \
             usr/lib/kernel-overlays/base/lib/firmware usr/sbin run storage proc proc/sys proc/sys/kernel; do
        [ -d "$root/$p" ] && [ ! -L "$root/$p" ] || return 1
    done
    [ -f "$root$script" ] && [ ! -L "$root$script" ] || return 1
    digest=$(/usr/bin/busybox sha256sum "$root$script") || return 1
    # Pinned ROCKNIX 3e4ee585 script plus the exact overlay-base.sh
    # insertion from the current console recipe. Unknown versions fall
    # back rather than assuming an equivalent fast path.
    [ "${digest%% *}" = b115765a044add3a0fd707a6e6179bcdac8c963420218accb60367e2712f2d7f ] || return 1
    IFS= read -r kver <"$root/proc/sys/kernel/osrelease" || return 1
    [ "$kver" = 7.0.11 ] || return 1
    [ -d "$root$base/modules/$kver" ] && [ ! -L "$root$base/modules/$kver" ] || return 1
    [ ! -e "$root/run/kernel-overlays" ] && [ ! -L "$root/run/kernel-overlays" ] || return 1

    # Missing optional directories are ordinary. Existing components must
    # be real, readable directories; symlinks (even dangling) are handled
    # by the established chroot script instead.
    for p in .cache .cache/kernel-overlays .config .config/firmware; do
        [ ! -L "$root/storage/$p" ] || return 1
        if [ -e "$root/storage/$p" ]; then
            [ -d "$root/storage/$p" ] && [ -r "$root/storage/$p" ] && [ -x "$root/storage/$p" ] || return 1
        fi
    done
    for p in "$root/storage/.cache/kernel-overlays" "$root/storage/.config/firmware"; do
        if [ -d "$p" ]; then /usr/bin/busybox ls -A "$p" >/dev/null 2>&1 || return 1; fi
    done
    for p in "$root/storage/.cache/kernel-overlays/"*.conf "$root/storage/.config/firmware/"*; do
        if [ -e "$p" ] || [ -L "$p" ]; then return 1; fi
    done
    # Match the existing relative-root link target, but use -T to refuse
    # an unexpected pre-existing destination instead of writing into it.
    /usr/bin/busybox ln -sT "$base" "$root/run/kernel-overlays"
}
