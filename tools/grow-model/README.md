# Can the first start still expand the data partition after a cut?

At least one valid exFAT boot region must survive for the next try. The root may point only at
a complete bitmap. Both headers must be ready before the partition size is published. The
startup helper must stay available until expansion succeeds.

## Steps in the source

- `kernel/rocknix/provision/growable.py` in `cut` supplies the small starting layout.
  The init script emitted in `kernel/rocknix/build-stock-root-early-initramfs.sh` at line 534
  calls `kernel/rocknix/stock-root/bird-card-mode.sh` in `grow` when the helper exists.
- **Open** follows `launcher/bird-grow.c` in `grow`, `open_data`, `get` and `valid`.
  The live kernel view can grow before the on-card length. Either valid header suffices.
- **Prepare, Point** cover `grow_map`, `free_run`, `write_chain` and `put`. Flush the bytes
  and any new chain, then publish the entry and flush. An already enlarged entry skips both.
- **Header, Partial, Size** follow `grow` and `put` at lines 289–306. Spare first, primary
  second, partition size last. An interruption can split a changed size from its checksum.
  Rewriting identical bytes, or skipping that write, has the same effect here.
- **Consume, Refused, Cut** follow the shell's `grow`, `ask_screen` and `consume`. A full
  volume, failed call, deferred screen question, crash or power loss can leave another try.

## Host result

Blood 0.0.21 explored 58 states from an intact image without a violation. With a damaged
primary it found the loss of both headers in four steps. Writing the damaged one first
avoided this within 105 states. Publishing the map entry early, publishing the size early
and losing the retry each produced a violation. Six tests gave their expected verdicts.

## Bounds

At most two interruptions, one fixed geometry and one expansion. Stops can land between
whole writes and inside a multi-sector header. Assume atomic individual sectors, ordered
flushes, valid initial allocation data, and no outside writer. A full card blocks progress
but leaves the retry. A slow operation can be interrupted at its boundary. This does not
check eventual completion, the intervening mount, live resize errors, electrical failures,
bootloader behavior, or the exFAT layout math. The [host probe](probe.py) exercises the actual
grower on a regular file with just the fields its reader needs.

See [findings and suggested changes](FINDINGS.md).

## Run it

Blood 0.0.21, from this folder, one package at a time. The lockfile pins the same
`pkg/verify` as the existing models. [Limits and test conventions](../BLOOD_COVERAGE.md#limits).

```sh
python3 -B ../backup-model/limit.py "$HOME/.blood/bin/blood" test --show-output
```
