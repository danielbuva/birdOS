# CB1–CB3 — Notes narrow read-only wrapping

The 640×480 Notes reader used the kit's ordinary line-break function to
measure the same text and then ran it again when drawing. Retain the accepted
line byte lengths and visible cell counts in a small temporary stack array;
if a trial scale cannot fit, stop measuring when all its available lines
are consumed. The normal scale selection, text translation, wrap rules, line
spacing, page transport fallback and pixels remain the same. Only the narrow
read-note route calls the new helper; no card path, load, edit, save, delete,
phone, or look behavior changed.

Native external standalone Notes processes received ordinary controller
buttons and a synthetic five-note file (short, 3→2 and 2→1 scale cases,
UTF-8 text, a note equal to a localized label). Compared original/current
whole panel snapshots, not just a checksum of selected content; ordinary
Back exited, exact source-file bytes and directory inventory unchanged.

Jan 2 2027 cloud x86-64, GCC `-O2`, all ten languages and both locked/unlocked
read-only routes:

| Geometry | Exact matched panel snapshots | Layout calls before / after | Bytes decoded in layout before / after |
|---|---:|---:|---:|
| 640×480 | 320 | 1400 / 940 | 70656 / 49218 |
| 720×480 | 320 | 500 / 500 | 24398 / 24398 |
| 720×720 | 320 | 500 / 500 | 24398 / 24398 |

The native uninstrumented English/Japanese representative routes added
102 exact matched panel observations across those three sizes. On narrow,
line-breaking calls drop 32.9%, decoded bytes drop 30.3%; this counts real
layout work along the actual user-facing route, not physical-device latency.
Initial list preparation is unchanged. No timing claim from a shared VM.

Uninstrumented native executable bytes unchanged (101776 narrow, 97560
wide/tall). Narrow GNU `size` text +544 bytes (75257→75801), data and BSS
unchanged. Wide/tall `.text` section byte-identical; full binary build IDs
may differ in separate absolute source folders. Native GCC stack-use reports
288 bytes for the new bounded helper versus 96 for the normal wrapping
function, and 16 more bytes in `notes_open` (2896→2912). This is transient
stack use, no new persistent allocation. The earlier repeated layout work
is removed; the small bounded CPU/stack trade is confined to the narrow
reader or another explicit caller. No GPU/handheld/QEMU or save test claim.

Default ordinary external regression (English/Japanese, all three geometries):

```sh
python3 -B kernel/rocknix/tests/test-conformance-notes-wrap-fit.py
```

Repeat the exact before/after experiment, including opt-in source-local
instrumentation in temporary copies only. The baseline is the revision before
this change; no checkout/branch mutation or generated output retained:

```sh
python3 -B kernel/rocknix/tests/test-conformance-notes-wrap-fit.py --against 3b3800b4e4c99c2a085e65f656996da864626752 --measure --all-languages
```

Do not interpret these host counts as target frame time. Complete device
and protected app/game-state paths remain out of scope.
