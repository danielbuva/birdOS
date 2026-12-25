# game-start on A, 2026-12-25: 24 starts from memory, one step list

`own-N`, `late-N` (sound-late), `stop-N` (bird-ready unpack stopped at the game's request): round N, run in the
order of `starts.tsv`, the three arms in turn. Each file is game-start's output (as printed).
Built from `game-start-a.c`: A's kernel has no schedstat and no per-process io, so `ran` is utime+stime
from stat (10 ms ticks), `waited` is gone and `cardread` is KB read from mmcblk0 since Linux began.
`steps-own-1.txt`: `steps` on the supervisor (attached at 0.58 s uptime) for 12 s, one start, not timed otherwise; its times are inflated.
