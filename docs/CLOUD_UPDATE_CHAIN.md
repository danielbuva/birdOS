# Signed three-build chain in an ARM64 guest

**A one-time review from December 2026, kept for the record.** It describes the source as it was then, so parts of it may be out of date.

**Host/analysis:** `python3 -B tools/cloud/check-update-guest.py --chain-plan`
runs the signed fixture oracle with three different test kernels, SYSTEM
payloads, pack selections and added/removed paths. It saves the expected
complete file inventory at eight states: skip v2 refused, install v2, go
back to v1, reinstall v2, keep v2, older v1 refused, install v3, keep v3.
The hash of all 256 MiB of the STORAGE sentinel and the game, save, state and
Favorites canaries must survive each. These are intentionally inert
synthetic builds, never installed firmware.

**Experimental guest command, not yet verified:** use the pinned Linux
7.0.11 source/guest build for task 47, including the project's exFAT
directory-window patch and `tools/cloud/grow-guest.config`. In that same
disposable source tree, with the same LLVM toolchain (no production
configuration edits), add and verify the small update guest fragment:

```sh
# BIRD = absolute path to birdOS checkout; cwd = existing guest kernel tree.
scripts/kconfig/merge_config.sh -m .config "$BIRD/tools/cloud/update-guest.config"
make ARCH=arm64 LLVM=1 olddefconfig
for opt in INPUT INPUT_EVDEV INPUT_MISC INPUT_UINPUT POWER_SUPPLY NAMESPACES; do
    grep -qx "CONFIG_${opt}=y" .config || exit 1
done
make -j6 ARCH=arm64 LLVM=1 Image
```

Use static AArch64 BusyBox, AArch64 Python and its matching stdlib and
OpenSSL, not the host Python. For a Debian trixie ARM64 package root, the
following rootless package recipe uses the configured ARM64 Debian archive
and an isolated apt lists/cache. In the cloud lane, the bootstrap's existing
named `arm-lists` and `arm-repos` can be reused read-only after signature
verification. No apt installation, mount, or global package change:

```bash
# A = existing guest toolbox; PYROOT and DEBS are new disposable directories.
mkdir -p "$PYROOT"/usr/lib "$DEBS/cache"
opts=(-o APT::Architecture=arm64 -o Dir::Etc::Parts=/dev/null
      -o Dir::State::lists="$A/arm-lists" -o Dir::Cache="$DEBS/cache"
      -o Dir::Etc::sourcelist="$A/arm-repos" -o Dir::Etc::sourceparts=/dev/null)
( cd "$DEBS" && apt-get "${opts[@]}" download \
      python3.13-minimal:arm64 libpython3.13-minimal:arm64 \
      libpython3.13-stdlib:arm64 openssl:arm64 openssl-provider-legacy:arm64 \
      libc6:arm64 libgcc-s1:arm64 libssl3t64:arm64 libzstd1:arm64 \
      libexpat1:arm64 zlib1g:arm64 libbz2-1.0:arm64 libdb5.3t64:arm64 \
      libffi8:arm64 liblzma5:arm64 libncursesw6:arm64 libreadline8t64:arm64 \
      libsqlite3-0:arm64 libtinfo6:arm64 libuuid1:arm64 busybox-static:arm64 )
for deb in "$DEBS"/*.deb; do dpkg-deb -x "$deb" "$PYROOT"; done
file "$PYROOT/usr/bin/python3.13" "$PYROOT/usr/bin/openssl" "$PYROOT/usr/bin/busybox"
```

The script needs the static AArch64 C compiler driver
`aarch64-linux-gnu-gcc` (for its synthetic uinput button helper), host
OpenSSL, QEMU, cpio, dosfstools and exfatprogs, as the existing guest tests
do. Reuse the toolbox PATH/libraries and set `QEMU_DATA` to its unpacked QEMU resource directory if needed; run one guest at a time in a small
scratch directory:

```sh
python3 -B "$BIRD/tools/cloud/check-update-guest.py" --chain \
    /path/to/Image "$PYROOT" "$PYROOT/usr/bin/busybox"
```

Optional diagnostics for future rescue/update runs (host-tested with mock
processes; not a guest result):

```sh
# New temporary log directory outside the card/image work tree.
QEMU_GUEST_LOG_DIR=/tmp/bird-guest-logs QEMU_GUEST_TIMEOUT=600 \
    python3 -B "$BIRD/tools/cloud/check-update-guest.py" --chain \
    /path/to/Image "$PYROOT" "$PYROOT/usr/bin/busybox"
```

Each invocation gets an independent directory with live `serial.stdout`,
`qemu.stderr` and `run.json` (exact chain step/stage, configured timeout,
start/end UTC, elapsed seconds, observed selected release and exit status).
The 124 timeout and 137 kill statuses are distinct; 137 on its own does not
prove the timeout caused the kill. Opt-in runs allow a 5-second termination
grace after the timeout. With neither variable set, the existing 600-second
in-memory capture remains unchanged. Logs can show where a guest stopped,
not that the final host digest/fsck assertions passed. Remove the named
synthetic log directories when no longer needed.

