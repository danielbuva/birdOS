# Start order model

Every order of events at start, searched by the [Blood](https://github.com/anomalyco/blood) model checker: can a step use
something before it is there, can a press or a power off be left waiting for ever, and which further overlaps would be safe.
A side check like [kernel-split/model](../kernel-split/model): no birdOS build or test depends on it, and nothing in Blood ships.

| File | What it is |
| --- | --- |
| `gen.py` | Writes `table.blood` from `bird-init.h` and `test-bird-init.py`. `gen.py --check` fails when the table or a hand-copied piece of code changed |
| `pid1.blood` | PID 1's schedule, the services, a chosen game or app, power off, faults |
| `early.blood` | Before PID 1: native inventory verification, the DATA join, shell recovery and the menu's storage hand-over |
| `restart.blood` | The supervisor ending and starting again: a crash, emergency recovery's restart, a power off, the early menu |
| `first.blood`, `first.py` | The first game beside the supervisor, and the same with the real `supervisor.sh` and `bird-first.h`, killed at random |
| `theme.blood` | A theme the person converted: which start, and which crash, takes it out |
| `switch.blood` | Another menu chosen on the handheld, without a restart: which menu comes back, and what the next start shows |
| `ahead.blood` | The reader ahead (off): which program has a partition open or for itself while `/init` checks, mounts, fills the card or offers it |
| `pulled.blood` | The card pulled while the handheld switches off |
| `cards.blood` | A card going in and out of the second slot: the kernel's report, `bird-dev watch`, PID 1's restart, `bird-second-card.py`, the index, a game chosen meanwhile |
| `replay.py`, `replay.blood` | Follows recorded starts, see [below](#compared-with-real-starts) |
| `*_tests.blood`, `run.blood` | The checks, and the planted mistakes that must be found |

```sh
python3 ../model-marks.py                    # which models describe code that has changed
BLOOD_JOBS=1 blood test --show-output --timeout=1500      # Blood 0.0.30, about 7 minutes; one test at a time, because two of them take 11 GB each
python3 replay.py --runs 300                 # or a handheld's log: --at COMMIT LOG
```

## Result (2026-12-24, on a computer, build 19's start on `main` with 5c397c9e)

"All orders" means every interleaving of the model was visited. It says nothing about time.

**As the table is, nothing is used before it is there**, apart from the gap the host test already lists: an application can
start before seatd's socket. With no fault a press is answered, a chosen power off happens and the supervisor takes the
menu over (all orders, the start and one press and one power off). With any two of fail, hang, die or unkillable, still
nothing starts early (safety only). One supervisor that dies, or a failed storage check, still leaves a press answered,
power off working and the menu served. The whole table without the on-demand services, no faults, is too large for one
search now, so it is two: every service with a power off (34 million states), and a press with everything a game can
wait for (4.4 million; the script's game and what runs after applications left out). Safety only.

Planted mistakes that are found: a game that does not wait for a contract or for RetroArch's views, PipeWire or the
application job not waiting for `bird-dev`, the folder check not waiting for first boot, the startup undo not waiting
for the data line, a power off that waits without a limit, a restarted supervisor that does not adopt the early menu,
the old `systemctl restart`, a start step without its time limit.

### Compared with real starts

`replay.py` runs the real `bird-init.c` with the real table and stand-in programs that are slow, fail, die or hang at
random, and asks the model whether it allows what was logged. 1,200 of 1,200 runs are allowed, and so are two logs of unit A's build
17. A spoiled copy of each is refused. On 2026-12-25 it caught `gen.py` missing
an `after` that `bird-init.h` writes with a macro. The first try found two things the model had wrong, now corrected: a power off can come from
outside the supervisor (the power button does) before the supervisor answers, and a service with `ON_FAILURE` that ends with
status 0 stays away.

That second rule held for `essway` too: `supervisor.sh` ends with 0 on TERM, HUP or INT, so a stray signal would have left no
menu. Since 7e5041df it always comes back, and in the model a press is then still answered.

### A start step that hangs

`bird-hwdb`, `bird-last-game` and `bird-readahead` have a time limit since 5c397c9e, and so has `bird-parts` (a build with emulators in parts). When one hangs, also when it can't be killed,
everything after it still starts, the drivers load, the second card is looked at and a power off ends. A late end starts nothing
twice. Without the limit the drivers never load.

### The first game beside the supervisor (`bird-first-game`)

PID 1 starts `bird-scope first` only when the launcher has begun a game
request. Opening a tool also leaves a numbered action, so acting on the
presence of the action alone would start another process for those tools.
The request is a scheduling hint. The helper must still wait for the menu
to leave, check the completed request and action 10, and claim it before
the shell. The PID 1 fixture runs both choices through the service table.
The replay varies the presence of each conditional file.

Every order of the helper and the shell, with up to two crashes or killed
owners and a power off at any moment (613 states):

- **Never both, and not neither.** One file name decides. Only when something died in between can the choice be lost, as today, and the menu comes back.
- **The menu comes back, and never over a running game**, also when the owner is killed before or in the game, or the shell while it waits.
- **It uses nothing early:** the game waits for the same contract, views and sound as any other (106,852 states with the start table).
- **One order breaks it, too unlikely to matter:** the program stands still between reading the action and its claim, while the shell
  crashes in the instant after it removed the action, and stays there for the second until the next shell. Then the menu opens and the
  game starts under it. Since ff9e0c35 the action is read last, so no read of the card lies between the two any more.

`first.py` runs the whole real `supervisor.sh` and the real `bird-first.h` with stand-ins for the menus, the game and PID 1, and kills or
stops both at random: 3,000 runs clean, three in four with the program as the owner. Five planted mistakes (`--plant`) are all noticed.
Half of the runs have the Playtime app. On 2026-12-27 those found that Playtime skipped every line `bird-scope first` wrote, because of
a fraction in its time, so such a game was never counted. Repaired; 900 of 900 runs then had each game in the journal once.
Not in it: the real `run_game()`, the display, the card.

### A theme the person converted

Not in build 20. `theme.blood`: three starts, a theme that works or fails in one of three ways, and up to three of a supervisor crash, a card
that refuses the change and a cut (2,995 states).

- **A theme that works stays, one that fails is gone at the next start,** and a menu comes back each time. When a crash or a cut comes between
  the failure and the change, the theme fails once more at the next start and goes then.
- **Two faults, both found by reading and both now found by the model:** a supervisor that came back during a game chosen early dropped
  a theme that worked (1e8372f8), and so did START PICTURE chosen in the first menu after a start: the menu left no action for it, so it did
  nothing at all, with any theme (46543cc0, also in build 20).

Assumed: only a crash or no picture ends the start's menu without an action. A pad that vanishes and does not come back within the menu's own
tries ends it too and counts as a crash. A menu that hangs with its picture up is not seen by anybody: L2+R2.

### Another menu without a restart

In no build yet. `switch.blood`: the new menu comes up at once and the start is written behind it. It may stop, the card may refuse twice, a game or
another menu may be chosen, the power may be cut. A game starts beside the write, which may then be put off and made again (6,725 states).

- **The menu on the screen and the next start agree** once nothing is being written, and a menu that works is never taken away. Where the way back
  itself can't be written, they differ until the next choice.
- Four orders broke this, each with a menu that stops and a write that did not get through. All are repaired in the code, and a planted
  mistake for each is found: the menu just brought back was blamed (`names_it`), an older write that was put off came over a newer choice
  (`newer_wins`), the start was given the menu before both (`same_back`), or later the one that had stopped (`knows_ours`).
- A picture behind the built-in menu changes the same way. It is read, not in the model.

### The reader ahead

On in the current recipe. `bird-ahead` opens both partitions beside
`/init`, which stops it. `ahead.blood` covers all orders in 32 states.
The claim and close rules come from Linux 7.0.11's `block/`.

With `early_ahead_events=1` the two opens can wait on one watch of
`/dev`. The reader can have the first partition open while waiting
for the second, still without claiming a device or publishing a mark.
This time belongs to `Starts`. Both opens completing leads to `Opens`.
An error or a timeout leads to `GivesUp` with the descriptors closed.
The shell can stop and reap the reader before either. The simulated
clock in [wait-tf1.c](../../kernel/rocknix/tests/wait-tf1.c) checks
the order of arrival, a partition that appears before the subscription
and a single deadline for both.

The optional reader changes which reads it asks for after the mark.
It can limit release hints to the chosen folder and remember the
neighboring folders on the first pass. It neither publishes a second
mark nor hands a file to the checker. A missing hint still means an
ordinary read by the consumer. These options change none of the orders
in the model.

- **No mount is ever refused**, as the reader makes its mark only after both block sizes are set, and `check_disks` ends one without a mark.
- **Card mode and the first start's filling of the card find it gone**, and a repair of BIRD is written before the mount.
- Each of these needs its own stop, and needs `wait` after `kill`: without any one of them the model finds the fault.
- Left out: a card that never answers. The reader waits only for reads that `/init` needs as well.

### RetroArch's views, now that applications do not wait for them

- **It cannot run before the views are there.** `bird-run` waits until `bird-mounts` has ended. If `bird-mounts`
  *failed*, the launch goes ahead without the views and is expected to end back in the menu.
- **A game `bird-run` declines and `run-content.sh` starts has no such wait.** It is safe only because it starts
  PipeWire, and PipeWire starts after `bird-mounts`. Take that `after` entry away and the model finds the script's game
  reading views that are not there. The entry now carries correctness: keep it, or give the script a wait of its own.
- **The small player** ([apps/player](../../apps/player/README.md), off) starts without PipeWire, so only `bird-run`'s own wait keeps it
  from starting before the views. That holds, and without that wait the model finds it.
  The same wait keeps RetroArch when it starts beside the sound server (`sound_late`, off).
- **It does not wait for ever.** A hung `bird-mounts` gives 30 s, then a message and the menu, for every RetroArch game
  (worst case 60 s with a contract that is just as slow). The script's path blocks in `systemctl start pipewire` instead,
  for up to 90 s (read from the code).
- **Power off during the wait is not held up and starts nothing.** The wait ends on the TERM that stopping `essway` sends.

### The supervisor's restart

A crash, with a power off and the early menu at any moment (up to two crashes), and emergency recovery's
`systemctl restart essway`: **never two supervisors, never two menus, none started during a power off.** The restart
command now waits for the old supervisor to end. **It does restart for ever:** the pause grows from 1 to 30 s, back to
1 s after a minute of running, and there is no count and no message. In a pause there is no menu. A held power button
still switches off, because `bird-fixed-controls` is a service of its own and asks PID 1 (read from the code, not in the
model).

### The card pulled while it switches off

The light goes out at the press, and a person may pull the card while saves are still written. At any moment before the menu would be back, with a power off that goes through or is refused:
**the handheld ends off, or the menu goes on with its card in** (71 states). It needs all four rules: somebody looks after the card from the press on, looks again once all programs are ended,
the menu waits as long as the last look, and 0.3 s pass between the disk's end and the power off. Assumed: Linux notices a pulled card within the last look's 3 s. When a save is refused with the card
already pulled, the menu shows for a moment before the handheld goes off.

### Swapping the second card

Up to three cards one after another, pulled at any moment, with one game chosen meanwhile.
The model uses the card identity and partition list after decoding. Escaping a
name in the JSON file leaves the comparison in `bird-second-card.py` unchanged.

- **Nobody waits for ever, and the menu ends up with the card that is in** (111,798 states). This does not explain the
  emulator run of 2026-12-24 that stood still after a swap: there even the test's own script, which waits for none of
  them, printed nothing. The kernel, the card drivers and the emulator are not in the model.
- **Two faults it found are fixed in 375e170b**, and the model holds with the fixes and finds the faults without them. A
  card looked at before the kernel had read its partitions stayed "unreadable" until it was taken out. A read that never
  came back kept a chosen game, and the menu behind it, waiting for ever: a launch now gives up after 20 s.

### Other things the old order might have carried

- Read-ahead: `bird-warm` and `bird-readahead` keep their entries. `bird-coldplug` and `bird-readahead` may now run
  beside `bird-mounts`: card contention, a matter of time only, not modeled.
- Sound: an app with sound waits 3 s for PipeWire, and that window now covers the rest of `bird-mounts` too. A card
  slow enough to matter is the only case.
- `bird-usb-hosts` loads the USB host drivers after the application job. `bird-dev watch` is listening long before, and
  also looks for a device already there when it starts, so a pad plugged in at start is not missed (read from the code).
- Not checked: whether a ROCKNIX autostart script, run by the full fallback, writes into `/tmp/joypads` before its
  view is mounted.

### Further overlaps

| Change | Verdict | What it needs |
| --- | --- | --- |
| PipeWire starts when applications are ready | Safe | Keep it after `bird-mounts` too, for the script's game |
| Native startup | A refusal leaves nothing mounted. Menu clicks wait for the release check. The menu gets storage after the check and mounts | Join before the undo. Keep the click program out of the data worker |

### When one thing goes wrong

| Fault | What a person gets |
| --- | --- |
| `essway` hangs or cannot be killed | No game starts and the menu cannot switch off |
| `rocknix-automount` hangs or cannot be killed | The same, because `essway` waits for it |
| `bird-mounts` hangs | RetroArch games end in the message after 30 s; other games and apps with sound wait for PipeWire, which never starts |
| `bird-mounts` or `bird-dev` fails | The table lets a game start anyway, without the views or the device records |
| `rocknix-automount` fails | The supervisor and a game start without storage; the launch is expected to end back in the menu (not modeled) |
| `bird-readahead` hangs | Games start. The Wi-Fi, Bluetooth and crash-log drivers load after its time limit |
| PipeWire hangs before it is ready | After 10 s it is counted as up and a game starts on it |

Only the DATA mount and read requests overlap the release check. Binding SYSTEM and mounting writable storage must wait
for both. The model also detects the removed ordering that opened the images before verification. It models the final
timeout separately from arrival time. If the menu misses the native wait and the recovery script's 500 ms wait,
the menu is ended and a game chosen before storage is forgotten. Found by reading, not in the model: choosing Power off
or another row under Power before storage ends the menu first, so `root-ready` always waits its full 500 ms.

Left as they are, and agreed: a hang of `essway` or `rocknix-automount`, a failed `bird-mounts` or `bird-dev`, a hung PipeWire.

### Which `after` entries are needed for correctness

Needed: `bird-dev-watch` after `bird-dev`, PipeWire after `bird-dev` and after `bird-mounts` (the script's game),
`rocknix-automount` after `userconfig`, `powerstate` and `essway` after `rocknix-automount`, the application job after
`bird-dev`. The others are covered by another order, order a service that counts as up at once (no time cost), or are
there to keep quiet until a game can start.

## Not modeled

`bird-click` (menu clicks on): PipeWire is up without it and only opens the codec once it has ended, at the latest 8 s after its
copy from BIRD is done, or at once when the menu leaves for a game. Until then a client plays on the dummy output, as it does behind the `aplay` job.

Time, processor and card contention. The kernel's late archive. Shell internals (`supervisor.sh`, `bird-ready`, the mount
scripts are single steps). More than one press. Cards with their own files that
send `bird-ready` to the full scripts. What the power button does before it asks PID 1, and
the 30 s limit for a stuck card.
