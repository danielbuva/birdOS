# The candidate loader, path by path

File `da698e313fec`, 943,616 bytes, in two parts, on no unit. Mapped on 2026-12-25 from the exact bytes: first stage, BL31, bird-boot's locked part, and the U-Boot behind it as far as the locked part reaches it.
It follows `677cf337`, whose map found [a gap](#what-the-map-found) in the locked part. Only that part and the checksums over it differ, so the first stage's and BL31's counts, taken from `677cf337`, hold for both.
Counts are instructions run in an emulator (G) or bytes of code. No time here is measured on a handheld.

How: 375 replays of the linked first stage (register, card, session, second copy and read faults), the checks that compare BL31 with the mapped one, and 105 complete emulated starts
with a counter on every instruction of the locked part ([check-bird-boot.py](../tools/cloud/check-bird-boot.py) with `LOADER` set to the file). All pass.

## What runs

| Part | Code | Run at an ordinary start | Run in any case tried | Instructions, ordinary start | `43ded73e`, for comparison |
| --- | ---: | ---: | ---: | ---: | --- |
| First stage | 26,440 bytes | 18,268 | 21,420 | 25,448 | 36,348 bytes, 75,712 instructions |
| BL31 | 357 functions and the hook's 288 bytes | 191 | 238, with 14 at restart and 33 at power off. The hook only in [its own check](../kernel/uboot-fast/check/bl31_program.py) | 177,254 | The same without the hook |
| Locked part of bird-boot | 10,248 bytes | 6,400 | 9,184 | 3.5 to 4.8 million, all but 0.3 million of them wait for the card, 122,000 write the cache back, 95,000 check `START` | One part, 96,936 bytes |
| `START`, the build's own file | 120,264 bytes | Not mapped again: bird-boot of `43ded73e` was, and most of its source is the same | | Most of it unpacks Linux | - |

- **First stage:** the 50,000 instructions that looked up names are gone (F3), and so is the text for the serial pads (F4). Most of what is left is memory set-up and waiting.
  Never run: 1,020 bytes, mostly `mmc_switch` for eMMC. Run only after a fault: 1,336, of which 640 are the opening for the deeper sleep and 392 the timings of the other RAM type.
- **Locked part, never run in an emulated start:** the way for a clock chip that keeps no word, exits of the file reader for damaged file systems and `memset`'s last bytes. Those run on a PC:
  [test-bird-boot.py](../kernel/rocknix/tests/test-bird-boot.py) reads damaged cards with the same source, and [lock-host.c](../tools/loader-model/lock-host.c) runs all of `lock.c` 33.6 million times, with a dead clock among it.
  The parts of `card.c` that hand on data while it still arrives are used by `START` only, and lie in both. The exception handler had never run. It does now.
- **Nothing further to remove for time.** Everything the locked part does beside reading takes about 0.3 million instructions.

## What the map found

**This page is the map of `da698e313fec`, which will not be locked.** A second review found faults in it. The repairs are on `main`, in no loader file yet, and change the rows about the count, the first stage's fourth start and U-Boot ([rule](LOADER_LOCK.md#how-a-chain-of-failed-starts-ends)). The map is made again for the next file.

**A crash in the locked part's own read came back for ever.** Before the split, a start after an unfinished one went to U-Boot at once. Now it first looks for the selector and `START`, and the count stands still until that is done.
An exception or an endless loop there (a program error that only a certain card shows) restarted into the same read, twice a second, and U-Boot never had its turn. Shown with a planted fault. No card is known that causes it.

Repaired in 76b4c0971, for the ordinary read, the spare's and U-Boot's: the word says how many starts in a row ended in such a read. **After two, straight to U-Boot. After three more in U-Boot's own read, the light blinks**, and the word is cleared,
so the next switch-on has all tries again. A read that fails is an error and no crash, and is counted as before. A test let each of the seven reads crash at every start, once, or twice ([chain.c](../kernel/bird-boot/check/chain.c) does now):
2.2 million rows of starts, at most 11 long, none without an end.

## Where each failure ends

Words in the clock chip: `count` at `0x07000118`, unfinished starts, 0 after a good one, 4 when the spare build has had its turn. `stage` at `0x07000104`, starts in a row that ended in the first stage or in BL31.
**The 16 s watchdog runs at every start from a card, from the first stage's first lines to Linux.** "Stops" means: watchdog off, the words cleared, and the next switch-on has all tries.

### Boot ROM

| What fails | Where it ends |
| --- | --- |
| The first stage at sector 16 is missing or its sum is wrong | The ROM takes the copy at sector 512, and the start goes on from there |
| Both | USB recovery mode, as with a card without a loader |

### First stage

| What fails | What runs | Where it ends |
| --- | --- | --- |
| The ROM's card session is refused, or there is none | Card set-up from CMD0 | An ordinary start, a little later |
| The session hangs | - | Restart after 16 s, then a start without the session |
| A read by DMA fails or a piece never lands | One reset of the controller, one read by the processor | An ordinary start, or the next row |
| BL31 or the locked part can't be read twice | The same images are read from the other copy and their checksum asked for | An ordinary start. If that fails too, or the other copy is of another version: restart |
| Memory set-up gives no size, training runs out of time, the memory's rail can't be set, an exception | - | Restart |
| Three starts in a row ended in here or in BL31 | The fourth runs without the watchdog | **Stops** where it fails. Dark, as nothing can be shown yet |
| The clock chip keeps no word | No watchdog | Stops where it fails |
| **Nothing checks the bytes of BL31 or the locked part** in an ordinary start | They run as they are | Unknown. A checksum would cost 1 ms or more (E), and the card checks every sector it sends |

### BL31

| What fails | Where it ends |
| --- | --- |
| Any check of its own, or an exception | An endless loop, so a restart, counted in `stage` |
| The power chip isn't found because the tree is missing | Goes on. The locked part sees it and restarts |
| The hook is called with a program whose sum is wrong | Refused. Nothing calls it today |

### Locked part

It counts first: `count` 1 and 16 s on the watchdog, before anything is read.

| What fails | What runs | Where it ends |
| --- | --- | --- |
| The clock chip keeps no word | Watchdog off, as nobody could count restarts | U-Boot, or `START` if only that can start the build. A crash here stays dark |
| `extlinux.conf` is missing, empty or names no kernel | `trial.conf` is read | An ordinary start |
| `START` is missing, damaged, refused or gives up | The spare build, once, if the selector promises a `START`. Else U-Boot | A start of the spare, or U-Boot in the same start |
| `START` or a selector can't be read | Restart | `count` 1: read again the slow way, then U-Boot |
| `count` is not 0 | Selector and `START` are read the slow way, only to learn whether U-Boot can start the build | U-Boot. If only `START` can: `START`, up to `count` 3, then the spare, then it stops with the light |
| This read crashes or loops | Restart | After two in a row, U-Boot |
| U-Boot's read crashes or loops | Restart | After three, the light blinks, and all tries come back |
| U-Boot can't be read or is damaged | `count` goes up, restart | At 3 the light blinks, and `count` is cleared |
| A new build's one try fails in any way | Restart | The old build, by `START`. `trial` says "failed" to it |

### `START`

It may come back to the locked part or restart. The [agreement](LOADER_LOCK.md#the-agreement) says how. It can be replaced with every build, so nothing here is final.

| What fails | Where it ends |
| --- | --- |
| A kernel in another packing, a damaged kernel | Back to the locked part: spare or U-Boot. With the second core on or the archive still coming, a restart |
| A read stands still for 1.5 s, or all take over 8 s | Restart, `count` 1 |
| The second core never comes | The first core unpacks both halves |
| The screen's chip doesn't answer | Linux wakes the screen |
| Linux hangs before it says it runs | The watchdog. Then U-Boot, or the old build after a try |

### U-Boot behind it

| `count` it finds | How it starts | If it hangs |
| ---: | --- | --- |
| 0 | Fast, watched | Restart, then the next row |
| 1 | Safe and slower, watched | Restart, then the next row |
| 2 or more | Safe, **watchdog off on purpose** | It stops there, so a lasting fault shows instead of looping |

## Open

- [The model](../tools/loader-model/README.md) has the three crashes of the locked part in it and agrees: at most 12 starts without a person.
- The emulated screen says now and then that a command came too early after its reset. **It isn't the loader's.** 370 repeats with every wait written down (2026-12-26): 3 of 340 beside two other emulators
  waited 8.7 to 9.7 ms instead of 10, and none of 30 alone, where the shortest was 13.8. Each time Linux's own screen driver was waiting, which does so only if the loader left the screen alone. It counts Linux's ticks,
  and a busy emulator delivers those late, so the wait begins with an old tick. A handheld could cut it short by as much as its ticks are late, for which interrupts would have to be off that long.
  Linux's own driver for the original screen's chip waits only 5 ms there, so 5 are to spare. The revised screen's chip isn't known.
