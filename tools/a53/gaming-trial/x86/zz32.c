// A made-up 32-bit x86 program for comparing two builds of Box86: x87 and SSE2, callbacks from native code, threads, a picture, sound, a save. Every picture depends only on its number.
typedef unsigned u32; typedef unsigned char u8; typedef struct { int freq; unsigned short format; u8 channels, silence; unsigned short samples, padding; u32 size; void (*cb)(void *, u8 *, int); void *user; } Spec; typedef struct { int x, y, w, h; } Rect;
extern int SDL_Init(u32), SDL_PollEvent(void *), SDL_RenderClear(void *), SDL_SetRenderDrawColor(void *, u8, u8, u8, u8), SDL_RenderFillRect(void *, const Rect *), SDL_RenderDrawLine(void *, int, int, int, int), SDL_UpdateTexture(void *, const Rect *, const void *, int), SDL_RenderCopy(void *, void *, const Rect *, const Rect *), SDL_RenderReadPixels(void *, const Rect *, u32, void *, int), SDL_OpenAudio(Spec *, Spec *); extern void SDL_PauseAudio(int), SDL_RenderPresent(void *), SDL_Quit(void); extern u32 SDL_GetTicks(void); extern const char *SDL_GetError(void);
extern void *SDL_CreateWindow(const char *, int, int, int, int, u32), *SDL_CreateRenderer(void *, int, u32), *SDL_CreateTexture(void *, u32, int, int, int);
extern int printf(const char *, ...), sprintf(char *, const char *, ...), fprintf(void *, const char *, ...), fflush(void *), fclose(void *), strcmp(const char *, const char *), rename(const char *, const char *), usleep(u32), pthread_create(u32 *, void *, void *(*)(void *), void *), pthread_join(u32, void **); extern void *fopen(const char *, const char *), *malloc(u32), *memcpy(void *, const void *, u32), *memset(void *, int, u32); extern char *getenv(const char *), *fgets(char *, int, void *), *strchr(const char *, int); extern u32 fwrite(const void *, u32, u32, void *); extern void qsort(void *, u32, u32, int (*)(const void *, const void *)), exit(int), free(void *); extern double sin(double), sqrt(double);
static void *out; static char home[200]; static float phase; static volatile int calls; static u32 pix[128*128], shot[720*480]; static volatile int stop;
static u32 hash(const void *p, u32 n) { const u8 *b = p; u32 h = 2166136261u; while (n--) h = (h ^ *b++) * 16777619u; return h; }
static int byvalue(const void *a, const void *b) { int x = *(const int *)a, y = *(const int *)b; return x < y ? -1 : x > y; }
static void sound(void *u, u8 *s, int n) { (void)u; short *p = (short *)s; for (int i = 0; i < n / 4; i++) { phase += 440.f / 44100; if (phase >= 1) phase -= 1; p[i * 2] = p[i * 2 + 1] = (short)(sin(phase * 6.283185307) * 6000); } calls++; }
static void *other(void *a) { u32 h = 1; for (int i = 0; i < 3000000; i++) h = h * 1664525 + 1013904223 + (h >> 7); *(u32 *)a = h; return 0; }
static double P[96][6]; static long double L = 1;
static u32 work(int n) {   // the same sums on every machine
    for (int i = 0; i < 96; i++) { double x = 0, y = 0, z = 0; for (int j = 0; j < 96; j++) { double a = P[j][0] - P[i][0], b = P[j][1] - P[i][1], c = P[j][2] - P[i][2], q = 1 / sqrt(a * a + b * b + c * c + .05); q *= q * q; x += a * q; y += b * q; z += c * q; } P[i][3] += x * 1e-5; P[i][4] += y * 1e-5; P[i][5] += z * 1e-5; }
    for (int i = 0; i < 96; i++) for (int k = 0; k < 3; k++) P[i][k] += P[i][k + 3];
    for (int i = 1; i < 4000; i++) L = (L * i + n) / (i + 1.0L);
    static int t[2000]; u32 s = n + 1; for (int i = 0; i < 2000; i++) { s = s * 1103515245 + 12345; t[i] = s >> 8; } qsort(t, 2000, 4, byvalue);
    for (int y = 0; y < 128; y++) for (int x = 0; x < 128; x++) { u32 v = (x * y + n * 3) & 255; pix[y * 128 + x] = 0xff000000 | v << 16 | ((v ^ x) & 255) << 8 | ((v * 3 + y) & 255); }
    return t[1000] ^ hash(P, sizeof P) ^ hash(pix, sizeof pix);
}
int main(int argc, char **argv) {
    const char *h = getenv("ZZBOX"); char name[240], number[80] = "x"; if (!h) h = "."; sprintf(home, "%s", h); sprintf(name, "%s/run.txt", home); out = fopen(name, "w");
    for (int i = 0; i < 96; i++) for (int k = 0; k < 3; k++) P[i][k] = ((i * 7919 + k * 104729) % 1000) / 500.0 - 1;
    if (argc > 1 && !strcmp(argv[1], "sums")) { u32 s = 0, r[4], t[4]; for (int i = 0; i < 4; i++) pthread_create(&t[i], 0, other, &r[i]); for (int i = 0; i < 4; i++) pthread_join(t[i], 0); for (int n = 0; n < 300; n++) s = s * 31 + work(n); printf("sums %u threads %u %u long %d\n", s, r[0], r[3], (int)(L * 1000)); exit(0); }
    if (SDL_Init(0x30)) { fprintf(out, "SDL %s\n", SDL_GetError()); fflush(out); exit(3); }
    void *w = SDL_CreateWindow("ZZ32", 0, 0, 720, 480, 0x1001), *g = SDL_CreateRenderer(w, -1, 4 | 2); if (!g) g = SDL_CreateRenderer(w, -1, 0); if (!g) { fprintf(out, "renderer %s\n", SDL_GetError()); fflush(out); exit(4); }
    void *x = SDL_CreateTexture(g, 0x16362004, 1, 128, 128); Spec a; memset(&a, 0, sizeof a); a.freq = 44100; a.format = 0x8010; a.channels = 2; a.samples = 1024; a.cb = sound; fprintf(out, "sound %d\n", SDL_OpenAudio(&a, 0)); SDL_PauseAudio(0);
    u32 t0 = SDL_GetTicks(), last = t0, sum = 0, spent = 0, worst = 0; int frames = 0; char event[128];
    for (int n = 0; !stop; n++) {
        while (SDL_PollEvent(event)) if (*(u32 *)event == 0x100) stop = 1;
        u32 b = SDL_GetTicks(); for (int k = 0; k < 4; k++) sum = sum * 31 + work(n * 4 + k); u32 e = SDL_GetTicks() - b; spent += e; if (e > worst) worst = e;
        SDL_SetRenderDrawColor(g, 20, 30, 60, 255); SDL_RenderClear(g); SDL_UpdateTexture(x, 0, pix, 512); Rect d = {100, 40, 400, 400}; SDL_RenderCopy(g, x, 0, &d);
        for (int i = 0; i < 96; i++) { Rect q = {(int)(360 + P[i][0] * 200), (int)(240 + P[i][1] * 200), 8, 8}; SDL_SetRenderDrawColor(g, i * 2, 255 - i * 2, 128, 255); SDL_RenderFillRect(g, &q); SDL_RenderDrawLine(g, 360, 240, q.x, q.y); }
        if (n == 100 || n == 600) { SDL_RenderReadPixels(g, 0, 0x16362004, shot, 2880); fprintf(out, "picture %d hash %08x sum %u\n", n, hash(shot, sizeof shot), sum); sprintf(name, "%s/pic%d.raw", home, n); void *f = fopen(name, "wb"); fwrite(shot, 1, sizeof shot, f); fclose(f); }
        SDL_RenderPresent(g); if (!n) { fprintf(out, "first picture %u ms\n", SDL_GetTicks() - t0); fflush(out); }
        frames++; u32 t = SDL_GetTicks(); if (t - last >= 5000) { fprintf(out, "frames %d in %u ms work %u ms worst %u ms callbacks %d frame %d\n", frames, t - last, spent, worst, calls, n); fflush(out); frames = 0; spent = 0; worst = 0; last = t; }
    }
    sprintf(name, "%s/number", home); void *f = fopen(name, "r"); fgets(number, 80, f); fclose(f); char *e = strchr(number, 10); if (e) *e = 0; sprintf(name, "%s/save.new", home); f = fopen(name, "wb");
    for (int i = 0; i < 10; i++) { for (int k = 0; k < 2000; k++) fprintf(f, "%s piece %d\n", number, i); fflush(f); usleep(50000); } fclose(f); char to[240]; sprintf(to, "%s/save.bin", home); rename(name, to); fprintf(out, "saved\n"); fclose(out); SDL_Quit(); return 0;
}
extern int __libc_start_main(int (*)(int, char **), int, char **, void (*)(void), void (*)(void), void (*)(void), void *);
__attribute__((used)) static void begin(int *sp) { __libc_start_main((int (*)(int, char **))main, sp[0], (char **)(sp + 1), 0, 0, 0, sp); }
__asm__(".globl _start\n_start: xorl %ebp,%ebp\n movl %esp,%eax\n andl $-16,%esp\n subl $12,%esp\n pushl %eax\n call begin\n hlt");
