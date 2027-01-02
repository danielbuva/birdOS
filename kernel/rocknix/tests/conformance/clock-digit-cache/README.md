Host/guest only. Clock digits_draw uses bounded memcpy instead of snprintf(%s); computed length and original 16-byte truncation retained. No settings, time, audio or persistence operations. Native test-clock-digits-ordinary 300 exact incremental/fresh ordinary cases; matched baseline/candidate additional 300 exact frames. Existing test-clock-screen-size 300 frames, 90 centered bodies and 100 footers, zero text cuts. ARM64 guest pinned Clang/LLD19.1.7 and QEMU10.0.13 30 routes, each repeated twice with same count, byte-identical hashes from baseline and candidate, all strictly lower.
720x480 first: 65106 -> 64735
720x480 tick: 11255 -> 10878
720x480 same: 571 -> 193
720x480 minute: 46263 -> 45888
720x480 midnight: 94435 -> 94063
720x480 twelve: 58958 -> 58586
720x480 timer: 16168 -> 15798
720x480 stopwatch: 64879 -> 64508
720x480 lap: 11775 -> 11398
720x480 long: 1760 -> 1383
640x480 first: 65152 -> 64785
640x480 tick: 11274 -> 10900
640x480 same: 586 -> 212
640x480 minute: 46290 -> 45916
640x480 midnight: 94474 -> 94100
640x480 twelve: 58997 -> 58623
640x480 timer: 16187 -> 15820
640x480 stopwatch: 69149 -> 68782
640x480 lap: 11794 -> 11420
640x480 long: 6346 -> 5972
720x720 first: 65138 -> 64767
720x720 tick: 11258 -> 10881
720x720 same: 571 -> 193
720x720 minute: 46272 -> 45897
720x720 midnight: 94453 -> 94081
720x720 twelve: 58976 -> 58604
720x720 timer: 16171 -> 15801
720x720 stopwatch: 64914 -> 64543
720x720 lap: 11778 -> 11401
720x720 long: 1763 -> 1386

Root integration: python3 -B kernel/rocknix/tests/test-clock-digits-ordinary.py passed.
