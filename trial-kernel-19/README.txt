Trial kernels for A, from memory only. Not a release, not signed, not for a card.

Recipe: build 19's commits (acc80a67 + 4bf8c897), Linux 7.0.11, same settings.
Compiler: aarch64-linux-gnu-gcc 14.2, built on a PC. The release uses 14.4. So compare
only these files with each other, never with build 19's own KERNEL.

KERNEL-control      as build 19                                         5,954,036 bytes
KERNEL-small-parts  small_parts=1                                       5,492,259 bytes, 19 ms less to read (estimate, 23.8 MB/s)
KERNEL-all-three    small_parts, unused_calls_off and only_a53          5,124,975 bytes, 35 ms less to read (estimate)

Driver files (modules): the installed ones of 18 fit the first two, all 12,039
checksums are the same. KERNEL-all-three refuses them. It needs modules-all-three.tar.gz
in the place of SYSTEM's usr/lib/kernel-overlays/base/lib/modules/7.0.11, or it starts
without Wi-Fi, Bluetooth and USB host.
Try control and small-parts first. They need nothing else.

Passed on the emulated board, 2026-12-24:
- check-boot-order.py --all-devices: 23 numbers and every sysfs mapping the same in all three.
- One complete start each with build 18's SYSTEM and early archive: menu, storage,
  applications ready, the late device replay. Every one of the 93 driver files loads.
  Same processes and the same kernel messages as the control, except the lines and the
  one helper thread of the BPF code that all-three leaves out.
Not shown there: speed, the real GPU, Wi-Fi, sound, sleep, games.
