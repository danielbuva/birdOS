# Where a restart's time goes, on handheld A

Restart to the next kernel took 2.3 s on C (n=8 three times), dani's own press the same on build 21. About 0.9 s of it is C's
older loader, 0.5 s the chip's watchdog, under 0.3 s the end of the programs. The rest has no name yet.
`bird_restart.ko` writes two marks into the kernel's log and can shorten the end. Built for build 20's kernel, loaded by hand,
gone after the restart. Nothing is installed.

Order on A, each arm six restarts, the first left out. Every restart through `/flash/bird/supervisor.sh --request-reboot`:

1. `plain`: no module.
2. `marks`: `insmod bird_restart.ko`.
3. `beside`: `insmod bird_restart.ko beside=1`.
4. `soft`: `insmod bird_restart.ko beside=1 soft=1`. The watchdog already counts before the word is written, so a word that does nothing
   costs nothing.

For each restart: `asked`, the Mac's clock right before the request; `silent`, the last USB reply; `up`, the Mac's clock minus
`/proc/uptime` at a sample after the start (half the round trip taken off), so Linux's zero; the counter at Linux's zero from `bird-bench.py`'s clock
probe. Then `up - asked` is the whole way, and `up - counter - asked` is from the press to the chip's own zero.
For the arms with the module: printk at 4 and pstore kept as in docs/POWER_OFF.md, P1, but without initcall_debug, so that the serial
port costs nothing. From `console-ramoops-0`: `devices from` and `reset from` (24,000 ticks a millisecond), and `the word did nothing` if it is there.
