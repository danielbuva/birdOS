Host and ARM64 guest only; ordinary original in-memory Guide section/prose text.
Baseline source 60a9cb07 apps/guide/guide.c, identical common kit and toolchain inputs. Candidate replaces exact bounded section-label formatting with bounded length + copy, preserving byte precision and NUL handling; 11 fixed percent labels avoid runtime formatting. No appearance, layout, saved places, reader I/O, actual guide files, service, scraper, network or physical device.
Actual Contents / Jump list open, ordinary move, and lower-page press routes (the square percent list fits, so its last press is a move). Native matched baseline/candidate: 180 exact full XRGB frames, selected top, and labels across 10 languages × 3 panels × 6 routes. Independent permanent test-guide-contents.py: 180 exact raster/reference route comparisons, direct label bytes including wrapped multibyte heading and 90-byte cap. Existing test-guide-text-ordinary.py passes all 3 native panels.
Native wrapped snprintf format calls attributable to list labels: 9 visible labels eliminated on standard-panel open/scroll, 2 on move; square section open/scroll 17; square percent open 11, move/end press 2. Other fixed panel formatting unaffected.
Pinned guest Clang/LLD 19.1.7, QEMU-user 10.0.13 (dispatch proxy; no hardware timing). Single-press fixture guest-short.log: all 18 matched actual routes lower with exact selected top and pixels.
720x480 heading first 671523 -> 667987; move 52671 -> 51891; scroll 243811 -> 240301.
720x480 percent first 497869 -> 492911; move 13022 -> 11940; scroll 77026 -> 72066.
640x480 heading first 673350 -> 669840; move 52236 -> 51456; scroll 241857 -> 238347.
640x480 percent first 499531 -> 494599; move 12550 -> 11468; scroll 74911 -> 69951.
720x720 heading first 876876 -> 870220; move 51683 -> 50903; scroll 456486 -> 449856.
720x720 percent first 503984 -> 497916; move 13149 -> 12067; bottom move 15530 -> 14420.
Matched default static guest fixture ELF: file +64 bytes; size text +64, BSS -80, data unchanged (fixture-only, not installed SYSTEM). No retained caches or added heap. The retained native gate exercises the actual Contents and Jump routes and independent label/reference raster checks. Original longer-scroll experiment also passed all paired default routes; use short fixture/log as final reproducible evidence.

Root integration: python3 -B kernel/rocknix/tests/test-guide-contents.py and test-guide-text-ordinary.py both passed.
