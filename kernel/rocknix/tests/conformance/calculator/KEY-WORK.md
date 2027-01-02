# CB1–CB3 — Calculator fixed-key input work (host and build)

The key labels are fixed one-byte values, except `DEL` whose first byte is
unique. Pass the selected byte and append directly to the already measured
end of the expression, rather than comparing two strings and scanning the
existing line again via `strcat`. Keep the existing maximum length, result
continuation, erase/equal logic, glyphs, language and layout. No setup work is
added at first picture; no new state or lookup table.

Reproduce the matched native GCC 14.2.0 `-Os` comparison against the actual
pre-change Calculator file (the tested review checkpoint was `3b3800b4`):

```
git show 3b3800b4:apps/calculator/calculator.c > /tmp/calculator-before.c
python3 -B kernel/rocknix/tests/conformance/calculator/compare-key-work.py --before /tmp/calculator-before.c
python3 -B kernel/rocknix/tests/test-calculator-screen-size.py
python3 -B kernel/rocknix/tests/test-calculator-redraw-work.py
python3 -B kernel/rocknix/tests/test-conformance-calculator.py
```

The comparison harness exercises actual Calculator entry and its normal
keypress path in an isolated in-memory kit, checks resulting state, and
compares whole post-press rasters. Link wrappers count executed *external*
`strlen`, `strcmp`, `strcat`, and `kit_text_width` calls from initial entry
through the first wait and separately for the press. Compiler settings,
kit inputs, files, screen dimensions and ten languages are matched. No
clock timings or compiler dispatch-count claim is made.

| Ordinary route | Removed strcmp/keypress | Removed strcat/keypress |
|---|---:|---:|
| Digit, long expression, fresh digit, fresh plus | 2 | 1 |
| Equals key | 1 | 0 |
| Delete key, full expression refusing another digit | 2 | 0 |
| Move, direct equals, direct delete, clear | 0 | 0 |

330 matched routes (three screen shapes, ten languages, eleven ordinary
cases), 128,832,000 exact post-press pixels. All measured first-picture
call counts identical; no increases in measured press calls. Existing
screen-size checks passed 180 native frames; redraw checks passed 150 native
routes; BB conformance passed ten ordinary UI cases. Optional QEMU dispatch
gate was not run (facility not selected); no previous budget modified.

Actual AArch64 GCC 14.2.0-19 `apps/calculator/build.sh` with rootless Debian
cross toolchain generated an executable of 68,200 bytes before and 68,192
bytes after; zero BSS change (1,390,056 bytes). Host and build evidence only,
not physical latency. Keep this reduction because it removes repeated
input scans without adding startup work or changing visible output.
