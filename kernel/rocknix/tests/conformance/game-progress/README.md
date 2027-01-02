# BA2: game-progress cases and their oracle

These are original Game Boy diagnostic cartridge inputs, not existing
battery files or save states. The existing generator at
`tools/system/save-count/rom.py` makes the cartridge in a temporary
directory; its source says that the makers' logos are left empty and
no third-party data is used. The generated Game Boy input is 32,768
bytes, exact SHA-256 in `cases.json`. No ROM or provider binary is
stored here. The fixture expects the emulator itself, not a test
fixture pretending to be a serialized state, to produce the files.

The two cases begin with entirely empty title directories. One title has
ordinary ASCII components; the other has Unicode in a directory and
filename. A finite normal run generates an ordinary save and resume
point. On re-opening using the same approved provider, the original
cartridge's own battery counters establish whether the previous session
continued, independently of frontend state layout or log wording.
The generator's documented `read` entry point is the oracle for *that
made-up cartridge's own* battery contents.

## Run status

Source fixture/recipe generation checked in the cloud on 2027-01-02;
the input's size and hash matched. No verified RetroArch executable or
Gambatte provider was present in the accessible cloud checkout/tool
trees. A provider execution/read/write result is therefore **not
tested**. No commercial games, BIOS images, actual saves, cut writes
or fault experiments were used. No other standalone providers,
maximum provider-dependent save sizes, historic opaque formats or
cross-build compatibility are established.

The optional outside adapter needs an independently verified, native
cloud build of birdOS's RetroArch with null drivers and the current
Gambatte libretro core and matching metadata. Supply the reviewed SHA-256
values from that build (not arbitrary files in a personal data tree).
The adapter verifies the three artifacts before executing. Without
those inputs, the test does not pretend to pass:

```sh
python3 -B kernel/rocknix/tests/test-conformance-game-progress.py --generate-only
python3 -B kernel/rocknix/tests/test-conformance-game-progress.py
```

The first command checks generation only; the second reports exit 77
until a suitable build is supplied. To run ordinary provider checks in
a disposable cloud workspace:

```sh
python3 -B kernel/rocknix/tests/test-conformance-game-progress.py \
  --retroarch /path/to/approved/retroarch --retroarch-sha256 REVIEWED_HASH \
  --core /path/to/approved/gambatte_libretro.so --core-sha256 REVIEWED_HASH \
  --info /path/to/approved/gambatte_libretro.info --info-sha256 REVIEWED_HASH
```

The adapter configures the documented frontend entry point directly
with disposable save/state paths and null audio/video/input drivers.
It does not run the scope, mount a card, test updater/recovery, or
prove that the production launcher chooses the paths. A rewrite
can replace the external adapter while retaining the cartridge, path
and progress expectations.
