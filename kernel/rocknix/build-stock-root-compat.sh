#!/bin/sh
# Build the compatibility-first Bird milestone from one exact ROCKNIX release.
# KERNEL, dtb.img, SYSTEM and the initial STORAGE filesystem are checksummed as
# a set. Bird's normal userspace executable, tiny early overlay and integration
# hooks are the only rebuilt pieces.

set -eu

configure_reproducible_build_environment() {
	# Neither archive metadata nor output permissions may inherit the invoking
	# shell's locale, timezone or umask.
	umask 022
	LC_ALL=C
	TZ=UTC
	export LC_ALL TZ
}
configure_reproducible_build_environment

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
SOURCE=${SOURCE:-/Volumes/BIRD}
RELEASE_ID=${BIRD_RELEASE_ID:-v6.23}
SYSTEM_SOURCE=${SYSTEM_SOURCE:-/Volumes/BIRD-DATA/Bird/runtime/$RELEASE_ID/ROCKNIX-SYSTEM}
STORAGE=${STORAGE:-$ROOT/kernel/work/bird-storage-v1-locked.ext4}
SYSTEM_TREE=${SYSTEM_TREE:-$ROOT/kernel/work/rocknix-system-exact-20260701}
SYSTEM_MASK_POLICY=$ROOT/kernel/rocknix/hermetic-system-masks.tsv
SYSTEM_OVERRIDE_POLICY=$ROOT/kernel/rocknix/hermetic-system-overrides.tsv
OUTPUT=${OUTPUT:-$ROOT/kernel/work/bird-rocknix-stock-root-$RELEASE_ID}
CLANG=${CLANG:-/opt/homebrew/opt/llvm/bin/clang}
LLD=${LLD:-/opt/homebrew/opt/lld/bin/ld.lld}
READELF=${READELF:-/opt/homebrew/opt/llvm/bin/llvm-readelf}

KERNEL_AUTHORITY=${BIRD_KERNEL_AUTHORITY:-stock}
# HDMI output is a DTB choice (kernel/rocknix/trim/README.md): off by default,
# because the sun4i display group then binds the panel without probing HDMI.
BIRD_HDMI=${BIRD_HDMI:-off}
case "$BIRD_HDMI" in on|off) ;; *) printf 'error: BIRD_HDMI must be on or off\n' >&2; exit 1 ;; esac
HDMI_DTB_TOOL=$ROOT/kernel/rocknix/trim/make-hdmi-off-dtb.py
HDMI_OFF_DTB_SHA=e6458c1fc25cfeeeab3d496443df647b44fad8179175b5a198a5b6e1a49397a2
case "$KERNEL_AUTHORITY" in
	stock)
		KERNEL_SHA=af4e75cb30b097ee5764764eb056d686bc00c6bd03fefece26b0ebbaa7fbb673
		DTB_SHA=f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31
		SYSTEM_SHA=214ae075864fbe848f0fc6c31d4bec68778a111efb2ed1de78366446348d2af4
		JOYPAD_SHA=a8ac6cacfa89672fa08dec7fa02179bb108a4a2303fd5c1eb5834f916089b79b
		KERNEL_PROVIDER='ROCKNIX-H700-20260701:KERNEL'
		DTB_PROVIDER='ROCKNIX-H700-20260701:dtb.img'
		SYSTEM_PROVIDER='ROCKNIX-H700-20260701:SYSTEM'
		JOYPAD_PROVIDER='ROCKNIX-SYSTEM:kernel-overlay/rocknix-singleadc-joypad.ko'
		;;
	source-parity)
		KERNEL_SHA=1d1e950eac7af564dfb3d439d3029989ea0e1ff5bd036cc19bda820f4d1cc9cd
		DTB_SHA=f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31
		SYSTEM_SHA=bf8cb00a57f749483a986183e5aca396bf1f3f196996b20e703b43f26214ad11
		JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05
		KERNEL_PROVIDER='bird-source-parity:linux-7.0.11:Image'
		DTB_PROVIDER='bird-source-parity:ROCKNIX-H700:dtb.img'
		SYSTEM_PROVIDER='bird-source-parity:accepted-SYSTEM+source-modules'
		JOYPAD_PROVIDER='bird-source-parity:rocknix-singleadc-joypad.ko'
		;;
	source-builtin-input)
		KERNEL_SHA=2c5c2a69b4ce4d16ec9a77e7fca4c14e2b8f537d7877cc8d52315277a0b69404
		DTB_SHA=f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31
		SYSTEM_SHA=57210b5cb6072bf1e2b81dea31df76f9b5d4aab5534d7d3b668fdfdc51a1c527
		JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05
		KERNEL_PROVIDER='bird-source-builtin-input:linux-7.0.11:Image'
		DTB_PROVIDER='bird-source-builtin-input:ROCKNIX-H700:dtb.img'
		SYSTEM_PROVIDER='bird-source-builtin-input:accepted-SYSTEM+builtin-input-modules'
		JOYPAD_PROVIDER='bird-source-builtin-input:build-oracle:rocknix-singleadc-joypad.ko'
		;;
	source-single-gpio-read)
		KERNEL_SHA=1dfa7e4a740a79ee9814c2da54080a0d843e874f5ec92fbd1fb91e58a9c8c2b5
		DTB_SHA=f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31
		SYSTEM_SHA=57210b5cb6072bf1e2b81dea31df76f9b5d4aab5534d7d3b668fdfdc51a1c527
		JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05
		KERNEL_PROVIDER='bird-source-single-gpio-read:linux-7.0.11:Image'
		DTB_PROVIDER='bird-source-single-gpio-read:ROCKNIX-H700:dtb.img'
		SYSTEM_PROVIDER='bird-source-single-gpio-read:accepted-builtin-input-SYSTEM'
		JOYPAD_PROVIDER='bird-source-single-gpio-read:build-oracle:rocknix-singleadc-joypad.ko'
		;;
	source-single-input-sync)
		KERNEL_SHA=7c37f4faad42326926740286f1b9d8d2beb461d31751d81103c25d9baa44bde3
		DTB_SHA=f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31
		SYSTEM_SHA=57210b5cb6072bf1e2b81dea31df76f9b5d4aab5534d7d3b668fdfdc51a1c527
		JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05
		KERNEL_PROVIDER='bird-source-single-input-sync:linux-7.0.11:Image'
		DTB_PROVIDER='bird-source-single-input-sync:ROCKNIX-H700:dtb.img'
		SYSTEM_PROVIDER='bird-source-single-input-sync:accepted-builtin-input-SYSTEM'
		JOYPAD_PROVIDER='bird-source-single-input-sync:build-oracle:rocknix-singleadc-joypad.ko'
		;;
	source-changed-input-sync)
		KERNEL_SHA=856fb5b4ac23b28cd7fdaebb39278d47824d087e40450f8af5014c8d1249eb6a
		DTB_SHA=f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31
		SYSTEM_SHA=57210b5cb6072bf1e2b81dea31df76f9b5d4aab5534d7d3b668fdfdc51a1c527
		JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05
		KERNEL_PROVIDER='bird-source-changed-input-sync:linux-7.0.11:Image'
		DTB_PROVIDER='bird-source-changed-input-sync:ROCKNIX-H700:dtb.img'
		SYSTEM_PROVIDER='bird-source-changed-input-sync:accepted-builtin-input-SYSTEM'
		JOYPAD_PROVIDER='bird-source-changed-input-sync:build-oracle:rocknix-singleadc-joypad.ko'
		;;
	source-fixed-gpio-fastpath)
		KERNEL_SHA=e112527fac5790b4dfee8a5381224ff15dffc84a16e64202c46c981335b3b549
		DTB_SHA=f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31
		SYSTEM_SHA=57210b5cb6072bf1e2b81dea31df76f9b5d4aab5534d7d3b668fdfdc51a1c527
		JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05
		KERNEL_PROVIDER='bird-source-fixed-gpio-fastpath:linux-7.0.11:Image'
		DTB_PROVIDER='bird-source-fixed-gpio-fastpath:ROCKNIX-H700:dtb.img'
		SYSTEM_PROVIDER='bird-source-fixed-gpio-fastpath:accepted-builtin-input-SYSTEM'
		JOYPAD_PROVIDER='bird-source-fixed-gpio-fastpath:build-oracle:rocknix-singleadc-joypad.ko'
		;;
	source-irq-buttons)
		KERNEL_SHA=cad7ad8437d0a7de0d819846b12fdf83078f5878313704d0de79274431ec9d64
		DTB_SHA=f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31
		SYSTEM_SHA=57210b5cb6072bf1e2b81dea31df76f9b5d4aab5534d7d3b668fdfdc51a1c527
		JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05
		KERNEL_PROVIDER='bird-source-irq-buttons:linux-7.0.11:Image'
		DTB_PROVIDER='bird-source-irq-buttons:ROCKNIX-H700:dtb.img'
		SYSTEM_PROVIDER='bird-source-irq-buttons:accepted-builtin-input-SYSTEM'
		JOYPAD_PROVIDER='bird-source-irq-buttons:build-oracle:rocknix-singleadc-joypad.ko'
		;;
	source-irq-buttons-lz4)
		KERNEL_SHA=a7321d2a79b18e81f114aefd9bb7509ba70d5e56b562a345ea5ca66dbf11262a
		DTB_SHA=f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31
		SYSTEM_SHA=57210b5cb6072bf1e2b81dea31df76f9b5d4aab5534d7d3b668fdfdc51a1c527
		JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05
		KERNEL_PROVIDER='bird-source-irq-buttons:linux-7.0.11:Image:lz4-v1.10.0--9-T1'
		DTB_PROVIDER='bird-source-irq-buttons:ROCKNIX-H700:dtb.img'
		SYSTEM_PROVIDER='bird-source-irq-buttons:accepted-builtin-input-SYSTEM'
		JOYPAD_PROVIDER='bird-source-irq-buttons:build-oracle:rocknix-singleadc-joypad.ko'
		;;
	source-no-raid6-benchmark)
		KERNEL_SHA=2fb550062d3fbd69b433f0aa79d892b8b3a55ee048cf861874b90289a932d77a
		DTB_SHA=f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31
		SYSTEM_SHA=57210b5cb6072bf1e2b81dea31df76f9b5d4aab5534d7d3b668fdfdc51a1c527
		JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05
		KERNEL_PROVIDER='bird-source-irq-buttons:no-raid6-pq-benchmark:linux-7.0.11:Image:lz4-v1.10.0--9-T1'
		DTB_PROVIDER='bird-source-irq-buttons:ROCKNIX-H700:dtb.img'
		SYSTEM_PROVIDER='bird-source-irq-buttons:accepted-builtin-input-SYSTEM'
		JOYPAD_PROVIDER='bird-source-irq-buttons:build-oracle:rocknix-singleadc-joypad.ko'
		;;
	source-deferred-wifi)
		KERNEL_SHA=05f3b40c4d1c2b4255745b9814052b9e1d091f22f9bd1499a5841b41b24771bc
		DTB_SHA=f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31
		SYSTEM_SHA=57210b5cb6072bf1e2b81dea31df76f9b5d4aab5534d7d3b668fdfdc51a1c527
		JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05
		KERNEL_PROVIDER='bird-source-irq-buttons:no-raid6-pq-benchmark:deferred-wifi-sdio-power:linux-7.0.11:Image:lz4-v1.10.0--9-T1'
		DTB_PROVIDER='bird-source-irq-buttons:ROCKNIX-H700:dtb.img'
		SYSTEM_PROVIDER='bird-source-irq-buttons:accepted-builtin-input-SYSTEM'
		JOYPAD_PROVIDER='bird-source-irq-buttons:build-oracle:rocknix-singleadc-joypad.ko'
		;;
	source-fixed-xor)
		KERNEL_SHA=389491bcafc3e50e3e6ce24e3739c3c7c5c9d2a85a86bb4f5d13641a15f475b6
		DTB_SHA=f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31
		SYSTEM_SHA=57210b5cb6072bf1e2b81dea31df76f9b5d4aab5534d7d3b668fdfdc51a1c527
		JOYPAD_SHA=fd2ceb95f0b3bdc1d68e7182a8ac5239b5286cc277a04980e53f65e0f73d3a05
		KERNEL_PROVIDER='bird-source-irq-buttons:no-raid6-pq-benchmark:deferred-wifi-sdio-power:fixed-xor-32regs:linux-7.0.11:Image:lz4-v1.10.0--9-T1'
		DTB_PROVIDER='bird-source-irq-buttons:ROCKNIX-H700:dtb.img'
		SYSTEM_PROVIDER='bird-source-irq-buttons:accepted-builtin-input-SYSTEM'
		JOYPAD_PROVIDER='bird-source-irq-buttons:build-oracle:rocknix-singleadc-joypad.ko'
		;;
	source-trim1)
		KERNEL_SHA=658d99c83c42772b557366eb6deec34250d0a065d99822151c060f44038d050c
		DTB_SHA=f3a4273986d6e4f431b110cead8aa19e8da52ff08c64c4b204ef9664d28b5c31
		SYSTEM_SHA=5b3c58214717e545173cd00cc2e0d048a8a0b7bc949790a01d5296d3a48af83a
		JOYPAD_SHA=acae74c4b940616a05d76243eef128223a1a46da780fcb1ed1b11281555ab6ce
		KERNEL_PROVIDER='bird-source-trim1:fixed-16550a:exfat-dir-plug:early-panel:zstd-initramfs:omit-slab-sysfs:sd-prescan:linux-7.0.11:Image:lz4-v1.10.0--9-T1'
		DTB_PROVIDER='bird-source-trim1:ROCKNIX-H700:dtb.img'
		SYSTEM_PROVIDER='bird-source-trim1:pruned-SYSTEM+source-modules'
		JOYPAD_PROVIDER='bird-source-trim1:build-oracle:rocknix-singleadc-joypad.ko'
		;;
	*) printf 'error: unknown kernel authority: %s\n' "$KERNEL_AUTHORITY" >&2; exit 1 ;;
