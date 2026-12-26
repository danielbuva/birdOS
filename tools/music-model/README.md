# Does the music stop when it should, and only then?

Listen and the radio are to go on after they were left. `model.blood` describes that:
one song or stream, the app that brought it, a game or a film over it, the choice for games, the lid and whether music
goes on behind it, headphones, a low battery and half an hour of silence, in any order. 1,149 states.

It asks that a game never goes on behind a closed lid, that nothing sounds over a film or while the handheld sleeps, that
the menu never says "paused" while it sounds, that PLAY plays, that PAUSE stays paused, and that music doesn't empty the
battery in a bag.

| Rule left out | What happens |
| --- | --- |
| A closed lid stops the game, also while the music plays on | The game goes on in the dark |
| The music is told that the handheld sleeps | It sounds, or says that it does, while it sleeps |
| After a wake it is as it was before | A paused song plays |
| Headphones pulled out behind a closed lid pause it | The speaker plays in a bag |
| A song that is still being opened begins only if nothing stopped it meanwhile | Music over a film |
| PLAY MUSIC in a game that pauses it plays it | It stays silent, also back in the menu |
| `bird-scope` says what is on the screen, and when it is over | Music over a film, or none afterward |
| At 10 percent the handheld sleeps after all | An empty battery |

The program itself is not on `main` yet. [replay.py](replay.py) tells the real one (`--source FOLDER` with
`bird-music.c` and `bird-music.h`) random words, also those that `bird-standby` says at the lid, with a player that only
pretends to play, and compares it with the model after each. On 2026-12-26, 240 of 240 runs agree.

Not described: how loud the music is, two songs in a queue, sound mixing.

Run the model in a copy of this folder: `blood test --show-output`.
