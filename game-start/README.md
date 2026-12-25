# The first picture of a game, and what a start does until then (A, from memory, 2026-12-25)

`game-start` (source in tools/bench on main) runs beside the start and notes the panel's buffers, the sound, and RetroArch's card waits.
The game's picture is the first `picture ... drawn` after `retroarch` whose buffer isn't the menu's. Two such lines with different buffers
right after each other say that frames run.

1. B47 again: 20's own programs against `sound-late`, eight each in turn, `game-start 12 >/run/bird/game-start.txt` started by the wrapper.
2. What sharing the card costs: 20's own programs against the same with `game-start 12 stop bird-ready unpack`, eight each in turn.
3. One start more with `steps` on the program that starts games, for the list of files in order. Its times are inflated.
