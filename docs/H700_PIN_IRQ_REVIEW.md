# Row 5: pin IRQs at acquisition (guest + host, experimental)

Board [row 5](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8014383928),
current normal source preparation main `405aaa2`, locked Linux 7.0.11
and vendor archive verified. Rootless GCC 14.2.0/ld 2.44, normal resolved
config SHA `2d1856bd14dddc3dbf000c1911b2e9c270b15047b2c325abba235a595f9beb2e`.
Same toolchain and config; exact normal two DTBs and overlay-applied hashes.
QEMU 8.2.2 archive SHA
`847346c1b82c1a54b2c38f6edbd85549edeb17430b7d4d3da12620e2962bc4f3`
matches previously signature-verified archive; existing H700 patch only,
zero fuzz. No physical device or production change.

## Candidate (unselected)

[Patch](../tools/system/h700-pinctrl-lazy-irq-review.patch) changes only
the Sunxi driver's IRQ registration in the disposable H700 kernel.
The upstream IRQ domain's normal .map callback initializes the same
lock classes, edge handler/chip and driver data used by the former
eager loop. Direct OF interrupt translations retain their existing
mapping path. GPIO acquisition maps IRQ-capable requested pins beside
the existing pinctrl request; a failed map frees the generic request
and returns an error. This conservatively retains some mappings for
GPIO outputs, not just active IRQ consumers. It does **not** allocate
in the chained interrupt handler or non-sleeping gpio_to_irq lookup.
This is important: Linux's GPIO consumer contract does not allow
sleeping in gpio_to_irq; irq_create_mapping uses a mutex. Keep the
lookup and existing IRQ type/mask/unmask/wake callbacks.

GPIO publication precedes creation of the domain. For an IRQ-capable
request before domain readiness, return deferred-probe status rather
than accidentally use another domain. No GPIO hogs in the current H700
and H616 DT inputs; this early acquisition behavior is deliberately
not asserted for unrelated boards. The chained handler acknowledges
only an unmapped pending bit if normal domain dispatch cannot resolve
it, using the same W1C status register; ordinary mapped interrupts
still take the normal dispatch. Startup clears and masks still precede
parent chained registration. No hardware IRQ delivery proof.

## Actual matched probe guests

Control Image SHA
`d858a4e5d5aa57e21a114a3b57908eb4c27f8ea6361a3655ecb547349b9fe0c9`;
candidate Image SHA
`a45d9245d69032331203be75763350e954eed160530248c618bd7e5cd137e408`.
Zero-fuzz scratch application, actual driver object rebuild and full
kernel relink. No production recipe switch selected.

Run [check-pinctrl-irqs.py](../tools/cloud/check-pinctrl-irqs.py) with
the two matching final DTBs, control and candidate. It reuses the
ordinary boot-order synthetic /init and checks all reported sysfs
device maps plus named IRQ action/chip/hardware-line/type/wakeup
tuples, not Linux virtual IRQ numbers.

Both panels, 1/5/40 bus slowdowns × 3 runs × 2 images: **36/36 boot
observations**, all 23 fixed IDs and all complete device maps equal.
The final 36-observation run repeated an initial identical 36-observation inventory pass. Every pair has 73 named IRQ rows equal and all expected names present:
17 gamepad/SW buttons, volume up/down, lid, two card detects, jack
detect, AXP717 parent and both power-button nested IRQs. The input0
(power key) and input3 (lid) wake flags remain enabled; named IRQ
wakeup attributes are equal. No missing expected name. The probe
does not run later optional Wi-Fi/BT modules.

| Registered descriptors (sysfs count) | Control | Candidate |
| --- | ---: | ---: |
| Sunxi PIO IRQs | 256 | 37 |
| All reported IRQs | 341 | 122 |

219 fewer descriptors, not a measured RAM byte figure. The final
normal guest bus×5 /init median control/candidate was 1200/1107 ms
on panel 1 and 928/934 ms on panel 2; opposing directions, host/TCG
variability, no proven latency gain. The model
proves registration, not actual button transitions, card hotplug,
wake/suspend, accessories or physical timing. **Needs owner review**
and those acceptance checks; keep unselected. Do not add a production
recipe switch without the required full host suite.
