"""Take most of the free memory, fill it, check it, give it back, three times. Prints one line. Writes no file."""
import mmap, os, random, sys
BLOCK = 1 << 20
def free():
    return int([l for l in open('/proc/meminfo') if l.startswith('MemAvailable')][0].split()[1]) >> 10
def child(which, blocks, seed):
    make = random.Random(seed * 100 + which)
    base = make.randbytes(BLOCK - 8)
    room = mmap.mmap(-1, blocks * BLOCK)
    for i in range(blocks):
        room[i * BLOCK:(i + 1) * BLOCK] = (which << 32 | i).to_bytes(8, 'little') + base
    wrong = sum(room[i * BLOCK:(i + 1) * BLOCK] != (which << 32 | i).to_bytes(8, 'little') + base for i in range(blocks))
    os._exit(min(wrong, 255))
most, bad, killed = 0, 0, 0
for turn in range(3):
    blocks = min(max(0, free() - 300), int(sys.argv[1]) if sys.argv[1:] else 1 << 20) // 4
    most = max(most, blocks * 4)
    children = []
    for which in range(4):
        pid = os.fork()
        if not pid:
            open('/proc/self/oom_score_adj', 'w').write('1000')
            child(which, blocks, turn)
        children.append(pid)
    for pid in children:
        end = os.waitpid(pid, 0)[1]
        killed += os.WIFSIGNALED(end)
        bad += os.WIFEXITED(end) and os.WEXITSTATUS(end)
print(f'memory: 3 rounds, {most} MB, {bad} wrong, {killed} killed')
raise SystemExit(bool(bad or killed) or most < 500)
