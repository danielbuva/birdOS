# TV

Live television over Wi-Fi, as an optional [app](../../docs/APPS.md), from channel lists the owner
brings (M3U, the form most IPTV services give out). birdOS ships no channels and points to none.

State: the [app recipe](build.sh) builds TV. It was tried once on a handheld
over a wired (USB) network with test channels ([Speed](#on-the-handheld)).
The [app store build list](../../tools/apps/list.tsv) still holds it for Wi-Fi,
HTTPS and listening validation. [Native display tests](../../kernel/rocknix/tests/test-tv-screen-size.py)
and [isolated ARM64 guest first-picture tests](../../kernel/rocknix/tests/test-tv-first-picture-budgets.py)
cover the three screen sizes using fictional channel names. These do not
establish live reception, a published package or installed-image results.

## Using it

Watch > TV. Give it a list in one of three ways:

- copy the `.m3u` file to `MEDIA/WATCH/TV` on the card,
- copy a text file there (`.txt` or `.url`) that holds the list's link,
- or choose **Add a link** and type it on a phone (QR code) or with the buttons.

The last channel is on top, so A plays it at once. Otherwise: Favorites, All channels, Groups,
Search, Lists. A list with a program guide (`url-tvg`, XMLTV, also gzipped) shows what is on.

| While watching | |
| --- | --- |
| Up, down, L1, R1 | Next and previous channel |
| Left | The channel before this one |
| A | Name and program on or off |
| Y | Keep or drop a favorite |
| X / Select | Next sound track / subtitles |
| B | Back to the list |

A film or episode in a list (`.mp4`, `.mkv` and so on) pauses with A and winds with left and right.
The sleep timer and **Picture** (Auto or Best) are on the first page.

## Opening a list

Home can draw before the channel list is opened. A plain list uses the order
of the file. Only a search or a group needs an index. Favorites are read once
each, so an unreadable one need not hide the others. With no channels yet, TV
waits for a list before starting the player. A failed player start leaves a
message and the next channel can start a new player.

## Speed

A stream often comes in several sizes, named in a "master" playlist. Given that playlist, the
player looks into every size before it shows a picture. TV reads the playlist beside the player
and hands it one size: the smallest H.264 one at least as wide as the screen. It remembers the
choice, and goes back to the channel's own address if the size stops working.

Time to the first picture with mpv 0.37 on a computer, from a local server with 80 ms added to each
request, 20 Mbit/s and 4 s segments. This compares ways of asking; it says nothing about a handheld.

| | Median |
| --- | ---: |
| HLS with three sizes, mpv alone | 2.5 s |
| The same through the app, first visit | 1.3 s |
| HLS, one size (also every later visit) | 0.95 s |
| A plain MPEG-TS stream | 0.23 s |

Also: one player stays open from channel to channel, downloads of the list and guide are stopped
while a channel opens, a held button opens only the channel it ends on, and a list of 100,000
channels is read in 31 ms (computer) and stays in the file instead of memory.

Not done: opening the neighboring channels ahead. Many services allow one connection per account.

### On the handheld

The [test channels](trial/README.md), today's player, software decoding, processor at 1416 MHz,
20 s a channel, the list already known, a wired (USB) network. One run, each channel visited
twice. The time is from the change to the player's first picture, not to light on the panel.

| Channel | First and second visit | Cores busy | Pictures late |
| --- | ---: | ---: | ---: |
| HLS with three sizes (720p taken) | 417, 255 ms | 0.84 | 4, 8 |
| HLS 720p30 | 337, 347 ms | 0.83 | 0 |
| HLS 1080p30 | 495, 524 ms | 1.73 | 0 |
| Endless MPEG-TS 720p30 | 319, 310 ms | 0.84 | 0 |
| Endless MPEG-TS 576p25 MPEG-2 | 399, 392 ms | 0.25 | 0 |
| Endless MPEG-TS 720p50 | 171, 153 ms | 1.28 | 1, 1 |

No picture was dropped by the decoder. The player held 89 MB at the first channel and 140 MB
from the third on, and the chip stayed between 48 and 53 °C.

## Privacy and safety

A link often holds the owner's login. It is kept on the handheld, handed to curl through a pipe
and to mpv through its socket (never on a command line), and written to no log. A favorite is a
file on the card with the channel's address in it, like the list it came from. A list is
untrusted: only `http` and `https` addresses are ever opened.

For HTTPS, the list, guide and video players check the server certificate.
The media player uses the system trust store. Plain HTTP offers no server authentication.

## Parts

| File | What |
| --- | --- |
| `list.c` | Lists, favorites, the choice of size |
| `guide.c` | XMLTV, read as it arrives; only the list's channels and the next 30 hours are kept |
| `app.c` | The screen on the [app kit](../kit/README.md), and the player |
| [radio-player.c](../radio/radio-player.c) | mpv over its socket and reconnecting, shared with [Radio](../radio/README.md) |
| `tv-cli.c` | The same without a screen, for tests |

Test: `./run-host-tests.sh bird-tv`. The screen part needs mpv and ffmpeg.

## The video chip

Films and channels are decoded by the processor. The chip has a video decoder, and the
[patches for it](../../docs/VIDEO_DECODE.md) are in no build. TV uses it when its driver is
loaded, and works without it.

## Open

- On a handheld: Wi-Fi, HTTPS, sound by ear, interlaced pictures, battery, standby while
  watching, and why the channel with three sizes had a few late pictures.
- The player's memory, 140 MB.
- The volume keys work, but no volume bar is drawn over the picture.
- Interlaced broadcasts are not deinterlaced.
- The decoder's driver has to be loaded by whatever starts TV; nothing does that yet.

## Measuring on a handheld

A file `measure` in the app's extra files (`Bird/app-files/tv/measure` on the games drive) turns
timing on. Each channel left adds a line to `times.txt` beside it: from the press to the first
picture, the picture's size and codec, what decoded it, pictures dropped, processor time of the
player and of the app, the player's memory, free memory, temperature and processor clock at that
moment, stops in the middle of the channel and how long they lasted, times the sound ran out of
data, Wi-Fi's signal, the battery's state, its current (the average of a reading every 5 s) and
its voltage. No channel name and no address is written. A number in the file is a tour: the app opens
the first channel by itself, changes to the next after that many seconds, goes round the list
twice and returns to its first page. Without the file the app writes and reads nothing more.

Test channels, made on a computer: [trial](trial/README.md).
