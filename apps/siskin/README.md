# Siskin

A theme for the menu as a shelf of tapes. Every row is a spine with a paper label
and the chosen tape slides out of the stack; on Home its label says what is
inside. Beside a list stand the chosen tape, its colored label telling what is
known of it, with reels that turn with each press, and the deck it goes into.

State: in the source, **on no unit**. It runs on a computer.

## Home

Home is a shelf of the games ([Home style](../../docs/MENU.md#home-style)): what was
played last, favorites, then each console in turn, with Play, Settings and the other roots at the
end. Each console's tapes have their own color, the deck stands beside the stack and the shelf goes
round. A game's label shows its box, and its year, maker, genre and players when the scraper has them. Settings > Appearance > Home changes it: Systems gives a tape for each console, Everything the
nine roots as a plain stack. A person's own tiles are drawn as that plain stack too.

## Moving

The D-pad does what it does in the plain menu: each press moves the stack by one spine in 0.12 s and
turns the reels, and another press can come before it ends. A list has ends; Home goes round. At rest
nothing moves.

## Cost

A frame is composed whole and only the lines that differ are written. It keeps
no drawing of a background. Up to six covers are kept, each read between presses, so a press never waits for one.

| Measured on a computer, x86 instructions under callgrind (**not the handheld's processor**) | |
| --- | --- |
| A frame composed, on average over the look's frames | 0.7 million |
| Everything up to the first picture at rest | about 4 million |
| The early-start program, packed | about 190 KB |

**Never measured on a handheld.**

## Files

| | |
| --- | --- |
| `launcher/siskin/` | The [look](../../docs/FRONTENDS.md#adding-a-look). Its letters are Nunito (OFL), made by `tools/flock/fonts.py` |
| `launcher/flock/kit.h` | What it shares with the other looks from the same research |
| `tools/siskin/` | The film's buttons and its made-up card |
