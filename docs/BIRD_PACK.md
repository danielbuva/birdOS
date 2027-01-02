# The start's small files as one file

[Provisioning](../kernel/rocknix/provision/payload.py) packs the
release files for the ordinary path. Both the [native continuation](NATIVE_EARLY_INIT.md)
and the recovery script require verification before use.

## Original estimate and experiments

Build 18's marks on A decided it: names, sizes and digests take 89 ms there, not the 45 to 50 below, so the pack gives about 60 to 70 ms
by itself (estimate, [audit](BOOT_AUDIT.md#to-applications)). Together with the two lines about 95 to 105, because both sides then
no longer read the card at once (estimate).

| Piece | State |
| --- | --- |
| Packer, and what signing compares ([packed.py](../kernel/rocknix/provision/packed.py)) | Done. The same files give the same bytes |
| Release check, native and shell | Done. Both refuse the same damage (`test-release-verify.py`, both forms). The native one mounts the file it has hashed, through the same open file |
| Start on the emulated board ([check-two-lines.py](../tools/cloud/check-two-lines.py)) | Folder, pack, pack with two lines, and pack without the native check arrive with the same mounts and files. A damaged, short or missing pack stops with its reason. The loop device reads through memory and is read-only |
| Updater, repair, L2+R2 | Done. The update, repair and rescue tests pass with a pack in every build after the first (`test-packed.py`) |
| Updates with the pack in use, and power cuts | Done on 2026-12-24 (guest, small builds, every card write, [below](#power-cuts-while-it-is-mounted)) |
| Open | The complete guest. Eight starts on A |

**Three things differ from the design below:** every file in the pack may be run (0755), as on FAT today, where Linux gives every file
that mode. On the Mac, which has no squashfs-tools, packer and signer use the ones in the running build's volume. And the native check mounts
the pack itself, which saves the start two programs.

**In short: `bird/` becomes one small read-only squashfs file, `bird.sqfs`.** The start reads and hashes that one file instead of
about 70, and mounts it where the folder is today, so no path changes. The menu's background and everything rescue needs stay outside.

## What it saves

On A (from memory, median of eight) the release check takes 141 ms, from 210 to 351: about 47 for names and sizes, 88 for
hashing 1.7 MB in 70 files. The rest is starting the programs. Build 18 already takes the background out of that hash, about half of the bytes.

| Part | Build 18 (estimate) | With the pack (estimate) |
| --- | ---: | ---: |
| Names and sizes of 70 files | 5 to 10 ms | 2 |
| Reading and hashing | about 40, for 0.65 to 0.85 MB | 12 to 15, for about 0.3 MB packed |
| Loop device and mount | 0 | about 5, a guess |
| **Together** | **about 45 to 50** | **about 20** |

So **about 30 ms to storage and applications, none to the menu.** The first version of this page said 50 to 65: the 47 ms for names were the
shell's, because the native check gave up on every build until `e4a34b2a`. If BIRD's steps and the data partition's run as
[two lines](APPS_READY_PATH.md#what-could-change-ranked), the pack is worth only 10 to 15. So that is decided first. The packed size follows from our 42 scripts, 361 KB, which zstd brings to 92 KB, and a guess of one half for the programs.

**Memory:** no copy is unpacked to keep. Files are unpacked into the page cache when used, and Linux can drop them
again, as today.

## How it works

1. The build makes `bird/` as now, then packs it: fixed order, times and owners, so two builds give the same bytes. File modes come from the
   manifest. An empty `launcher-base.xrgb` in it is the place for the real one.
2. `deploy-manifest.tsv` has one `file` row for `bird.sqfs` and one for `launcher-base.xrgb`, both now directly in the release folder. Each packed
   file keeps its digest in a row of a new kind, `packed`. Nothing at start reads those files because of it. It names the file when something is damaged.
3. `bird-release-verify` reads the pack once, start to end, and hashes it. The mount then reads the same pages from memory. Like today's
   files, they could be read again only if Linux had dropped them in between.
4. `post-flash.sh` sets up the loop device **read-only by name** and mounts the pack at `/flash/bird`. Attached while BIRD is writable, a writable loop would
   hold the file open, and BIRD could not become read-only again after an install, Keep or go-back. The mount is read-only, no device files, no set-user-ID. Then it binds the background over its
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
| 1. An ordinary release file | **Updater:** `offline.validate()` lists allowed names and opens `supervisor.sh`, `run-content.sh`, `core-routes.tsv` and the device contract. It must learn the new form. **Signing** opens the pack and checks the same things. The `packed` rows must match its contents exactly, both ways, with size, digest and mode, and it may hold only plain files and folders. It uses `unsquashfs` for that (`-lln` for the kinds, then a full unpack into an empty folder), as `admission.py` does. Signing runs on the Mac outside Docker, so the Mac must have it. Not checked yet. On the handheld the signed digest covers them, and `validate()` never opens the pack there. **Rescue:** `bird-rescue.c` works from the signed list, not from names. Only `placed()` gets the new name. **`bird-release-verify.c` and the shell check beside it:** have the folder's rules built in, and get the new ones. `build.json` gets no new key |
| 2. Going back | Each release has its own early archive, so a start checks its own form only. The new updater must know both forms, because the build it replaces has a folder. The old form goes when no card holds such a build, not even as its previous one. The old rescue compares digests and needs no change. **On the handheld** an older build never judges the newer one beside it: it reads its number, and the next update brings its own updater. **Over USB** an old checkout of `bird-update.py` refuses a repeated go-back, after the switch had already happened. From main it works. The updates thread finds that acceptable |
| 3. Rescue | Outside stay the manifest, `.complete`, `post-flash.sh`, `mount-storage.sh`, `bird-rescue` and `update/`. L2+R2 is read before the release check and uses none of `bird/`. A bad pack stops the start with `bird-loader-failure.txt`, as a bad file does |
| **Repair while running** | Nothing to write: neither Tools > Update nor `bird-update.py` repairs. On the handheld `bird-rescue` does it, with nothing mounted from BIRD. `offline.py build-repair` is for a card in a computer |
| 4. One read | See 3 above. No private copy, agreed. The loop device must not read directly, see 6 above |
| 5. FAT seal | Nothing writes to `bird/` today. BIRD is made writable in three places, and none touches `bird/`: the loader's failure note, the watchdog's failure note, and card mode. The updater writes whole releases. One full check after an install, as now |
| 6. Loose files and lab tools | No loose copies. `bird-usb.sh` binds single files over `/flash/bird`, which works on a pack too. `trial.sh`, `kernel_trial.py`, `profile_updates.py` and `updates.py` change files in a release folder: they get one helper that unpacks, changes, packs and writes the rows. `bird-pack.h` reads `core-routes.tsv` by the release's path and has to use `/flash/bird` |
| 7. Numbers | Above. Owed from A: names, hashes and mount as separate marks |
| 8. SYSTEM instead | Below |

## Power cuts while it is mounted

[check-update-writes.py](../tools/cloud/check-update-writes.py) with `--pack` and `--since 52d1f6ba`, build 18's own updater and rescue tool. The
running build's pack is mounted as at a start, through a read-only loop device with the background over its place. After each step it is read again from the card, still has the same
files, and lets go of its loop device, and BIRD is read-only again. Then every card write of the step is taken as the last one:

| Step | Cut points | Result |
| --- | ---: | --- |
| Pack to pack: install, keep | 42,764, 111 | All start and can go on |
| Pack to pack: go back, over USB or with L2+R2 | 16, 16 | The same, and starts from them on the emulated board |
| 18 to a packed 19: over USB, from 18's Tools > Update | 42,764, 42,763 | The same |
| Back to 18, over USB or with L2+R2 | 16, 16 | The same |
| 19 again after that, over USB, from Tools > Update | 21,423, 21,427 | The same |
| Delete 19 while 18 runs, with 18's updater, with the new one | 116, 116 | The same, once the updater knew [short names](ONE_BUILD_UPDATE.md#power-cuts-between-two-writes), which is not about the pack |
| 18's L2+R2 repairs 18, the packed 19 beside it | 20,674 | The same |
| L2+R2 repairs the packed 19 | 20,669 | The same |

## Compared with the other places

| Place | To applications (estimate) | For | Against |
| --- | ---: | --- | --- |
| **One pack on BIRD** | about 30 ms | Checked at every start. A script change is a small new file | A new form for updater and checks |
| Inside SYSTEM | about 45 | No check, no read ahead of use | No start hashes SYSTEM. `supervisor.sh` names its release, and `run-content.sh` and the routes depend on the chosen parts, so those would stay outside and SYSTEM would still need a check beside it. Every script change means a new SYSTEM |
| The pack inside the early archive | about 15 more than on BIRD | No new file on the card. If [Linux waits for the archive](../kernel/bird-boot/README.md#leaving-while-the-archive-still-arrives) its bytes cost the menu nothing | It keeps 0.3 MB in memory, and without that feature it costs the menu about 13 ms. A theme or script change rewrites the archive |

**I recommend the pack on BIRD.** It keeps today's check, and it is the first step to the third row, which can follow once the late archive has run on A.
Moving programs that never change with the build into SYSTEM remains possible afterward and gains little then.

## Order

1. Done: marks of build 18 on A.
2. Done: the packer, both verifiers and `post-flash.sh`, with the existing test that damages every file and compares the two checks, extended to the pack.
3. `offline.py` and `bird-rescue.c`. Done, `handheld.py` needed nothing.
4. The power-cut check with real builds: folder to pack, pack to pack, back again, and repair with a damaged pack. Then one guest
   case that installs, keeps and goes back while the running pack is mounted, each ending with BIRD read-only and marked clean
   (`check-update-guest.py`, by the updates thread once the packer exists).
5. The complete guest: start, a game, power off with a clean card. Then eight starts on A from memory.
