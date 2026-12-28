# Menu backgrounds with the quails

Pictures for behind our own menu, 720x480 plain RGB. The new ones are whole scenes, 360x240 pixels drawn 2x2, that run
on under the menu. The build's picture is `firmware/assets/bird-launcher-backdrop.png` ([themes](../../themes/README.md)).

- **[the-huddle.png](the-huddle.png), the default** (the owner's choice, 2026-12-27): nine quails, nine of the ten color
  sets, shoulder to shoulder on a fallen trunk in an autumn wood, all looking straight at you. Leaves fall from the trees
  behind them. The build's picture is a copy of this file. Not yet seen on a handheld.
- **[tangi-stares.png](tangi-stares.png), the second choice, in no build:** a rainy street at night with a lit train and a
  noodle cart. Tangi looks straight at you from under an umbrella. The marks on the signs are made up.
- **[quail-night.png](quail-night.png), the default before the huddle, in no build:** Tangi and two sleeping chicks under
  a crescent moon ([brand set](../brand_set.py), `svg/start-picture.svg`). SHA-256
  `44917093129322a1e286ab824947cd336bccaddf7e38afbc93788275dd856d4a`, static base
  `20ab4aa8a93f8e22862d264129ae37599e69c9f355ead33c4834d915ff39af5a`.

## Drawing them

```sh
python3 draw.py          # writes both PNGs (needs numpy, Pillow and CairoSVG)
python3 draw.py --check  # draws them and compares every pixel with the files
```

About five seconds. The birds are the brand's own ([quail.py](../quail.py)), turned into pixels by [birds.py](birds.py);
only the staring face is set by hand, so that it stays level when small. [pixels.py](pixels.py) has the noise, the color
ramps and the view over a height map. Everything is drawn here and nothing comes from another picture. The pixels were the
same as the files with numpy 2.5.3, Pillow 13.0 and CairoSVG 2.9.1 (cairo 1.18.0). Another cairo can move an edge, and
another Pillow or zlib can pack the same pixels into other bytes, which changes the first checksum below and no other.

## For a build

What [generate-launcher-bootlogo.py](../../firmware/generate-launcher-bootlogo.py) makes of each (host):

| | The huddle | Tangi stares |
| --- | --- | --- |
| PNG, SHA-256 | `f93534128f21ae786c273c70992289dc35d94a8ac5b7d4e50a2886d5e40fc85e` | `55e020ae67f3b2692e59218e6fa4b5e16c3f266107cf0a8d1db51de65440ea81` |
| Packed static base | `017dfa6aade7a27340bb5f92965067d3cb4c1ef948bddcb7febf6f8194b6091d` | `36072c981a8fdeb539d59da77c9a66bbbafeb67dd896b5fba101a07911b39d49` |
| Boot frame, BMP | `0b8a6f8757124244e78e467fdc62d93d1e557046330a35f538c3c28aa782aa15` | `14abf4c1be1299c3d6abf552244c485b46ff1c3206505c1787c91576899956e5` |
| Boot frame, XRGB page | `d285cc5e2802654f00fadbe770428ee36abfec44ad628017ca0fd64c944c69eb` | `ec35ec453e47abc674ed8d59cfb73cc6a9c47acaf71ca7072cd0a2e61295a768` |
| Visible hash A, B | `842c5af723111629`, `678b43e39f3ccf5c` | `98ff654910dc6b6b`, `31d05c9b84da5225` |
| Static base, `gzip -9` | 22,729 bytes | 25,471 bytes |

The night sky it replaced takes 15,207 bytes the same way. At the loader's 21.8 MB/s that is about 0.3 ms more for
the huddle and 0.5 ms for Tangi stares, calculated and not timed.

The menu's help lines stand at x 160 to 560 and y 404 to 480. The cream text has a contrast of at least 7.8 to 1 against
the huddle there. On the wet street of Tangi stares it is 4.6 to 1 or better on the line with the buttons, and falls to
2.5 to 1 at a few bright pixels behind the two lines above it.
