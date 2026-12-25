# bird.unfinished=1 on A, from memory (2026-12-25)

What a build with START needs: Linux sets the loader's count of unfinished starts back. Build 20 does so in bird-crashlog, about 5.5 s
after bird-init begins. Whoever switches off before that gets one start through U-Boot. `on-20.patch` (on 1bb4ab6a) lets bird-ready do it
once applications are ready, and bird-init at every ordered stop. Three small programs: bird-init, bird-ready, bird-crashlog.

1. Build the three from 1bb4ab6a and from it with the patch, as console.sh does. The first has to equal 20's.
2. An early archive that lays the three patched ones over 20's before PID 1, as for B47 (`--initrd`).
3. In this order, payload jump-lab-two.bin and START from trial-two-parts-2, one after the other:
   `watch`, `early`, `hangs` with 20's own programs, then `watch`, `early`, `late` with the patched ones.

| Arm | 20's own programs | The patched ones |
|---|---|---|
| watch | the count goes to 0 at about 5 s | it is 0 when USB answers |
| early | the start after it comes from U-Boot, count 1 | from bird-boot, count 0 |
| late | (left out) | from bird-boot, count 0 |
| hangs | after 16 s from U-Boot, count 1 | (the same) |

Every "ordinary" start after it has to come from bird-boot with count 0. Stop at the first thing that is not as written.
