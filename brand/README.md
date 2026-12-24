# birdOS brand

Pip, a wren, is the "b" of birdOS. [BRAND.md](BRAND.md) is the system: shapes, colours, type, poses,
where each piece goes. These are proposals: nothing here is on the release page, the README, Discord
or a handheld's start picture yet.

`svg/` holds the originals. They are drawn by `build.py`; change the drawing there, not in the SVG.

```sh
pip install fonttools brotli pillow
python3 build.py                 # writes svg/
node shot.js svg/*.svg           # PNGs beside them, needs Playwright; they are not committed
```

Letters are converted to outlines. Departure Mono is kept in `fonts/` with its licence
(SIL OFL 1.1). Inter (SIL OFL 1.1) is read from the system; set `BIRD_INTER` to `Inter-Medium.otf`
if it is somewhere else.

Owed before public use: a trademark and reverse-image search, and a look at the start picture and the
small screen text on a handheld.
