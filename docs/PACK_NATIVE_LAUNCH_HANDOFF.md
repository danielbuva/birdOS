# Packed native game launch: handoff to the launcher owner (Codex 1)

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
same save identity as the embedded route for an identical pair:
`core_p1_<elf-sha256>_<info-sha256>`. A different pair gets its own
namespace. Release, archive and mount path are not save identity.

**First guest check:** in the existing source packs guest, stage
Gambatte but leave it unmounted. Submit a Game Boy request directly to
`bird-scope run` with the existing native-launch stand-in. Require exit
zero plus the native scope record and the expected save/state paths,
not just a status other than 75. Repeat warm, compare the owner to the
same embedded pair, and check missing/corrupt packs and same-name
overrides. Compare cold verify/mount and warm lookup separately from
app start; no pack discovery or mounting at boot.
