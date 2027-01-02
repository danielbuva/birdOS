# A player that never gets tired

[`walk.py`](walk.py) uses a handheld with its buttons, the way a person does, and writes down what went
wrong: every page and setting, every program, a game of each system, states, switching, the lid, and a long
mix of all of it. It knows where it is from the note the menu keeps of its own page and row
(`/run/bird/bird-launcher-ui-resume`), so it notices a lost press or a menu that came back on another row.

| It looks for | How |
| --- | --- |
| Crashes and hangs | A new start, a new crash record, the kernel's errors, a button that changes nothing, a program B doesn't leave |
| Lost saves | Saves that are gone or empty after a game was played again, saves still waiting after 60 s |
| Wrong screens | The page and row after every move, and after every program and game |
| Slowdowns | The time of every step, compared with an earlier run |
| Growing memory | Memory, open files and programs after every step, over a whole mix |

It does **not** judge a picture, a sound, or whether an emulator plays correctly. It hears only that something
plays. Its presses go into the button device, so the switches, the panel and the speaker are not tested.

## On a handheld

The pages and rows come from the source of the build that runs there:

```sh
python3 tools/walk/walk.py tree tree.json COMMIT
```

Copy `walk.py` and `tree.json` into one folder under `/run` on the handheld. Cover the saves first
([`shadow.sh`](../a53/gaming-trial/README.md)), or pass `--real` on a card with test data only.

```sh
python3 -B walk.py run /run/walk/out.jsonl --shots /run/walk/shots menu settings tools games ingame sleep
```

```sh
python3 -B walk.py run /run/walk/mix.jsonl --seed 7 --minutes 120 mix
```

It refuses under 20% battery and with a charge limit over 70%, and stops over 80 C. It leaves the charger's
settings, the lock, the language and the looks alone, and puts every other setting back. The same `--seed` picks
the same steps again. Back on the computer:

```sh
python3 tools/walk/walk.py report out.jsonl EARLIER.jsonl
```

The report gives each fault with how often it happened and the presses before it.

## On the emulated handheld

[`walk-guest-docker.sh`](../cloud/walk-guest-docker.sh) starts a finished build three times at once. A stand-in
takes RetroArch's place, so menus inside a game, states and sound are skipped. This is also the only place where
a low battery is pretended, because a real handheld's charger goes by the same number.

Host test: `./run-host-tests.sh walk`.
