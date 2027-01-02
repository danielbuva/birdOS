# CB Calendar: direct day-label formatting

The ordinary Calendar month painter calls the general-purpose `snprintf`
for each day of the month even though the number is bounded to 1–31. Write
one or two decimal digits into its existing text buffer instead, before the
same text-width and draw calls. There is no additional table, allocation,
initialization, preference action, or temporal logic. No alarm, timer,
clock-setting, date arithmetic, input navigation, or look changes.

Reproduce the exact paired native comparison against the pre-change source
from the same review history (`87854c93`):

```sh
D=$(mktemp -d)
git show 87854c93:apps/clock/clock.c > "$D/before.c"
python3 -B kernel/rocknix/tests/conformance/calendar-day-work/compare.py --before "$D/before.c"
rm -r "$D"
```

The harness calls the actual `month_draw` with constructed ordinary UTC dates
and an isolated in-memory kit, not live RTC. Twenty-four distinct months
include boundary years 1970 and 2099, leap/non-leap February, each month
length, the normal and Monday-first layouts, and today's highlight versus a
different valid month. It measures executed external `snprintf` calls through
a linker wrapper and streams paired whole rasters, byte-for-byte. Both
versions use the same compiler, kit, language data, layout and inputs. No
screenshots are retained. Only ordinary positive cases are used.

Jan 2 2027 cloud Linux x86-64, GCC 14.2.0 `-Os`: 480 exact frame pairs per
geometry, all ten languages, 720×480, 640×480, 720×720, for **1,440 whole
rasters / 562,176,000 compared pixels**. The day-cell formatting count is
reduced from 28–31 to zero per month, 43,620 fewer `snprintf` calls total under
the matched inputs. All non-day formatting calls unchanged. This is a work
count, not a frame or physical latency measurement. Both baseline and
candidate standalone native builds also passed the calendar-only route of
`test-conformance-clock-navigation.py`: neighboring month equivalence and
reversal, 12-month walks, year jumps and today navigation, unchanged original
synthetic preferences. No actual time setting, running timer/alarm, device
or save-file operation.

Using the existing AArch64 Debian GCC 14.2.0-19 cross-toolchain and actual
`apps/clock/build.sh` executable flags (`-mcpu=cortex-a53 -Os -s`, section
GC), both stripped Clock programs are 134,072 bytes; `size` reports text
86,061, data 2,008, BSS 1,487,544 bytes in both. Native host text was +16 B,
data/BSS unchanged. No physical-device timing or full system build claim.
