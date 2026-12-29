#!/bin/bash
# A development build signed with your own key, for your own handheld (docs/BUILDING.md).
#
#   own-build.sh OUT NUMBER FOLLOWS CARD_KEYS [STEP [LAST]]
#
# NUMBER is this build's number, higher than the one on your card. FOLLOWS is the number of
# the build on your card. CARD_KEYS is a copy of the public keys that build trusts
# (update/trust.pubs). Your build trusts them too, so official update files still install.
# Your key is made on the first run, in BIRD_OWN_KEYS (~/.config/birdos/build-keys).
# STEP and LAST are release.sh's: a later commit that only changed the launcher or PID 1
# needs STEP system.
set -euo pipefail
[[ $# -ge 4 && $# -le 6 ]] || { sed -n '2,12s/^# \{0,1\}//p' "$0"; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
out=$1; number=$2; follows=$3; card=$4
shift 4
if ! [[ $number =~ ^[0-9]+$ && $follows =~ ^[0-9]+$ ]]; then
    echo "NUMBER and FOLLOWS are whole numbers, such as 39 38, not '$number' and '$follows' (docs/BUILDING.md)"; exit 2
fi
((10#$number > 10#$follows)) || { echo "NUMBER ($number) has to be higher than FOLLOWS ($follows)"; exit 2; }
[[ -s $card ]] || { echo "no card keys in $card"; exit 2; }
keys=${BIRD_OWN_KEYS:-$HOME/.config/birdos/build-keys}
mkdir -p "$keys"
chmod 700 "$keys"
[[ -s $keys/key.pem ]] || (umask 077; openssl genrsa -out "$keys/key.pem" 4096 2>/dev/null)
openssl rsa -in "$keys/key.pem" -pubout -out "$keys/own.pub" 2>/dev/null
# Yours first, then the card's, each once. A build trusts at most three.
python3 -B - "$keys/key.pub" "$keys/own.pub" "$card" <<'PY'
import base64, re, sys
target, sources = sys.argv[1], sys.argv[2:]
keys = {}
for source in sources:
    for block, body in re.findall(r"(-----BEGIN PUBLIC KEY-----\n(.*?)-----END PUBLIC KEY-----)",
                                  open(source).read().replace("\r", ""), re.S):
        keys.setdefault(base64.b64decode(body), block + "\n")
if len(keys) < 2:
    sys.exit(f"no other public key in {sources[-1]}")
if len(keys) > 3:
    sys.exit(f"{len(keys)} keys, and a build trusts at most three: take out of {sources[-1]} a key that neither signed the build on your card nor signs official updates")
open(target, "w").write("".join(keys.values()))
PY
# Where Homebrew does not put them (build-stock-root-early-initramfs.sh).
if [[ $(uname) != Darwin ]]; then
    export CLANG=${CLANG:-$(command -v clang || true)} LLD=${LLD:-$(command -v ld.lld || true)}
    export READELF=${READELF:-$(command -v llvm-readelf || true)}
fi
export BIRD_OWN=1 BIRD_KEEP=1 BIRD_SOURCE_VOLUME=${BIRD_SOURCE_VOLUME:-bird-own}
exec "$here/release.sh" "$out" "$number" "$follows" "$keys" "$@"
