# Theme overlap review: batch 3

**Verified — host only.** Frozen main `f3e967b592babb2b037d604628a769055386aff6` (tree `914abed1beaabd3f9847816bcd51115522332c9c`). Default colors, hosted 720 x 480 film, ten language packs. Scratch adaptation of the existing text review as documented in batches 1 and 2, SHA256 `51b42a9ece2b365bd9ea277225c12027be9118d0644ba1abccd3b0353dd81e9b`; Clang 19.1.7. No product change, device or performance inference.

All 850/850 requested actual route captures verified selection, view and page. All fifty locale/look contact sheets reviewed in compact grouped sheets, with targeted original pixel checks below. Not every reachable screen/choice or animation phase; a geometry flag is not a pixel-proven collision. The scratch detector does not cover every custom renderer. Routes: home, home-long, play, systems, long-game, long-folder, long-media, manage, settings-20, settings-21, settings-22, settings-23, settings-24, settings-27, settings-37, settings-48, settings-76.

| Look | en | es | pt | fr | de | it | ru | zh | ja | ko | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Cardinal | 0 | 0 | 0 | 0 | 0 | 0 | 155 | 147 | 140 | 147 | 589 |
| Chorus | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 7 | 12 | 7 | 26 |
| Cockatoo | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Condor | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Cormorant | 0 | 0 | 0 | 0 | 0 | 0 | 130 | 126 | 126 | 124 | 506 |

Each cell counts geometry candidate records, including repeated draw calls, not distinct affected frames. All 1,121 records were overlap flags (none additional bounds-only); 170 verified states per look. Cardinal deck intentionally hides rear card bodies; colored ribbons run behind legible preview text. Chorus wide rows and headings can be close; the inspected candidate boundaries do not establish a text-text overlap. No additional actual text-text collision observed in Cardinal or Chorus.

## Confirmed findings and holds

**Condor — 4 actual neighboring-value occlusions, detector-negative.** Settings-24, nonselected DS 3D (`ds-3d` default choice DS size) for fr/de/ru and Mode (`power-mode`, Balanced) for pt. The preceding row value extends past the scrollbar at x702:716 and to the physical right edge. The helper caps the advance to 300 but the retained nine-byte tail plus dots can itself exceed 300. Hold for a separate owner-reviewed local width policy fix; no design or text changes in this report.

| Locale | Route | Gray pixels x716:720, y60:123 / 361:422 | Original PNG SHA256 |
|---|---|---:|---|
| pt | settings-24 | 82 | `f600c5934c246011d494385e49c1e6c26bfe367c68e95b203e8356b7a6b406aa` |
| fr | settings-24 | 93 | `bca9b467eab08ad2ce3c9d2a10ddb26d4c6acf1f0c21769c4b62126485712fb1` |
| de | settings-24 | 94 | `98836a0c2a7569d0930c117ff35c5c8f43229550979d7bd6167ab5100088cdc0` |
| ru | settings-24 | 121 | `bcec6fe2355e88f6f62c86c70b49421c43eb2b178c9ca95d38b6f304006f88d4` |

**Cockatoo — 1 actual panel-border/label contact, not missing text.** Russian long-media: the centered title panel starts at x194, directly adjacent to the last Back glyph. Four solid ink pixels at x194 have new neighboring same-color border pixels at x195 (y19:43). On the matched Play route the pixels at x195 are clear. None of the original solid Back ink pixels in x90:200, y18:44 disappeared on any tested nonhome route in all ten locales; some other panel outlines overlap without confirmed glyph loss. Hold header layout choice. Original control PNG SHA256 `6ef8dfccd74068e0be25219ef0413a554e6e1063cd160ad5a7e0acfb4125e080`; target `0081d852ee7ceecf03ef2100e2678f6f6ca85778b20cb42ef10faf53a74c4859`.

