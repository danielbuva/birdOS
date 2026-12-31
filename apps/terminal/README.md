# Terminal

A command line that works with the buttons alone, under Tools.
State: the [app recipe](build.sh) builds Terminal from pinned libvterm and Spleen.
[Native display/layout tests](../../kernel/rocknix/tests/test-terminal-screen-size.py)
and [isolated ARM64 guest first-picture tests](../../kernel/rocknix/tests/test-terminal-first-picture-budgets.py)
cover 720 x 480, 640 x 480 and 720 x 720. These do not establish an installed
build or handheld result. Uses the [app kit](../kit/README.md).

## What was there

| | Good | Bad |
| --- | --- | --- |
| [VaixTerm](https://community.muos.dev/t/vaixterm-a-replacement-for-simple-terminal/572) (muOS, SDL2) | Many colors, themes, its own keyboard | People report button and display failures on some handhelds. The RG34XX-SP needed its size given by hand |
| [Rgterm](https://community.muos.dev/t/rgterm-terminal-emulator-for-muos/1468) (muOS) | Good button layout, scrolls back 500 lines | Asks the buttons 30 times a second. One person couldn't find `<` and `>` |
| [SimpleTerminal](https://www.github.com/haoict/SimpleTerminal), [minui-terminal-pak](https://github.com/josegonzalez/minui-terminal-pak) | Small, based on suckless st | A second old copy of terminal rules to keep up |

So the hard part, understanding what programs send, comes from [libvterm](https://github.com/neovim/libvterm), the library in Neovim (MIT).
Letters are [Spleen](https://github.com/fcambus/spleen) (BSD-2). The screen, the keyboard and the buttons are ours.
Both are [pinned](upstream.tsv) and unpatched.

## What a person gets

- **Little typing.** X lists the last commands and a few useful ones. A puts one on the line, START runs it. R1 completes a name.
- `/`, `-`, `.` and `|` are on the first page of the keyboard. Y brings capitals, then every other sign.
- SELECT hides the keyboard. The grid then depends on the screen: 19 lines of 60 big letters or
  28 of 90 small ones at 720 x 480; 17 of 53 or 26 of 80 at 640 x 480;
  27 of 60 or 41 of 90 at 720 x 720.
- L2 and R2 look back through 2000 lines. New output doesn't move what is being read.
- The left stick is always the arrow keys. L1 is CTRL for one key. Without the keyboard A is ENTER, B is ESC and Y is CTRL+C.
- A USB or Bluetooth keyboard works as it is.
- MENU leaves, and asks first when a program is still running. Leaving ends what was started.

It is Bash as root in `/storage`. A note says so once. The history is written after each command, in `/storage/.bash_history`.

## What it costs

Measured on an x86-64 computer, so direction only: 1.5 MB of its own memory, 1.8 MB after a million lines, and those took 1.7 s to
arrive with a picture at least every 12 ms. No process and no wakeup while nothing changes. The package is 75 KB.

`terminal.c` keeps the lines that scrolled away as cells, only as long as their text.
A blank line with the usual background needs no cells.
Before the shell sends its first text, the only terminal row to draw is the one with the cursor. If the shell
closes without sending anything, the app ends with the usual error screen.

## Cloud checks

The recipe-pinned libvterm and Spleen inputs have also been used to draw real terminal cells,
underlining and ordinary scrollback in memory. Both font sizes pass at 720×480, 640×480 and
720×720 with no shell or PTY. The initial embedded view has separate instruction, pixel and
ARM64 guest process-memory budgets at those sizes; these are not complete shell-start or handheld
measurements. See [native cells](../../kernel/rocknix/tests/test-terminal-native-ordinary.py) and
[first picture](../../kernel/rocknix/tests/test-terminal-first-picture-budgets.py).

## On a handheld

- **T1** Opens to a prompt: how long from A? Are both letter sizes readable?
- **T2** `ls -la`, `top`, `vi` if there, a long `dmesg`, then CTRL+C out of `yes`.
- **T3** A USB keyboard, plugged in while it is open.
- **T4** Which name `echo $TERM` shows, and whether `top` draws cleanly with it.
- **T5** Close the lid during `sleep 20; date`: it goes on after opening.
