# From the menu to applications

The first picture with working buttons, a game list from storage and
permission to launch an application are three different moments. A
person may press A at the first. The menu keeps that choice while the
rest of the system starts.

## In short

- **Measured on build 45** in three ordinary restarts, input worked
  at 156 to 159 ms and the application stamp came at 260 to 271 ms.
  In [a separate comparison](#publication-and-taking-over-the-menu)
  on the same handheld, two changes together advanced the stamp
  by 14.82 ms in the median against the card guard alone. They did
  not consistently advance the point when the supervisor took over the menu.
  The combined scheduling experiments remain off. The split-card guard
  runs independently with the reviewed shutdown path.
- [Native startup](NATIVE_EARLY_INIT.md) is an active objective. Use the
  shell as the interim continuation. A faster user process can reach
  Linux services before their code has arrived from the card. Test the
  whole dependency order through the first operation a person can use.
- The menu and the card start together. Which finishes first can change
  between links. The early scripts can begin checking the disk once
  they and the partition are both there.
- The hook starts the data mount, then checks the runtime while the
  mount proceeds. A wait for files after the check measures **only
  what is left** of that mount. SYSTEM, storage and the handover to
  PID 1 still follow it.
- PID 1 dispatches several jobs together. The game views and PipeWire
  can finish after the application file appears. A game checks the
  additional things it needs. See [what a press can need](#deadlines-when-could-a-person-first-need-it)
  and [the two publication points](../tools/system/bird-ready.c).

[Measured steps](#measured-on-build-45) ·
[Card commands](#counting-the-card-commands) ·
[Ranked changes](#what-could-change-ranked) ·
[Build settings](#what-the-switches-do) ·
[Paired trials](#publication-and-taking-over-the-menu) ·
[First choice](#an-early-choice-all-the-way-back-to-the-menu) ·
[Checks](#the-test)

## The line today

Builds 44 and 45 share the split kernel and early startup code.
The table below measures build 45 again. The service log, the
kernel log and the CPU counter each have a different zero.

- **On a handheld**, count from the restart for an end-to-end time.
  Within one start, subtract the first frame with input from the
  application mark. Subtracting two medians can give a different
  answer. A launch can run later still.
- **In Linux**, use the kernel log to split the work in `/init` and
  the release hook. Use `bird-init`'s boot times for PID 1, including
  service dispatch. The short times printed at the left of PID 1's
  log start again at PID 1. The application's `published_uptime` comes
  from a clock that advances in steps of 10 ms.
  [bird-bench](../bird-bench.py) also reads the hook inside the
  loader step. Count the loader, **or** the five steps within it.
- **On the emulated H700**, take the first menu frame with input as
  zero. The observer waits for the application file to appear. The
  interval includes the time to wake the observer. Compare this with
  the profile file, the publisher's log and the supervisor's adoption.
  They answer different questions.

### Measured on build 45

Three ordinary warm starts of the same RG34XX-SP, the same card at
150 MHz and the usual short BIRD check. All reached both readiness
files and read all 79 pieces of the late kernel without a read error.
Keep the first full check and a wake from power off separate. These
are startup marks. They do not measure a finger on a button or light
leaving the screen.

| From the start of the 24 MHz counter, ms | First | Second | Third |
| --- | ---: | ---: | ---: |
| Picture with input | 155.646 | 155.926 | 158.648 |
| Storage open in the menu | 227.646 | 226.926 | 229.648 |
| Entry to the final PID 1 | 252.579 | 246.199 | 239.490 |
| Application stamp | 271.377 | 266.410 | 259.748 |

The first two rows use integer milliseconds after Linux set up its
clock. The decimals there come from pairing clocks. Both menu marks
have up to a millisecond of rounding. The stamp is the precise reading
just before publishing, so the file can be opened a little later.
The 10 ms value written for old readers loses that precision.

The menu-to-storage interval was **72, 71 and 71 ms**. Storage to
application stamp was about **43.7, 39.5 and 30.1 ms**. The bulk of
the change is in preparing the root. That row includes waiting for
the menu's answer, moving two mounts and looking up files on SYSTEM.
Storage can already be usable by the menu.

| Part of the same three starts, ms | First | Second | Third | Median |
| --- | ---: | ---: | ---: | ---: |
| Choose the disk and finish reading ahead | 3.906 | 3.383 | 2.582 | 3.383 |
| Check BIRD | 13.692 | 13.979 | 12.639 | 13.692 |
| Mount BIRD | 1.680 | 1.663 | 1.700 | 1.680 |
| Choose card mode and check for growth | 0.165 | 0.160 | 0.159 | 0.160 |
| Choose release, verify and enter hook | 4.983 | 4.948 | 4.874 | 4.948 |
| Set up the data mount | 1.054 | 0.997 | 1.013 | 1.013 |
| Verify runtime and open the pack | 3.784 | 3.805 | 4.005 | 3.805 |
| Wait for the image paths after verification | 4.146 | 4.228 | 4.050 | 4.146 |
| Bind files and return | 4.232 | 4.494 | 4.254 | 4.254 |
| Leave the release loader | 0.094 | 0.098 | 0.101 | 0.098 |
| Mount SYSTEM | 2.762 | 2.866 | 2.965 | 2.866 |
| Enter storage mount | 0.222 | 0.214 | 0.225 | 0.222 |
| Open the storage image | 6.911 | 6.870 | 7.326 | 6.911 |
| Join the storage folders | 7.439 | 7.096 | 7.500 | 7.439 |
| Finish storage | 0.467 | 0.400 | 0.394 | 0.400 |
| Splash step | 0.093 | 0.084 | 0.083 | 0.084 |
| Update step | 0.193 | 0.213 | 0.270 | 0.213 |
| Prepare the root, including the storage signal | 23.030 | 17.101 | 8.121 | 17.101 |
| Handover, mounts, overlays and switch marker | 2.401 | 2.569 | 2.330 | 2.401 |
| **Disk checks to switch** | 81.254 | 75.168 | 64.591 | 75.168 |
| PID 1 entry through machine ID | 2.978 | 2.547 | 2.348 | 2.547 |
| Wait for deferred files and drivers | 4.243 | 6.356 | 6.397 | 6.356 |
| Set up service control | 0.279 | 0.258 | 0.240 | 0.258 |
| Dispatch the first services | 1.696 | 1.763 | 1.698 | 1.698 |
| Service overlap until profiles | 9.062 | 8.782 | 9.135 | 9.062 |
| Profiles to applications | 0.540 | 0.505 | 0.440 | 0.505 |
| **PID 1 to applications** | 18.798 | 20.211 | 20.258 | 20.211 |
| **Remainder** | 15.679 | 15.105 | 16.251 | 15.679 |
| **Menu to applications** | 115.731 | 110.484 | 101.100 | 110.484 |

Only the three bold components add to the menu-to-application interval
in each start. The release loader spans five lines from selecting the
release to the return from binding. In all it took 18.199, 18.472
and 18.196 ms. Only the final wait for the images is exposed on this
side of the overlap. The other side starts mounting DATA and can keep
its CPU and card busy throughout.

The remainder is the menu to disk checks and the switch to PID 1
together. It is a subtraction of **intervals**. Kernel messages and
`CLOCK_BOOTTIME` can have different origins. For example, the first
switch message says 157.177 ms, and PID 1 enters at 155.933 ms on its
own clock. There is no negative handover. From the kernel's call to
`/init` to the first module step was 18.052, 18.033 and 18.909 ms.
The module step took a further 0.300, 0.269 and 0.252 ms. Part of
that work runs alongside the menu. Count each interval only once.

### How to repeat the count

Use [bird-bench](../bird-bench.py) on the same build, card and start
type. Keep one sample per start. Check `valid`, the counter pair, the
full versus short check, late errors and a complete log. Use
`init_steps`, `disk_check`, `init_boundaries` and `release_steps` on
the same kernel log. The five hook intervals must sum to
`release_loader`. From disk checks through the switch the rows must
sum to `disk_checks_to_switch_root`. In `bird_init_timings` use
the boot-time values through the initial dispatch. The two remaining
intervals end at `profile_publish` and `application_publish`. Use
`boot_readiness_intervals` for comparisons within each start.
`published_uptime` alone cannot support a one-millisecond claim.

### The two ends of the remainder

Six more **measured restarts on build 45** allow an estimate of the
two parts separately. They were ordinary starts after returning
from a trial, each with the short check. The following are ms.

| Part | Median | Smallest to largest |
| --- | ---: | ---: |
| Input to disk checks | 14.59 | 14.14 to 15.40 |
| Disk checks to switch marker | 74.25 | 70.33 to 79.95 |
| Switch marker to PID 1 | 0.92 | 0.85 to 1.31 |
| PID 1 to application stamp | 21.05 | 19.34 to 22.95 |
| Whole interval | 110.66 | 105.91 to 116.41 |

Pair the clocks on each start. At about 13 s, after collecting
the sample, write four short numbered lines at debug level to
`/dev/kmsg`. For each write take `CLOCK_BOOTTIME` immediately before
and after. Read back the matching sequence from the kernel log.
Subtract the later reading from the log time for the lower bound
on the offset. For the upper bound subtract the earlier reading
and add 1 µs for truncation. Intersect the four intervals.

The log ran 1.776 to 2.963 ms ahead across these starts. The windows
were 13 to 14 µs wide. Use their midpoints for the first and third
rows. This assumes the offset held since startup. Check for suspension
and a difference in clock rates first. In these measurements the
ordinary monotonic and raw clocks agreed to within 0.01 ms. The
whole-ms menu mark still limits the first row. An offset from a
different start would erase much of the interval at the switch.

### What runs together after the switch

These are the same **three measured starts of build 45**. Within each
cell the first value is the start and the second is the exit in ms
relative to PID 1's log. These lines print only whole milliseconds.
They are separate from the more precise boot-time intervals above.
A service's exit can follow its useful work by a long time.

| Job | First | Second | Third |
| --- | ---: | ---: | ---: |
| Game views (`bird-mounts`) | 8–36 | 9–35 | 9–48 |
| Read files for settings (`bird-warm`) | 8–11 | 10–13 | 9–13 |
| Restore device records (`bird-dev`) | 8–14 | 10–14 | 10–14 |
| Other mounts (`rocknix-automount`) | 9–12 | 10–13 | 10–12 |
| `rocknix-autostart` | 15–89 | 16–104 | 17–101 |
| USB link | 88–550 | 101–556 | 98–556 |
| Hardware database | 93–107 | 110–119 | 102–114 |
| Files for a first game | 90–644 | 107–622 | 102–655 |
| Replay device events | 644–935 | 623–907 | 656–932 |
| Crash log | 936–969 | 908–952 | 933–967 |
| Bluetooth | 936–958 | 908–933 | 933–950 |

The first `bird-warm` in the service table is `bird-ready warm`.
It runs later than the early archive's reader of the same name.
The device records were last among the early one-shot jobs that
hold up autostart. Its application stamp came **18.798, 20.211
and 20.258 ms from entry to PID 1**, while the views were still
being set up. A dependency on the **exit** of autostart would move
later work much farther from the first press than a dependency on
the stamp.

### A directory lookup in the handover

The line labeled “prepare the root” spans more than one operation.
In the shell the order is to open the settings on storage for the
menu, wait for its reply, move the live mounts and find the modules on
SYSTEM. A process reading SYSTEM to help a later consumer can make
the small final lookup wait.

The following **measured times** are from a separate experiment on
the handheld. The memory trial used the files from build 44 and the
guard in [the split kernel](KERNEL_SPLIT.md). Four additional kernel
log messages divide the step. The three configurations ran three
times each, once in each position. Each column gives a median in ms.

| Within the handover | Ordinary readers | Five reader changes | Also `early_warm=3` |
| --- | ---: | ---: | ---: |
| Join the worker that announces storage | 3.720 | 3.770 | 3.290 |
| Move mounts | 3.659 | 4.325 | 3.526 |
| Get the running kernel release | 0.359 | 0.352 | 0.373 |
| Check the module directory and PID 1 | 9.284 | 9.663 | 0.070 |
| Check the final paths and disarm the watchdog | 0.414 | 0.409 | 0.268 |
| Whole preparation | 18.213 | 17.488 | 7.584 |
| Menu to applications, including that step | 112.965 | 109.700 | 99.591 |

The check of modules and PID 1 took 0.067 to 0.074 ms with the new order. It varied
from 1.240 to 11.833 ms with the usual order. Only the application
interval tells us whether another reader had to wait instead. The
extra messages also do work, so compare ordinary runs without those
messages separately below.

### Counting the card commands

Here is one **emulated** reference start with the regular switches.
The H700 board reads a synthetic 2 GiB card. BIRD has 1 KiB clusters.
The test uses the early files and storage format of build 44, a
retained SYSTEM, a clean data volume and the ordinary shell. The disk
and the computer running the emulator affect the times. Use the
physical measurements above to judge what a person would notice.

Start at the first menu frame with input. Pair the virtual counter
with a boot time and a kernel message. Convert [the card's virtual
time](EMULATED_CARD.md#the-clock-in-the-command-trace) to the same
ticks before assigning each command to the row in which it started.
A request can finish in another row. Each pair is **commands / sectors**.
Classify Linux reads by both address and length in the linked block
table. Include the block that began at each shared sector. Other reads include the
filesystems, the menu and any service running alongside that row.
A zero can mean the program found a page in memory.

| Stage | From menu, ms | Duration, ms | Other reads | Late kernel reads | Writes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Until the script checks the disks | 0.00 | 21.46 | 0 / 0 | 4 / 211 | 0 / 0 |
| Wait for the partitions | 21.46 | 0.00 | 0 / 0 | 0 / 0 | 0 / 0 |
| Check the label and wait for the reader | 21.46 | 33.44 | 6 / 208 | 6 / 309 | 0 / 0 |
| Check BIRD | 54.90 | 40.69 | 9 / 88 | 8 / 469 | 0 / 0 |
| Mount BIRD | 95.59 | 18.68 | 2 / 25 | 6 / 312 | 0 / 0 |
| Card mode and grow decision | 114.27 | 0.99 | 1 / 31 | 0 / 0 | 0 / 0 |
| Select and verify the hook, then enter it | 115.26 | 25.09 | 7 / 782 | 1 / 2 | 0 / 0 |
| Start the data mount | 140.35 | 4.35 | 0 / 0 | 0 / 0 | 0 / 0 |
| Verify the runtime, beside data | 144.70 | 23.73 | 2 / 240 | 0 / 0 | 0 / 0 |
| Wait for the image paths | 168.43 | 4.48 | 3 / 112 | 0 / 0 | 0 / 0 |
| Binds and return from the hook | 172.90 | 27.48 | 21 / 272 | 0 / 0 | 0 / 0 |
| Mount SYSTEM and enter the storage step | 200.38 | 15.30 | 14 / 120 | 0 / 0 | 0 / 0 |
| Open storage | 215.68 | 40.39 | 0 / 0 | 0 / 0 | 0 / 0 |
| Join folders | 256.07 | 52.39 | 9 / 1385 | 0 / 0 | 0 / 0 |
| Splash and update check | 308.46 | 3.93 | 1 / 256 | 0 / 0 | 0 / 0 |
| Root, storage notification and menu reply | 312.40 | 53.37 | 12 / 2472 | 0 / 0 | 0 / 0 |
| Last steps before the switch | 365.77 | 7.95 | 1 / 256 | 0 / 0 | 0 / 0 |
| Through exec to PID 1’s first mark | 373.71 | 4.92 | 0 / 0 | 0 / 0 | 0 / 0 |
| PID 1 through machine ID | 378.64 | 19.62 | 0 / 0 | 0 / 0 | 0 / 0 |
| Wait for deferred files and drivers | 398.26 | 0.16 | 0 / 0 | 0 / 0 | 0 / 0 |
| To first service dispatch | 398.42 | 3.22 | 0 / 0 | 0 / 0 | 0 / 0 |
| Dispatch, device records and storage check | 401.64 | 26.00 | 2 / 16 | 0 / 0 | 0 / 0 |
| Publish the application contract | 427.64 | 29.17 | 8 / 144 | 0 / 0 | 0 / 0 |
| **Menu to observed file** | 0.00 | 456.81 | 98 / 6407 | 25 / 1303 | 0 / 0 |
| Views | 401.64 | 94.00 | 17 / 303 | 0 / 0 | 3 / 3 |
| Devices | 403.64 | 20.00 | 0 / 0 | 0 / 0 | 0 / 0 |
| Storage check | 408.64 | 11.00 | 0 / 0 | 0 / 0 | 0 / 0 |
| After publication until autostart ends | 456.81 | 54.83 | 9 / 303 | 0 / 0 | 4 / 4 |
| Until the menu sees storage | 0.00 | 329.00 | 79 / 4311 | 25 / 1303 | 0 / 0 |

In this trace the last command for late code came at 927.235 ms
on the card clock, or 942.312 ms on the counter. Linux recorded
the last block in place at 943 ms. The first write in the interval
beginning at the menu came 17.764 guest ms **after** the observer
saw the file. Three commands began within 0.25 ms of an intermediate
mark. Clock pairing, whole milliseconds in some records and the
cost of writing a log message can move such commands to the next
row. The table accounts for traffic during a stage. It cannot assign
every request to the program that issued it.

The rows after the subtotal can overlap one another and the rows above.
In particular, the six views can finish after the application file
appears. A launch needing the views still has to wait for them. The
observer sees publication after the rename and a wakeup. A file's
timestamp, the end of the publisher, adoption by the supervisor and
the first successful use of a service can all differ.

**When can a client connect?** The test observer in two separate
H700 starts tried each stream socket after seeing the application
file. It sent no messages. Each time, seatd took the first connection,
6.14 and 10.26 ms after the observation. PipeWire's socket path
was still missing at 451.23 and 464.26 ms. The first successful
connections came at 460.21 and 471.05 ms, on attempts 60 and 65.
These are guest times. The spacing between attempts limits their
precision. Accepting a connection says nothing about when the first
sample will reach the speaker. A program needing sound at once can
still have work ahead of it after the application stamp.

**Names, sizes and contents.** There is no longer a separate pass
through every loose file. In the fixture the manifest is 11,900
bytes, read twice. The checker verifies the 15,398-byte hook before
running it. The runtime check covers the 2,706-byte storage script
and the 385,024-byte pack. The 852,848-byte background contributes
a size check. These are input sizes, not card traffic.

In two other ordinary guest starts, the checker recorded six times in
memory and printed them at exit. In the first it took 4.57 ms to read
and parse the hook's inventory and 0.55 ms to check and report the
hook. On the runtime call the inventory took 2.56 ms, the handover
and size checks 0.39 ms, reading and hashing the files 4.55 ms and
mounting the pack through return 13.31 ms. On the second runtime
call the four parts took 1.43, 0.44, 4.11 and 13.75 ms. These are
emulated times. They split the work that the installed build records
together. They cannot be subtracted from a handheld time.

## What could change, ranked

The order weighs **time that can still move** against the cost of
making the change reliable. It uses the intervals on build 45 and
the separate [paired trials](#publication-and-taking-over-the-menu).
The [22 earlier proposals](#what-became-of-the-22-proposals) keep
their original numbers below. Several steps use the same card. Their lengths set limits on
possible savings. Do not add the estimates.

1. **Start the deferred files earlier.** Waiting for files and drivers
   took 4 to 6 ms on build 45. Starting the existing work after 20 ms
   left 0.04 ms at the join in the paired experiment with the new
   lookups. No service went past an unfinished tree. The main risk
   is a slow menu start overlapping the new work. Check the usable
   frame first, then the join and the first choice.
2. **Find the final SYSTEM paths earlier.** The handover took 8 to
   23 ms. The module directory alone could take almost 12 ms to
   find behind other reads. At the opening of storage ask the same
   reader for that directory and the path and contents of PID 1.
   Keep the check at the switch. In the same experiment this left
   7.53 ms for the whole preparation in the median. The two changes
   together gave the clearest advance in publication.
3. **Reach storage sooner.** BIRD's short check took 13 to 14 ms.
   Release selection, verification and the remaining wait for DATA
   took about 18 ms. Opening the storage image and setting up its
   folders took about 14 ms more. One program can combine the
   ordinary steps. The native continuation reached storage earlier
   even though its short check took longer. There is more to prove
   here. A refusal must undo every reader and mount that it started.
   A preexisting clean note could miss a change made with the card
   in a computer. Keep the full verifier and the repair path.
4. **Reduce repeated reads.** The early helpers can do the same
   checks and issue the same useful hints with fewer instructions
   and calls. They had less effect on publication. Extending the
   parallel mount through the binds would change what a failed
   verification has to undo for only about 4 ms of exposed waiting.
   Keep the work on DATA that can overlap a check separate from
   anything that uses its result.
5. **Finish the last service a choice needs.** From dispatch to the
   profile publication took around 9 ms. Device records finished
   last among the early one-shot jobs holding up autostart.
   A choice can need those records and the audio socket on its first
   frame. Moving a job to a launch that immediately needs it can
   move the delay to the first press.
6. **Keep the gate at the last successful check.** From profiles
   to application publication took about half a millisecond. Moving
   the stamp cannot make a directory, socket or setting appear.
   For a choice that needs the supervisor, the larger remaining
   interval comes **after** the stamp. Time that choice all the
   way through adoption and the first action.

## What the switches do

All the experiments below are **off**. The card format, trust rules,
settings, timeouts for ordinary mounts and paths for repair stay
the same. The menu does no extra setup. The numbers in this section
are counts from the specified programs and fixtures.

| Setting in the build | Ordinary setting | What the experiment changes |
| --- | --- | --- |
| [`early_seal_reads=1`](../tools/system/early-fatseal.c) | 0 | Both settings now read the reserved sectors in one request and preserve the check order. This switch loads a word at a time on little-endian machines. The reader that only asks for pages can omit the calculation whose result it discards. |
| [`early_ahead=2` or `3`](../tools/system/early-ahead.c) | 1 | Ask for the selected release directory on the data partition. At 3 also remember the location of MUOS and up to ten neighboring folders on the first walk. Ask for the neighbors after the release. |
| [`early_ahead_events=1`](../kernel/rocknix/stock-root/bird-wait-tf1.c) | 0 | When a partition is missing, watch `/dev` and try again before waiting. Use the same remaining half second for both names. Close the watch when both open. A failure to open both leaves no mark, so `/init` can stop the reader. |
| [`early_tables=3`](../tools/system/early-tables.c) | 2 | Keep the last inode-table page while reading the storage lists. Reuse it only after a complete read. Combine overlapping requests for nearby data. No cache survives the early reader. |
| [`BIRD_NAME_INDEX=1`](../kernel/rocknix/stock-root/bird-release-verify.c) | 0 | Group possible duplicates by length and last byte. Compare the full names in each group. Borrow the file buffer during parsing, before reading any payload into it. The same rule applies across packed and loose files. |
| [`early_warm=3` or `4`](../tools/system/early-warm.c) | 2 | After storage opens, look up the modules and final PID 1 on SYSTEM before reading settings. Order 3 also reads the program early. Order 4 leaves its contents until after settings. |
| [`early_script_folder=1`](../tools/system/early-warm.c) | 0 | Open the final folder before `/init` moves `/flash`. Request the two scripts at their usual time. Retry if the folder was unavailable. |
| [`files_sooner=1`](LINUX_BEFORE_MENU.md#files-after-the-menu) | 0 | Try the existing deferred work after 20 ms instead of 100. PID 1 still waits for completion and services still see the same files. This is independent of moving folders with `tree_later`. |
| [`early_onward=1`](../tools/system/early-onward.c) and [`ONWARD = 1`](../kernel/rocknix/provision/payload.py) | Both 0 | Let the native program handle an ordinary start. Keep its fallback to the script. |
| [`onward_order=1`](#two-waits-in-the-native-continuation) | 0 | Move six kernel functions into reach by the first mount. |
| [`BIRD_REST_SHELL=1`](#when-a-parsed-script-is-first-needed) | 1 | Let the reduced shell load the repair and update functions. |

The `early_` settings are in [early.sh](../tools/system/early.sh).
Set `BIRD_NAME_INDEX` when compiling the verifier, including its
copy in the optional native program. [kernel.sh](../tools/system/kernel.sh)
selects the file creation delay and the kernel link order.

### Counts independent of elapsed time

- **FAT.** With 32 reserved sectors the check reads 31 before the seal.
  Each of the two programs makes one such call instead of 31. This saves
  60 calls in the ordinary build. The same bytes still reach the checker. In one 1 KiB cluster
  fixture the digest covered 68,224 bytes. The GCC 14 inner loops for
  8 bytes went from 22 instructions in each program to 13 in the checker
  and none in the reader. That is 264,368 fewer instructions in those
  loops. It says nothing about time spent in the kernel.
- **Folders.** The selected-release test goes from nine `pread` calls to
  five on its data volume. A malformed name or a full list can lose a
  hint. It cannot authorize a mount or select a release. Read-ahead
  remains optional and the later user of each file opens it normally.
- **Storage.** In two ext4 fixtures with 900 files, 219 `pread` calls
  become 52. The 260 hints become 40 and 42 respectively, covering
  the same pages. One call can hit memory. Counting these as card
  reads would overstate the saving.
- **Verifier.** With 29 ordinary entries and 69 packed entries, the
  original duplicate check visits 406 pairs before entering the hook
  and 4,753 during the full parse. The index leaves 10 and 111
  candidate pairs. A collision still requires an exact comparison.
  Both paths check the manifest, the record of the running hook, all
  required lengths and the same digests.

### What ran on an emulated H700

In a clean guest start, the following are **executed A64 instructions
in each user program**, including the system call instruction. The
kernel's work on the call is outside this count. Columns compare the
ordinary early programs with all five reader and verification changes
together. Both used the guard and the ordinary delay for file creation.

| Program | Instructions before | After | System calls before | After |
| --- | ---: | ---: | ---: | ---: |
| `bird-ahead` | 200,244 | 8,473 | 105 | 67 |
| `fsck.vfat` | 201,611 | 123,103 | 54 | 24 |
| `bird-tables` | 155,107 | 134,129 | 486 | 98 |
| Release verifier, twice | 541,675 | 491,103 | 93 | 93 |

These counts used a 1 KiB cluster BIRD partition, a synthetic data
volume, a retained SYSTEM and a storage image. The emulator ran the
real shell, helpers and supervisor. Its SYSTEM is a comparable image,
not a byte match for the handheld. The test counted instructions by
executable page as the emulated CPUs ran. The two calls to the
verifier include the script and runtime checks. With the new
verification alone the guest took 491,103 instructions. Other
schedules changed some totals by one. An I/O hint can return early
or retrieve many pages. The system call count cannot say how many
sectors the card read. Only a trace of card commands can do that.

### From the first init to the final one

For the four configurations compared on the handheld, start the
exact trial volumes again in the H700 guest. Keep the same synthetic
disk, with the readiness observer only on that disk. Use one TCG
thread for all four cores in QEMU 8.2.2, `-icount shift=2,sleep=off`.
[The counter](../tools/cloud/README.md#user-instructions-before-pid-1-takes-over)
starts at the first instruction of `/init`. Finish
immediately before the first instruction of the final PID 1. Check
the two instructions at the first entry point and both of the
first two instruction sequences at the second against the linked
executables. Reject a stop without the second sequence on the same
core. Later invocations of the same program add nothing.

For these links the entry addresses were 0x210598 and 0x2105b0 for
the two early programs, then 0x4020e4 for the supervisor. Register
a callback for each instruction below the kernel mapping. Count the
executions, including any restarted instruction, on **all** cores
in that interval. Count `svc #0` separately. This includes the menu
and children of the shell. It excludes work inside Linux, including
the service of a system call. Bracket the card command trace with
the same two callbacks. Require the real check of BIRD, all the late
reads, input and application publication. Reject any watchdog reset,
card warning or timing restriction violated in the emulated card.

Each row gives medians of three **emulated** runs with the range
where it varied. Ordinary reads are commands to the synthetic disk,
including SYSTEM. Trial reads go to the temporary boot volume.
Count the request at issue. Outstanding reads can straddle either
boundary. Sectors are 512 bytes.

| Guest from early init to the supervisor | Instructions | Calls | Ordinary reads | Sectors | Trial reads | Sectors | Writes | Sectors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Ordinary | 16,334,486 (16,333,546–16,340,790) | 4,381 (4,313–4,411) | 75 (74–75) | 3,519 (3,263–3,519) | 47 (45–49) | 2,518 (2,396–2,635) | 0 | 0 |
| Guard | 16,335,715 (16,334,582–16,337,782) | 4,388 (4,290–4,457) | 76 (76–77) | 3,775 (3,775–4,031) | 62 (61–63) | 3,332 (3,295–3,396) | 0 | 0 |
| Files and lookups | 16,334,902 (16,333,549–16,335,107) | 4,291 (4,283–4,341) | 73 (71–73) | 3,519 (3,007–3,519) | 61 (59–65) | 3,295 (3,189–3,499) | 0 | 0 |
| Native | 3,601,310 (3,600,456–3,602,186) | 1,755 (1,751–1,783) | 69 | 2,647 | 49 (49–55) | 2,630 (2,630–2,960) | 0 | 0 |

The native path ran about 12.7 million fewer user instructions in
this interval. It also moved work between processes. The other
three rows have overlapping instruction ranges. The early program
can give way to PID 1 at different points in the background reads
of the split kernel. The totals below include those reads.

All four trial volumes took 90 read commands through the end of
the late code. The ordinary one took 9,351 sectors. With the guard
it took 9,350, also with files and lookups. The native continuation
took 9,373. Its first archive added 23 sectors before the jump to
Linux. These are totals, including the trial reads in the table.
See [the kernel count](KERNEL_SPLIT.md#cost-on-a-start-without-a-fault)
for the sectors in each part.

### A folder that can move

After the first three folders are open, the reader can use those
handles even when `/init` moves the mounts. It used to open
`/flash/bird` only at the very end. If `/flash` has moved into
the new root by then, both requests for shell scripts can be lost.
The shell still opens them normally later. The cost is a lost
opportunity to overlap reads.

[The host test](../kernel/rocknix/tests/test-early-warm.py) moves
the folder at the first lookup. With `early_script_folder=1` the
helper gets a handle to the folder up front. `first-frame-prep.sh`
and `supervisor.sh` stay last in the queue and both are requested.
If the folder was absent, the helper still tries its name at the
old point. It never creates the folder.

Here are counts on the **emulated H700** with the ordinary readers
and the split-kernel card guard. The same three orders ran with the folder
opened in advance. Count only the user instructions and system calls
in the early archive's `bird-warm`. Each row comes from one start.

| `early_warm` | Open the folder last, instructions / calls | Open it first, instructions / calls |
| ---: | ---: | ---: |
| 2 | 1,503 / 150 | 1,588 / 158 |
| 3 | 1,552 / 152 | 1,637 / 160 |
| 4 | 1,540 / 152 | 1,625 / 160 |

The eight extra calls are two sets of open, seek, read-ahead and
close. The earlier open alone need not add calls. When the late open
succeeded in another start at setting 4, the helper also made 160
calls, in 1,623 instructions. In these builds the trial volume's
90 commands read 9,350 sectors for all six rows and columns. This
counts the loader and late kernel reads, including the trial watchdog.
It says nothing about hits in the page cache for the two scripts.

### Changing one part on a handheld

Use the same pair of build 44 archives and the same whole kernel
on one RG34XX-SP at 150 MHz. Start each temporary image from memory
and return to the selected system between trials. Leave the loader
alone. Time from the jump into the loader used for the trial
(`uboot_init_f`). A smaller number here than in the ordinary restarts
above is mostly a different origin. Do not subtract the two tables.

The following are **measured medians**, three starts per row in each
set. They pick candidates to compare again. The median interval can
differ from the difference of the medians. All rows include the
split card guard. “Unchanged” means just that guard. The order
numbers are settings of `early_warm`. Opening the folder uses
`early_script_folder`. The read group includes the shorter seal reads,
`early_ahead=3`, partition events, `early_tables=3` and the verifier
index. Earlier files means `files_sooner=1`. The native continuation
uses `early_onward` and `ONWARD`. The repair script uses
`BIRD_REST_SHELL=1` on a normal path that needs no repair.
The times are ms. “Input” is the first visible frame with input.
“Stamp” is the application timestamp.

| Set | Change from guard only | Input | Storage | Stamp | From input to stamp |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | Unchanged | 104.39 | 177.39 | 217.14 | 110.51 |
| 1 | Read group | 105.93 | 175.93 | 215.61 | 109.69 |
| 1 | Read group and order 3 | 102.48 | 173.72 | 202.64 | 100.59 |
| 1 | Earlier files | 104.06 | 174.01 | 210.57 | 107.39 |
| 1 | Read group and native | 105.67 | 167.67 | 206.47 | 100.79 |
| 1 | Read group, native and earlier files | 106.20 | 171.20 | 197.15 | 92.94 |
| 2 | Unchanged | 103.85 | 176.20 | 216.49 | 115.29 |
| 2 | Order 3 | 104.28 | 175.79 | 204.87 | 101.56 |
| 2 | Order 4 | 105.64 | 175.54 | 211.11 | 107.28 |
| 2 | Open folder | 103.77 | 176.39 | 216.83 | 113.06 |
| 2 | Folder and order 3 | 106.67 | 178.67 | 208.72 | 101.93 |
| 2 | Folder and order 4 | 104.08 | 177.08 | 214.77 | 112.60 |
| 3 | Earlier files | 103.13 | 175.13 | 208.56 | 104.05 |
| 3 | Earlier files and order 3 | 105.64 | 176.64 | 198.39 | 94.83 |
| 3 | Earlier files and order 4 | 104.06 | 176.06 | 201.20 | 98.69 |
| 3 | Earlier files, read group and order 3 | 104.37 | 177.37 | 200.82 | 96.45 |
| 3 | Earlier files, read group and order 4 | 103.71 | 172.71 | 199.70 | 93.86 |
| 3 | Earlier files, read group and native | 106.26 | 167.26 | 198.94 | 91.59 |
| 4 | Unchanged | 105.12 | 177.19 | 217.36 | 113.39 |
| 4 | Repair script | 104.65 | 174.79 | 214.75 | 110.09 |
| 4 | Native | 103.21 | 165.16 | 202.36 | 99.85 |
| 4 | Native and earlier files | 104.22 | 166.22 | 197.98 | 93.85 |
| 4 | Native, earlier files and order 3 | 106.23 | 168.63 | 200.48 | 94.25 |
| 4 | Same with open folder | 105.89 | 171.30 | 207.17 | 103.45 |

### Publication and taking over the menu

A separate comparison put the ordinary start, the guard alone and
the two candidates in the same set. Each candidate includes the
guard. **Files and lookups** turns on `files_sooner` and
`early_warm=3`. **Native** turns on `early_onward` and `ONWARD`
with the usual timing for deferred work. The guard alone is the
control for both. This keeps the startup changes separate from
card recovery.

There were 12 sets of four measured starts from memory. Each
configuration ran three times in each place. Each possible pair
of different configurations ran three times in that order as
neighbors within a set. Each trial returned to the installed
system. Each used the short check and finished all 79 late reads
without a card error.

The first three columns of numbers give medians in ms on the
trial clock. The last two give the median of the changes **within
each set**, in ms. A negative value means earlier or shorter.
The bounds in parentheses are the third and tenth changes in
order. For 12 independent pairs with a common continuous median
this interval has 96.14% coverage by the sign test. These trials
share a card and some timestamps have coarse steps. Treat the
intervals as a guide to variation on this unit.

| End point or interval | Guard | Files and lookups | Native | Change with files and lookups | Change with native |
| --- | ---: | ---: | ---: | ---: | ---: |
| Menu with input | 105.19 | 102.82 | 104.26 | -2.06 (-3.10 to -0.78) | +0.05 (-1.66 to +1.47) |
| Storage in menu | 176.19 | 176.50 | 165.90 | -0.96 (-3.05 to +1.84) | -9.59 (-13.77 to -8.00) |
| Application stamp | 212.82 | 198.66 | 203.09 | -14.82 (-19.43 to -12.31) | -12.41 (-17.29 to -6.51) |
| Menu to applications | 108.61 | 95.19 | 98.53 | -14.20 (-18.17 to -10.19) | -9.63 (-16.56 to -5.23) |
| Adopts menu | 313.25 | 308.29 | 304.40 | -0.28 (-9.42 to +0.94) | +0.08 (-10.91 to +8.47) |
| Stamp to adoption | 94.96 | 111.00 | 104.93 | +12.53 (+10.64 to +19.36) | +9.02 (+3.09 to +16.85) |
| Supervisor's first log to adoption | 50.00 | 60.00 | 55.00 | +5.00 (0.00 to +10.00) | 0.00 (0.00 to +10.00) |
| Menu to adoption | 208.00 | 204.00 | 201.50 | +2.00 (−9.00 to +4.00) | −1.00 (−11.00 to +7.00) |
| Last block | 972.27 | 988.83 | 975.59 | +18.19 (-96.02 to +83.89) | +14.68 (-68.99 to +74.72) |

**Which change to try first.** Files and lookups brought publication
forward in all 12 comparisons with the guard. The smallest gain was
10.30 ms. The median paired change was −6.67 ms preparing the new
root and −6.16 ms at the join for files and drivers. The join itself
took 0.04 ms in the median. The work still ran. More of it finished
before PID 1 needed it. The interval from input to storage changed
by +1.00 ms (−1.00 to +3.00). Most of the gain came after storage.

Against the ordinary start with **all** the switches off, including
the guard, this combination moved publication forward by a median
17.53 ms (8.21 to 21.01 earlier), also in all 12 pairs. The change
at the usable menu was −1.04 ms (−2.93 to +0.99). Do not count the
apparent change at the menu against the guard alone as an additional
saving. The timer starts near the launch of `/init`.
Nothing waits for the first frame before that timer expires.

**Native** brought storage forward in all 12 comparisons with the
guard and publication in 11. The last of these changes ranged from
19.86 ms earlier to 2.23 ms later. It brought storage forward even
against files and lookups. Publication was later in ten of those
pairs, by a median 4.29 ms across the 12. It added 2.05 ms to the
interval for the short check and 3.40 ms to the longest wait by
a core for late code, both medians against the guard and both
longer in every pair. These intervals can overlap. Together with
the extra sectors at the front and the larger set of refusal paths,
this leaves native behind the simpler change.

**Where the gain ends.** The supervisor records its first line and
the adoption of the running menu in 10 ms steps. Neither change
consistently advanced adoption. The interval from stamp to
adoption got longer in all 12 pairs with files and lookups, and
in 10 of 12 native pairs. That can happen simply because the
stamp moved forward. The first line of the supervisor came earlier
in nine of the 12 pairs with files and lookups, a median change
of −9.24 ms (−10.77 to +0.86). Its subsequent work includes parsing
the rest of the script and accepting the first frame. The log's
resolution limits how much of that difference we can assign to
the script itself. A choice already waiting
can sometimes go to [the first-game path](../tools/system/bird-first.h).
A choice that needs the shell can still wait through the saved time.
Publication, a first picture and sound each need their own evidence.
Keep both settings off.

### Two waits in the native continuation

The [native program](../tools/system/early-onward.c) puts the storage
readers in a process group. If a check fails, it can stop the group
without killing an unrelated reader. The native path also uses
`CLONE_VFORK` when it starts the program that handles clicks. The
parent waits for the child to start its program. Linux enters and
leaves the freezer accounting in `wait_for_vfork_done`. This wait
does not mean that the handheld went to sleep.

Match the `bird-late: missed` offsets to `_text` in the exact linked
`vmlinux`. The two addresses 0x686da0 and 0x6e95b8 were the entries
of `security_task_setpgid` and `cgroup_enter_frozen` in the original
order with the guard and either timer. They were present in **all 33 native starts** and **none of
120 starts through the script** in the
153 starts through this stage.
Each of the two functions lay in a different block that Linux still
needed from the card. Their linked sizes were 44 and 96 bytes.
The log reports the longest wait across all misses in a start. It
cannot give the cost of those two waits separately.

Dropping the process group would leave readers behind on a refusal.
Letting the parent continue as soon as the child is created would
allow the mounts to move before the child has copied the program.
The trial keeps both properties and changes the link order.

In two pairs on a handheld, moving the system call,
`security_task_setpgid` and the two ends of the freezer wait
stopped both original misses. In both pairs a core then waited for
`cgroup_update_frozen`, at 0x6e94b0 in the new link. The longest
wait in those two starts was 3.50 and 3.46 ms. The first four
functions were insufficient.

To find the next call, count executed instructions in each kernel
function on the emulated board, from the first entry into `/init`
to the first entry into the supervisor. Without `Bird/state/click-level`
the native program calls `setpgid` twice and skips the child.
With clicks selected and a synthetic saved mixer control, the trace
includes two calls to `security_task_setpgid`, one each to
`cgroup_enter_frozen` and `cgroup_leave_frozen`, and two each to
`cgroup_update_frozen` and `cgroup_update_frozen_flag`. Both
updates run even when nothing is frozen. This test measures the
path to start the child. It cannot establish that a click is audible.

`onward_order=1` passes `--onward` to
[the linker script generator](../tools/kernel-split/order.py).
It places these six functions, including the system call, with
the code for the first mount. It keeps any earlier position already
in the list. The switch is off. Relinking with it off reproduced the
ordinary guarded image and late list byte for byte.

### When the device directory moves

The native program starts the click player with `CLONE_VFORK`. As
soon as the child's exec succeeds, the parent can move `/dev` and
then `/run` to the new root. The child runs **in** `/run` with a
relative path for its settings. It can still read its level and
remove its process ID. But a subsequent open of an absolute name in
`/dev/snd` can fail. The move can also fall between the opens of
the control device and the playback device.

**Emulated.** A test process got its settings and its own process
number, yet never printed its startup message on the serial device.
In a second run all eight absolute opens of `/dev/ttyS0` returned
`ENOENT` even though each lookup from the moved directory found
the same device. This is evidence about path lookup. The H700
test has no speaker.

[The switch](../tools/system/bird-click-device.h) is off. With
`BIRD_CLICK_DEVICE=1` build the native program and `bird-click`
together. The child opens `/dev` before exec. It passes the handle
on descriptor zero in place of `/dev/null`. The player uses that
directory for **both** opens. The script uses absolute names as
before. There is no wait for the player to start playing. Keeping
a path to the old root, adding a sleep or relying on the new root
already being visible would still leave an order unaccounted for.

The [sound model](../tools/sound-model/README.md) counts 15 orders
of the two moves and four file operations. Holding just the working
directory misses at least one device in 12. Holding both directories
misses none. A host test checks the descriptor used for each open
and the order of claiming the speaker, restoring the level and
releasing it. A guest test opens the serial device again after
the new PID 1 has announced the move. Both tests failed on the
previous code. Both passed with the switch on.

**Size.** The static AArch64 click player built with Clang went
from 4,800 to 4,856 bytes. With the switch off it matched the
original byte for byte. The GCC 14.4 native continuation occupied
25,320 bytes with either setting and either reader. Its off links
also matched the originals. The paired timings above and below used
the original player. There is no handheld sound result here.

#### Bringing all six calls forward

A new comparison used ten pairs of the native start. The order
reversed inside each set of two pairs. The first configuration
alternated across the five sets. The early files and the timer
were the same. Each configuration ran first five times.
The first two columns give medians on the trial clock. The next
column gives the median change within pairs and the bounds use
the second and ninth changes in order. With independent differences
and a common continuous median the coverage would be 97.85%.
The same cautions about one card and the coarse log apply.

| Measured in ms | Native | Reordered | Paired change | Bounds | Earlier or shorter |
| --- | ---: | ---: | ---: | ---: | ---: |
| Menu with input | 104.69 | 103.50 | -0.13 | -3.56 to +2.76 | 5/10 |
| Storage in menu | 165.70 | 161.39 | -3.41 | -8.23 to -2.99 | 9/10 |
| Application stamp | 203.39 | 196.49 | -5.17 | -14.26 to +0.68 | 8/10 |
| Adopts menu | 312.68 | 303.65 | -4.90 | -18.23 to +1.94 | 7/10 |
| Last block | 942.53 | 929.15 | -31.05 | -52.68 to +11.11 | 7/10 |
| Longest wait for code | 3.53 | 1.19 | -2.19 | -3.49 to -1.35 | 9/10 |

The ordinary native order missed both `security_task_setpgid` and
`cgroup_enter_frozen` in all ten starts. The new order missed
neither. In seven starts it still had to fetch the block containing
`futex_init` at 0x302000. This was the first block after the middle,
before the native continuation. The original order needed to
wait for that block twice.

One of the ten reordered starts waited 4.802 ms for `ovl_inode_test`
at 0x7ef120. This 16-byte comparison belongs to the overlay
filesystem. That was the longest wait in the entire set. It did
not recur. Two of the reordered starts had no misses. The order
removed specific waits and brought storage forward reliably in
this set. The bounds for publication and for adoption still span
zero. The comparison includes the start with the long wait.

#### Earlier files with the reordered kernel

Can the two gains be added? Compare the script with earlier files
and lookup order 3 to two native configurations. Both native paths
use the six earlier calls and the earlier files. One uses the usual
lookup order 2, the other uses order 3. The card guard is on in
all three. Each of the six orders of these three starts ran once.

The first three columns give measured medians in ms from the trial
jump. Each of the last two gives the median paired change against
the script, then the count of sets with an earlier or shorter time.

| End point or interval | Script | Native, order 2 | Native, order 3 | Change at 2 | Change at 3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Menu with input | 102.99 | 104.39 | 104.85 | +1.45 (2/6) | +1.35 (0/6) |
| Storage in menu | 174.49 | 162.38 | 162.10 | -11.84 (6/6) | -13.16 (6/6) |
| Application stamp | 198.53 | 193.14 | 195.62 | -3.26 (5/6) | -2.58 (4/6) |
| Menu to applications | 95.33 | 89.94 | 89.44 | -4.94 (5/6) | -3.92 (5/6) |
| Storage to applications | 23.11 | 30.61 | 31.95 | +8.79 (0/6) | +10.08 (0/6) |
| Adopts menu | 313.14 | 303.66 | 297.66 | -5.70 (5/6) | -14.16 (6/6) |
| Last block | 939.50 | 932.74 | 957.14 | -1.00 (3/6) | +21.54 (2/6) |
| Longest wait for code | 0.00 | 1.47 | 0.00 | +1.33 (0/6) | 0.00 (1/6) |

Bringing storage forward did not save the same time at the
application stamp. From storage to that stamp took **longer in
all 12 comparisons**. The stamp itself ranged from 8.07 ms earlier
to 5.37 ms later with order 2, and from 8.98 ms earlier to
4.17 ms later with order 3. Changing the reader order alone in
the native pair made the stamp earlier in three of six.

With order 3 the native program gave earlier adoption in all six,
on a log that advances in 10 ms steps. But the first usable menu
came **later in all six**, by 0.28 to 6.74 ms. Do not adopt that
combination on the strength of the storage or adoption times.
The script with earlier files and lookups has stronger evidence
for earlier publication. To choose between them, measure the
first accepted input and a real launch on the same run.

#### Instructions with and without menu sounds

A second count used the same endpoints with the additional
trace of kernel function addresses. Each row is **one emulated
start**. Compare the native orders on the same synthetic card.
For the rows with clicks on, start with the saved control described
above. Its directory entries and the child that opens the click
program can both affect the counts. A command outside this interval
still costs the card time.

| Path | Clicks | User instructions | Calls | Ordinary reads | Sectors | Trial reads | Sectors | Writes | Sectors |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Script, order 3 | Off | 16,335,165 | 4,351 | 72 | 3,263 | 63 | 3,396 | 0 | 0 |
| Script, order 3 | On | 16,390,517 | 4,387 | 76 | 3,522 | 67 | 3,609 | 0 | 0 |
| Native, ordinary link | Off | 3,602,371 | 1,765 | 69 | 2,647 | 57 | 3,077 | 0 | 0 |
| Native, ordinary link | On | 3,599,678 | 1,726 | 73 | 2,394 | 53 | 2,843 | 0 | 0 |
| Six earlier calls | Off | 3,599,983 | 1,717 | 69 | 2,391 | 51 | 2,742 | 0 | 0 |
| Six earlier calls | On | 3,602,266 | 1,799 | 74 | 2,706 | 51 | 2,742 | 0 | 0 |
| Also earlier files | Off | 3,601,413 | 1,709 | 68 | 2,447 | 42 | 2,305 | 0 | 0 |
| Also earlier files | On | 3,602,568 | 1,801 | 74 | 2,650 | 60 | 3,323 | 0 | 0 |
| Also earlier files and order 3 | Off | 3,600,652 | 1,702 | 75 | 2,391 | 63 | 3,481 | 0 | 0 |
| Also earlier files and order 3 | On | 3,601,593 | 1,767 | 70 | 2,393 | 68 | 3,668 | 0 | 0 |

### An early choice, all the way back to the menu

A separate H700 test used Input Tester. It needed the retained
archive, the running menu, the service that takes over the menu and
the real program on BIRD. It did not require a game. The test ran
only on the disposable card described above.

Add a temporary input program to the first archive. Start it only
in PID 1. The same program at `/init` can run a second time to wait
for storage. Time the keys from the first frame marker. Use
[early-press.c](../tools/bench/early-press.c) and the method in
[check-first-press.py](../tools/cloud/check-first-press.py).
From Play press Up twice and A for Settings. Go down five rows and
press A for Controls, then down three rows and press A. Require
the exit action for Input Tester, its own process and a working
connection. Hold B for 1.32 s. Require its exit record for the
hold, a successful result from the supervisor, the launcher back,
and a frame with input. Check all 14 key events in the guest log
(`printk.devkmsg=on` for the test). A press sent to the input device
leaves the switch and button driver untested.

**Emulated results.** All seven early choices made before
publication took effect once. These included the ordinary order,
the guard alone, files and lookups, and the four native paths.
In the three script cases the last A came before storage. It came
after storage in three native runs. In one native run both times
fell in the same millisecond. Two further control starts with later
keys also reached the program and came back. This checks the order and
the effect of the action. The guest clock and the extra observation
program cannot give a cost for that action on a handheld.

The version of SYSTEM matters even for a page that appears to belong
to the launcher alone. The older image used for the read counts lacked
the service that fills Profiles. Choosing it before or after the stamp
gave a loading row. That combination cannot check the Profiles page.

### When a parsed script is first needed

`BIRD_REST_SHELL=1` at [early archive assembly](../kernel/rocknix/build-stock-root-early-initramfs.sh)
is the default. The reduced BusyBox in the
early archive can supply `type` while omitting `command`. The original
wrapper used `command` both to load `/init-rest` and to look up the
function. A start that only needs the ordinary functions can pass
every time. A start that needs `force_fsck` can report a missing
function and still reach PID 1.

The changed wrapper checks the fixed script with `sh -n` before using
the dot builtin in PID 1. A missing or truncated script can otherwise
end that shell. Check the function with `type` and call it with the
original arguments. This opens no file on the ordinary path. Forcing
a check every time or adding an external shell utility would both cost
an ordinary start.

Exercise `--rest-shell` in [check-two-lines.py](../tools/cloud/check-two-lines.py).
Supply `--early-root` with the `early/root` directory produced by
[early.sh](../tools/system/early.sh). The general static BusyBox still
runs the fixture in SYSTEM. Use the actual reduced shell, its links,
musl and `fsck.fat` before the switch. Test both continuations, including
the native refusal. In `forced-repair` require a report from `fsck.fat`
for the first partition **and** a clean bit in the image before
starting it again. Reaching PID 1 on a second try cannot prove who
repaired the first one. The fixture starts the next boot separately.
It does not test a physical watchdog. This is the FAT volume with the
boot files. DATA has a different filesystem and needs its own check.

### What became of the 22 proposals

The numbers here are the row numbers from the original study. A row
already in the build is part of the new baseline. Its old saving cannot
be subtracted again.

| Row | Step | In the current recipe |
| ---: | --- | --- |
| 1 | Open the data side beside the release check | The data mount already overlaps the check. Extending that work through the binds, SYSTEM and storage (`TWO_LINES`) stays off. The old comparison below found no earlier publication. |
| 2 | Omit ext4's orphan file | [New storage images](STORAGE.md#storage-without-orphan_file) already omit it. An existing image keeps its format. |
| 3 | Take the six RetroArch views off the line | Done. PID 1 starts them separately. A game that uses them waits for them. |
| 4 | Check BIRD as one pack | [On](BIRD_PACK.md). The inventory check covers names, sizes and contents in one pass. |
| 5 | Compare settings beside the six mounts | Done. The mounts are no longer a prerequisite of the application contract. |
| 6 | Start PipeWire later | Left as it is. It starts after the views and device records. A game can need its socket immediately. |
| 7 | Start the codec in the early archive | Left out. The audio service owns the first open. See [sound](AUDIO_SESSION.md). |
| 8 | Copy the preceding logs after the menu | Done in `settle_logs`. The first lines go to memory. |
| 9 | Run a game beside the shell | [On for an eligible request already waiting](../tools/system/bird-first.h). PID 1 and the shell claim the same name exclusively. Later requests still go through the shell. |
| 10 | Ask early for the settings and files `bird-ready` checks | On in [bird-warm](../tools/system/early-warm.c) once storage opens. |
| 11 | Continue with bash, its library and the supervisor | On with `early_warm=2`. A shorter application wait alone does not tell when the shell has adopted the menu. |
| 12 | Ask early for the card's tables and folders | [On](../tools/system/early-ahead.c). These reads overlap the wait for the card and the check. Closing or repairing a partition must still work without the reader. |
| 13 | Read less shell text | [On](../kernel/rocknix/build-stock-root-early-initramfs.sh). A small native program starts the menu. The ordinary continuation still uses the shell. |
| 14 | Open storage without an immediate write | `late_super=1`. A change still requires the write. |
| 15 | Avoid walking the log directory to open it | `folder_links=1`. A large directory is a different workload from an empty seed. |
| 16 | Delay the free-space map | `map_later=1` in the kernel and the reader. A writer must still pay for it. |
| 17 | Group SYSTEM's directory reads | On. [Check the placement](../tools/system/check-start-lists.py) for the SYSTEM being timed. |
| 18 | Skip unrelated neighboring folders | On for the first level. The reader experiment above also skips the folders of unselected releases. |
| 19 | Read the handover and PID 1 paths early | The storage lookups are first in `bird-warm`. Moving PID 1's executable ahead of the settings (`early_warm=3`) is a separate experiment, off. |
| 20 | Read storage's lists beside the release check | [On](../tools/system/early-tables.c) with `early_tables=2`. Its child works on the image before ext4 opens it. |
| 21 | Keep an edited setting on the short path | [On](../tools/system/bird-ready.c). Order alone no longer forces a complete setup. Differences that really require the scripts still take that path. |
| 22 | One program from the menu to PID 1 | [Written, off](../tools/system/early-onward.c). Requires both `early_onward` and `ONWARD`. A refusal hands back to the script. It must leave repair, update, validation and recovery intact. |

### Evidence behind rows 1, 10 and 11

[Two lines](../kernel/rocknix/provision/two_lines.py) can let the mount
worker continue through SYSTEM, storage and the joins while verification
runs. This changes what a failed check has to undo. In a historical
split start, the handover already overlapped almost all the mount. The
measured remaining wait was only 4 to 6 ms. In three trials each on C,
applications came at 193.2 ms from Linux with either order. Leave
`TWO_LINES` off. The [guest comparison](../tools/cloud/check-two-lines.py)
checks the mounts and what remains after each failure.

**Reading files before their first use helped in an older build.** Keep
the reference clock separate here. The following measurements are in
ms from Linux for build 19 on A, medians of eight starts from memory.
The two right columns show how an earlier application contract and an
earlier shell can be different outcomes.

| Mark | Without | Settings first | Settings, then shell |
| --- | ---: | ---: | ---: |
| Usable menu | 100 | 100 | 98 |
| Storage and folders done | 312 | 314 | 316 |
| Handover | 344 | 354 | 353 |
| First line of PID 1 | 351 | 358 | 357 |
| Views done | 409 | 394 | 413 |
| Application checks have read their files | 423 | 380 | 382 |
| Applications ready | 420 | 375 | 380 |
| First line of the shell | 530 | 515 | 490 |
| Menu adopted | 595 | 585 | 560 |

Marks have different precision. For example, the old application file
was sampled in steps of 10 ms. The table does not mean that publication
can precede the reads it checks. In the historical guest trace, the
shell touched 10 of its 12 compressed blocks and all of libc's before
its first line. That explains why earlier reads or a launch that does
not wait for the shell can matter even after the contract is available.

## Deadlines (when could a person first need it?)

An earlier time for the menu changes every absolute deadline for
a press. Count from the first frame that accepts input. A choice can
arrive before storage. Safety checks still have to precede their own
consumers, however fast the person presses.

### How quickly people really press

The original study counted 256 starts through build 13. Someone pressed
a button within 10 s on 103 starts and chose a game within 10 s on 31.
These are measurements in ms from a usable menu. The starts include
deliberate attempts to beat the system.

| Action | Quickest | Tenth percentile | Median |
| --- | ---: | ---: | ---: |
| First button that moved something | 108 | 492 | 1,420 |
| A on a game, four presses of A | 404 | 889 | 2,047 |
| Between two presses on the way to a game | 119 | 144 | 186 |

The old menu left much longer to get a thumb ready. The old estimate
of 250 to 400 ms for a choice combined very quick presses. [Recent](RECENT_GAMES.md)
is now a root and Menu opens the quick panel. A different frontend,
a resume or an already queued choice can need the data much sooner.
The old minimum gives no permission to delay the work.

### The table

The order below comes from the [early archive](../kernel/rocknix/build-stock-root-early-initramfs.sh),
[service table](../tools/system/bird-init.h), [publisher](../tools/system/bird-ready.c)
and [launch checks](../tools/system/bird-run.h). Times in this table
are settings unless labeled otherwise. A service marked started can
still have work to do.

| Step | Earliest useful start | First consumer and last safe finish |
| --- | --- | --- |
| Picture and buttons | Kernel, first archive and panel | The first press. No card lookup for the menu itself. |
| L2+R2 | In parallel with the FAT check | Wait for the answer at card mode, after mounting BIRD. A possible export needs its own check. Stop the reader before export or growth. |
| File check of BIRD | When the partition answers | Before mounting BIRD. A dirty or changed volume still needs the full check. |
| Release check | After mounting BIRD | Verify the hook before sourcing it and the runtime before using it. Reading bytes in advance grants no permission to run them. |
| Data, SYSTEM, storage and folders | Read hints as soon as the card answers. Mount data alongside the runtime check. | Lists can be requested immediately. The storage contract needs the right images, writable paths and binds. A pending choice must survive the wait. |
| Handing over PID 1 | Once the selected root and its checks are complete | Before starting the services below. Every delay here postpones the earliest possible service. |
| `bird-mounts` | At the first service dispatch | RetroArch needs its writable views. Its launch checks them. PipeWire also waits for this service. Applications can be announced earlier. |
| `bird-dev` | At first dispatch | Finish the device records before publishing applications and starting PipeWire. |
| `bird-ready start` | After user configuration, devices and the storage check, with seatd, power and the supervisor started | Publish after the profile and other contracts are valid. A difference that needs the setup scripts takes the longer route. |
| Supervisor takes the menu | After storage and starting seatd | Needed for the ordinary shell route. [A queued game](../tools/system/bird-first.h) can be claimed beside the shell. Only one launch owns it. |
| Sound | After the views and devices | A sound client needs a socket. The speaker needs the codec. Its warm-up (about 270 ms in the original measurement) overlaps daemon startup. A socket alone does not prove audible sound. |
| Common first-game files | After `rocknix-autostart` finishes | Useful before the first launch opens them. Read at idle priority and give way to a game. The last game and a chosen emulator have separate requests. |
| Device replay | After autostart, hardware rules and the bounded common read | Wi-Fi, Bluetooth and crash records. An accessory can already be connected. Preserve the timeout and the path for new events. |
| USB link | After the application file is published, when configured | Development and recovery. The link must also work if the menu fails. The host-port modules have a separate job. |
| Full check of the menu picture | After device replay | For the next menu. Keep the size and release checks before use. |
| Random seed | Mix the previous seed on entry | With the hardware generator, write the next seed after 10 s. Keep the existing path if the generator is not ready. |
| Adopt saves, index games, check the card | After the supervisor starts, with an 8 s default delay | A library changed away from the handheld. Yield to a game and preserve work that has to survive a restart. |

### What follows

For someone pressing early, record three things beside application
readiness. Was the choice already waiting, when could its owner start
it and what was the first file or socket it still had to wait for?
A faster publication that simply moves the same wait into a launch
buys nothing for that person. Include the ordinary shell route and a
launch that needs the writable views in that comparison.

### An emulator before its game is chosen

**Settings > Games > Load early** is off by default. The setting lives in
`Bird/state/read-ahead`. The measurements in this subsection describe
the earlier work on reading ahead. This feature runs after applications
are ready. Its gains are separate from the startup interval.

The following older measurements are from first starts on C with a cold cache and the emulator as a part.

| | Without | Read before |
| --- | ---: | ---: |
| PSP, press to first picture (35 starts) | 2.17 s | 1.82 s |
| FBNeo, loading alone | 0.71 s | 0.12 s |
| DS, loading alone | 0.25 s | 0.03 s |
| ScummVM, loading alone | 2.37 s | 0.19 s |

So reading early matters far more than whether the emulator lies in SYSTEM (PSP 2.09 s) or beside it. The smaller emulators offer less to save. Gambatte is
0.2 MB packed, mGBA 0.5, Genesis Plus GX 0.7, Mupen64Plus 1.4, so 10 to 60 ms of card (E) and the unpacking. They are read too, because that costs as little.

**How.** Somebody rests 0.4 s on a console, on its list or on a game of it (Recent and Favorites too). The menu writes that game's path to
`/run/bird/ahead` and asks PID 1 for `bird-ahead` ([bird-ahead.h](../launcher/bird-ahead.h)). `bird-scope ahead` finds the emulator as a launch does, the chosen one
included, and mounts its part. `bird-ready ahead` then reads its files at idle priority, in 128 KB blocks. It reads the emulator's files, the
kiosk's when it is not a core, and what all games share. The start has read the last two already, so they cost nothing unless a long game pushed them out. With only PPSSPP's own file read in advance, PSP still took 7 MB from the card and showed its picture at 1.82 s, with everything in memory at 1.33 (C).

| Limit | How it is held |
| --- | --- |
| Nothing before applications are ready | PID 1 starts it only after `bird-last-game` |
| Off means off | `bird-last-game` looks for the switch once, at the start, and leaves the mark `/run/bird/ahead-on` in memory. The menu and PID 1 look only for the mark, so a card that hangs holds up neither |
| Never in the way of the menu | One wake-up more for each rest, none while idle. Idle priority for card and CPU. The menu does nothing but one small write in RAM |
| A game or app chosen meanwhile | The menu takes the file away as it leaves. The reader looks for it before every block, so at most one block is still read. A launch that needs the same part waits for its mount, and never mounts twice |
| One console at a time | A new wish ends the reader of the one before. Each console is asked for once until the next menu |
| Memory | Only page cache, which the kernel takes back first, and only while 64 MB are free. So it pushes nothing out. When games have filled the memory it does nothing |
| Parts that can be deleted | A deleted or damaged part is not mounted. Deleting one leaves the menu first, which ends the reader, and a mounted part without a reader can be let go |

**What it costs.** The first rest on each console reads its emulator from the card once, PSP and three small ones together 20.2 MB, so about 0.9 s of card in the background
on C (E). The second reads and starts nothing. A new menu after a game asks again, and finds the files in memory (G). About 0.65 MB of kernel memory stays for each part mounted, until power off (C). The menu program is 800 bytes larger, 432 packed,
on every card (clang 18), about 0.02 ms at start (E). Without the file each rest on another console costs the menu one wake-up
and one lookup in memory, and the start one lookup on the card.

`bird-last-game` is on in every build and reads the same list, so DraStic's three new lines there also help a DS game that was played last.

**What such a game needs first comes first** (2026-12-27, host only, in no build yet). For a game that was played last `bird-last-game` read its emulator, then the game, and the kiosk last of all, although PSP and DS
games can't show a picture without it. Now the kiosk comes before the game, unless RetroArch plays it. And for PSP it read eight libraries whole, 11.1 MB on the card, most of them FFmpeg and OpenSSL.
At startup the loader links them by reading their lists of names, their data and a few functions. Those blocks are 2.1 MB (worked out from SYSTEM 18 by
[start-blocks.py](../tools/system/start-blocks.py), and seen in `ppsspp --version` under QEMU, but for one block). The rest is read after everything else, for films and sound in the game. So
the kiosk's files are there about 0.4 s sooner at the speed of A's card (estimate), which counts for somebody who opens the game as soon as the menu is there.

[The emulator test](../tools/cloud/check-emulator-ahead.py) used PSP as a part. Without the file five consoles rested on
mount nothing and read nothing. With it PSP is mounted and read, looking again reads nothing, two consoles passed in 0.1 s each are not asked for, and a PSP
game chosen 50 ms into the reading ends it at once and runs from the part. The part can then be let go, and one whose file is gone stays unmounted.
Its times say nothing about the handheld.


### The game under the cursor

With this setting on, resting 0.2 s on a game requests its file after the emulator's. The menu writes the path with a
second line, `game`, and `bird-ready ahead` reads the file if it is at most 32 MB (a bigger one is a disc, read as the game goes). Arcade sets
(CPS1 to 3, FBNeo, HBMAME, MAME, Neo Geo) and N64 games are read up to 192 MB, here and, with the setting on, by
`bird-ready last` for the game played last (without it 32 MB, as before), while keeping 64 MB free. These cores need the whole file before the first picture. On C with build 20 a
CPS3 game showed its picture after 3.95 s from the card, 3.55 s with programs in memory and 1.03 s with its own file there too. Moving
off the game takes the request away, so the reader stops within one block, and scrolling never rests long enough to ask. On A with build 17
a SNES game not read before took 848 ms to its picture and 559 read ahead, N64 914 and 476 ([the table](GAME_LAUNCH.md#the-everyday-case-beside-it-a)).
A Game Boy file is too small to matter.

| Price | |
| --- | --- |
| Menu | One timer wake-up for each rest on a game, one write in memory, one `unlink` when moving off. About 150 to 200 bytes of program |
| Card and battery | Every game rested on is read once, up to 32 MB (about 1.3 s of card), an arcade or N64 game up to 192 MB. Not measured |
| Processor | A new `bird-scope` process for each rest, at idle priority. Not measured |
| Memory | Page cache only, and only while 64 MB are free |

**The large file after a start.** On A with a 128 MB game played last and the setting on, `bird-ready last` read for 6.2 s
(135 MB, compared with 0.3 s and 3.8 MB without it). It is page cache only, and RetroArch read before stayed in. A Game Boy game pressed 1 s
into it showed its picture 37 ms later (505 to 542 ms, medians of five), before the reader looked for a game at every block,
which is not measured again. The battery cost could not be measured with the cable in.

### The test

[test-bird-init.py](../kernel/rocknix/tests/test-bird-init.py) delays
each prerequisite by half a second in the real service table with
stand-in programs. It checks both the prerequisites of a launch and the
readers that wait until a launch is possible. A real launch also checks
the contracts it needs.

The device-record dependency is explicit. **Two orders remain open.**
`rocknix-autostart` and `bird-first-game` both wait for seatd to start.
Neither proves its socket is ready. The test names both. A process
started, a file published and a program accepting connections are three
different milestones. Check an early silent app with a window as well
as an early game with sound.

For the path before PID 1, repeat the good start and refusals with
[check-two-lines.py](../tools/cloud/check-two-lines.py). Compare
`pack-ahead-lists-warm` and `pack-ahead-lists-warm-onward`.
Use `--warm-order 3` and `--warm-order 4` for the SYSTEM lookups.
Add `--script-folder` to hold the directory. Use `--click-device`
with `--only clicks,damaged-with-clicks` and the two forms
`pack-ahead-lists-warm,pack-ahead-lists-warm-onward` to check
the device move and refusal before the player can start.
For repairs and older
updates, use the reduced shell with `--early-root` and repeat with
`--rest-shell` to see whether it calls the required function.
Use `--map-later` when the kernel defers the bitmap. Repeat with
`--reuse-reads`, then with `--ahead-events` as well. Check the reasons
for refusal and the mounts after failure. For the full application
path retain an unchanged storage image, record the system image and
record the kernel's exact read plan. A different root or a first start
that writes the defaults changes the work.

### What a delay on A showed

In build 18, delaying one program by 100 ms, three rounds each, gave
these changes in application time. There were 48 clean starts from
memory, including 24 controls. Control medians from Linux were 129 ms
for the menu, 351 for storage and 480 for applications. The last value
was sampled in steps of 10 ms.

| Delayed program | Applications later, ms measured |
| --- | ---: |
| `/init` | 100 |
| PID 1 including the views | 160 |
| All four `bird-ready` jobs | 150 |
| `bird-dev` | 50 |
| Supervisor | 20 |
| Seatd, power or PipeWire, separately | 10 |

Build 18 waited for the views. They finished 72 ms after PID 1,
against 25 for the other work. Build 19 removed that dependency.
Repeating this test today should delay a single job at a time. Include
the time to first picture and first sound on the queued route.

## Not known

- The effect on first picture and sound for the same fast card. Alternate
  control and trial. Record the first usable frame, both storage marks,
  the application file, the supervisor's adoption and a queued launch.
  Keep first boots, repaired volumes and changed settings separate.
- How much of each wait is card service, CPU work, a blocked request or
  competition from the missing kernel blocks. A command that begins in
  one interval can finish in another.
- Whether a large log directory, a crowded data partition or a slower
  card changes the order of the remaining waits. Repeat with the same
  contents on both sides of each comparison.
