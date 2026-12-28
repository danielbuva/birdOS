#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Keep the offline readers and patch controls testable without PSPDEV or QEMU.
set -euo pipefail
cd "$(dirname "$0")/../../../tools/psp-cpu"
for script in *.sh */*.sh; do
    bash -n "$script"
done
for patch in */*.patch patches/combined/*.patch; do
    git apply --numstat < "$patch" > /dev/null
done
exec python3 -B test.py
