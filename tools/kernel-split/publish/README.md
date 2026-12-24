# Can one core bring in new kernel code without calling the others?

The [kernel split](../../../docs/KERNEL_SPLIT.md#the-changed-design) needs that, and an emulator can't answer it, because it has no caches.
`bird_publish.ko` asks it in a running system. It uses four pages of its own, interrupts are off for at most a second at a time, and
it never stays loaded.

Build it like [birdjump](../../../kernel/uboot-fast/jump/README.md) against the unit's kernel (config and `Module.symvers`):
`make -C LINUX ARCH=arm64 M=$PWD/tools/kernel-split/publish modules`. Then on A, idle in the menu:

```sh
insmod bird_publish.ko rounds=10000             # must say PASS
insmod bird_publish.ko rounds=10000 control=1   # no cache work: old code should show up
insmod bird_publish.ko rounds=10000 control=2   # no translation work: writes should get through
insmod bird_publish.ko rounds=1000000           # the real run, only after the three above
dmesg | grep bird_publish -A1
```

Each ends with "Operation canceled". If a control finds nothing, the test can't see that fault, and PASS says less.
Emulator, 2026-12-24: 2,000 rounds, 48,000 calls from three cores, 5,982 of them into missing code, PASS. The controls find nothing there, as expected.
**Not run on a unit yet.**
