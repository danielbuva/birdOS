# CA5c — original Mega Drive three-button controller witness

Original 128 KiB 68000 cartridge. It configures port 1 TH as output, reads
TH-high and TH-low once per VBlank, and maps eight active-low button states
to eight 8×8 plane-A tiles in the top row: Up, Down, Left, Right, B, C, A,
Start. Pressed tiles are white; other tiles and background black. A ninth
fixed reference tile at column 9 is white. TH settles for four NOPs before
each read. Normal controller and VDP register accesses only; no game assets,
BIOS, saves or recorded music. Uses the existing original CA5a emitter.

Independent expected picture is coordinate-based with input names, not
computed from the ROM byte emitter. Primary sources: [Sega Genesis Software
Manual, I/O registers](https://nemesis.hacking-cult.org/MegaDrive/Documentation/GenesisSoftwareManual.pdf#page=81)
and [controller appendix](https://gendev.spritesmind.net/files/md/tech/Genesis%20Software%20Development%20Manual%20%5BVersion%202.0%5D%20%5B1991-07-09%5D.pdf#page=15),
[controller timing addendum](https://nemesis.hacking-cult.org/MegaDrive/Documentation/GenesisSoftwareManual.pdf#page=133).
The ordinary three-button table is TH-high bits 0–5 Up,Down,Left,Right,B,C;
TH-low Up,Down,0,0,A,Start. Each pressed input is electrically low.

```sh
python3 -B kernel/rocknix/tests/test-conformance-ca5-input.py --fixture-only
```

Fixture-only checks original ROM byte reproducibility, header/checksum and
18 independently calculated consecutive states, including all eight single
keys, ordinary diagonals and action combinations, holds and neutral returns.
Default without a pinned CPU facility exits 77; no full-console result is
implied. `--output NEW_DIRECTORY` produces the original ROM for later replay.

## Independent native CPU/ordinary register witness, 2027-01-02

Official Debian Unicorn Engine GPL-2.0 host packages, exact package hashes
from the existing verified package index. Only disposable extraction:

```sh
mkdir md-input-host
cd md-input-host
while read -r file hash; do
    name=${file##*/}
    curl --fail --location -o "$name" "https://deb.debian.org/debian/$file"
    echo "$hash  $name" | sha256sum -c || exit 1
    dpkg-deb -x "$name" tools
done <<'PINS'
pool/main/u/unicorn-engine/libunicorn2t64_2.1.1-2+b2_amd64.deb 3f760a28c65a93662edbcb21fceb2e0a1c0ab0e8277564fc572e6532949e3e3f
pool/main/u/unicorn-engine/python3-unicorn_2.1.1-2_all.deb 985054badb497737f7b4a0ba23b3c677d1774a5cf09d6819f4474bdd21648815
PINS
cd ..
D="$PWD/md-input-host/tools"
PYTHONPATH="$D/usr/lib/python3/dist-packages" LD_LIBRARY_PATH="$D/usr/lib/x86_64-linux-gnu" python3 -B kernel/rocknix/tests/test-conformance-ca5-input.py --unicorn-library "$D/usr/lib/x86_64-linux-gnu/libunicorn.so.2" --unicorn-sha256 e5f940db31964dcc0f93ee0ab3ee50f06ef393b7aff9171218c22defb02cb580
```

Actual pinned M68000 CPU engine executes the original cartridge from reset
entry, including normal control/output accesses and initialization; adapter
models only the documented ordinary controller truth table and VDP
register/data ports. It supplies the two normal VBlank polling responses,
records the actual CPU tile writes and independently decodes the initialized
nametable, tile patterns and CRAM. It verifies both ordinary output writes
and decoded digital pixel locations against the expected picture, no cycle
or raster timing simulation. Two independent CPU initializations over
18 consecutive input states each, 72 controller-port reads, 288 dynamic
VRAM tile writes and **2,064,384 logical pixel comparisons** all matched
exactly, with identical observed sequences. ROM SHA256
`0e5d803568be3097c230629738f7f6f59b4721530cca481b69d43475fa195bfe`.

Full native console input replay is held: an isolated headless Xvfb server
was attempted as a normal external keyboard source, but the cloud workspace
could not open its local listening sockets; SDL dummy video supplies no
normal keyboard events. No emulator/fixture change or permission workaround
was made. This CPU+ordinary bus witness cannot establish actual controller
emulation, physical TH settling or input latency, second port, six-button
extension or real-hardware behavior. All downloaded/generated artifacts
removed; source files only retained.
