# RG34XX-SP driver candidates (board 53)

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

**Analysis + verified host source/config only, 2026-12-22.** Reviewed
`8732aaed`, pinned Linux 7.0.11 and the exact vendor archive. This is a
narrow candidate list, not a complete module inventory, a new config, or
proof of unused hardware from a guest boot. No installed/default change.
The actual Image/module byte deltas and slab effect remain **unmeasured**
for every group below (do not estimate them from the count of symbols).

## Source and configuration control

A lightweight read-only projection from the existing verified source tree
resolved the production recipe's text inputs without rebuilding Linux.
`linux.tar.xz` and `patches.tgz` matched the SHA-256 in `boot.sources` and
`sources` respectively (`e56c8356…`, `2f91938c…`). The selected 23 vendor
patches from `tools/system/kernel.sh` were read in the same order, applying
only their Kconfig/DTS hunks with the recipe's substitutions and normal
vendor patch fuzz, then copying the 14 H700 vendor DTS files as the recipe
specifies. No production C files were modified. The normal and revised
panel DTBs were compiled with pinned Linux's DTC (`-@`), then the same
four local overlays applied (`crashlog`, `vdd-dram`, `uart1-pull`,
`cpu-cooling`; `cpu-volts` came later and changes the final hashes). All four byte
hashes matched the recipe of that day exactly:

| Tree | Base SHA-256 prefix | Final SHA-256 prefix |
| --- | --- | --- |
| RG34XX-SP | `f3a4273986d6` | `cd9d26485537` |
| RG34XX-SP revised panel | `4920d5051d5d` | `2b9331a65045` |

Both final trees have 79 enabled compatible-bearing nodes and 25 disabled
compatible-bearing nodes (effective ancestor status included). A DT node
which lacks `status` is considered enabled; merely counting nodes is not
counting devices that actually probed. USB/BT peripherals and platform
children may not appear in this static list. The separate HDMI-off
choice only removes a display route; it is not justification to drop
other peripherals from the common kernel.

A scratch config started at `kernel/rocknix/trim/expected/tier1-none.config`
with the exact `kernel.sh` config operations (39 already absent flags,
empty initramfs source, native input changes, SquashFS, both panel blobs,
deferred page init, pstore console/RAM and UHID). The kernel's own
`conf --olddefconfig Kconfig` resolved this projection using Debian
Clang 19.1.7/LLD 19.1.7 (AArch64 target), not the pinned Buildroot SDK.
It warned of unavailable `PAHOLE_VERSION`, which is not required for
these driver choices. Control: 1422 `y` and 99 `m` config symbols,
SHA-256 `a58f0d7d45ba4019f5b1a7dca2928fccaff392ae017d193e23f712f51c60359f`;
these include non-driver symbols. Re-resolving the control produces no
semantic config changes. All recipe required/absent symbol checks passed
including `DEFERRED_STRUCT_PAGE_INIT=y`, `PSTORE_RAM=m`, `UHID=m` and
`FHANDLE=y`. The control is not a claim of canonical `.config` identity.

## Narrow candidate groups

In each scratch arm use the same control, disable only the named options
with `scripts/config`, then re-run `conf --olddefconfig`. The table is the
complete changed-enabled-symbol set observed **for that arm**; no app or
hardware tests ran. Linux source references below are relative to pinned
7.0.11. Every row still needs matched linked Image/compressed/module/early
archive byte counts and before/after slab data. Preserve verification,
recovery and accessibility even if sizes improve.

