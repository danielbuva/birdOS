# Why the sound breaks off, and clicks

Readers for a handheld in development. They read only; the registers through `/dev/mem`. Measured on C with
build 17 on 2026-12-24.

**Breaks in play.** The queue never ran empty: about 480 frames was its lowest point, refills came every 9 to 13 ms,
and there were 1 to 4 breaks in four minutes. `sun6i_get_chan_size` reads the descriptor address and then the
remaining count. At a period's end the count is back at 8192 for up to 0.46 us before the address moves, so the
position comes out one period (1024 frames) too far back. ALSA takes that for a full turn of the buffer and stops the
stream as an underrun. Neither a fixed clock nor pinned threads prevents it. Reading the address again after the count,
as mainline c90b6973daa3 does, gave 0 wrong answers in 5628 periods; the present code gave 953 in 1876. "Full count,
new address" is the normal state at a period's start, so a full count must not be read as finished.

| File | What it does |
| --- | --- |
| `dryrec.c`, `dry.py` | Looks at the stream every 2 ms at FIFO 90 and keeps what surrounded each break: queue, positions, who ran |
| `dmatrace.c`, `dmasim.py` | Records both registers around each period end, then tries reading rules on the recording |
| `dmarule.c` | Counts wrong answers of a rule on the live registers |
| `pop.py`, `tail.py` | Clicks at start and exit: order of amplifier, mute and stream, and the end of the wave from the monitor |

Reading the stream's status asks for the position too, so `dryrec` can set off a break itself. The kernel with the fix
has not been tried on a handheld yet.
