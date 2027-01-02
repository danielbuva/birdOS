# BF3 Radio and TV — actual offline screen observations

**Host, 2027-01-02.** Complete standalone Radio and TV programs,
ordinary public panel file / pad pipe from the app kit. Three current
device geometry headers, ten generated installed-language packs. Per
app/size/language: empty home → A Favorites (empty) → B (same home);
filled home → A Favorites → Down (second row) → B (same home).
Each route leaves with ordinary B, without entering any playing screen.
Three pictures per empty route, four per filled route, each with
source bytes/mode/mtime and isolated home unchanged. Total 420
nonblank actual panel observations (14 per geometry/language pair).

All inputs are original M3U single-channel Favorites files, as in the
earlier offline card-media corpus: `Café 鳥` and `Étoile`. The fixture
contains only fictional .invalid addresses. To keep the route offline,
the public phone-helper boundary returns “no Wi-Fi”; the configured
curl, player, keeper and network-script paths do not exist. No actual
media, Wi-Fi, streaming, account, recording or download is used.
The app's normal missing player indication on filled TV Home is
part of this chosen offline context, not a playback bug finding.

## Observed findings

All 420 screenshots underwent a non-background outer-edge check;
none touches the outer three pixels of the display. Visual review
of native-resolution contact strips for the named screens found no
definite clipped or overlapping fixed text in these selected states.
This is not a universal correctness oracle; narrower row or glyph
clipping away from the outer edge can still exist, and these are a
subset of all Radio/TV states.

Two localization findings, verified on the actual panels, not just
source:

| State | Visible text | Languages and geometries |
| --- | --- | --- |
| TV Home, empty or filled Favorites | "Add a link, or copy your channel list (.m3u) to MEDIA/WATCH/TV on the card." stays English under otherwise localized labels | All 9 non-English packs at 720×480, 640×480, 720×720; both empty and filled variants |
| TV Favorites, empty | "Press Y on a channel to keep it here" stays English under localized header and hints | All 9 non-English packs at all 3 sizes |
| Radio and TV Favorites, both filled | Fictional input `Café 鳥` appears as `Café ??`; files retain UTF-8 | All 10 languages, all 3 sizes in both apps |

The cropped instruction pixels match the corresponding English
screenshot exactly for 30/30 home-empty, 30/30 home-filled and
30/30 favorites-empty comparisons (including the English reference
itself). The occupied first favorite row name likewise matches at
30/30 per app, and direct visual checks show the question marks.
These are untranslated/fallback-glyph observations, not clipping
or file/content integrity failures.

The explicit fixture paths within each disposable case are
`media/LISTEN/Radio/one.m3u` and `two.m3u`, or
`media/WATCH/TV/one.m3u` and `two.m3u`. Both original one-file M3U
contents (the first containing the UTF-8 bytes for 鳥) are unchanged.
Screenshot paths under the replay output are
`640x480/ja/tv-empty--home.png`,
`640x480/ja/tv-empty--favorites-empty.png`, and
`640x480/ja/radio-filled--favorites-first.png`, for example;
the equivalent paths are obtained by replacing geometry and language.


## Replay

From the repository root, using a new absent local output directory:

```sh
python3 -B kernel/rocknix/tests/conformance/screen-audit/extra-radio-tv.py --repo . --output /tmp/bird-radio-tv-review
```

The script builds the three native binaries per app and captures
externally observed pixels, recording route, state, dimensions,
language and SHA-256 in a disposable manifest. With Pillow present,
it also prints the current rendered-crop comparison and border
findings. Raw images and manifests are not kept in Git. No production,
build recipe or existing test is changed.

Not covered: Radio Country/Genre/Search/directory queries, playing
any station or channel, sleep timer or picture-setting writes, TV
multi-channel source activation (which changes the source preference),
playlist/guide downloads, actual audio/video output and hardware.
No network or source-preference route was opened to try these here.
