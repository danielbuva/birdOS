# When a core hangs in a game

If one of the processor's cores stops for good while a game runs, the handheld restarts by itself, about half a
minute later, and the [crash log](CRASH_LOG.md) says why. Without it a frozen handheld stays frozen until Power is held for ten seconds.

**Off** (`hang_guard=0` in [kernel.sh](../tools/system/kernel.sh)). Tried on the emulated board on 2026-12-27, in no build and on no handheld.

Before it nothing watched: Linux's driver stops the watchdog that the loader started, nobody opens it again, and the kernel was
built without detectors. Only a fault that the kernel notices itself led to a restart.

## What it does

| Case | After | What is left |
| --- | --- | --- |
| A core takes no interrupts any more | 12 to 24 s | Panic record: which core, what it ran |
| A core runs, but only in the kernel, and lets nothing else on | 20 to 28 s | The same, and where it is |
| All cores stand still, or the restart itself hangs | 16 s | No reason. `reset-without-notice` and the last lines of the console |

The first two are Linux's own detectors: a timer on each core every 4 s, where each core also looks at its neighbor. The third is the chip's
watchdog, which the same timers feed. [hang-guard.patch](../tools/system/hang-guard.patch) joins them in `kernel/bird-hang.c`.

## When it does not restart

- **The game still shows pictures,** more than 12 in 4 seconds. Then the game goes on, whatever hangs beside it. The kernel's log says so, and the
  restart comes only once the pictures stop. A clock or a frame rate drawn over a dead game doesn't count as pictures.
- **A program that is only slow or busy.** A game can keep all four cores at full load, ahead of everything else, for as long as it likes. What counts is that the kernel
  itself gets no turn on a core. A stuck *game* on working cores is no hang: Select + Start still leaves it.
- **The card still has to write.** The restart waits for that, 10 seconds at most, as long as a core is left to do it. A save of a few kilobytes counts too, also one the hung core made.
- **Standby, deep sleep, restarting, switching off.** It is off there.
- **The core comes back.** Then nothing happens, and the log says how it was.
- **The menu, books, films, updates.** It is on only from 10 seconds into a game until the game ends. Updates start from the menu.

What wasn't saved in the game is lost, as when Power is held today. **One case where it could surprise:** a paused game or an open in-game menu that draws nothing, while
a core hangs behind it. That is a real hang, but the person hasn't noticed it yet.

## Who switches it

| File | Written by |
| --- | --- |
| `/sys/kernel/bird_hang/game` | [bird-run.h](../tools/system/bird-run.h): 1 after 10 s in a game, 0 as soon as its process is gone. If the runner itself was killed, the one that cleans up after it writes the 0 |
| `/sys/kernel/bird_hang/asleep` | [bird-standby.c](../tools/system/bird-standby.c): 1 before the cores are parked, 0 after they are back |

A 0 counts at once, also while a core hangs: leaving a game or switching off never waits for that core. A 1 is set up in the background. A kernel without the guard has no such files, and
everything goes on as before.

## What it costs

- **The start and a game's first picture:** nothing on the way. The files are made 5 s after the kernel's start, in the background. The menu's program is unchanged. The kernel's image keeps its size, with about 8 KB more code in it.
- **In a game:** counted on the emulated board, resting: 2.6 more interrupts and 2.3 more task switches a second, and about 0.1 million instructions a second for all four cores, within the count's own spread. That is about 0.01% of one core at full clock
  (an estimate from the count). One line of memory is written for each picture.
- **In the menu:** nothing, it is off.

Not measured on a handheld.

## The menu too?

Possible, not done. It would take:

1. A 1 from the service that says the menu and applications are ready, never on the way there, and a 0 for updates, the rescue mode, power off and standby.
2. About 3 more wake-ups a second in a menu that wakes about 99 times today. Battery: too little to say without measuring.
3. Another sign of life. A menu at rest draws nothing, so the pictures can't speak for it. A core that hangs while a person still browses would restart the handheld.
4. Care for what goes on behind the menu: saves being written, downloads, an app's own job. The 10 seconds for the card cover a save, not a long copy.

## The trial on a handheld

A kernel with `hang_guard=1 hang_guard_test=1` has one more file that hangs cores on purpose: `echo "irqs 2 90" >/sys/kernel/bird_hang/test` holds core 1 for 90 s without interrupts,
`"kernel 4 90"` holds core 2 inside the kernel, `"irqs f 90"` all four (the first number is a mask in hexadecimal). Never in a build for people.

1. In a game, more than 10 s in, each of the three: it restarts, the menu comes back, and `last-restart.txt` says `kind hang` with the core, or `reset-without-notice` for all four.
2. The same hang in the menu, in standby and right after leaving a game: no restart. A hang while the game goes on with pictures: no restart, a line in the kernel's log.
3. An hour in a heavy game, standby in the middle, ten starts and exits: no restart and no line from `bird-hang`.
4. The usual counts of [play](GAMING_STACK.md) with and without: late pictures, processor time. Ten starts for the menu's time.

On the emulated board: [check-hang-guard.py](../tools/cloud/check-hang-guard.py), 22 cases, each a start with its own forced hang. The panic's record was
read back after such a restart there. The display's own call that counts pictures is not reached there: a timer stands in for it.
