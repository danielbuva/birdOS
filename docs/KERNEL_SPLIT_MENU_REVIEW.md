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
