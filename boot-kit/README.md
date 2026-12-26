# Start-up kit for A: three steps, one after the other

From the thread "Exhaust every boot latency idea", 2026-12-26. Order and conditions are the supervisor's
(coordinator, 10:29 UTC). Every gain here is an estimate until A has shown it.

| Step | Switches in tools/system/kernel.sh | Gain to the menu (estimate) | Own modules needed? |
| --- | --- | --- | --- |
| 1a | `start_names nodes_beside quiet_retry` | 12 ms (5 + 1 + 6) | **No.** One kernel file on the installed build |
| 1b | and `driver_bits` | 3 ms more | Yes, a whole build |
| 2 | what is still off of `nameless unused_calls_off only_a53`, then `a53_plain drop_unreached` | 12 ms for the last two | Yes, a whole build |
| 3 | `files_later`, alone and last | 3 ms | No, on top of the build before |

`on_demand` waits (20 first Wi-Fi logins each way, C). `retry_early` and `graphics_beside` are for the build after 23.
`tree_files_late` stays off. The recipe refuses it together with `files_later`.

## What has passed already, in the emulator

- Device numbers at three bus speeds, for each switch.
- A complete start to applications ready with build 18's system, today's kernel and modules: all 9,287 names in /sys and /dev, their kinds, modes and links, and
  every device number are the same with `start_names nodes_beside quiet_retry files_later retry_early graphics_beside` together as without.
  Only `/sys/kernel/files_later` is new. The modules of the kernel without the switches load in the one with them.
- With everything on, `on_demand` too, and its own modules: applications ready as well. Missing are only parts that `on_demand` and `unused_calls_off` leave out.

## Step 1a, ready to run

`control/Image.zst` and `step1a/Image.zst` (packed as the recipe packs the card's KERNEL) are the same recipe (branch dani/project-thread-9shscc) without and with the three switches,
both built in the cloud with GCC 14.2 and the recipe's own config. Neither has been on a handheld. In a complete emulated start both
give the same 9,287 names, device numbers and 72 values of supplies and charger. `/init` runs 120 of 1,057 emulated ms sooner, which ranks them and is no forecast.

1. Do the installed build's modules fit? `crc.py step1a/vmlinux.symvers MODULES`, MODULES being `usr/lib/kernel-overlays/base/lib/modules/7.0.11`
   of that build's SYSTEM. It has to say "0 don't fit". Build 18's do (checked here), so build 20's most likely do too. If not, wait for 23's first build and use its kernel with the switches.
2. `extras.sh off`, stable power, the usual checks of the unit.
3. `python3 -B arms.py REPO PAYLOAD OUT --arm control=BOOT,control/Image.zst --arm step1a=BOOT,step1a/Image.zst --rounds 10`
   Twenty starts from memory, in turn, every other round backwards. BOOT is the installed build's boot tree, PAYLOAD, BIRD_USB_SLOT and BIRDJUMP_KO as for
   trial.py, which does each start. It stops at the first start that fails and never tries it again. `arms.py --report OUT` prints the medians and compares the names.
   A third arm with the installed build's own kernel (`--arm installed=BOOT`) shows whether the cloud's compiler matters.
4. Names: "missing 0, new 0, other kind 0, numbers none". Anything else: keep it off and tell me.
5. In `trial.txt` of any step1a start: no "Couldn't request ID GPIO", and the gap between "legacy console [ttyS0]" and "ttyS1" is under 2 ms (7.2 ms today).

**It goes on if** the median of `usable` is lower, `storage_ready` and `application_ready` are not higher, no start is slower than the control's slowest by more
than 10 ms, and the names are the same.

## Steps 1b and 2, with 23's builds

Same command with `--arm before=BOOT --arm after=BOOT2`, both put on the card by beside.py. Step 2 also: Wi-Fi with its saved network, Bluetooth on and off, sound,
a USB device plugged and pulled, because these come as modules.

## Step 3, files_later

`--arm before=BOOT --arm later=BOOT,Image.zst` with a kernel of the same recipe plus `files_later=1`. Look for `boot-mark files-later-done` in bird-init's log of each such start.
Names: only `/sys/kernel/files_later` is new. Also, by the supervisor's word: sleep and wake, Bluetooth on and off, a USB device plugged and pulled, then the
names once more. The files are made 100 ms after /init, or at once when bird-init asks, so nothing waits those 100 ms.
In the emulator bird-init's question took 0.014 ms.

## If something is wrong

Every start is from memory, the selector is never touched, and a hang restarts into the installed build after 16 s. Leave the switch off and send me `trial.txt`.