| Group (current state → scratch state) | Exact board/source evidence and risk | Kconfig resolution and remaining check |
| --- | --- | --- |
| **RSB bus and PMIC transport**, `SUNXI_RSB=y`, `MFD_AXP20X_RSB=y` → both `n` | Both final DTs mark `/soc/rsb@7083000` disabled. Their AXP717 at `/soc/i2c@7081400/pmic@34` instead sits on a live I2C parent. `drivers/bus/sunxi-rsb.c` matches RSB, `drivers/mfd/axp20x-rsb.c` is the RSB-specific transport (also lists AXP717, so a compatible-name-only search would be misleading). Older C boot log lines 181–187 confirms **axp20x-i2c**, not RSB. | **Only these 2 symbols changed.** Best first build proposal; retain MFD_AXP20X, MFD_AXP20X_I2C, I2C_MV64XXX, regulators, ADC, PEK, battery and USB-power-supply. Device checks: cold boot on both panel revisions/RAM types, charging, power button, battery reads, shutdown/resume and correct voltages; abort on rail/power regressions. |
| Alternate input board drivers, `JOYSTICK_ADC=y`, `KEYBOARD_GPIO_POLLED=y`, `INPUT_PWM_VIBRA=y` → `n` | OF matches in `drivers/input/{joystick/adc-joystick.c,keyboard/gpio_keys_polled.c,misc/pwm-vibra.c}` are `adc-joystick`, `gpio-keys-polled`, and `pwm-vibrator`; none exists in either tree. Actual `rocknix-singleadc-joypad`, IRQ `gpio-keys-volume` and `gpio-keys-lid` are enabled; `tools/system/h700-gamepad.c:229–267,523–531` separately owns PWM rumble. C boot log lines 227–229 reports all three. External controllers must still be supported. | **Only these 3 changed.** Keep custom native gamepad, IIO/ADC, PWM, KEYBOARD_GPIO, generic input/HID/force-feedback/UHID. Check all controls, lid wake, keys, rumble and USB/Bluetooth accessibility controllers. Test independent variants or grouped once their exact consumers are confirmed. |
| Register-backed GPIO/LED alternatives, `GPIO_SYSCON=y`, `LEDS_SYSCON=y` → `n` | `drivers/gpio/gpio-syscon.c` OF matches Cirrus EP7209, TI Keystone, Rockchip RK3328; `drivers/leds/leds-syscon.c` matches `register-bit-led`. Neither panel tree has these. Enabled `gpio-leds` uses actual Allwinner PIO. **Do not** drop MFD_SYSCON, SoC PINCTRL, general GPIO or LED infrastructure; e.g. enabled H616 system-control node is different. | **Only these 2 changed.** Check power/charge LED indication, brightness/backlight, card/pad detection, suspend/wake and recovery chord. |
| Generic MMIO GPIO platform wrapper, `GPIO_GENERIC_PLATFORM=y` → `n` (with preceding two disabled) | `drivers/gpio/gpio-mmio.c:703–837` lists BCM6345, WD MyBook Live, NI, IXP4XX and OpenCores OF matches; none exists. It can also serve platform-data consumers. | **4 changed:** the combined arm removed the two syscon symbols, `GPIO_GENERIC_PLATFORM` and **`GPIO_GENERIC`**. Defer this wrapper until non-DT platform consumers and the generic helper are audited; keep the safer syscon-only group above separate. |
| Generic thermal MMIO, `THERMAL_MMIO=y` → `n` | `drivers/thermal/thermal_mmio.c:98` binds `amazon,al-thermal`; no matching node. Both trees have enabled `thermal-sensor@5070400` with `allwinner,sun50i-h616-ths`, handled by `drivers/thermal/sun8i_thermal.c:721`. | **Only this symbol changed.** Thermal safety critical: retain SUN8I_THERMAL, efuse calibration, all zones/governors/current cooling/critical rules. Owner measures temperature/reporting, cooling and sustained-load safety before removal. |
| Dedicated SPDIF block, `SND_SUN4I_SPDIF=y` → `n` (audio owner review only) | Both trees have disabled `spdif@5093000` (`allwinner,sun50i-h616-spdif` in `sound/soc/sunxi/sun4i-spdif.c:604`); on-board codec at `5096000` remains enabled, HDMI route has `format="i2s"`. This is the dedicated controller, not general IEC958 or USB audio support. | **Only this symbol changed.** Defer to audio owner. Preserve HDMI/DW-HDMI/I2S, codec, GPIO amplifier/headphone detect, PCM IEC958, PipeWire and USB audio/MIDI. Check speakers, headphone insertion, television audio and external audio including USB S/PDIF. |
| Older crypto offloader, `CRYPTO_DEV_SUN8I_SS=m` → `n` | `drivers/crypto/allwinner/sun8i-ss/sun8i-ss-core.c:922–925` matches A83T/A80; neither tree contains these. Enabled `crypto@1904000` is `allwinner,sun50i-h616-crypto`, matched by `sun8i-ce-core.c:1108`; older C log lines 305–313 confirms CE registration. | **Only this module symbol changed.** Retain CE, CRYPTO_ENGINE and all verification/software crypto. Compare exact installed module/depmod inventory; an unbound module might save storage only, with no resident memory effect. Verify encrypted connections, signed offline update and repair before any adoption. |


