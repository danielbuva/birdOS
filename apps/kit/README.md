# App kit

The screen, the buttons and the finished pieces of a small birdOS app. Lists, a keyboard
for the pad, questions, progress, a QR code, text that grows.

It is C source that an app compiles in: `bird-kit.c` and `qrcodegen.c`. There is no library
to install, no version to match and no dependency between packages. An app for the kit
opens the panel directly, like the menu and the Wi-Fi screen do, so there is no
compositor to start.

[Measuring an app](../../tools/apps/timing/README.md) covers the first picture, the first button that works and the return to the menu.

```c
#include "bird-kit.h"

if (!kit_open(0)) return 1;
kit_page("MY APP");
kit_list_draw(&list);
kit_help("A OPEN   B BACK");
for (;;) {
    struct kit_event e = kit_wait_press(-1);
    if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B)) break;
    if (kit_list_event(&list, e)) continue;
    ...
}
kit_close();
```

[bird-kit.h](bird-kit.h) explains every call and [demo.c](demo.c) uses each once.

## What to know

- **One wait.** Draw, then call `kit_wait`. It shows what changed and sleeps. No frame loop.
- **A row of plain background costs no canvas of its own.** The kit keeps one such row and
  copies it to the panel wherever needed. For drawing a few lines yourself, use
  `kit_rows(y, height)`, then `kit_changed`. If you supply every pixel in those rows, use
  `kit_replace_rows(y, height)` to skip copying their old background. Fill every column
  before calling `kit_changed` or showing the picture. Asking for `kit_canvas()` makes the whole
  picture available as before, including through later clears. Nothing reads the panel.
- **Your own sockets and files** go to `kit_watch`. They are served inside every wait, also while
  a question or the keyboard is open. `kit_post()` in there ends the current wait.
- **Standby costs nothing.** A time limit stops counting down while the screen is off.
- **The panel dims after a minute without a press**, like the menu and with the menu's own switch
  (Settings > Screen & sound). Any button lights it and does its job. A QR code gets five minutes.
  Call `kit_light()` when something happens that should be seen: an alarm, the next picture of a show.
  An app that asks nothing gets this for free. Not inside a window of its own (below).
- **`KIT_QUIT`** means the handheld wants the app gone, or the person pressed Select + Start, which leaves every app from any screen.
  Save and leave. A finished screen answers it
  with "no" and the next wait says it again. An app that uses the two buttons itself calls `kit_keep_pair()` once; `kit_left_by_pair()` says which of the two it was.
- **A page of the menu instead of a screen:** `kit_open_page(NAME)` in place of `kit_open` writes lists, questions and progress as rows of
  the menu ([how](../../docs/MENU.md#pages-with-a-program-behind-them)). Built with `-DKIT_PAGE`; Profiles and Multiplayer use it.
- Names are UTF-8. Letters the menu's font lacks show without their accent, or as `?`.
- Volume, brightness, the power button and the lid are not the app's. They work as always.
- **Colors are not constants.** Standalone apps share one neutral palette; the separate in-game menu can request the [frontend's own look](../../docs/GAME_MENU.md#a-frontends-own-look) with `KIT_THEMED`. Draw with `KIT_BACK` and the other kit colors, not with numbers.
- **Hints show round buttons.** `kit_help`, or `kit_hint` anywhere else, draws a button's name at the front of each part on a button. The drawing is [`bird-hint.h`](../../launcher/bird-hint.h), which the Wi-Fi and Bluetooth screens share.
- **B goes back, A does it, START finishes.** Help lines are in capitals: `A OPEN   B BACK`.

## Build

```sh
aarch64-birdos-linux-gnu-gcc -mcpu=cortex-a53 -Os -std=gnu11 -s -I../kit \
    -o my-app my-app.c ../kit/bird-kit.c ../kit/qrcodegen.c
```

`bird-kit.c` takes its letters from `launcher/bird-label.h` in this repository.

## The Menu button

`KIT_MENU` is told as pressed and released together, when Menu is let go after a tap. A hold of more than half a second,
or Menu with another button or a volume key, is not told. `kit_held(KIT_MENU)` works while it is down, for chords.

## Inside a program that has its own window

A program with its own window calls `kit_open_inside(wait, data)` for a blank canvas.
If the first screen has a title, `kit_open_inside_page(wait, data, title)` opens that page
in one pass. Use `kit_page(title)` for later pages.
The kit opens neither the panel nor the buttons. At each wait your function reads
`kit_damage()`, puts the changed picture on your layer, runs your own loop and returns
a button as a `kit_event` (`kit_button_of()` translates). Lists, questions and the keyboard
all work that way.

To copy pixels to a window, read `kit_read_row(y)`. It gives you one row of `KIT_W` pixels
in 0xRRGGBB without alpha, valid until the next drawing call. Plain rows share one line
of background. If you need to keep a writable pointer, `kit_canvas()` expands all
`KIT_W` × `KIT_H` pixels and keeps them current across a clear.

## Try it on a computer

[try_app.py](try_app.py) runs an app with a file as its panel, presses buttons and takes pictures:

```sh
gcc -std=gnu11 -o demo demo.c bird-kit.c qrcodegen.c
./try_app.py ./demo down down a shot:keyboard.png
```

`App` in the same file does this from a Python test.

## From a script

`bird-ask` shows the same screens for Python, shell or Go. Put it in your own package. It reads one
screen a line, fields between tabs, and writes one answer a line. It holds the panel until
its input closes.

| Line in | Answer |
| --- | --- |
| `list TITLE HELP SELECTED` then `LABEL VALUE` for each row | `row N`, `x N`, `y N` or `back` |
| `choose TITLE ITEM ITEM ...` a box over the current screen | `row N` or `back` |
| `confirm TITLE TEXT YES NO` | `yes` or `no` |
| `message TITLE TEXT` | `ok` |
| `ask TITLE HINT TEXT` and `secret` as a fifth word | `text TEXT` or `back` |
| `progress TITLE TEXT DONE ALL [HINT]` | none, or `back` at once when B is pressed. HINT replaces "B STOP"; empty shows nothing |
| `qr TITLE LINK CODE TEXT` | none, or `back` |

Rows count from 0. A new line replaces a list, a progress bar or a QR code. A question, a box and
the keyboard are answered first. A line it doesn't know gets `error`.

For a shell script, one screen as arguments: `name=$(bird-ask ask RENAME "" "$old")`. Status 0 is an
answer, 1 is back.

## On a handheld

- **X and Y.** The launcher and films take BTN_WEST as the printed X. The input tester and the Bluetooth page take
  BTN_NORTH. The kit follows the launcher, whose Favorites button was accepted on a unit. Press both in `demo`: the wrong side changes.
- Every page of `demo` on the panel: letters, colors, no torn or left-over pieces. Time from a press to the changed row.
- Typing a 16-letter word, and a USB keyboard. Close the lid on a running progress bar: no work until it opens.

## Who else draws

The Wi-Fi screen, the input tester and Bluetooth have their own older copies of these pieces. They are in
the build and stay as they are until this kit has been on a handheld. Then they move over.

## Credit

`qrcodegen.c` and `.h` are Project Nayuki's QR Code generator, MIT, unchanged from
[9a217d4](https://github.com/nayuki/QR-Code-generator/tree/9a217d443937f60cc56c1458c39a211d7f2d3af5/c).
The letters are birdOS's own. Everything else is GPL-2.0-or-later.