esac
STORAGE_SHA=6d3953bc2eecb859a550129cd797e7b8ba9144f949375742631ffe8d1a093d6e
AUTOSTART_SHA=7f8671aa1bb9239a193f84e667d55e169f983bcb015d98c345b60d0b80a77639
OFFICIAL_INIT_SHA=3473415af0cf5df44e70259c3392817b1df421a12a617ec083ec018ff51dbc48
INIT_BUSYBOX_SHA=5ee3d20d8ea5fd9b3ba5109da80599eaf46a5a337d9e40d4c67d28eef44d5dc8
SYSTEM_BUSYBOX_SHA=b90f5f58dd5c39348f7be9bbef79b349f51e6ac0117b217691e2701d73714b38
PORTMASTER_ARCHIVE_SHA=9d6f25d461afced95569923a57c6a9c42df225190c043d74fe2ec0edcf40a477
PORTMASTER_PUGWASH_SHA=3b9ea60ccf202f64155c669fd0b2b18fcb0e5c72e293ad0c61f7c2f2fdcb51d8
PORTMASTER_SH_SHA=554c92cf5ea6656a6bfbd1ddd81619fdf4ff0524ac40d14c19193f2aa33da804
PORTMASTER_MOD_SHA=8eaf22ed31bbf446c5113b56b55666f42317f8f81d96e1c86a0f04dde07277a1
PORTMASTER_FUNCS_SHA=f72b9971c2964e44592dd3ffca1b3ccf0ae31e9c4dd2cb32508a6990f81a5d22
PORTMASTER_HARBOURMASTER_SHA=74f55c5cf9335ac56dc6b4dbbdd8c26a0a198e4117b2887323eec070c734ff40
OFFICIAL_INIT=${OFFICIAL_INIT:-$ROOT/kernel/work/rocknix-official-initramfs-20260701/ramdisk/init}
JOYPAD=${JOYPAD:-$ROOT/kernel/work/rocknix-system-exact-20260701/usr/lib/kernel-overlays/base/lib/modules/7.0.11/rocknix-joypad/rocknix-singleadc-joypad.ko}
INIT_BUSYBOX=${INIT_BUSYBOX:-$ROOT/kernel/work/rocknix-official-initramfs-20260701/ramdisk/usr/bin/busybox}
SYSTEM_BUSYBOX=${SYSTEM_BUSYBOX:-$SYSTEM_TREE/usr/bin/busybox}
PORTMASTER_ARCHIVE=${PORTMASTER_ARCHIVE:-$SYSTEM_TREE/usr/config/PortMaster/release/PortMaster.zip}
SOURCE_KERNEL_AUTHORITY_RECORD=${SOURCE_KERNEL_AUTHORITY_RECORD:-$ROOT/kernel/rocknix/source-kernel-parity.tsv}
case "$KERNEL_AUTHORITY" in
	source-parity) SOURCE_KERNEL_AUTHORITY_SHA=74ea672573dd80f368314bdef6a9481b2af9cf54b321cfd6e165179cc3185ffc ;;
	source-builtin-input) SOURCE_KERNEL_AUTHORITY_SHA=53116bb1df39e4520699dc481f4155a2a93bcedb81695fa1c15b2bd562bd94cd ;;
	source-single-gpio-read) SOURCE_KERNEL_AUTHORITY_SHA=d4d3977294603f15085e38972370795d7932cb503110f7eddec104dfecab0194 ;;
	source-single-input-sync) SOURCE_KERNEL_AUTHORITY_SHA=afe2693b5a632170b638eda70f27a77198ca89e2b792dfa5628f5057a8f49fa8 ;;
	source-changed-input-sync) SOURCE_KERNEL_AUTHORITY_SHA=8ae897ae79536313d1501c72ccb2c6dd9472963e7c2d0bfd6c1dbf54a51831c6 ;;
	source-fixed-gpio-fastpath) SOURCE_KERNEL_AUTHORITY_SHA=c727c365941c0957d9d56994d1cc9a5c0d16dccf315ff1d664944bac732b4820 ;;
	source-irq-buttons) SOURCE_KERNEL_AUTHORITY_SHA=0020d161b5a2be0d8393267c3eb96794a0c2d9f82e8df5e097932216fad9e45d ;;
	source-irq-buttons-lz4) SOURCE_KERNEL_AUTHORITY_SHA=250be0f922339e423cc7e100d785747b16686873a5bea357b69825dc29434b3c ;;
	source-no-raid6-benchmark) SOURCE_KERNEL_AUTHORITY_SHA=837f9237ed33393b3fd70af12ed8e989b1c20c56653721b9b849509698658a0a ;;
	source-deferred-wifi) SOURCE_KERNEL_AUTHORITY_SHA=9469c0832d135340ff7839244dbe9ef42add6edb7f66b034a4a11e434fd14041 ;;
	source-fixed-xor) SOURCE_KERNEL_AUTHORITY_SHA=d8179c297c472f6ad802685c9c40f65deaeac0f19dec43180660b9a991240acb ;;
	source-trim1) SOURCE_KERNEL_AUTHORITY_SHA=2ed229afc0bb0568c691eb512123b04d1866b95c611ef0265340c2c30f0fee57 ;;
	*) SOURCE_KERNEL_AUTHORITY_SHA= ;;
esac

