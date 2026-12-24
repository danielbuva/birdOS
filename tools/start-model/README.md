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
| `*_tests.blood`, `run.blood` | The checks, and the planted mistakes that must be found |

```sh
python3 gen.py --check
blood test --show-output --timeout=1500      # Blood 0.0.21, under a minute
```

## Result (2026-12-24, on a computer, `main` with 8ff352fe)

"All orders" means every interleaving of the model was visited. It says nothing about time.

**As the table is, nothing is used before it is there**, apart from the gap the host test already lists: an application can
start before seatd's socket. The same holds for a game chosen in the first moments. With no fault a press is answered, a chosen
power off happens and the supervisor takes the menu over (all orders, the start and one press and one power off).
With any two of fail, hang, die or unkillable, still nothing starts early (safety only). One supervisor that dies, or a
failed storage check, still leaves a press answered, power off working and the menu served. The whole table without the
on-demand services, no faults: 14.8 million states, safety only.

Planted mistakes that are found: a game that does not wait for a contract, PipeWire or the application job not waiting for
`bird-dev`, the folder check not waiting for first boot, the two-lines undo not waiting for the data line, a power off
that waits without a limit, a restarted supervisor that does not adopt the early menu.

### Further overlaps

| Change | Verdict | What it needs |
| --- | --- | --- |
| RetroArch's six views leave the application job's line | Safe, but only because a game waits for PipeWire and PipeWire waits for `bird-mounts` | Keep that order, or make the launch wait for the views |
| PipeWire starts when applications are ready | Safe by order | Not together with the line above unless the launch waits for the views |
| `bird-ready` compares beside `bird-mounts` | Safe | Wait for `bird-mounts` to have ended, not to have succeeded, before announcing |
| `bird-readahead` before `bird-coldplug` | Safe for games | A readahead that hangs would then hold back the Wi-Fi, Bluetooth and crash-log drivers. Give it a time limit |
| Two lines | Safe: nothing is handed over before check and mounts, a refusal leaves nothing mounted | Keep the join before the undo |

### The supervisor's restart

A crash, with a power off and the early menu at any moment (up to two crashes): **never two supervisors, never two menus,
none started during a power off.** bird-init kills the whole cgroup before it starts the next one, waits for
`bird-scope recover`, and a power off cancels a pending start. **It does restart for ever:** there is no count, so a
supervisor that dies each time it starts comes back every second with no message (read from the code; before 8ff352fe
the menu froze instead). The menu's three-crashes count lives in the supervisor and starts again with it.

**`systemctl restart essway` starts a second supervisor beside the first** (open on `main`, also before 8ff352fe).
`bird-emergency-recover.sh` uses it. `control()` marks the service waiting while the old process still runs, `schedule()`
starts another at once, and bird-init forgets the old one, so nothing kills it. Seen with the real `bird-init.c` on a
computer: with a program under the old supervisor that ignores TERM, both were still running 3 s later. During a power
off the same command can start a supervisor. The second card's branch already has the fix in `control()` (stop, then
start when it has ended): the same trial there ran one at a time, and the model of it holds. Take that part to `main`.

### When one thing goes wrong

| Fault | What a person gets |
| --- | --- |
| `essway` hangs or cannot be killed | No game starts and the menu cannot switch off |
| `rocknix-automount` hangs or cannot be killed | The same, because `essway` waits for it |
| `bird-mounts` or `bird-dev` fails | The table lets a game start anyway, without the views or the device records |
| `rocknix-automount` fails | The supervisor and a game start without storage; the launch is expected to end back in the menu (not modelled) |
| PipeWire hangs before it is ready | After 10 s it is counted as up and a game starts on it |

Found beside the two lines, in today's start too: if the card is slow and the menu does not answer `root-ready` within 500 ms,
the menu is ended and a game chosen before storage is forgotten. Found by reading, not in the model: choosing Power off
or another row under Power before storage ends the menu first, so `root-ready` always waits its full 500 ms.

The other findings of the first run (a stuck process holding up power off, a supervisor that never came back, a failed
storage check with no menu) are fixed on `main`, in no build yet ([what changed](../../docs/SUPERVISOR.md)). Left as they
are, and agreed: a hang of `essway` or `rocknix-automount`, a failed `bird-mounts` or `bird-dev`, a hung PipeWire.

### Which `after` entries are needed for correctness

Needed: `bird-dev-watch` after `bird-dev`, PipeWire after `bird-dev`, `rocknix-automount` after `userconfig`, `powerstate` and
`essway` after `rocknix-automount`, the application job after `bird-dev` (and `bird-mounts` through PipeWire, above).
The others are covered by another order, order a service that counts as up at once (no time cost), or are there to keep
quiet until a game can start.

## Not modelled

Time, processor and card contention. The kernel's late archive. Shell internals (`supervisor.sh`, `bird-ready`, the mount
scripts are single steps). On-demand services (Bluetooth, network). More than one press. Cards with their own files that
send `bird-ready` to the full scripts. The second card: it is on its branch, not on `main`; model it when it lands.
