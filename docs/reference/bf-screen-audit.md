# BF3 external multilingual screen audit

**Host observation, not integrated/device conformance.** Current source-built
native standalone executables were operated only through their public
file-backed panel, gamepad buttons and ordinary fictional card files. The
locale packs came from the normal language generator. The three build
contracts are default 720×480, RG35XX SP 640×480 and RG CubeXX 720×720;
requested locales are en, de, es, fr, it, ja, ko, pt, ru, zh.

## Primary capture matrix

The replay command takes a new disposable output directory outside the
checkout. No screenshots are committed.

```sh
python3 -B kernel/rocknix/tests/test-conformance-screen-audit.py --output /tmp/bird-bf3-primary
```

One stable, nonempty complete XRGB panel of the requested dimensions is
captured at each named observation; a PNG and raw-frame SHA-256 are recorded
in `observations.json`. Each app exits by Back. No private renderer, source
line, fixed pixel layout, text instrumentation, binary layout or instruction
count is part of the conformance check. The capture count does **not**
prove that text fits. Contact sheets prioritized narrow panels and
text-heavy pages, then compared all three geometries at the confirmed
findings; suspect details were inspected at native size. This is bounded
manual review, not all-language OCR or proof that every captured glyph
is visible/correct. Dates on the Clock/Calendar are the ordinary UTC date
of replay rather than a forged clock.

| Family | Observed user-visible states | Screens per language/size | Whole panels |
|---|---|---:|---:|
| Calculator | Home, select numeric key, enter 4 | 3 | 90 |
| Clock | Time, hide controls, return; Calendar current and following month; Timer idle and minute draft; stopped Stopwatch; eight disabled alarms at first and last rows | 10 | 300 |
| Notes | List of two authored notes, select first, read it | 3 | 90 |
| Guide | Open original text, L1 size request, next page | 3 | 90 |
| Playtime | Games, detail, Systems, History, single day games/systems, Year | 7 | 210 |
| Battery | Now, last 24 hours, full charge per game | 3 | 90 |
| Shortcuts | List, next row, binding prompt, selected hold-fast-forward, same selection after 2.1 s, previous-slot row | 6 | 180 |
| Licenses | Two fictional notices, first notice, next page | 3 | 90 |
| **Primary** | **38 named observations × 10 locales × 3 geometry contracts** | **38** | **1,140** |

The initial 900-picture run was followed by a complete 300-picture Clock
extension and 180-picture Shortcuts extension; the table counts unique
route/language/geometry observations (replacing the earlier family
captures, not adding duplicates). The final ordinary binding prompt
waited for its displayed five-second timeout before Back; every fixture
shortcut file stayed byte-identical. The eight alarm entries were disabled
throughout; the fixture clock preferences stayed byte-identical and no
waiting file was created. No timer or alarm started. Battery has a
fictional gauge and journals. Guide uses an empty address placeholder
(not a ROM launch), and neither Playtime export nor Notes edit was invoked.

## Confirmed visible fit/redraw findings

Paths below are relative to the generated output folder, not source paths.
All are ordinary external observations; no source changes are proposed here.

| Family / state | Language and geometry | Observed appearance and replay |
|---|---|---|
| Shortcuts, Hold to fast forward | de, fr, ru; 720×480 and 720×720 | The fixed label is visibly ellipsized: `SCHNELL, SOLANGE G...`, `ACCÉLÉRÉ TANT QUE ...`, `УСКОРЕНИЕ, ПОКА ДЕ...`. Select that row with six Down presses; it remains shortened after 2.1 seconds (pixel-identical to before the wait). All three 640×480 labels render in full at smaller size. `{720x480,720x720}/{de,fr,ru}/shortcuts-browse--hold-after-wait.png`. |
| Shortcuts, Previous save slot | fr; 720×480 and 720×720 | The selected fixed label reads `EMPLACEMENT PRÉC...` rather than `EMPLACEMENT PRÉCÉDENT`. At 640×480 the whole label fits. `{720x480,720x720}/fr/shortcuts-browse--previous-slot.png`. |
| Battery, Now estimate disclaimer | ja at 640×480; ko at all three sizes | The wrapped disclaimer's adjacent glyph lines visibly touch, with no blank scanline between; this is not confirmed off-panel clipping or an overwritten glyph. In the sampled full-size pictures, left-side non-background rows are contiguous at y354–397 (both narrow Japanese/Korean), Korean y364–407 at 720×480 and y484–527 at 720×720. English line breaks in the same area leave visible gutters. Compare `640x480/ja/battery--now.png`, `{640x480,720x480,720x720}/ko/battery--now.png`. |
| Clock, Alarm, eighth disabled row | ja, ko, zh; all three sizes | After seven Down presses, thin extra light strokes appear immediately below some CJK recurrence labels and below the Latin abbreviation `SU`. In 720×480 Japanese, the stray marks below `SU` appear around x242–307, y262; the initial list lacks those marks. This is a visible redraw/legibility discrepancy, not a claimed internal cause. Compare `{640x480,720x480,720x720}/{ja,ko,zh}/alarm--disabled-{first,last}.png`. |

