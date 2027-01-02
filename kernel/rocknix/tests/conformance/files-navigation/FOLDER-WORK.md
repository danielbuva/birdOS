# CB Files — reuse the current folder length and fitting breadcrumb width

The ordinary read-only folder scan uses the same current `here` path for
all entries. Calculate its length once per synchronous acquisition instead
of rescanning it for every row; the existing length guard and file type
checks are unchanged. Reuse a successfully measured breadcrumb width for
rendering. No file operation, save/restore, setting or UI appearance changed.

```
D=$(mktemp -d)
git show e6922271:apps/files/files.c > "$D/before.c"
python3 -B kernel/rocknix/tests/conformance/files-navigation/compare-folder-work.py --repo . --before "$D/before.c"
rm -r "$D"
python3 -B kernel/rocknix/tests/test-conformance-files-navigation.py
python3 -B kernel/rocknix/tests/test-files-screen-size.py
```

Cloud native matched GCC `-O2` helper, seven ordinary navigated paths on
three geometries, 2,048 fictional documents plus a folder. All 21 full
canvases and serialized ordered entries (names, size, mtime, folder/mark)
match exactly. Original directory inventory and bytes unchanged. Actual
counted calls for current-path length 2049→1 per large acquisition, 4→1 at
top. Combined breadcrumb width calls across seven draw routes: 51→48
normal and square, 51→49 narrow. Uninstrumented assembly confirms one fewer
length call in `add_entry`, moved to `read_folder` once per acquisition.
Root replay matched the comparator, external read-only navigation passed
11 distinct pictures and inverse routes with unchanged card contents.
The screen-size gate passed 30 exact default and 30 narrow free-space
frames using Clang19; the default strict GCC compile hit warnings and did
not execute the fixture (no warning flags or test thresholds changed).
No measured physical latency or filesystem-write claim.
