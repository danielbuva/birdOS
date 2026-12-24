# Start order model

Every order of events at start, searched by the [Blood](https://github.com/anomalyco/blood) model checker: can a step use
something before it is there, can a press or a power off be left waiting for ever, and which further overlaps would be safe.
A side check like [kernel-split/model](../kernel-split/model): no birdOS build or test depends on it, and nothing in Blood ships.

| File | What it is |
| --- | --- |
| `gen.py` | Writes `table.blood` from `bird-init.h` and `test-bird-init.py`. `gen.py --check` fails when the table or a hand-copied piece of code changed |
| `pid1.blood` | PID 1's schedule, the services, a chosen game or app, power off, faults |
| `early.blood` | Before PID 1: the two-lines start (off today) and the menu's storage hand-over |
| `*_tests.blood`, `run.blood` | The checks, and the planted mistakes that must be found |

```sh
python3 gen.py --check
blood test --show-output --timeout=1500      # Blood 0.0.21, about 30 s
```

## Result (2026-12-24, on a computer, table of 9d965a4b)

"All orders" means every interleaving of the model was visited. It says nothing about time.

**As the table is, nothing is used before it is there**, apart from the gap the host test already lists: an application can
start before seatd's socket. The same holds for a game chosen in the first moments. With no fault a press is answered, a chosen
power off happens and the supervisor takes the menu over (all orders, the start and one press and one power off).
With any two of fail, hang, die or unkillable, still nothing starts early (safety only). The whole table without the
on-demand services, no faults: 14.8 million states, safety only.

Planted mistakes that are found: a game that does not wait for a contract, PipeWire or the application job not waiting for
`bird-dev`, the folder check not waiting for first boot, the two-lines undo not waiting for the data line.

### Further overlaps

| Change | Verdict | What it needs |
| --- | --- | --- |
| RetroArch's six views leave the application job's line | Safe, but only because a game waits for PipeWire and PipeWire waits for `bird-mounts` | Keep that order, or make the launch wait for the views |
| PipeWire starts when applications are ready | Safe by order | Not together with the line above unless the launch waits for the views |
| `bird-ready` compares beside `bird-mounts` | Safe | Wait for `bird-mounts` to have ended, not to have succeeded, before announcing |
| `bird-readahead` before `bird-coldplug` | Safe for games | A readahead that hangs would then hold back the Wi-Fi, Bluetooth and crash-log drivers. Give it a time limit |
| Two lines | Safe: nothing is handed over before check and mounts, a refusal leaves nothing mounted | Keep the join before the undo |

### When one thing goes wrong

| Fault | What a person gets |
| --- | --- |
| Any process that cannot be killed (a card that stopped answering) | Power off never finishes: `finish_shutdown` waits without a limit |
| `essway` (the supervisor) dies or hangs | The menu is never taken over: no game starts, no power off. It has no restart |
| `rocknix-automount` fails, hangs | The same, because `essway` requires it. No message |
| `bird-mounts` or `bird-dev` fails | The table lets a game start anyway, without the views or the device records |
| PipeWire hangs before it is ready | After 10 s it is counted as up and a game starts on it |

Found beside the two lines, in today's start too: if the card is slow and the menu does not answer `root-ready` within 500 ms,
the menu is ended and a game chosen before storage is forgotten. Found by reading, not in the model: choosing Power off
or another row under Power before storage ends the menu first, so `root-ready` always waits its full 500 ms.

Judged against the code on 2026-12-24. The first two and a failing `rocknix-automount` are fixed on `main`, in no build
yet ([what changed](../../docs/SUPERVISOR.md)). **The model has not been run on the new code, so `gen.py --check`
fails until it is.** Left as they are:

- `essway` or `rocknix-automount` hanging. Both hang when the card does, and then a second try would hang too.
- `bird-mounts` failing: RetroArch finds no core, ends, and the menu comes back. `bird-dev` failing: a game may
  start without its buttons. A block would only take away the games that still work.
- PipeWire hanging: a game without sound is better than no game.

### Which `after` entries are needed for correctness

Needed: `bird-dev-watch` after `bird-dev`, PipeWire after `bird-dev`, `rocknix-automount` after `userconfig`, `powerstate` and
`essway` after `rocknix-automount`, the application job after `bird-dev` (and `bird-mounts` through PipeWire, above).
The others are covered by another order, order a service that counts as up at once (no time cost), or are there to keep
quiet until a game can start.

## Not modelled

Time, processor and card contention. The kernel's late archive. Shell internals (`supervisor.sh`, `bird-ready`, the mount
scripts are single steps). On-demand services (Bluetooth, network). More than one press. Cards with their own files that
send `bird-ready` to the full scripts. The second card: it is on its branch, not on `main`; model it when it lands.
