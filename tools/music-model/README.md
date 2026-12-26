# Does the music stop when it should, and only then?

Listen and the radio are to go on after they were left. `model.blood` describes that:
one song or stream, the app that brought it, a game or a film over it, the choice for games, the lid, a low
battery and half an hour of silence, in any order. 273 states.

It asks that a game never goes on behind a closed lid because of the music, that nothing sounds over a film, that the
menu never says "paused" while it sounds, that PLAY plays, that PAUSE stays paused, and that music doesn't empty the
battery in a bag.

| Rule left out | What happens |
| --- | --- |
| No lock that keeps the handheld awake while a game is on the screen | The game goes on in the dark |
| A song that is still being opened begins only if nothing stopped it meanwhile | Music over a film |
| PLAY MUSIC in a game that pauses it plays it | It stays silent, also back in the menu |
| `bird-scope` says what is on the screen, and when it is over | Music over a film, or none afterward |
| At 10 percent the handheld sleeps after all | An empty battery |

The program itself is not on `main` yet. [replay.py](replay.py) tells the real one (`--source FOLDER` with
`bird-music.c` and `bird-music.h`) random words, with a player that only pretends to play, and compares it with the
model after each. The first three rules were missing on 2026-12-26: 29 of 60 runs differed, and none of 240 with the repair.

Not described: how loud the music is, two songs in a queue, sound mixing.

Run the model in a copy of this folder: `blood test --show-output`.
