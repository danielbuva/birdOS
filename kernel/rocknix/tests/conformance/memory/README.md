# Original memory conformance diagnostic

**Evidence scope:** host / explicit QEMU user runner. These are ordinary valid
operations from a standalone C program, observed by an independent Python
oracle. No birdOS source implementation, architecture model, memory layout
or instruction accounting is used.

Run from the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-memory.py
```

With an independently provided cross toolchain and runner, one can for example
set `BIRD_MEMORY_CC='aarch64-linux-gnu-gcc -static'` and
`BIRD_MEMORY_RUNNER='qemu-aarch64'` for the same command. The test does not
acquire any tools. Missing compiler/runner is reported by exit 77. Native
execution is the default and is not a substitute for a real H700 trial.

| Case | External contract / oracle |
| --- | --- |
| Anonymous pages | Fresh mapping starts at zero; each of 32 pages is written and read through ordinary valid accesses. Python computes the expected byte count and sum; the test program checks every byte. |
| Copy | Disjoint source/destination allocations. All 64 possible byte offsets modulo 64 on each side crossed with 23 lengths from 1 to 8,193 bytes. Every result byte and 64 adjacent bytes before and after the destination are checked; the source is retained. Python independently computes the cases, bytes and sum. |
| Shared/order | Two workers publish ordinary data in separate lanes and use two barriers per round. Each peer reads every element of the other lane across 128 rounds; Python uses closed-form expected totals. Distinct eligible logical CPUs are requested when available and reported separately when confirmed. |
| Mapped writeback | A disposable 196,608-byte regular file initially filled with 0x3c; the test writes three mapped pages, waits for MS_SYNC, unmaps, completes fsync and closes. The runner opens the file again and checks the entire file, including untouched suffix bytes. |

Public interface references (Linux man-pages project / POSIX contracts):

- [mmap(2)](https://man7.org/linux/man-pages/man2/mmap.2.html) for valid
  anonymous and shared file mappings.
- [memcpy(3)](https://man7.org/linux/man-pages/man3/memcpy.3.html) for
  nonoverlapping byte copies.
- [pthread_barrier_wait(3p)](https://man7.org/linux/man-pages/man3/pthread_barrier_wait.3p.html)
  for worker synchronization.
- [msync(2)](https://man7.org/linux/man-pages/man2/msync.2.html) for completed
  mapped-file updates.

The program does not induce invalid memory access, require a specific number of
page faults, test weakly ordered unsynchronized accesses, or measure speed.
Confirmed logical-CPU affinity does not establish distinct physical cores.
QEMU user mode does not test a guest kernel. Even a successful reopened file
does not establish survival through power loss. Physical board memory,
coherency under actual workload, target-kernel behavior and actual card
durability remain unverified.