**Cormorant — 39 actual clip-boundary failures, not 39 independently established text-text occlusions.** The menu loop sets ink_top=108 and ink_end=342. Exact dim-row RGB (93,113,83) nevertheless appears outside that range in four wide-language sets, including the bezel and header/footer divider rules. Six Latin language sets are negative controls, zero spill. Normal clipped partial adjacent rows within the LCD are not counted as failure. No shared renderer or scrolling policy modification: inspect the shared wide-glyph clip path with the owner before deciding a fix. Original ja/home PNG SHA256 `8de9cb9f426d2cfc9def01b6ade212ccef73ec0430d38ec70e0b57d89c0a634e`.

| Locale | Route | Ink above y108 | Ink at/below y342 | Ink over rules y102:104/345:347 | Original PNG SHA256 |
|---|---|---:|---:|---:|---|
| ru | home | 784 | 530 | 54 | `cc16a0962d46320efbecdba590697a0f21caf16be2eba4687ac62eb7752a46df` |
| ru | home-long | 664 | 486 | 58 | `bc6c76a25c4d0201d549168e04291429e7145aa005c2a58b81a68fe0debba4b1` |
| ru | play | 562 | 0 | 38 | `ec6ae8ea5070a971a89da2f7b5a978d26c90e72de1951425180a0316da8fd6b9` |
| ru | manage | 862 | 590 | 58 | `db395328493044d7fc707268b0798c2813cb01941d42a8b74417400f91bdf521` |
| ru | settings-20 | 1110 | 0 | 82 | `1fb3070009978e831595297f5838ae7f6eebc08d5da2baf83977cca05c23ebe7` |
| ru | settings-21 | 0 | 656 | 0 | `bc2f667e05a2e5aa77087d0cfc6809c006b1fcb65e452c052104435ececca22b` |
| ru | settings-23 | 706 | 1024 | 68 | `defcb9c938b1042b8abba8b9fc4a15b8a5a8c97bd1c7a2846d72c51f3fc76261` |
| ru | settings-24 | 690 | 0 | 74 | `cce6ddc813e6dd99245dcea2100718bc156af803a30ac0b286efd4af0afd591c` |
| ru | settings-27 | 0 | 552 | 0 | `7a6eefc16093fbfc92ca4ab8839851e62daf699e115cd8770ffa8461d6322080` |
| ru | settings-48 | 266 | 0 | 86 | `7d0167ad8ae32999a92f6887738b1d2c510d5800ceefb87ee78e95445522281f` |
| zh | home | 580 | 620 | 58 | `23d14b4488b5633a6fa9abc3d2d4a19e0cde748ed0bbc6d579df89535a361302` |
| zh | home-long | 580 | 620 | 58 | `23d14b4488b5633a6fa9abc3d2d4a19e0cde748ed0bbc6d579df89535a361302` |
| zh | play | 0 | 556 | 40 | `99a41fb013a69edea3f4d21e277d573c032a8524f14338c28b808f8c35292765` |
| zh | manage | 0 | 1152 | 24 | `b7fe4e965ca544a6bef262f223540d085def86ca3c27f7cf530df67465c20e16` |
| zh | settings-20 | 1188 | 324 | 96 | `6a40ea043c458a090b05c4e6c64381b30a5bd95255105d8d7c61996af4cca57c` |
| zh | settings-21 | 0 | 972 | 16 | `3ce4c2d9a05d27faa4724c880dfc9d955131bfe7b631993235da3506168d0edd` |
| zh | settings-23 | 1160 | 0 | 60 | `57221f26911c4f96da20ebd8c42e62fff52645db7d42f9044169db7af78a570b` |
| zh | settings-24 | 1020 | 0 | 48 | `eb21ad3e5b1cdba2d8856aea64608ccad2581a73772ec40c1550927267ac7d7a` |
| zh | settings-27 | 0 | 628 | 52 | `839df682ecefb9d0f8a41013aee50eca638afb002803681e237555a7a4294ca0` |
| ja | home | 548 | 552 | 88 | `8de9cb9f426d2cfc9def01b6ade212ccef73ec0430d38ec70e0b57d89c0a634e` |
| ja | home-long | 548 | 552 | 88 | `8de9cb9f426d2cfc9def01b6ade212ccef73ec0430d38ec70e0b57d89c0a634e` |
| ja | play | 756 | 0 | 48 | `3d7da12cd3422355ab40a32f56cfb61e6961fe1a5a176edd17ac3b5f8172b47c` |
| ja | manage | 980 | 576 | 50 | `5d217aa3d8e4bb89e5469cca4d2234863aa0190eb0c60fbcf33ab1f982f05021` |
| ja | settings-20 | 1020 | 0 | 80 | `0d135c78c0b2c5aa7cb993b3765d1ecc74782fdb8fa2277bb384f3218f5a56a5` |
| ja | settings-21 | 0 | 996 | 24 | `ace66031c0c0b2add8a6c98d57fb5193d7265367470ce5bb8faaca34522e4036` |
| ja | settings-23 | 1396 | 0 | 52 | `467948092aa5a802228abed7f96ff82e8e1c0287f30b224356f0ea0b6db81e56` |
| ja | settings-24 | 780 | 0 | 48 | `6f723dc1aa8c3916b9f73ad928f6d994fec342e45a22392acb77ddad4d11885f` |
| ja | settings-27 | 0 | 752 | 70 | `c25d4f24c87aac2dc59b4ed0668d6aaee0c6a25403a102bb1f013f0500437687` |
| ko | home | 408 | 360 | 40 | `ea21f6ed475c93c76ca5e3816db9265c9cd38a060896de7df16a34cb9192f6ce` |
| ko | home-long | 408 | 360 | 40 | `ea21f6ed475c93c76ca5e3816db9265c9cd38a060896de7df16a34cb9192f6ce` |
| ko | play | 128 | 140 | 44 | `239804b95fe988d0378084b9c064f86779ee2cd8616e84ddf2752fdc2b394c3e` |
| ko | manage | 0 | 908 | 28 | `84a7e778c4b3b74a250bf48d7c896646fc96178b2ddbcaf7484f320020c4a604` |
| ko | settings-20 | 936 | 0 | 56 | `42c8bdfbb2e60a9e4a2871bbc3a66205a444c7a0e8dae36340f9208db731ad03` |
| ko | settings-21 | 0 | 880 | 34 | `aef824f7b06f9e8270d2180f46075047a9256197d122f0540879acb8d336dd2f` |
| ko | settings-22 | 0 | 256 | 90 | `ca925ab64058b3e9cfdf45899bc04a5163c50fb2bbaf5fb2ef80a640941716a0` |
| ko | settings-23 | 1008 | 0 | 44 | `6b881738fa6898bbbf101c37b6f95e15692f29dadd913a36061ebf4fe7468fe4` |
| ko | settings-24 | 1016 | 0 | 56 | `84bba445ea47539e88578777472a1b885155f882161b044601cf8dca0cb05db2` |
| ko | settings-27 | 0 | 1020 | 120 | `9be579e4315ccacb52f0f0f02b8b189f09ee2975ae3cdbcec1777c2523ef6cb5` |
| ko | settings-48 | 300 | 0 | 44 | `ffc15a407c111a3c94a45ebd0b9ce97fb226e64fb9de41710088f93d1210de42` |

Of those states, 37 also overwrite rule pixels. Pixel counts are exact color matches within x54:493, not total antialias coverage. Distinguish the clip defect from text-text overlap; no blanket visual conformance claim.

Representative original evidence montage SHA256 `56eb698129b9ffcf71375dbdccde42413f8598d2012aed0bf1aecc80779ff55d`, retained privately; no binary screenshot assets in this source report.

Batch disposition: four confirmed scrollbar/text occlusions, one border/label contact, 39 clip failures separately; no product changes. Continue the next five looks after this table is reviewed and synced.