**Additional owner-review candidate, verified host artifact/source only.**
The default kernel built at `e10b1b5` has resolved config SHA-256
`fef661f71a0d30d3ca8a3937c68fb15cce7cac58cedcfafc1c394166307c9f25`;
both final DTB digests match the control prefixes above. Its
`modules.builtin` includes all four drivers below. Reviewed at
`9292b2e7`; no new Kconfig resolution, build or removal was performed.

| Group (current state → proposed separate scratch state) | Exact board/source evidence and risk | Remaining check |
| --- | --- | --- |
| Alternative PWM and LED providers: `PWM_SUN4I=y` → `n` first; separately assess `PWM_GPIO=y`, `LEDS_PWM=y`, `LEDS_REGULATOR=y` | Linux 7.0.11 `drivers/pwm/pwm-sun4i.c:350–368` matches older Allwinner controllers, including H6 but not H616; `pwm-gpio.c:224` matches software `pwm-gpio`. `drivers/leds/leds-pwm.c:231` and `leds-regulator.c:185` match `pwm-leds` and `regulator-led`. None of these matches appears in either resolved SP tree. The enabled H616 PWM controller, PWM backlight, GPIO LEDs and SPI-GPIO panel transport are different. Non-DT/platform-data and dynamic overlay consumers of the generic alternatives have not been ruled out (`OF_DYNAMIC`, `OF_OVERLAY` and `CONFIGFS_FS` are enabled). | Try only the older hardware PWM provider first; defer other three until consumer review. Keep `PWM_SUN20I`, PWM backbone, `BACKLIGHT_PWM`, `LEDS_GPIO`, LED class and fault/status indications, `SPI_GPIO`, native PWM rumble, GPIO/regulator/IIO and all accessory/recovery paths. Boot/standby uses `green:power` and `red:status` LEDs; check both panel revisions, dim/low-light brightness, charging/status/watchdog/recovery indications, accessible rumble and peripheral/overlay behavior. Resolve each separate config, compare actual linked/installed bytes and matched latency/power/slab before owner adoption; no cost is measured here. |


Two **negative controls** matter. `SERIAL_8250_FSL=y` is a Freescale workaround:
`drivers/tty/serial/8250/Kconfig:364–371` defaults it to SERIAL_8250 on ARM64
behind a hidden or irrelevant prompt; disabling it returned `y`. Both trees
use GIC-400; trying to disable `ARM_GIC_V3`, `ARM_GIC_V5` and
`ARM_GIC_V3_ITS` likewise resolved them back to `y` (architecture selects).
These are **not** simple removals via kernel.sh. Do not patch Kconfig/IRQ
dispatch or the shared serial core based on a DT absence. `MMC_STM32_SDMMC`
already disappears under the recipe's existing `MMC_ARMMMCI` disable;
`USB_SNP_UDC_PLAT`, `USB_BDC_UDC`, DART, unused decompression formats and
similar previous trims are not new savings.

## Preserve external and shared capability

Keep live TF1/TF2/SDIO detection and the SUNXI MMC provider. A card can
change; don't freeze negotiation or detection. Keep USB host EHCI/OHCI
(and owner-established modular policy), MUSB gadget/dual-role and PHY,
USB HID and audio, hub/storage/UAS, CDC/Ethernet/serial accessories,
wireless SDIO/UART, Bluetooth HID/UHID and input/force feedback. Keep
USB gadget networking and whole-disk export for signed repair/card
mode; **do not** infer recovery is unused because idle has no cable.
Keep native GPIO/I2C/ADC/PWM/regulators, temperature/charging/power key,
RTC and watchdog. Both trees include an RTC `nxp,pcf8563` node while
`RTC_DRV_PCF8563=n` already; this is a separate owner-verification question,
not a proposed removal or a hardware-discovery fix. Preserve the active
sun6i RTC for wake/time, as well as display/GPU/HDMI and audio providers.
The exact boot/service data, save guard, cgroup and filesystem policies
remain unchanged. Do not optimize based on a single unplugged idle trace.