case "$OUTPUT" in
	/*) ;;
	*) OUTPUT=$PWD/$OUTPUT ;;
esac

fail() {
	printf 'error: %s\n' "$*" >&2
	exit 1
}

# The launcher wallpaper digest. A configurator theme (BIRD_BACKDROP) must also
# pin the static base the browser generated, so the build proves it reproduced
# exactly those bytes.
if [ -n "${BIRD_BACKDROP:-}" ]; then
	BIRD_STATIC_BASE_SHA256=${BIRD_BACKDROP_STATIC_SHA256:-}
	printf '%s\n' "$BIRD_STATIC_BASE_SHA256" | grep -Eqx '[0-9a-f]{64}' || \
		fail 'BIRD_BACKDROP needs BIRD_BACKDROP_STATIC_SHA256 (theme.tsv static-base-sha256)'
else
	BIRD_STATIC_BASE_SHA256=e6f9ca8ef4100cdf384bc2f8f3f7b902bc83cee6c4bc36e82fbc666328b382de
fi

validate_final_launcher_static_assets() {
	FINAL_BASE=$OUTPUT/card/bird/launcher-base.xrgb
	[ -f "$FINAL_BASE" ] && [ ! -L "$FINAL_BASE" ] || \
		fail 'final-root launcher static base is missing or unsafe'
	[ "$(file_bytes "$FINAL_BASE")" -eq 852848 ] || \
		fail 'final-root launcher static base size changed'
	[ "$(sha256 "$FINAL_BASE")" = \
		${BIRD_STATIC_BASE_SHA256:-e6f9ca8ef4100cdf384bc2f8f3f7b902bc83cee6c4bc36e82fbc666328b382de} ] || \
		fail 'final-root launcher static base digest changed'
	if find "$OUTPUT/card/bird" -type f ! -path "$FINAL_BASE" \
		\( -iname '*.bmp' -o -iname '*.png' -o -iname '*.jpg' -o -iname '*.jpeg' \
			-o -iname '*.rgb' -o -iname '*.rgba' -o -iname '*.xrgb' -o -iname '*.raw' \) \
		-print -quit | grep -q .; then
		fail 'final-root launcher payload contains an unbudgeted static image'
	fi
}

case "$RELEASE_ID" in
	''|[![:alnum:]]*|*[![:alnum:]._-]*) fail "unsafe Bird release ID: $RELEASE_ID" ;;
esac
[ "${#RELEASE_ID}" -le 64 ] || fail 'Bird release ID is longer than 64 bytes'
export BIRD_RELEASE_ID="$RELEASE_ID"

# Production builds must never inherit an ambient off-tree launcher override.
# The narrowly scoped dev workflow is the only caller allowed to opt in, and
# only for its explicitly mutable release.
case "${BIRD_DEV_LOCAL_BUILD:-0}" in
	0|'') unset BIRD_LOCAL_LAUNCHER_DIR ;;
	1)
		[ "$RELEASE_ID" = dev-current ] || \
			fail 'local launcher override is restricted to dev-current'
		[ -n "${BIRD_LOCAL_LAUNCHER_DIR:-}" ] || \
			fail 'dev local build requires its private launcher directory'
		;;
	*) fail 'invalid Bird dev local-build mode' ;;
esac

BIRD_INITRAMFS_GZIP_LEVEL=${BIRD_INITRAMFS_GZIP_LEVEL:-9}
case "$BIRD_INITRAMFS_GZIP_LEVEL" in
	1|9) ;;
	*) fail 'Bird initramfs gzip level must be 1 or 9' ;;
esac
export BIRD_INITRAMFS_GZIP_LEVEL

case "${BIRD_LAUNCHER_PROFILE:-none}" in
	none|0|'') ;;
	profile|1) ;;
	deep) fail 'BIRD_PROFILE_DEEP is host-test-only' ;;
	*) fail "unknown BIRD_LAUNCHER_PROFILE mode: $BIRD_LAUNCHER_PROFILE" ;;
esac
export BIRD_LAUNCHER_PROFILE

BIRD_BUILD_PREFLIGHT_ONLY=${BIRD_BUILD_PREFLIGHT_ONLY:-0}
case "$BIRD_BUILD_PREFLIGHT_ONLY" in
	0|1) ;;
	*) fail 'invalid Bird build preflight mode' ;;
esac

sha256() {
	BIRD_SHA256_LINE=$(shasum -a 256 "$1") || return 1
	printf '%s\n' "$BIRD_SHA256_LINE" | awk '{print $1}'
}

file_bytes() {
	stat -c '%s' "$1" 2>/dev/null || stat -f '%z' "$1"
}

file_mode() {
	stat -c '%a' "$1" 2>/dev/null || stat -f '%Lp' "$1"
}

is_regular_file() {
	[ -f "$1" ] && [ ! -L "$1" ]
}

capture_source_identity() {
	BIRD_PROVENANCE_UNTRACKED=$1
	BIRD_PROVENANCE_INPUT=$2
	BIRD_CAPTURED_SOURCE_COMMIT=$(git -C "$ROOT" rev-parse --verify HEAD) ||
		fail 'could not read source commit'
	[ "${#BIRD_CAPTURED_SOURCE_COMMIT}" -eq 40 ] ||
		fail 'source commit is not a full object ID'
	case "$BIRD_CAPTURED_SOURCE_COMMIT" in
		*[!0-9a-f]*) fail 'source commit is not a lowercase hexadecimal object ID' ;;
	esac
	BIRD_CAPTURED_SOURCE_STATUS=$(
		git -C "$ROOT" status --porcelain --untracked-files=normal
	) || fail 'could not read source status'
	BIRD_PROVENANCE_UNSORTED=$BIRD_PROVENANCE_UNTRACKED.unsorted.$$
	git -C "$ROOT" ls-files --others --exclude-standard \
		>"$BIRD_PROVENANCE_UNSORTED" || fail 'could not inventory untracked sources'
	sort "$BIRD_PROVENANCE_UNSORTED" >"$BIRD_PROVENANCE_UNTRACKED" ||
		fail 'could not sort untracked sources'
	rm -f "$BIRD_PROVENANCE_UNSORTED"
	{
		printf '%s\n' "$BIRD_CAPTURED_SOURCE_STATUS"
		git -C "$ROOT" diff --binary HEAD -- || fail 'could not read source diff'
		while IFS= read -r BIRD_UNTRACKED_PATH; do
			[ -f "$ROOT/$BIRD_UNTRACKED_PATH" ] || continue
			printf 'untracked\t%s\t%s\t%s\t%s\n' "$BIRD_UNTRACKED_PATH" \
				"$(file_mode "$ROOT/$BIRD_UNTRACKED_PATH")" \
				"$(file_bytes "$ROOT/$BIRD_UNTRACKED_PATH")" \
				"$(sha256 "$ROOT/$BIRD_UNTRACKED_PATH")"
		done <"$BIRD_PROVENANCE_UNTRACKED"
	} >"$BIRD_PROVENANCE_INPUT" || fail 'could not capture source fingerprint input'
	BIRD_CAPTURED_SOURCE_DIFF_SHA=$(sha256 "$BIRD_PROVENANCE_INPUT") ||
		fail 'could not hash source fingerprint'
	rm -f "$BIRD_PROVENANCE_INPUT"
	if [ -z "$BIRD_CAPTURED_SOURCE_STATUS" ]; then
		BIRD_CAPTURED_SOURCE_STATE=clean
	else
		BIRD_CAPTURED_SOURCE_STATE=dirty:$BIRD_CAPTURED_SOURCE_DIFF_SHA
	fi
}

record_source_identity() {
	capture_source_identity "$OUTPUT/build/source-untracked.list" \
		"$OUTPUT/build/.source-fingerprint.before.$$"
	SOURCE_COMMIT=$BIRD_CAPTURED_SOURCE_COMMIT
	SOURCE_STATE=$BIRD_CAPTURED_SOURCE_STATE
}

verify_source_identity() {
	capture_source_identity "$OUTPUT/build/source-untracked.list" \
		"$OUTPUT/build/.source-fingerprint.after.$$"
	[ "$BIRD_CAPTURED_SOURCE_COMMIT" = "$SOURCE_COMMIT" ] &&
		[ "$BIRD_CAPTURED_SOURCE_STATE" = "$SOURCE_STATE" ] ||
		fail 'source tree changed while candidate bytes were being built'
}

[ -d "$SOURCE" ] || fail "mounted exact ROCKNIX release missing: $SOURCE"
is_regular_file "$SOURCE/KERNEL" || fail 'release KERNEL missing or not regular'
is_regular_file "$SOURCE/dtb.img" || fail 'release DTB missing or not regular'
is_regular_file "$SYSTEM_SOURCE" || fail 'release SYSTEM missing or not regular'
is_regular_file "$STORAGE" || fail 'bird-storage-v1 image missing or not regular'
is_regular_file "$SYSTEM_TREE/usr/bin/autostart" || fail 'extracted exact autostart missing or not regular'
is_regular_file "$OFFICIAL_INIT" || fail 'exact initramfs init missing or not regular'
is_regular_file "$JOYPAD" || fail 'exact H700 input module missing or not regular'
is_regular_file "$INIT_BUSYBOX" || fail 'exact initramfs BusyBox missing or not regular'
is_regular_file "$SYSTEM_BUSYBOX" || fail 'extracted exact SYSTEM BusyBox missing or not regular'
is_regular_file "$SYSTEM_MASK_POLICY" || fail 'hermetic SYSTEM mask policy missing or not regular'
is_regular_file "$SYSTEM_OVERRIDE_POLICY" || fail 'hermetic SYSTEM fixed-file policy missing or not regular'
is_regular_file "$PORTMASTER_ARCHIVE" || fail 'exact PortMaster archive missing or not regular'
if [ "$KERNEL_AUTHORITY" != stock ]; then
	is_regular_file "$SOURCE_KERNEL_AUTHORITY_RECORD" || \
		fail 'source-kernel authority missing or unsafe'
	[ "$(sha256 "$SOURCE_KERNEL_AUTHORITY_RECORD")" = \
		"$SOURCE_KERNEL_AUTHORITY_SHA" ] || \
		fail 'source-kernel authority changed'
fi
[ "$(sha256 "$SOURCE/KERNEL")" = "$KERNEL_SHA" ] || fail 'release KERNEL changed'
# The card source is the active release, so it may carry either DTB variant.
SOURCE_DTB_SHA=$(sha256 "$SOURCE/dtb.img")
case "$SOURCE_DTB_SHA" in
	"$DTB_SHA") ;;
	"$HDMI_OFF_DTB_SHA") is_regular_file "$HDMI_DTB_TOOL" || fail 'HDMI DTB tool missing' ;;
	*) fail 'release DTB changed' ;;
esac
# A pruned SYSTEM (build-pruned-system.sh) stands in for the accepted one only
# when its record names that accepted input and the current prune policy.
if [ -n "${BIRD_PRUNED_SYSTEM_RECORD:-}" ]; then
	is_regular_file "$BIRD_PRUNED_SYSTEM_RECORD" || fail 'pruned SYSTEM record missing'
	pruned_field() { awk -F '\t' -v k="$1" '$1 == k {print $2}' "$BIRD_PRUNED_SYSTEM_RECORD"; }
	[ "$(pruned_field schema)" = bird-pruned-system-v1 ] && \
	[ "$(pruned_field input-system-sha256)" = "$SYSTEM_SHA" ] && \
	[ "$(pruned_field prune-policy-sha256)" = \
		"$(sha256 "$ROOT/kernel/rocknix/system-prune.tsv")" ] || \
		fail 'pruned SYSTEM record does not match the accepted SYSTEM or prune policy'
	SYSTEM_SHA=$(pruned_field output-system-sha256)
	SYSTEM_PROVIDER="$SYSTEM_PROVIDER+pruned:$(pruned_field prune-policy-sha256 | cut -c1-12)"
fi
[ "$(sha256 "$SYSTEM_SOURCE")" = "$SYSTEM_SHA" ] || fail 'release SYSTEM changed'
[ "$(sha256 "$STORAGE")" = "$STORAGE_SHA" ] || fail 'reference STORAGE changed'
[ "$(sha256 "$SYSTEM_TREE/usr/bin/autostart")" = "$AUTOSTART_SHA" ] || fail 'extracted exact autostart changed'
[ "$(file_bytes "$SYSTEM_TREE/usr/bin/autostart")" = 2168 ] || fail 'extracted exact autostart size changed'
[ "$(file_mode "$SYSTEM_TREE/usr/bin/autostart")" = 755 ] || fail 'extracted exact autostart mode changed'
[ "$(sha256 "$OFFICIAL_INIT")" = "$OFFICIAL_INIT_SHA" ] || fail 'exact initramfs init changed'
[ "$(sha256 "$JOYPAD")" = "$JOYPAD_SHA" ] || fail 'exact H700 input module changed'
[ "$(sha256 "$INIT_BUSYBOX")" = "$INIT_BUSYBOX_SHA" ] || fail 'exact initramfs BusyBox changed'
[ "$(sha256 "$SYSTEM_BUSYBOX")" = "$SYSTEM_BUSYBOX_SHA" ] || fail 'extracted exact SYSTEM BusyBox changed'
for APPLET in awk chmod cmp cp mv rm stat; do
	strings -a -n 2 "$SYSTEM_BUSYBOX" | grep -Fqx "$APPLET" || \
		fail "exact SYSTEM BusyBox lacks required $APPLET applet"
done
[ "$(sha256 "$PORTMASTER_ARCHIVE")" = "$PORTMASTER_ARCHIVE_SHA" ] || fail 'exact PortMaster archive changed'
[ -x "$CLANG" ] || fail 'LLVM clang missing'
[ -x "$LLD" ] || fail 'LLVM lld missing'
[ -x "$READELF" ] || fail 'LLVM readelf missing'
python3 "$ROOT/generate-device-contract.py" \
	"$ROOT/bird-device-contract.tsv" \
	"$ROOT/launcher/bird-device-contract.h" --check \
	--suspend-policy-output \
		"$ROOT/kernel/rocknix/stock-root/bird-suspend-policy.generated.sh" \
	--sleep-policy-output "$ROOT/kernel/rocknix/stock-root/bird-sleep.conf" \
	--logind-policy-output "$ROOT/kernel/rocknix/stock-root/bird-logind.conf" || \
fail 'generated fixed-device contract is stale or invalid'
python3 "$ROOT/kernel/rocknix/validate-canonical-namespace.py" || \
	fail 'canonical namespace contract is stale or invalid'
if [ "$BIRD_BUILD_PREFLIGHT_ONLY" = 1 ]; then
	printf 'Canonical pinned-input preflight passed for release %s.\n' "$RELEASE_ID"
	exit 0
fi
[ ! -e "$OUTPUT" ] || fail "output already exists: $OUTPUT"

mkdir -p "$OUTPUT/card/bird" "$OUTPUT/card/extlinux" "$OUTPUT/build"
chmod 0755 "$OUTPUT" "$OUTPUT/card" "$OUTPUT/card/bird" \
	"$OUTPUT/card/extlinux" "$OUTPUT/build"
record_source_identity
cp -fp "$ROOT/bird-device-contract.tsv" \
	"$OUTPUT/card/bird/bird-device-contract.tsv"
chmod 0644 "$OUTPUT/card/bird/bird-device-contract.tsv"
DEVICE_CONTRACT_SHA=$(sha256 "$ROOT/bird-device-contract.tsv")
CATALOG_SHA=$(sha256 "$ROOT/launcher/catalog.generated.h")
{
	printf 'component\tmode\tflags\n'
	sh "$ROOT/kernel/rocknix/build-bird-local-binary.sh" --contract final
	printf 'initramfs\trelease\t%s\n' \
		"find . -print | LC_ALL=C sort | cpio -o --format newc --owner 0:0; gzip -n -$BIRD_INITRAMFS_GZIP_LEVEL -c"
} >"$OUTPUT/build/build-flags.tsv"

BOOT_FRAME_WORK=$OUTPUT/build/boot-frame
mkdir -p "$BOOT_FRAME_WORK"
# BIRD_BACKDROP: optional configurator theme PNG (see configurator/README.md).
if [ -n "${BIRD_BACKDROP:-}" ]; then
	[ -f "$BIRD_BACKDROP" ] && [ ! -L "$BIRD_BACKDROP" ] || \
		fail "BIRD_BACKDROP is not a regular file: $BIRD_BACKDROP"
	set -- --backdrop "$BIRD_BACKDROP" --backdrop-sha256 "$(sha256 "$BIRD_BACKDROP")"
else
	set --
fi
python3 "$ROOT/firmware/generate-launcher-bootlogo.py" \
	"$BOOT_FRAME_WORK/bird-frame-zero.bmp" \
	--contract "$OUTPUT/card/bird/boot-frame.contract" \
	--static-base-output "$OUTPUT/card/bird/launcher-base.xrgb" "$@"
set --
chmod 0644 "$OUTPUT/card/bird/boot-frame.contract" \
	"$OUTPUT/card/bird/launcher-base.xrgb"

# These five immutable provider files are deployment inputs even though they
# live inside the pinned PortMaster archive at build time and on p6 at update
# time. Materialize and verify each member so the canonical manifest can be the
# updater's sole byte contract for the installed provider.
PORTMASTER_INPUTS=$OUTPUT/build/manifest-inputs/PortMaster
mkdir -p "$PORTMASTER_INPUTS"
extract_portmaster_input() {
	NAME=$1
	MODE=$2
	EXPECTED_BYTES=$3
	EXPECTED_SHA=$4
	MEMBER=PortMaster/$NAME
	[ "$(unzip -Z1 "$PORTMASTER_ARCHIVE" "$MEMBER" | wc -l | tr -d ' ')" = 1 ] || \
		fail "PortMaster archive member is not unique: $MEMBER"
	unzip -p "$PORTMASTER_ARCHIVE" "$MEMBER" >"$PORTMASTER_INPUTS/$NAME" || \
		fail "could not extract PortMaster input: $MEMBER"
	chmod "$MODE" "$PORTMASTER_INPUTS/$NAME"
	[ "$(file_bytes "$PORTMASTER_INPUTS/$NAME")" = "$EXPECTED_BYTES" ] || \
		fail "PortMaster input size changed: $MEMBER"
	[ "$(sha256 "$PORTMASTER_INPUTS/$NAME")" = "$EXPECTED_SHA" ] || \
		fail "PortMaster input digest changed: $MEMBER"
}
extract_portmaster_input pugwash 0755 70737 "$PORTMASTER_PUGWASH_SHA"
extract_portmaster_input PortMaster.sh 0755 7356 "$PORTMASTER_SH_SHA"
extract_portmaster_input mod_ROCKNIX.txt 0644 895 "$PORTMASTER_MOD_SHA"
extract_portmaster_input funcs.txt 0644 4281 "$PORTMASTER_FUNCS_SHA"
extract_portmaster_input harbourmaster 0755 18807 "$PORTMASTER_HARBOURMASTER_SHA"

build_bird_local_binary() {
	BIRD_LOCAL_COMPONENT=$1
	BIRD_LOCAL_NAME=$2
	CLANG="$CLANG" LLD="$LLD" READELF="$READELF" \
		sh "$ROOT/kernel/rocknix/build-bird-local-binary.sh" \
		--build "$BIRD_LOCAL_COMPONENT" \
		--object "$OUTPUT/build/$BIRD_LOCAL_NAME.o" \
		--output "$OUTPUT/card/bird/$BIRD_LOCAL_NAME"
}
build_bird_local_binary final-launcher bird-launcher
build_bird_local_binary bird-policy-check bird-policy-check
build_bird_local_binary bird-pidwait bird-pidwait
build_bird_local_binary bird-fixed-controls bird-fixed-controls
build_bird_local_binary bird-mpv-controls bird-mpv-controls
build_bird_local_binary mpv-position mpv-pos.so
build_bird_local_binary bird-input-tester bird-input-tester
build_bird_local_binary bird-powerstate bird-powerstate
CLANG="$CLANG" LLD="$LLD" READELF="$READELF" SYSTEM_TREE="$SYSTEM_TREE" \
	sh "$ROOT/kernel/rocknix/build-bird-kiosk.sh" "$OUTPUT/card/bird/bird-kiosk"
chmod 0755 "$OUTPUT/card/bird/bird-kiosk"

OUTPUT="$OUTPUT" OFFICIAL_INIT="$OFFICIAL_INIT" JOYPAD="$JOYPAD" \
	BIRD_KERNEL_AUTHORITY="$KERNEL_AUTHORITY" \
	INIT_BUSYBOX="$INIT_BUSYBOX" \
	"$ROOT/kernel/rocknix/build-stock-root-early-initramfs.sh"

cp -fp "$SOURCE/KERNEL" "$OUTPUT/card/KERNEL"
if [ "$BIRD_HDMI" = on ]; then CARD_DTB_SHA=$DTB_SHA; else CARD_DTB_SHA=$HDMI_OFF_DTB_SHA; fi
rm -f "$OUTPUT/card/dtb.img"
if [ "$SOURCE_DTB_SHA" = "$CARD_DTB_SHA" ]; then
	cp -fp "$SOURCE/dtb.img" "$OUTPUT/card/dtb.img"
elif [ "$BIRD_HDMI" = off ]; then
	python3 "$HDMI_DTB_TOOL" "$SOURCE/dtb.img" "$OUTPUT/card/dtb.img" >/dev/null || \
		fail 'HDMI-off DTB derivation failed'
else
	python3 "$HDMI_DTB_TOOL" --restore "$SOURCE/dtb.img" "$OUTPUT/card/dtb.img" >/dev/null || \
		fail 'HDMI-on DTB restoration failed'
fi
chmod "$(file_mode "$SOURCE/dtb.img")" "$OUTPUT/card/dtb.img"
cp -fp "$ROOT/kernel/rocknix/stock-root/post-flash.sh" \
	"$OUTPUT/card/post-flash.sh"
cp -fp "$ROOT/kernel/rocknix/stock-root/mount-storage.sh" \
	"$OUTPUT/card/mount-storage.sh"
for FILE in 090-ui_service 999-export bird-autostart bird-journald.conf \
	essway.service rocknix.target \
	rocknix-automount.service rocknix-autostart.service \
	rocknix-report-stats.service \
	NetworkManager.service iwd.service systemd-resolved.service \
	systemd-timesyncd.service systemd-rfkill.service \
	bird-fixed-controls.service \
	bird-powerstate.service supervisor.sh run-content.sh bird-mpv-player.sh \
	prepare-ports.sh verify-portmaster-provider.sh \
	portmaster-provider.manifest.tsv fixed-storage.sh first-frame-prep.sh \
	capture-boot-state.sh \
	capture-requested-diagnostics.sh capture-stage5-state.sh \
	capture-stage5-window-counters.sh capture-stage5-window.sh \
	bird-network.sh bird-usb-link.sh bird-hwdb.sh bird-fixed-control-exit.sh \
	bird-emergency-recover.sh \
	bird-save-config.sh bird-save-config.service bird-suspend.sh \
	bird-restore-suspend-policy.sh bird-volume.sh bird-control-osd.sh \
	bird-fixed-sway.sh bird-fixed-platform.sh bird-fixed-logging.sh \
	bird-fixed-pico8.sh bird-fixed-controller.sh bird-fixed-setup.sh \
	bird-fixed-performance.sh bird-fixed-gpu-overclock.sh \
	bird-fixed-rumble.sh bird-fixed-turbo.sh \
	bird-controller-profile \
	bird-swap.conf bird-suspend-policy.generated.sh bird-sleep.conf; do
	cp -fp "$ROOT/kernel/rocknix/stock-root/$FILE" "$OUTPUT/card/bird/$FILE"
done
# Match the audio path to the exact DTB written above. The panel build
# carries no HDMI command and performs no display or sink discovery.
if [ "$BIRD_HDMI" = on ]; then
	sed 's@# BIRD_HDMI_ROUTE$@/usr/bin/hdmi_sense || exit 1@' \
		"$ROOT/kernel/rocknix/stock-root/bird-volume.sh" >"$OUTPUT/card/bird/bird-volume.sh"
	grep -Fq '/usr/bin/hdmi_sense || exit 1' "$OUTPUT/card/bird/bird-volume.sh" || \
		fail 'HDMI audio route missing'
fi
cp -fp "$ROOT/kernel/rocknix/stock-root/mpv-input.conf" \
	"$OUTPUT/card/bird/mpv-input.conf"
# The on-device library indexer and the catalogue format it shares with the
# launcher build. Python runs only in the background after boot.
cp -fp "$ROOT/bird-log-prune.py" "$OUTPUT/card/bird/bird-log-prune.py"
cp -fp "$ROOT/bird-library-index.py" "$OUTPUT/card/bird/bird-library-index.py"
cp -fp "$ROOT/generate-launcher-catalog.py" \
	"$OUTPUT/card/bird/generate-launcher-catalog.py"
chmod 0755 "$OUTPUT/card/bird/bird-library-index.py" "$OUTPUT/card/bird/bird-log-prune.py"
chmod 0644 "$OUTPUT/card/bird/generate-launcher-catalog.py"
python3 -m py_compile "$OUTPUT/card/bird/bird-library-index.py" "$OUTPUT/card/bird/bird-log-prune.py" \
	"$OUTPUT/card/bird/generate-launcher-catalog.py" || \
	fail 'background Python helpers do not compile'
rm -rf "$OUTPUT/card/bird/__pycache__"
cp -fp "$ROOT/kernel/rocknix/stock-root/extlinux.conf" \
	"$OUTPUT/card/extlinux/extlinux.conf"
touch "$OUTPUT/card/SYSTEM"

# These three generated runtime files must agree with the manifest release.
# Their committed sources retain v6.23 as the accepted direct-test default;
# only candidate output is specialized for a selected immutable release ID.
sed "s#v6\.23#$RELEASE_ID#g" \
	"$ROOT/kernel/rocknix/stock-root/extlinux.conf" \
	>"$OUTPUT/card/extlinux/extlinux.conf"
sed "s#^RELEASE_ID=v6\.23\$#RELEASE_ID=$RELEASE_ID#" \
	"$ROOT/kernel/rocknix/stock-root/supervisor.sh" \
	>"$OUTPUT/card/bird/supervisor.sh"
chmod 0644 "$OUTPUT/card/SYSTEM"
chmod 0755 "$OUTPUT/card/post-flash.sh" "$OUTPUT/card/mount-storage.sh" \
	"$OUTPUT/card/bird/090-ui_service" \
	"$OUTPUT/card/bird/999-export" \
	"$OUTPUT/card/bird/supervisor.sh" "$OUTPUT/card/bird/run-content.sh" \
	"$OUTPUT/card/bird/bird-mpv-player.sh" \
	"$OUTPUT/card/bird/prepare-ports.sh" \
	"$OUTPUT/card/bird/verify-portmaster-provider.sh" \
	"$OUTPUT/card/bird/fixed-storage.sh" \
	"$OUTPUT/card/bird/first-frame-prep.sh" \
	"$OUTPUT/card/bird/capture-boot-state.sh" \
	"$OUTPUT/card/bird/capture-requested-diagnostics.sh" \
	"$OUTPUT/card/bird/capture-stage5-state.sh" \
	"$OUTPUT/card/bird/capture-stage5-window-counters.sh" \
	"$OUTPUT/card/bird/capture-stage5-window.sh" \
	"$OUTPUT/card/bird/bird-network.sh" \
	"$OUTPUT/card/bird/bird-usb-link.sh" \
	"$OUTPUT/card/bird/bird-hwdb.sh" \
	"$OUTPUT/card/bird/bird-fixed-control-exit.sh" \
	"$OUTPUT/card/bird/bird-emergency-recover.sh" \
	"$OUTPUT/card/bird/bird-save-config.sh" \
	"$OUTPUT/card/bird/bird-suspend.sh" \
	"$OUTPUT/card/bird/bird-restore-suspend-policy.sh" \
	"$OUTPUT/card/bird/bird-volume.sh" \
	"$OUTPUT/card/bird/bird-control-osd.sh" \
	"$OUTPUT/card/bird/bird-autostart" \
	"$OUTPUT/card/bird/bird-fixed-sway.sh" \
	"$OUTPUT/card/bird/bird-fixed-platform.sh" \
	"$OUTPUT/card/bird/bird-fixed-logging.sh" \
	"$OUTPUT/card/bird/bird-fixed-pico8.sh" \
	"$OUTPUT/card/bird/bird-fixed-controller.sh" \
	"$OUTPUT/card/bird/bird-fixed-setup.sh" \
	"$OUTPUT/card/bird/bird-fixed-performance.sh" \
	"$OUTPUT/card/bird/bird-fixed-gpu-overclock.sh" \
	"$OUTPUT/card/bird/bird-fixed-rumble.sh" \
	"$OUTPUT/card/bird/bird-fixed-turbo.sh"

for SCRIPT in "$OUTPUT/card/post-flash.sh" \
	"$OUTPUT/card/mount-storage.sh" \
	"$OUTPUT/card/bird/090-ui_service" \
	"$OUTPUT/card/bird/999-export" \
	"$OUTPUT/card/bird/supervisor.sh" \
	"$OUTPUT/card/bird/run-content.sh" \
	"$OUTPUT/card/bird/prepare-ports.sh" \
	"$OUTPUT/card/bird/verify-portmaster-provider.sh" \
	"$OUTPUT/card/bird/fixed-storage.sh" \
	"$OUTPUT/card/bird/first-frame-prep.sh" \
	"$OUTPUT/card/bird/capture-boot-state.sh" \
	"$OUTPUT/card/bird/capture-requested-diagnostics.sh" \
	"$OUTPUT/card/bird/capture-stage5-state.sh" \
	"$OUTPUT/card/bird/capture-stage5-window-counters.sh" \
	"$OUTPUT/card/bird/capture-stage5-window.sh" \
	"$OUTPUT/card/bird/bird-network.sh" \
	"$OUTPUT/card/bird/bird-usb-link.sh" \
	"$OUTPUT/card/bird/bird-hwdb.sh" \
	"$OUTPUT/card/bird/bird-fixed-control-exit.sh" \
	"$OUTPUT/card/bird/bird-emergency-recover.sh" \
	"$OUTPUT/card/bird/bird-save-config.sh" \
	"$OUTPUT/card/bird/bird-suspend.sh" \
	"$OUTPUT/card/bird/bird-restore-suspend-policy.sh" \
	"$OUTPUT/card/bird/bird-volume.sh" \
	"$OUTPUT/card/bird/bird-control-osd.sh" \
	"$OUTPUT/card/bird/bird-autostart" \
	"$OUTPUT/card/bird/bird-fixed-sway.sh" \
	"$OUTPUT/card/bird/bird-fixed-platform.sh" \
	"$OUTPUT/card/bird/bird-fixed-logging.sh" \
	"$OUTPUT/card/bird/bird-fixed-pico8.sh" \
	"$OUTPUT/card/bird/bird-fixed-controller.sh" \
	"$OUTPUT/card/bird/bird-fixed-setup.sh" \
	"$OUTPUT/card/bird/bird-fixed-performance.sh" \
	"$OUTPUT/card/bird/bird-fixed-gpu-overclock.sh" \
	"$OUTPUT/card/bird/bird-fixed-rumble.sh" \
	"$OUTPUT/card/bird/bird-fixed-turbo.sh"; do
	bash -n "$SCRIPT" || fail "shell syntax failed: $SCRIPT"
done
bash -n "$OUTPUT/card/bird/bird-suspend-policy.generated.sh" || \
	fail 'generated suspend policy shell syntax failed'
chmod 0644 "$OUTPUT/card/bird/portmaster-provider.manifest.tsv"
chmod 0644 "$OUTPUT/card/bird/bird-suspend-policy.generated.sh" \
	"$OUTPUT/card/bird/bird-sleep.conf" \
	"$OUTPUT/card/bird/bird-journald.conf" \
	"$OUTPUT/card/bird/bird-controller-profile"
[ "$(file_mode "$OUTPUT/card/bird/verify-portmaster-provider.sh")" = 755 ] || \
	fail 'PortMaster provider verifier mode changed'
[ "$(file_mode "$OUTPUT/card/bird/portmaster-provider.manifest.tsv")" = 644 ] || \
	fail 'PortMaster provider manifest mode changed'
[ "$(file_mode "$OUTPUT/card/bird/bird-suspend-policy.generated.sh")" = 644 ] || \
	fail 'generated suspend policy mode changed'
[ "$(file_mode "$OUTPUT/card/bird/bird-sleep.conf")" = 644 ] || \
	fail 'systemd sleep policy mode changed'
[ "$(file_mode "$OUTPUT/card/bird/bird-journald.conf")" = 644 ] || \
	fail 'journald policy mode changed'
[ "$(file_mode "$OUTPUT/card/bird/bird-controller-profile")" = 644 ] || \
	fail 'fixed controller profile mode changed'

[ "$(sha256 "$OUTPUT/card/KERNEL")" = "$KERNEL_SHA" ] || fail 'copied KERNEL changed'
[ "$(sha256 "$OUTPUT/card/dtb.img")" = "$CARD_DTB_SHA" ] || fail 'copied DTB changed'
grep -q 'runemu.sh' "$OUTPUT/card/bird/run-content.sh" || fail 'ROCKNIX dispatcher missing'
grep -Fq '/storage/roms/A2600/*)' "$OUTPUT/card/bird/run-content.sh" || \
	fail 'canonical ROM provider mapping missing'
if grep -Fq '*/ROMS/A2600/*)' "$OUTPUT/card/bird/run-content.sh"; then
	fail 'legacy ROM provider mapping remains active'
fi
grep -q 'PortMaster.zip' "$OUTPUT/card/bird/prepare-ports.sh" || fail 'exact PortMaster bootstrap missing'
grep -Fq 'FIXED_STORAGE=/flash/bird/fixed-storage.sh' \
	"$OUTPUT/card/bird/prepare-ports.sh" || \
	fail 'immutable fixed storage repair path missing'
grep -Fq 'PROVIDER_MANIFEST=/flash/bird/portmaster-provider.manifest.tsv' \
	"$OUTPUT/card/bird/prepare-ports.sh" || \
	fail 'immutable PortMaster provider manifest integration missing'
grep -Fq 'PROVIDER_VERIFIER=/flash/bird/verify-portmaster-provider.sh' \
	"$OUTPUT/card/bird/prepare-ports.sh" || \
	fail 'immutable PortMaster provider verifier integration missing'
grep -Fq 'schema	bird-portmaster-provider-v1' \
	"$OUTPUT/card/bird/portmaster-provider.manifest.tsv" || \
	fail 'exact PortMaster provider manifest missing'
grep -Fq 'provider_install_checkpoint_valid' \
	"$OUTPUT/card/bird/prepare-ports.sh" || \
	fail 'PortMaster transactional installation checkpoint missing'
if grep -Fq 'provider_checkpoint "$PORTMASTER"' \
	"$OUTPUT/card/bird/prepare-ports.sh"; then
	fail 'PortMaster provider verification returned to a launch path'
fi
grep -Fq 'preserving it without replacement' \
	"$OUTPUT/card/bird/prepare-ports.sh" || \
	fail 'PortMaster unverified-provider preservation gate missing'
if grep -Fq 'rm -rf "$PORTMASTER"' \
	"$OUTPUT/card/bird/prepare-ports.sh"; then
	fail 'PortMaster runtime still deletes an installed provider'
fi
grep -q '^VOLUME_UP ignore$' "$OUTPUT/card/bird/mpv-input.conf" || fail 'MPV volume policy missing'
if grep -q '^GAMEPAD_' "$OUTPUT/card/bird/mpv-input.conf"; then
	fail 'MPV policy still contains a second gamepad translation path'
fi
grep -Fq -- '--input-gamepad=no' "$OUTPUT/card/bird/bird-mpv-player.sh" || \
	fail 'MPV SDL gamepad path is not disabled'
grep -Fq -- '--input-default-bindings=no' \
	"$OUTPUT/card/bird/bird-mpv-player.sh" || \
	fail 'MPV default input path is not disabled'
grep -Fq -- '--term-osd=no' "$OUTPUT/card/bird/bird-mpv-player.sh" || \
	fail 'MPV release terminal status suppression is missing'
grep -Fq -- '--msg-level=all=warn' "$OUTPUT/card/bird/bird-mpv-player.sh" || \
	fail 'MPV release warning/error policy is missing'
grep -Fq 'BIRD_MPV_TRACE' "$OUTPUT/card/bird/bird-mpv-player.sh" || \
	fail 'MPV trace-mode diagnostic override is missing'
grep -Fq 'KIOSK_PROGRAM=${BIRD_KIOSK_PROGRAM:-/flash/bird/bird-kiosk}' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'kiosk compositor path missing'
[ "$(file_mode "$OUTPUT/card/bird/bird-kiosk")" = 755 ] || \
	fail 'kiosk compositor mode changed'
grep -Fq '/flash/bird/bird-mpv-controls' \
	"$OUTPUT/card/bird/bird-mpv-player.sh" || \
	fail 'fixed MPV controls are not launched'
grep -Fq 'set_kill set "mpv"' "$OUTPUT/card/bird/bird-mpv-player.sh" || \
	fail 'MPV fake-suspend process publication is missing'
grep -Fq 'set_kill stop' "$OUTPUT/card/bird/bird-mpv-player.sh" || \
	fail 'MPV fake-suspend process cleanup is missing'
grep -Fq 'run_managed "$MPV_PLAYER" "$CONTENT"' \
	"$OUTPUT/card/bird/run-content.sh" || \
	fail 'content runner does not use the fixed MPV player'
grep -Fq -- '--input-conf=/flash/bird/mpv-input.conf' \
	"$OUTPUT/card/bird/bird-mpv-player.sh" || fail 'MPV input policy missing'
grep -Fq -- '--watch-later-dir=/dev/null --script=/flash/bird/mpv-pos.so' \
	"$OUTPUT/card/bird/bird-mpv-player.sh" || fail 'MPV isolated resume policy missing'
grep -q "s#/mnt/mmc/MUOS/PortMaster#/storage/roms/ports/PortMaster#g" \
	"$OUTPUT/card/bird/run-content.sh" || fail 'legacy PortMaster path translation missing'
grep -q 'ExecStart=/flash/bird/fixed-storage.sh' \
	"$OUTPUT/card/bird/rocknix-automount.service" || fail 'fixed storage unit missing'
grep -q '^DefaultDependencies=no$' \
	"$OUTPUT/card/bird/essway.service" || fail 'early Bird ordering missing'
grep -q '^After=rocknix-automount.service graphical.target$' \
	"$OUTPUT/card/bird/essway.service" || fail 'stable supervisor boundary missing'
grep -q '^ExecStartPre=/flash/bird/first-frame-prep.sh$' \
	"$OUTPUT/card/bird/essway.service" || \
	fail 'immutable first-frame preparation path missing'
grep -q '^Wants=.*essway.service' \
	"$OUTPUT/card/bird/rocknix.target" || fail 'early Bird target request missing'
grep -q '^BindPaths=/dev/null:/dev/console$' \
	"$OUTPUT/card/bird/rocknix-autostart.service" || fail 'autostart console isolation missing'
grep -q 'exec /flash/bird/bird-autostart' \
	"$OUTPUT/card/bird/rocknix-autostart.service" || fail 'fixed autostart coordinator missing'
grep -q '^BIRD_AUTOSTART_REVISION=bird-fixed-autostart-v2$' \
	"$OUTPUT/card/bird/bird-autostart" || fail 'fixed autostart revision missing'
grep -q '\$FLASH_ROOT/bird-fixed-gpu-overclock.sh' \
	"$OUTPUT/card/bird/bird-autostart" || \
	fail 'fixed H700 GPU policy missing'
grep -Fq 'run_step audio "$FLASH_ROOT/bird-volume.sh" boot' "$OUTPUT/card/bird/bird-autostart" || \
	fail 'fixed audio preparation missing'
grep -q '\$FLASH_ROOT/999-export' "$OUTPUT/card/bird/bird-autostart" || \
	fail 'application milestone coordinator step missing'
if grep -Eq 'autostart/(common|quirks)/\[\*\]|(^|[^[:alnum:]_])date([^[:alnum:]_]|$)|tocon|systemctl' \
	"$OUTPUT/card/bird/bird-autostart"; then
	fail 'generic autostart discovery or helper remained'
fi
grep -q '^ConditionPathExists=/run/bird/network-request$' \
	"$OUTPUT/card/bird/NetworkManager.service" || fail 'NetworkManager gate missing'
grep -q '^ConditionPathExists=/run/bird/network-request$' \
	"$OUTPUT/card/bird/systemd-resolved.service" || fail 'resolver gate missing'
grep -q '^ConditionPathExists=/run/bird/network-request$' \
	"$OUTPUT/card/bird/systemd-timesyncd.service" || fail 'time sync gate missing'
grep -q '^ConditionPathExists=/run/bird/network-request$' \
	"$OUTPUT/card/bird/systemd-rfkill.service" || fail 'rfkill gate missing'
grep -q 'systemd-resolved.service systemd-timesyncd.service' \
	"$OUTPUT/card/bird/bird-network.sh" || fail 'network release missing'
grep -q 'systemd-rfkill.service' \
	"$OUTPUT/card/bird/bird-network.sh" || fail 'rfkill release missing'
grep -q '/usr/bin/nm-online -q --timeout=10' \
	"$OUTPUT/card/bird/bird-network.sh" || fail 'network readiness join missing'
grep -q '/usr/bin/nmcli -w 30 connection up' \
	"$OUTPUT/card/bird/bird-network.sh" || fail 'saved Wi-Fi activation missing'
grep -q 'device wifi rescan' \
	"$OUTPUT/card/bird/bird-network.sh" || fail 'Wi-Fi scan barrier missing'
grep -q 'systemd-rfkill.socket' \
	"$OUTPUT/card/mount-storage.sh" || fail 'rfkill activation socket remained'
grep -q '^After=rocknix-autostart.service$' \
	"$OUTPUT/card/bird/rocknix-report-stats.service" || fail 'event-ordered snapshot missing'
grep -Fq 'ConditionPathExists=|/storage/bird-data/Bird/boot-diagnostics.request' \
	"$OUTPUT/card/bird/rocknix-report-stats.service" || \
	fail 'ordinary-boot snapshot gate missing'
grep -Fq 'ConditionPathExists=|/storage/bird-data/Bird/stage5-idle-window.request' \
	"$OUTPUT/card/bird/rocknix-report-stats.service" || \
	fail 'Stage 5 snapshot gate missing'
grep -q '^Type=simple$' \
	"$OUTPUT/card/bird/rocknix-report-stats.service" || fail 'nonblocking snapshot missing'
grep -q '^RuntimeMaxSec=120s$' \
	"$OUTPUT/card/bird/rocknix-report-stats.service" || fail 'bounded snapshot runtime missing'
grep -q '^ExecStart=/flash/bird/capture-requested-diagnostics.sh$' \
	"$OUTPUT/card/bird/rocknix-report-stats.service" || \
	fail 'immutable diagnostic dispatcher missing'
grep -q 'timeout 2s pactl info' \
	"$OUTPUT/card/bird/capture-boot-state.sh" || fail 'bounded audio diagnostic missing'
grep -q 'stock-root-boot-state-\$BOOT_ID.log' \
	"$OUTPUT/card/bird/capture-boot-state.sh" || \
	fail 'boot-scoped snapshot publication missing'
grep -Fq 'STAGE5_CAPTURE=${BIRD_STAGE5_CAPTURE:-/flash/bird/capture-stage5-window.sh}' \
	"$OUTPUT/card/bird/capture-requested-diagnostics.sh" || \
	fail 'standalone Stage 5 acquisition missing'
grep -Fq 'BOOT_CAPTURE=${BIRD_BOOT_DIAGNOSTICS_CAPTURE:-/flash/bird/capture-boot-state.sh}' \
	"$OUTPUT/card/bird/capture-requested-diagnostics.sh" || \
	fail 'broad snapshot dispatch missing'
grep -Fq '"$COUNTERS" start' \
	"$OUTPUT/card/bird/capture-stage5-window.sh" || \
	fail 'Stage 5 idle start sample missing'
grep -Fq '"$COUNTERS" end' \
	"$OUTPUT/card/bird/capture-stage5-window.sh" || \
	fail 'Stage 5 idle end sample missing'
if grep -q 'stage5-idle-window.request' \
	"$OUTPUT/card/bird/capture-boot-state.sh"; then
	fail 'broad snapshot still owns the Stage 5 window'
fi
grep -Fq 'bird_stage5_window_version=2 mode=%s' \
	"$OUTPUT/card/bird/capture-stage5-window-counters.sh" || \
	fail 'Stage 5 window counter revision missing'
grep -Fq 'bird_stage5_snapshot_version=1 label=%s' \
	"$OUTPUT/card/bird/capture-stage5-state.sh" || \
	fail 'Stage 5 snapshot revision missing'
grep -q "^  LINUX /bird-releases/$RELEASE_ID/KERNEL$" \
	"$OUTPUT/card/extlinux/extlinux.conf" || fail 'versioned KERNEL selector missing'
grep -q "^  INITRD /bird-releases/$RELEASE_ID/bird-initramfs.cpio.gz$" \
	"$OUTPUT/card/extlinux/extlinux.conf" || fail 'versioned early initramfs selector missing'
grep -q "^  FDT /bird-releases/$RELEASE_ID/dtb.img$" \
	"$OUTPUT/card/extlinux/extlinux.conf" || fail 'versioned DTB selector missing'
grep -Fq "bird_release=$RELEASE_ID" \
	"$OUTPUT/card/extlinux/extlinux.conf" || fail 'release identity missing from kernel command line'
if grep -Fq 'console=ttyS0,115200' \
		"$OUTPUT/card/extlinux/extlinux.conf"; then
	fail 'production selector unexpectedly enables the diagnostic serial console'
fi
[ "$(awk '{ for (field = 1; field <= NF; field++) if ($field == "fbcon=map:1") { count++; if ($1 == "APPEND") append++ } } END { print (count + 0) ":" (append + 0) }' \
	"$OUTPUT/card/extlinux/extlinux.conf")" = 1:1 ] || \
	fail 'active selector must map fbcon away from the fixed panel exactly once'
[ "$(awk '{ for (field = 1; field <= NF; field++) if ($field == "vt.global_cursor_default=0") { count++; if ($1 == "APPEND") append++ } } END { print (count + 0) ":" (append + 0) }' \
	"$OUTPUT/card/extlinux/extlinux.conf")" = 1:1 ] || \
	fail 'active selector must disable the VT cursor exactly once'
if grep -Eq 'KERNEL\.fallback|extlinux\.fallback|BIRD_LOADER_(SELECTOR|KERNEL|DTB)_SHA|reboot -f' \
		"$OUTPUT/build/early-initramfs/payload/bird-release-loader.sh"; then
	fail 'alternate-boot machinery remained in release loader'
fi
grep -Fq 'bird_loader_record_failure "$1"' \
	"$OUTPUT/build/early-initramfs/payload/bird-release-loader.sh" || \
	fail 'durable boot-failure recording missing from release loader'
grep -Fq '"$BIRD_LOADER_BUSYBOX" stat -Lt "$@"' \
	"$OUTPUT/build/early-initramfs/payload/bird-release-loader.sh" || \
	fail 'release loader does not use the pinned ROCKNIX BusyBox stat contract'
grep -Fq 'stat -Lt ' "$OFFICIAL_INIT" || \
	fail 'pinned ROCKNIX init no longer proves the selected BusyBox stat contract'
grep -Fq 'bird_loader_bytes "$@"' "$OUTPUT/card/post-flash.sh" || \
	fail 'post-flash runtime verifier does not reuse the release-loader byte contract'
if grep -Fq "stat -c" "$OUTPUT/card/post-flash.sh"; then
	fail 'host-only GNU stat syntax leaked into the initramfs post-flash hook'
fi
grep -Fq 'if ! . /bird-release-loader.sh; then' \
	"$OUTPUT/build/early-initramfs/payload/init" || fail 'versioned release loader missing'
grep -Fq 'while :; do sleep 3600; done' \
	"$OUTPUT/build/early-initramfs/payload/init" || fail 'release-loader fatal boundary missing'
if grep -q '/flash/post-flash.sh' "$OUTPUT/build/early-initramfs/payload/init"; then
	fail 'top-level mutable boot hook remained in versioned init'
fi
if grep -Eq 'boot-attempt|write_attempts|fallback_boot|extlinux\.fallback' \
		"$OUTPUT/card/post-flash.sh"; then
	fail 'boot retry or fallback machinery remained in post-flash'
fi
grep -Fq '$BUSYBOX kill -0 "$PID"' \
	"$OUTPUT/build/early-initramfs/payload/bird-early.sh" || \
	fail 'persistent early owner validation missing'
grep -Fq '[ -s "$STORAGE_MARKER" ]' \
	"$OUTPUT/build/early-initramfs/payload/bird-early.sh" || \
	fail 'storage anchor readiness barrier missing'
grep -Fq "printf '%s\\n' ready >&4" \
	"$OUTPUT/build/early-initramfs/payload/bird-early.sh" || \
	fail 'explicit storage readiness signal missing'
grep -Fq '/bird-early.sh watchdog >/dev/null 2>&1 &' \
	"$OUTPUT/build/early-initramfs/payload/bird-early.sh" || \
	fail 'pre-launch storage watchdog missing'
grep -Fq 'storage-anchor-ready >"$WATCHDOG_DISARM"' \
	"$OUTPUT/build/early-initramfs/payload/bird-early.sh" || \
	fail 'verified storage-anchor watchdog disarm missing'
grep -Fq 'status=fatal reason=storage-readiness-timeout' \
	"$OUTPUT/build/early-initramfs/payload/bird-early.sh" || \
	fail 'storage watchdog failure classification missing'
grep -Fq 'section=mounts' \
	"$OUTPUT/build/early-initramfs/payload/bird-early.sh" || \
	fail 'storage watchdog live-state capture missing'
grep -Fq '/flash/bird-watchdog-failure.txt' \
	"$OUTPUT/build/early-initramfs/payload/bird-early.sh" || \
	fail 'storage watchdog p1 fallback missing'
grep -Fq '$BUSYBOX poweroff -f' \
	"$OUTPUT/build/early-initramfs/payload/bird-early.sh" || \
	fail 'storage watchdog bounded poweroff missing'
if grep -Eq 'final-root storage signalled|storage anchor acknowledged|persistent-owner uptime|log_leds root-ready|log_leds handoff([[:space:]]|$)' \
	"$OUTPUT/build/early-initramfs/payload/bird-early.sh"; then
	fail 'normal-success early diagnostics remained'
fi
grep -q 'final-root timeout retired' \
	"$OUTPUT/build/early-initramfs/payload/bird-early.sh" || \
	fail 'failed early launcher retirement missing'
grep -q '/sysroot/storage/bird-data' \
	"$ROOT/launcher/bird-launcher.c" || \
	fail 'post-prepare_sysroot storage path missing'
grep -Fq 'mount --move /birddata /run/bird-data' \
	"$OUTPUT/card/mount-storage.sh" || \
	fail 'acyclic real data mount missing'
grep -Fq 'mount --bind /run/bird-data /storage/bird-data' \
	"$OUTPUT/card/mount-storage.sh" || \
	fail 'published data bind missing'
if grep -Eq '^mount --move /birddata /storage(/|[[:space:]])' \
	"$OUTPUT/card/mount-storage.sh"; then
	fail 'real data mount moved beneath its loop-backed filesystem'
fi
if grep -Eq '^[[:space:]]*chmod[[:space:]]' \
	"$OUTPUT/card/mount-storage.sh"; then
	fail 'mount-storage depends on unavailable initramfs chmod'
fi
if grep -Fq 'chmod 0755' \
	"$OUTPUT/card/mount-storage.sh"; then
	fail 'immutable executable publication transaction remained'
fi
grep -Fq 'system_busybox chmod 0644' \
	"$OUTPUT/card/mount-storage.sh" || \
	fail 'SYSTEM BusyBox data-mode transaction missing'
grep -Fq 'ensure_policy /flash/bird/bird-swap.conf /storage/.config/swap.conf' \
	"$OUTPUT/card/mount-storage.sh" || \
	fail 'mutable ROCKNIX memory policy publication missing'
if grep -Fq '"/storage/bird-data/Bird/state/$FILE"' \
	"$OUTPUT/card/mount-storage.sh"; then
	fail 'immutable final-root publication remained'
fi
grep -Fq 'if [ "${BOOT_STEP}" = "mount_storage" ]; then' \
	"$OUTPUT/build/early-initramfs/payload/init" || \
	fail 'mount-storage failure boundary missing'
grep -Fq 'status=failed step=mount_storage' \
	"$OUTPUT/build/early-initramfs/payload/init" || \
	fail 'mount-storage failure evidence missing'
grep -Fq 'mount-storage-latest.log' \
	"$OUTPUT/build/early-initramfs/payload/init" || \
	fail 'mount-storage failure log path missing'
grep -Fq '/usr/bin/busybox mount --move /run /sysroot/run' \
	"$OUTPUT/build/early-initramfs/payload/init" || \
	fail 'final-root /run mount-tree handoff missing'
grep -q 'mknod -m 0600.*STORAGE_SIGNAL.* p' \
	"$OUTPUT/build/early-initramfs/payload/bird-early.sh" || \
	fail 'supported FIFO creation applet missing'
if grep -q '^/bird-early.sh resume$' \
	"$OUTPUT/build/early-initramfs/payload/init"; then
	fail 'obsolete chroot bridge remained'
fi
grep -q 'power_supply/battery/status' \
	"$ROOT/launcher/bird-launcher.c" || fail 'battery indicator missing'
grep -q 'pidfd_open' \
	"$ROOT/launcher/bird-pidwait.c" || fail 'pidfd waiter missing'
grep -q 'power supplies' \
	"$OUTPUT/card/bird/capture-boot-state.sh" || fail 'power snapshot missing'
grep -q 'mount --bind "$ROM_SOURCE" "$ROM_TARGET"' \
	"$OUTPUT/card/bird/fixed-storage.sh" || fail 'fixed ROM bind missing'
grep -q 'application-contract-ready' \
	"$OUTPUT/card/bird/999-export" || fail 'application milestone missing'
grep -q '^CONTRACT_REVISION=bird-application-v1$' \
	"$OUTPUT/card/bird/999-export" || fail 'application contract revision missing'
grep -q '^PLATFORM_STAGE=/run/bird/fixed-platform$' \
	"$OUTPUT/card/bird/999-export" || fail 'fixed platform readiness input missing'
grep -q '^SWAY_STAGE=/run/bird/fixed-sway$' \
	"$OUTPUT/card/bird/999-export" || fail 'fixed Sway readiness input missing'
grep -Fq 'text_files_match "$PLATFORM_STAGE/$PROFILE_NAME" "$PROFILE_DIR/$PROFILE_NAME"' \
	"$OUTPUT/card/bird/999-export" || fail 'fixed platform readiness validation missing'
grep -Fq 'text_files_match "$SWAY_STAGE/config" "$SWAY_CONFIG"' \
	"$OUTPUT/card/bird/999-export" || fail 'fixed Sway config validation missing'
grep -Fq 'text_files_match "$SWAY_STAGE/095-sway" "$SWAY_PROFILE"' \
	"$OUTPUT/card/bird/999-export" || fail 'fixed Sway profile validation missing'
grep -Fq 'mv -f "$READY_TMP" "$READY"' \
	"$OUTPUT/card/bird/999-export" || fail 'atomic application marker publication missing'
grep -q '\$FLASH_ROOT/999-export' \
	"$OUTPUT/card/bird/bird-autostart" || fail 'application milestone step missing'
grep -q 'wait_application_contract' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'early selection queue missing'
grep -q '^APPLICATION_CONTRACT_REVISION=bird-application-v1$' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'dispatcher application revision missing'
grep -q 'contract_revision=$APPLICATION_CONTRACT_REVISION' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'dispatcher revision validation missing'
grep -Fq 'wait_application_contract && . /etc/profile; then' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'post-contract profile refresh missing'
grep -q 'ExecStart=/flash/bird/supervisor.sh' \
	"$OUTPUT/card/bird/essway.service" || fail 'Bird UI unit missing'
grep -Fq 'LAUNCHER=/flash/bird/bird-launcher' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'immutable final-root launcher path missing'
grep -Fq 'RUNNER=/flash/bird/run-content.sh' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'immutable content dispatcher path missing'
grep -Fq 'PIDWAIT=/flash/bird/bird-pidwait' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'immutable supervisor waiter path missing'
grep -Fq 'EXPECTED='\''UI_SERVICE="essway.service"'\''' \
	"$OUTPUT/card/bird/090-ui_service" || fail 'boot compositor deferral missing'
grep -Fq '[ "$FIRST" = "$EXPECTED" ]' \
	"$OUTPUT/card/bird/090-ui_service" || fail 'UI profile idempotency missing'
grep -q '^JobTimeoutAction=reboot-force$' \
	"$OUTPUT/card/bird/rocknix.target" || fail 'target watchdog missing'
grep -q 'queue_pending_launch' \
	"$ROOT/launcher/bird-launcher.c" || fail 'pre-storage selection queue missing'
grep -q '^Wants=.*input.service.*powerstate.service' \
	"$OUTPUT/card/bird/rocknix.target" || fail 'fixed control/power target requests missing'
grep -q 'ExecStart=/flash/bird/bird-fixed-controls$' \
	"$OUTPUT/card/bird/bird-fixed-controls.service" || fail 'fixed controls unit missing'
grep -q 'ExecStart=/flash/bird/bird-powerstate$' \
	"$OUTPUT/card/bird/bird-powerstate.service" || fail 'fixed powerstate unit missing'
grep -q '^After=local-fs.target$' \
	"$OUTPUT/card/bird/bird-powerstate.service" || fail 'fixed powerstate ordering changed'
if grep -Eq '^(After|Before|Wants|Requires)=.*essway\.service' \
	"$OUTPUT/card/bird/bird-powerstate.service"; then
	fail 'fixed powerstate recreates the graphical target ordering cycle'
fi
grep -Fq '!state->select_held || !state->start_held' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'Bird exit chord missing'
grep -Fq '#define EMERGENCY_HELPER "/flash/bird/bird-emergency-recover.sh"' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'Bird emergency helper path missing'
grep -Fq 'state->menu_held' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'Bird emergency chord missing'
grep -Fq 'restart --no-block essway.service' \
	"$OUTPUT/card/bird/bird-emergency-recover.sh" || fail 'Bird emergency UI restart missing'
grep -Fq '#define VOLUME_PROGRAM "/flash/bird/bird-volume.sh"' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'unmuting volume wrapper missing'
grep -Fq '#define OSD_PROGRAM "/flash/bird/bird-control-osd.sh"' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'immutable control OSD path missing'
grep -Fq '#define EXIT_HELPER "/flash/bird/bird-fixed-control-exit.sh"' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'immutable control exit path missing'
grep -Fq 'set-sink-mute @DEFAULT_SINK@ 0' \
	"$OUTPUT/card/bird/bird-volume.sh" || fail 'default audio sink unmute missing'
grep -Fq "iface=CARD,name='Headphone Jack'" \
	"$OUTPUT/card/bird/bird-volume.sh" || fail 'headphone route inspection missing'
grep -Fq "cset \"name='Speaker Switch'\"" \
	"$OUTPUT/card/bird/bird-volume.sh" || fail 'speaker route reconciliation missing'
grep -Fq 'pactl get-sink-volume @DEFAULT_SINK@' \
	"$OUTPUT/card/bird/bird-volume.sh" || fail 'no-op audio volume inspection missing'
grep -Fq 'must never prevent a game' \
	"$OUTPUT/card/bird/bird-volume.sh" || fail 'nonfatal audio policy contract missing'
if grep -Fq 'suspend-sink' "$OUTPUT/card/bird/bird-volume.sh"; then
	fail 'rejected codec prewake remains in audio policy'
fi
if grep -Fq 'bird-volume.sh' "$OUTPUT/card/bird/999-export"; then
	fail 'application contract still performs an unnecessary audio restore'
fi
grep -Fq '/flash/bird/bird-volume.sh restore' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'per-launch audio policy missing'
grep -Fq 'PORT_PREP=/flash/bird/prepare-ports.sh' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'immutable PortMaster preparation path missing'
grep -Fq 'NETWORK=/flash/bird/bird-network.sh' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'immutable network helper path missing'
grep -Fq "bird-content-guard /flash/bird/bird-pidwait" \
	"$OUTPUT/card/bird/run-content.sh" || fail 'immutable content guard waiter path missing'
grep -Fq '/flash/bird/bird-fixed-control-exit.sh "$NETWORK"' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'immutable guard exit path missing'
grep -Fq 'pactl get-sink-mute @DEFAULT_SINK@' \
	"$OUTPUT/card/bird/capture-boot-state.sh" || fail 'effective audio mute diagnostic missing'
grep -Fq 'h700_input ? BTN_NORTH : BUTTON_Y' \
	"$ROOT/launcher/bird-launcher.c" || fail 'physical Y favorite mapping missing'
grep -Fq 'input_watch_fd = open_fixed_input_watch();' \
	"$ROOT/launcher/bird-launcher.c" || fail 'watch-before-scan input discovery missing'
grep -Fq 'event->mask & IN_Q_OVERFLOW' \
	"$ROOT/launcher/bird-launcher.c" || fail 'input discovery overflow recovery missing'
grep -Fq 'try_fixed_input_index(index)' \
	"$ROOT/launcher/bird-launcher.c" || fail 'created input node validation missing'
grep -Fq 'h700_input_contract_matches(input_fd)' \
	"$ROOT/launcher/bird-launcher.c" || fail 'complete H700 input validation missing'
grep -Fq 'BIRD_DEVICE_INPUT_FF_BITMAP_WORDS' \
	"$ROOT/launcher/bird-launcher.c" || fail 'fixed H700 force-feedback closure missing'
grep -q 'sys_pipe2(handshake, O_CLOEXEC)' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'control exec handshake missing'
grep -q 'SPAWN_EXEC_FAILED' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'control exec failure state missing'
grep -q 'poll-failed-recovering' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'control poll recovery missing'
grep -q '^static u64 recover_poll_failure' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'bounded control poll recovery missing'
grep -Fq 'watch_fd = open_input_watch();' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'control watch-before-scan discovery missing'
grep -Fq 'process_input_watch(watch_fd, sources)' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'control creation-edge discovery missing'
grep -Fq 'poll_timeout(sources, &state, &suspend,' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'control polling fallback is not inotify-scoped'
grep -Fq 'h700_input_contract_matches((int)fd)' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'fixed controls H700 contract validation missing'
grep -Fq '#define POWER_SUSPEND_ACTIVE "/run/power-fake-suspend-active.flag"' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'power resume transaction detection missing'
grep -Fq 'complete_resume_state(suspend)' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'persistent suspend completion coordinator missing'
grep -Fq 'O_WRONLY | O_CREAT | O_APPEND | O_DSYNC | O_CLOEXEC' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'durable suspend trace missing'
grep -Fq ': >"$RESUME_READY"' \
	"$ROOT/kernel/rocknix/stock-root/bird-suspend.sh" || fail 'resume transaction completion marker missing'
for ACTION in volume suspend content-exit; do
	grep -q "$ACTION-exec-failed" \
		"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || \
		fail "control $ACTION exec failure diagnostic missing"
done
if grep -q 'BTN_TL' "$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c"; then
	fail 'obsolete L1 exit requirement remained'
fi
grep -q 'SESSION_PID=/run/bird/content-session.pid' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'managed content root missing'
grep -Fq '/usr/bin/systemd-run --quiet --scope --collect' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'systemd content scope boundary missing'
[ "$(grep -c -- '--expand-environment=no' \
	"$OUTPUT/card/bird/run-content.sh")" -eq 3 ] || \
	fail 'systemd command argument preservation missing'
grep -q 'boundary=systemd-scope' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'content scope metadata contract missing'
grep -q 'InvocationID' "$OUTPUT/card/bird/run-content.sh" || \
	fail 'content scope invocation identity missing'
grep -q '^scope_activity_status()' "$OUTPUT/card/bird/run-content.sh" || \
	fail 'content scope tri-state activity query missing'
grep -Fq 'usleep 250000' "$OUTPUT/card/bird/run-content.sh" || \
	fail 'content scope query backoff missing'
if grep -Eq '^[[:space:]]*systemctl start --wait' \
	"$OUTPUT/card/bird/run-content.sh"; then
	fail 'nonjoining systemctl start --wait returned'
fi
grep -q -- '--kill-whom=all' "$OUTPUT/card/bird/run-content.sh" || \
	fail 'content scope all-process termination missing'
grep -q 'bird-content-guard-' "$OUTPUT/card/bird/run-content.sh" || \
	fail 'content cleanup guard boundary missing'
grep -q 'InvocationID' "$OUTPUT/card/bird/bird-fixed-control-exit.sh" || \
	fail 'global exit scope identity validation missing'
grep -q '^parse_metadata_snapshot()' \
	"$OUTPUT/card/bird/bird-fixed-control-exit.sh" || fail 'single-generation exit metadata parser missing'
grep -Fq 'METADATA_CAPTURE=$(cat "$SESSION_PID"' \
	"$OUTPUT/card/bird/bird-fixed-control-exit.sh" || fail 'single-open exit metadata snapshot missing'
grep -Fq '__BIRD_METADATA_EOF__")' \
	"$OUTPUT/card/bird/bird-fixed-control-exit.sh" || fail 'exit metadata newline validation missing'
if grep -Eq '^(VERSION|BOUNDARY|RECORDED_STATE|RECORDED_SESSION_TOKEN|RECORDED_BOOT_ID|UNIT|INVOCATION|CONTROL_GROUP)=\$\(metadata_value' \
	"$OUTPUT/card/bird/bird-fixed-control-exit.sh"; then
	fail 'multi-open exit metadata load returned'
fi
grep -q -- '--kill-whom=all' "$OUTPUT/card/bird/bird-fixed-control-exit.sh" || \
	fail 'global exit all-process termination missing'
if grep -q 'pgrep' "$OUTPUT/card/bird/run-content.sh" \
	"$OUTPUT/card/bird/bird-fixed-control-exit.sh"; then
	fail 'snapshot PID-tree content termination returned'
fi
grep -q 'retroarch fmsx' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'fixed MSX provider missing'
grep -q '^#define BIRD_DEVICE_INPUT_SCAN_COUNT 32U$' \
	"$ROOT/launcher/bird-device-contract.h" || fail 'complete fixed input search missing'
grep -q '^CATALOG_PATH_MAX_BYTES = 4095$' \
	"$ROOT/generate-launcher-catalog.py" || fail 'catalogue path size contract missing'
grep -Fq 'byte < 0x20 or byte == 0x7F' \
	"$ROOT/generate-launcher-catalog.py" || fail 'generator path control-byte rejection missing'
grep -q '^#define CATALOG_PATH_MAX_BYTES 4095U$' \
	"$ROOT/launcher/catalog.generated.h" || fail 'generated catalogue path contract missing'
grep -Fq 'byte < 32U || byte == 127U' \
	"$ROOT/launcher/bird-launcher.c" || fail 'launcher path control-byte rejection missing'
grep -Fq 'result=blocked reason=load-incomplete' \
	"$ROOT/launcher/bird-launcher.c" || fail 'incomplete favorites save gate missing'
grep -q '^static void schedule_favorites_retry' \
	"$ROOT/launcher/bird-launcher.c" || fail 'favorites read retry missing'
grep -q '^static int classify_poll_result' \
	"$ROOT/launcher/bird-launcher.c" || fail 'launcher poll error classification missing'
grep -q '^static u64 recover_poll_delay' \
	"$ROOT/launcher/bird-launcher.c" || fail 'launcher poll backoff missing'
grep -q '^static void reset_input_latches' \
	"$ROOT/launcher/bird-launcher.c" || fail 'launcher reconnect latch reset missing'
grep -q '^static int reconnect_input' \
	"$ROOT/launcher/bird-launcher.c" || fail 'launcher reconnect helper missing'
[ "$(grep -c '^[[:space:]]*abandon_input();' \
	"$ROOT/launcher/bird-launcher.c")" -eq 1 ] || fail 'launcher reconnect helper must abandon prior input state once'
grep -Fq 'reconnect_input("poll-descriptor")' \
	"$ROOT/launcher/bird-launcher.c" || fail 'poll-descriptor reconnect path missing'
grep -Fq 'reconnect_input("drain-terminal")' \
	"$ROOT/launcher/bird-launcher.c" || fail 'drain-terminal reconnect path missing'
grep -q '#define EVENT_SCAN_COUNT 32' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'complete global input search missing'
grep -q -- '-DPERSIST_UI_STATE' "$0" || fail 'launcher recovery state missing'
grep -q '^#define ACTION_RECOVER 1$' \
	"$ROOT/launcher/bird-launcher.c" || fail 'launcher recover action missing'
grep -Fq 'exit_action == ACTION_RECOVER)' \
	"$ROOT/launcher/bird-launcher.c" || fail 'launcher recover return contract missing'
grep -q '^#define ACTION_RELOAD 13$' \
	"$ROOT/launcher/bird-launcher.c" || fail 'launcher reload action missing'
grep -Fq '13) consume_handoff_action ;;' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'supervisor reload handoff missing'
grep -Fq 'bird launcher user-requested reload' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'supervisor reload result missing'
grep -q '^#define ACTION_REBOOT 14$' \
	"$ROOT/launcher/bird-launcher.c" || fail 'launcher reboot action missing'
grep -Fq '14) consume_handoff_action && request_reboot ;;' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'supervisor reboot handoff missing'
grep -q '^#define ACTION_INPUT_TESTER 15$' \
	"$ROOT/launcher/bird-launcher.c" || fail 'launcher input tester action missing'
grep -Fq 'INPUT_TESTER=/flash/bird/bird-input-tester' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'input tester supervisor path missing'
grep -Fq '15) consume_handoff_action && run_input_tester ;;' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'input tester early handoff missing'
grep -Fq '15) run_input_tester ;;' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'input tester final dispatch missing'
grep -Fq 'static const char *play_item[2] = {"SYSTEMS", "FAVORITES"};' \
	"$ROOT/launcher/bird-launcher.c" || fail 'Play hierarchy changed'
grep -Fq 'static const char *tools_item[3] = {"INPUT TESTER", "PORTMASTER", "BATTERY"};' \
	"$ROOT/launcher/bird-launcher.c" || fail 'Tools hierarchy changed'
grep -Fq 'static const char *quit_item[3] = {"RELOAD", "REBOOT", "SHUTDOWN"};' \
	"$ROOT/launcher/bird-launcher.c" || fail 'Quit hierarchy changed'
grep -Fq 'start_portmaster_network start' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'direct PortMaster network session missing'
grep -Fq 'export PYTHONPYCACHEPREFIX="$PORTMASTER_PYCACHE"' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'PortMaster Python cache isolation missing'
grep -Fq 'export PYTHONDONTWRITEBYTECODE=1' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'PortMaster Python bytecode-write isolation missing'
[ "$(grep -Fc 'prepare_portmaster_python_cache || return 1' \
	"$OUTPUT/card/bird/run-content.sh")" -eq 3 ] || \
	fail 'PortMaster Python isolation does not cover every provider execution path'
grep -Fq 'run_managed env XCOMPOSEFILE=/dev/null /usr/bin/start_portmaster.sh' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'direct PortMaster provider missing'
if grep -Eq -- '--rocknix|start_es[.]sh|start-interactive|stock_rocknix_diagnostics|write_shareable_stock_diagnostics' \
	"$OUTPUT/card/bird/supervisor.sh" "$OUTPUT/card/bird/run-content.sh"; then
	fail 'temporary stock frontend path returned'
fi
grep -q 'SUSPEND_PROGRAM "/flash/bird/bird-suspend.sh"' \
	"$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c" || fail 'fixed suspend wrapper missing'
grep -q 'brightness_raw_target(75, 2499, -1) == 25' \
	"$ROOT/kernel/rocknix/tests/fixed-controls-host.c" || fail 'stable one-percent brightness test missing'
grep -Fq 'STRIKE=$(((MAXIMUM * 10 + 50) / 100))' \
	"$OUTPUT/card/bird/bird-suspend.sh" || fail 'measured ten-percent wake strike missing'
grep -Fq '"$SETTLE" 50000' \
	"$OUTPUT/card/bird/bird-suspend.sh" || fail 'bounded wake strike missing'
grep -q 'bird-pre-suspend-brightness' \
	"$OUTPUT/card/bird/bird-suspend.sh" || fail 'suspend brightness preservation missing'
grep -q 'suspend-latest.log' \
	"$OUTPUT/card/bird/bird-suspend.sh" || fail 'suspend brightness evidence missing'
python3 - "$OUTPUT/build/early-initramfs/payload/bird-early.sh" <<'PY' || \
	fail 'early cold-brightness contract changed'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index("set_early_brightness() {")
end = source.index("\n}\n\ncase ", start)
function = source[start:end]
formula = 'RAW=$(((10 * MAX + 50) / 100))'
brightness = function.index('"$RAW" >"$BACKLIGHT/brightness"')
unblank = function.index('0 >"$BACKLIGHT/bl_power"')
if formula not in function:
    raise SystemExit("rounded ten-percent cold target missing")
if brightness >= unblank:
    raise SystemExit("cold backlight unblank precedes target storage")
if function.count('>"$BACKLIGHT/brightness"') != 1:
    raise SystemExit("cold brightness must be written exactly once")
if "STRIKE" in function or "usleep" in function:
    raise SystemExit("cold path retained a timed wake strike")
PY
grep -Fq 'systemctl stop --no-block "$COMPOSITOR_UNIT"' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'nonblocking Sway stop missing'
grep -Fq '"$TIMEOUT_PROGRAM" --signal=TERM --kill-after=1s 3s' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'bounded systemd client wrapper missing'
grep -q 'NETLINK_KOBJECT_UEVENT' \
	"$ROOT/launcher/bird-powerstate.c" || fail 'event-driven power source missing'
grep -q '^KSM_ENABLE="disable"$' \
	"$OUTPUT/card/bird/bird-swap.conf" || fail 'fixed KSM policy missing'
grep -q '/flash/bird/bird-swap.conf' \
	"$OUTPUT/card/mount-storage.sh" || fail 'fixed memory policy install missing'
grep -q 'brightness_write=none' \
	"$OUTPUT/card/bird/first-frame-prep.sh" || fail 'brightness ownership missing'
grep -Fq "[ \"\$PANEL_FIRST\" = 'DEVICE_HAS_DUAL_SCREEN=false' ]" \
	"$OUTPUT/card/bird/999-export" || fail 'fixed panel profile missing'
grep -Fq '[ "$PANEL_READY" -ne 1 ]' \
	"$OUTPUT/card/bird/999-export" || fail 'fixed panel profile idempotency missing'
if grep -q '/usr/lib/autostart' "$OUTPUT/card/mount-storage.sh"; then
	fail 'autostart bind replacement remained'
fi
grep -q '\$FLASH_ROOT/bird-fixed-sway.sh' \
	"$OUTPUT/card/bird/bird-autostart" || fail 'fixed Sway step missing'
grep -q '\$FLASH_ROOT/bird-fixed-platform.sh' \
	"$OUTPUT/card/bird/bird-autostart" || fail 'fixed H700 step missing'
grep -q '\$FLASH_ROOT/bird-fixed-logging.sh' \
	"$OUTPUT/card/bird/bird-autostart" || fail 'fixed logging step missing'
grep -q '\$FLASH_ROOT/bird-fixed-pico8.sh' \
	"$OUTPUT/card/bird/bird-autostart" || fail 'fixed Pico-8 step missing'
grep -q '\$FLASH_ROOT/bird-fixed-controller.sh' \
	"$OUTPUT/card/bird/bird-autostart" || fail 'fixed controller step missing'
grep -q '\$FLASH_ROOT/bird-fixed-setup.sh' \
	"$OUTPUT/card/bird/bird-autostart" || fail 'fixed setup step missing'
if grep -q 'common/003-logging\|common/010-pico8\|common/001-controller\|common/001-setup\|start[.]games' \
	"$OUTPUT/card/bird/bird-autostart"; then
	fail 'write-heavy generic fixed-profile setup remained active'
fi
for FIXED_POLICY in bird-fixed-performance.sh bird-fixed-gpu-overclock.sh \
	bird-fixed-rumble.sh bird-fixed-turbo.sh; do
	grep -q "\\\$FLASH_ROOT/$FIXED_POLICY" \
		"$OUTPUT/card/bird/bird-autostart" || \
		fail "fixed device policy missing: $FIXED_POLICY"
done
if grep -q 'common/008-perfmode\|common/020-rumble\|common/095-turbo-mode\|400-set_gpu_overclock\|get_setting system.cpugovernor' \
	"$OUTPUT/card/bird/bird-autostart"; then
	fail 'generic performance or rumble policy remained active'
fi
grep -q '^Storage=volatile$' "$OUTPUT/card/bird/bird-journald.conf" || \
	fail 'explicit volatile journal policy missing'
[ "$(grep -Fc 'mount --bind /dev/null' "$OUTPUT/card/mount-storage.sh")" -eq 1 ] || \
	fail 'runtime systemd mask mount boundary changed'
for DEFERRED_UNIT in hdmi-hotplug.path video.service sixaxis@.service \
	systemd-rfkill.socket; do
	grep -Fq "$DEFERRED_UNIT" "$OUTPUT/card/mount-storage.sh" || \
		fail "deferred hardware mask missing: $DEFERRED_UNIT"
	if grep -Fqx "$(printf 'mask\tusr/lib/systemd/system/%s' "$DEFERRED_UNIT")" \
		"$SYSTEM_MASK_POLICY"; then
		fail "deferred hardware mask was baked: $DEFERRED_UNIT"
	fi
done
for MASKED_UNIT in systemd-journal-flush.service \
	systemd-journal-catalog-update.service systemd-logind.service \
	systemd-tmpfiles-clean.timer systemd-update-utmp.service \
	systemd-update-utmp-runlevel.service; do
	grep -Fqx "$(printf 'mask\tusr/lib/systemd/system/%s' "$MASKED_UNIT")" \
		"$SYSTEM_MASK_POLICY" || fail "hermetic SYSTEM mask missing: $MASKED_UNIT"
done
[ "$(wc -l <"$SYSTEM_MASK_POLICY" | tr -d ' ')" = 16 ] || \
	fail 'hermetic SYSTEM mask count changed'
if grep -Eq 'mount --bind .*/flash/bird/(rocknix-automount|rocknix-autostart|bird-fixed-controls|bird-powerstate|bird-save-config|NetworkManager|iwd|systemd-resolved|systemd-timesyncd|systemd-rfkill|rocknix-report-stats|bird-journald|essway|rocknix[.]target)' \
	"$OUTPUT/card/mount-storage.sh"; then
	fail 'fixed SYSTEM file replacement bind remained'