The Shortcuts observations are fixed action labels, not long game titles
whose scrolling/shortening the order explicitly permits. French Calendar
footer wraps onto two visible lines at 640×480; it is not a cut-off line.
Playtime detail's longer last-30-days labels shift the value to their right
without confirmed overlap in the examined pictures. The long Year summary
lines fit in the narrow sample. No further confirmed clipping/overlap is
claimed for the primary reviewed subset.

## Other observed localization/route differences (not fit findings)

Guide's three observed states are byte-identical in all ten locale choices
for each geometry. Authored content and filename are intentionally English,
but the displayed UI footer commands CONTENTS / SEARCH are also English.
At 640×480, L1's alternate-size request produces the same picture as the
initial view in every locale; on the two 720-wide contracts it changes the
picture. Whether that is the intended minimum text size is not established.
Calendar month title and the Clock's date line are English in all locale
choices during the UTC replay, while surrounding interface labels vary.
These are observations, not translation or functional fixes.

## Separate family runners

Additional actual standalone families have independent commands and
findings; run each into its own new disposable directory. Do not add
captured PNGs to Git.

- [Files and Picture](../../kernel/rocknix/tests/conformance/screen-audit/files-picture-findings.md):
  `python3 -B kernel/rocknix/tests/conformance/screen-audit/root-files-picture.py --out /tmp/bird-files-picture-audit`.
- [Free Games and Moonlight](../../kernel/rocknix/tests/conformance/screen-audit/extra-games-moonlight-findings.md):
  `python3 -B kernel/rocknix/tests/conformance/screen-audit/extra-games-moonlight.py --repo . --output /tmp/bird-games-moonlight-audit`.
- [Screen Colors and Photos](../../kernel/rocknix/tests/conformance/screen-audit/extra-photos-screen.md):
  `python3 -B kernel/rocknix/tests/conformance/screen-audit/extra-photos-screen.py --out /tmp/bird-colors-audit --family screen`.
  Photos requires the already-reviewed pinned decoder build facilities as
  described there.
- [Detached in-game menu](../../kernel/rocknix/tests/conformance/screen-audit/ingame-findings.md):
  `python3 -B kernel/rocknix/tests/conformance/screen-audit/extra-ingame.py --out /tmp/bird-ingame-audit`.

- [Radio and TV](../../kernel/rocknix/tests/conformance/screen-audit/extra-radio-tv-findings.md):
  `python3 -B kernel/rocknix/tests/conformance/screen-audit/extra-radio-tv.py --repo . --output /tmp/bird-radio-tv-audit`.

## Combined independent coverage and additional observations

| Family set | Whole-panel captures |
| --- | ---: |
| Primary eight families | 1,140 |
| Files and Game Picture | 450 |
| Free Games and offline Moonlight | 690 |
| Detached in-game menu and switcher | 150 |
| Photos and Screen Colors | 480 |
| Offline Radio and TV | 420 |
| **Total 17 app/menu families (bounded routes)** | **3,330** |

Each row covers all ten requested locales and three geometries. Counts
exclude verification reruns, but include named return captures made as part of
the route. Additional confirmed fit/redraw findings: Free Games' narrow
Spanish and Portuguese explanatory footer is ellipsized (six selected-system
states); detached in-game menu's Japanese, Korean and Chinese All Settings
glyphs leave changed/residual strokes after Down/Up (nine locale/size pairs,
150 panel hashes matched on an independent repeat). Partially visible
adjacent switcher preview titles are a separate carousel behavior with
design intent unconfirmed.

Separate localization/glyph observations: Files has four English action labels,
free-space text and month abbreviation; Picture's All Systems heading stays
English; Moonlight Help contains an English paragraph; TV instructions stay
English; Radio and TV show the authored UTF-8 name `Café 鳥` as `Café ??`
despite preserving the original source bytes. Photos and Screen Colors had no
definite fit issue in the reviewed subset; the Italian narrow Photos footer
wraps without lost hints. See each family report for exact routes, limits and
reproduction.

The public menu guest (including themes and all settings pages), actual
games/presentation, running game-switch lifecycle, input on a physical
panel, network/account/service-backed screens, install/update/destructive
dialogs, optional creator/SDK apps and other unexercised application
states remain outside this primary matrix. Existing per-app tests may
exercise different states, but are not a substitute for this external
language audit. No "every screen" pass is claimed. All app data is fictional,
and no production source, prior test, translation or screen was edited.
