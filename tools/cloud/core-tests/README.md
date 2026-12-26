# Original new-system diagnostic programs

**Experimental host tests; not a game or an installed birdOS component.** These are independent, authored diagnostics for the ten systems on board #5. No imported ROM, firmware, game, artwork or music files. Images are simple generated patterns; audio is a diagnostic tone, not a soundtrack. Core-internal existing BIOS implementations (if available) remain the core's responsibility. Run in a fresh disposable directory with an empty `SYS` for firmware-free trials; never copy personal firmware or saves into Git. No handheld results.

## Generate and try

```
python3 tools/cloud/core-tests/generate.py /tmp/bird-tests-new
# omit Java / ONS targets if host Java compiler or Python fontTools unavailable:
python3 tools/cloud/core-tests/generate.py --without-managed /tmp/bird-tests-other
```

Managed targets need Java 8 class-file generation (javac or an explicitly provided `--ecj` JAR), and fontTools for the original geometric ONS marker font. See each generator's document for the exact input mapping, startup requirements, source pins and known upstream limitations. Each generator also runs individually. Output directories and generated media stay out of source control. Eight native media generated twice byte-identically; J2ME and ONS generator independent output equality is recorded in their evidence.

Use existing `tools/cloud/core-try.py CORE CONTENT PICTURE.png FRAMES` for the ordinary route first. It presses A and Start together at intervals, samples a busy picture and sees only batch audio. The companion is intentionally narrower: same core/content, isolated data directories, log and legacy option callbacks, both sample and batch PCM, A-only vs no-press trace. Choose a settled input frame and matching settings, e.g.:

```
python3 tools/cloud/core-tests/probe.py CORE CONTENT --frames 1000 --press-frame 600 --hold-frames 12 --trace press.json --last-frame press.ppm
python3 tools/cloud/core-tests/probe.py CORE CONTENT --frames 1000 --press-frame 600 --hold-frames 12 --trace control.json --last-frame control.ppm --no-press
```

Repeat `--var KEY=VALUE` for documented core options in both runs; unmatched choices fail explicitly. Common `--start-frame` pulses, if needed, occur before the A-only phase. `--f9-frame` is a common attempted SAM config-route boot key (host KP9 held for eight frames), not the diagnostic response itself; that route is still unproven. `--frame-delay` is host pacing for threaded cores, not performance. `--report-before-unload` reports a valid pre-teardown witness when an upstream core exits its process during teardown, explicitly not a teardown pass. `--button right` is a labeled alternative only when SAM's existing libretro mapper lacks A, not a claim of A support. The mock `python3 -B tools/cloud/core-tests/test-probe.py` exercises A/control, logger, both PCM callbacks, PPM, legacy variables and pre-teardown reporting. A hash difference alone is not an input response: require a settled matching before picture and the known post-press witness; no-press must not make that transition. An audio callback is not audible physical output.

## Status and pins

| System | Program | Host evidence / limitation |
|---|---|---|
| VIC-20 | Commodore BASIC PRG | Exact pinned VICE xvic, standard core-try + paired probe, press witness and nonzero audio; no external firmware. |
| Plus/4 | Commodore BASIC PRG | Exact pinned VICE xplus4; standard load/audio, paired steady PRESS A→A RECEIVED and nonzero PCM. |
| C128 | Native-mode BASIC PRG | Native x128 picture/tone/A witness, but strict probe rejects one invalid startup stride (856×288 XRGB8888, pitch1536); partial, not pass. |
| PET | 4032 BASIC PRG | Exact pinned VICE xpet; accepted 4032 model, paired steady PRESS A→A RECEIVED and changed tone. |
| PC-88 | D88 boot sector | Exact pinned QUASI88; standard load/audio, 900-frame paired stable four-color mosaic switches palette and silences beep on A, no external BIOS. |
| Sharp X1 | D88 IPL header + sector | Exact pinned xmil build; standard load/audio, paired 900-frame stable picture changes from four to eight colors on A, tone changes near 488→325 Hz, no external IPL. |
| PC-98 | D88 boot sector | Stock pin links but six unresolved ymzadpcm symbols prevent loading. Supplemental host source list links existing code; then 780-frame paired picture/A response and nonzero audio, 25 held/release differences, exact pre/post, no external BIOS. |
| SAM Coupé | MGT original CODE entry | Bounded host attempts did not boot the diagnostic: stock load draws BIOS only; explicit config/KP9 also stayed BIOS until right entered BASIC. A not forwarded, playback sink disabled; no guest picture/input/tone pass. |
| J2ME | Original Java MIDlet JAR | Pinned nano_j2me core-try + paired host A/no-input picture and tone; no external firmware. |
| ONScripter | Original script/BMP/WAV/TTF | Pinned ONS core-try loads but unpaced loop produces no picture; paced paired host A/no-input shows picture transition and tone; teardown unverified (core exits process). |

The four Commodore targets use `libretro/vice-libretro` pin `91d0d4d884acd44b5240dfcdbd8bdc2f0f757dfd`; PC-88 `QUASI88` `f1a4c794db12206c8b399e95b3a4285ca3a05443`, Sharp X1 `xmil` `b04001664e6f2620e04bc5408b3decda4a185f54`; Java `lucinhu/nano_j2me` `da36de8175b6d7fad464f6e8c7b29f2d1fd728dd`; ONS `iyzsong/onscripter-libretro` `ec4ff1842d498faaa844d570becf561d088deea0`. The system-specific docs name exact upstream source/boot facts. The new cores absent from the product lock at the time of investigation are test pins only, not release choices.
