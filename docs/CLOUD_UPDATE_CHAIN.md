# Signed three-build chain in an ARM64 guest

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
