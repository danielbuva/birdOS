# Jotter

A look for the menu in the manner of a pocket organizer: black ink on pale green, the roots as
tabs, a ruled list, small sketched icons and a bird where the page has room. Art and code are
our own. Nothing is taken from Palm or Apple. The letters are Departure Mono (SIL Open Font
License, [tools/jotter/departure-mono-OFL.txt](../../tools/jotter/departure-mono-OFL.txt)).

State: **not wired into the launcher yet**. [`launcher/jotter/jotter.h`](../../launcher/jotter/jotter.h)
waits for the hook that several looks share. Filmed on a computer through a temporary patch that
borrowed xmbird's helpers. On no unit.

## What it does differently

Nothing moves. A press that only moves the lit row draws the old row, the new row and the hint
line. Nothing wakes up while nobody presses, as with the plain menu.

| Build switch | Default | The other way |
| --- | --- | --- |
| `JOTTER_MINUTE_CLOCK` | 0: the date only | 1: the time in the title bar, one wake a minute while the screen is lit |
| `JOTTER_ALWAYS_FULL` | 0: draw what changed | 1: the whole page on every press, to compare |

## Cost (host counts, not the handheld)

| | Instructions (x86, callgrind) | Bytes written to the screen |
| --- | ---: | ---: |
| Whole page | 1.4 million | 1,382,400 |
| Moving the lit row | 0.45 million | 357,120 |
| One whole xmbird frame, same method | 12.2 million | 1,382,400 |

Both ways of drawing gave the same picture in all 1,141 filmed frames.

## Battery

The panel is lit from behind, so dark pixels save nothing by themselves, and a pale page saves
nothing either. What can save is a lower backlight, fewer redraws and less work. Jotter does
less work than an animated look and as little waiting as the plain menu. Whether its bright
page reads well at a lower backlight, and what that would save, **has not been measured**.
