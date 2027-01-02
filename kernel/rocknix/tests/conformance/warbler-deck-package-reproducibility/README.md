# Warbler Deck music player interface (CF1)

**Host, verified:** actual `apps/warbler-deck/build.sh` built its
standalone player interface and original numeric-drawn UI skin
twice from independent copied source roots, input mtimes and
SOURCE_DATE_EPOCH 946684800 / 1577836800, using GCC 14.2.0
AArch64. The recipe generates standalone interface art, not a
launcher theme, and no music, user skin, actual media, device
data or external content was accessed. The resulting app was
never executed.

Both unmodified 134,272-byte executables differ first at byte 208
(zero-based). The absolute qrcodegen.c assertion path appears in
each independent build. All seven other package outputs, including
the original generated player skin, already match. A one-line
checkout path map removes that measured source of drift while
retaining assertions and relative diagnostic source paths; no
player or skin logic changes.

Two full corrected recipe builds through the existing extended
gate pass all eight package files, mode bits, and 1,318,794
bytes exactly. No differing byte.

| Output | Bytes | Mode | SHA256 |
| --- | ---: | --- | --- |
| bin/warbler-deck | 134,272 | 755 | 1f50582681f32a355f2871c2c9dfb1be84c22d12eb8e0054d8707adde5a609b5 |
| own.skin | 1,129,884 | 644 | b26bf2b1741e4a2ffd56764830ad00ed6f9b008614cfe6d547c9909c60b849f4 |
| own_skin.py | 11,165 | 644 | 26adca8c14c6cc30e467833ef657572fc0c3650483b5d9631a6b790a189a8597 |
| skin.h | 14,856 | 644 | c997cd65f50cf8d9b42527791f03306d2880e0e049cddf62caad9c94f0fb3b98 |
| skin.py | 8,992 | 755 | 72c77beef4decfe1d8a9284618c1835fd461dfa0b4f98106d0c304635840cda2 |
| app.tsv | 297 | 644 | dbc64bbf621dfa65395fbe36a651c58b3a12607499cc37f427500deee9c1ef75 |
| LICENSES/GPL-2.0.txt | 18,092 | 644 | 8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643 |
| LICENSES/qrcodegen-MIT.txt | 1,236 | 644 | adf9fc352901c471b16017816d79d509299fd402488964781b01563478ee3834 |

Replay with an AArch64 cross toolchain:

```sh
python3 kernel/rocknix/tests/test-conformance-app-reproducibility.py --app warbler-deck --compiler /path/to/arm64-cc
```

This evidence is package construction, not playback, audio quality,
display performance or hardware validation.
