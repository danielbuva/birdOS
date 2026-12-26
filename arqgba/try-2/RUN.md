# arqGBA against mGBA on A: button to picture (battery waits until January)

Set up as gaming-trial/README.md says (this folder is that folder, from branch dani/project-thread-8s3hpq):
copy to /run/bird-lab, build probe2.so with the installed build's SDK, `mkdir fix`, move
arq_gba_libretro.so into fix/. Games: /storage/roms/GBA/VRally3.gba and /storage/roms/GBA/ClassicCastlevania.zip.
Installs nothing; saves and positions stay in memory (shadow.sh). Never run on a unit yet, so watch the first launch.

CHANGED 2026-12-26 after the first try: both emulators now start from ONE mGBA position (arqGBA converts it), and
`latesum.py` says NO ANSWER when START changes no picture. `arq_gba_libretro.so` is replaced: the new one opens mGBA states.

- Build `dry-sound` (sound gaps) from `press-sound.c` here plus `dry-sound.patch`, the same way as probe2.so (gaming-trial/README.md).
- Per game, a position in play where START pauses: `sh ../states/pick.sh OUT /usr/lib/libretro/mgba_libretro.so GAME.gba`,
  pick a picture that is in a race or level, copy its .state to `/run/bird-lab/fixture-GBAVRally3` (for CASTLE:
  `fixture-GBAClassicCastlevania`). Use games that are on A. Castlevania isn't on it, so V-Rally 3 alone is fine.
- Run `python3 late.py GBA=off,arqgba,arqgba,off > cores.jsonl`. Check that shot pictures of both show the same screen.

1. `bash shadow.sh on`, `bash lab.sh on`, `echo probe2.so > mode` (as the B6 trial is run, under quiet.sh).
2. `python3 late.py GBA=off,arqgba,arqgba,off >> cores.jsonl` (about 15 min: 4 launches and 1 to 2 fixture launches a game).
   Look at shot-GBA / shot-CASTLE after the prep launches: both cores must have reached the same scene.
3. NOT NOW (nobody can pull the cable before January). Battery: `sh power-cores.sh` (needs shadow still on and step 2 done). Someone pulls the cable once. About 20 min.
4. Send back cores.jsonl, the power/ folder and the shots. `bash lab.sh off`, `bash shadow.sh off`.

Read with `python3 latesum.py cores.jsonl`: "arqgba: N ms sooner" (negative is later) per game.
