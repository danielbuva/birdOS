# A look, playable in a web page

**State: used by the [release page](../../configurator/README.md#the-page-step-by-step).** Every look it offers runs there.
The real menu program with a look in it, compiled to WebAssembly. Nothing is redrawn or imitated: it is `launcher/bird-launcher.c` with the demo card of
[`tools/look/demo.py`](../look/demo.py): games, music, books and films. The page's own menu lists the same card. Names are real
and are text only; the games are free and homebrew ones, and no cover, logo or photo of anyone's is in it.

```sh
python3 -B tools/look-web/build.py OUT weaver     # OUT/weaver.wasm; without names every look the site offers
node tools/look-web/compare.mjs OUT weaver        # each frame of the look's tour against the native program
```

```js
import { load } from "./look.mjs";                // served beside the .wasm files
const menu = await load("weaver", canvas, { onopen: ({ name }) => {} });
menu.button("right", true); menu.button("right", false);   // a b x y l1 r1 l2 r2 select start menu up down left right
menu.pause(true); menu.pause(false);              // while nobody can see it
menu.destroy();
```

| File | What |
| --- | --- |
| `build.py` | Copies the sources, changes the copy, compiles it, and puts the card's files into the same `.wasm` |
| `shim.c` | The kernel calls the menu makes: screen, pad, clock, mapped files |
| `look.mjs` | The files, the timer and the canvas. The menu runs only when a button or its own timer is due, and not in a hidden tab |
| `compare.mjs` | The check. It skips the first frame, which the native film takes in the middle of the start |

**What the copy changes** (the sources and the handheld's programs stay as they are):

* `long` becomes `long long`: it has 32 bits in wasm32, and the launcher needs 64.
* The one wait in `application()` returns to the page and the next call goes on from there (`LOOP` in `build.py`).
  If that loop changes, the build stops and says so.
* The compiled list of games is replaced by the demo card's.

**Not there:** menu sounds, Wi-Fi, apps and games. Opening one calls `onopen`, and the menu comes back after 0.7 s with its
place kept. Favorites and settings last until `destroy()`.

**Published with their licenses:** the files hold GPL code, fonts and, for some looks, other people's art. `OUT/licenses/LOOK/`
has what the look's package carries. `site/publish.py` puts it online and the page links it and the source of the deployed commit
("About this look"). A look marked `off` in the catalog is built only when named, and never published, because its art isn't.

**In CI** `pages.yml` builds them with Ubuntu 24.04's clang 18. A look that doesn't build stops the page from going up.

The games' pictures and details are not in each look: `covers.bin` holds the sample library's
([library.tsv](../look/library.tsv)) once, and `look.mjs` lays it over a look's card. Building it
fetches the covers from the libretro-thumbnails project; they are never committed.
