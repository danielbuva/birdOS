#!/bin/bash
# Fill the package folder $1 (docs/APPS.md). Upstream without a patch, and without its
# web page, its updater and QUIC. Needs a Go as new as syncthing/go.mod says.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
out=$1
"$root/tools/apps/sync/build.sh" syncthing "things layouts" "$out"
cd syncthing
version=$(awk -F'\t' '$1 == "git" && $2 == "syncthing" { print $4 }' "$root/apps/syncthing/upstream.tsv")
build=github.com/syncthing/syncthing/lib/build
CGO_ENABLED=0 GOFLAGS=-mod=readonly GOOS=linux GOARCH=${GOARCH:-arm64} go build -trimpath -tags noupgrade,noassets,noquic \
	-ldflags "-s -w -X $build.Version=$version -X $build.Host=birdos -X $build.User=birdos" -o "$out/bin/syncthing" ./cmd/syncthing
install -m644 LICENSE "$out/LICENSES/syncthing-MPL-2.0.txt"
install -m644 AUTHORS "$out/LICENSES/syncthing-AUTHORS.txt"
# The notices of every module in the program.
GOOS=linux GOARCH=${GOARCH:-arm64} CGO_ENABLED=0 GOFLAGS=-mod=readonly go list -deps -tags noupgrade,noassets,noquic \
	-f '{{with .Module}}{{if not .Main}}{{.Path}} {{.Version}} {{.Dir}}{{end}}{{end}}' ./cmd/syncthing | LC_ALL=C sort -u |
	while read -r module number dir; do
		printf '==== %s %s\n' "$module" "$number"
		find "$dir" -maxdepth 1 -type f \( -iname 'license*' -o -iname 'licence*' -o -iname 'copying*' -o -iname 'notice*' \) \
			-exec cat {} +
	done >"$out/LICENSES/syncthing-modules.txt"
