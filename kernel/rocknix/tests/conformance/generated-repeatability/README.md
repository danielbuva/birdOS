# CF2a — generated Clock and File sharing tables

Two separate temporary source copies, distinct working directories,
source mtimes and SOURCE_DATE_EPOCH values (2000/2020), Python hash seeds
17/393; invoke the **actual** ordinary generators, compare all output bytes,
print first differing byte if any. Original input and source remain intact.

```
python3 -B kernel/rocknix/tests/test-conformance-generated-repeatability.py
```

The host zone table is tzdata 2026c `zone1970.tab`, SHA-256
`77b5e45415fa684fcc42de3421a6b0f15cc9b2c137f258083850346e8f76eea8`.
A different approved table must be supplied with both `--zone-table` and
`--zone-sha256` explicitly; missing or mismatched default facility is skip77.
The file routing table uses the repository catalogue at the tested revision;
only `make-page.py --tables` runs (not the page's signing/sealing functionality
or any network service).

Jan 2 2027 cloud host, Python 3.12: both output pairs match exactly.

| Generated file | Bytes | SHA-256 |
|---|---:|---|
| Clock zones.h | 16,122 | `76e7f8c02398a1e5bf15f97da79c84cad6565e10bb58a4727f6cc12b93f26cae` |
| File routes.json (85 systems) | 13,838 | `7db34f08c75f54a56bce18b9b479d3d16fd2370daebd76c781dc0af903ab82b8` |

Clock generated header also matches the checked-in one byte-for-byte.
These two repeatable generators do not establish full release or compressed
SYSTEM repeatability. No production changes, output files discarded.
