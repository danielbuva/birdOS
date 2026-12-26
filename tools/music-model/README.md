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

## The menu's own music

`menu.blood` is `bird-chime`: clicks, the person's files or the built-in tune, and who makes them silent. `menu-replay.py` runs its
real functions with a sound process that only counts and a player that only sleeps: on 2026-12-26, 900 of 900 random runs of up to 30
events agree.

Found where the two meet: with Menu sound on Music or Both, a song kept from Listen and the menu's own music would have sounded at
once. Repaired before kept music is on `main`: while there is a `/run/bird/music.now`, also a paused one, the menu's music is silent
and only its clicks stay. The program before that disagrees in 169 of 300 runs.

Not described: how loud the music is, two songs in a queue, sound mixing, the clicks of a look, and `bird-click` before the sound process is there.

Run the models in a copy of this folder: `blood test --show-output`.
