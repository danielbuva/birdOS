#!/bin/bash
# Fill the package folder $1 (docs/APPS.md). Upstream without a patch, built with its own
# switches for small devices: https://tailscale.com/docs/how-to/set-up-small-tailscale
# Needs the Go that tailscale/go.mod names. go.sum pins every module.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
out=$1
# netstack answers MagicDNS, resolved and dbus hand names to birdOS's own resolver.
keep=osrouter,netstack,nattraversal,portmapper,dns,resolved,dbus,cachenetmap,peerapiclient,cli
"$root/tools/apps/sync/build.sh" tailscale web "$out"
(
	cd tailscale
	export CGO_ENABLED=0 GOFLAGS=-mod=readonly GOTOOLCHAIN=${GOTOOLCHAIN:-auto}
	tags=$(go run ./cmd/featuretags --min --add=$keep),ts_include_cli
	GOOS=linux GOARCH=${GOARCH:-arm64} go build -trimpath -tags "$tags" -o "$out/bin/tailscaled" \
		-ldflags "-s -w -X tailscale.com/version.longStamp=$(cat VERSION.txt)-birdos -X tailscale.com/version.shortStamp=$(cat VERSION.txt)" \
		./cmd/tailscaled
	install -m644 LICENSE "$out/LICENSES/tailscale-BSD-3-Clause.txt"
	install -m644 licenses/tailscale.md "$out/LICENSES/tailscale-modules.md"
)
# One program: under this name it is the command line.
ln -s tailscaled "$out/bin/tailscale"
