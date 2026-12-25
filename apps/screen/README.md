# Screen colours

Night light, colour styles and a screen darker than the lowest brightness step.
**Manage > Hardware > Display > Screen colours** once the app is added.

State: tested on a computer. In no build, on no unit. **No handheld register has been read yet**, so whether the
panel's colour unit answers on this chip is the first thing to check (S1).

| Row | Choices |
| --- | --- |
| NIGHT LIGHT | OFF, LOW, MEDIUM, HIGH: less blue and a little less green |
| NIGHT HOURS | ALWAYS, or 21 TO 7 only |
| COLOURS | NORMAL, VIVID, SOFT, GREY, AMBER, GREEN (the look of the first Game Boy) |
| COLOUR BLIND | OFF, RED WEAK, GREEN WEAK, BLUE WEAK: colours that look alike are moved apart |
| EXTRA DIM | OFF, DIM, DIMMEST: below the lowest backlight step |

A or right goes forward, left goes back, Y brings the usual screen back. A change shows at once.

## How it works

The LCD timing controller, the last stage before the panel, has a colour unit: a 3 by 3 matrix applied to each pixel
in hardware. The app writes it through `/dev/mem` (`colour.h`), as Allwinner's own driver for this chip does
(`tcon_ceu`; layout checked in the H616 vendor kernel, orangepi-xunlong/linux-orangepi, branch orange-pi-4.9-sun50iw9).
Linux 7.0.11 never writes these registers, so nothing undoes it: games, the menu and video all go through it. It costs no
frame time, no memory traffic and no kernel change.

After a start, `screen-apply` sets the colours behind the menu (`on waiting`, only while a setting differs from usual).
With night hours it stays and sleeps on one kernel timer. Nothing is on the start path: the first picture of a start
has the usual colours for a moment.

Extra dim scales the picture, not the backlight, so it saves no power and blacks stay as they are. HDMI output has its own
timing controller and is not changed.

## On a handheld

- **S1** Each NIGHT LIGHT step on the menu: white turns warm, and nothing else moves. If the app says the screen does not
  take colour settings, stop here.
- **S2** Each COLOURS choice on a colour chart or a bright game. Red stays red in VIVID (channel order), GREY has no tint.
- **S8** Night hours: the timer fires while the screen is off, then wake. The colours are right, at the latest five
  minutes later, and `screen-apply` is still running. No register write on a unit until its owner gives a slot.
- **S7** Each COLOUR BLIND choice on a colour chart and in a game. Grey has no tint. Someone who is colour blind says
  whether it helps: the factors are textbook ones and have not been judged by eye.
- **S3** DIMMEST with brightness at minimum: still readable. Full white with every setting back at usual matches a unit
  without the app.
- **S4** A game in RetroArch and one port: the colours hold, the frame counter is as before.
- **S5** Power button sleep and wake, lid, and a restart: the colours are there again.
- **S6** Night hours with the clock set to 20:59 while the app is closed: warm one minute later.
