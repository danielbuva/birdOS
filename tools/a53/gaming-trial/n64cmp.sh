#!/bin/bash
# On the unit, detached, lab.sh on. CORE GAME LABEL STEP...   One launch of n64cmp.py. CORE: ours | par640 | par320 (ParaLLEl from fix/parallel, put over ours for this launch, with PaperPlane's settings) | glide640 | rice640 (its other renderers).
# ParaLLEl writes shader files and gles2n64.conf into the bios folder: an empty folder in memory lies over it meanwhile.
# ROM=file puts another game over FZeroX.z64 for this launch (use GAME N642 and SRM=none): its saves then land in the memory copies under that name.
cd /run/bird-lab; so=/usr/lib/libretro/mupen64plus_next_libretro.so; C="/storage/.config/retroarch/config/ParaLLEl N64"; core=$1; shift
if [ ! -d srm0 ]; then mkdir srm0; cp /storage/bird-data/Saves/mupen64plus_next_p2/N64/*/*.srm srm0/; fi
: > env; echo run.so:/run/bird-lab/probe2.so > mode
case $core in glide*) v=glide64 ;; rice*) v=rice ;; *) v=gln64 ;; esac; B=/storage/roms/bios
case $core in ours) ;; *) mkdir -p biosm; mount --bind biosm $B || exit; mkdir -p "$C"; printf 'parallel-n64-%s\n' 'gfxplugin = "'$v'"' 'gfxplugin-accuracy = "veryhigh"' "screensize = \"$([ $core != par320 ] && echo 640x480 || echo 320x240)\"" 'rspplugin = "auto"' 'pak1 = "memory"' > "$C/ParaLLEl N64.opt"
  mount --bind fix/parallel/parallel_n64_libretro.so $so || exit ;; esac
R=/storage/roms/N64/FZeroX.z64; [ -z "$ROM" ] || mount --bind "$ROM" $R || exit
timeout -s TERM -k 40 ${LIMIT:-400} python3 -B n64cmp.py "$@" >> n64cmp.jsonl 2>> n64cmp.err || echo "failed: $*" >> n64cmp.err
for f in $so $R $B; do while mountpoint -q $f; do umount $f || sleep 1; done; done; : > mode; [ -n "$KEEP" ] || rm -f /storage/bird-data/States/mupen64plus_next_p2_s1/N64/*/*.state.auto*
