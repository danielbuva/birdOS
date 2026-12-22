#!/bin/sh
# The loader's panel wake: see kernel/uboot-fast/panel/README.md.
set -eu
PANEL=$(CDPATH= cd -- "$(dirname "$0")/../../uboot-fast/panel" && pwd)
exec "$PANEL/test-panel.sh"
