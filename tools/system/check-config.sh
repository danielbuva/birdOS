#!/bin/bash
# Kconfig silently drops requests whose dependencies are unsatisfied.
set -eu
awk '
    NR == FNR { if (/^BR2_.*=/ || /^# BR2_.* is not set$/) need[$0]=1; next }
    { delete need[$0] }
    END { for (line in need) { print "Missing Kconfig choice: " line; bad=1 }; exit bad }
' "$1" "$2" >&2
