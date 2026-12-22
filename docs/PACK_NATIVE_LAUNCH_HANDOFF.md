# Packed native game launch: handoff to the launcher owner

**Agreed for a private trial.** Distribution owns generation, deployment
verification and signing. Integration owns the native reader, selected
mount and guest checks. Leave existing signed releases unchanged.

For split builds only, bind `bird/core-routes.tsv` beside the verified
runner. Use ASCII, LF including the last line, literal tabs, no comments.
First line `bird-core-routes<TAB>1<TAB>RELEASE` uses the same release
as the shell route. Then one six-field row per permitted core route, in
byte order, unique by (folder, core). Use exact catalogue case, bare
core stem, pack stem without suffix and lower-case hex digests in the
order below. A header alone authorizes no native game. Keep the file
under 16 KiB. A split SYSTEM without this contract keeps its verified
shell path. Reject invalid tables and failed selected mounts before exec.
Require the same verified pack leaves through both paths on warm reuse.

**Integration trial** on C used a private mount namespace, the installed
kernel, a disposable release inventory and a stand-in frontend. The
original pack was unmounted. Cold launch and warm reuse each ran once
per request with the expected scope, provider and save paths. Missing,
corrupt, changed and unselected inputs failed before exec. The isolated
316 KiB RAM pack took 10.17 ms to verify and mount and 0.285 ms to reuse
(medians of ten pairs). These exclude the frontend and card I/O.
The signed handoff still needs the distribution producer and verifier.

**Contract.** Emit one versioned, release-bound TSV from the verified
selection. Sorted rows contain folder, core, pack ID, archive SHA-256,
ELF SHA-256 and .info SHA-256. GB and GBC remain separate permissions
even when they share a pack. Derive paths from known IDs, not arbitrary
filenames in the table. Generate the shell fallback and native input
from the same checked pack inventory. Bind it to the signed deployment
payload; writable card metadata alone does not authorize a route.

Resolve only the selected route at launch. Verify and mount it
read-only, or reuse the verified mount for the same release/pack/hash.
Use the exact matched core and metadata, not either user overlay.
Leave boot, embedded lookup and MPV unchanged for the first trial.
Pack failure must not fall through to an unverified provider. Keep the
same [save folders](DATA_V1.md#managed-core-ownership) as the embedded
route. Release, archive, binary and mount path are not save identity.

**First guest check:** in the existing source packs guest, stage
Gambatte but leave it unmounted. Submit a Game Boy request directly to
`bird-scope run` with the existing native-launch stand-in. Require exit
zero plus the native scope record and the expected save/state paths,
not just a status other than 75. Repeat warm, compare the owner to the
same embedded pair, and check missing/corrupt packs and same-name
overrides. Compare cold verify/mount and warm lookup separately from
app start; no pack discovery or mounting at boot.

## Alpha choices: build-time ownership, not the old verifier

**Experimental / host:** `tools/system/alpha-parts.py FULL_TREE` checks the
named parts on an intact source-built multilib SYSTEM tree. It groups each
directory as a unit, preserving relative links within the same mount and
refusing undeclared cross-pack links. It reports the existing canonical
paths and the links the recipe will install. The host fixture replays all
files, modes and existing links and toggles each part back into the base
with one flag. This does not change the older per-core lab packs, signature
contract, active image recipe, boot, or launcher.

The draft plan deliberately leaves Python, arcade `.info` files, entry
scripts, the 32-bit loader and `usr/lib32` in the base. RetroArch32 and its
three cores still need the ARM hard-float runtime. The initial compatibility
part claims the Box86/Box64 port-specific payload, not the entire 32-bit
library tree. Before moving more, measure the canonical full SYSTEM and
account for dynamic loading as well as ELF linkage. For PPSSPP, move the
config and its hard-linked default tree together; a per-file symlink tree
can change first-use copying. PortMaster's native code, Wi-Fi and Python
still use the established interfaces; 32-bit port support declares
PortMaster as a prerequisite.

Needs Mac: extract the exact independent `console-multilib/SYSTEM` with
`unsquashfs -d FULL_TREE SYSTEM`, run
`python3 -B tools/system/alpha-parts.py FULL_TREE >alpha-part-layout.json`,
and report any missing roots or undeclared links plus the materialized byte
sizes. Use an unmounted scratch directory; do not install this draft.

**Experimental recipe:** `BIRD_ALPHA_PARTS=1 tools/system/build.sh system-multilib`
branches only the final fakeroot staging step. It writes
`/work/console-multilib-alpha-parts/{SYSTEM,STORAGE,packs/}` in the source
builder volume; the unchanged command still builds the ordinary SYSTEM.
The private `packs/alpha-layout.json` records the build label, exact paths,
archive hashes and sizes, and prerequisite pack IDs. The LZ4 SquashFS
images use the existing writer. Files move only after all archives were
written. This is not the signed candidate format or a card image.
Do not install it: the launch, installer, signature and rescue work has
not been connected, and no boot or latency claim follows from the host test.

Needs Mac: run `BIRD_ALPHA_PARTS=1 tools/system/build.sh system-multilib`
on an up-to-date, prepared source volume with no existing
`console-multilib-alpha-parts` directory. Export that output directory
read-only; extract the built base and all parts together with the
ordinary full SYSTEM from the same revision into separate scratch paths.
Compare logical files, links and modes, split/whole compressed sizes, and
check for consumers of any remaining 32-bit library that could be
port-only. No flash, key or publication required for this check.

For the readback comparison, extract the ordinary full image as `full-tree`,
the experimental SYSTEM as `base-tree`, and each birdpack as
`parts/<filename-without-.birdpack>`. Then run:

```sh
python3 -B tools/system/alpha-parts.py full-tree --verify base-tree parts
```

This refuses missing/extra files, changed content or modes, an incorrect
mount link and a pack file manifest that differs from the compared source
bytes, without mounting anything. The manifest comparison reuses the
file digests already computed by the readback; it is not runtime pack
authentication. It compares the ownership as extracted;
use numeric SquashFS listings too if the extraction host could not preserve
ownership. Report each output image's byte count separately. The fixture
checks a hard link, but this comparison does not prove every inode identity
in a large build or validate ELF/dlopen consumers.
