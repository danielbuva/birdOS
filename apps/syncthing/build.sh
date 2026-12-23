#!/bin/bash
# Fill the package folder $1 (docs/APPS.md). Upstream without a patch, and without its
# web page, its updater and QUIC. Needs a Go as new as syncthing/go.mod says.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
out=$1
"$root/tools/apps/sync/build.sh" syncthing things "$out"
cd syncthing
version=$(awk -F'\t' '$1 == "git" && $2 == "syncthing" { print $4 }' "$root/apps/syncthing/upstream.tsv")
build=github.com/syncthing/syncthing/lib/build
CGO_ENABLED=0 GOFLAGS=-mod=readonly GOOS=linux GOARCH=${GOARCH:-arm64} go build -trimpath -tags noupgrade,noassets,noquic \
	-ldflags "-s -w -X $build.Version=$version -X $build.Host=birdos -X $build.User=birdos" -o "$out/bin/syncthing" ./cmd/syncthing
install -m644 LICENSE "$out/LICENSES/syncthing-MPL-2.0.txt"
install -m644 AUTHORS "$out/LICENSES/syncthing-AUTHORS.txt"
