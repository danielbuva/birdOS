# restyle: a trial, in no build

Layout and theme chosen apart: two layouts (`-DRS_LAYOUT=1|2`) in three themes (`-DRS_THEME=1|2|3`), with a grid and a
list view on Select. To film one: `BIRD_LOOK_FLAGS="-DRS_LAYOUT=1 -DRS_THEME=2" python3 -B tools/look/demo.py restyle OUT`.
Not for merging: it has no package or test, redraws the whole screen on each press and doesn't keep the chosen view.
