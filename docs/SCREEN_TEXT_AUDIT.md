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


## E3: in-game menu, switcher, quick panel, performance display

**Verified / host only.** Three additional display checks run in the fit
gate. At each width and each of ten languages, the actual game-menu
fixture draws 54 frames (original rows, selected notes, full-width and
440px boxes, and six switcher states with original flat art). The quick
panel checks 200 selected states per width using fictional battery,
brightness, Wi-Fi status and track-name text in a disposable card root.
No actions, audio, actual game, real network, actual settings or display
device is involved. The performance panel draws technical English labels
from three original ordinary readings, at all three display levels, and
checks complete actual native glyph ink: 18 panels and 54 text lines
across the two widths. Reused the declaration-only DRM stand-in; the pure
raster program links no DRM library or service.

**Needs-owner-review.** Identical existing 720/640 findings: 12 selected
game-menu row states show cut labels; the three wide-glyph languages have
42 selected row states with 48 text runs outside the 36px row box (not off
the display). The 440px quick box has a title/battery overlap in 70
states (a long original track name). No switcher or performance-panel
findings in these fixtures. The regression checks permit fewer existing
findings, but reject new ones. A layout change common to both displays
requires review under the default-pixel restriction. No normal rendering
code changes here; no device measurements.


## E4: Files, Photos, Notes, Terminal

**Verified / host only.** Reused the existing native screen-size
fixtures with the text observer (including extra valid long labels).
Across ten locales at each width: 40 Files states / 700 text runs,
60 Photos states / 659 default or 666 narrow text runs, 30 Notes
states / 420 runs (including the full 480-character note), and 50 Terminal
help states / 410 runs (including the existing 2,000-line history limit).
The previous exact 720 golden frames still match. No file actions,
media decoding, shell, PTY, real storage or actual settings were used.

The audit exposed clipped bottom ink in Photos' single-line wide-glyph
viewer help on both displays. **Fixed for 640 only:** reserve 54px, not 50,
for the single-line footer; move the help baseline up four pixels.
The actual narrow button and glyph mask now equals a complete reference
drawn at an unclipped position (30 independent comparisons, including
the long name). Nine formerly physical-crossing narrow states (45 text
runs) now have none. The 720 pixels remain untouched.

**Existing findings / needs-owner-review.** The 720 Photos viewer retains
those nine states. Terminal's default 720 help has 22 known box-crossing
states, 13 of which also cross the display; the previously adapted 640
Terminal has zero. Long generated file and folder names have three
cuts in the Files long-name state, and long Photos album/file captions
have one cut each; these are intentionally shortened by their renderers,
not lost file content. No new findings or increases are accepted. Notes
had no findings in the tested ordinary states at either width.

## E5: Clock, Calendar, Calculator, Picture, Screen and Battery

**Verified / host only.** The same native observer now covers 1,740
ordinary generated display states over both widths and ten languages.
Per width: 330 Clock/Calendar states (all twelve months, both week starts,
fixed fictional date and existing clock/alarm/timer/watch pictures);
30 Calculator states (all keys and original expressions); 260 Picture
states (system lists, all/system choices, game list and per-game options,
including long names); 190 Screen choice states; and 60 Battery states
(synthetic readings/usage and long original game name). No alarms ring,
no games, real power controls, settings or device are used.

**Fixed for 640 only:** Picture's system and per-game option sheets now
reuse the existing compact stacked-value rows when translations do not fit
side by side. The audit previously found 26 extra cut runs (for example
the Spanish visual-effect label, its French counterpart, and long
inherited Portuguese/Russian values). All those runs now fit, while the
four deliberately shortened long game-name states per language remain.
All 260 normal 720 Picture frames are exact against the original renderer, including the expanded 23 states per language.

**Existing findings / needs-owner-review.** 720: one long-expression
Calculator state per language crosses the screen; the compound Picture
list still has one physical crossing and two shortened runs per state
(30 states). Previously adapted 640 Calculator and compound Picture list
have neither. Battery's long game name is intentionally shortened at
both widths. No findings in the tested Clock/Calendar and Screen states.
The calendar month heading composes month plus year before the kit
translation lookup; source language files have individual month keys
but not those combined dynamic strings. A common localized-heading
change needs review under the default-pixel restriction. No new or
increased findings accepted by the regression tests.
