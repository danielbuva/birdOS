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

[replay.py](replay.py) tells the real [program](../../docs/MUSIC.md) random words, also those that `bird-standby` says at the lid, with a player that only
pretends to play, and compares it with the model after each. On 2026-12-26, 300 of 300 runs agree.

## Behind the shut lid

`lid.blood` is the loop of `bird-standby` that decides, look by look, what goes on in the dark: an app that stays awake (the radio, or
the scraper without sound), kept music, a download, a game that opens late, LID AUDIO, headphones pulled out and 10 percent, in any
order. 1,916 states. Each of its ten rules left out breaks something.

It found four faults on 2026-12-26, all repaired, with a test each in `kernel/rocknix/tests/test-bird-standby-awake.py`:

- Headphones pulled out of an app that sounds put the handheld to sleep, and a download beside it ended.
- With LID AUDIO off, kept music went on beside an app that stays awake, such as the scraper.
- A download that starts beside music ran at the lowest clocks to its end.
- So did a port that still saves behind the menu (off), when music played.

Headphones pulled out also stop an app without sound, as nothing tells `bird-standby` which of them sounds.

## The menu's own music

`menu.blood` is `bird-chime`: clicks, the person's files or the built-in tune, and who makes them silent. `menu-replay.py` runs its
real functions with a sound process that counts streams and a player that only sleeps: on 2026-12-27, 1,200 of 1,200 random runs of up
to 30 events agree, also with the volume going to 0 and back. Whenever the music still plays at volume 0, the timer that ends it runs.

A stream takes a moment to be made, and the sound process refuses to end one before that. Until 680e5e71d the press that starts a game
could leave one behind so. A handheld showed it, not this model: its sound process always obeyed. Now it refuses too, the model counts
the streams that are left, and the program before the repair disagrees in 78 of 300 runs.

The tune and the clicks have a stream each since d3e2c238a, and the clicks' one pauses while the tune goes on. The comparison also checks
that the tune goes on where it was, and that a timer runs whenever the clicks' stream is open. It found one small fault: a click that waited
more than 8 s for a sound process that was gone opened its stream when the timer had already run, so it sounded late and the stream never rested.
Now such a click is dropped.

Found where the two meet: with Menu sound on Music or Both, a song kept from Listen and the menu's own music would have sounded at
once. Repaired before kept music came to `main`: while there is a `/run/bird/music.now`, also a paused one, the menu's music is silent
and only its clicks stay. The program before that disagrees in 169 of 300 runs.

Not described: how loud the music is, two songs in a queue, sound mixing, the clicks of a look, and `bird-click` before the sound process is there.

Run the models in a copy of this folder: `blood test --show-output`.
