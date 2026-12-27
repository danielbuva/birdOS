#!/bin/sh
# compose.sh takes a source that a server packed another way, and no other contents.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v sha256sum >/dev/null && command -v bzip2 >/dev/null || { echo 'SKIP: no sha256sum or bzip2'; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-repacked.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
cd "$TMP"
sed -n '/^repacked() {/,/^}/p' "$ROOT/tools/system/compose.sh" >function.sh
mkdir bin
# A server: hands out the file "served".
cat >bin/curl <<'SH'
#!/bin/sh
while [ "$1" != -o ]; do shift; done
cp served "$2"
SH
chmod +x bin/curl
echo 'made-up source' >tar
want=$(sha256sum tar | cut -c1-64)
bzip2 -9 -c tar >recorded
echo '{"source": "a.tar.bz2"}' >packages.json
fetch() {
	PATH=$TMP/bin:$PATH BR2_DL_DIR=$TMP/dl bash -euo pipefail -c \
		'. ./function.sh; repacked "$1" "bzip2 -9" a "$2" https://example.invalid/a' _ "$want" "${1:-a.tar.bz2}"
}
for packing in 'gzip -1' 'bzip2 -1'; do
	rm -rf dl
	$packing -c tar >served
	fetch
	cmp dl/a/a.tar.bz2 recorded
	[ "$(ls dl/a)" = a.tar.bz2 ]
done
rm -rf dl
echo 'other source' | gzip >served
if fetch 2>/dev/null; then echo 'other contents were accepted' >&2; exit 1; fi
[ ! -e dl/a/a.tar.bz2 ]
# Nothing is fetched for a file that is there, or that this configuration does not use.
rm -rf dl served
mkdir -p dl/a
cp recorded dl/a/a.tar.bz2
fetch
rm -rf dl
fetch b.tar.bz2
[ ! -e dl ]
