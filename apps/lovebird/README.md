# Lovebird

A theme for the menu in two panels, for a handheld that folds. Above, what is chosen: its picture
large, its name and what it holds. Below, a tray of little doors, ten at a time. Between them a rail
with two hinges, where two lovebirds sit over the chosen door and hop along with it.

State: in the source, **on no unit**, in no build. Host runs and the emulated handheld
(`tools/frontend/check.py` with `araaa=10 draa=22 drarra=11`, Ubuntu 6.8 arm64 kernel: passes,
no wake-ups in the quiet seconds). Not meant for build 20.

The idea of the picture above and the tiles below comes from "DS Style" by Sophie, a 3DS home theme
on Theme Plaza. We took that arrangement only: the doors, the rail, the birds, the colours, the
sounds and the code are our own. No art, mark, shape or sound of theirs or Nintendo's is used.

## Buttons

| | |
| --- | --- |
| D-pad | Move among the doors. Left and right go on into the next tray, up and down change row |
| L1, R1 | A tray back or on |
| On a page with settings | The tray is a column of rows: Up and Down choose, Left and Right change |
| Everything else | As in our menu: A starts at once |

A game without a picture gets a cover in its own colours with two initials. A door shows as much of
a name as fits; the whole name is above.

## Movement

The birds hop and the chosen door comes out (150 ms). A new tray slides in and a new page's doors
rise (180 ms). The picture and words above change at once, with the press. At rest nothing wakes.

Built with `-DLOOK_ANIMATE_AFTER_APPS`, a press before applications are ready jumps straight to its
end. With no press both builds do the same work. Pressed in that time, the first draws about nine
frames and the second one.

## Cost

Measured on a computer (**not the handheld's processor**).

| | |
| --- | --- |
| A whole frame, x86 instructions under callgrind | 3.3 million. **Estimate:** 2 to 3 ms on the handheld |
| Early program, gzip -9 | 292 KB, no wallpaper. Ours is 577 KB with its wallpaper, so about 12 ms sooner (estimate, 4.2 ms per 100 KB) |
| Memory for its buffers | About 4 MB |
| Battery at rest | No timer |

**Owed on a handheld:** time to a usable menu and to ready games in both builds, frames per slide,
and the colours and small text on the real screen.

## Files

`launcher/lovebird/` is the [look](../../docs/FRONTENDS.md#adding-a-look). It uses fantail's
`draw.h` and, through it, [xmbird's](../xmbird/README.md) letters, icons and time zones.
`tools/lovebird/` has the film's buttons, made-up box art and the trial's variant.

```sh
sh tools/look/build.sh lovebird /tmp/out          # both programs
python3 -B tools/look/demo.py lovebird /tmp/out   # film the real menu, invented titles
sh apps/lovebird/build.sh FOLDER                  # then pack it, as for xmbird
```

"Lovebird" is a bird's name; nobody has searched it as a trademark.
