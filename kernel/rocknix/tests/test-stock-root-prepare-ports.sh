#!/bin/bash
# Host-only coverage for the PortMaster installation/readiness checkpoints.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
SOURCE=$ROOT/kernel/rocknix/stock-root/prepare-ports.sh
FIXED_STORAGE_SOURCE=$ROOT/kernel/rocknix/stock-root/fixed-storage.sh
MANIFEST_SOURCE=$ROOT/kernel/rocknix/stock-root/portmaster-provider.manifest.tsv
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-prepare-ports.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

grep -Fq 'FIXED_STORAGE=/flash/bird/fixed-storage.sh' "$SOURCE"
grep -Fq 'PROVIDER_MANIFEST=/flash/bird/portmaster-provider.manifest.tsv' \
	"$SOURCE"
grep -Fq 'PROVIDER_VERIFIER=/flash/bird/verify-portmaster-provider.sh' \
	"$SOURCE"

# fixed-storage.sh is independently replaceable by the fast workflow. Assert
# its complete fixed-device bind contract directly; the prepare-ports runtime
# cases below intentionally substitute a failing helper to test checkpoint
# ordering and therefore cannot stand in for coverage of these source bytes.
bash -n "$FIXED_STORAGE_SOURCE"
grep -Fqx 'ROM_SOURCE=/storage/bird-data/ROMS' "$FIXED_STORAGE_SOURCE"
grep -Fqx 'MEDIA_SOURCE=/storage/bird-data/MEDIA' "$FIXED_STORAGE_SOURCE"
grep -Fqx 'ROM_TARGET=/storage/roms' "$FIXED_STORAGE_SOURCE"
grep -Fqx 'MEDIA_TARGET=/storage/media' "$FIXED_STORAGE_SOURCE"
grep -Fq 'mount --bind "$ROM_SOURCE" "$ROM_TARGET" || exit 1' \
	"$FIXED_STORAGE_SOURCE"
grep -Fq 'mount -o remount,bind,rw,exec "$ROM_TARGET" || exit 1' \
	"$FIXED_STORAGE_SOURCE"
grep -Fq 'mount --bind "$MEDIA_SOURCE" "$MEDIA_TARGET" || exit 1' \
	"$FIXED_STORAGE_SOURCE"
grep -Fq '[ "$ROM_TARGET" -ef "$ROM_SOURCE" ] || exit 1' \
	"$FIXED_STORAGE_SOURCE"
grep -Fq '[ "$MEDIA_TARGET" -ef "$MEDIA_SOURCE" ] || exit 1' \
	"$FIXED_STORAGE_SOURCE"
if grep -Eq 'lsblk|blkid|findmnt|/dev/(sd|mmc|nvme)' "$FIXED_STORAGE_SOURCE"; then
	printf '%s\n' 'fixed storage regained generic block-device discovery' >&2
	exit 1
fi

PORT_ROOT=$TMP/ports
PROVIDER=$PORT_ROOT/PortMaster
CONFIG=$TMP/config
LEGACY=$TMP/legacy
MARKER=$TMP/run/ports-ready
FIXED_STORAGE=$TMP/fixed-storage
MANIFEST=$TMP/provider.manifest.tsv
VERIFIER=$TMP/provider-verifier
UNDER_TEST=$TMP/prepare-ports.sh
VERIFY_CALLED=$TMP/verifier-called

/bin/mkdir -p "$PROVIDER" "$LEGACY" "${MARKER%/*}" "$TMP/stock/release"
printf 'control\n' >"$TMP/stock/control.txt"
printf 'mapper\n' >"$TMP/stock/mapper.txt"
printf 'bootstrap\n' >"$TMP/stock/release/PortMaster.zip"
cp "$MANIFEST_SOURCE" "$MANIFEST"
cat >"$FIXED_STORAGE" <<'EOF'
#!/bin/sh
exit 99
EOF
cat >"$VERIFIER" <<'EOF'
#!/bin/sh
printf '%s\n' called >>"$VERIFY_CALLED"
exit 1
EOF
/bin/chmod 0755 "$FIXED_STORAGE" "$VERIFIER"
export VERIFY_CALLED

