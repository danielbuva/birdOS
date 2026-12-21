# Kernel boot initcall profile

Collected 2026-12-12T14:17:11+00:00 from boot `95740d2a-5b38-4cec-a067-940e4e703ed0` (release `v6.23-20261212-140518`, kernel `7.0.11`).

All times are milliseconds on the kernel's boot clock (0 = `start_kernel`'s clock start). `initcall_debug` adds a little time to every call, so rank by these numbers but quote boot time from an ordinary `bird-bench.py boot` run.

## Where the kernel-to-usable time goes

Rankings stop at `/init`. Later completions excluded from the rankings (initcalls 12, probes 13).

| Milestone | At (ms) |
|---|---:|
| First initcall starts | 3.5 |
| Last initcall returns | 218.8 |
| Unused kernel memory freed | 220.1 |
| `/init` starts (initramfs) | 220.2 |
| Launcher starts | 226.0 |
| First usable menu frame | 229.0 |
| Storage ready | 990.0 |

Synchronous initcalls (run by PID 1, so they block boot) add up to **177.5 ms**. Asynchronous ones (other PIDs) add up to 0.0 ms but overlap boot.

## By subsystem (synchronous initcalls)

| Subsystem | Time (ms) | Calls | Before usable frame? |
|---|---:|---|---|
| deferred driver probes (see the probe table) | 87.8 | 1 | check each |
| other | 34.9 | 380 | check each |
| core (clocks, IRQs, pinctrl, scheduler, memory) | 34.5 | 123 | needed for the menu |
| networking | 5.6 | 48 | can wait |
| display | 5.1 | 36 | needed for the menu |
| input | 3.1 | 10 | needed for the menu |
| power, regulators and thermal | 2.8 | 35 | check each |
| storage and filesystems | 2.4 | 23 | can wait |
| audio | 0.7 | 9 | can wait |
| USB | 0.7 | 13 | can wait |
| crypto and RNG self-tests | 0.2 | 22 | can wait |
| wireless | 0.0 | 1 | can wait |

## Slowest 30 initcalls

| # | Initcall | Level | Time (ms) | Starts (ms) | Mode | Subsystem | Verdict |
|---:|---|---|---:|---:|---|---|---|
| 1 | `deferred_probe_initcall` | late | 87.77 | 127.5 | sync | deferred driver probes (see the probe table) | check |
| 2 | `of_platform_default_populate_init` | arch_sync | 16.67 | 26.2 | sync | core (clocks, IRQs, pinctrl, scheduler, memory) | keep |
| 3 | `chr_dev_init` | fs | 7.69 | 52.8 | sync | other | check |
| 4 | `param_sysfs_builtin_init` | late | 6.45 | 118.6 | sync | other | check |
| 5 | `sun6i_dma_driver_init` | device | 6.15 | 77.5 | sync | core (clocks, IRQs, pinctrl, scheduler, memory) | keep |
| 6 | `inet_init` | fs | 3.38 | 60.8 | sync | networking | defer candidate |
| 7 | `pty_init` | device | 3.36 | 86.1 | sync | other | check |
| 8 | `cma_init_reserved_areas` | core | 3.33 | 19.7 | sync | other | check |
| 9 | `irq_sysfs_init` | postcore | 3.33 | 23.2 | sync | core (clocks, IRQs, pinctrl, scheduler, memory) | keep |
| 10 | `serial8250_init` | device | 1.72 | 89.5 | sync | core (clocks, IRQs, pinctrl, scheduler, memory) | keep |
| 11 | `sun6i_rtc_driver_init` | device | 1.65 | 103.2 | sync | power, regulators and thermal | check |
| 12 | `joypad_init` | late | 1.48 | 216.5 | sync | input | keep |
| 13 | `loop_init` | device | 1.47 | 97.9 | sync | storage and filesystems | defer candidate |
| 14 | `armv8_pmu_driver_init` | device | 1.45 | 110.8 | sync | other | check |
| 15 | `gpio_keys_init` | late | 1.20 | 215.3 | sync | input | keep |
| 16 | `inet6_init` | device | 1.17 | 116.7 | sync | networking | defer candidate |
| 17 | `sun50i_iommu_driver_init` | device | 1.01 | 92.0 | sync | core (clocks, IRQs, pinctrl, scheduler, memory) | keep |
| 18 | `sun4i_drv_platform_driver_init` | device | 0.86 | 93.2 | sync | display | keep |
| 19 | `sun50i_h6_ppu_driver_init` | device | 0.77 | 84.8 | sync | other | check |
| 20 | `sun50i_h616_ccu_driver_init` | device | 0.77 | 76.4 | sync | core (clocks, IRQs, pinctrl, scheduler, memory) | keep |
| 21 | `sunxi_sram_driver_init` | device | 0.76 | 83.7 | sync | other | check |
| 22 | `cacheinfo_sysfs_init` | device | 0.64 | 97.2 | sync | other | check |
| 23 | `sunxi_sid_driver_init` | device | 0.62 | 112.7 | sync | other | check |
| 24 | `sun8i_tcon_top_platform_driver_init` | device | 0.56 | 95.4 | sync | display | keep |
| 25 | `sun20i_gpadc_driver_init` | device | 0.53 | 110.1 | sync | other | check |
| 26 | `simple_pm_bus_driver_init` | device | 0.52 | 71.5 | sync | other | check |
| 27 | `nf_conntrack_standalone_init` | device | 0.51 | 115.4 | sync | networking | defer candidate |
| 28 | `sunxi_wdt_driver_init` | device | 0.51 | 106.6 | sync | other | check |
| 29 | `sun50i_h6_r_ccu_driver_init` | device | 0.51 | 75.9 | sync | core (clocks, IRQs, pinctrl, scheduler, memory) | keep |
| 30 | `sun4i_tcon_platform_driver_init` | device | 0.45 | 94.1 | sync | display | keep |

