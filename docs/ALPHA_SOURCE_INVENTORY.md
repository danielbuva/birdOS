# Alpha source inventory

**Analysis / needs-owner-review.** This inventory does not grant release or
redistribution approval. It is the review input for cloud board task 42.

```sh
python3 -B tools/system/release-license-inventory.py > locked-source-review.json
python3 -B tools/system/release-license-inventory.py \
    --review reviewed-locks.json \
    --legal-info /path/to/exact-build/legal-info/manifest.csv \
    --legal-info /path/to/exact-build/extension-legal-info/manifest.csv \
    --check-reviewed > alpha-source-review.json
```

The command starts with the same lock reader as the configurator and adds the
explicit ports lock. Each reviewed record is keyed by the exact emitted file
ID and must supply `sha256`, `license`, `restriction`, `patches` (in applied
order; empty only if reviewed and none), and `evidence` (specific source
notice or recipe paths). Unknown and stale inputs cannot pass full review
coverage. Buildroot declarations stay separate from the exact locked
archives until matched; a package name or license label is not a provenance
join. Review the JSON before sharing it.

**Host, no compiler:** the coverage test matched **171 explicit locked
archives/inputs** (158 common, boot, provider, reader, ABI and core inputs
plus 13 port inputs), rejected unknown and stale review records and imported
a synthetic legal-info manifest without exposing its local source path.

**DraStic notice:** DraStic emulator by **Exophase**. Redistribution
permission is **unconfirmed**; credit is not permission. Keep this row
separate from source-built software and record the exact owner's
disposition against the candidate, as described in [ALPHA.md](ALPHA.md).

**Open:** tie the selected alpha artifacts to their resolved base,
compatibility and port legal-info and archive inventories, record the exact
ordered patch sets/recipe options, and review embedded prebuilt payloads,
non-commercial cores, firmware, fonts and data separately. Supply the
corresponding source, build scripts/configuration and notices required by
each reviewed component; a Buildroot source tree or a metadata-only list
does not cover separately staged files. See
[DISTRIBUTION_READINESS.md](DISTRIBUTION_READINESS.md) for owner decisions.
