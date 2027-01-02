# CB Battery — reuse the newest matching history interval

Ordinary read-only synthetic histories, no actual journal/gauge/device input
or file writes. The reverse lookup already proved the newest candidate's
start and boot before scanning it again. Return it directly if active. If
ended, retain its cursor for the next earlier point, examine the same older
candidates. The previous per-title totals and ordering remain unchanged.

```
python3 -B kernel/rocknix/tests/test-battery-title-work.py
python3 -B kernel/rocknix/tests/test-battery-estimates-ordinary.py
python3 -B kernel/rocknix/tests/test-battery-screen-size.py
python3 -B kernel/rocknix/tests/test-battery-redraw-work.py
```

Host exact original histories: boot comparisons 6111→5087 (both 64-session
fixtures), 11969→11409 (140-session), 449→273 (262 reverse game/menu points
across two boots). Exact expected totals and matches all passed. Root native
screen replay 150 frames across three geometries plus 30 square-body checks,
150 exact ordinary redraw routes; optional matched ARM64 redraw budget
not selected. Agent's additional integrated canvas 40 digests across all
10 languages were exact; native linked text/data/BSS unchanged. The
`history-pixel-work.c` witness builds with GCC `-O2 -ffunction-sections
-fdata-sections -Wl,--gc-sections -I . -I apps/kit` plus `apps/kit/bird-kit.c`
and `apps/kit/qrcodegen.c`, and ordinary generated translations with
KIT_WORDS, KIT_LANGUAGE, KIT_LAYOUT=normal file, KIT_LAYOUT_STYLE=colour file.

ARM64 guest analysis only: GCC 14.2 `-std=gnu11 -O2 -static -fno-pie -no-pie
-ffunction-sections -fdata-sections -Wl,--gc-sections -I . -I apps/battery`
builds `history-guest-work.c` against original/candidate `history.h` and
same updated test source. QEMU ARM64-user 10.0.13 `-one-insn-per-tb -d
exec,nochain` between measure_begin/end yields 35,620→27,970 dispatches
(−21.5%) for the same 262 reverse ordinary points. Use baseline header at
`1ba0ed2e`, same test/harness in disposable copy; no protected measurement
implementation changed. Measured ELF text −8 bytes, data and BSS identical.
No complete-system or physical latency claim, and no save/parser/write changes.
