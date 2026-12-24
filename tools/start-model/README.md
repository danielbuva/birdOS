# Start order model

Every order of events at start, searched by the [Blood](https://github.com/anomalyco/blood) model checker: can a step use
something before it is there, can a press or a power off be left waiting for ever, and which further overlaps would be safe.
A side check like [kernel-split/model](../kernel-split/model): no birdOS build or test depends on it, and nothing in Blood ships.

| File | What it is |
| --- | --- |
| `gen.py` | Writes `table.blood` from `bird-init.h` and `test-bird-init.py`. `gen.py --check` fails when the table or a hand-copied piece of code changed |
| `pid1.blood` | PID 1's schedule, the services, a chosen game or app, power off, faults |
| `early.blood` | Before PID 1: the two-lines start (off today) and the menu's storage hand-over |
| `restart.blood` | The supervisor ending and starting again: a crash, emergency recovery's restart, a power off, the early menu |
| `cards.blood` | A card going in and out of the second slot: the kernel's report, `bird-dev watch`, PID 1's restart, `bird-second-card.py`, the index, a game chosen meanwhile |
| `*_tests.blood`, `run.blood` | The checks, and the planted mistakes that must be found |

```sh
python3 gen.py --check
blood test --show-output --timeout=1500      # Blood 0.0.21, under a minute
```

## Result (2026-12-24, on a computer, build 19's start on `main` with d5d84235)

"All orders" means every interleaving of the model was visited. It says nothing about time.

**As the table is, nothing is used before it is there**, apart from the gap the host test already lists: an application can
start before seatd's socket. With no fault a press is answered, a chosen power off happens and the supervisor takes the
menu over (all orders, the start and one press and one power off). With any two of fail, hang, die or unkillable, still
nothing starts early (safety only). One supervisor that dies, or a failed storage check, still leaves a press answered,
power off working and the menu served. The whole table without the on-demand services, no faults, is too large for one
search now, so it is two: every service with a power off (12.9 million states), and a press with everything a game can
wait for (1.1 million; the script's game and what runs after applications left out). Safety only.

Planted mistakes that are found: a game that does not wait for a contract or for RetroArch's views, PipeWire or the
application job not waiting for `bird-dev`, the folder check not waiting for first boot, the two-lines undo not waiting
for the data line, a power off that waits without a limit, a restarted supervisor that does not adopt the early menu,
the old `systemctl restart`.

### RetroArch's views, now that applications do not wait for them

- **It cannot run before the views are there.** `bird-run` waits until `bird-mounts` has ended. If `bird-mounts`
  *failed*, the launch goes ahead without the views and is expected to end back in the menu.
- **A game `bird-run` declines and `run-content.sh` starts has no such wait.** It is safe only because it starts
  PipeWire, and PipeWire starts after `bird-mounts`. Take that `after` entry away and the model finds the script's game
  reading views that are not there. The entry now carries correctness: keep it, or give the script a wait of its own.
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

### Swapping the second card

Up to three cards one after another, pulled at any moment, with one game chosen meanwhile.

- **Nobody waits for ever.** `bird-dev`, PID 1, the service, the index and the launch can't end up waiting for each other
  (93,202 states). This does not explain the emulator run of 2026-12-24 that stood still after a swap: there even the test's own script,
  which waits for none of them, printed nothing. The kernel, the card drivers and the emulator are not in the model.
- **A card can stay "unreadable" until it is taken out again (open).** The kernel shows a disk before it has read its partition
  table and reports it after. A run that looks in between, started by the pull just before or by a chosen game, finds no
  partitions and writes that down. The report starts it again, but it is the same card, so it does nothing. Shown with the
  real `Slot` code and a stand-in for the kernel, never seen on a unit. Cure, proved in the model: also write down the
  partitions, and look again when they differ.
- **If a read of the card never comes back**, the stopped run keeps `second-card.lock`, and a game of the second card chosen then
  waits without a limit (`second_ready()` in `bird-owner.h`), with the menu behind it. The kernel ends the reads of a
  pulled card, so this needs a card that hangs while it is in.

### Other things the old order might have carried

- Read-ahead: `bird-warm` and `bird-readahead` keep their entries. `bird-coldplug` and `bird-readahead` may now run
  beside `bird-mounts`: card contention, a matter of time only, not modelled.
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
| Two lines | Safe: nothing is handed over before check and mounts, a refusal leaves nothing mounted | Keep the join before the undo |

### When one thing goes wrong

| Fault | What a person gets |
| --- | --- |
| `essway` hangs or cannot be killed | No game starts and the menu cannot switch off |
| `rocknix-automount` hangs or cannot be killed | The same, because `essway` waits for it |
| `bird-mounts` hangs | RetroArch games end in the message after 30 s; other games and apps with sound wait for PipeWire, which never starts |
| `bird-mounts` or `bird-dev` fails | The table lets a game start anyway, without the views or the device records |
| `rocknix-automount` fails | The supervisor and a game start without storage; the launch is expected to end back in the menu (not modelled) |
| `bird-readahead` hangs (it runs before `bird-coldplug` since bd248bd3) | Games start. The Wi-Fi, Bluetooth and crash-log drivers never load: it has no time limit |
| PipeWire hangs before it is ready | After 10 s it is counted as up and a game starts on it |

Found beside the two lines, in today's start too: if the card is slow and the menu does not answer `root-ready` within 500 ms,
the menu is ended and a game chosen before storage is forgotten. Found by reading, not in the model: choosing Power off
or another row under Power before storage ends the menu first, so `root-ready` always waits its full 500 ms.

Left as they are, and agreed: a hang of `essway` or `rocknix-automount`, a failed `bird-mounts` or `bird-dev`, a hung PipeWire.

### Which `after` entries are needed for correctness

Needed: `bird-dev-watch` after `bird-dev`, PipeWire after `bird-dev` and after `bird-mounts` (the script's game),
`rocknix-automount` after `userconfig`, `powerstate` and `essway` after `rocknix-automount`, the application job after
`bird-dev`. The others are covered by another order, order a service that counts as up at once (no time cost), or are
there to keep quiet until a game can start.

## Not modelled

Time, processor and card contention. The kernel's late archive. Shell internals (`supervisor.sh`, `bird-ready`, the mount
scripts are single steps). On-demand services (Bluetooth, network). More than one press. Cards with their own files that
send `bird-ready` to the full scripts. The power button's own path and the 30 s limit for a stuck card.
