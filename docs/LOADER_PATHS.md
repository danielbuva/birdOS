# The candidate loader, path by path

File `43ded73e08f6`, 943,616 bytes, on no unit. Mapped on 2026-12-25 from the exact bytes: first stage, BL31, bird-boot, and the U-Boot behind it as far as bird-boot reaches it.
**The [final file](LOADER_LOCK.md) is another one and gets this again.** Counts are instructions run in an emulator (G) or bytes of code. No time here is measured on a handheld.

How: 302 replays of the linked first stage (register, card, session and read faults), the checks that compare BL31 with the mapped one, and 38 complete emulated starts
with a counter on every instruction of bird-boot ([check-bird-boot.py](../tools/cloud/check-bird-boot.py)). All pass. One case failed once with four emulators at work and passed alone:
the emulated screen takes a value that comes more than 60 ms late for a command, which [its source](../tools/cloud/h700-qemu.patch) says. The loader sent the same bytes both times.

## What runs

| Part | Code | Run at an ordinary start | Run in any case tried | Instructions, ordinary start |
| --- | ---: | ---: | ---: | ---: |
| First stage | 36,348 bytes | 22,480 | 26,276 | 75,712 |
| BL31 | 357 functions | 191 | 238, with 14 at restart and 33 at power off | 177,254 |
| bird-boot, ordinary zstd kernel | 96,936 bytes | 39,104 | 68,036 | 343 million, most of it unpacking |
| bird-boot, kernel in two halves | the same | 40,284 | the same | 298 million on core 0, of which 121 million wait for the card, and 607 million on core 1 |

- **First stage:** more than half of the instructions look up names in the image list (`fdt_next_tag`, `fdt_offset_ptr`, `strlen`). F3 removes them. 2,612 bytes never ran, mostly eMMC code (F2).
  2,800 more ran only after a fault, 1,256 of them print text to pads nobody has (F4), and 392 are the timings of the other RAM type and stay.
- **BL31:** its code is the one of the [existing map](LOADER_WEB.md). What never runs at a start: switching cores on and off, suspend, printing a crash, the console, the RSB bus.
- **bird-boot:** everything outside the unpacking happens while the card sends, so removing it saves no time. Never run: zstd's code for very long windows (6,116 bytes), a second Huffman reader (1,456),
  Brotli's dictionary words (about 1,900 in all). They go with F1 into the build's own file.

**New from the map:** no further time in bird-boot or BL31. In the first stage nothing beyond F2 to F5. One gap in safety, below.

## Where each failure ends

`count` is the word in the clock chip at `0x07000118`: 0 after a good start. "Watched" means the 16 s watchdog runs.

### First stage

| What fails | What runs | Where it ends |
| --- | --- | --- |
| The ROM's card session is refused, or there is none | Card set-up from CMD0, as before the session | An ordinary start, a little later |
| The session hangs | Watched, and the stage's own word is set | Restart after 16 s, then a start without the session |
| A read by DMA fails or a piece never lands | One reset of the controller, then one read by the processor | An ordinary start, or the next row |
| BL31 or bird-boot can't be read twice | `hang()` | Watched: restart. **With the count not 0: dark** |
| Memory set-up gives no size | `hang()` | As above |
| A wait in memory training runs out, the memory's rail can't be set | `panic()`: restart after half a second | **Tried again for ever, twice a second.** Heals one failure. A lasting one is a dark unit that uses its battery |
| An exception, such as a bad address | No handler is set, so it goes to an address nobody chose | Watched: restart. **With the count not 0: dark** |
| **Nothing checks the bytes of BL31 or bird-boot** | They run as they are | Unknown. bird-boot finds only a missing tree |

### BL31

| What fails | Where it ends |
| --- | --- |
| Any check of its own, or an exception | An endless loop. Watched: restart. **With the count not 0: dark** |
| The power chip isn't found because the tree is missing | Goes on. bird-boot sees it and restarts |

### bird-boot

It counts first: `count` = 1 and 16 s on the watchdog, before anything is read.

| What fails | What runs | Where it ends |
| --- | --- | --- |
| The clock chip's word can't be written | Watchdog off | U-Boot |
| `count` is not 0 at entry | U-Boot is read, its checksum checked | U-Boot, in its safe mode. **Not watched until U-Boot starts the watchdog itself** |
| Selector in another form, kernel in another packing (LZ4, no checksum), memory of another size | Count to 0, watchdog renewed, U-Boot read | U-Boot in the same start |
| A read stands still for 1.5 s, all reads take over 8 s, the card reports an error, a piece never lands | Restart after half a second | `count` is 1, so U-Boot |
| Damaged kernel or halves | As a kernel in another packing. With the second core on or the archive still coming: a restart | U-Boot, which refuses the kernel too: **no picture**. It is the build that is broken, and only the locked fallback or a card reader helps |
| The second core never comes, or late | Core 0 unpacks both halves | An ordinary start, later |
| The screen's chip doesn't answer | Both notes about it are taken out of the tree | An ordinary start. Linux wakes the screen |
| An exception | Restart after half a second | `count` is 1, so U-Boot |
| U-Boot can't be read or is damaged | Count goes up, restart after half a second | At 3 the light blinks and the watchdog is off |
| Linux hangs before it says it runs | The watchdog | Restart, then U-Boot. A build without `bird.unfinished=1` in its line is tried for ever |
| The late archive never comes, or the card stops after the jump | Linux restarts, or the watchdog does | U-Boot |

### U-Boot behind it

| `count` it finds | How it starts | If it hangs |
| ---: | --- | --- |
| 0 | Fast, watched | Restart, then the next row |
| 1 | Safe and slower, watched | Restart, then the next row |
| 2 or more | Safe, **watchdog off on purpose** | It stops there, so a lasting fault shows instead of looping |

## What this means for the final file

- **F5 closes every "dark" above** except U-Boot's last row: the watchdog also has to run when the count is not 0, without a word of its own being written then.
- **F5 should count `panic()` too.** Today it restarts without end. After three in a row the stage can stop, which spares the battery. A person holds the power button and gets a new first try,
  if the words don't survive that (not known, so the stop has to clear its word first).
- **Images that can't be read stop the start even with a second copy of the loader,** because the ROM only looks at the first stage. The first stage itself could read the second copy's images
  after its own second failure, with a checksum on that path only. An ordinary start pays nothing. New idea F8.
- **No checksum over BL31 and bird-boot at every start.** The first stage runs without data cache, so reading 165 KB back would take 1 ms or more (E). A half written loader can't start since the header
  is written last, and the card checks every sector it sends.
- The split moves most of bird-boot's rows into `START`. Its own list of failures is in [the agreement](LOADER_LOCK.md#the-agreement).
