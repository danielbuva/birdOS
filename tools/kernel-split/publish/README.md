# Can one core bring in new kernel code without calling the others?

The [kernel split](../../../docs/KERNEL_SPLIT.md#the-changed-design) needs that, and an emulator can't answer it, because it has no caches.
`bird_publish.ko` asks it in a running system. It brings in 64 KiB at once with the contiguous bit, as the split does, in pages of its own, and never stays loaded. `stop_machine()` gathers all
cores with their interrupts off, for a few milliseconds at a time and a second at most.

Build it like [birdjump](../../../kernel/uboot-fast/jump/README.md) against the unit's kernel (config and `Module.symvers`):
`make -C LINUX ARCH=arm64 M=$PWD/tools/kernel-split/publish modules`. Then on A, best in the early start of a trial from memory, with nothing mounted and
the hardware watchdog armed, so that a freeze only restarts it. There 40 loads of 25,000 rounds in place of the last line, each well under 16 seconds:

```sh
insmod bird_publish.ko rounds=10000             # must say PASS
insmod bird_publish.ko rounds=10000 control=1   # no cache work: old code should show up
insmod bird_publish.ko rounds=10000 control=2   # no translation work: writes should get through
insmod bird_publish.ko rounds=1000000           # the real run, only after the three above
dmesg | grep bird_publish
```

Each ends with "Operation canceled" and prints one line of counts and a verdict:

- **PASS**: no old code, no write through, no other fault, and enough calls came while the code was missing and when it was just there.
- **TOO FEW** came at the right time: the run says nothing.
- **FAIL**: old code ran, or a core could still write what another could run. Run it once more with `single=1`. If that passes, the split drops the
  contiguous bit, otherwise it stops for good.
- **A control that finds nothing** means that the test can't see that fault on this chip, and PASS says less.

In the early start of a trial it has to run before the start arms its own 30 s limit for storage, because that one ends in power off, not in a restart.

**On A, 2026-12-24:** PASS in 41 of 41 loads (one of 10,000 rounds, 40 of 25,000). 24.2 million calls, 2.28 million of them into missing code, 747,000 came first
and found it ready. No old code, no other fault. `control=1` ran old code 8,255 times, so the test sees that fault on this chip.

**That run said nothing about stray writes.** `control=2` found none, because only the publishing core had ever used the writable
translation, so no other core could still hold it. Now every visitor reads through it before the code comes. In the emulator
`control=2` then counts 2,979 writes in 3,000 tries, and an ordinary run none. **On A, 2026-12-25, this version:** PASS in 11 loads,
260,000 rounds, 6.24 million calls, 584,767 into missing code, 195,233 came first and found it ready. No old code, no write through, no other fault, and `control=2` counted
30,000 writes, so the test sees them on this chip. For the split a missed one would be a lost
protection, not wrong code: nothing writes to late code after it is published.

**Emulator, four real threads:** 3,000 rounds PASS with and without the contiguous bit, 72,000 calls, a fifth to over a third of the first ones into missing code. A
planted old function (2 calls) and planted writable pages (90 of 90) were found. `control=1` finds nothing there, because it
has no caches. Don't run it with `-icount`: one thread then plays all cores and nearly nothing meets.
