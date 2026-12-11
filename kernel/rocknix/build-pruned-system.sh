#!/bin/sh
# Remove what no birdOS build ever runs (system-prune.tsv) from the accepted
# release SYSTEM. Two isolated container builds must produce byte-identical
# SYSTEM images, and the repacked tree must differ from the input only by the
# declared policy. This is a host artifact gate; it never touches the card.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd -P)
DOCKERFILE=$ROOT/kernel/rocknix/Dockerfile.hermetic-system
INVENTORY=$ROOT/kernel/rocknix/inventory-rootfs.py
PRUNE_TOOL=$ROOT/kernel/rocknix/system-prune.py
POLICY=$ROOT/kernel/rocknix/system-prune.tsv
SYSTEM_SOURCE=${SYSTEM_SOURCE:-$ROOT/kernel/work/rocknix-source-builtin-joypad-system/SYSTEM}
SYSTEM_SHA=${SYSTEM_SHA:-57210b5cb6072bf1e2b81dea31df76f9b5d4aab5534d7d3b668fdfdc51a1c527}
SYSTEM_BYTES=${SYSTEM_BYTES:-1211060224}
MKFS_TIME=1782889443
OUTPUT=

fail() { printf 'error: %s\n' "$*" >&2; exit 1; }
sha256() { shasum -a 256 "$1" | awk '{print $1}'; }
file_bytes() { stat -f '%z' "$1" 2>/dev/null || stat -c '%s' "$1"; }

usage() {
	printf '%s\n' 'Usage: build-pruned-system.sh --build OUTPUT'
}

[ "$#" -gt 0 ] || { usage >&2; exit 2; }
while [ "$#" -gt 0 ]; do
	case "$1" in
		--build)
			[ "$#" -ge 2 ] || fail '--build requires OUTPUT'
			[ -z "$OUTPUT" ] || fail 'output specified more than once'
			OUTPUT=$2
			shift 2
			;;
		--help) usage; exit 0 ;;
		*) fail "unknown argument: $1" ;;
	esac
done