## First proposed build (no source edit in this change)

If the owner schedules task 53's heavy step, compare just the RSB transport
choice first, as a scratch addition to the existing `absent` list in
`tools/system/kernel.sh`; do **not** merge on DT evidence:

```sh
# Proposed experiment only. Existing defaults remain unchanged.
absent+=' MFD_AXP20X_RSB SUNXI_RSB'
```

Reproduce the baseline from the exact locked Linux and ROCKNIX sources with
all recipe patches and the same toolchain/identity; use the same recipe
through `make olddefconfig` and both DTB hash gates. For each variant change
only the selected group, re-resolve config and compare semantic diff;
record Image, Image.lz4 (`lz4 -9 -T1`), linked sections, early archive,
stripped `.ko` inventory plus depmod data, and differences to kernel ABI.
Boot the control and candidate with the same test-only QEMU console and
required guest peripherals; the normal QEMU `virt` DT is different and
cannot validate the board PMIC/LED/THS/audio. Run `check-bird-init-guest.sh`
with same early root and glibc, including scope/load, callback/device
contract, storage and clean poweroff. Match no extra boot checks or
wakeups, and compare guest `/proc/meminfo`, `/proc/slabinfo` (`sysfs`
inodes/nodes, kmalloc classes, reclaimable/unreclaimable) after same idle
point, then after load. Distinguish Image sizes, module storage and mapped
memory from actual resident slab. Record the measured values even if zero.

Needs Mac/device: canonical matched SDK build and restore point, verify
both panel variants/normal boot plus USB and SD hotplug (keyboard or
adaptive controller, accessible rumble, BT, USB/HDMI sound, storage,
Ethernet), no missing offline repair/export or power-lid wake paths.
Measure paired boot/input/frame/audio latency and 90-second same-condition
idle slab/PSS on C; reject any user-visible latency, safety or recovery
regression, even for smaller Image. Nothing on this page closes task 53
until those build/guest data and owner hardware gates are recorded.

### Task 53: isolated legacy hardware PWM candidate (verified rootless host)

Replayed the exact `e10b1b5` Linux 7.0.11 H700 default source recipe in
another private root, Debian AArch64 GCC 14.2/binutils 2.44. The 23
vendor-patch manifest and the original resolved config matched before
changing only `CONFIG_PWM_SUN4I=y` to unset. `olddefconfig` then had
exactly this one change. The first run stopped during assembler lookup;
the normal retained cross-binutils host library path was restored and
verified before one clean retry. The retry built Image, both DTBs and
all modules in 774 s (earlier control 810 s; not a matched build-time
performance study).

| Output | Default | Isolated candidate | Delta |
| --- | ---: | ---: | ---: |
| `Image` bytes | 15302664 | 15302664 | 0 |
| `Image.lz4` bytes | 8104463 | 8102226 | -2237 |
| Both DTBs bytes | 49456 / 49444 | 49456 / 49444 | both exact |
| Stripped modules | 95 / 7686784 B | 95 / 7686784 B | all hashes exact |
| Built-in entries | 375 | 374 | only legacy `pwm-sun4i` omitted |

Candidate Image SHA-256
`dbee98374147d2c8b86a22337ac2f76d7e31555ff1990a062fbe0ec8c3d77523`,
compressed SHA-256
`386bd91e4bb9b6c18aa96101e1b855a5052d2bc9243119d2b541663ce5d8d074`.
Both DTB digests and `Module.symvers` were identical; linked H616 notifier
order and existing native input/backlight checks passed. The live H616
PWM, generic GPIO PWM, backlight, rumble/status and accessory support
remain selected. No early archive rebuild, matched guest console/kernel
pair, actual slab/memory/latency or handheld trial was run.

**Needs owner review; keep the default.** The small compressed-size
benefit alone does not decide latency or justify risking platform or
accessory support. A separate matched PL011 guest pair would test early
userspace, not actual hardware binding. First check B/C brightness,
status LEDs, recovery indications, rumble and supported accessories
against the current integrated kernel before considering a recipe edit.


### Task 53: isolated RSB transport candidate (verified host and guest)

