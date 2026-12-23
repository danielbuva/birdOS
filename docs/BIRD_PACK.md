# The start's small files as one file

A design of 2026-12-23. **Proposal: nothing is built.** The supervisor thread agrees to the design. Building waits for build 18's
marks on A: **with less than about 30 ms to gain it is left.**

**In short: `bird/` becomes one small read-only squashfs file, `bird.sqfs`.** The start reads and hashes that one file instead of
about 70, and mounts it where the folder is today, so no path changes. The menu's background and everything rescue needs stay outside.

## What it saves

On A (from memory, median of eight) the release check takes 141 ms, from 210 to 351: about 47 for names and sizes, 88 for
hashing 1.7 MB in 70 files. The rest is starting the programs. Build 18 already takes the background out of that hash, about half of the bytes.

| Part | Build 18 (estimate) | With the pack (estimate) |
| --- | ---: | ---: |
| Names and sizes of 70 files | 47 ms | 2 |
| Reading and hashing | about 40, for 0.65 to 0.85 MB | 12 to 15, for about 0.3 MB packed |
| Loop device and mount | 0 | about 5, a guess |
| **Together** | **about 87** | **about 20** |

So **50 to 65 ms to storage and applications, none to the menu.** A's marks from build 18 come first: if names and
hashes are smaller there than I think, this is worth less. The packed size follows from our 42 scripts, 361 KB, which zstd brings to 92 KB, and a guess of one half for the programs.

**Memory:** no copy is unpacked to keep. Files are unpacked into the page cache when used, and Linux can drop them
again, as today.

## How it works

1. The build makes `bird/` as now, then packs it: fixed order, times and owners, so two builds give the same bytes. File modes come from the
   manifest. An empty `launcher-base.xrgb` in it is the place for the real one.
2. `deploy-manifest.tsv` has one `file` row for `bird.sqfs` and one for `launcher-base.xrgb`, both now directly in the release folder. Each packed
   file keeps its digest in a row of a new kind, `packed`. Nothing at start reads those files because of it. It names the file when something is damaged.
3. `bird-release-verify` reads the pack once, start to end, and hashes it. The mount then reads the same pages from memory. Like today's
   files, they could be read again only if Linux had dropped them in between.
4. `post-flash.sh` mounts the pack at `/flash/bird`: read-only, no device files, no set-user-ID. Then it binds the background over its
   place. A mount that fails stops the start like a wrong digest does.
5. At power-off nothing is added. `bird-init` makes BIRD read-only, and a read-only loop file should not stop that. The guest's
   power-off with a clean card has to prove it.
6. **The loop device must not use direct reads** (`LO_FLAGS_DIRECT_IO`), or the mount would read the card again instead of the hashed pages. A test asks
   `/sys/block/loopN/loop/dio` and counts the card's reads between hash and first use.

**Why squashfs and not a format of our own:** SYSTEM already needs it, so the kernel, the tools and the checks are there. An unpacker of ours would have to
refuse odd paths and sizes, and would keep every file in memory. The digest comes before the mount, so the
kernel's reader never sees bytes that we didn't make.

## What the supervisor thread asked

| # | Answer |
| --- | --- |
| 1. An ordinary release file | **Updater:** `offline.validate()` lists allowed names and opens `supervisor.sh`, `run-content.sh`, `core-routes.tsv` and the device contract. It must learn the new form. **Signing** opens the pack and checks the same things. The `packed` rows must match its contents exactly, both ways, with size, digest and mode, and it may hold only plain files and folders. It uses `unsquashfs` for that (`-lln` for the kinds, then a full unpack into an empty folder), as `admission.py` does. Signing runs on the Mac outside Docker, so the Mac must have it. Not checked yet On the handheld the signed digest covers them. **Rescue:** `bird-rescue.c` works from the signed list, not from names. Only `placed()` gets the new name. **`bird-release-verify.c` and the shell check beside it:** have the folder's rules built in, and get the new ones. `build.json` gets no new key |
| 2. Going back | Each release has its own early archive, so a start checks its own form only. The new updater must know both forms, because the build it replaces has a folder. The old form goes when no card holds such a build, not even as its previous one. The old rescue compares digests and needs no change. **The old updater does not cope with everything:** its `installed_build()` calls `validate()`, which refuses `bird.sqfs` and a background outside `bird/`. So on the older build a complete pack build beside it looks damaged. By reading: removing it works from names and sizes; installing it again is done by the new build's own updater; a go-back that was cut off and is repeated is refused, although the switch had already happened. All three get a test |
| 3. Rescue | Outside stay the manifest, `.complete`, `post-flash.sh`, `mount-storage.sh`, `bird-rescue` and `update/`. L2+R2 is read before the release check and uses none of `bird/`. A bad pack stops the start with `bird-loader-failure.txt`, as a bad file does |
| **Repair while running** | Replacing a mounted `bird.sqfs` leaves a deleted file open, and Linux then refuses to make BIRD read-only. So the updater refuses to repair the pack of the running build and sends the person to L2+R2, where nothing is mounted from it |
| 4. One read | See 3 above. No private copy, agreed. The loop device must not read directly, see 6 above |
| 5. FAT seal | Nothing writes to `bird/` today. BIRD is made writable in three places, and none touches `bird/`: the loader's failure note, the watchdog's failure note, and card mode. The updater writes whole releases. One full check after an install, as now |
| 6. Loose files and lab tools | No loose copies. `bird-usb.sh` binds single files over `/flash/bird`, which works on a pack too. `trial.sh`, `kernel_trial.py`, `profile_updates.py` and `updates.py` change files in a release folder: they get one helper that unpacks, changes, packs and writes the rows. `bird-pack.h` reads `core-routes.tsv` by the release's path and has to use `/flash/bird` |
| 7. Numbers | Above. Owed from A: names, hashes and mount as separate marks |
| 8. SYSTEM instead | Below |

## Compared with the other places

| Place | To applications (estimate) | For | Against |
| --- | ---: | --- | --- |
| **One pack on BIRD** | 50 to 65 ms | Checked at every start. A script change is a small new file | A new form for updater and checks |
| Inside SYSTEM | 80 to 90 | No check, no read ahead of use | No start hashes SYSTEM. `supervisor.sh` names its release, and `run-content.sh` and the routes depend on the chosen parts, so those would stay outside and SYSTEM would still need a check beside it. Every script change means a new SYSTEM |
| The pack inside the early archive | about 15 more than on BIRD | No new file on the card. If [Linux waits for the archive](../kernel/bird-boot/README.md#leaving-while-the-archive-still-arrives) its bytes cost the menu nothing | It keeps 0.3 MB in memory, and without that feature it costs the menu about 13 ms. A theme or script change rewrites the archive |

**I recommend the pack on BIRD.** It keeps today's check, and it is the first step to the third row, which can follow once the late archive has run on A.
Moving programs that never change with the build into SYSTEM remains possible afterwards and gains little then.

## Order

1. Marks of build 18 on A.
2. The packer, both verifiers and `post-flash.sh`, with the existing test that damages every file and compares the two checks, extended to the pack.
3. `offline.py`, `handheld.py` and `bird-rescue.c`. **The updates thread must first agree** to rows 2 and "repair while running".
4. The power-cut check with real builds: folder to pack, pack to pack, back again, and repair with a damaged pack. Then the older
   build's Updates screen with a pack build beside it: remove it, install it again, repeat a go-back that was cut off.
5. The complete guest: start, a game, power off with a clean card. Then eight starts on A from memory.
