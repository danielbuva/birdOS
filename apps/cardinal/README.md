# Cardinal

A theme for the menu as big cards standing one behind the other. The chosen card is in front; the
names of the next four stand above and behind it. A red cardinal sits on the front card and hops
when it changes.

State: in the source, **on no unit**, in no build. Host runs and the emulated handheld
(`tools/frontend/check.py` with `adaaa=10 uaa=22 uaua=11`, Ubuntu 6.8 arm64 kernel: passes,
no wake-ups in the quiet seconds). Not meant for build 20.

The idea of walking through cards in depth comes from the
NPE theme by riquenunes for Pegasus, itself after
a late Xbox 360 dashboard. We took the idea of depth only: the layout, the floor, the colors, the
bird, the sounds and the code are our own, and nothing of theirs or Microsoft's is copied. It differs
from [bladebird](../bladebird/README.md), whose blades are flat and sweep sideways.

## Buttons and movement

Every button does what it does in the plain menu, so finding a game takes the same presses.

| | |
| --- | --- |
| Down | The front card flies past you and the next one comes forward (140 ms) |
| Up | It comes back |
| A | A new set of cards arrives from far off (180 ms) |
| B | The set before comes back past you |
| Select | The names down the left with the chosen card beside them, and back; kept after a game and a restart |

From the last card Down goes on to the first. A jump of more than eight cuts.

## What a card shows

The band has the name, and on a setting its value. A page shows its first five rows. A list shows
how many it holds. A game shows its box picture; without one it gets a cover made from its name:
a color, slanted feathers and two initials.

## Cost

Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**).

| | |
| --- | --- |
| A frame at rest | 16 million |
| A moving frame | 22 million |

**Estimate, never measured:** some 10 to 16 ms a frame on the handheld. This is near the screen's
16.7 ms, so a handheld has to show that the flight is smooth. It is one of the heavier looks
(fantail: 6 to 9 million).

| Early program, gzip -9 (host) | 288 KB, no wallpaper. Ours is 577 KB with its wallpaper, so about 12 ms sooner (estimate, 4.2 ms per 100 KB) |
| --- | --- |
| Memory for its buffers | About 7 MB |
| Battery at rest | No timer |

Built with `-DLOOK_ANIMATE_AFTER_APPS`, a press before applications are ready cuts straight to its
end. With no press both builds do the same work. Pressed in that time, the first draws about nine
frames and the second one.

**Owed on a handheld:** time to a usable menu and to ready games in both builds, frames per flight,
and the colors and small text on the real screen.

## Files

`launcher/cardinal/` is the [look](../../docs/FRONTENDS.md#adding-a-look). It uses fantail's
`draw.h` and, through it, [xmbird's](../xmbird/README.md) letters, icons and time zones.
`tools/cardinal/` has the film's buttons, made-up box art and the trial's variant.

```sh
sh tools/look/build.sh cardinal /tmp/out          # both programs
python3 -B tools/look/demo.py cardinal /tmp/out   # film the real menu, invented titles
sh apps/cardinal/build.sh FOLDER                  # then pack it, as for xmbird
```

"Cardinal" is a bird's name; nobody has searched it as a trademark.
