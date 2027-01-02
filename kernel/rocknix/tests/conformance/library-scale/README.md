# BF2: deterministic fictional large libraries

**Host, external indexer.** These fixtures are independently generated
address-only placeholders, not runnable game software. Every scale is
a prefix of the same seeded library. The 500-entry case is created
independently twice and compared by relative path and content hash.
The indexer is a separate process, not an imported implementation. No
game or emulator is started.

Reference boundaries: [Library Index](../../../../../docs/LIBRARY_INDEX.md),
[Menu](../../../../../docs/MENU.md), and the existing
[frontend checker](../../../../../tools/frontend/check.py).

## Reproduce or generate

From the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-library-scale.py --index-only
python3 -B kernel/rocknix/tests/test-conformance-library-scale.py
```

The first command only tests the actual indexer and can pass without
guest tools. The second does those observations, then runs the
existing full guest menu checker if matched inputs are available; it
returns explicit facility skip 77 if not.

To retain a library for review, give the generator a **new absent**
directory (not real media):

```sh
python3 -B kernel/rocknix/tests/test-conformance-library-scale.py --seed bird-fictional-library-01 --count 20000 --generate /tmp/bird-fixture-review-unique
```

All 500 / 2,000 / 5,000 / 20,000 entries use valid filenames within
220 UTF-8 bytes per leaf; all are in a fictional GBA collection. They
include Latin, accented Latin, Greek, Cyrillic, Arabic, Hebrew,
Devanagari, Thai, Japanese kana/Han, Han and Hangul. Distinct nested
paths deliberately share the same title and identical placeholder bytes
in some cases. Long title stems exceed 140 UTF-8 bytes. Optional
artwork is represented by valid original 2×2 PNGs under `images`
for a sparse subset; descriptions and artwork are absent for most.
There are no commercial assets, downloaded metadata or executable
scripts. Every source file is checked exactly before/after ordinary
indexing; the inventory is checked for each independently known
relative path, and the repeat inventory/catalog must be byte-identical.

## Host observations, 2027-01-02

Default seed; four actual indexer invocations followed by four unchanged
repeat invocations. Source input digests are independent of the indexer.
All four inventories had exactly the expected number of entries and
every distinct relative address exactly once.

| Entries | Long names | Same-title/same-content addresses | Without artwork | Wholly non-Latin stems | Wholly non-Latin stems labeled UNTITLED | Distinct displayed labels in index |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 500 | 50 | 50 | 479 | 222 | 222 | 206 |
| 2,000 | 200 | 200 | 1,914 | 897 | 897 | 806 |
| 5,000 | 500 | 500 | 4,783 | 2,247 | 2,247 | 2,006 |
| 20,000 | 2,000 | 2,000 | 19,131 | 8,997 | 8,997 | 8,006 |

All original source names and bytes remained identical; duplicate
addresses and long names remained present. **Presentation finding at the
external inventory boundary:** wholly non-Latin stems lose their distinct
label and are reported as UNTITLED, even though their exact original path
is retained. Distinct same-title editions remain distinct addresses.
This is not a finding about the visible launcher. How titles are rendered,
scrolled, searched, disambiguated or selected is unverified.

## Guest menu boundary

To exercise the real early/later menu, set the matching guest inputs used
by the existing [frontend checker](../../../../../tools/frontend/check.py):

- `BIRD_MENU_GUEST_KERNEL`: compatible ARM64 guest kernel with graphics and input support;
- `BIRD_MENU_GUEST_MODULES`: matching extracted module directory, including
  `virtio_dma_buf.ko` and `virtio-gpu.ko`;
- `BIRD_MENU_EARLY_LAUNCHER` / `BIRD_MENU_LATER_LAUNCHER`: matching full built
  menu executables;
- optional `BIRD_MENU_GUEST_BASE`: corresponding full launcher base asset,
  if required;
- actual compiler, QEMU, cpio and mke2fs command paths on PATH.

This optional adapter hands the actual generated catalog to the existing
checker via its supported `--card` facility. It checks one ordinary
selection and return selection per size against the known Apple address,
using the checker's own original Apple/Banana/Cherry path fixtures.
No content is launched. This is deliberately a **catalog-only menu
request/picture** witness, not full-card integration: the checker's guest
does not contain all the source address placeholders or sparse artwork.
It does not establish list navigation or a visible text-fit oracle;
it exports guest screenshots into the disposable working directory.

**Not executed in this cloud:** matched full launcher inputs, compatible
virtio display/input kernel and normal guest tool commands were not
available. The default run returned 77, separately from all four actual
host indexer passes. No screen sorting, launcher state, title scrolling,
cover drawing, text overlap, guest/device timings, or actual hardware
behavior is claimed. To validate that, load an original generated
fixture on an approved disposable matched guest and drive the real
program from outside (not private launcher functions).
