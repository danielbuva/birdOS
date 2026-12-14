#!/bin/bash
# Offline gate. The actual cross-build additionally checks flags and NEEDED.
set -euo pipefail
cd "$(dirname "$0")/../../.."
dir=tools/retroarch
bash -n "$dir/build.sh"
bash -n "$dir/compile.sh"
awk '
    NF != 2 || length($1) != 64 || $1 !~ /^[0-9a-f]+$/ { exit 1 }
    $2 !~ /^[a-zA-Z0-9.+_~%:-]+_(arm64|all|amd64)\.deb$/ || seen[$2]++ { exit 1 }
    /_amd64.deb$/ { host++ }
    /_arm64.deb$/ { target++ }
    END { if (host != 1 || !target) exit 1 }
' "$dir/sdk.sha256"
WORK=$(mktemp -d)
export WORK
trap 'rm -rf "$WORK"' EXIT
mkdir "$WORK/inputs"
echo truncated >"$WORK/inputs/source.tgz"
for mode in check control game pilot; do
    if "$dir/build.sh" "$mode" >"$WORK/log" 2>&1; then exit 1; fi
    grep -q 'source.tgz: FAILED' "$WORK/log"
    test ! -e "$WORK/$mode"
done
bash -n "$dir/providers.sh"
echo truncated >"$WORK/inputs/gambatte.tgz"
echo truncated >"$WORK/inputs/zlib.tgz"
if "$dir/build.sh" providers >"$WORK/log" 2>&1; then exit 1; fi
grep -q 'gambatte.tgz: FAILED' "$WORK/log"
grep -q 'zlib.tgz: FAILED' "$WORK/log"
test ! -e "$WORK/providers"
if SQUASHFS="$WORK/inputs/zlib.tgz" "$dir/build.sh" reference >"$WORK/log" 2>&1; then exit 1; fi
test ! -e "$WORK/reference"

PYTHONPATH="$dir" python3 -B - "$WORK" <<'PY'
from pathlib import Path
import json
import sys
import tarfile
from unittest.mock import patch
import runtime

base = Path(sys.argv[1])
lib = base / "usr/lib"
lib.mkdir(parents=True)
(lib / "a").write_bytes(b"a")
(lib / "b").write_bytes(b"b")
(lib / "shared").symlink_to("a")
(lib / "other").symlink_to("shared")
(lib / "bad").symlink_to("/usr/lib/a")
(lib / "cycle").symlink_to("cycle")
(lib / "empty").touch()
for name in ("bad", "cycle", "empty", "missing"):
    try:
        runtime.Bundle(base, base).elf("usr/lib/" + name)
    except ValueError:
        continue
    raise AssertionError(name)
try:
    runtime.inspect(lib / "a")
except ValueError:
    pass
else:
    raise AssertionError("non-ELF accepted")

def inspect(path):
    return (["b"] if path.name == "a" else ["shared"], [], [])

with patch.object(runtime, "inspect", inspect):
    for n in ("one", "two"):
        b = runtime.Bundle(base, base)
        b.elf("usr/lib/shared")
        b.elf("usr/lib/other")
        assert len(b.edges) == 2 and b.edges["usr/lib/b"] == ["usr/lib/a"]
        b.write(base / n)
assert (base / "one.tar").read_bytes() == (base / "two.tar").read_bytes()
with tarfile.open(base / "one.tar") as tar:
    assert tar.getmember("usr/lib/other").linkname == "shared"
    assert tar.extractfile("usr/lib/a").read() == b"a"
isolated = runtime.Bundle(base)
isolated.add("usr/bin/mpv", lib / "a")
isolated.add("usr/lib/a")
isolated.write(base / "source")
with tarfile.open(base / "source.tar") as tar:
    assert tar.getmember("usr/bin/mpv").mode == 0o755
    assert tar.getmember("usr/lib/a").mode == 0o644
assert {x["owner"] for x in json.loads((base / "source.json").read_text())["files"].values()} == {"source"}
binary = base / "elf"
binary.write_bytes(b"\x7fELF\x02\x01" + b"\0" * 12 + b"\xb7\0")
with patch.object(runtime.subprocess, "check_output", return_value="(RUNPATH) Library runpath: []"):
    assert runtime.inspect(binary) == ([], [], [])
with patch.object(runtime.subprocess, "check_output", return_value="(RUNPATH) Library runpath: [.]"):
    try:
        runtime.inspect(binary)
    except ValueError:
        pass
    else:
        raise AssertionError("relative RUNPATH accepted")
PY
# Board layer is title-independent. Only the existing checked save helper
# may assign per-content paths.
awk '
    NF != 3 || $2 != "=" || $3 !~ /^"[a-z0-9_]*"$/ || seen[$1]++ { exit 1 }
    /directory|in_content_dir|include|[\/]/ { exit 1 }
    END { if (!seen["menu_driver"] || !seen["savestate_auto_save"]) exit 1 }
' "$dir/gb.cfg"
