# The loader wakes the panel

**Every build's `START` does it ([bird-boot](../../bird-boot/README.md)). The U-Boot item `panel-wake` is in no
loader. It passes a start of the whole U-Boot and Linux on the [emulated board](../../../tools/cloud/README.md#boot-order-guest).**

The panel needs 120 ms between its wake and a clean picture. START begins the
reset while it reads the kernel. Linux waits for whatever remains of those
120 ms when it prepares the display.

| File | What |
| --- | --- |
| `bird-panel.c`, `.h` | The sequence. Never waits for a delay, sends all commands in one call. Refuses a panel file it does not know. Names the panel from the device tree and marks the tree |
| `bird-panel-hook.c`, `bird_panel_hook.h` | U-Boot: pins, counter and the three calls |
| `panel-files.h`, `panel-rg35xxsp.h` | ROCKNIX's two RG34XX-SP files and the separate RG35XX SP v2 file, written by `files.py` |
| `../jump/patches/panel-wake.patch` | Where U-Boot calls it. Build item `panel-wake`, applied last |
| `test-panel.c`, `test-panel.sh` | Host test against a model of the panel's side of the bus. Runs as `test-uboot-panel.sh` |

What happens: the device tree is read before the kernel, because it names the
panel. The commands go out in one go, inside the card driver's own wait for its
transfer or between two pieces that are unpacked. Before the jump the RG34XX-SP panel is asked for its power mode. Only if it
says "awake" does its node get `bird,awake-ms` and its supply
`regulator-boot-on`, and
[h700-panel-early.patch](../../../tools/system/h700-panel-early.patch) then
skips the reset. In every other case the tree is untouched and Linux does all of
it as today. An old kernel ignores the marks. The bench switch is the last digit
of `bird-panel-wake=1` in the binary, and `/chosen/bird,boot-panel` reports
state, start, wake and mark ticks, ticks spent and calls.

**RG35XX SP v2.** Only its START accepts this tree and command file. Reset
stays low for 1 ms after power comes on. START allows 120 ms from reset
release to the first command and polls once more at the jump.

When reset is released and commands are still pending, START leaves the
supply on and records whole milliseconds since release in `bird,reset-ms`.
The [SP driver](../../../tools/system/h700-panel-rg35xxsp.patch) counts that
age and Linux time toward a 50 ms wait. Its worker sends the commands and
sleep-out. On this first path only, display-on follows at least 40 ms after
sleep-out and the backlight waits another 20 ms. The SP's early menu sets
brightness and leaves unblanking to DRM. The kernel's “light ready” mark
records when the driver has finished waiting. It cannot measure light.

If commands came due in START, it sends them all and leaves only
`bird,awake-ms` on the panel. Power mode reads as zero, so START counts
from the end of the sleep-out write. This path retains the firmware waits
of 120 ms before display-on and another 120 ms before light. Either age
can be zero. A failed handoff or a later power cycle takes the full reset
and firmware timings. Older kernels ignore the reset age and reset too.

Host model: 1.5 ms of work for the original panel and 3.5 for the revised one. The
card's controller goes on by itself meanwhile, and the kernel's second half is another core's.

**In one go since 2026-12-27.** Until then each call sent one command. On C with build 26 the
sequence began 62.4 ms after the reset, the wake went out at 93.3, and the 3,173 calls took 5.0 ms (M, one start): bird-boot
calls every 0.2 ms while it unpacks, and there are 145 commands. Now they leave
together, each pin's direction is set once instead of at every level, and a START that knows only
kernels in two halves begins as soon as it has the device tree. The wake then goes out at about 72 ms (E).
The panel's 120 ms end at about 192 instead of 213. Not on a handheld yet.

Compiled into U-Boot 2026.01 with every item of the current loader (Ubuntu GCC,
4.3 KB larger, first stage unchanged). On the emulated board, with both
panels, Linux takes the panel over awake and without a reset. It gets the same
commands as from Linux. With an old kernel, the bench switch off or safe mode,
Linux wakes it as today. The [card replay](../../rocknix/tests/test-uboot-mmc.py)
passes all 35 cases with a 130 us step at every poll. Not checked: the pinned
toolchain and any handheld.
