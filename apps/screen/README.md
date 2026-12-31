# Screen colors

Night light, color styles and a screen darker than the lowest brightness step.
**Settings > Screen & sound > Screen colors** once the app is added.

State: the [app recipe](build.sh) builds the screen UI and its apply helper.
[Native layout tests](../../kernel/rocknix/tests/test-screen-size.py) and
[isolated ARM64 guest first-picture tests](../../kernel/rocknix/tests/test-screen-first-picture-budgets.py)
cover 720 x 480, 640 x 480 and 720 x 720. These tests do not read or write
panel registers or establish an installed-image result. The panel's color unit
still needs a separate physical check (S1).

| Row | Choices |
| --- | --- |
| NIGHT LIGHT | OFF, LOW, MEDIUM, HIGH: less blue and a little less green |
| NIGHT HOURS | ALWAYS, or 21 TO 7 only |
| COLORS | NORMAL, VIVID, SOFT, GRAY, AMBER, GREEN (the look of the first Game Boy) |
| COLOR BLIND | OFF, RED WEAK, GREEN WEAK, BLUE WEAK: colors that look alike are moved apart |
| EXTRA DIM | OFF, DIM, DIMMEST: below the lowest backlight step |

A or right goes forward, left goes back, Y brings the usual screen back. A change shows at once.

## How it works

The LCD timing controller, the last stage before the panel, has a color unit: a 3 by 3 matrix applied to each pixel
in hardware. The app writes it through `/dev/mem` (`colour.h`), as Allwinner's own driver for this chip does
(`tcon_ceu`; layout checked in the H616 vendor kernel, orangepi-xunlong/linux-orangepi, branch orange-pi-4.9-sun50iw9).
Linux 7.0.11 never writes these registers, so nothing undoes it: games, the menu and video all go through it. It costs no
frame time, no memory traffic and no kernel change.

After a start, `screen-apply` sets the colors behind the menu (`on waiting`, only while a setting differs from usual).
With night hours it stays and sleeps on one kernel timer. Nothing is on the start path: the first picture of a start
has the usual colors for a moment.

Extra dim scales the picture, not the backlight, so it saves no power and blacks stay as they are. HDMI output has its own
timing controller and is not changed.

## On a handheld

- **S1** Each NIGHT LIGHT step on the menu: white turns warm, and nothing else moves. If the app says the screen does not
  take color settings, stop here.
- **S2** Each COLORS choice on a color chart or a bright game. Red stays red in VIVID (channel order), GRAY has no tint.
- **S8** Night hours: the timer fires while the screen is off, then wake. The colors are right, at the latest five
  minutes later, and `screen-apply` is still running. No register write on a unit until its owner gives a slot.
- **S7** Each COLOR BLIND choice on a color chart and in a game. Gray has no tint. Someone who is color blind says
  whether it helps: the factors are textbook ones and have not been judged by eye.
- **S3** DIMMEST with brightness at minimum: still readable. Full white with every setting back at usual matches a unit
  without the app.
- **S4** A game in RetroArch and one port: the colors hold, the frame counter is as before.
- **S5** Power button sleep and wake, lid, and a restart: the colors are there again.
- **S6** Night hours with the clock set to 20:59 while the app is closed: warm one minute later.
