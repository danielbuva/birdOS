# A start picture of one's own

**Manage > Appearance > Start picture** puts another picture behind the menu: the
screen of a photo, or plain black. State: tested on a computer. In no build, on no
unit. For build 20.

In Photos, open a picture, press SELECT and choose **Start picture**. Then open the
row. A takes a choice, B shows the next one: your photo, black, and, once
something else is chosen, the birdOS picture. The handheld restarts.

## What it costs a start

Nothing, by construction. The picture is not a new step: it replaces the menu's
own picture inside the start archive, and the archive is never larger than the
build's, neither as a whole nor in the piece that holds the picture. A photo gets fewer colours, then 2x2 or 4x4 blocks, until it fits
(`PLAINER` in [themes.py](../kernel/rocknix/provision/themes.py)). A detailed
photo can look coarse for that reason. The lines of text at the foot stay
readable because that strip is darkened.

A card with no picture chosen pays one directory lookup in the supervisor, after
the menu is up. A card with one has one `mount --bind` there, so that the menu
after a game shows the same picture.

## How it works

It uses the path of an [added theme](FRONTENDS.md): a second start archive under
BIRD `bird-menu/<release>/`, and a selector that names it, written with the
updater's power-cut rules ([one build](ONE_BUILD_UPDATE.md)). Our archive is
never written. The picture itself is kept on BIRD-DATA
(`Bird/state/start-picture-N.xrgb`), so an update makes the archive again from the
new build. The rescue buttons and Tools > Update's way back give the birdOS
picture, as they give the birdOS menu.

A theme and a picture replace each other: a theme draws its own menu.

## Before build 20 is signed, in the emulator

With a picture chosen:

- A clean power off. The bind holds a file of the data partition open below `/flash`. bird-init should take it off
  first, the partition ends up clean and `bird-init-shutdown.log` gets no line.
- Install an update and Keep while the bind is in place, with build 20's packed bird files.

## On a handheld

- **SP1** Choose a photo. After the restart it is behind the menu, the text is
  readable, and the menu after a game shows the same picture.
- **SP2** Eight starts with the birdOS picture, eight with a photo and eight with
  black: time to the usable menu, not only to the first
  picture, is the same or lower.
- **SP3** Install an update with a picture chosen: it is still there.
- **SP4** Hold the rescue buttons: the birdOS picture is back.
