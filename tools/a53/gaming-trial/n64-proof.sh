# Proof: the N64 core draws every picture and says which it would have skipped; each is compared with the one before.
cd /run/bird-lab; so=/usr/lib/libretro/mupen64plus_next_libretro.so; echo 'export LIBGL_DRIVERS_PATH=/run/bird-lab/fix/drv3' > env; echo proof.so > mode
mount --bind fix/repeat/mupen-proof.so $so && for g in N64 N643 N642; do timeout -s TERM -k 40 240 python3 -B proof.py $g proof >> proof2.jsonl 2>> proof.err; done
while mountpoint -q $so; do umount $so || sleep 1; done; : > env; : > mode; echo DONE >> proof2.jsonl
