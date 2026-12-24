#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# xmbird's two menu programs. usage: tools/xmbird/build.sh OUT [extra flags...]
exec sh "$(dirname "$0")/../look/build.sh" xmbird "$@"
