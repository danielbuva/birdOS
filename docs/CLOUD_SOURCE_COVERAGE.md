# Source coverage inventory (T2)

**Analysis, 2026-12-30; not executed coverage.** Reviewed main
`f77e7767` plus the ordinary fixture additions through T1 on
`dot/stability`. This inventory deliberately distinguishes a reference
to a file, compiling it, and exercising its behavior. It is not a
statement of line or branch coverage.

## Scope and reproducible method

List tracked top-level launcher C/C++ sources and headers (not theme
subdirectories or generated headers), `tools/system/bird-*` C/C++/Python
sources and headers, and app C/C++/Python sources and headers. Exclude
generated headers and named check/test sources. Search the tracked
`kernel/rocknix/tests` C/C++/Python/shell sources and
`tools/system/check*` of those types for a repository-relative path or
unambiguous source basename. Expand the resulting set transitively
through quoted, source-relative includes. This conservative textual
heuristic misses constructed paths, import names, non-relative compiler
include paths and named executables. It can also count a prose mention
as a hit. Verify candidates individually before assigning work.

| Area | Sources | Literal reference | Include only | Neither |
|---|---:|---:|---:|---:|
| Launcher | 65 | 40 | 25 | 0 |
| System/supervisor | 119 | 96 | 18 | 5 |
| Apps | 148 | 104 | 33 | 11 |

The 16 unresolved by that heuristic, *not* 16 proven uncovered files:

- System: `bird-clip.c`, `bird-level.h`, `bird-linkprobe.c`,
  `bird-loads.h`, `bird-msx.c`.
- Apps: `cloud/cloud_app.py`, `guide/index.py`, `guide/page.c`,
  `kit/bird-lock.h`, `patches/index.py`, `romm/romm_app.py`,
  `scraper/picture-index.c`, `tv/guide.c`, `tv/trial/serve.py`,
  `vulkan/recomp.c`, `welcome/quail.py`.

Examples of confirmed false negatives: `test-bird-tv.py` constructs
`APP / "guide.c"` and compiles the actual source into the CLI, with
program-guide assertions; cloud and ROMM modules are explicitly imported
by sync tests. `bird-lock.h` is included by the playtime screen through
a compiler include directory. Bluetooth check names the executable
rather than its .c file. Do not duplicate existing tests merely to add
a literal filename.

## Native coverage review and T3 queue

| Source/group | Existing evidence | Next ordinary coverage |
|---|---|---|
| Launcher main, slot launcher, input tester | Actual native include harnesses (launcher-runtime, large-library, cart-theme, recent-games, menu-dim, input-tester, collection-screen). | No blanket duplicate. |
| Launcher pictures, quick, collections, details, shelf, keyboard | Included transitively; selected routes exercised in screen/menu tests. Keyboard functions lack direct independent checks; typing is exercised by the collection-screen route. | T3a: in-memory ordinary keyboard editing and geometry. Shelf inverse is already covered. |
| Supervisor adopt, switch | `test-save-adoption.py` exercises the actual scope adopter; `test-game-switch.py` compiles scope and switch paths, but full switch test requires writable cgroup facilities. | T3b: rootless switch list/limit normal selection with original generated names; no game, cgroup or service operation. |
| Supervisor init, pair, audio, ready, dev | Actual source in named host fixtures or stand-ins; not every path is exercised. | Keep existing owner boundary. |
| System pack, handover, openbor, PSP write | Transitive inclusion or guest/recipe evidence, not proof of all behavior. | Requires matched guest/provider inputs or owner coordination. No pack trust, handover or save-write changes in this queue. |
| `bird-clip.c` (268 lines) | No direct or transitive source hit in this scope; existing clip checks compile its save/ring sibling and header helpers, not the recorder. | Actual recording requires matched encoder/PipeWire facilities; held. |
| App Browser `browse.c` (~67 KB) | Browser test builds starter/stand-ins, and render-memory extracts `show_buttons`; not the complete engine. | T3c: ordinary actual display helpers and original geometry/text; no URL, browser service or network. |
| App Vulkan `page.c` (~23 KB) | Heading/hint/description tests exercise exact isolated kit calls, not the whole result page. | T3d: ordinary result-page render with invented chip/driver strings, no actual GPU or run-checks invocation. |
| App Vulkan `check.c` (~33 KB) | Recipe/source evidence only. | Requires appropriate GPU/Vulkan facility; held. |
| App SunVox `pad.c` (~14 KB) | Stick inventory is text-only; no actual source runtime harness found. | T3e: exact normal analog-stick curve in native host harness; optional fake renderer, no proprietary program/synth/audio. |
| App player headers, game switcher, scraper headers | Existing tests compile containing actual source; coverage of individual routes varies. | Retain existing ordinary checks first; investigate only demonstrated gaps. |
| Clock zones, welcome images, Guide fonts, QR data | Generated/static data reached by respective build/app/kit tests. | No independent runtime test solely for a generated file. |
| App terminal | Actual build attempted by test-app-terminal (conditional facility skip); display-memory extracts draw_help. | Record missing build facility, not an untested source claim. |

Additional small candidates in the heuristic list need executable/import
and fixture tracing before any claim of missing coverage. T3 tasks add
focused original positive fixtures, one source area per commit. T4 should
replace text-only checks only when the native check measures the same
contract; no deletion of an existing assertion on the basis of an include
or build alone. All findings here are source analysis, not physical
hardware or full-suite run evidence.

## T4 — native replacements, not fewer checks (host)

The settings-owner inventory now enumerates the actual compiled native
session keys and validates all 29 independent in-memory lookups. Its
launcher side compiles the actual menu and checks six documented paths,
eight ordinary nondefault choice values and one open/read/close per lookup
using a memory-only stand-in. The original exact documentation checks and
compiler-free structural fallback remain.

Keep structural checks for structural contracts. Examples examined:
`test-screen-name.py` scans all quoted UI strings and text assets,
including strings a particular runtime tour might not display;
`test-release-launcher-headers.py` and `test-release-launcher.py` check
the complete source copy list across conditional includes; `test-state-formats.py`
checks reviewed source identity rather than asserting compatible runtime
states. An ordinary render or successful build cannot replace these
contracts without losing what they check. Kernel/boot switch declarations
and HDMI/device routing assertions also remain outside this ordinary
host lane. No speculative deletion or broad mixed-case run.
