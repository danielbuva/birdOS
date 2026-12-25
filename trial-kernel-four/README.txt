Trial kernels for A, from memory only. Not a release, not signed, not for a card.
Recipe: main at 69c13ee5 (three card reads fewer, drivers side by side, small_parts, pin supply lock are in), Linux 7.0.11, GCC 14.2 on a PC.
Compare these only with each other. docs/LINUX_BEFORE_MENU.md, "Four cuts that wait for A".
KERNEL-base     main as it is
KERNEL-tree     + tree_files_late                  4 to 5 ms (estimate)
KERNEL-chip     + power_chip_first, packet_numbers up to 5 and 2 ms
KERNEL-records  + early_records                    2 to 3 ms, before Linux's clock, so only the loader-to-menu time by the counter shows it
KERNEL-beside   + early_records, records_beside    3 to 5 ms, partly before the clock. The risky one: LAST, and only if records was clean
Passed: two complete starts each on the emulated board, same kernel messages.
On A: one watched start each, then eight each in turn (base tree chip records, repeat). beside against base afterwards on its own.
Take the menu by Linux's clock AND by the counter from the jump. Look at devices, numbers, regulators, USB, Wi-Fi chip, sound, buttons, free memory.
