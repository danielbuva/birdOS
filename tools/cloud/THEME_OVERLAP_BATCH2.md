# Theme text overlap review, batch 2

**Host / analysis, December 27, 2026.** No product change. Frozen measured main `35ef85da392cbe5b06004e1bd0e23e97691dbbfa` (tree `1be4d3a3abfd8c5b885ce360e85d6481ee750c98`). The first pass at `8218b4a` completed the fixture and visual review of the first three looks, but the VM recycled before durable results were saved. After one recovery, the full matrix was repeated with the exact scratch adapter and signed Clang 19.1.7. The only intervening source changes were Tern and Xmbird, outside this batch. The first three original contact-sheet visual assessments were retained, and confirmed hits and close cases were rechecked at full size on the recovered run; the remaining two contact-sheet sets were reviewed in the recovered run.

Five alphabetical looks, ten released languages, seventeen selected states each: 50/50 verified look/language rows, 850/850 verified checkpoint states. Same 720 × 480 hosted explicit-state route set and positive controls as batch 1. The scratch adapter SHA-256 was `51b42a9ece2b365bd9ea277225c12027be9118d0644ba1abccd3b0353dd81e9b`. Production sources were unmodified. Geometry candidates are conservative, including repeated animation and same-buffer draw boxes; actual visible occlusion is separate. Finite visual review does not prove all strings, font paths, alternate colors or future layouts are collision-free.

## Per look and language

| Look | Language | Verified routes | Geometry overlaps | All candidate records | Confirmed overlap states |
| --- | --- | ---: | ---: | ---: | ---: |
| birdcube | en | 17/17 | 0 | 0 | 0 |
| birdcube | es | 17/17 | 8 | 10 | 0 |
| birdcube | pt | 17/17 | 8 | 10 | 0 |
| birdcube | fr | 17/17 | 8 | 11 | 0 |
| birdcube | de | 17/17 | 8 | 10 | 1 |
| birdcube | it | 17/17 | 8 | 11 | 1 |
| birdcube | ru | 17/17 | 8 | 9 | 0 |
| birdcube | zh | 17/17 | 4 | 4 | 0 |
| birdcube | ja | 17/17 | 4 | 5 | 0 |
| birdcube | ko | 17/17 | 4 | 4 | 0 |
| birdtext | en | 17/17 | 0 | 0 | 0 |
| birdtext | es | 17/17 | 0 | 0 | 0 |
| birdtext | pt | 17/17 | 0 | 0 | 0 |
| birdtext | fr | 17/17 | 0 | 0 | 0 |
| birdtext | de | 17/17 | 0 | 0 | 0 |
| birdtext | it | 17/17 | 0 | 0 | 0 |
| birdtext | ru | 17/17 | 0 | 0 | 0 |
| birdtext | zh | 17/17 | 0 | 0 | 0 |
| birdtext | ja | 17/17 | 0 | 0 | 0 |
| birdtext | ko | 17/17 | 0 | 0 | 0 |
| bladebird | en | 17/17 | 0 | 0 | 0 |
| bladebird | es | 17/17 | 0 | 0 | 0 |
| bladebird | pt | 17/17 | 0 | 0 | 0 |
| bladebird | fr | 17/17 | 0 | 0 | 0 |
| bladebird | de | 17/17 | 0 | 0 | 0 |
| bladebird | it | 17/17 | 0 | 0 | 0 |
| bladebird | ru | 17/17 | 0 | 0 | 0 |
| bladebird | zh | 17/17 | 14 | 14 | 0 |
| bladebird | ja | 17/17 | 14 | 14 | 0 |
| bladebird | ko | 17/17 | 15 | 15 | 0 |
| bowerbird | en | 17/17 | 0 | 0 | 0 |
| bowerbird | es | 17/17 | 0 | 0 | 0 |
| bowerbird | pt | 17/17 | 0 | 0 | 0 |
| bowerbird | fr | 17/17 | 0 | 0 | 0 |
| bowerbird | de | 17/17 | 0 | 0 | 0 |
| bowerbird | it | 17/17 | 0 | 0 | 0 |
| bowerbird | ru | 17/17 | 0 | 0 | 0 |
| bowerbird | zh | 17/17 | 0 | 0 | 0 |
| bowerbird | ja | 17/17 | 0 | 0 | 0 |
| bowerbird | ko | 17/17 | 0 | 0 | 0 |
| bunting | en | 17/17 | 0 | 0 | 1 |
| bunting | es | 17/17 | 0 | 0 | 1 |
| bunting | pt | 17/17 | 0 | 0 | 1 |
| bunting | fr | 17/17 | 0 | 0 | 1 |
| bunting | de | 17/17 | 0 | 0 | 1 |
| bunting | it | 17/17 | 0 | 0 | 1 |
| bunting | ru | 17/17 | 125 | 125 | 1 |
| bunting | zh | 17/17 | 125 | 125 | 1 |
| bunting | ja | 17/17 | 124 | 124 | 1 |
| bunting | ko | 17/17 | 124 | 124 | 1 |

Totals: 601 geometry records of 615 total candidates; **12 confirmed visible occlusion states, two families**. Large geometry record counts are not defect counts. Birdtext, Bladebird and Bowerbird had no confirmed collision on the sampled states.

## Birdcube: front label overlaps side labels

**Verified host; needs-owner-review.** Home-long selected the Settings cube (actual root 8) in German and Italian. The central green label (Settings, row `manage`) overlaps its vertically drawn lateral neighbor labels (Recent and Watch). The cube text shares one small projected texture, not a flat settings-list row; truncating or reducing the center/side labels requires a design choice, so no theme modification. Italian footer hints also extend to the edge on some routes; clipping is not counted as overlap.

