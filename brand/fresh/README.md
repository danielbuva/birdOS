# A fresh mascot for birdOS: a quail

A California quail, drawn from nothing to compare with Pip the wren in `brand/` and `brand/alt/`. dani likes
the quail, but found chick-like versions "too baby-y" and asked for "kind of like bt21 or hello kitty
characters cute" in other colors (2026-12-24): one bold shape, one even outline, flat color, tiny wide-set
eyes, the curl, and nobody else's character. Of five in `character.py` dani chose the fifth, whose
body sweeps up into its feather, in orange, with "slightly more life", and keeps every color.

`quail.py` is that character: poses as numbers, ten named color sets (persimmon is the main one), and a
feather that says what the bird feels. dani said the first drawing of it reminded them of Duolingo's owl, so it now looks to
one side: no face from the front with the beak over the mouth, no pair of paddle wings, no scaled belly, no half-closed lids. `python3 quail.py plum` writes every pose in one set.
`python3 animate.py OUT.mp4 [set]` films the moods as a loop. The wordmark, icons and banner in `build.py`
still show the first, teal quail; they are redrawn once dani has seen this one. Both
wrens stay until the final quail is settled. Nothing here is on the README, the release page, Discord or a
handheld.

- Why a quail: small, quick off the mark, runs with its family, and the curled feather is one odd
  feature that survives at 16 px. In a blind look at 12 silhouettes at 16 px it came first.
- The mark is not the "b" any more, so the name is spelled in full beside it. Tall stems end in a slant,
  the r carries the feather, and the dot of the i is the colour of the bill.
- Pieces: mark (colour and one colour), wordmark, app icon, small icons, one banner.

    python3 brand/fresh/build.py      # writes brand/fresh/svg; change the drawing there, not in the SVG
    node brand/shot.js brand/fresh/svg/*.svg   # PNGs beside them, needs Playwright; not committed

16 and 24 px are placed by hand in `build.py`; 32 and 48 use a rounder bird. Below 40 px the one colour
bird keeps only its eye.

Ratings: two new reviewers a round, the same written brief, told neither the author nor earlier marks:
6.5 6.5, 7 7, 7 7, 7 7.5, 7.5 7.5, 7 7.5, 7 7.5 of 10. After the last round the 16 px icon lost its cheek mark
and the shadow was tilted; that was not rated again. Side by side, two reviewers put it first (7.5 and 7.5,
the first wren 7 and 7, the flat wren 5.5 and 5.5). They kept asking for more character in the O and S,
better feet in the banner and a less stiff icon crop.

Owed before public use: a trademark and reverse-image search.