## Slowest 30 device probes

| # | Device | Time (ms) | Ends (ms) | Result | Verdict |
|---:|---|---:|---:|---|---|
| 1 | `7081400.i2c` | 31.39 | 165.3 | 0 | check |
| 2 | `0-0034` | 29.78 | 165.0 | 0 | check |
| 3 | `axp20x-regulator` | 25.16 | 168.3 | 0 | check |
| 4 | `6511000.lcd-controller` | 13.82 | 212.7 | 0 | keep |
| 5 | `axp20x-usb-power-supply` | 10.98 | 161.5 | 0 | defer candidate |
| 6 | `300b000.pinctrl` | 7.87 | 180.6 | 0 | keep |
| 7 | `axp20x-pek` | 5.79 | 148.9 | 0 | check |
| 8 | `3002000.dma-controller` | 5.79 | 83.3 | 0 | keep |
| 9 | `sun50i-cpufreq-nvmem` | 3.62 | 170.9 | 0 | check |
| 10 | `5096000.codec` | 3.42 | 195.8 | 0 | defer candidate |
| 11 | `cpufreq-dt` | 3.39 | 170.9 | 0 | check |
| 12 | `1800000.gpu` | 3.17 | 189.5 | 0 | check |
| 13 | `5000000.serial` | 2.75 | 184.5 | 0 | keep |
| 14 | `1000000.bus` | 2.44 | 130.9 | 0 | check |
| 15 | `axp20x-battery-power-supply` | 2.37 | 164.4 | 0 | check |
| 16 | `5100000.usb` | 2.32 | 215.2 | 0 | defer candidate |
| 17 | `musb-hdrc.2.auto` | 1.91 | 215.2 | 0 | defer candidate |
| 18 | `5070400.thermal-sensor` | 1.50 | 167.2 | 0 | check |
| 19 | `7000000.rtc` | 1.40 | 104.8 | 0 | check |
| 20 | `4020000.mmc` | 1.39 | 193.2 | 0 | defer candidate |
| 21 | `rocknix-singleadc-joypad` | 1.34 | 218.0 | 0 | keep |
| 22 | `5000400.serial` | 1.14 | 185.7 | 0 | keep |
| 23 | `spi` | 1.08 | 190.8 | 0 | check |
| 24 | `4022000.mmc` | 1.05 | 199.2 | 0 | defer candidate |
| 25 | `5100400.phy` | 0.92 | 198.7 | 0 | check |
| 26 | `30f0000.iommu` | 0.89 | 93.0 | 0 | keep |
| 27 | `pmu` | 0.87 | 111.7 | 0 | check |
| 28 | `7022000.pinctrl` | 0.84 | 131.9 | 0 | keep |
| 29 | `4021000.mmc` | 0.81 | 192.9 | 0 | defer candidate |
| 30 | `3001000.clock` | 0.69 | 77.2 | 0 | check |

128 probes, 53 returned an error or deferred (-517 is EPROBE_DEFER: the probe ran again later, paying twice).

## Longest silent gaps before `/init`

Nothing was logged for this long. A gap inside one initcall shows up there too; a gap between initcalls is usually a wait (a timer, firmware, a bus).

| Gap (ms) | From (ms) | Last line before | First line after |
|---:|---:|---|---|
| 13.1 | 135.4 | `axp20x-i2c 0-0034: AXP20x variant AXP717 found` | `input: axp20x-pek as /devices/platform/soc/7081400.i2c/i2c-0/0-0034/ax` |
| 11.4 | 150.1 | `platform axp20x-usb-power-supply: DMA mask not set` | `probe of axp20x-usb-power-supply returned 0 after 10979 usecs` |
| 10.3 | 199.2 | `probe of 4022000.mmc returned 0 after 1050 usecs` | `sun4i-drm display-engine: bound 1280000.mixer (ops 0xffff800080b3e7d8)` |
| 9.1 | 9.1 | `devtmpfs: initialized` | `entering initcall level: pure` |
| 7.7 | 52.8 | `calling  chr_dev_init+0x0/0xa8 @ 1` | `initcall chr_dev_init+0x0/0xa8 returned 0 after 7693 usecs` |
| 6.7 | 173.4 | `gpio gpiochip1: Static allocation of GPIO base is deprecated, use dyna` | `sun50i-h616-pinctrl 300b000.pinctrl: initialized sunXi PIO driver` |
| 6.5 | 118.6 | `calling  param_sysfs_builtin_init+0x0/0x1c0 @ 1` | `initcall param_sysfs_builtin_init+0x0/0x1c0 returned 0 after 6446 usec` |
| 5.9 | 77.5 | `calling  sun6i_dma_driver_init+0x0/0x28 @ 1` | `probe of 3002000.dma-controller returned 0 after 5787 usecs` |
| 5.1 | 26.2 | `calling  of_platform_default_populate_init+0x0/0x104 @ 1` | `/soc/bus@1000000/mixer@280000: Fixed dependency cycle(s) with /soc/tco` |

## What this suggests

- Synchronous initcalls the menu does not need before its first frame add up to **9.5 ms** (116 calls). These are the candidates to build as modules loaded after `usable_frame_ready`, or to mark for asynchronous probing (`PROBE_PREFER_ASYNCHRONOUS` or `driver_async_probe=`).
- The subsystem column is a keyword match on the function name, so check each candidate before moving it; storage must still be ready for the first launch.
- Nothing here is a timing claim for an ordinary boot. Confirm every change with `bird-bench.py boot -n 20` before and after.
