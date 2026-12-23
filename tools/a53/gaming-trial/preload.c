// Lab only. preload LIST READERS [idle]   Brings unpacked pages of SYSTEM's files into memory: reads one byte of each 128 KiB block, squashfs then unpacks the whole block.
// A line of LIST: a path, then the numbers of the blocks, or nothing for all of them. READERS threads take the lines' blocks by turns. With idle: nice 19, idle card priority. Prints ms and blocks.
// clang --target=aarch64-linux-gnu --sysroot=SYSROOT -fuse-ld=lld -mcpu=cortex-a53 -O2 -static preload.c -o preload
#define _GNU_SOURCE
#include <fcntl.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
enum { MOST = 65536, BLOCK = 131072 };
static struct { int file, block; } work[MOST];
static int total;
static atomic_int next, bad;
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void *reader(void *unused) {
    char byte;
    for (int i; (i = next++) < total;) if (pread(work[i].file, &byte, 1, (off_t)work[i].block * BLOCK) != 1) bad++;
    return unused;
}
int main(int count, char **words) {
    FILE *list = count >= 3 ? fopen(words[1], "r") : NULL;
    if (!list) { fputs("use: preload LIST READERS [idle]\n", stderr); return 2; }
    if (count > 3) { setpriority(PRIO_PROCESS, 0, 19); syscall(SYS_ioprio_set, 1, 0, 3 << 13); }
    double start = now();
    static char line[65536];
    while (fgets(line, sizeof line, list)) {
        char *rest = line, *path = strsep(&rest, "\t\n");
        int file = open(path, O_RDONLY | O_CLOEXEC);
        struct stat facts;
        if (file < 0 || fstat(file, &facts)) { bad++; continue; }
        // No read-ahead: each byte asks for its own block only.
        posix_fadvise(file, 0, 0, POSIX_FADV_RANDOM);
        char *word = rest ? strtok(rest, " \n") : NULL;
        if (word) for (; word && total < MOST; word = strtok(NULL, " \n")) { work[total].file = file; work[total++].block = atoi(word); }
        else for (int b = 0; (off_t)b * BLOCK < facts.st_size && total < MOST; b++) { work[total].file = file; work[total++].block = b; }
    }
    int readers = atoi(words[2]);
    pthread_t threads[8];
    if (readers < 1 || readers > 8) return 2;
    for (int i = 1; i < readers; i++) pthread_create(&threads[i], NULL, reader, NULL);
    reader(NULL);
    for (int i = 1; i < readers; i++) pthread_join(threads[i], NULL);
    printf("%.1f ms %d blocks %d bad\n", now() - start, total, bad);
    return 0;
}
