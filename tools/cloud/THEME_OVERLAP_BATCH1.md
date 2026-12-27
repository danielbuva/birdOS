# Theme text overlap review, batch 1

**Host / analysis, December 27, 2026.** No product change. Tested main `31cde8e1b8ec97d06dd1632ace98e68e1f6fa2ef` (tree `234e613f6249d0a3a54020f1894b82e2fc731b29`). Main `8cd1687198aee3f470030295bc8ad95d34422659` subsequently changed unrelated early startup, design notes, GPU model and Treecreeper paths; none of these five look directories, common launcher, language generator or hosted film paths changed. Do not call the host fixture a handheld test.

Five alphabetical looks, ten released languages, seventeen selected states each: 50/50 verified look/language rows and 850/850 verified checkpoint states, including actual current language index and exact language label. The external Art Book Next art pack was not present: all 170 Artbook checkpoints are the plain fallback only, not evidence for the actual theme. All fifty contact sheets at half resolution were reviewed visually; relevant crop and full-size PNGs were inspected. This is finite visual review, not a proof that every possible string or native renderer is collision-free.

The existing `theme-text-review.py` hosted route adapter is used, with scratch-only corrections to derive the English Settings label from the current generator, provide the existing DraStic fixture path, and broaden conservative fixed-cell geometry candidates to each same destination buffer (including wide glyph height). No production source or test is changed. The normal/clipping/offscreen/overlap detector positive controls passed. Guest dispatch counts, hardware timing, and actual art-pack rendering were not measured by this audit. Native custom glyph routines are not exhaustively instrumented; geometry can reflect animation redraw or intended decorations, and misses opaque overlays.

Routes (720 × 480): Home, longest Home row, Play, Systems, longest game, longest folder, longest media, Settings, and the longest selected row or note on actual settings pages 20, 21, 22, 23, 24, 27, 37, 48 and 76. These are explicit real launcher states, not ordinary button navigation. An additional ordinary-button control is below. All 850 checkpoint raw framebuffer hashes and actual route state evidence are retained in the working record.

## Per look and language

Geometry records count conservative overlapping text boxes; all candidates also include clipping/offscreen witnesses. Confirmed overlap means visible text actually obscured by another text-bearing element in a captured state. A zero is no visible collision found in the captured route set, not a conformance claim.