| Locale | Confirmed labels | Raw frame SHA-256 | PNG SHA-256 |
| --- | --- | --- | --- |
| de | EINSTELLUNGEN / ZULETZT / SEHEN | `5fc74df054857f331e6da0e62e32674e2899ece42e817c1f088e7726bcea87d2` | `4f7cc239438f7936425cb0e2a7d0f83995aae6c459f0c142fe406c037c0e779f` |
| it | IMPOSTAZIONI / RECENTI / GUARDA | `6f853749a6f808dd65f10aa6acd14d57f7d49458b167d2bad560feda4e656faf` | `061c3a8f73cb5db1afd2437b8305c64d16fb7663890fee01b7a17aabd471ecc6` |

Picture: only the two confirmed full-size screenshots combined, SHA-256 `96f65f3020bd4de46944eb6d8e4f8fe1e2d5bdb0b4c1af1757cf28c619bd638a`. No image binary committed.

## Bunting: list toggle overlays last game title

**Verified host; needs-owner-review.** In the 9-game GBA fixture (long-game), the lower-left `SELECT LIST` pill overlays the text of the last card (The Legend of Zelda, an existing demo fixture name). This is the same geometry in every language, not ten distinct underlying bugs. All ten 180 × 160 RGB crops (x=0–179, y=280–439) are byte-identical, SHA-256 `038f1fec430118148c1c03aebf7f5548a88e4145f0a5111ec8011bd0719a5df7`. The pill is also over the lower portion of an icon on the Systems grid, but that is not text overlap. A fixed vertical space or alternate pill placement changes card layout; hold for the owner rather than removing the control.

| Locale | Raw frame SHA-256 | PNG SHA-256 |
| --- | --- | --- |
| en | `91ed61f47b8cd1bb676ee6373b62ac8a225abfc2644c5a724456bcb8a5283e32` | `ff369ec7b67ba96a46bd4d002e2d44854115e2f96a09a83f3361b6b924c01993` |
| es | `753584f4925fbc8708bfb0da798f779f3bbbccc6c2cfb5a8855b0128e478221d` | `2e0aea2f56aba792d9427935a511da5e8e408b5882605766028c2f86d0d7bfe5` |
| pt | `3491887e6491d6db65b86c4946227dd3871f0415c0e356f4d52b5b34e26dc00c` | `433d7c1440810472ebd29d2077ec2779b6e9bb094871bd36d549e806743ca343` |
| fr | `c567589372b6d0cd7443ebffe9b382cb22eb7055d356c7189b64863a8a02e6b6` | `23b18167a916ca26ed190cdd1334e15b666a48517f4452acef932453ed3705dc` |
| de | `b1e701ca9cfc43f7e1bb8c6c96019415e70dab05d7a5ce7725bd662e8f3a0b5a` | `deac7aa9bcd30782c12bbc08428657b5edc201d12c260c8f01b1ca95040a8c99` |
| it | `c593b4e364d55b151cc576f76f2f73ff8cbd9fa7c432a19d53de6d999f4995bb` | `04d0cd36efdedce893b50cd980e381f0f7cd8187c48ccc29548c0c4b79cfe1ff` |
| ru | `4e0bea854560ee596becedb212e83f627cd87c8182f1fa82ccfa020e18684ca8` | `0fbe04b53253a097e511a28aa8ba47121d0859f1825a7548b9ceae77075ae2bf` |
| zh | `a17b6b46c899c5b1174923baff53c3cc5d4eb8467280e1b303d0cfd05f2ef3ba` | `f5813a1e45f0be344d90e2690c5b1fe1f69b43c340b9c31ffb558160a90ff237` |
| ja | `4869ef3ccc46670b182e632eaded064f0affa44a70e60ec78ec3580a16667f23` | `49526b28cac5e48cc3dd1edd8ffc8f1ccf4f1fae35d553b0ca9d198f02e20a18` |
| ko | `22fdda868d12865557d0ad6813ad5b93c01f7df7f26f4a816995f4148f528fe5` | `bcbc5db01878ada507d414e98bd2def0b9b109189ca07ed456fe1b03a919f000` |

Picture: English full-size screenshot, PNG SHA above; the collision crop is byte-identical in every locale. No image binary committed.

## Bladebird: close CJK note and title, actual mask control

The earlier change `733fcaa` uses the actual small one-scale coded note below the title. At the frozen source, the conservative detector still raises 43 geometry candidates across zh/ja/ko. A scratch-only mask around the selected row title and note recorded the changed pixels from the real draw calls. All 51 repeated full frames (17 states × three CJK languages) match the original captures byte for byte. Ten populated title/note masks per language (Systems + nine settings pages), all 30 nonempty pairs: **zero actual title/note ink intersections**. The remaining 21 states have no selected title/note mask. No owner fix duplicated.

While this batch ran, main advanced to `f3e967b592babb2b037d604628a769055386aff6` (tree `914abed1beaabd3f9847816bcd51115522332c9c`), adding three color choices to Bladebird and Kingfisher. Bounded latest default Silver Bladebird recheck: 170/170 actual states, 160/170 exact frame hashes, ten changed Appearance captures because the new Theme row is present. All ten changed captures separately reviewed; no visible collision. The selected row drawing position and small coded note path were unchanged in the source diff. No claim about alternate Graphite/Steel colors or Kingfisher in this batch.

## Disposition

No product or shared change; Birdcube and Bunting need layout decisions. No clips or intentional art/background intersections counted as text collisions. Keep future batch coverage separate from these frozen results.
