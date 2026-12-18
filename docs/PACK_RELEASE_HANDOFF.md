# Pack release handoff

**Verified (host):** Run from the repository root. The default checks the
staged assets only; it neither uploads nor writes the card.

```sh
python3 tools/system/release-pack-assets.py --tag "$TAG" --out "$PACKS" \
    --system-root "$APPROVED_SYSTEM_ROOT" --only core-gambatte mpv
# Check the exact same set without building again:
python3 tools/system/release-pack-assets.py --tag "$TAG" --out "$PACKS" \
    --only core-gambatte mpv
./run-host-tests.sh release-pack-assets
```

The first command invokes the existing pack builder. Replace the example IDs
with the reviewed set for that release. Provide its pinned optional inputs
if selecting those packs. The gate checks the version, exact file set, sizes
below 100,000,000 bytes, and SHA-256; no boot or runtime work is added. This
does not prove that a supplied source tree is the approved release or that
its assets are licensed for distribution.

**Experimental (mock upload):** For the separately authorized distribution
step, add `--upload` to the second command. It only targets the matching
existing draft in `danielbuva/birdOS` and never creates, overwrites or
publishes a release. It checks GitHub's uploaded state, size and SHA-256
for each pack before uploading the manifest, then checks the complete
draft again. Each inventory check also excludes unapproved `*.birdpack`
assets, because Pages downloads all assets with that suffix, not just the
ones named in the manifest. Other release assets may coexist.
Missing digest metadata stops the command; use a GitHub CLI
that exposes it, and inspect the draft before continuing. Keep the draft
unpublished and under one operator while running the command.
A partial upload or pre-existing name stops rather than replacing a remote
asset; review the draft inventory before an explicit retry.

**Verified (workflow source):** On publication or another configured Pages
trigger, the existing workflow fetches the latest release's pack assets into
`site/packs/`, checks listed digests and the same size cap, and publishes
them under the site's origin. If the release has no usable assets, the
workflow can fall back to plans-only mode. This change neither edits that
workflow nor triggers deployment by its file paths.

**Needs-owner-review:** Select the exact release, approved provider set,
licensing evidence, and matching SYSTEM before any upload or public release.
Live GitHub draft upload, Pages publication, and on-card consumption were not
run in this cloud-only change.
