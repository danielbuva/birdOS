#!/bin/bash
# Builds every app the store's list offers, signs it and writes the list.
#
#   release.sh KEY OUT [ID...]     ID: only these, also ones that are held back
#
# KEY signs the packages: the apps key for a release, a throwaway one for a
# trial. OUT gets ID-NUMBER.birdapp, apps.tsv and logs/. A package that is
# there already is kept, so a stopped run goes on. Nothing is sent anywhere.
#
# Needs Docker and a connection. The compilers are in toolbox/Dockerfile, the
# same on a Mac and in the cloud, so nothing of the system's own build is
# needed. PICTURE_INDEX=file spares fetching the scraper's lists again.
# TOOLBOX=image uses a toolbox that is there. JOBS builds at once (2).
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$here/../.." && pwd)
url=${APPS_URL:-https://github.com/danielbuva/birdOS/releases/download/apps}
[ $# -ge 2 ] || { sed -n '2,15s/^# \{0,1\}//p' "$0"; exit 2; }
key=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
mkdir -p "$2/logs"
out=$(cd "$2" && pwd)
shift 2
# The handheld checks RSA of 3072 bits. Better to hear it now than after the builds.
openssl rsa -in "$key" -noout -text 2>/dev/null | grep -q '(3072 bit' || { echo "$key is no RSA key of 3072 bits" >&2; exit 1; }
ids=("$@")
[ $# -gt 0 ] || while IFS=$'\t' read -r state id _; do [ "$state" != list ] || ids+=("$id"); done <"$here/list.tsv"

box=${TOOLBOX:-birdos-apps:$(cat "$here"/toolbox/* | openssl dgst -sha256 -r | cut -c1-12)}
docker image inspect "$box" >/dev/null 2>&1 || docker build -t "$box" "$here/toolbox"

args=(--rm -v "$root:/bird:ro" -v "$key:/key:ro" -v "$out:/packages" -e OWNER="$(id -u):$(id -g)" -e PYTHONDONTWRITEBYTECODE=1)
[ -z "${PICTURE_INDEX:-}" ] || args+=(-v "$(realpath "$PICTURE_INDEX"):/picture-index.bin:ro" -e PICTURE_INDEX=/picture-index.bin)
# A build host behind a proxy: its address and its certificate.
if [ -n "${https_proxy:-}" ]; then
    args+=(--network host -e http_proxy -e https_proxy -e no_proxy)
    [ -z "${SSL_CERT_FILE:-}" ] || args+=(-v "$SSL_CERT_FILE:/ca.pem:ro" -e SSL_CERT_FILE=/ca.pem -e GIT_SSL_CAINFO=/ca.pem -e CURL_CA_BUNDLE=/ca.pem)
fi

one() {
    local id=$1 number
    number=$(awk -F'\t' '$1 == "number" { print $2 }' "$root/apps/$id/app.tsv")
    [ ! -f "$out/$id-$number.birdapp" ] || { echo "kept    $id"; return 0; }
    if docker run "${args[@]}" "$box" bash -euc '
        python3 /bird/tools/apps/app.py build "$1" /key /tmp/made
        chown "$OWNER" /tmp/made/*; mv /tmp/made/* /packages/' build "$id" >"$out/logs/$id.log" 2>&1; then
        echo "built   $id"
    else
        echo "FAILED  $id: $out/logs/$id.log"
        return 1
    fi
}
failed=0
# Bash 3 on a Mac: no wait -n, so each worker takes every JOBS-th app.
jobs=${JOBS:-2} workers=()
for ((w = 0; w < jobs; w++)); do
    ( bad=0; for ((i = w; i < ${#ids[@]}; i += jobs)); do one "${ids[i]}" || bad=1; done; exit $bad ) &
    workers+=($!)
done
for w in "${workers[@]}"; do wait "$w" || failed=1; done
[ $failed = 0 ] || exit 1
python3 -B "$here/app.py" catalogue "$out" "$url" "$out/apps.tsv"
echo "$(grep -c '^app' "$out/apps.tsv") apps in $out/apps.tsv, for $url"
