# Jay

A theme for the menu as a newspaper. Home is the front page: each root is a story in its own column,
Play the lead, with its rows listed under the headline and a red pencil round the chosen one. A page
inside is an index of headlines beside the story of the chosen one, with a game's cover
printed under its headline. The jay is the bird that shouts the news through a wood.

It opens on your games: the front page prints each one's cover, the lead with its console, maker and year (Settings > Appearance > Home brings the nine stories back). Covers are read one at a time, when no button waits.

State: in the source, **on no unit**. It runs on a computer and in the emulated handheld. Not meant
for build 20.

## Moving

| | |
| --- | --- |
| On Home, the d-pad | To the story that way |
| Up, Down inside | From headline to headline |
| A | The next page unfolds down over this one |
| B | It folds up again |

Every other button does what it does in the plain menu.

## How a frame is drawn

A page is drawn once, out of sight. A frame of the fold copies whole lines of the old and the new
page and shades the flap between them. It takes 0.17 s, the first frame already shows the top of the
new page, and a press during it starts from the new page. Only screen lines that differ from the last
frame are written. At rest nothing wakes.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| Drawing the front page | 2.4 million |
| Drawing a page inside | 1.0 million |
| A frame of the fold | 1.9 million |

The AArch64 program does the same work with different instruction counts. None of this has been
timed on the handheld.

## The two ways to start

Built with `-DLOOK_ANIMATE_AFTER_APPS`, until applications are ready a press cuts straight to its
end. With no press both builds do the same work.

| Early program, gzip -9 (host) | |
| --- | --- |
| Either build | 363 KB, no wallpaper |

Against our menu's program and wallpaper (577 KB) that is about 214 KB less to load, so about 9 ms
sooner (estimate, 4.2 ms per 100 KB).

Checked 2026-12-24 on the emulated handheld: `tools/frontend/check.py ... adaaa=10 laa=22 laua=11`.

**Owed on a handheld:** time to a usable menu and to ready games in both builds, tearing during the fold, the small italic and the gray columns on the real screen, and the
sounds.

**Not there:** game clips and the in-game menu's colors (a `look` file).

## Files

| | |
| --- | --- |
| `launcher/jay/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Shared drawing is [`fantail/draw.h`](../../launcher/fantail/draw.h) |
| `tools/jay/` | The film's buttons, its made-up box art and the trial's variant, and the letters' generator |
| `kernel/rocknix/tests/test-jay.sh` | Both builds, the tour, and that writing only changed lines shows the same as writing all |

```sh
sh tools/look/build.sh jay /tmp/out            # add -DLOOK_ANIMATE_AFTER_APPS for the other variant
python3 -B tools/look/demo.py jay /tmp/out     # film the real menu, invented titles
sh apps/jay/build.sh FOLDER                    # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY jay-1.birdapp BUILD_KEY
```

The page, sounds (`tools/look/sounds.py`) and code are our own. The letters are Lora (SIL Open Font
License, `tools/jay/OFL-Lora.txt`), the icons xmbird's generated tables. No real newspaper is copied.
