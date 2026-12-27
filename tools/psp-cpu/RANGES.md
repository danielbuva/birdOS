# Checking the texture range index

The [copy trace](COPIES.md) showed repeated shifts of the sorted
array when indexed textures used many palettes. The same index handles
texture invalidation. Speeding up insertion at the expense of queries
could make a different workload slower.

Run from the directory containing `count.so`, after building the release
control as in the [README](README.md). Keep each source tree and its build
directory together so the index layout in the headers matches the objects.

```sh
"$lab/profile/check-ranges.sh" base build ranges-control
```

The [test](profile/ranges.cpp) links the real `TextureCacheCommon` and
`TextureDecoder` objects. It uses the public API with an independent
linear search. It checks pointer identity and order, including insertion
order at equal addresses and large ranges after small ones. Cases include
64 KiB boundaries, zero, adjacent ranges, partial batches, palette bursts,
buffer width changes, removal, release, reinsertion and clearing the cache.
It compares 373,427 ordered matches over 4,419 queries. A second run
exchanges the first two matches and must fail.

The final pass counts three operations separately, without the linear
reference. The rows below correspond to intervals 1–9 in the local CSV.
They are operation batches, independent of the picture measurements.
The scattered test inserts 4,096 entries across 128 starts. Sequential
uses 4,096 starts 4 KiB apart. Sparse uses 512 starts 64 KiB apart.
Each case issues 8,192 invalidations, then erases all entries in key order.
Checksums must agree. Counts include allocation, the primary map and the
test loops. All measurements use AArch64 instructions under QEMU.

| Layout | Operation | Control | Control memory instructions |
|---|---|---:|---:|
| Scattered | Insert | 13,708,130 | 7,726,610 |
| Scattered | Query | 44,882,313 | 9,318,894 |
| Scattered | Erase | 11,538,744 | 5,374,746 |
| Sequential | Insert | 4,232,627 | 1,494,698 |
| Sequential | Query | 2,611,089 | 409,212 |
| Sequential | Erase | 19,878,181 | 9,526,151 |
| Sparse | Insert | 488,442 | 182,098 |
| Sparse | Query | 1,007,841 | 100,936 |
| Sparse | Erase | 630,207 | 271,016 |

A discarded prototype used a map of 64 KiB pages, each with its own
sorted array. Scattered insertion fell to 5,550,868 instructions, but
sparse insertion grew to 748,920 and sparse queries to 2,015,249. It
also needed additional per-page allocations.

## Deferred insertions

[`--batch`](patches/batch.patch) delays sorting at most 128 entries.
The entry pointers already belong to the main map, and the pending
array holds only the start, end and pointer. A full batch is 2 KiB on
AArch64, plus the vector and the sort's temporary storage. A partial
batch is merged before a query or removal. Large ranges still follow
small ones in insertion order. This build reproduced all 373,427 ordered
matches and detected the deliberately swapped pair.

| Layout | Operation | Control | With batch | Memory with batch |
|---|---|---:|---:|---:|
| Scattered | Insert | 13,708,130 | 4,784,839 | 1,693,773 |
| Scattered | Query | 44,882,313 | 45,018,707 | 9,370,848 |
| Scattered | Erase | 11,538,744 | 11,575,655 | 5,399,335 |
| Sequential | Insert | 4,232,627 | 3,689,665 | 1,470,252 |
| Sequential | Query | 2,611,089 | 2,709,379 | 450,169 |
| Sequential | Erase | 19,878,181 | 19,914,998 | 9,550,714 |
| Sparse | Insert | 488,442 | 445,693 | 177,515 |
| Sparse | Query | 1,007,841 | 1,106,131 | 141,893 |
| Sparse | Erase | 630,207 | 634,815 | 274,088 |

The query phase includes any outstanding merge. Sparse queries increased
by 9.8% even without a pending batch. This is a reason to measure the
actual insertion and invalidation rates on the handheld.
