# N64 speed and how long pictures stay. arms: drv3 (B's RetroArch) | main (main's RetroArch, same core) | repeat (both halves)
cd /run/bird-lab; so=/usr/lib/libretro/mupen64plus_next_libretro.so
z() { echo run.so > mode; echo 'export LIBGL_DRIVERS_PATH=/run/bird-lab/fix/drv3' > env; c=fix/${so##*/}
 case $2 in main) echo 'export BIN=/run/bird-lab/fix/ra0/retroarch' >> env ;; repeat) echo 'export BIN=/run/bird-lab/fix/ra/retroarch' >> env; c=fix/repeat/${so##*/} ;; esac
 mount --bind $c $so || return; [ -z "$3" ] || echo 'export RUNTRACE=1' >> env; rm -f runs.txt
 timeout -s TERM -k 40 150 python3 -B speed.py $1 $2 >> speed3.jsonl 2>> speed3.err; [ ! -e runs.txt ] || gzip -c runs.txt > runs3-$1-$2.gz
 while mountpoint -q $so; do umount $so || sleep 1; done; : > env; : > mode; }
z N64 repeat 1; z N643 repeat 1; z N642 repeat; z N64 repeat; echo DONE >> speed3.jsonl
