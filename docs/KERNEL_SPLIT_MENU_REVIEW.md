# Version A actual early-menu fixture (experimental)

2026-12-24 **host + guest**, source-only review branch,
[boot review #5](https://github.com/danielbuva/birdOS/issues/5#issuecomment-8020976748).
This extends—not replaces—the prior [pre-init study](KERNEL_SPLIT_A_REVIEW.md).
No release, device, loader, fault-handler or publication change.

Current main `f612f18` kernel recipe (including panel_early=1 and
startup changes); exact pinned Linux/vendor source, prior verified QEMU
8.2.2 archive hash and current unchanged H700 patch, GCC14.2 / ld2.44,
nameless1 -ffunction-sections, zstd1.5.7. Actual control Image SHA-256
`f893ca109ef44a033c51f8fb468cf96482fdd84ae6967458761dd03623f1bb73`;
both overlay DTB hashes match the recipe as before. Debian signed
source-index dosfstools 4.2 orig tar SHA
`64926eebf90092dca21b14259a5301b7b98e7b1943e8a201c7d726084809b527`,
static Debian ARM64 BusyBox 1.37 and the exact vendor init/functions
(substituted init SHA `3473415af0cf5df44e70259c3392817b1df421a12a617ec083ec018ff51dbc48`).
Clang/LLD19 rootless. We build the real early archive and real launcher,
not a synthetic marker writer.

## Real menu boundary

The existing main fixture `tools/cloud/check-two-lines.py --only whole
--forms one` passed on the current fully loaded control. The real
launcher log says first_frame_visible/input_ready=1, H700 Gamepad
event4, then storage ready; the marker exists in /run/bird, PID1 1,
FOLDERS/WRITABLE and fixture checks pass. SYSTEM is only the fixture's
small stand-in, **not a game test**.

Matched actual early launcher SHA-256
`149864fbe5ee063a994b61f46e51a2de36c978f6995b607e72136d38ccacfa1b`.
A named relink of the same production compile object (only removal of
strip) matched the executable PT_LOAD byte-for-byte, SHA
`c82ee9c6ee80ef5efe8af3b0c7e8d9ca37f3a6de24808787d631cc5a4b5cba6b`.
The string /run/bird/bird-first-frame-ready is at 0x200698; the
successful openat path performs its close syscall at 0x29344c,
and the instruction after close is 0x293450. Trace observes both
addresses in that order and exits after the successful-open close,
not a guessed older launcher address. The existing fixture proves
the actual marker is produced; the trace harness verifies the
exact launcher SHA before running and requires a complete trace.

The fresh verbose matched control real-menu traces at speed 5
(both panel DTBs) observed 6,868 and 6,869 attributed function names
(6,852 normalized union), and 364 unattributed instruction addresses
on each. Added the 42 new names to `ran.txt`. Retained all prior
lists; 20 observed verbose-console/fallback names now live in
`verbose-ran.txt` alongside `ran.txt` and are always used by
`order.py` even on quiet starts. Current actual fully loaded settled
front 3,333,871 B vs matched none 5,012,932 B (70.55 ms transfer E),
late 1,812,389 B, actual linked audit 0 late of 12,593 alternatives,
1,025 switches and 20 constants. Both panel guests on the real
early-menu fixture, fully loaded settled link, speed 5: **zero
late instruction/read/write observations through the marker**,
no unattributed late hits. This is not yet a missing high mapping
or publication proof.

The profile uses the existing fixture's card creation; its fill is
always done with the fully loaded control. Trace exit is deliberate
at the real usable marker; a full ordinary fixture run is separate.
All card operations are on private disposable regular files.
Use the exact matched QEMU plugin and launcher addresses above
for these inputs only; recompute for another launcher. No
physical latency or cache claims.

## Revised alias mapping probe

**Guest, experimental, both panel models at speed 5.** As the boot
owner directed, the initial identity and high executable maps still
omit the late span. The linear alias stays writable and NX, but
the existing RO update skips the late span. A read-only diagnostic
checks known mapped control addresses, high translation faults,
a successful write translation on the linear alias, and actual
leaf PXN/UXN set and no RO bit for each late page. No actual write
to late text, publication, or runtime fault handling is implemented.

The first revised link timed out before output. A bounded exception
log attributed the first breakpoint to the existing
pgattr_change_is_safe gate inside __create_pgd_mapping_locked.
The normal full linear mapping had blocks crossing the two late
boundaries; the early RO update could not safely change partial
blocks. **Retain that guard.** Form all three linear segments at
initial mapping, with their original non-executable attributes, so
the partial boundaries use proper page mappings. Also retain the
observed is_valid_bugaddr fallback in ran.txt. This is an actual
mapping-boundary correction, not weakened verification.

The exact unselected six-file
[guest patch](../tools/kernel-split/absence-review/guest-map.patch)
supersedes the earlier absence-only patch at 9f93a21. It applies
zero fuzz to the prepared current source; no default recipe changes.
Final revised current link SHA
`b5ed29f325698ef3a6c9a54ad2d758141c203f9cf7be28ba8bf13ff4f76911b3`.
Packed 3,334,496 B front, 1,812,383 B late vs matched no-hole
5,013,277 B: **70.54 ms transfer estimate**. Linked record audit
0 late destinations of 12,593 alternatives, 1,025 switches, 20
runtime constants. The old ordinary no-hole control and current
fully loaded fixture are separate tests.

**2/2 real early-menu traces with the actual new mapping**: one
per panel model at speed 5, serial diagnostic high absent and
linear late RW NX; both pass with zero late instructions, physical
reads or writes before the verified marker. No unrelated future
latency, cache, game or publication claims. The following reproduces
the test on the exact inputs above (absolute paths: R is current
fixture checkout, W disposable work directory not yet created,
Q patched QEMU, C fully loaded control Image, I settled Image,
E matched vmlinux, D1/D2 matching DTBs, B static BusyBox, DOS
dosfstools source tar, S pinned scripts and INC QEMU include/qemu):

    SCRIPTS=$PWD/tools/kernel-split/delay-review
    cc -shared -fPIC -O2 -fvisibility=hidden -Wall -Wextra -Werror \
      -DBIRD_STOP_AT_ENTRY=1 -I"$INC" "$SCRIPTS/preinit-trace.c" -o "$TRACE"
    python3 -B "$SCRIPTS/check-menu-trace.py" --alias-gate --speed 5 \
      --launcher-sha 149864fbe5ee063a994b61f46e51a2de36c978f6995b607e72136d38ccacfa1b \
      --close-pc 0x29344c "$R" "$W" "$Q" "$C" "$I" "$E" "$D1" "$D2" \
      "$B" "$DOS" "$S" "$TRACE"

The actual menu gate here is a **negative mapping experiment**:
the host exits at the real usable marker, before later part
publication. The low identity-map absence is source-verified;
the high/linear runtime translation check is at paging initialization
on the boot CPU. Actual forced miss handling with private stack,
flag ownership, timeout, verified decompression, publication,
restart and final game remain outstanding.
