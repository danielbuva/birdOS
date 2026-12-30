# H4: emulator defaults on a stickless handheld

**Verified / source and host only, main 2f0e2eb5.** Do not infer the
physical hardware from the universal controller profile:
`kernel/rocknix/stock-root/bird-controller-profile` exposes D-pad buttons
13–16, stick clicks 11–12, left axes 0–1 and right axes 2–3.
`tools/system/bird-app-run.h:pad_mapping` gives SDL the same controls.
The driver keeps virtual analog axes even without physical sticks.

| Route | What the local pinned build declares | Reachability / decision |
| --- | --- | --- |
| RetroArch automatic menu/hotkeys | `tools/system/h700-pad.py` compiles the pinned H700 profile and vendor settings, `bird-session.h` takes actual attached buttons. The shortcut editor's default hold is Select, with Start quit and explicit user choices. | Default hold reachable; user-selected L3/R3 cannot be physically pressed. Do not discard their saved mappings; H5 needs the physical capability. |
| Native small player | `apps/player/play-pad.h` maps common stick axes/clicks; `play-fit.h` accepts analogue D-pad mode. | No physical stick promised by a virtual axis; ordinary D-pad available. |
| N64 (parallel-n64, pin 7c5fcd0b) | `bird-dpad.h:dpad_usual` selects virtual left stick on a stickless N64 launch; existing Menu+X switches mode. | Left analog direction available one mode at a time. Right-stick C buttons explicitly still open in DPAD_STICK.md. No new C-button chord until a conflict-free mapping is agreed. |
| PlayStation (PCSX-ReARMed, pin e18c5746) | Libretro provider uses shared pad and analogue setting. Local lock identifies provider; exact core internal bindings not materialized here. | D-pad remains default; dual-stick games and click mappings need provider-specific test. Do not build or execute PS1 in this task. |
| DSperate (pin 6e87946d) | `tools/dsperate/birdos.ini`: stylus on right axis, touch on R3, pause on L3. Layout next/previous use triggers; screen swap uses mod+X. | Stylus movement, touch and pause need alternatives; layout/swap are explicit non-stick choices. Do not replace defaults on the dual-stick build. |
| DraStic | `start_drastic.sh` stages the provider's existing cfg and gptk; absent fast-forward/save/load defaults can be filled with Menu+R2/R1/L1 virtual controls. | Those three are independent of analog sticks; precise stylus/menu defaults still need the matched cfg/source input, not inferred from DSperate. |
| Dreamcast (Flycast2021, pin 603814c9) | Libretro common controller mapping; local core lock identifies actual provider. | D-pad-to-left-stick toggle available; exact analog and other core actions need matched source mapping. |
| PSP (PPSSPP 2.0.2, providers.sources) | Standalone build uses pinned SDL3; the recipe imports ROCKNIX provider files. | Existing Menu+X can select virtual left stick; core's control seed and remapping require exact provider input review. |
| PortMaster | `tools/system/portmaster-control.txt` declares ANALOG_STICKS=2. | This fixed declaration does not establish physical availability; owner-approved per-build substitution needed with the same external interface. |

**Host test:** `python3 kernel/rocknix/tests/test-stickless-defaults.py`
checks three DSperate declarations and fourteen common controller
bindings. Its original diagnostic path strings invoke the actual
`dpad_usual` function with matched synthetic physical-stick flags (zero
and two), across six systems. All twelve comparisons pass: the default
virtual stick is selected only for stickless N64. Only N64 asks for the
flag in this decision. The stub answers in memory; no file, device, game
or emulator is opened.

**Needs-owner-review.** H4 changes to defaults are held until the
build-time physical-stick count is defined and provider mappings are
reviewed. Verify actual core menus, access to the second stick and both
clicks, and conflicting controls on a matched source-built image, then
test each physical variant separately. This is not a claim that every
game on any system is playable without sticks. No emulator binaries,
saves, defaults, provider inputs or end-user settings changed.
