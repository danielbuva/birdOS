# Button layouts

Settings > Controls separates three choices.

- **Type:** normal, swap A/B, swap X/Y, or swap both. This is what the buttons do.
- **Style:** Nintendo, Xbox, PlayStation, Dreamcast, GameCube, Neo Geo, NES,
  Famicom or no letters. This is what the screen draws, not the input mapping.
- **Color:** plain, colored or purple. This does not move a button or change its mark.

NES and Famicom use four distinct letters for the handheld's four physical buttons,
with their own optional palettes. Their plain letters are the same as Nintendo's.
No letters uses four dots, with the selected place distinguished by color or size.
The marks are plain letters and shapes, with no company's logo.

## The files

Older cards keep their original files in `/storage/bird-data/Bird/state/`:

- `button-layout`: no file is Nintendo, or `xbox`, `playstation`, `dreamcast`,
  `gamecube`, `neogeo`.
- `button-style`: no file is `plain`, or `colour`, `purple`, `no-letters`. A
  style the controller doesn't come in counts as plain.

Reading an old card never changes either file. On an explicit new choice the
menu writes one complete versioned record, `button-controls`, such as
`1 swap-ab playstation colour` followed by a newline. The first word is the
record version; the next three are Type, Style and Color. The two legacy files
stay as they were. Existing configurator output still seeds the legacy choices when no independent
record exists. An older
firmware will read the unchanged legacy choices, not the new record.

The former GameCube input mapping is not two independent pair swaps. A card that
had it shows CUSTOM for Type, and style/color edits keep that exact map. Choosing
a new Type replaces it. CUSTOM cannot be chosen anew once changed.

## Who goes by them

[bird-layout.h](../launcher/bird-layout.h) has the table. A press is turned into
the job it has in the layout where it is read, so the code behind stays written
for one pad.

- The menu: presses, and the marks in the strip under the list.
- Wi-Fi, problem report, battery and collection screens: presses, and the marks
  on the Wi-Fi screen.
- Our own apps and the menu inside a game (the [app kit](../apps/kit/README.md)):
  presses and marks, read when the app opens.
- Other apps: SDL's mapping, set when the app starts (`bird-app-run.h`).

Games are not touched: they keep their console's positions. The button test
shows the buttons as they are.

## Themes

A theme that draws its own hints keeps its cap, its font and its placing, and
asks [bird-key.h](../launcher/bird-key.h) what goes in the cap: the letter, the
color, or a shape to draw with the theme's own rectangle. A theme that writes
in a grid of letters gets one character for each shape instead. The file's
comments have the few lines. With Nintendo and plain nothing changes.

The layout is read when the card is ready, after the first picture. A theme
that keeps its hints drawn must put `button_layout` into what tells it to draw
them again.

## Not done

- A press before the card is ready is read the Nintendo way.
- Binding any button to anything is not built.

## Cost

One small record is read when the card is ready; on legacy cards its absent
lookup is followed by the same two old files. Other SDL apps need only the old
layout file on fallback, since style did not change their input mapping.
The effective layout is decoded once and the cached identity stays within a byte.
No handheld measurements for the independent controls yet.