sed \
	-e "s#^PORT_ROOT=.*#PORT_ROOT=$PORT_ROOT#" \
	-e "s#^PORTMASTER=.*#PORTMASTER=$PROVIDER#" \
	-e "s#^CONFIG=.*#CONFIG=$CONFIG#" \
	-e "s#^LEGACY=.*#LEGACY=$LEGACY#" \
	-e "s#^MARKER=.*#MARKER=$MARKER#" \
	-e "s#^NOTICE=.*#NOTICE=$TMP/run/port-notice#" \
	-e "s#^FIXED_PORT_ROOT=.*#FIXED_PORT_ROOT=$PORT_ROOT#" \
	-e "s#^FIXED_STORAGE=.*#FIXED_STORAGE=$FIXED_STORAGE#" \
	-e "s#^PROVIDER_MANIFEST=.*#PROVIDER_MANIFEST=$MANIFEST#" \
	-e "s#^PROVIDER_VERIFIER=.*#PROVIDER_VERIFIER=$VERIFIER#" \
	-e "s#/usr/config/PortMaster#$TMP/stock#g" \
	-e "s#/storage/.config/#$TMP/unused-config/#g" \
	-e "s#mkdir -p \"\$PORT_ROOT\" /run/bird#mkdir -p \"\$PORT_ROOT\" \"${MARKER%/*}\"#" \
	"$SOURCE" >"$UNDER_TEST"
/bin/chmod 0755 "$UNDER_TEST"
bash -n "$UNDER_TEST"

REVISION=$(awk -F '\t' '$1 == "revision" {print $2}' "$MANIFEST")
DIGEST=$(sha256sum "$MANIFEST" | awk '{print $1}')
CHECKPOINT=bird-portmaster-v3:$REVISION:$DIGEST
printf '%s\n' "$CHECKPOINT" >"$PROVIDER/.bird-release-complete"
printf '%s\n' "$CHECKPOINT" >"$MARKER"

# A same-boot checkpoint must exit before invoking the installation verifier.
"$UNDER_TEST" >"$TMP/cached.out" 2>"$TMP/cached.err"
grep -Fq 'Bird Ports cached ready uptime=' "$TMP/cached.out"
[ ! -e "$VERIFY_CALLED" ]
[ ! -e "$CONFIG" ]

# A stale per-boot checkpoint is removed. The persistent installation
# checkpoint permits preparation without hashing the provider tree.
printf '%s\n' stale >"$MARKER"
set +e
"$UNDER_TEST" >"$TMP/stale.out" 2>"$TMP/stale.err"
STATUS=$?
set -e
[ "$STATUS" -eq 1 ]
[ ! -e "$VERIFY_CALLED" ]
[ ! -e "$MARKER" ]
grep -Fq 'Bird Ports prepare start uptime=' "$TMP/stale.out"
# The fixture lacks PortMaster.sh, but setup must first install the two
# adapters and leave the large bootstrap in its original location.
cmp "$TMP/stock/control.txt" "$CONFIG/control.txt"
cmp "$TMP/stock/mapper.txt" "$CONFIG/mapper.txt"
[ ! -e "$CONFIG/release" ]

# A special-node checkpoint fails closed before the verifier is trusted.
rm -f "$VERIFY_CALLED"
ln -s "$TMP/missing" "$MARKER"
set +e
"$UNDER_TEST" >"$TMP/unsafe.out" 2>"$TMP/unsafe.err"
STATUS=$?
set -e
[ "$STATUS" -eq 1 ]
[ ! -e "$VERIFY_CALLED" ]
grep -Fq 'per-boot marker is unsafe' "$TMP/unsafe.err"

# An incomplete copy must not reach the verifier or the installation.
rm "$MARKER" "$PROVIDER/.bird-release-complete"
rmdir "$PROVIDER"
SEED=$TMP/stock/release/PortMaster
STAGING=$PORT_ROOT/.PortMaster.bird-new
mkdir -p "$SEED/pylibs" "$SEED/resources" "$TMP/commands"
for file in pugwash PortMaster.sh control.txt mod_ROCKNIX.txt funcs.txt oga_controls harbourmaster \
	'pylibs/with space' resources/font .extra; do
	printf '%s\n' "$file" >"$SEED/$file"
done
cat >"$TMP/commands/cp" <<'EOFCP'
#!/bin/sh
# Stops part way through the copy of the whole tree.
case "$2" in */release/PortMaster/.)
	/bin/cp -R "$2/pylibs" "$3"
	exit 19 ;;
