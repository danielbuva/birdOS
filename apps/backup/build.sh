#!/bin/bash
# Fill the package folder $1 (docs/APPS.md).
exec "$(dirname "${BASH_SOURCE[0]}")/../../tools/apps/sync/build.sh" backup "things spare people" "$1"
