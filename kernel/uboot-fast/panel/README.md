# The loader wakes the panel

**In no loader, never on a handheld. It passes a start of the whole U-Boot and
Linux on the [emulated board](../../../tools/cloud/README.md#boot-order-guest). Next steps: [boot work](../../../docs/BOOT_STAGES.md#next-boot-work).**

The panel needs 120 ms between its wake and a clean picture. This sends the
wake while the loader reads the kernel, so that Linux finds the time already
passed.

| File | What |
| --- | --- |
| `bird-panel.c`, `.h` | The sequence, one command per call, no waiting. Refuses a panel file it does not know. Names the panel from the device tree and marks the tree |
| `bird-panel-hook.c`, `bird_panel_hook.h` | U-Boot: pins, counter and the three calls |
| `panel-files.h` | ROCKNIX's two panel files, written by `files.py` |
| `../jump/patches/panel-wake.patch` | Where U-Boot calls it. Build item `panel-wake`, applied last |
| `test-panel.c`, `test-panel.sh` | Host test against a model of the panel's side of the bus. Runs as `test-uboot-panel.sh` |

What happens: the device tree is read before the kernel, because it names the
panel. Each command goes out inside the card driver's own wait for its
transfer. Before the jump the panel is asked for its power mode. Only if it
says "awake" does its node get `bird,awake-ms` and its supply
`regulator-boot-on`, and
[h700-panel-early.patch](../../../tools/system/h700-panel-early.patch) then
skips the reset. In every other case the tree is untouched and Linux does all of
it as today. An old kernel ignores the marks. The bench switch is the last digit
of `bird-panel-wake=1` in the binary, and `/chosen/bird,boot-panel` reports
state, start, wake and mark ticks, ticks spent and calls.

Host model: 1.5 ms of work for the original panel and 3.5 for the revised one,
in steps of at most 11 and 130 us. The kernel read leaves the CPU idle for more
than that, so the menu should not move. That is an expectation, not a
measurement.

Compiled into U-Boot 2026.01 with every item of the current loader (Ubuntu GCC,
4.3 KB larger, first stage unchanged). On the emulated board, with both
panels, Linux takes the panel over awake and without a reset. It gets the same
commands as from Linux. With an old kernel, the bench switch off or safe mode,
Linux wakes it as today. The [card replay](../../rocknix/tests/test-uboot-mmc.py)
passes all 35 cases with a 130 us step at every poll. Not checked: the pinned
toolchain and any handheld.