fi
for OVERRIDE in \
	'rocknix-automount.service usr/lib/systemd/system/rocknix-automount.service' \
	'rocknix-autostart.service usr/lib/systemd/system/rocknix-autostart.service' \
	'bird-fixed-controls.service usr/lib/systemd/system/input.service' \
	'bird-powerstate.service usr/lib/systemd/system/powerstate.service' \
	'bird-save-config.service usr/lib/systemd/system/save-sysconfig.service' \
	'NetworkManager.service usr/lib/systemd/system/NetworkManager.service' \
	'iwd.service usr/lib/systemd/system/iwd.service' \
	'systemd-resolved.service usr/lib/systemd/system/systemd-resolved.service' \
	'systemd-timesyncd.service usr/lib/systemd/system/systemd-timesyncd.service' \
	'systemd-rfkill.service usr/lib/systemd/system/systemd-rfkill.service' \
	'rocknix-report-stats.service usr/lib/systemd/system/rocknix-report-stats.service' \
	'bird-journald.conf etc/systemd/journald.conf' \
	'essway.service usr/lib/systemd/system/essway.service' \
	'rocknix.target usr/lib/systemd/system/rocknix.target'; do
	set -- $OVERRIDE
	OVERRIDE_SHA=$(sha256 "$ROOT/kernel/rocknix/stock-root/$1")
	grep -Fqx "$(printf 'file\t%s\t%s\t0644\t%s' "$1" "$2" "$OVERRIDE_SHA")" \
		"$SYSTEM_OVERRIDE_POLICY" || fail "hermetic SYSTEM fixed file missing: $1"
