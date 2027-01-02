# BF3: detached in-game menu and switcher text fit

**Host only, 2027-01-02.** Ran the actual standalone in-game menu executable
with the existing external BA/BB synthetic panel, host-handshake and button
adapter. Each of ten languages (en/de/es/fr/it/ja/ko/pt/ru/zh) ran on each of
three device contracts (720×480, 640×480, 720×720). Captured 150 whole
panels: five per locale/size. A second complete run reproduced all
150 XRGB hashes exactly. Menus close through ordinary B, with no
outward action, switch request or device-directed keys. Fictional names
only; no game, save, provider, real card, or live service.

Reproduce from the repository root, choosing a new disposable output folder:

```sh
python3 -B kernel/rocknix/tests/conformance/screen-audit/extra-ingame.py --out /tmp/bird-ingame-review
```

This creates the screenshots and `ingame.json` outside Git. The script
reports actual XRGB hashes and a whole-visible-RGB pixel count for the
fresh-menu vs returned-menu comparison. No golden pixels, internal
renderer or source-code geometry assertion. The visual observations
below are not an automated clipping gate.

## Observed findings

**Residual/changed strokes in ja, ko and zh after Down then Up, all three
geometries.** A fresh Resume-highlighted screen and the screen after
visibly selecting All Settings and returning to Resume are not quite the
same: dark strokes appear immediately beneath the yellow highlight and
the last two visible raster rows of the settings text differ. These
pixels are visible around the localized All Settings label:
`すべての設定`, `모든 설정`, `全部设置`. Compare
`00-menu-resume.png` and `02-menu-return-highlight.png` in a matching
locale/shape folder.

| Locale | Changed visible RGB pixels, 720×480 | 640×480 | 720×720 |
| --- | ---: | ---: | ---: |
| ja | 252 | 252 | 252 |
| ko | 234 | 234 | 234 |
| zh | 324 | 324 | 324 |

At 480-pixel height the changed pixels occupy scanlines 173, 174, 209
and 210 (0-based), and at square 720-height these are y=293,294,329,330.
The two upper scanlines change from background to dark text-colored
pixels, the two lower from background to white text-colored pixels.
The dark traces are clearer with nearest-neighbor zoom. The seven
other languages returned to an exactly identical picture at all
three geometries (21 comparisons). This is a reproducible visible
difference, not a claim about the private implementation or whether any
particular glyph is complete at one state.

**Switcher side previews:** both adjacent cards are only partially on
screen, so their title text is cut by the physical frame edge in all
tested geometries and languages. Example at opening, the center card
`Cloud Island` is completely readable, while the left preview
`Current Garden` and right preview `Paper Meadow` are cut at the
outer edges. Moving right makes `Paper Meadow` completely readable
as the focused title, whereas `Cloud Island` and `Moon Garden` are
partially visible side titles. At 720-width the rightmost glyph of `Moon Garden` reaches the panel
edge; at 640px several characters are outside the frame. The previews' cards themselves extend offscreen; this may
be deliberate carousel design, not a confirmed label-fit violation.
No focused game title or footer hint was found clipped in these
captures. These ordinary short game titles are authored fixture data,
not translated labels.

No other focused menu rows, selected-row note, battery/time labels
or translated footer overlap/offscreen issue observed in the reviewed
panels. The English `EVERYTHING ELSE` note is supplied literally by the
synthetic BA host; it is not evidence of the real host's localization
behavior. The menu's own labels and hints visibly change with locale.
The reviewed routes are limited to view/navigation/cancel; notes,
guide fetch, settings activation, write/save actions and actual game
switching were not entered. This is not an exhaustive game-menu,
standalone app or real-handheld fit audit.