esac
exec /bin/cp "$@"
EOFCP
chmod 755 "$TMP/commands/cp"
if PATH="$TMP/commands:$PATH" "$UNDER_TEST" >"$TMP/fail-copy.out" 2>&1; then exit 1; fi
[ ! -e "$VERIFY_CALLED" ] && [ ! -e "$MARKER" ] && [ ! -e "$PROVIDER" ] || exit 1
cmp "$STAGING/PortMaster/pylibs/with space" "$SEED/pylibs/with space"
[ ! -e "$STAGING/PortMaster/resources" ]
# A retry must rebuild the whole tree. Deliberately reject verification.
printf old >"$STAGING/PortMaster/stray"
cat >"$VERIFIER" <<'EOFVERIFY'
#!/bin/sh
set -eu
[ "$1" = --allow-isolated-python-cache ]
[ ! -e "$3/stray" ]
test -f "$3/.extra"
test -f "$3/resources/font"
test -f "$3/pylibs/with space"
printf '%s\n' staged >"$VERIFY_CALLED"
exit 1
EOFVERIFY
if "$UNDER_TEST" >"$TMP/bad.out" 2>&1; then exit 1; fi
grep -qx staged "$VERIFY_CALLED"
[ ! -e "$STAGING" ] && [ ! -e "$MARKER" ] && [ ! -e "$PROVIDER" ] || exit 1

# A PortMaster from another system. Until ours is complete it stays in place.
NOTICE=$TMP/run/port-notice
printf '#!/bin/sh\n[ "$2" = "$(cat "$MOUNTED" 2>/dev/null)" ]\n' >"$TMP/commands/mountpoint"
rm "$TMP/commands/cp"
chmod 755 "$TMP/commands/mountpoint"
export MOUNTED=$TMP/mounted
prepare() { PATH="$TMP/commands:$PATH" "$UNDER_TEST" >"$TMP/foreign.out" 2>&1; }
mkdir -p "$PROVIDER/libs" "$PROVIDER/config"
printf godot >"$PROVIDER/libs/godot.squashfs"
printf sum >"$PROVIDER/libs/godot.squashfs.md5"
printf theme >"$PROVIDER/config/config.json"
printf own >"$PROVIDER/player file"
if prepare; then exit 1; fi
[ "$(cat "$NOTICE")" = failed ] && [ "$(cat "$PROVIDER/player file")" = own ] || false
[ ! -e "$PROVIDER-old" ]
cat >"$VERIFIER" <<EOFVERIFY
#!/bin/sh
printf '%s\n' '$CHECKPOINT'
EOFVERIFY
# A mount or a link is not ours to rename.
printf '%s' "$PROVIDER/libs" >"$MOUNTED"
rm "$NOTICE"
if prepare; then exit 1; fi
[ "$(cat "$NOTICE")" = kept ] && [ -f "$PROVIDER/player file" ] || false
rm "$MOUNTED"
mv "$PROVIDER" "$TMP/linked"
ln -s "$TMP/linked" "$PROVIDER"
if prepare; then exit 1; fi
[ "$(cat "$NOTICE")" = kept ] && [ -L "$PROVIDER" ] || false
rm "$PROVIDER"
mv "$TMP/linked" "$PROVIDER"
# A mark that no birdOS build writes is kept too.
printf 'bird-portmaster-v3:other\n' >"$PROVIDER/.bird-release-complete"
if prepare; then exit 1; fi
[ "$(cat "$NOTICE")" = kept ] && [ -f "$PROVIDER/player file" ] || false
# Another birdOS build's installation is ours: used where it is, with its own
# mark, and nothing moved. The fixture has no PortMaster.sh, so it ends early.
OTHER=bird-portmaster-v3:2026.01.02-0304:$(printf other | sha256sum | awk '{print $1}')
printf '%s\n' "$OTHER" >"$PROVIDER/.bird-release-complete"
rm "$NOTICE" "$VERIFY_CALLED" 2>/dev/null || :
prepare || :
grep -Fq 'Bird Ports prepare start uptime=' "$TMP/foreign.out"
[ ! -e "$NOTICE" ] && [ ! -e "$VERIFY_CALLED" ] && [ ! -e "$PROVIDER-old" ] || false
[ "$(cat "$PROVIDER/.bird-release-complete")" = "$OTHER" ]
[ "$(cat "$PROVIDER/player file")" = own ]
rm "$PROVIDER/.bird-release-complete"
# An earlier set-aside folder is not overwritten. The fixture has no gptokeyb,
# so the run still ends early, after the exchange.
mkdir "$PROVIDER-old"
prepare || :
[ "$(cat "$NOTICE")" = 'replaced PortMaster-old2' ]
[ "$(cat "$PROVIDER/.bird-release-complete")" = "$CHECKPOINT" ] && [ -f "$PROVIDER/pugwash" ] || false
[ "$(cat "$PROVIDER-old2/player file")" = own ]
[ "$(cat "$PROVIDER-old2/config/config.json")" = theme ]
[ "$(cat "$PROVIDER/libs/godot.squashfs")" = godot ] && [ -f "$PROVIDER/libs/godot.squashfs.md5" ] || false
# A runtime that is already there is not replaced.
printf other >"$PROVIDER-old2/libs/godot.squashfs"
prepare || :
[ "$(cat "$PROVIDER/libs/godot.squashfs")" = godot ]
[ "$(cat "$PROVIDER-old2/libs/godot.squashfs")" = other ]