[ -n "$OUTPUT" ] || fail '--build OUTPUT is required'
case "$OUTPUT" in /*) ;; *) fail 'OUTPUT must be absolute' ;; esac
[ ! -e "$OUTPUT" ] && [ ! -L "$OUTPUT" ] || fail 'OUTPUT already exists'
for INPUT in "$SYSTEM_SOURCE" "$DOCKERFILE" "$INVENTORY" "$PRUNE_TOOL" "$POLICY"; do
	[ -f "$INPUT" ] && [ ! -L "$INPUT" ] || fail "input missing or unsafe: $INPUT"
done
[ "$(file_bytes "$SYSTEM_SOURCE")" = "$SYSTEM_BYTES" ] || fail 'accepted SYSTEM size changed'
[ "$(sha256 "$SYSTEM_SOURCE")" = "$SYSTEM_SHA" ] || fail 'accepted SYSTEM digest changed'
POLICY_SHA=$(sha256 "$POLICY")
TOOL_SHA=$(sha256 "$PRUNE_TOOL")
command -v docker >/dev/null 2>&1 || fail 'docker is required'
docker info >/dev/null 2>&1 || fail 'Docker engine is not running'

# The container recipe is the one every hermetic SYSTEM gate uses, so its
# toolchain identity is checked against the same pinned digests.
RECIPE_SHA=$(cat "$DOCKERFILE" "$INVENTORY" | shasum -a 256 | awk '{print $1}')
IMAGE=bird-pruned-system:$RECIPE_SHA
docker build --platform linux/arm64 --pull=false --quiet \
	-f "$DOCKERFILE" -t "$IMAGE" "$ROOT" >/dev/null
TOOLCHAIN=$(docker run --rm --platform linux/arm64 --entrypoint /bin/sh "$IMAGE" -ec '
printf "mksquashfs\t"; sha256sum /usr/bin/mksquashfs | cut -d" " -f1
printf "unsquashfs\t"; sha256sum /usr/bin/unsquashfs | cut -d" " -f1
printf "python3\t"; sha256sum /usr/bin/python3.11 | cut -d" " -f1
printf "squashfs-tools\t"; dpkg-query -W -f="\${Version}\n" squashfs-tools
')
EXPECTED_TOOLCHAIN='mksquashfs	82f6a73c4ade40a9c0c58215fb576368cff385458d9c3364ea40cd60b77445e5
unsquashfs	cb10af7fcbaf1eba05976b86ac0310e3df1ad57eb5e7e3af37ef2fae959087fa
python3	304aa87a76ebb13fd22d253ac157f14980ff2cdb23e6274f3b045571405e07dc
squashfs-tools	1:4.5.1-1'
[ "$TOOLCHAIN" = "$EXPECTED_TOOLCHAIN" ] || fail 'hermetic SYSTEM toolchain changed'

PARENT=${OUTPUT%/*}
[ -d "$PARENT" ] && [ ! -L "$PARENT" ] || fail 'OUTPUT parent is unsafe'
STAGE=$(mktemp -d "$PARENT/.bird-pruned-system.XXXXXX")
cleanup() { rm -rf -- "$STAGE"; }
trap cleanup EXIT HUP INT TERM
mkdir "$STAGE/run-a" "$STAGE/run-b"

run_build() {
	RUN=$1
	docker run --rm --platform linux/arm64 \
		-v "$SYSTEM_SOURCE:/input/SYSTEM:ro" \
		-v "$POLICY:/input/system-prune.tsv:ro" \
		-v "$INVENTORY:/usr/local/libexec/inventory-rootfs.py:ro" \
		-v "$PRUNE_TOOL:/usr/local/libexec/system-prune.py:ro" \
		-v "$RUN:/output" -e BIRD_SYSTEM_MKFS_TIME="$MKFS_TIME" \
		"$IMAGE" '
rm -rf /work && mkdir -p /work
unsquashfs -no-progress -d /work/source /input/SYSTEM >/output/unsquashfs-input.log
/usr/local/libexec/inventory-rootfs.py /work/source >/output/input-inventory.tsv
python3 /usr/local/libexec/system-prune.py apply /work/source \
  /input/system-prune.tsv "$BIRD_SYSTEM_MKFS_TIME" >/output/prune.log
mksquashfs /work/source /output/SYSTEM -noappend -no-progress -processors 1 \
  -no-xattrs -comp zstd -Xcompression-level 19 -b 1048576 \
  -mkfs-time "$BIRD_SYSTEM_MKFS_TIME" >/output/mksquashfs.log
unsquashfs -no-progress -d /work/repacked /output/SYSTEM >/output/unsquashfs-output.log
/usr/local/libexec/inventory-rootfs.py /work/repacked >/output/output-inventory.tsv
python3 /usr/local/libexec/system-prune.py verify /output/input-inventory.tsv \
  /output/output-inventory.tsv /input/system-prune.tsv >/output/policy-verification.tsv
'
}

run_build "$STAGE/run-a"
run_build "$STAGE/run-b"
for FILE in SYSTEM input-inventory.tsv output-inventory.tsv policy-verification.tsv; do
	cmp "$STAGE/run-a/$FILE" "$STAGE/run-b/$FILE" || fail "isolated pruned SYSTEM $FILE differs"
done
[ "$(sha256 "$SYSTEM_SOURCE")" = "$SYSTEM_SHA" ] || fail 'accepted SYSTEM changed during build'
[ "$(sha256 "$POLICY")" = "$POLICY_SHA" ] || fail 'prune policy changed during build'

mkdir "$STAGE/final"
for FILE in SYSTEM input-inventory.tsv output-inventory.tsv policy-verification.tsv; do
	cp "$STAGE/run-a/$FILE" "$STAGE/final/$FILE"
done
cp "$POLICY" "$STAGE/final/system-prune.tsv"
printf '%s\n' "$TOOLCHAIN" >"$STAGE/final/toolchain.tsv"
{
	printf 'schema\tbird-pruned-system-v1\n'
	printf 'input-system-sha256\t%s\n' "$SYSTEM_SHA"
	printf 'input-system-bytes\t%s\n' "$SYSTEM_BYTES"
	printf 'prune-policy-sha256\t%s\n' "$POLICY_SHA"
	printf 'prune-tool-sha256\t%s\n' "$TOOL_SHA"
	printf 'toolchain-recipe-sha256\t%s\n' "$RECIPE_SHA"
	printf 'container-image-id\t%s\n' "$(docker image inspect --format '{{.Id}}' "$IMAGE")"
	printf 'output-system-sha256\t%s\n' "$(sha256 "$STAGE/final/SYSTEM")"
	printf 'output-system-bytes\t%s\n' "$(file_bytes "$STAGE/final/SYSTEM")"
	printf 'output-inventory-sha256\t%s\n' "$(sha256 "$STAGE/final/output-inventory.tsv")"
} >"$STAGE/final/parity.tsv"

mv "$STAGE/final" "$OUTPUT"
trap - EXIT HUP INT TERM
rm -rf -- "$STAGE"
printf 'Pruned SYSTEM gate passed: %s\n' "$OUTPUT"
cat "$OUTPUT/parity.tsv"
cat "$OUTPUT/policy-verification.tsv"
