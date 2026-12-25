# Welcome: the first start of a new card

A short talk with Tangi, the quail (said tan-jee). It says one thought at a time in a bubble and the person answers: a
reply, pressing Menu when asked, or a choice of two where it matters. It is dani's way of 2026-12-25, grown from
[the plan](https://claude.ai/artifact/Q67z6LGeB615aKyLYRaVjN). The first line is the one place on the handheld that
says birdOS. It takes the colours of the look in use.

**State: the screens only. Nothing opens it, and it is in no build.** Seen and heard on a computer.

```sh
welcome [--language] [--games] [--child] [--has PART,PART] [--wifi-screen COMMAND] [--again] [--flat]
```

| Flag | Meaning |
| --- | --- |
| `--language` | Left and right on the first line change the language, when the card holds one besides English. Prints `language CODE`; the caller writes the setting |
| `--games` | Tangi offers to show how to add games |
| `--child` | Adds how to lock the menu |
| `--has` | What this card holds: `wifi`, `bluetooth`, `books`, `sharing`, `wifi-update`. A part not named is never mentioned |
| `--wifi-screen` | A shell command that opens the Wi-Fi screen and exits 0 when connected. With `--has wifi`, Tangi asks, and Yes runs it |
| `--again` | No talk: the full lists of what it can do and what is being tested |
| `--flat` | The flat quail in place of the 3D one, for a look that draws it so |

Exit 0: finished or skipped (SELECT + START). Exit 1: the handheld took it away first, so it should come again.
Nothing is half set: the language is printed only when answered, and Wi-Fi is its own screen.

- **The words** are in `welcome.c`, the two full lists in `cards.tsv` (`cards.py` makes `cards.h`, with the places
  Tangi names taken from the menu's tree). What it admits to is tied to [ALPHA](../../docs/ALPHA.md): the test fails
  when the words there are gone. The Spanish and Portuguese are unread by a native speaker.
- **The words type in** as Tangi speaks. A press shows them all, the next one answers. B goes back a line, quiet.
- **The voice** (`voice.c`) is a chirp a letter, worked out from numbers: no recording, nothing from a game. It is as
  low as a coo, with overtones for the small speaker. A thread plays it through the sound server, so it follows volume
  and mute, and the text never waits for it.
- **The quail** is `quail3d.h`, big blocks. `quail.h` is the flat one, made by `quail.py`.
- **Cost:** only while the welcome is on screen. An ordinary start reads none of it.

Still to do: the `welcome` line in a new card's `Bird/choices.txt`, the menu opening it once, the Wi-Fi command
(`bird-input-tester --wifi`, then whether NetworkManager says connected, then `bird-network.sh stop`), the row
Manage > System > Welcome (`--again`), the recipe in SYSTEM, and on a handheld: a start timed, the voice heard on the
speaker, and one frame of the moving quail with the screen repainted under 16 ms (not measured).

Check: `python3 kernel/rocknix/tests/test-app-welcome.py`
