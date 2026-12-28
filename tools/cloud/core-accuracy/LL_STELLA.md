# LL: Stella same-version continuity (analysis, held)

The actual SYSTEM Atari 2600 provider on main
d995b8e5d319881b34068d5766232338ad2c49ae is Stella.
This is a plausible player-use priority from the configured
route, not observed player telemetry. No card or profile
was accessed.

An exact metadata-only fetch from the primary
[stella-emu/stella](https://github.com/stella-emu/stella)
repository succeeded:

| Field | Current birdOS pin | Current primary HEAD |
| --- | --- | --- |
| Commit | 5d737b2e54717753be235c4fd2cd172e307da623 | c0541eba79d8031345a6f35fb0a68dfbe418e7e0 |
| Tree | 2380687ba00172c8b26c1dfb8169e53b14330dd0 | 4b6ec60ee75296b8b634c5bd2d0855675e320ab2 |
| License.txt blob | 4189933be9f243b1d99dc4f10ff544a35bc7b9ec | Same |
| libretro Makefile blob | 85c8a02f3f0f9e65db064ef1efd734a7e149736e | 2d8cd756d37aafc9e5d842d8f91950938c7f9502 |
| Makefile.common blob | eb058e8faf708ed1da2f339c55a7d37f41787c49 | e9b6cc7e319a6f9398be23c2dd2ea5679b5cc206 |

The birdOS lock's full source archive SHA-256 is
9401f12e95980e5912ea1c91f68c40bb04b7847d379b2ad52ff76e88ecb6e991.
No archive was acquired. The metadata fetch contained two commits,
97 trees and zero blobs. The tree includes unrelated game
screenshots in documentation, GUI font data and icons; these
paths were explicitly excluded and no content was retrieved.
A narrower subsequent read of the common license and actual
libretro build definitions was started, but cloud transport
disconnected before the command process could be created
(recovery timed out after 45 seconds). One exact reattach
preserved only the metadata trees: 99 packed objects and zero
content blobs. No additional network or alternate retrieval
was attempted. Thus the license identity and build-file blob
paths are known, but their content and full legal native
dependencies were not verified in this attempt.

## Planned original normal-state invariant

The existing tools/system/check-continuity.py generates
tia(), a wholly original 4 KiB reset program that changes
the background and two diagnostic tone parameters every frame.
There is no retail game, external recording, song or BIOS.
The current birdOS core recipe selects stella-state.patch
and stella-start.patch in that order.

The narrow approved comparison would use the unchanged ordinary
observe helper and core-observe.c on the two exact native builds.
For each version separately, run normal play, save and fresh read
of that version's own generated state at 120, 121 and 122 warm
frame counts, compare the subsequent 240 picture/sample rows,
and repeat both independent sets. Do not use the full check
that modifies generated state footers, any damaged-state
case, cross-version state, user data or a fault-injection path.
The test would be a product-original normal-state invariant,
not an independent author accuracy suite.

Without the exact license and necessary source/build inputs
this family stops before native construction. No generated
test cartridge or state was executed, no emulator linked,
no continuity discrepancy or tested upstream fix is claimed.
No core, recipe, pin, source payload, firmware, game, protected
audio or production change is included.

The earlier LL tested families remain valid for their measured
scopes. Uncovered families requiring new provider materialization
are still incomplete; the repeated cloud interruptions are
a facility blocker, not evidence of emulator failure.