Replayed default kernel source preparation at `53ef8d3` from the two
locked Linux 7.0.11/ROCKNIX archives, including all 23 vendor patches and
local default patches. Both base and overlaid panel DTB hash gates and
native source checks passed. Rootless Debian snapshot AArch64 GCC 14.2
and binutils 2.44, fixed recipe build identity, LZ4 1.10.0. The default
control took 505 s and the incremental candidate 14 s in the same tree;
these are construction times, not boot measurements or a fair clean
build-time comparison. The candidate removed only the two enabled
options `SUNXI_RSB` and `MFD_AXP20X_RSB`. `MFD_AC100` was already disabled;
its Kconfig symbol disappears because it depends on RSB. The initial
strict textual diff stopped on that third line; the active-value map
confirmed exactly the two intended removals before proceeding.
`MFD_AXP20X`, `MFD_AXP20X_I2C` and `I2C_MV64XXX` remain built in.

| Output | Default | RSB-only candidate | Delta |
| --- | ---: | ---: | ---: |
| `Image` bytes | 15,302,664 | 15,237,128 | −65,536 |
| `Image.lz4` bytes | 8,104,463 | 8,102,077 | −2,386 |
| Final original/revised DTBs | 49,444 / 49,456 | 49,444 / 49,456 | both exact |
| Stripped modules | 95 / 7,686,784 B | 95 / 7,686,784 B | all hashes exact |
| Built-in entries | 375 | 373 | two RSB entries only |

Control Image SHA-256 `6c153b5939350327fb4174158d3d6f0b16a5bf0c2485bc5262fb59fc59bc9fad`,
compressed `a523172907b016a884efd0a32aabf799563d7d807a1700e59e38996a24e47de4`.
Candidate Image `dec75fb3ac4aaf73ac67f9976c048f6138611f6fe47bb1eec0cd3c5a32bf84f1`,
compressed `24f96187cbb726b05fab91369186d1e2a5b2faa47b0728c4138911fe99c24bdb`.
The two RSB-specific exported symbols disappear from `Module.symvers`;
all remaining exports and CRCs are identical. Linked H616 clock notifier
order remains `pll mux pll mux`. This is not a new early archive build.

**Guest only.** Both arms rebuilt with the same additional PL011 driver
and console options, preserving exactly the same RSB enabled-symbol
delta. QEMU 10.0.13 TCG `virt`, Cortex-A53, 2 vCPU, 2048 MiB. Reused
`tools/cloud/check-bird-init-guest.sh` verbatim with a minimal disposable
root using the exact verified official test-input BusyBox and matching
Debian cross glibc (not the independent source-built early archive or
full SYSTEM). Both passed readiness cycles, service lifecycle, stop
post-hook and clean poweroff. The same fixture with two extra reads of
`/proc/meminfo` and `/proc/slabinfo` passed three times per arm. Samples
are at initial PID1 readiness and following the same ordinary service
work; arms were grouped, not alternated. Each range is all three
observations, in KiB, not a hardware memory or latency result.

| Field | Initial default | Initial candidate | After default | After candidate |
| --- | ---: | ---: | ---: | ---: |
| Slab | 5132–5140 | 5056–5076 | 5192–5232 | 5144–5212 |
| SReclaimable | 376–396 | 364–392 | 376–420 | 388–420 |
| SUnreclaim | 4744–4764 | 4684–4692 | 4812–4836 | 4756–4792 |
| MemAvailable | 1987032–1991052 | 1986816–1987028 | 1986408–1990332 | 1986504–1986640 |

Median slab is 64 KiB lower initially and 44 KiB lower after work, with
post-work ranges overlapping and MemAvailable not improved. MemTotal
identical (2,045,544 KiB). `kernfs_node_cache` and kmalloc-64/-256 active
object counts varied, not a reliable driver-local attribution. This
virtual machine does not expose the H700 PMIC or board RSB bus, nor
accessory/charging/sleep routes. **Needs-owner-review; retain defaults.**
The compressed difference is only 2,386 B and no latency gain is
established. Test the exact real panel/RAM variants, battery and rail
readings, charge behavior, buttons, shutdown, recovery and wake on
hardware, with paired timing and settled slab measurements, before
selecting the proposed two-symbol reduction. No on-card change and no
installed-state claim.
