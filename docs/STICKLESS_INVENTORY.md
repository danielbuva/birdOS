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
