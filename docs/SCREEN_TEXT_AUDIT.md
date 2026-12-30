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
The plain launcher uses the same observer with `-DBIRD_MENU_TEXT_AUDIT`
(also define `KIT_TEXT_AUDIT` for its declarations). Other standalone
renderers still need small adapters; no alternative renderer is introduced.

The built-in positive fixture checks a normal page, then separate
controlled examples of each diagnostic, a cleared redraw, and an explicitly
allowed cut. All 20 normal frames and 140 diagnostic/control checks passed.
Without the opt-in compile flag the 720 and 640 kit objects were each
byte-identical before/after, using Clang 19.1.7. No runtime audit overhead
or settings changes are part of a normal build.


## E2: plain menu and per-game choices

**Verified / host only.** `python3 kernel/rocknix/tests/test-default-menu-fit.py`
checks both screen contracts, ten languages and original generated card data.
At each width: 180 fixed pages visited, 440 ordinary rows, 1,120 choice rows,
1,200 notes, 170 sidebar/breadcrumb pairs, 1,560 selected-row help renderings;
7,483 text runs. The dynamic fixture renders 1,910 states (25,350 runs),
including system/game lists, Favorites, Recent, collections, Add to, media
category/entry lists, Search keys/results and the GBA per-game choice page.
It composes valid settings and choices in memory, never activates an action;
the generated card bytes remain unchanged. External served pages and
other standalone apps are separate E groups.

**Needs-owner-review.** The 720 and 640 findings are identical; neither
normal rendering is changed. 25 fixed setting states have 26 shortened
name/value runs (Background Play, Picture-in-Picture, Auto Shutdown,
Performance Mode); seven additional long values intentionally scroll.
In the GBA per-game choices, the combinations of emulator choice and the
optional start/small-player rows can overlap explanatory lines with the
Power heading: 544 ordinary selected states, 896 overlapping text runs per
width. In the three wide-glyph languages, 72 states also put one text run
outside the content rectangle (not outside the screen). The fixture
checks all four power values separately and rejects any new or increased
finding. These are existing layout findings, not crashes or device
measurements. A common layout change needs coordinated review because
the existing default 720 pixels must stay identical in this port work.
The normal ARM64 launcher objects at both widths were byte-identical
before/after the host observer was added.
