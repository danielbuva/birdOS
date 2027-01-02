# Generated library catalog (CF2)

**Host, verified:** actual `generate-launcher-catalog.py`
`--from-inventory` mode built the C header, normalized inventory
TSV and binary catalog from seven fictional valid metadata rows:
four games across two systems (one repeated display name, a nested
path and an accented name), plus one Listen, Read and Watch item.
There were no media or ROM files, actual user data, card scans,
emulator builds, startup, release or hardware operations. The
generator read only copied source and the newly created inventory;
all outputs were disposable cloud files.

Two independent roots and a second test pair used input mtimes and
SOURCE_DATE_EPOCH 946684800 / 1577836800, PYTHONHASHSEED 17 / 393,
C locale and UTC. Each round-tripped inventory matches its input
exactly. All output names, 0644 modes and 6,449 total bytes match,
with no first differing byte; no production correction.

| Output | Bytes | SHA256 |
| --- | ---: | --- |
| catalog.bin | 856 | 8b6578a4a883a421998446ea4dee42916e4095217be5608ea4d664486fd778f3 |
| header.h | 4,843 | 0483ba9fc5181628e68a0f7e5d78b76bd2be886910e26457f278eedae7b461ce |
| inventory.tsv | 750 | eb032d2f9334b0e7ffe9eeba6cc0f5d5784b5ab3c601bed402e48603d0acb82c |

Replay using the existing extended generated reproducibility gate:

```sh
python3 kernel/rocknix/tests/test-conformance-generated-repeatability.py --catalog-only
```

This is construction reproducibility for a fixed, ordered, ordinary
metadata inventory, not a claim about arbitrary permutation,
actual card discovery, launch or runtime behavior.
