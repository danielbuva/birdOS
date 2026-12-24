# Query the [kernel split study](../../docs/KERNEL_SPLIT.md)

Python 3, no dependencies for queries. The full text tables are local analysis
results in the main checkout's ignored `kernel/work/kernel-split/`. Use `-d`
from another worktree. To regenerate, see below.

```sh
report=$HOME/birdOS/kernel/work/kernel-split
q=tools/kernel-split/query.py
python3 "$q" -d "$report" hit                    # every observed interval
python3 "$q" -d "$report" list 'panic|wdt|__SCK__'
python3 "$q" -d "$report" list @382968          # Image offset
python3 "$q" -d "$report" init                  # ordered slots and targets
python3 "$q" -d "$report" in '^gamepad_probe$' -e '^T'
python3 "$q" -d "$report" out '^ext4_init_fs$' -e '^P[.]BL'
python3 "$q" -d "$report" cross 'ext4|overlay|squash' -e '^P[.]alt'
python3 "$q" -d "$report" why '^ext4_fill_super$'
python3 -B tools/kernel-split/test_study.py
```

`inventory.tsv` covers every interval [start,end) at hex offsets from
`_text`. Columns after the offsets give the region, observed instruction
(I), read (R) or write (W), a root or first predecessor, the cost experiment
mask and all aliases. An offset is unique even if the name is repeated.
`edges.tsv` gives source interval, destination, evidence, site and target.
`P` is a proven encoding, `T` a trace witness, `A` an assumption.
`X` is a nonsequential PC transition, including returns and exceptions.
`dispatch` is the subset leaving a recognized BR or BLR site.
`cross` selects incoming edges from outside the chosen masks. `why`
returns one path, possibly through a table or a conservative root.
`*` expands to the remaining intervals. A wildcard is an absence of
proof. Never turn this inventory into a linker script.

`ran.txt` lists the names of the functions that ran in the boot audit's whole start.
It is the starting list for the split by function, where a miss waits instead of crashing.
`order.py` links a real kernel with the never-run functions last and weighs what stays in front.

## Repeat on the host

Use the exact inputs in the study. The trace plugin has fixed addresses
including the launcher marker. Check both digests before using it. Use
the H700 patch from `185ce57` on QEMU 8.2.2 as in
[boot order](../cloud/README.md#boot-order-guest), with `--enable-plugins`.
Here Q is its source directory, D a new temporary directory, and the
following commands run at the repository root on macOS. The plugin assumes
single-threaded TCG and four virtual CPUs. It stops the emulator at the
success path after the marker close. A different launcher may never stop.

```sh
W=$HOME/birdOS/kernel/work/release-main
K=$W/kernel-rng/kernel
B=$W/b16/b16/boot
S=tools/kernel-split
clang -O2 -fvisibility=hidden -dynamiclib -undefined dynamic_lookup \
  -I"$Q/include/qemu" "$S/trace.c" -o "$D/trace.dylib"
mkfile -n 256m "$D/card"
for i in 1 5 40; do
  for panel in '' -v2-panel; do
    H700_SLOW=$i H700_PANEL="$D/$i$panel.panel" \
      "$Q/build/qemu-system-aarch64" -M h700 -m 2G -display none -monitor none \
      -serial "file:$D/$i$panel.log" -accel tcg,thread=single -icount shift=0 \
      -kernel "$K/Image" -initrd "$B/bird-initramfs.cpio.gz" \
      -dtb "$K/sun50i-h700-anbernic-rg34xx-sp$panel.dtb" \
      -append "$(sed -n 's/^  APPEND //p' "$B/extlinux/extlinux.conf")" \
      -drive "if=sd,index=0,format=raw,file=$D/card" -plugin "$D/trace.dylib" \
      > "$D/guest$i$panel.trace"
  done
done
python3 -B "$S/study.py" "$K" "$D/report" "$D"/guest*.trace
# For pack.py only, use pyelftools, 7-Zip and zstd 1.5.7.
7zz e -tsquashfs "$W/b16/b16/runtime/ROCKNIX-SYSTEM" '-ir!*.ko' -o"$D/mod"
python3 -B "$S/pack.py" "$K" "$D/mod" "$D/report"
```

The plugin records unique instruction offsets, memory access endpoints
(including physical aliases), and nonsequential transitions per CPU into
a shared set. The reports merge runs and keep a witness per interval pair
and kind, retaining each relative table record and every recognized
indirect site. No ordering across CPUs or count of executions is implied.
The packer works on temporary byte arrays and emits counts only.