done
[ "$(wc -l <"$SYSTEM_OVERRIDE_POLICY" | tr -d ' ')" = 14 ] || \
	fail 'hermetic SYSTEM fixed-file count changed'
grep -Fq 'systemctl start seatd.service' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'explicit seat provider join missing'
grep -Fq 'print "system.suspendmode=" mode' \
	"$OUTPUT/card/mount-storage.sh" || fail 'pre-systemd fake-suspend mode enforcement missing'
grep -Fq '/flash/bird/bird-suspend-policy.generated.sh' \
	"$OUTPUT/card/mount-storage.sh" || fail 'generated suspend policy is not consumed'
grep -Fq '$FLASH_ROOT/bird-restore-suspend-policy.sh' \
	"$OUTPUT/card/bird/bird-autostart" || \
	fail 'post-recovery suspend policy step missing'
grep -Fq '/usr/bin/suspendmode' \
	"$OUTPUT/card/bird/bird-restore-suspend-policy.sh" || \
	fail 'fixed suspendmode transaction missing'
if grep -Fq '030-suspend_mode' "$OUTPUT/card/mount-storage.sh" \
	"$OUTPUT/card/bird/bird-autostart"; then
	fail 'late H700 suspend writer remained active'
fi
grep -Fxq 'AllowSuspend=no' \
	"$OUTPUT/card/bird/bird-sleep.conf" || fail 'kernel suspend disable policy missing'
