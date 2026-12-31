# Game notes

Notes pinned to a game, opened from the in-game menu: a password, where a key
was, what to do next. State: compiled into `bird-game-menu` by the current
[system recipe](../../tools/system/console.sh). The
[display tests](../../kernel/rocknix/tests/test-notes-screen-size.py) and
[isolated ARM64 guest first-picture tests](../../kernel/rocknix/tests/test-notes-first-picture-budgets.py)
cover 720 x 480, 640 x 480 and 720 x 720 with original notes.
These checks do not establish a handheld or installed-build result.

- Write them with the pad's keyboard, or send them from a phone, one after another with one scan: the handheld
  shows a code, the phone opens a page, what is typed there is encrypted with
  that code ([TRANSFER](../../docs/TRANSFER.md#wi-fi-for-a-job)). Wi-Fi goes
  off again afterward.
- One note is one line of up to 480 bytes, 64 notes a game.
- A opens a note, A again edits it, Y deletes it after asking. B goes back to
  the menu, a tap on Menu to the game.
- While the menu is locked they can only be read.

They are plain text in `bird-data/Bird/notes/<folder>/<game>.txt`, one note a
line. The file's ending is left out of the name, so a game keeps its notes when
its file is packed another way. A file with more or longer lines than the screen
holds is shown and never rewritten. A new file is on the card before it replaces
the old one.

Opening Notes fills only the rows it finds. The reader keeps at most 480
bytes of a line for display, even if a file from a computer has no line
breaks. Once it finds more than 64 notes, it stops reading and leaves the
file read-only.

## For the in-game menu

Compile [notes.c](notes.c) in, with [apps/kit](../kit/README.md) and
`-Itools/phone`, and call [notes.h](notes.h). Nothing runs or is loaded while
the menu is closed. [notes-main.c](notes-main.c) makes it a program of its own
for trying it.

## On a handheld

With 21, where the in-game menu is on. On 20 make `/run/bird/game-menu` first.

- **NT1** Write a note in a game with the buttons, leave the menu, power off and
  on: it is there.
- **NT2** Send one from a real phone: the code scans, the note arrives, Wi-Fi is
  off a few seconds later, and the game goes on.
- **NT3** A tap on Menu returns to the game, and no press reaches the game while
  the notes are open.
