# Radio stopped-status work (verified host)

The stopped Radio uses one of eight bounded literals (or the empty string)
when there is no separate notice. The previous path copied that literal into
a 320-byte local buffer with snprintf on every full home and choice picture.
The literal can go directly to the same status widget. Notice and dynamic
status formatting, translation, selection and rendering are unchanged.

Run a matched host comparison from the repository root, retaining the prior
source independently:

```sh
git show e4626b886c41488d916585cfdf1af605d461556f:apps/radio/app.c > /tmp/radio-before.c
python3 -B kernel/rocknix/tests/conformance/radio-status-work/compare.py --root . --before /tmp/radio-before.c
```

The test uses the real Radio home and genre pictures, two normal selection
moves, eight ordinary stopped-state fixture choices and two controls (a notice
and a paused fictional station), three screen resolutions and all ten
languages. It checks the complete paired raster byte for byte and counts
actual calls to snprintf within the matched full-picture routes, using a
linker wrapper. Neither the player nor any network/service is started; no
card state or user data are loaded or changed.

Result: 1,200 identical full-picture pairs; 960 stopped picture pairs each
remove one specific formatting call. Raw counts are
13,920 -> 12,960 stopped-frame formatting calls (one call per picture);
3,480 -> 3,480 control-frame calls. This is a call count, not a time estimate.

A matched cross-compile with the same GCC 14 AArch64 cortex-a53 -Os flags
and upstream Radio/kit source set compiled and linked both versions. Stripped
ELF size was 134,304 bytes on both sides, aggregate text size 88,535 -> 88,519,
data and BSS unchanged. No change to the reproducible build recipe was needed.
There is no hardware timing, runtime memory or battery claim.