if [ -e "$OUTPUT/card/bird/bird-logind.conf" ]; then
	fail 'unused logind runtime policy remained in release'
fi
grep -Fxq 'BIRD_SUSPEND_PROVIDER_MODE=off' \
	"$OUTPUT/card/bird/bird-suspend-policy.generated.sh" || \
	fail 'generated fake-suspend provider policy missing'
grep -q 'DEVICE_TEMP_SENSOR=.*thermal_zone2/temp' \
	"$OUTPUT/card/bird/bird-fixed-platform.sh" || fail 'fixed thermal profile missing'
if grep -q '001-sync-modules' "$OUTPUT/card/mount-storage.sh" \
	"$OUTPUT/card/bird/bird-autostart"; then
	fail 'immutable module sync remained active'
fi
grep -q 'XCOMPOSEFILE=/dev/null' \
	"$OUTPUT/card/bird/run-content.sh" || fail 'English PortMaster policy missing'
grep -q -- '--- audio graph ---' \
	"$OUTPUT/card/bird/capture-boot-state.sh" || fail 'audio audit missing'
grep -Fq "'WLR_DRM_DEVICES=/dev/dri/card1'" \
	"$OUTPUT/card/bird/bird-fixed-sway.sh" || fail 'fixed DRM card missing'
grep -Fq "'WLR_CON=DSI-1'" \
	"$OUTPUT/card/bird/bird-fixed-sway.sh" || fail 'fixed panel connector missing'
