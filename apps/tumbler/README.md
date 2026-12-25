# Tumbler

A theme for the menu as a Ferris wheel at dusk. On Home the nine roots are its cabins: the wheel
turns until the one you want is at the bottom, and a lit sign says what it holds. Inside a root the
wheel moves to the side and the rows ride its rim, so a list is a curve. A game's picture hangs on a
board at the hub. The tumbler is a pigeon that turns somersaults in the air.

State: in the source, **on no unit**. It runs on a computer and in the emulated handheld. Not meant
for build 20.

## Moving

| | |
| --- | --- |
| On Home, Left, Right, Up, Down | The wheel brings the next or the last cabin down |
| Up, Down inside | The wheel turns one row |
| A | The wheel spins on to the next level |
| B | It spins back |

Every other button does what it does in the plain menu.

## How a frame is drawn

The sky and the town are drawn once. A frame of a turn copies them and draws the wheel, its cabins
and the words. A turn takes 0.16 s, the first frame already shows the press, and a press during it
starts from where that press leads. Only screen lines that differ from the last frame are written. At
rest nothing wakes.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| Drawing Home, and a frame of a turn there | 2.2 million |
| Drawing a list | 1.3 million |
| A frame of a turn in a list | 1.2 million |

The AArch64 program does the same work with different instruction counts. None of this has been
timed on the handheld.

## The two ways to start

Built with `-DLOOK_ANIMATE_AFTER_APPS`, until applications are ready a press cuts straight to its
end. With no press both builds do the same work.

| Early program, gzip -9 (host) | |
| --- | --- |
| Either build | 292 KB, no wallpaper |

Against our menu's program and wallpaper (577 KB) that is about 285 KB less to load, so about 12 ms
sooner (estimate, 4.2 ms per 100 KB).

Checked 2026-12-24 on the emulated handheld: `tools/frontend/check.py ... adaaa=10 laa=22 laua=11`.

**Owed on a handheld:** time to a usable menu and to ready games in both builds, the frame time of a turn and any tearing, the thin spokes and small letters on the real screen, and the
sounds.

**Not there:** game clips and the in-game menu's colours (a `look` file).

## Files

| | |
| --- | --- |
| `launcher/tumbler/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Shared drawing is [`fantail/draw.h`](../../launcher/fantail/draw.h) |
| `tools/tumbler/` | The film's buttons, its made-up box art and the trial's variant |
| `kernel/rocknix/tests/test-tumbler.sh` | Both builds, the tour, and that writing only changed lines shows the same as writing all |

```sh
sh tools/look/build.sh tumbler /tmp/out            # add -DLOOK_ANIMATE_AFTER_APPS for the other variant
python3 -B tools/look/demo.py tumbler /tmp/out     # film the real menu, invented titles
sh apps/tumbler/build.sh FOLDER                    # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY tumbler-1.birdapp BUILD_KEY
```

The wheel, the town, sounds (`tools/look/sounds.py`) and code are our own. The letters and icons are
xmbird's generated tables.
