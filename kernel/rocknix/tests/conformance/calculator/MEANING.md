# Calculator: ordinary public-button conformance (BB3)

The independent [Calculator contract](../../../../../apps/calculator/README.md)
says arrows select a key and A presses it; Y/START evaluates, X deletes, Select
clears, B leaves. Evaluate multiply/divide before add/subtract, including
brackets and implicit multiplication, and phone-style percent sums.
A following operator continues from the result; a number begins a new expression.
Nothing is saved.

Each test in `presses.json` is a literal press-by-press sequence from a new
Calculator screen. Each observation finishes with the selection returned to
the initial key using arrows (not a reset of the displayed calculation).
The additional `literal_reference_buttons` independently enter the expected
number in a second actual Calculator instance from an empty screen. The
expectations are ordinary arithmetic, not computed by the implementation under
test.

| Task | Expression / action | Visible result |
| --- | --- | --- |
| Precedence | 2 + 3 × 4, Y | 14 |
| Brackets | (2 + 3) × 4, Y | 20 |
| Implicit multiplication | 2(3 + 4), Y | 14 |
| Automatic close | (10 + 3, Y | 13 |
| Relative percent | 200 + 10%, Y | 220 |
| Percent alone | 250%, Y | 2.5 |
| Division | 7 / 2, Y | 3.5 |
| Continue result | 12 + 3, Y; × 4, Y | 15; 60 |
| Start new number | 99 after the preceding result | 99 |
| Delete then multiply | 123, X (delete), × 4, Y | 48 |
| Clear | Select; 3 × 7, Y | 21 |
| START also evaluates | 17 + 8, START | 25 |

The adapter compares the computed display with the independent
literal-entry display. It discovers the changed value scanlines from the
difference of the complete empty and literal-entry pictures; it compares
the entire affected rows in the calculation picture, with the same
selected key. This also notices additional characters on the value line.
The expression history is a separate display and is not required to match
the literal entry. No fixed crop, frozen font, inner drawing symbol,
pixel-coordinate expectation, image hash, or instruction count is used.
If a future UI changes its value presentation, only the current adapter
needs to know how to observe the visible value. Whole-screen OCR was tried,
but the small pixel font was not reliably recognized, so no OCR dependency
or transcription is accepted as a correctness result.

Run:

```sh
python3 -B kernel/rocknix/tests/test-conformance-calculator.py
```

The actual native Linux UI executable receives button events through the
existing external pad/framebuffer adapter. All image inputs are generated
by the app from these original numbers; each new home starts empty, and
the test verifies no persistent files and a clean reopening screen.
No timing, hardware, errors/faults, network, media or account behavior
is measured. The comparison is a visible-value equivalence check, not a
separate OCR proof of every glyph or expression-history label.
