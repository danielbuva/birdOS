# Theme overlap review: batch 4

**Verified — host only.** Frozen main `f3e967b592babb2b037d604628a769055386aff6` (tree `914abed1beaabd3f9847816bcd51115522332c9c`). Default colors, hosted 720 x 480 film, ten language packs. Scratch adapter from the existing text review, SHA256 `51b42a9ece2b365bd9ea277225c12027be9118d0644ba1abccd3b0353dd81e9b`, Clang 19.1.7. No product change, device or performance measurement.

All 860/860 actual captures verified: 17 states per locale for five looks, plus one Kids favorite state per locale. All sixty locale/mode rows visually reviewed in grouped contact sheets, with original pixel masks below. These are selected routes, not every reachable choice or animation frame; the detector is not an exhaustive renderer oracle. Routes: home, home-long, play, systems, long-game, long-folder, long-media, manage, settings-20, settings-21, settings-22, settings-23, settings-24, settings-27, settings-37, settings-48, settings-76, plus kids-favorite for Duckling Kids.

| Look/mode | en | es | pt | fr | de | it | ru | zh | ja | ko | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Courser | 0 | 0 | 0 | 0 | 0 | 0 | 151 | 146 | 145 | 149 | 591 |
| Crossbill | 0 | 0 | 0 | 0 | 0 | 0 | 236 | 322 | 391 | 349 | 1298 |
| Dipper | 0 | 9 | 9 | 9 | 8 | 9 | 12 | 4 | 4 | 4 | 68 |
| Duckling | 8 | 4 | 5 | 6 | 5 | 6 | 4 | 20 | 22 | 21 | 101 |
| Dunnock | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Duckling Kids | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

Cells count detector candidate records (not distinct overlap frames). Total 2,058 candidates of which 1,943 geometry overlap flags; none are explicit full-frame bounds-only flags. Crossbill crossword cells intentionally share grid borders; Dipper tile label truncation and Dunnock outer off-screen neighbor cards are separate from overlap. No additional actual overlap observed in these three looks.

## Pixel-confirmed Courser note line overlaps

The actual right-panel note draws using a 20-pixel line step. The coded glyph rendering can occupy 22 distinct vertical pixels. To isolate the ink in a detached scratch checkout, modified only the call in cr_wrapped to retain note line 0 or 1 when the font is cr_small and gap is 20. Each variant verified all 68 actual route states in ru/zh/ja/ko, identical source/fixture otherwise; no changes to the production checkout. Variant launcher diff SHA256: `edee1783a60f7ca2820c7f199c5b1d171354d82514d11db78200eaae9d5cffb0`, `4333ffc1c6798b3483dea77d18dcde3a8673fb072737f28bdd203aeca43c8ed1`. The third-line isolate was interrupted in transport, but for every one of the 19 pairs with both masks nonempty their union exactly equals the actual unmodified solid note mask (zero lost/extra pixels within x436:704, y275:380, RGB91,96,107). Thirteen pairs have zero intersection; six with overlapping ink at y300:301 are below. Forty-nine routes do not have two nonempty note masks.

| Locale | Route | Selected note setting | Intersecting solid ink pixels | Original PNG SHA256 |
|---|---|---|---:|---|
| ja | settings-20 | pip | 20 | `e2fdb022164c6b71ca34c9ec98265cb519a438d65a13ad51481955bf365cb9c9` |
| ko | settings-20 | pip | 40 | `ee0c4080f0338e8b4c48336ec6f98f0c0babf664a41ab7e1d3737766766db1cc` |
| ko | settings-23 | resume-game | 44 | `8c86b2ed5c83dcd00b7e90547b1ac2f757072132499aa83119817558831fe0a3` |
| ko | settings-24 | game-language | 20 | `3ac0ad4b0c9d792ace8da2d716f31c485ca24c438dffc67f47194335ecbb03bd` |
| ko | settings-37 | brightness-step | 12 | `03ff6d9d70456506a71b9d7e59cb4f1405431c778ca8556f11687ca497d06e04` |
| ko | settings-48 | bar-bluetooth | 36 | `c974142c23acabdcbff9ab67ab6d1bc23c42ac33875788a81759d16f5d183cb1` |

Hold the spacing/layout policy decision; do not shorten translations.

## Duckling Kids: foreground art obscures name

All ten locale copies of the original long favorite title show foreground art over the first characters, including the duckling drawn after the text at y398. The source explicitly draws the mascot at (14,366) size104 after duck_text. This is an observed art/text occlusion, separate from the six text-text line overlaps; whether the mascot should move or the title should have a protected band is a design decision. The full title-band RGB crop x0:720, y390:436 is identical across all ten screenshots, SHA256 `e75125bfc27e905524926d929c2aa935a63240ff005c907afd64cf7115142e1a`. Original en PNG SHA256 `acc7f448219d07c99afbbee2650e52b794e779bd1fac550afb4c6731aa4c2bfd`. No layout change.

## Duckling unlocked fallback: separate stale-pixel control

The sequential explicit-route harness can leave large stale note layers in the ordinary fallback view, including Latin and wide locales. Do not attribute the full sequential artifact to normal navigation: separate fresh Controls (settings-22) runs and actual Down, then Up, returned to the exact same selected row and choice. Controls en/zh/ja selected Style; ko selected Type. All four fresh/returned route guards passed. The unchanged English framebuffer is a negative control. Three wide settings states leave only the following bottom glyph fragments under actual buttons, not the larger sequential ghost.

| Locale | Sequential versus fresh changed pixels | Returned versus fresh changed pixels | Returned changed y range |
|---|---:|---:|---|
| en | 2872 | 0 | none |
| zh | 2188 | 73 | 475 |
| ja | 3086 | 58 | 475 |
| ko | 2927 | 108 | 448–449 |

Original ko fresh and returned PNG SHA256 `b02426d5b278260ae6101df7dca75f956fd0f2b9de1d0181fcad2e96bb15d37f`, `a9b426489db0a50719d17c8c526ec22a202153c01e079f47cbfd7d7e94ed52b2`. These are stale-pixel witnesses, not claimed text-text collisions. Shared fallback renderer remains owner review.

Representative private montage SHA256 `a545fb0bd4c7de4685d1cf52a8d4a79a2e0ba379db62c295b4a85db0d3e01707`; binaries are not committed.

## Four-batch disposition: stop at 20 looks

| Batch | Looks | Verified baseline states | Confirmed text/opaque-art occlusion states | Other findings |
|---|---:|---:|---:|---|
| 1 | 5 | 850 | 9 | three Artbook fallback stale-pixel controls |
| 2 | 5 | 850 | 12 | one extra 170-state Bladebird default color recheck, not counted as baseline |
| 3 | 5 | 850 | 4 | 39 Cormorant clip-boundary states including 36 rule crossings; one Cockatoo border contact |
| 4 | 5 | 860 | 16 | six Courser text-text and ten Duckling Kids art-text; three unlocked fallback stale-pixel controls |
| Total | 20 | 3410 | 41 | categories remain separate |

Counts are route states, not independent root causes or all choices. The 41 occlusion states comprise six layout families (Amber, Birdcube, Bunting, Condor, Courser, Duckling Kids), plus separate boundary/contact/fallback issues. Preserve exact existing wording and look behavior until owners decide the relevant layout or shared clip/clearing contracts. No further look audit without new owner direction.
