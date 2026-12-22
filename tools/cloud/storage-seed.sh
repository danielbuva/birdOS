#!/bin/bash
# Fetch the three locked seed sources where codeload is refused, then print the
# stock and source digests of a checkout. Usage: seed.sh REPO [INPUTS_DIR]
set -euo pipefail
repo=$(cd "$1" && pwd); in=${2:-/tmp/seed-inputs}; mkdir -p "$in"; in=$(cd "$in" && pwd)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
get() { # NAME OWNER/REPO COMMIT: git archive | gzip -n gives codeload's exact bytes
    [ -s "$in/$1" ] && return 0
    git init -q "$work/$1"; git -C "$work/$1" fetch -q --depth 1 "https://github.com/$2" "$3"
    git -C "$work/$1" archive --prefix="${2#*/}-$3/" "$3" | gzip -n >"$in/$1"
}
get patches.tgz ROCKNIX/distribution 3e4ee5852e6ca5ea73a38369d2639fad2262648b
get hotkey.tgz ROCKNIX/rocknix-hotkey cc3a863199a71a350db05e9d0d0e646a8411332c
[ -s "$in/hiscore.dat" ] || curl -sSfL -o "$in/hiscore.dat" https://raw.githubusercontent.com/libretro/mame/a90e86e100f79533f257ac2b30ccefe26a76daad/plugins/hiscore/hiscore.dat
(cd "$in" && for n in patches.tgz hotkey.tgz hiscore.dat; do
    awk -v n=$n '$2==n{print $1"  "n}' "$repo/tools/system/sources"; done | sha256sum -c -)
python3 -B - "$repo" "$in" "$work" <<'E'
import shutil, sys, tarfile
from pathlib import Path
repo, inputs, work = map(Path, sys.argv[1:])
sys.path.insert(0, str(repo/"kernel/rocknix"))
import storage_seed as seed
text = (repo/"kernel/rocknix/tests/test-storage-seed.py").read_text()
part = text[text.index("def source_defaults("):text.index("def check_source_profile")]
ns = dict(seed=seed, Path=Path, shutil=shutil, tarfile=tarfile); exec(part, ns)
tree = work/"tree"; ns["source_defaults"](inputs, tree)
opt = tree/"usr/config/retroarch/config/Gambatte/Gambatte.opt"; opt.parent.mkdir(parents=True)
opt.write_bytes(b'gambatte_gbc_color_correction = "disabled"\n')
for name, source in (("stock", False), ("source", True)):
    seed.build(work/name, tree, source=source)
    print(name, seed.digest(work/name), seed.usage(work/name))
E
