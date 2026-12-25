# Welcome: the first start of a new card

At most three cards: the language, the buttons, and how to add games. START skips them all. It takes the colours of
the look in use, so one program serves every look ([the plan](https://claude.ai/artifact/Q67z6LGeB615aKyLYRaVjN), way A,
picked by dani on 2026-12-25).

**State: the screens only. Nothing opens it, and it is in no build.** Seen on a computer.

```sh
welcome [--language] [--games] [--sharing] [--child] [--warm]
```

| Flag | Card |
| --- | --- |
| `--language` | Asks for a language, when the card holds one besides English. Prints `language CODE`; the caller writes the setting |
| `--games` | How to add games |
| `--sharing` | The games card offers File sharing over Wi-Fi first |
| `--child` | Adds how to lock the menu under the buttons |
| `--warm` | A second draft, waiting for dani's pick: the quail says hello (language on the same card), and one button to try, Menu |

The Menu button's card names the quick panel, which is not on main yet. `quail.h` is made by `quail.py`.

Exit 0: finished or skipped. Exit 1: the handheld took it away first, so it should come again.

Still to do: the `welcome` line in a new card's `Bird/choices.txt`, the menu opening it once, the row
Manage > System > Welcome, the recipe in SYSTEM, and a start timed on a handheld.

Check: `python3 kernel/rocknix/tests/test-app-welcome.py`