**Host/verified, separate selected-step preparation:** `--chain-plan
--chain-step keep-v3` prepares the exact pre-acceptance state of the signed
host chain (selected v3, complete retained v2, no pending update). Its 59
file digests, both signed build inventories, full logical STORAGE digest and
newly added user-owned `bird-config.json` export are verified. The normal
initial-image preparation reconstructs the exact 256 MiB sentinel from its
small seed instead of copying 256 MiB into the disposable initramfs. Host
expected post-keep inventory is 34 files; this includes the unchanged
imported config. A mock guest-boundary test proves only one selected step is
invoked, not any earlier steps or offer.

```sh
# Separate oracle-prepared card, not continuation of the seven prior steps.
QEMU_GUEST_LOG_DIR=/tmp/bird-keep-v3-logs \
    python3 -B "$BIRD/tools/cloud/check-update-guest.py" --chain --chain-step keep-v3 \
    /path/to/Image "$PYROOT" "$PYROOT/usr/bin/busybox"
```

This executes the real selected updater step in a fresh disposable guest
and uses the ordinary digest/selector/volume checks. Even if it passes, the
separate prepared-card result does not establish same-card continuity or
repair any prior incomplete guest chain. No guest claim from host oracle.

The guest uses the actual on-console updater and the guest kernel's FAT32
and exFAT mounts; it does not execute any fixture kernel from the card.
The chain has independent host inventory checks and must pass both
read-only filesystem checks after each transition. No signed package
verification is disabled. Do not present the host oracle as a guest result.

**Still open:** make the chain run with the guest prerequisites and record
results. Then extend the existing reset/checkpoint harness through the
ordinary v2→v3 and switch-back/reinstall edges, including rescue-assisted
finish and distinct full/fragmented volumes. Do not count the host oracle
or prior two-build tests as those runs. Physical controller cache behavior,
real SD power interruption, and actual OS boot remain hardware-only.

## Next cut and space matrix — analysis / proposed, not run

Do not replace the existing 27 guest cases or the signed one-build replay
in `kernel/rocknix/tests/offline-vm{,-guest}.py`. The latter already kills QEMU
at each logical callback and selector/repair publication. The distinct
`test-offline-build.py::test_process_death_at_every_write` host test probes
`mkdir`, `copyfileobj`, `replace`, `rename`, `unlink`, and `rmdir` calls; those
process deaths do not lose the filesystem's page cache. The on-console
`check-update-guest.py` currently has seven path-observation reset cases on
one edge, not an every-write trace or all three-build edges. Keep these
three levels separate, including architecture/kernel and actual observed
case counts. Do not count an offered or prepared bundle as installed.

The next extension should use the same test-signed three builds, guest mount
helpers and `chain_plan` inventory, not a second updater. Reuse the callback
selection and whole-VM serial pause from the existing offline guest lab for
coverage between actual filesystem calls. Instrument only the guest test
translation/runtime wrapper; never change packaged verification, accepted
release policy, selector rules, or loader. First probe each clean operation
on a disposable card and record the boundary index, operation and phase.
Use only observed boundaries: each test starts from an identical sparse
base image and must stop at the intended boundary. Count a missing marker or
a fixture that did not actually fragment as an untested/failed case.

| Edge | Expected active release after recovery | Required preserved state |
|---|---|---|
| v1 → v2 ordinary install | complete v1 before switch, complete v2 after verified switch | base stays available for rollback |
| v2 → v1 switch-back | complete v1 after retry | both builds until accepting |
| v1 → v2 reinstall and keep | v2 | cleanup only after acceptance |
| kept v2 → v3 install, then keep | v3 after confirmed accept | v2 remains until acceptance |
| rescue-assisted retry of accepted exact release | verified selected complete build, otherwise explicit stop-and-repair | no arbitrary release selection |

At each stop read the selected release/inventory before retry and compare to
the allowed complete versions for that edge. Preserve whole STORAGE hash,
games, saves, preferences, exact offered signed transition and installed
loader evidence. Compare all expected managed files and retained build
descriptions after retry, then rerun the same recovery reliably. The user
visible updater and rescue flow still need their own tests after the direct
signed-operation guest coverage; never equate one with the other. A
missing valid selector must report stop-and-repair, not guess another tree.
For a second cut start from the actual first interrupted image, not the
pristine base. After the second stop verify the same invariants before
finishing. Keep unaccepted prior trees distinct from intentionally retired
ones; never accept an update merely to make a failing cut pass.

### Capacity and allocation, real guest filesystems

`offline.py::install_build` charges remaining staged bytes plus margin to
the mounted volume via `reserve`; unpacked update transport also requires
DATA space. `update-budget.py` already checks synthetic host thresholds.
Exercise the actual free space of FAT32 and exFAT separately after the
accepted base is seeded and exact next bundle offered. On the disposable
guest card create real written filler files outside managed release trees
(no sparse-length-only accounting). Record per-volume free bytes/allocation
unit before offer, after offer, before stage and after cleanup. Test cases:

