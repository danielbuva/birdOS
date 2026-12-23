# exFAT upstream maintenance (host source verification; proposed review)

Exact Linux7.0.11 locked archive, normal b2ebed3 source preparation
(23 vendor patches, all Bird patches/transforms, both panel hashes).
The eight defensive source reviews are separate, unselected and ordered
by dependencies. GPL-2.0-or-later directory driver files retain
upstream author/reviewer attribution. Official upstream source
commits and archive-patch SHA-256:

| order | commit | adapted responsibility | upstream patch SHA |
|---|---|---|---|
| 1 | 942296784b | preserve benign secondary metadata on rename/move | 67b7f29ee306283c8d05946aefd57e6235aae01747ef9a5e982bd52260ca12b5 |
| 2 | 896fcc9357 | preserve source until destination write completes | 5116b15aa2fffcfc954924e3293b8b84890d4a88affe37221d1659f531458a2b |
| 3 | cb9dbf8a4e | account allocated clusters consistently | f88f11e54a5cf6ae5810fae05bbc34844d0073bb1d3fb790d0a01a814d1ea3e8 |
| 4 | 48acff2eed | serialize free-space checks with allocation | 84c2110025ad1afbaa16cbcde5ff424435f8b59c3a145f3e7ead647f7e083882 |
| 5 | ce12a39bed | directory allocation cleanup | 0e3ea9e46fee37a407d715605c76bb0a9dd345224b0205c1bde8172f28e7b2bf |
| 6 | 0901a71e8c | entry creation cleanup | b4773795525283909a70d4ec4a3ab91bf1afb699d5c03a29a42a609cbdba6f60 |
| 7 | 7d390ca06f | remount dirty-state handling | 92acbba4f6013139a3656f3f2ab8bacc3536de60c963db9f581429f0e9550a2c |
| 8 | 3f5f8ee991 | entry lifetime maintenance | 672a755abcfcbbda22af8b92d8a5512d20fba2dc01ffdc9e97da860238980444 |

The first patch deliberately replaces the local shorter-name entry-count
assignment with upstream's count including retained secondary entries;
it must preserve the already verified local checksum behavior, not
revert it. Its local context comment/blank line were adapted. Apply
move ordering after that prerequisite. Accounting and bitmap-lock
adapt the older success path (num_alloc and no newer done label).
Entry cleanup applies after preservation. Others fit with context
offsets. No broader driver rewrite or production recipe selection.

`python3 tools/cloud/check-exfat-upstream-maintenance.py PREPARED_TREE`
copies only disposable source, applies each patch at zero fuzz and
verifies exact full C/header tree digest at every stage. Two applications
byte-identical. Actual pinned valid entry initialization, removal,
type conversion and checksum functions compiled together with the
actual directory entry struct and authored valid metadata:
in-place shrink with and without benign metadata, separate move with
larger name preserving both vendor entries exactly, independent
checksum and count, source unchanged before publication, zero disposal
calls for relocation, two deletion callbacks for final deletion.
Mock entry cache and disposal: no claim of physical clusters freed,
mounts or driver timing. Two host runs.
Actual per-stage target object rebuild and matched normal guest
filesystem control/candidate are separate pending checks. No malformed
image, exploit reproduction, real card, physical fault or release.
