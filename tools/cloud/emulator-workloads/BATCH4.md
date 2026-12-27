# Final workload disposition (host and analysis)

Board task MM: 15 of 15 requested console categories screened, six selected,
nine held. The preceding three reports retain exact author links,
licensing details, immutable artifact identities, native versions,
paired picture/PCM trace hashes, and limits. No protected firmware,
commercial games or protected musical content was acquired. No ROM,
BIOS, source payload of a demo or game, or compiled emulator is committed.

| Console | Selected original or hold | Evidence |
| --- | --- | --- |
| GB | 10 PRINT v0x02 | Matched two cold 4,200-frame runs; 3,899 settled picture transitions. |
| GBA | ProcessingGBA Rotate v0.2, limited | Matched two cold runs; 265 settled changes, longest gap 45 frames. |
| NES | NES Ball Demo v1.0 | Matched two cold runs; 3,899 settled changes. |
| SNES | Dizworld default Y / Flyer, limited | Matched two cold runs; exact 32-frame PPU/HDMA loop with small animation. |
| Mega Drive | SGDK Bitmap Particle | Matched two cold runs; 1,377 settled changes, longest gap 3 frames. |
| PlayStation | Held | No isolated original executable from the screened mixed release. |
| N64 | Held | Special emulator-specific microcode recognition or unavailable fixed author binaries. |
| Dreamcast | Held | No cleared fixed standalone artifact and verified matching runner. |
| Saturn | Held | Disc rights and workload availability not established. |
| PSP | Held | Source and embedded asset/music rights unverified; no native host runner established. |
| DS | Held | Original DSMA archive verified; approved video-only path completes two matching traces of solid white pictures, no moving scene. See batch 3 follow-up. |
| GBC | GDMA Guy 1.0 | Matched two cold runs; 3,899 settled changes; exact 32-frame recurrence. |
| 32X | Held | See below. |
| PCE | Held | See below. |
| Arcade | Held | See below. |

A total of 50,400 actual emulated frame calls were recorded for the six
selected artifacts over 12 independent no-input cold starts. Every pair
matched its full picture and PCM trace exactly. Scene periods measured
only when the complete settled sequence matched, not just an isolated
picture. All six have changing pictures during a nominal 60-second
settled run; the GBA and SNES references have limited visible animation.
This is deterministic workload selection, not a gaming-performance
measurement or a claim that six workloads cover all core functions.
Neither initial loading nor mere matching static output qualifies.

## 32X, PCE and arcade screening (analysis only)

* **32X:** [Victor Luchitz's YATSSD](https://github.com/viciious/yatssd/tree/86ebafa5dfaca8a2673dc7717f09e3b4e750ab49)
  uses both CPUs for tile and sprite drawing, screen-shift scrolling,
  parallax and software scaling. Its
  [license/credit statement](https://github.com/viciious/yatssd/blob/86ebafa5dfaca8a2673dc7717f09e3b4e750ab49/README.md)
  covers source files without other headers under MIT, but explicitly
  imports graphics from the
  [Little Game Engine](https://github.com/mills32/Little-Game-Engine-for-VGA-EGA).
  No exact independently licensed asset selection or verified audio
  content was established for the original built file. Its
  [release page](https://github.com/viciious/yatssd/releases) does not
  establish those rights. The MIT code grant alone is insufficient.
  No artifact downloaded or core built merely to claim a run. 240p
  Test Suite is interactive and not a selected no-input moving scene.
* **PCE:** [yhzmr442's jspce](https://github.com/yhzmr442/jspce/tree/d4339bae5fb2253b8b3d110e256405d928a3afc4)
  has MIT-licensed source and several original HuCard test binary
  candidates, but the exact corresponding assembly and sustained
  behavior for a chosen binary could not be established from accessible
  author source. No candidate fetched without that review.
  [Zig MOS examples](https://github.com/kassane/zig-mos-examples)
  offer Apache-2.0 source with PCE color-cycle examples, but there is no
  [author binary release](https://github.com/kassane/zig-mos-examples/releases).
  [Peter Lemon's PC Engine assembly programs](https://github.com/PeterLemon/PCE)
  provide prebuilt demos without clear reuse terms in the reviewed
  directory; some examples also include samples. A locally generated
  test in the existing core-accuracy suite is not an exact downloaded
  original author artifact. No PCE replay or repeat claim.
* **Arcade:** MAME's own
  [free ROMs page](https://www.mamedev.org/roms/)
  explicitly limits its listed distributions to the hosting site and
  non-commercial use. That is not a general free-software or asset
  license. Neither those original game images nor protected music were
  downloaded. [Neo Geo SDK releases](https://github.com/eaglesoftware777/neogeosdk/releases)
  include original games and an open alternative BIOS project, but the
  published test description uses EagleBIOS and specific machine
  configuration. No independent exact soundtrack/asset rights,
  ordinary no-additional-firmware core path and cold trace were
  established for a selected original. No binary or BIOS downloaded.
  "Arcade" itself spans distinct machine families, so a future
  qualified selection needs its exact board, core and dependency
  identity.

The nine holds are unresolved evidence gaps, not bans on researching or
using a legitimately available program later. In particular, legal
artifact availability is independent of whether an emulator is capable
of loading it. The DS artifact now completes video-only host observation,
but remains held because the actual output is blank. A compatible runner
and moving scene still need to be demonstrated.

## Device handoff

Use the six exact manifest artifacts on the existing installed product
cores and the same native content intervals, with a fresh temporary
profile and matched settings. Measure actual device clocks and timing
without the trace wrapper's state serialization overhead. Check that
repeat behavior and screens match their documented workload, and
separate rendering, sound, input readiness, power and thermal effects.
The host traces do not supply handheld latency, energy, timing, audio
fidelity or core correctness claims. The manifest does not silently
substitute another artifact for any of the nine held systems.