| Look | Language | Verified routes | Geometry overlaps | All candidate records | Visible overlap states |
| --- | --- | ---: | ---: | ---: | ---: |
| albatross | en | 17/17 | 0 | 0 | 0 |
| albatross | es | 17/17 | 0 | 0 | 0 |
| albatross | pt | 17/17 | 0 | 0 | 0 |
| albatross | fr | 17/17 | 0 | 0 | 0 |
| albatross | de | 17/17 | 0 | 0 | 0 |
| albatross | it | 17/17 | 0 | 0 | 0 |
| albatross | ru | 17/17 | 0 | 0 | 0 |
| albatross | zh | 17/17 | 0 | 0 | 0 |
| albatross | ja | 17/17 | 0 | 0 | 0 |
| albatross | ko | 17/17 | 0 | 0 | 0 |
| amber | en | 17/17 | 0 | 0 | 1 |
| amber | es | 17/17 | 0 | 0 | 1 |
| amber | pt | 17/17 | 0 | 0 | 1 |
| amber | fr | 17/17 | 0 | 0 | 1 |
| amber | de | 17/17 | 0 | 0 | 1 |
| amber | it | 17/17 | 0 | 0 | 1 |
| amber | ru | 17/17 | 1 | 1 | 1 |
| amber | zh | 17/17 | 0 | 0 | 0 |
| amber | ja | 17/17 | 1 | 1 | 1 |
| amber | ko | 17/17 | 1 | 1 | 1 |
| artbook (fallback) | en | 17/17 | 0 | 8 | 0 |
| artbook (fallback) | es | 17/17 | 0 | 4 | 0 |
| artbook (fallback) | pt | 17/17 | 0 | 5 | 0 |
| artbook (fallback) | fr | 17/17 | 0 | 6 | 0 |
| artbook (fallback) | de | 17/17 | 0 | 5 | 0 |
| artbook (fallback) | it | 17/17 | 0 | 6 | 0 |
| artbook (fallback) | ru | 17/17 | 0 | 4 | 0 |
| artbook (fallback) | zh | 17/17 | 18 | 20 | 0 |
| artbook (fallback) | ja | 17/17 | 19 | 22 | 0 |
| artbook (fallback) | ko | 17/17 | 18 | 21 | 0 |
| avocet | en | 17/17 | 0 | 0 | 0 |
| avocet | es | 17/17 | 0 | 0 | 0 |
| avocet | pt | 17/17 | 0 | 0 | 0 |
| avocet | fr | 17/17 | 0 | 0 | 0 |
| avocet | de | 17/17 | 0 | 0 | 0 |
| avocet | it | 17/17 | 0 | 0 | 0 |
| avocet | ru | 17/17 | 131 | 131 | 0 |
| avocet | zh | 17/17 | 129 | 129 | 0 |
| avocet | ja | 17/17 | 130 | 130 | 0 |
| avocet | ko | 17/17 | 128 | 128 | 0 |
| bellbird | en | 17/17 | 0 | 0 | 0 |
| bellbird | es | 17/17 | 0 | 0 | 0 |
| bellbird | pt | 17/17 | 0 | 0 | 0 |
| bellbird | fr | 17/17 | 0 | 0 | 0 |
| bellbird | de | 17/17 | 0 | 0 | 0 |
| bellbird | it | 17/17 | 0 | 0 | 0 |
| bellbird | ru | 17/17 | 0 | 2 | 0 |
| bellbird | zh | 17/17 | 0 | 1 | 0 |
| bellbird | ja | 17/17 | 0 | 1 | 0 |
| bellbird | ko | 17/17 | 0 | 1 | 0 |

Totals: 576 geometry records out of 627 all candidates. Nine confirmed visible text occlusion states, one family (Amber). A further three localized shared fallback stale-pixel witnesses, below, are not counted as text collision states. Avocet grid lines are decorative; the high repeated same-buffer geometry counts were not treated as actual text overlap.

## Amber: note pill obscures the last row

**Verified host; needs-owner-review.** On page 20 (Screen & Sound), the selected Video Window or Lid Audio note pill is over the unselected Dim the Menu row at y≈410. In nine languages it obscures part of that row label. Chinese has a shorter label and a narrower pill; its row band intersects but text remains visible. The direct geometry primitive missed six of the nine opaque-pill occlusions. The fix would reserve a list row or relocate the footer with a changed list/scroll policy. Do not change geometry or wording without a layout decision.

| Language | Selected note key (on) | Obscured label key | Raw frame SHA-256 | PNG SHA-256 |
| --- | --- | --- | --- | --- |
| en | pip | manage.screen.dimming | `c3994702016d6f8b1ead569081e39ec6e8e71e1191bf074d5851798a4a2cb08e` | `87a37c1fd4c2e170ab4a7a7032ced0e94e6ec7c03af24d7272e03c0dfc34ebc0` |
| es | pip | manage.screen.dimming | `f4f98615f4427c264c21204e0c44942e32356fa3a4c65efe78ff9018809a0c82` | `fa06063ee845f968810683ab636ddcd998cbe021f4038d64f46aada787cfd19f` |
| pt | lid-sound | manage.screen.dimming | `e54517da42addeae786bf0b2f7ff1d5485127826430e7dd929d3779ea05fa11f` | `7e6278f13a29b72208efebed8c50c8639f8443fd8376e2783c9c8f68819b0666` |
| fr | lid-sound | manage.screen.dimming | `6eb8794b26e280725ace60a07e70f8b5c0c4c4a0de46f13c71f58baf7b51d91f` | `2c6a8a042b2da81e2f6edae8d4c7f04b6881af3d2f456115edfc823c564f907e` |
| de | lid-sound | manage.screen.dimming | `331f1dcb089e036054e42b9a313901fa2d6f100c8c3d1b079896bf31698c8c81` | `014dd7c93b5ab366bbb90ae14d00a340368525b9aef60c60c1ab98ebe734e8a2` |
| it | lid-sound | manage.screen.dimming | `b2b2a730294192b8226cebb8806c890a55d3d2df1dd7fd81b898b9a274afad83` | `4cc8be1fa4587fda8b052baf3db2ac0b0a77765329116d0aa14ad5d87e388f55` |
| ru | pip | manage.screen.dimming | `21ec75ec71cd9525425df86a1cf96c3126e7744d2b3c4617e67415b2d8cfee0e` | `ea577a70bdcf5bbb7f2b3f7f76dbc7866ea45b6ddbc0877ef2d79c3970a8aefc` |
| ja | pip | manage.screen.dimming | `c90c4d9a905af92e0a1d8ef66e689115f863bcbcd076381d4ba4ade81f452c2d` | `210c0784f225c048be6fb1c0dbba51a813a50ecb2e60f8436d912abb80683899` |
| ko | pip | manage.screen.dimming | `760e690ba1e0a3c9ad60f2dacd248dac81f8546570adde612d2f5a07ecd3011d` | `0228ed38a99d09183bcdf660769b4f70227cfe0011d3bddf73014dd0ab702b8c` |

