# Stickless controls (H1)

**Verified / analysis and host source test only.** On the current main
(2f0e2eb5), run
`python3 kernel/rocknix/tests/test-stickless-inventory.py`.
It compares the textual native references with the reviewed
`kernel/rocknix/tests/stickless-inventory.tsv`. The inventory records the
actual matching source lines, not line numbers or generated menu indices.
`--print` produces an updated list for review; it does not change files.
The check includes 145 references in 43 paths. It detects additions,
removals and edits to the selected input symbols and English text, including
references which already have a non-stick alternative. No hardware, input
device, game, player or desktop session is started.

## H2/H3 review: reachability and wording

| Route | Current own-source evidence | Stickless decision still needed |
| --- | --- | --- |
| Plain menu, details | `launcher/bird-launcher.c`: default `LOOK_PAGE_BUTTON` is Select; `bird-details.h`: A/Menu also leave details | No change to ordinary default |
| Dipper/Pipit/Magpie looks | `LOOK_STICK` and `LOOK_PAGE_BUTTON BTN_THUMBR` are look-specific | Existing alternative and hint review by theme owner; no theme edits |
| Shared app lists, Guide, Photos, game menu/switcher, Licenses | `KIT_STICK_*` appears alongside D-pad direction cases | Keep the D-pad alternatives; no synthetic stick injection required |
| Terminal | `button()` has left-stick arrows, right-stick scroll, L2/R2 page scroll, and D-pad arrows outside keyboard mode | Keyboard-mode arrows and finer scroll need reachability review |
| Browser | D-pad jumps links; left stick moves pointer; right stick scrolls; starter considers stick capability | Free pointer and scrolling may need alternative input; review detection and controls |
| SunVox | `pad.c` left-stick pointer and right-stick scrolling | Alternative controls, including precision, need a separate review |
| Moonlight | help names left-stick mouse and right-stick Racing; `pc.c` binds Racing triggers to axis 3 | Do not imply unsupported pointer/racing controls; remote-stream functionality not exercised |
| In-game zoom | fixed-controls mapping Menu + R3/L3; game menu renders both hints; Menu + D-pad pans | Separate zoom-in/out chord or action needed; keep existing sticks behavior intact |
| Shortcuts | `shortcuts.c` permits Select or L3/R3 to hold; user mapping parser names both clicks | Select is available; omit unavailable choices later without erasing old mappings |
| Input tester and shared pad | input tester lists stick axes/clicks; kit maps physical axes to events; held-pad checks inspect axes | Build-time device fact must drive visible controls; retain shared input API |
| D-pad as stick | existing Menu + X and game menu row, driver mode and per-game preference (see DPAD_STICK.md) | Already valuable; not a replacement for simultaneous two-stick controls |
| DSperate | `tools/dsperate/birdos.ini` maps stylus touch to right-stick click and pause to left-stick click | H4 must find equivalent reachable controls without changing existing mappings |
| Picture-in-picture | `tools/pip/bird-pip.c` reads left-stick values | Check existing directional alternative and hint in H2/H3 |
| Emulator/port mapping | native libretro pad/analogue mode, controller profile, SDL mapping, PortMaster declares two sticks | H4/H5 need per-emulator/default evidence, not a blanket remap |

## Boundaries

This is an inventory of local source contracts, not an exhaustive proof of
an emulator's internal menus or the meanings of numeric button/axis values
in upstream code. Generated tables, source patches, binary content,
guest/check programs, and language-pack copies are intentionally excluded;
the English keys and code are the review anchors. H4 must separately trace
pinned emulator configuration and provider-specific input mappings. H3
must verify translated rendered hints and the actual build-time capability.
No theme, emulator, startup, or control mapping has changed in H1.

## H2 shared-navigation verification

**Verified / host only.** `python3 kernel/rocknix/tests/test-stickless-navigation.py`
runs the real kit list dispatcher and renderer with no input device.
For every selected row in lists of 1, 7 and 25 original entries it
compares each of four D-pad directions to its stick equivalent, both
press and repeat. All 264 comparisons retain identical selected row,
visible page and full canvas. This proves the shared list route does
not require physical sticks; it does not prove every app-specific route.

**Needs-owner-review / proposed.** The Terminal can already toggle out
of its keyboard with Select, use D-pad arrows, then toggle the keyboard
back; L2/R2 already scroll by a page. No new shortcut is needed for
those actions. The fixed Menu chord namespace is occupied by other
actions, brightness and pan, so no spare zoom chord is established.
Browser pointer, SunVox pointer, remote mouse/racing and DS stylus need
a reachability decision that preserves their existing commands. A
different mapping must not be silently applied on dual-stick hardware.

**Build fact needed.** The H700 driver intentionally exposes four
analog axes even when the device lacks physical sticks
(`tools/system/h700-gamepad.c:setup_sticks`); axis capability and
virtual D-pad-as-stick are not evidence of physical sticks. The
driver's sysfs sticks flag is useful for the current per-game behavior
but is not a build-time constant. The current main generated device
contract does not have an explicit physical stick count. The current
port contract also has no such independent field. Coordinate that
fact with the port owner before enabling device-specific remappings;
do not guess from the device name or change existing button actions.

### H3 physical-layout evidence (2026-12-30)

**Source-verified, not an input test.** The manufacturer's own
[RG35XXSP manual, section 2](https://anbernic.cn/static/upload/file/support/manuals/rg35xxsp-manual-zh.pdf)
diagrams the complete front and rear controls: D-pad, four game
buttons, Menu/Select/Start and shoulder controls, with no analog stick.
The [RG34XXSP manual](https://anbernic.cn/support/resource/34) explicitly
labels a left and right stick. The [RG CubeXX manual](https://anbernic.cn/static/upload/file/support/manuals/rg-cubexx-manual-zh.pdf)
also shows both sticks. These establish nominal physical stick counts
for these three documented models (0, 2, 2), but do not establish
stick-click wiring, alternate board revisions, driver event values or
external-controller capability.

The port head `201363135f5c3b61d99ad53264c19f029687a786` has an RG35XXSP
device override listing model, compatible, panel and framebuffer
width/stride/bytes, not a physical-controls field. That is why the
physical-control fact must be separate from the virtual input device
bitmap. **Needs owner review:** agree the generated compile-time
contract for the built-in stick count and independently available
clicks. Existing event mappings, user choices and theme code remain
unchanged. No unit or input device was accessed.
