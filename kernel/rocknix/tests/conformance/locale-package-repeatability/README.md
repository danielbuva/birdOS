# Optional language dictionaries (CF2)

**Host, verified:** the actual language-only generator,
`generate-launcher-menu.py --languages FOLDER`, ran in two
independent copied roots with input mtimes and SOURCE_DATE_EPOCH
946684800 / 1577836800, PYTHONHASHSEED 17 / 393, C locale and UTC.
A second test pair additionally reversed the order in which input
files were copied. The only copied inputs were the generator,
menu.tsv, menu-text, and screen-text. The theme tree, all look
files and generated menu headers were absent, proving this path
does not need them. No theme generation, data access or device
operations occurred.

All nine optional language file names, mode 0644 and 835,836
total bytes match exactly; there is no differing byte. English is
the built-in language, not an optional dictionary output. No
production correction was needed.

| Package | Bytes | SHA256 |
| --- | ---: | --- |
| de.birdlang | 76,843 | fba19998185e033568fc9a0ebdf0266f5207d56d7e0b6318b31f2a69acff71b8 |
| es.birdlang | 81,083 | d329795ec32d4c5fb04b3f9cc126f6a3310d9e15eb5822f1a11658191037733c |
| fr.birdlang | 77,933 | 21ff1d76723d9968116189b81cb847ad80158739b7ba5b1272789e185ea389f3 |
| it.birdlang | 76,142 | 77db7e1baf47ee3d41a1ea9713a484cdeeec6981afc5fe53cedb56490908abba |
| ja.birdlang | 118,826 | a6796181518b8cf52d45377cabf3c7cfeb3110e575610a60a9fa37867c5f2384 |
| ko.birdlang | 111,738 | d6b211526f9254fa487fc159f3d4b489bca5d36cd732dd0cfb632a281db99e52 |
| pt.birdlang | 79,577 | 2d181354db8848600a7bcd1fdfbebba60ba9e624184759b3439ec45d603f9026 |
| ru.birdlang | 97,095 | 39242c935c2bb0fbad1048178dbcffe38a16e6dc1c0fdcc3644681d79dac9d84 |
| zh.birdlang | 116,599 | 2e77caa4fc32fcf44f5a8b39128f56c9ee3d1e9a4a9e2753bc2212255c6cade1 |

Replay this test alone (no pinned zone table needed):

```sh
python3 kernel/rocknix/tests/test-conformance-generated-repeatability.py --languages-only
```

This is deterministic dictionary construction, not a translation
quality audit, full release verification or hardware screen test.
