# arqGBA against mGBA on A: button to picture, then battery draw

Set up as gaming-trial/README.md says (this folder is that folder, from branch dani/project-thread-8s3hpq):
copy to /run/bird-lab, build probe2.so with the installed build's SDK, `mkdir fix`, move
arq_gba_libretro.so into fix/. Games: /storage/roms/GBA/VRally3.gba and /storage/roms/GBA/ClassicCastlevania.zip.
Installs nothing; saves and positions stay in memory (shadow.sh). Never run on a unit yet, so watch the first launch.

1. `bash shadow.sh on`, `bash lab.sh on`, `echo probe2.so > mode` (as the B6 trial is run, under quiet.sh).
2. `python3 late.py cores >> cores.jsonl` (about 15 min: 4 launches and 1 to 2 fixture launches a game).
   Look at shot-GBA / shot-CASTLE after the prep launches: both cores must have reached the same scene.
3. Battery: `sh power-cores.sh` (needs shadow still on and step 2 done). Someone pulls the cable once. About 20 min.
4. Send back cores.jsonl, the power/ folder and the shots. `bash lab.sh off`, `bash shadow.sh off`.

Read with `python3 latesum.py cores.jsonl`: "arqgba: N ms sooner" (negative is later) per game.
