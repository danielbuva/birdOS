# Kernel work

| Path | Contents |
| --- | --- |
| [rocknix/](rocknix/) | Early launcher builder, shared runtime scripts (`stock-root/`), provisioning, kernel transforms and host tests |
| [rocknix/trim/](rocknix/trim/README.md) | Tier 1 trimmed kernel and its release gate |
| [uboot-fast/](uboot-fast/README.md) | Loader builds, measurements and recovery |
| [tools/system](../tools/system/README.md#firmware-kernel-and-early-userspace) | Kernel for the independent system |

## What the birdOS kernel changes

Linux 7.0.11 from the pinned ROCKNIX 20260701 source. These changes shipped
in the retired stock release and carry into the independent kernel.

- The gamepad driver is built in, with the same `H700 Gamepad` identity.
- Each GPIO is read once per sample. Stick changes arrive as one input frame
  and unchanged values send none.
- The 17 digital controls use edge interrupts with 5 ms debounce. The four
  analog axes keep their 10 ms ADC poll.
- The RAID6 boot benchmark is skipped and Wi-Fi powers up when needed.
- Rumble, suspend, Bluetooth and CPU and GPU controls stay available. HDMI
  is a build choice and off by default.

The input changes passed all 29 device checks. That shows function. No
latency or battery saving has been measured for them.

The independent system's kernel adds charging, USB host, gamepad, clock
and fault fixes. They are in source and tested in guests, not installed.
Its current pin is in the [source handoff](../docs/SOURCE_SYSTEM_HANDOFF.md#current-source-assemblies).

Candidates are built twice and compared before a device gate. Records of
the ROCKNIX kernels (`git show b9ba081:docs/history/kernel/ROCKNIX.md`),
vendor kernel (`git show b9ba081:docs/history/kernel/VENDOR.md`) and
mainline attempt (`git show b9ba081:docs/history/kernel/MAINLINE.md`) are history.
