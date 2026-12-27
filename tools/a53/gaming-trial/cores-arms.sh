#!/bin/bash
# On the unit, with lab.sh and shadow.sh on. cores-arms.sh   Makes arms/old (the installed build) and arms/new (every core in fix/cores/ over the installed one) for many.py.
# One line a core: its file and the game folders that open with it.
cd /run/bird-lab || exit
rm -rf arms; mkdir -p arms/old arms/new; : > arms/old/binds; : > arms/new/binds
while read -r core folders; do
    new=fix/cores/${core}_libretro.so old=/usr/lib/libretro/${core}_libretro.so
    [ -s $new ] || continue
    [ -s $old ] || { echo "$core comes in a part that isn't open yet. Start one of its games, then this again."; exit 1; }
    ! cmp -s $new $old || { echo "$core is the installed one"; exit 1; }
    for folder in $folders; do echo "$folder $new $old"; done >> arms/new/binds
done <<'END'
beetle_pce_fast PCE PCECD
beetle_vb VB
fbneo CPS1 CPS2 CPS3 FBNEO NEOGEO
genesis_plus_gx MD SEGACD SEGAPICO
mgba GBA SGB
neocd NEOCD
pcsx_rearmed PS
picodrive 32X
snes9x SNES
END
[ -s arms/new/binds ] || { echo "no cores in fix/cores"; exit 1; }
cat arms/new/binds
