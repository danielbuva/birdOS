# Welcome: the first start of a new card

The quail says hello, has the person press Menu, then says what the handheld can do, what is still being tested, and
how to add games ([the plan](https://claude.ai/artifact/Q67z6LGeB615aKyLYRaVjN), way A with the warm draft, both
picked by dani on 2026-12-25). SELECT + START, the pair that leaves a game, skips it all. It takes the colours of the look in use.

**State: the screens only. Nothing opens it, and it is in no build.** Seen and heard on a computer.

```sh
welcome [--language] [--games] [--child] [--has PART,PART] [--again] [--voice N]
```

| Flag | Meaning |
| --- | --- |
| `--language` | Left and right on the hello card change the language, when the card holds one besides English. Prints `language CODE`; the caller writes the setting |
| `--games` | Adds the card on how to add games |
| `--child` | Adds how to lock the menu |
| `--has` | What this card holds: `wifi`, `bluetooth`, `books`, `sharing`, `wifi-update`. A part not named is never mentioned |
| `--again` | To read it again later: only what it can do and what is being tested |
| `--voice` | One of three voices, until dani picks one |

Exit 0: finished or skipped. Exit 1: the handheld took it away first, so it should come again.

- **The two lists** are in `cards.tsv`; `cards.py` makes `cards.h`. The welcome shows the lines marked `first`, at
  most four to a card, and `--again` shows all. A line about something untested names the words of
  [ALPHA](../../docs/ALPHA.md) it rests on, and the test fails when they are gone, so a fixed problem leaves the card.
- **The words type in** as the quail speaks. A press shows them all, the next one goes on. A card gone back to is
  there at once and silent.
- **The voice** (`voice.c`) is a chirp a letter, worked out from numbers: no recording, nothing from a game. A thread
  plays it through the sound server, so it follows volume and mute, and the text never waits for it. A server that is
  late is joined where the text then is.
- **The quail** is `quail.h`, made by `quail.py`. A blocky 3D one (`quail3d.h`) is being made in another thread.
- **Cost:** only while the welcome is on screen. An ordinary start reads none of it.

Still to do: the `welcome` line in a new card's `Bird/choices.txt`, the menu opening it once, the row
Manage > System > Welcome (`--again`), the recipe in SYSTEM, and a start and the sound checked on a handheld.

Check: `python3 kernel/rocknix/tests/test-app-welcome.py`
