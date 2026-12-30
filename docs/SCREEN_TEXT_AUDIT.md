# Native text layout audit

**Verified / host only.** `python3 kernel/rocknix/tests/test-screen-text-audit.py`
runs the real kit renderer in all ten languages, at 720x480 and 640x480.
It uses the ordinary generated language files, no device or saved settings.

For a new native fixture, compile the kit with `-DKIT_TEXT_AUDIT` and link
`kernel/rocknix/tests/screen-text-audit.c` (also include its header). Call
`screen_text_frame("page name")` before a complete picture. It starts a new
ink ownership map, with the whole display as the expected text box. For
a particular label or text group, set `screen_text_box(x,y,w,h)` to its
intended box; restore the whole display box afterward. Draw through the
app's own renderer. Read `screen_text_result()` at the end.

The observer distinguishes:

- ink outside the physical display, before the kit clips it;
- ink outside the caller's expected box;
- two independent text runs that actually write the same pixel;
- a missing glyph (the font's question-mark fallback), versus intentional
  single-cell transliteration/punctuation substitution;
- a shortened text call. For an intended scrolling/truncated game title,
  explicitly set `screen_text_allow_cut(true)` only for that call, then reset.

An ordinary non-text paint removes old ink ownership, so clearing a row
before redrawing is not an overlap. The audit does not yet observe direct
canvas writes, restored snapshots or images; use a new frame when testing
those. It does not declare a whole app audited because one screen passed.
The launcher and other standalone renderers need their own small adapters
to use this same observer; no alternative renderer is introduced.

The built-in positive fixture checks a normal page, then separate
controlled examples of each diagnostic, a cleared redraw, and an explicitly
allowed cut. All 20 normal frames and 140 diagnostic/control checks passed.
Without the opt-in compile flag the 720 and 640 kit objects were each
byte-identical before/after, using Clang 19.1.7. No runtime audit overhead
or settings changes are part of a normal build.