# The copy is on the card before it gets its name: the whole file system, then an
# fsync for the card's cache. A sync that fails installs nothing.
cat >"$TMP/commands/sync" <<EOFSYNC
#!/bin/sh
[ ! -e "$PROVIDER" ] || exit 1
printf '%s\n' "\$*" >>"$TMP/synced"
[ ! -e "$TMP/sync-fails" ]
EOFSYNC
chmod 755 "$TMP/commands/sync"
rm -rf "$PROVIDER" "$NOTICE"
: >"$TMP/sync-fails"
if prepare; then exit 1; fi
[ "$(cat "$NOTICE")" = failed ] && [ ! -e "$PROVIDER" ] || false
rm "$TMP/sync-fails" "$TMP/synced"
prepare || :
[ -f "$PROVIDER/.bird-release-complete" ]
[ "$(cat "$TMP/synced")" = "-f $STAGING
-f $STAGING
$STAGING/PortMaster/.bird-release-complete" ]
rm "$TMP/commands/sync"

# Run the shipped verifier, including spaces, dash prefixes and optional files.
TREE="$TMP/provider with spaces"
PIN=$TMP/original.tsv
mkdir -p "$TREE/a b"
printf abc >"$TREE/a b/test.txt"
printf def >"$TREE/-leaf"
abc=$(printf abc | sha256sum | awk '{print $1}')
def=$(printf def | sha256sum | awk '{print $1}')
{
	head -4 "$MANIFEST_SOURCE"
	printf 'file\ta b/test.txt\t3\t%s\nfile\t-leaf\t3\t%s\n' "$abc" "$def"
	printf 'optional-file\tpylibs.zip\t3\t%s\n' "$abc"
} >"$PIN"
check_files() {
	sh "$ROOT/kernel/rocknix/stock-root/verify-portmaster-provider.sh" "$@" "$PIN" "$TREE"
}
refuse() {
	if check_files >"$TMP/refused.out" 2>"$TMP/refused.err"; then
		echo "accepted invalid tree ($1)" >&2
		exit 1
	fi
	[ ! -s "$TMP/refused.out" ]
	grep -Fq "$1" "$TMP/refused.err"
}
expected="bird-portmaster-v3:$REVISION:$(sha256sum "$PIN" | awk '{print $1}')"
[ "$(check_files)" = "$expected" ]
printf abc >"$TREE/pylibs.zip"
[ "$(check_files)" = "$expected" ]
printf ab >"$TREE/pylibs.zip"
refuse 'size changed: pylibs.zip'
rm "$TREE/pylibs.zip"
printf abc >"$TREE/-leaf"
refuse 'digest changed: -leaf'
printf def >"$TREE/-leaf"
touch "$TREE/extra"
refuse 'file set differs'
rm "$TREE/extra"
ln -s ./-leaf "$TREE/alias"
refuse 'symlink or special'
rm "$TREE/alias"
touch "$TREE/old.pyc"
refuse 'file set differs'
[ "$(check_files --allow-isolated-python-cache)" = "$expected" ]
rm "$TREE/old.pyc" "$TREE/-leaf"
refuse 'file set differs'

printf '%s\n' 'stock-root prepare-ports checkpoint tests: PASS'
