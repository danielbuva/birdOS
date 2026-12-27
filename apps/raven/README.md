# Raven

A theme for the menu: a haunted house cut open like a doll's house. Home's nine roots are its rooms, three floors of
three, and the light is on in the chosen one. Inside a root the list lies on old paper in that root's room. Spooky,
not gory: no jump scares and no loud sounds.

State: in the source, **on no unit**, in no build. Host runs and the emulated handheld only: its test and the
[frontend check](../../docs/FRONTENDS.md#adding-one) passed on 2026-12-24 (the check with `-DRAVEN_REST_MS=1500U`, so
that it sees the house at rest within its quiet seconds). All code, art and sounds are our own, drawn and computed by
code.

## What it shows

* **Home:** nursery (Play), music room (Listen), library (Read), magic lantern (Watch), studio (Create), workshop
  (Tools), hall with the clock (Recent), study (Settings) and bedroom (Quit). A root that leads nowhere, or that this
  card has no room for, is under dust sheets and boards. The rooms follow the [Home tiles](../../docs/MENU.md): move a
  tile and its room moves with it. The portraits' eyes turn to the lit room.
* **A list:** 9 rows of 3x letters, a window, a candle and an ancestor whose eyes look down the list with you.
* **Games without a picture:** each game has its own ancestor, made from its name (eight kinds, one of them the family
  cat). A name the list cuts is finished on a brass plate under it. A game with a picture has it hung on the wall.
* **Someone at the window:** now and then, on coming into a room or after some presses, a pale figure stands in the
  window (the attic's on Home). It is gone by the next press.

| Buttons | |
| --- | --- |
| Home: Left, Right | Along a floor, round at the ends |
| Home: Up, Down | Between floors, round at the ends. A boarded room is passed over; with nothing straight above or below, the first room of that floor |
| Everything else | As in the plain menu |

## Moving and resting

A press is answered at once: the first frame already shows the lit room. The candle, the lit room's lamp, a bat, the
raven's blink, the portraits' blinks and the light leaving the last room move at about 9 frames a second for 20 seconds
after the last press. Then everything holds still and **nothing wakes**. A dimmed screen and the screensaver stop it
too.

| Build | The house moves |
| --- | --- |
| As built | Once the card is open |
| `-DLOOK_ANIMATE_AFTER_APPS` | Once applications are ready. Until then it looks for them ten times a second |
| `-DRAVEN_REST_MS=0U` | Never |

On a computer the difference between the first two is only that: between the card and applications, the first draws
about 9 small frames a second and the second draws none. Its cost on a handheld is not measured. Both are in the joint
start trial (`tools/look/trial.py`), for the owner to compare.

## Sounds

A floorboard for a move, a creaking door to open, a door shutting to go back, a music-box note for a setting and a
raven's croak for an error, all computed by [`tools/look/sounds.py`](../../tools/look/sounds.py) and heard only with
menu sounds on.

## Cost

Host measurements of 2026-12-24. **Nothing was timed on a handheld, and battery was not measured.**

| | |
| --- | --- |
| Early program, gzip -9 | 260 KB, no picture file. Ours is 217 KB and a 388 KB wallpaper, so about 14 ms sooner (**estimate**, 4.2 ms per 100 KB) |
| Memory | About 460 KB: three pictures of 240x160 (what holds still, the frame, the screen) |
| A whole new frame | About 2 to 2.5 million instructions (qemu, host), 2 ms or less on an A53 (**estimate**); only what changed is written to the screen |
| A frame of movement | About 0.3 million instructions, 9 times a second for 20 seconds |

## Files

| | |
| --- | --- |
| [`launcher/raven/`](../../launcher/raven) | `house.h` draws the rooms, portraits and what moves; `raven.h` the list and the buttons. Everything else is the launcher ([Adding a look](../../docs/FRONTENDS.md#adding-a-look)) |
| `tools/raven/` | The film's tour, made-up box art and the variant for the joint trial |
| `apps/raven/` | The package, and `look`, the colors of the in-game menu and our app screens |

```sh
python3 -B tools/look/demo.py raven /tmp/out        # film the real menu on a computer
sh apps/raven/build.sh FOLDER                       # then, where the keys are:
python3 tools/apps/app.py pack FOLDER APPS_KEY raven-1.birdapp BUILD_KEY
```

**Not there yet:** pictures in rows or behind, game clips, the clock. Words with accents use the menu's square letters,
and no other language has been looked at.