if grep -q 'output_monitor\|DP-1\|HDMI' \
	"$OUTPUT/card/bird/bird-fixed-sway.sh"; then
	fail 'unused external-display path remained in fixed Sway profile'
fi
if grep -q '/flash/bird/bird-poweroff.target' \
	"$OUTPUT/card/mount-storage.sh"; then
	fail 'shutdown timeout target returned'
fi
grep -q 'set -C' "$OUTPUT/card/bird/bird-save-config.sh" || \
	fail 'shutdown exclusive temporary creation missing'
grep -Fq 'while [ "$TEMP_SUFFIX" -lt 32 ]; do' \
	"$OUTPUT/card/bird/bird-save-config.sh" || fail 'bounded shutdown temp suffix search missing'
grep -Fq 'cmp -s "$SOURCE" "$TEMP"' \
	"$OUTPUT/card/bird/bird-save-config.sh" || fail 'shutdown byte verification missing'
grep -Fq 'sync "$TEMP"' \
	"$OUTPUT/card/bird/bird-save-config.sh" || fail 'shutdown data flush missing'
grep -Fq 'mv -f -- "$TEMP" "$BACKUP"' \
	"$OUTPUT/card/bird/bird-save-config.sh" || fail 'shutdown atomic checkpoint missing'
if grep -E 'cp .*\$BACKUP' "$OUTPUT/card/bird/bird-save-config.sh"; then
	fail 'shutdown direct backup overwrite returned'
