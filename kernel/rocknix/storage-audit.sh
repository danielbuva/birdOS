#!/bin/sh
# Run on the handheld. A non-recursive bind hides all child mounts.
set -eu
view=$(mktemp -d /run/bird-storage.XXXXXX)
trap 'umount "$view" && rmdir "$view"' EXIT
mount --bind /storage "$view"
df -k "$view"
python3 - "$view" <<'PY'
import collections, os, sys
root = sys.argv[1]
s = os.statvfs(root)
print("inodes used/free", s.f_files-s.f_ffree, s.f_ffree)
totals = collections.Counter()
seen = set()
for base, dirs, files in os.walk(root):
    for name in dirs + files:
        path = os.path.join(base, name)
        st = os.lstat(path)
        if st.st_ino in seen:
            continue
        seen.add(st.st_ino)
        key = "/".join(os.path.relpath(path, root).split("/")[:2])
        totals[key] += st.st_blocks // 2
for key, kib in totals.most_common(25):
    print(kib, key)
PY
