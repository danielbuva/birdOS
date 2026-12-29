# birdOS brand: the quail

**Tangi** (say "tan-jee"; he), an orange quail whose whole body sweeps up into his curled feather. The owner named
him on 2026-12-25; the other colors get names later. The owner approved the character and
the set on 2026-12-24. In use: the banner on the project's README, the logo, icon and link preview of the
release page, and the start picture behind the menu (`firmware/assets/`, for the build after 20).

- **One bird, any angle.** It is not tied to one view: front, turned, side and behind share one outline, one
  curl, one face and one plain body color, and every mood exists in each. The turned view is the fixed one for
  the logo and icons.
- **The feather shows the mood**: springs up when excited, hangs when sleepy, lies flat when unimpressed, stands
  straight up when startled. The eyes are small plain dots; only when startled are they bigger, with a highlight.
- **Ten named color sets**, all official. Persimmon (orange) is the main one.
- **Not Duolingo's owl**: no mouth below the beak, no pair of paddle wings, no scaled belly, no half-closed
  lids, no face patch. From the front the beak is a plain oval that opens as an O.
- **In three dimensions** it stands only in the welcome of a new card: big blocks, large hard pixels, drawn live by
  [quail3d.h](../apps/welcome/quail3d.h) (the owner picked the blockiest of three, 2026-12-25).
- **As pixel art**, in whole scenes, it stands in the two [menu backgrounds](menu-backgrounds/README.md), in no build yet.
- The outline is even and dark. On dark grounds the quail gets a pale edge around it.

```sh
python3 quail.py                  # every mood from every side, and every color set
python3 quail.py plum             # every mood from every side in one set
python3 brand_set.py              # name logo, marks, icons, banners, start picture (needs fonttools and Inter)
python3 animate.py OUT.mp4 [set]  # the moods as a loop (needs ffmpeg and Playwright)
node shot.js svg/*.svg            # PNGs beside them, not committed
```

Change the drawing in the scripts, not in `svg/`. 16 px is placed by hand in `brand_set.py`; 24 to 48 px use a
heavier line and larger eyes. The start picture leaves the area of the menu free, see `themes/`.

`brand_set.py` also writes the release page's `site/logo.svg`, which follows a light or a dark page by itself, and
`site/icon.svg`. The page's tab icon is `site/favicon.png` (the cel-shaded Tangi, whole, 64 px), not `icon.svg`. Where the PNGs in use come from: `site/social.png` is `svg/social.svg`, `firmware/assets/bird-launcher-backdrop.png`
is a copy of [menu-backgrounds/the-huddle.png](menu-backgrounds/README.md). The picture before it, `svg/start-picture.svg`, is kept beside it. A new start picture needs its checksum in the files that
`git grep` finds for the old one.

Owed before the first release ([M18](../docs/ALPHA.md)): a look at the EU and WIPO trademark registers (the US one is done for birdOS), the name Tangi in all three registers and on the web, and a reverse-image search by eye (a text search found
no orange quail with a body that becomes its curl), and the start picture seen on a handheld.
