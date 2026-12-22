# Explicit input preflight for the alpha source offer

**Host / analysis, task 49 (partial, after task 42 review):** the existing
source inventory can generate a local preparation plan for every explicit
lock. It does not fetch, unpack, copy, sign, bundle, upload or authorize
publication.

Run from a clean checkout:

```sh
set --
for review in tools/system/*source-review.json; do
    set -- "$@" --review "$review"
done
python3 -B tools/system/release-license-inventory.py "$@" --source-offer-plan
```

If the exact inputs have already been collected privately, name that
directory with `--source-offer-cache /path/to/private/input-cache` instead.
Its paths are the exact lock coordinates (e.g. `core/...`, `boot/...`,
`providers/...`, `ports/...`), not local output paths. The program checks
SHA-256 and the regular-file identity, rejects links and unreadable,
missing or changed inputs with a nonzero exit status, and only sums
successfully verified input bytes. It never reads archive members or
runs a recipe. The full audit is included with the plan, without exposing
the cache directory or its contents. This is a check of already available
private input bytes; it is not a request to acquire unauthorized content.

Reviewed source archives and standalone notices with no separately recorded
restriction are **candidates**, not approved redistribution. Unknown,
unreviewed, restricted, non-commercial, mixed/prebuilt, firmware and
signed/data/assets stay held with reasons even if the locked bytes match.
Conditional inputs wait for selection and review. Held input bytes are
counted separately. The verified candidate byte count is the sum of the
raw locked input files, not an assembled corresponding-source bundle size:
`final_bundle_bytes` remains null and `can_publish` remains false.

**Open before a real source offer:** match the exact selected SYSTEM/pack
and loader output inventories with their Buildroot legal-info (including
host/extension and separately staged inputs); bind the exact ordered
upstream/local patches, complete notices, build/config instructions and
any source generation/relinking offerings to the candidate. The review
rows currently describe patch and evidence paths as human-reviewed
strings, not a complete machine-readable list of extractable members.
Do not infer permission from a reviewed notice or a successful cache
check, and do not copy opaque/restricted archives into a public bundle.
The source-offer command still needs a candidate-scoped input/material
manifest and owner decisions before collecting approved materials and
reporting the finished bundle size. See [ALPHA_SOURCE_INVENTORY](ALPHA_SOURCE_INVENTORY.md)
and [DISTRIBUTION_READINESS](DISTRIBUTION_READINESS.md).