fi
grep -q 'systemctl --no-block start poweroff.target' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'ordered poweroff target request missing'
grep -q 'systemctl --no-block start reboot.target' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'ordered reboot target request missing'
if grep -Eq 'systemctl --no-block (poweroff|reboot)$' \
	"$OUTPUT/card/bird/supervisor.sh"; then
	fail 'logind-routed systemctl verb returned'
fi
grep -Fq '/usr/bin/timeout --signal=TERM --kill-after=1s 3s' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'bounded poweroff client missing'
# Fast shutdown runs the config checkpoint itself, then a single-force
# power-off (systemd-shutdown still kills, syncs and unmounts). A double force
# would skip unmounting, and the checkpoint must precede the request.
if grep -Eq 'systemctl .*(--force --force|-ff)' \
	"$OUTPUT/card/bird/supervisor.sh"; then
	fail 'unmount-skipping double-force poweroff returned'
fi
grep -Fq 'systemctl --force poweroff' "$OUTPUT/card/bird/supervisor.sh" || \
	fail 'fast poweroff request missing'
grep -Fq '"$SAVE_CONFIG_PROGRAM" || :' "$OUTPUT/card/bird/supervisor.sh" || \
	fail 'fast shutdown config checkpoint missing'
grep -Fq 'ORDERED_SHUTDOWN_FLAG=${BIRD_ORDERED_SHUTDOWN_FLAG:-/storage/bird-data/Bird/dev/ordered-shutdown}' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'ordered shutdown dev flag missing'
grep -q '^TimeoutStartSec=15s$' \
	"$OUTPUT/card/bird/bird-save-config.service" || fail 'bounded shutdown checkpoint missing'
grep -q '^ExecStart=/flash/bird/bird-save-config.sh$' \
	"$OUTPUT/card/bird/bird-save-config.service" || \
	fail 'immutable shutdown checkpoint path missing'
grep -q 'for PROPERTY in run pages_to_scan' \
	"$OUTPUT/card/bird/capture-boot-state.sh" || fail 'KSM diagnostic missing'
grep -q '^#define LOW_PERCENT 41$' \
	"$ROOT/launcher/bird-powerstate.c" || fail 'fixed low-battery threshold missing'
grep -Fq 'if (STORAGE_READY_SIGNAL[0] && !storage_handoff_signaled) return;' \
	"$ROOT/launcher/bird-launcher.c" || fail 'pre-signal storage gate missing'
grep -Fq 'storage_probe_attempted = 1;' \
	"$ROOT/launcher/bird-launcher.c" || fail 'one-shot storage acquisition missing'
grep -Fq 'for ((check = 0; check < 1000; check++)); do' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'bounded launcher health race missing'
grep -Fq 'if launcher_exited "$pid"; then' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'immediate launcher-exit check missing'
if grep -Fq '"$PIDWAIT" "$pid" &' "$OUTPUT/card/bird/supervisor.sh"; then
	fail 'cancellable background pidwait race returned'
fi
if grep -Eq 'ATTEMPTS|boot-attempt|reset_boot_attempts' \
		"$OUTPUT/card/bird/supervisor.sh"; then
	fail 'boot-attempt state remained in supervisor'
fi
grep -Fq 'bird launcher startup failure reason=%s result=%s; stopping' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'launcher startup failure stop missing'
if grep -Eq 'systemctl reboot --force|startup_backoff|runtime_backoff' \
		"$OUTPUT/card/bird/supervisor.sh"; then
	fail 'automatic launcher restart/reboot recovery remained in supervisor'
fi
grep -Fq 'read_completed_handoff_action || return 0' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'completed early action validation missing'
grep -Fqx 'service_handoff_action' \
	"$OUTPUT/card/bird/supervisor.sh" || fail 'early handoff dispatch missing'

# Recovery keeps one complete native XRGB base outside the launcher binary.
# Validate the exact budgeted file after every copy and generated file so the
# canonical manifest cannot admit a late or unverified image.
validate_final_launcher_static_assets

# This is the only deploy inventory.  It records every regular candidate file
# with its intended Unix mode, size and digest, plus every pinned external byte
# stream used by the build or first deployment.  The updater derives preflight,
# staging and installed-release verification from these file records.
verify_source_identity
MANIFEST=$OUTPUT/deploy-manifest.tsv
MANIFEST_TEMP=$OUTPUT/.deploy-manifest.tsv.new
FILE_LIST=$OUTPUT/build/deploy-files.list
EMPTY_DIR_LIST=$OUTPUT/build/deploy-empty-dirs.list
if find "$OUTPUT/card" ! -type f ! -type d -print | grep -q .; then
	fail 'candidate contains a symlink or special node'
fi
(
	cd "$OUTPUT/card"
	find . -type f -print | sed 's#^\./##' | sort >"$FILE_LIST"
	find . -mindepth 1 -type d -empty -print | sed 's#^\./##' | \
		sort >"$EMPTY_DIR_LIST"
)
{
	printf 'schema\tbird-deploy-v1\n'
	printf 'release\t%s\n' "$RELEASE_ID"
	printf 'target-mode-policy\tfat-capability\n'
	printf 'source-commit\t%s\t%s\n' "$SOURCE_COMMIT" "$SOURCE_STATE"
	printf 'artifact\tdevice-contract\t%s\t%s\n' \
		'bird/bird-device-contract.tsv' "$DEVICE_CONTRACT_SHA"
	printf 'artifact\tcatalog\t%s\t%s\n' \
		'launcher/catalog.generated.h' "$CATALOG_SHA"
	printf 'input\tKERNEL\t%s\t%s\t%s\t%s\n' \
		"$(file_mode "$SOURCE/KERNEL")" "$(file_bytes "$SOURCE/KERNEL")" \
		"$KERNEL_SHA" "$KERNEL_PROVIDER"
	# The record describes the card's DTB, which post-flash re-hashes.
	if [ "$BIRD_HDMI" = on ]; then CARD_DTB_PROVIDER=$DTB_PROVIDER
	else CARD_DTB_PROVIDER="$DTB_PROVIDER+bird-hdmi-off-v1"; fi
	printf 'input\tdtb.img\t%s\t%s\t%s\t%s\n' \
		"$(file_mode "$OUTPUT/card/dtb.img")" "$(file_bytes "$OUTPUT/card/dtb.img")" \
		"$CARD_DTB_SHA" "$CARD_DTB_PROVIDER"
	printf 'input\tROCKNIX-SYSTEM\t%s\t%s\t%s\t%s\n' \
		"$(file_mode "$SYSTEM_SOURCE")" "$(file_bytes "$SYSTEM_SOURCE")" \
		"$SYSTEM_SHA" "$SYSTEM_PROVIDER"
	printf 'input\tROCKNIX-STORAGE\t%s\t%s\t%s\t%s\n' \
		"$(file_mode "$STORAGE")" "$(file_bytes "$STORAGE")" \
		"$STORAGE_SHA" 'bird-storage-v1:ROCKNIX-H700-20260701'
	printf 'input\tusr/bin/autostart\t%s\t%s\t%s\t%s\n' \
		"$(file_mode "$SYSTEM_TREE/usr/bin/autostart")" \
		"$(file_bytes "$SYSTEM_TREE/usr/bin/autostart")" "$AUTOSTART_SHA" \
		'ROCKNIX-SYSTEM:/usr/bin/autostart'
	printf 'input\tinitramfs/init\t%s\t%s\t%s\t%s\n' \
		"$(file_mode "$OFFICIAL_INIT")" "$(file_bytes "$OFFICIAL_INIT")" \
		"$OFFICIAL_INIT_SHA" 'ROCKNIX-initramfs:/init'
	printf 'input\trocknix-singleadc-joypad.ko\t%s\t%s\t%s\t%s\n' \
		"$(file_mode "$JOYPAD")" "$(file_bytes "$JOYPAD")" "$JOYPAD_SHA" \
		"$JOYPAD_PROVIDER"
	if [ "$KERNEL_AUTHORITY" != stock ]; then
		SOURCE_KERNEL_AUTHORITY_NAME=$(basename "$SOURCE_KERNEL_AUTHORITY_RECORD")
		printf 'input\t%s\t%s\t%s\t%s\t%s\n' \
			"$SOURCE_KERNEL_AUTHORITY_NAME" \
			"$(file_mode "$SOURCE_KERNEL_AUTHORITY_RECORD")" \
			"$(file_bytes "$SOURCE_KERNEL_AUTHORITY_RECORD")" \
			"$SOURCE_KERNEL_AUTHORITY_SHA" \
			"birdOS:kernel/rocknix/$SOURCE_KERNEL_AUTHORITY_NAME"
	fi
	printf 'input\tinitramfs/busybox\t%s\t%s\t%s\t%s\n' \
		"$(file_mode "$INIT_BUSYBOX")" "$(file_bytes "$INIT_BUSYBOX")" \
		"$INIT_BUSYBOX_SHA" 'ROCKNIX-initramfs:/usr/bin/busybox'
	printf 'input\tPortMaster.zip\t%s\t%s\t%s\t%s\n' \
		"$(file_mode "$PORTMASTER_ARCHIVE")" "$(file_bytes "$PORTMASTER_ARCHIVE")" \
		"$PORTMASTER_ARCHIVE_SHA" 'ROCKNIX-SYSTEM:/usr/config/PortMaster/release/PortMaster.zip'
	for PROVIDER_SPEC in \
		'pugwash:ROCKNIX-PortMaster.zip:/PortMaster/pugwash' \
		'PortMaster.sh:ROCKNIX-PortMaster.zip:/PortMaster/PortMaster.sh' \
		'mod_ROCKNIX.txt:ROCKNIX-PortMaster.zip:/PortMaster/mod_ROCKNIX.txt' \
		'funcs.txt:ROCKNIX-PortMaster.zip:/PortMaster/funcs.txt' \
		'harbourmaster:ROCKNIX-PortMaster.zip:/PortMaster/harbourmaster'; do
		PROVIDER_NAME=${PROVIDER_SPEC%%:*}
		PROVIDER_ORIGIN=${PROVIDER_SPEC#*:}
		PROVIDER_FILE=$PORTMASTER_INPUTS/$PROVIDER_NAME
		printf 'input\tPortMaster/%s\t%s\t%s\t%s\t%s\n' \
			"$PROVIDER_NAME" "$(file_mode "$PROVIDER_FILE")" \
			"$(file_bytes "$PROVIDER_FILE")" "$(sha256 "$PROVIDER_FILE")" \
			"$PROVIDER_ORIGIN"
	done
	while IFS= read -r RELATIVE; do
		case "$RELATIVE" in
			''|/*|*/../*|../*|*'/..'|*[!A-Za-z0-9._/-]*) fail "unsafe manifest path: $RELATIVE" ;;
		esac
		printf 'dir\t%s\t%s\n' "$RELATIVE" \
			"$(file_mode "$OUTPUT/card/$RELATIVE")"
	done <"$EMPTY_DIR_LIST"
	while IFS= read -r RELATIVE; do
		case "$RELATIVE" in
			''|/*|*/../*|../*|*'/..'|*[!A-Za-z0-9._/-]*) fail "unsafe manifest path: $RELATIVE" ;;
		esac
		FILE=$OUTPUT/card/$RELATIVE
		printf 'file\t%s\t%s\t%s\t%s\n' "$RELATIVE" \
			"$(file_mode "$FILE")" "$(file_bytes "$FILE")" "$(sha256 "$FILE")"
	done <"$FILE_LIST"
} >"$MANIFEST_TEMP"
mv -f "$MANIFEST_TEMP" "$MANIFEST"

printf 'Built exact ROCKNIX compatibility baseline: %s\n' "$OUTPUT"
printf 'Kernel authority: %s (%s)\n' "$KERNEL_AUTHORITY" "$KERNEL_SHA"
printf 'Bird launcher: %s\n' "$(sha256 "$OUTPUT/card/bird/bird-launcher")"
printf 'Early overlay: %s\n' "$(sha256 "$OUTPUT/card/bird-initramfs.cpio.gz")"
printf 'Canonical deploy manifest: %s (%s)\n' "$MANIFEST" "$(sha256 "$MANIFEST")"
