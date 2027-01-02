# CB shared list value measurement reuse

**Host and ARM64 guest, January 2, 2027.** Ordinary list rows with a
nonempty right-aligned value used to translate and measure the same text
twice: once to draw the value and once to reserve its width. Reuse the
measurement at the same point; public right-aligned text behavior, clipping,
the existing 63-byte value copy, ordering and glyphs stay unchanged.
No new cache, allocation or retained state; no settings, network, real
account, save, startup, device or theme behavior changed.

Existing five native Playtime, Achievements, Files, Picture, Calculator
redraw fixtures passed; root post-merge rerun: four native suites directly
passed with optional guest flags absent. Achievements skipped in the
generic runner for missing SDK environment, then passed its 90 native
comparisons when run directly with the pinned SDK headers. Separate
`test-app-kit-sizes.py` passed 180 exact default/narrow frames, 40 long-hint
ink, 40 dialog/keyboard/QR, 30 list-ink comparisons and seven ordinary
value-copy cases on each of three geometries.

Matched original/candidate ARM64 guest traces from original generated
read-only fixture paths, Clang/LLD19.1.7/QEMU10.0.13, repeated each count
twice and asserted full pixels exact. This includes a non-list Calculator
control, English and Japanese, three panel geometries. Dispatch counts
below are virtual host counts, not physical timings. Two signed-out
Achievements routes differ by +2 dispatches each (<0.008%, no meaningful
latency difference); unchanged controls remain exact. All actual
value-bearing routes improve; the Japanese history route removes
15,848 dispatches. No new budget or threshold was added.
720x480 en playtime move 35170 -> 34852
720x480 en playtime week 95454 -> 94977
720x480 en playtime history 1366475 -> 1365681
720x480 en achievements signed-out 26660 -> 26662
720x480 en achievements summary 45211 -> 44733
720x480 en achievements help 755278 -> 755278
720x480 en files plain 63629 -> 63231
720x480 en files marked 60671 -> 60273
720x480 en files clamp 121 -> 121
720x480 en picture page 98254 -> 97936
720x480 en picture game 92205 -> 91007
720x480 en calculator move 6836 -> 6836
720x480 en calculator digit 14995 -> 14995
720x480 en calculator equals 20216 -> 20216
720x480 en calculator delete 13546 -> 13546
720x480 en calculator clear 8976 -> 8976
640x480 ja playtime move 58860 -> 53492
640x480 ja playtime week 186600 -> 178548
640x480 ja playtime history 1650290 -> 1634442
640x480 ja picture page 243361 -> 235287
640x480 ja picture game 192227 -> 186763
640x480 ja calculator move 16679 -> 16679
640x480 ja calculator digit 24014 -> 24014
640x480 ja calculator equals 30397 -> 30397
640x480 ja calculator delete 22524 -> 22524
640x480 ja calculator clear 17872 -> 17872
720x720 ja playtime move 58702 -> 53334
720x720 ja playtime week 184965 -> 176913
720x720 ja achievements summary 114910 -> 109500
720x720 ja achievements signed-out 53405 -> 53407
720x720 ja files plain 99235 -> 93687
720x720 ja picture game 189975 -> 184511
720x720 ja calculator move 16718 -> 16718

Retained positive tests: test-app-kit-sizes.py, test-playtime-redraw-work.py,
test-achievements-redraw-work.py (requires BIRD_RC_HEADERS), test-files-redraw-work.py,
test-picture-redraw-work.py and test-calculator-redraw-work.py.
Matched dispatch comparison used existing redraw fixture entrypoints and the
same kit/translation inputs in independent baseline and candidate builds.
