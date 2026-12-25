# TV

Live television over Wi-Fi, as an optional [app](../../docs/APPS.md), from channel lists the owner
brings (M3U, the form most IPTV services give out). birdOS ships no channels and points to none.

State: **written and tested on a computer against a server on the same computer. It is in no build,
the store does not offer it yet, and nothing has run on a handheld.**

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

Not done: opening the neighbouring channels ahead. Many services allow one connection per account.

## Privacy and safety

A link often holds the owner's login. It is kept on the handheld, handed to curl through a pipe
and to mpv through its socket (never on a command line), and written to no log. A favorite is a
file on the card with the channel's address in it, like the list it came from. A list is
untrusted: only `http` and `https` addresses are ever opened.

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

- On a handheld: does mpv take the screen and give it back cleanly, time from A and between
  channels, how high a picture the processor keeps up with (720p, 1080p, interlaced), HTTPS, sound,
  battery, memory, standby while watching.
- The volume keys work, but no volume bar is drawn over the picture.
- Interlaced broadcasts are not deinterlaced.
- The decoder's driver has to be loaded by whatever starts TV; nothing does that yet.

## Measuring on a handheld

A file `measure` in the app's extra files (`Bird/app-files/tv/measure` on the games drive) turns
timing on. Each channel left adds a line to `times.txt` beside it: from the press to the first
picture, the picture's size and codec, what decoded it, pictures dropped, processor time of the
player and of the app, the player's memory, free memory, temperature and processor clock at that
moment. No channel name and no address is written. A number in the file is a tour: the app opens
the first channel by itself, changes to the next after that many seconds, goes round the list
twice and returns to its first page. Without the file the app writes and reads nothing more.

Test channels, made on a computer: [trial](trial/README.md).