Pictures: exact-size cropped contact sheet of only the nine confirmed cases, SHA-256 `6c5fcd5933581573c52439f33eafeb8e11a8ac336ff5690333ce9e55dbecef7b`; original PNG hashes above. No picture binaries added to the repository.

## Artbook without art: shared fallback footer residue

**Host, separate shared-renderer issue, not Art Book Next art.** The sequential explicit-state gallery shows old note ink over new notes in all ten languages; this route adapter can bypass ordinary redraw transitions. Do not count those artifacts as product overlap. Rechecked every locale with fresh Appearance capture, plus a real Screen & Sound selection followed by ordinary Up, Down, Back, Down, A through to Appearance (60 ordinary checkpoints). The actual states verified page 20 → same selected row after Up/Down → Settings page 8 → Appearance page 21. Latin/Russian first and same-selection-return frames are byte-identical (7/7). Chinese, Japanese and Korean show stale bottom-edge glyph pixels, even after actual Up/Down, and differ from their own first capture exclusively in rows 448–449. This is a real shared plain-fallback footer invalidation issue, but not an established text-on-text collision of the art look. Hold for the shared owner; no local artbook edit.

| Language | Differing pixels on same-selection return | Bounding box (exclusive right/bottom) | First / return raw SHA-256 |
| --- | ---: | --- | --- |
| zh | 60 | 180,448,338,450 | `deb5f821ed5fe162622397229c56362b3d2b348632e6f3d1b5244198ad4dc986` / `96873aab3b1e811e9cb2df48f2ac60b7f18551f96589323fcde696bc6355cd20` |
| ja | 120 | 282,448,454,450 | `35321303e9d86833cac800504239e3b7781d86a2d06cc311aa85956db1fe62e1` / `f319577a6b904525a0132ef18468d3c2e265deae5b11904f1653ce5e7ebba334` |
| ko | 156 | 182,448,450,450 | `af85693c12c4499e7a3a7507750883dbceebd854ab3035b6867af289b2fc6165` / `2973d1915c1025da986b72550e681a0250b3dca55c0afe9dfe0998bf743c77de` |

Picture: same-selection footer crops before and after the actual Up/Down, SHA-256 `4ddffb548c81c9a98909bc2d6fcf878be253caf13fe411303372d103607ed750`. No binary committed.

## Disposition

No product change in this batch: Amber needs a layout choice, Artbook fallback needs shared-owner review. Albatross, Avocet, Bellbird had no confirmed collision on the captured states. Continue the next five alphabetical looks only after this table is recorded. Current Lifelist Korean last-row note was separately rechecked: 300/300 exact actual selected notes across ten released languages, 600 nonempty and stable paired note masks, zero row/hint overlaps; the previous witness no longer reproduces. No duplicate fix.
