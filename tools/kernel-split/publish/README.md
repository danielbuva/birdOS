# Can one core bring in new kernel code without calling the others?

The [kernel split](../../../docs/KERNEL_SPLIT.md#the-changed-design) needs that, and an emulator can't answer it, because it has no caches.
`bird_publish.ko` asks it in a running system. It uses four pages of its own and never stays loaded. `stop_machine()` gathers all
cores with their interrupts off, for a few milliseconds at a time and a second at most.

Build it like [birdjump](../../../kernel/uboot-fast/jump/README.md) against the unit's kernel (config and `Module.symvers`):
`make -C LINUX ARCH=arm64 M=$PWD/tools/kernel-split/publish modules`. Then on A, best in the early start of a trial from memory, with nothing mounted and
the hardware watchdog armed, so that a freeze only restarts it. There 20 loads of 50,000 rounds in place of the last line, each well under 16 seconds:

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
- **FAIL**: old code ran, or a core could still write what another could run. Then the kernel split stops for good.
- **A control that finds nothing** means that the test can't see that fault on this chip, and PASS says less.

In the early start of a trial it has to run before the start arms its own 30 s limit for storage, because that one ends in power off, not in a restart.

**Emulator, 2026-12-24, four real threads:** 10,000 and 20,000 rounds PASS, 720,000 calls, a third to half of the first ones into missing code. A
planted old function (9 calls) and planted writable pages (300 of 300) were found. The controls find nothing there, because it
has no caches. Don't run it with `-icount`: one thread then plays all cores and nearly nothing meets. **Not run on a unit yet.**
