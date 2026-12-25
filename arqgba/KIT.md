# arqGBA against mGBA on a handheld (RG34XX-SP)

Times both emulators on real games. Writes only into the folder you name and /tmp, installs nothing,
never opens a save. It sets the clock governor to `performance` and puts it back.

    sh run.sh /storage/arqgba-out GAME1 GAME2 GAME3 ...     # .gba or .zip, about 2 minutes a game
    # send back the whole /storage/arqgba-out folder

Suggested games: V-Rally 3, Metroid Fusion, a Golden Sun, Advance Wars, Super Mario Advance 4,
Mario Kart Super Circuit, one Pokemon. The profiles were trained on the first two only.

Cores: `installed` is the unit's own mGBA. `mgba-pgo` is our mGBA source with all patches but
mgba-rest, built with gcc 13 and a profile. `arq-plain` is arqGBA 2.6.1 (06ce1ec) as its CMake
builds it. `arq-tuned` adds mGBA's A53 flags and a profile. `-thread` turns Threaded Video on.
Read: cpu_ms_frame (all cores' work), wall_ms_frame and p99/max (time per picture), first_ms and
load_ms (start), dirty_kb (memory), state and serialize_ms (positions).

Source: https://github.com/Arqulation/arqGBA at 06ce1ec, GPL-2.0-or-later.
