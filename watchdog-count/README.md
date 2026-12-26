# Does the watchdog's count survive being stopped? On handheld A

C stayed dark in an ordinary restart on 2026-12-26 with loader fe50103b, whose firmware shortens the watchdog's limit without starting its
count again. A's loader (1c9d2aa6) has the repair, so A can ask the question and still come back.

`insmod bird_count.ko ran_ms=N`, then an ordinary restart. Three restarts each with N = 0 and N = 5000, taken in turn. The time away, less N:
about the usual time + 1 s if the restart came at once, 2.5 to 3 s more if it was missed and the count had to be started again.
Expected if the count survives: N = 0 comes back at once, N = 5000 misses.
