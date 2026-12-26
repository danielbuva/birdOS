# Button layouts

Settings > Hardware > Button layout has two settings. **Type** is the controller whose
layout the person knows. **Style** is how that controller's buttons are drawn.
A controller picked anew comes in its usual style.

| Type | Yes is | Back is | Styles | Usual |
| --- | --- | --- | --- | --- |
| Nintendo | right | bottom | plain, color, purple, no letters | plain |
| Xbox | bottom | right | plain, color | plain |
| PlayStation | bottom | right | plain, color | plain |
| Dreamcast | bottom | right | plain, color | color |
| GameCube | bottom | left | plain, color | color |
| Neo Geo | bottom | right | plain, color | color |

Purple is the two purples of the North American Super Nintendo. No letters is a
pad that tells its buttons apart by color alone, drawn as four dots with the
one meant in its color. The marks are plain letters and shapes, with no
company's logo.

## The files

Both are one word in `/storage/bird-data/Bird/state/`, so a configurator or an
installer can write them.

- `button-layout`: no file is Nintendo, or `xbox`, `playstation`, `dreamcast`,
  `gamecube`, `neogeo`.
- `button-style`: no file is `plain`, or `colour`, `purple`, `no-letters`. A
  style the controller doesn't come in counts as plain.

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

- Pipit's hints still say A and B in every layout.
- A press before the card is ready is read the Nintendo way.
- Binding any button to anything is not built.

## Cost

Two small files are read once when the card is ready, and a press costs one
table lookup. The menu program grows by about 2.3 KB (counted with clang 18).
No handheld has run it yet.
