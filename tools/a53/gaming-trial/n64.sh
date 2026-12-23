# N64 fix: behaviour in play, press to picture, pictures and saves. main = main's RetroArch and the copy-fixed core. repeat = both halves.
cd /run/bird-lab; so=/usr/lib/libretro/mupen64plus_next_libretro.so
on() { : > mode; echo 'export LIBGL_DRIVERS_PATH=/run/bird-lab/fix/drv3' > env; c=fix/${so##*/}
 case $1 in main) echo 'export BIN=/run/bird-lab/fix/ra0/retroarch' >> env ;; repeat) echo 'export BIN=/run/bird-lab/fix/ra/retroarch' >> env; c=fix/repeat/${so##*/} ;; shipped) : > env; return ;; esac
 mount --bind $c $so; }
off() { while mountpoint -q $so; do umount $so || sleep 1; done; : > env; : > mode; }
for g in N64 N643; do for l in repeat main; do on $l; timeout -s TERM -k 40 150 python3 -B act.py $g $l >> act.jsonl 2>> act.err; off; done; done
for l in repeat main main repeat; do on $l; echo probe2.so > mode; timeout -s TERM -k 40 150 python3 -B pace2.py N64 20 f1416 | sed "s/\"mode\": \"f1416\"/\"mode\": \"$l\"/" >> n64lat.jsonl 2>> act.err; off; done
for g in N64 N643; do for x in repeat:save repeat:load shipped:save repeat:load repeat:save shipped:load; do on ${x%%:*}; n=$((n+1)); timeout -s TERM -k 40 200 python3 -B save4.py $g ${x%%:*}$n ${x#*:} >> n64save.jsonl 2>> act.err; off; done; done
echo DONE >> act.jsonl