- Control with ample room, no filler.
- One full/near-full volume, other ample: repeat separately for BIRD and
  DATA; distinguish offer/unpacking refusal from installer capacity refusal.
  Verify selector, both retained release trees, loader and user data remain
  unchanged. Remove only the fixture's filler bytes then retry and accept
  through the ordinary path; no reserve override. Record actual failure
  reason and amount freed, not an invented ENOSPC condition.
- Matched sufficient free space with different extent distributions: reuse
  the documented FAT32 320 × 128 KiB filler / first-160 versus every-other
  deletion construction from `OFFLINE_UPDATE.md`. Repeat on exFAT with
  its actual allocation unit and a large enough incoming SYSTEM. Report
  free bytes and measured run/extent count of the actual resulting KERNEL
  and SYSTEM, using the existing read-only FAT tools or a supported
  read-only extent query; if extent information is unavailable, report
  allocation shape unverified. Do not infer fragmentation from filler
  count or free bytes alone. Both legitimate shapes must install, verify,
  roll back and recover. No new boot admission rule.
- For insufficient-space during staging (rather than preflight refusal),
  use a test-only guest filler writer or the existing host injected ENOSPC
  fixture, keeping these evidence labels distinct. Account for any added
  filler in the expected inventory. Never delete unrelated user files to
  recover capacity. Repeat representative loss around staged file copy,
  verified selector commit and retirement on both measured shapes.

### Strict filesystem observations

**Host/verified:** both offline and ARM64 updater cut observers now share
`kernel/rocknix/tests/fat_cut_check.py`, extracting the narrow original
FAT dirty-only procedure rather than accepting blanket automatic repair.
Both check FAT short-name uniqueness and exFAT read-only. On a non-clean
FAT result the observer records the exact read-only diagnostic, requires
the known dirty flag, and proves that fsck on a second throwaway copy
changed exactly that byte (whole normalized SHA-256). Any other change
fails. The offline lab opt-in normalizes only its disposable per-trial FAT
image; the ARM64 runner uses extracted volume copies and never modifies
its SD image while checking. `./run-host-tests.sh fat-cut-check` passed
using two freshly formatted 64 MiB files: clean, dirty-only, rejection of
an injected extra scratch-copy change, original SHA preservation, and
refusal of a non-regular input. This is host observer coverage, not an
additional guest cut. Check both volumes read-only after retry and keep.
Never use this on owner media or infer SD controller durability.

## Verified guest: chain result and separate Keep diagnostic (2026-12-22)

Using the locked Linux 7.0.11 source plus the birdOS exFAT directory
patch, guest-only SDHCI/input/power/ext4 config, Clang 19.1.7 Image
SHA-256 `bc1a215850e2bc3d915592fa1215bd7214df81ff819fdc4bc31ebee3c7d15c4b`
(6,879,240 bytes), QEMU 10.0.13 TCG, AArch64 Debian Python 3.13.5,
OpenSSL 3.5.9 and static BusyBox:

- The original same-card chain ran through seven states: skip-v2,
  install-v2, switch-back-v1, reinstall-v2, keep-v2, refuse-old-v1,
  install-v3. Each exact file inventory and full 256 MiB STORAGE
  hash matched. The final Keep v3 timed out after 600 guest seconds
  (exit 124; serial reached RUNNING v3 but no RESULT).
- With the later host-oracle pre-Keep fixture and opt-in guest
  diagnostics, the **separate** new virtual card selected v3 with
  v2 retained (59 file inventory). Keep v3 returned RESULT 0,
  full frame, read-only BIRD, 34 exact files including the imported
  config and full STORAGE hash, clean host filesystem checks and
  normal shutdown. The guest returned in 39.25 s of emulator wall
  time; this is not a hardware latency result.

The isolated case rules out the claim that every synthetic Keep-v3
run fails; it does not establish the reason for the earlier timeout
or retroactively complete the same-card chain. Further same-card
continuation with live diagnostics and full/fragmented/interruption
matrix are outstanding. Nothing was installed.

## Signed optional-part chain (task 35, host)

**Verified host oracle**, source base `777aea9` plus the opt-in
chain fixture. The same eight normal transitions now have a
separate `--chain-parts` mode using disposable test keys, signed
optional parts and ordinary choices instead of the earlier
selected-core component list. The default legacy mode is unchanged.

```sh
python3 -B tools/cloud/check-update-guest.py --chain-plan --chain-parts
```

All eight host oracle steps passed, including a retiring part,
a new default part, omitted extra, changed shared provider bytes,
restored older choice and retained signed build inventories.
Complete 256 MiB STORAGE digest, imported config, favorites, user
save/state/history and unrelated profile bytes were verified for
each step. This is host evidence, not a mounted guest or card.

A normal same-card guest attempt using the previously verified
patched Linux 7.0.11 Image and actual matching guest Python/BusyBox
inputs stopped before preparation: the new QEMU Unix monitor could
not be created (environment EPERM). Earlier guest input preflight
errors are separate; no transition accepted. Keep the owner
heartbeat and verification unchanged; an unrestricted approved
guest environment is needed. Do not silently disable that facility
or claim the older legacy chain as evidence for optional parts.
