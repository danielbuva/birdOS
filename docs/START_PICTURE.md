# A start picture of one's own

**Settings > Appearance > Menu background** puts another picture behind the menu: the
screen of a photo, a flat dark blue, or plain black. State: tested on a computer. In no build, on no
unit. For build 20.

In Photos, open a picture, press SELECT and choose **Start picture**. Then open the
row. A takes a choice, B shows the next one: your photo, dark blue, black,
and, once something else is chosen, the birdOS picture. The picture is behind the menu at once, with no restart,
and the start is written behind it ([how](FRONTENDS.md#switching-without-a-restart)).

Dark blue is a flat `#0A0E14`, the color the menu fills in without a picture and our apps and other screens
stand on (`FLAT` in [themes.py](../kernel/rocknix/provision/themes.py)). The menu's own colors stay. Unlike a
photo it gets no darker strip behind the help line, so the screen is one color. It goes through the same path as
a photo, so the first menu already has it, and it packs to almost nothing.

## Colors from the picture

After a photo, the handheld asks **COLOR THE MENU FROM IT TOO?** A takes the menu's colors from the photo, B keeps
birdOS's own. Nothing is colored unless A is pressed, and black has no colors to give. To change the answer, open the
row again and take the same photo.

* **Worked out once**, when the picture is chosen (`menu_colors` in [themes.py](../kernel/rocknix/provision/themes.py)),
  from the photo as it is, not from the plainer copy a start may show. The 12 finished colors and an 8-byte mark,
  56 bytes, follow the picture in the file the menu reads. The menu only reads them.
* **Which colors:** the picture's main color goes to the menu, the text and the top bar, a second one that is far from
  it to the chosen row and the label beside the list. A picture with next to no color gives grays. The charging mark
  stays green.
* **Readable on any picture:** only the hue and its strength come from the picture. How light each color is stays
  fixed, close to birdOS's own, so the chosen row is a light bar on a dark list whatever the hues are, and nothing
  is told apart by hue alone. The strip with the help line is darkened twice as far as with a plain picture. The test
  checks these contrasts (WCAG) over 34 hard pictures, also as seen with three kinds of color vision deficiency.
* **What keeps birdOS's colors:** the Wi-Fi keyboard, the Input tester, the pages that ask questions (as this one),
  programs that are not the menu, and other looks, which replace the picture anyway.
* **Credit:** coloring a whole interface from its wallpaper is an idea of end-4's
  [dots-hyprland](https://github.com/end-4/dots-hyprland) (GPL-3.0). The code is ours and takes nothing from theirs.

The release page has no such choice. The page before 2026-12-25 had one, hidden from the public. Its sums are still
in [menu-colors.js](../site/menu-colors.js), and the test compares them with the handheld's.

`python3 -B tools/start-picture/film.py OUT [PICTURE ...]` films our menu on a computer with drawn pictures or your own.

## What it costs a start

No more than any start through build 20. The picture is not a new step: it replaces the menu's
own picture inside the start archive, and packed it may take 376,000 bytes (`PICTURE_ROOM`), which is what our
own picture took until then. The huddle takes 22,729 bytes packed, so a start with our own picture reads
about 353 KB less than it did then, about 16 ms at the 21.8 MB/s of the loader, and about 0.3 ms more than with the quail
at night that came between (all calculated, not timed on a handheld). A photo gets fewer colors, then 2x2 or 4x4 blocks, until it fits
(`PLAINER` in [themes.py](../kernel/rocknix/provision/themes.py)). A detailed
photo can look coarse for that reason. The lines of text at the foot stay
readable because that strip is darkened.

A card with no picture chosen pays one directory lookup in the supervisor, after
the menu is up. A card with one has one `mount --bind` there, so that the menu
after a game shows the same picture.

Colors add 56 bytes to the picture's file and, in the menu, one read of them. Without colors the menu compares the
file's size, as before, and draws the same pixels: 517 frames of a tour matched the build before this byte for byte
on a computer. The two menu programs grew by 352 and 400 bytes.

## How it works

It uses the path of an [added theme](FRONTENDS.md): a second start archive under
BIRD `bird-menu/<release>/`, and a selector that names it, written with the
updater's power-cut rules ([one build](ONE_BUILD_UPDATE.md)). Our archive is
never written. The picture itself is kept on BIRD-DATA
(`Bird/state/start-picture-N.xrgb`), so an update makes the archive again from the
new build. The rescue buttons and Tools > Update's way back give the birdOS
picture, as they give the birdOS menu.

The installer gets the screen size, the visible parts of the background and
the position of the help line from the menu layout when it is packaged.
Photos supplies the whole screen as RGB. A 640x480 screen uses a 400-pixel
help line starting at x = 120. On a 720x480 screen it starts at x = 160.
The installer darkens that area through the bottom edge of the picture.

A theme and a picture replace each other because a theme draws its own menu.

## Before build 20 is signed, in the emulator

With a picture chosen:

- A clean power off. The bind holds a file of the data partition open below `/flash`. bird-init should take it off
  first, the partition ends up clean and `bird-init-shutdown.log` gets no line.
- Install an update and Keep while the bind is in place, with build 20's packed bird files.

## On a handheld

- **SP7** Choose dark blue: one color from edge to edge at the first picture and after a game, with no
  darker strip behind the help line.
- **SP1** Choose a photo. It is behind the menu at once, and after a restart too, the text is
  readable, and the menu after a game shows the same picture.
- **SP2** Eight starts with the birdOS picture, eight with a photo and eight with
  black: time to the usable menu, not only to the first
  picture, is the same or lower.
- **SP3** Install an update with a picture chosen: it is still there.
- **SP4** Hold the rescue buttons: the birdOS picture is back.
- **SP5** Choose a photo with its colors: the menu has them from the first picture, also after a game, and the text is
  easy to read.
- **SP6** The huddle behind the menu: the birds beside the list are whole, the lines at the foot are easy to read,
  colors as on the computer, and the picture does not move between the start and the menu. Eight starts against
  build 20: the usable menu should come about 16 ms sooner.
