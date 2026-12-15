/*
 * Data integrity under load, with the fault source kept separate:
 *   ram   copies a seeded pattern between two large buffers and checks the
 *         copy against the generator, never against the source buffer
 *   sd    reads a range with O_DIRECT and compares its SHA-like 2x64 hash to
 *         the first pass; on a mismatch it hashes the same buffer again
 *         (RAM or cache read fault) and then rereads the card (transfer fault)
 *   gpu   renders a heavy shader to an FBO and compares every readback
 *         with the same arithmetic done on the CPU
 * usage: integrity ram MIB SECS SEED | sd DEV OFFSET BYTES SECS | gpu SECS
 * One JSON line at the end. Exit 1 on any mismatch. Never writes storage.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static double now(void)
{
	struct timespec t;

	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec + t.tv_nsec / 1e9;
}

static inline uint64_t mix(uint64_t x)
{
	x += 0x9e3779b97f4a7c15ull;
	x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ull;
	x = (x ^ (x >> 27)) * 0x94d049bb133111ebull;
	return x ^ (x >> 31);
}

static void hash(const uint64_t *p, size_t n, uint64_t h[2])
{
	uint64_t a = 1, b = 2;

	for (size_t i = 0; i < n; i += 2) {
		a = (a ^ p[i]) * 0x100000001b3ull;
		a = a << 23 | a >> 41;
		b = (b + p[i + 1]) * 0x9e3779b97f4a7c15ull;
		b ^= b >> 29;
	}
	h[0] = a ^ b >> 7;
	h[1] = b ^ a << 9;
}

static int ram(size_t mib, double secs, uint64_t seed)
{
	size_t n = mib * 131072, bytes = n * 8;
	uint64_t *a, *b, bad = 0, bits = 0, first = 0, got = 0, want = 0;
	unsigned long loops = 0;
	double end = now() + secs;

	if (posix_memalign((void **)&a, 4096, bytes) || posix_memalign((void **)&b, 4096, bytes))
		return 2;
	do {
		/* Alternate random, inverted and simultaneous-switching data. */
		uint64_t s = seed + loops / 3, inv = loops % 3 == 1 ? ~0ull : 0;
		int toggle = loops % 3 == 2;
#define WANT(i) (toggle ? ((i) >> 1 & 1 ? ~0ull : 0) : mix(s * 0x100000000ull + (i)) ^ inv)
		for (size_t i = 0; i < n; i++)
			a[i] = WANT(i);
		for (int k = 0; k < 4; k++) {
			memcpy(b, a, bytes);
			memcpy(a, b, bytes);
		}
		for (int w = 0; w < 2; w++) {
			uint64_t *p = w ? a : b;

			for (size_t i = 0; i < n; i++) {
				uint64_t v = p[i], x = WANT(i);

				if (v != x) {
					if (!bad) {
						first = i; got = v; want = x;
					}
					bad++;
					bits += __builtin_popcountll(v ^ x);
				}
			}
		}
		loops++;
	} while (now() < end);
	printf("{\"test\":\"ram\",\"mib\":%zu,\"loops\":%lu,\"copied_gib\":%.1f,\"bad_words\":%llu,\"bad_bits\":%llu,"
	       "\"first\":%llu,\"got\":\"%016llx\",\"want\":\"%016llx\"}\n", mib, loops, loops * 8.0 * mib / 1024,
	       (unsigned long long)bad, (unsigned long long)bits, (unsigned long long)first,
	       (unsigned long long)got, (unsigned long long)want);
	return bad != 0;
}

static int sd(const char *dev, off_t off, size_t bytes, double secs)
{
	int fd = open(dev, O_RDONLY | O_DIRECT);
	uint64_t *p, ref[2], h[2];
	unsigned long loops = 0, bad_ram = 0, bad_xfer = 0, errs = 0;
	double end = now() + secs, worst = 0;

	if (fd < 0 || posix_memalign((void **)&p, 4096, bytes))
		return 2;
	do {
		double t = now();
		size_t done = 0;

		while (done < bytes) {
			size_t c = bytes - done > 1 << 20 ? 1 << 20 : bytes - done;
			ssize_t r = pread(fd, (char *)p + done, c, off + done);

			if (r <= 0) {
				errs++;
				break;
			}
			done += r;
		}
		t = now() - t;
		if (t > worst)
			worst = t;
		if (done < bytes)
			continue;
		hash(p, bytes / 8, h);
		if (!loops++) {
			memcpy(ref, h, sizeof(ref));
			continue;
		}
		if (memcmp(h, ref, sizeof(ref))) {
			hash(p, bytes / 8, h);
			if (memcmp(h, ref, sizeof(ref)))
				bad_xfer++;	/* buffer really holds wrong data */
			else
				bad_ram++;	/* same buffer, right on reread */
		}
	} while (now() < end);
	printf("{\"test\":\"sd\",\"offset\":%lld,\"bytes\":%zu,\"loops\":%lu,\"hash\":\"%016llx%016llx\",\"bad_stored\":%lu,"
	       "\"bad_reread\":%lu,\"io_errors\":%lu,\"worst_s\":%.3f}\n", (long long)off, bytes, loops,
	       (unsigned long long)ref[0], (unsigned long long)ref[1], bad_xfer, bad_ram, errs, worst);
	return bad_xfer || bad_ram || errs;
}

/* GLES 3 without headers: only what the test needs. */
static int gpu(double secs)
{
	void *egl = dlopen("libEGL.so.1", RTLD_NOW), *gl = dlopen("libGLESv2.so.2", RTLD_NOW);
	void *gbm = dlopen("libgbm.so.1", RTLD_NOW);
	int fd = open("/dev/dri/renderD128", O_RDWR);
#define E(r, n, ...) r (*n)(__VA_ARGS__) = dlsym(egl, #n)
#define G(r, n, ...) r (*n)(__VA_ARGS__) = dlsym(gl, #n)
	if (!egl || !gl || !gbm || fd < 0)
		return 2;
	void *(*gbm_create_device)(int) = dlsym(gbm, "gbm_create_device");
	E(void *, eglGetPlatformDisplay, unsigned, void *, const long *);
	E(unsigned, eglInitialize, void *, int *, int *);
	E(unsigned, eglBindAPI, unsigned);
	E(unsigned, eglChooseConfig, void *, const int *, void **, int, int *);
	E(void *, eglCreateContext, void *, void *, void *, const int *);
	E(unsigned, eglMakeCurrent, void *, void *, void *, void *);
	G(const char *, glGetString, unsigned);
	G(unsigned, glCreateShader, unsigned);
	G(void, glShaderSource, unsigned, int, const char *const *, const int *);
	G(void, glCompileShader, unsigned);
	G(unsigned, glCreateProgram, void);
	G(void, glAttachShader, unsigned, unsigned);
	G(void, glLinkProgram, unsigned);
	G(void, glGetProgramiv, unsigned, unsigned, int *);
	G(void, glUseProgram, unsigned);
	G(void, glGenTextures, int, unsigned *);
	G(void, glBindTexture, unsigned, unsigned);
	G(void, glTexImage2D, unsigned, int, int, int, int, int, unsigned, unsigned, const void *);
	G(void, glTexParameteri, unsigned, unsigned, int);
	G(void, glGenFramebuffers, int, unsigned *);
	G(void, glBindFramebuffer, unsigned, unsigned);
	G(void, glFramebufferTexture2D, unsigned, unsigned, unsigned, unsigned, int);
	G(unsigned, glCheckFramebufferStatus, unsigned);
	G(void, glViewport, int, int, int, int);
	G(void, glDrawArrays, unsigned, int, int);
	G(void, glReadPixels, int, int, int, int, unsigned, unsigned, void *);
	G(unsigned, glGetError, void);
	int cfg[] = {0x3033, 0, 0x3040, 0x40, 0x3038}, ctx[] = {0x3098, 3, 0x3038}, n = 0, ok = 0;
	void *c = 0, *d = eglGetPlatformDisplay(0x31D7, gbm_create_device(fd), 0), *x;
	const char *vs = "#version 300 es\nvoid main(){vec2 p=vec2(gl_VertexID&1,gl_VertexID>>1)*4.-1.;gl_Position=vec4(p,0,1);}";
	const char *fs = "#version 300 es\nprecision highp float;precision highp int;uniform highp usampler2D t;out uvec4 o;"
		"void main(){ivec2 p=ivec2(gl_FragCoord.xy);uvec4 v=uvec4(1);for(int i=0;i<3;i++){"
		"uvec4 q=texelFetch(t,(p+ivec2(int(v.x>>3u),int(v.y>>5u)+i*37))&1023,0);v=(v^q)*16777619u+uvec4(i);}"
		"o=(v>>8u)&255u;}";
	enum { W = 1024, H = 512 };
	static uint32_t tex[1024 * 1024], px[W * H], ref[W * H];
	unsigned sv, sf, pr, tx[2], fb;
	unsigned long frames = 0, bad = 0;
	double end;

	if (!d || !eglInitialize(d, 0, 0) || !eglBindAPI(0x30A0) || !eglChooseConfig(d, cfg, &c, 1, &n))
		return 2;
	x = eglCreateContext(d, n ? c : 0, 0, ctx);
	if (!x || !eglMakeCurrent(d, 0, 0, x))
		return 2;
	sv = glCreateShader(0x8B31); glShaderSource(sv, 1, &vs, 0); glCompileShader(sv);
	sf = glCreateShader(0x8B30); glShaderSource(sf, 1, &fs, 0); glCompileShader(sf);
	pr = glCreateProgram(); glAttachShader(pr, sv); glAttachShader(pr, sf); glLinkProgram(pr);
	glGetProgramiv(pr, 0x8B82, &ok);
	if (!ok)
		return 3;
	glUseProgram(pr);
	for (int i = 0; i < 1024 * 1024; i++)
		tex[i] = mix(i);
	/* The same integer arithmetic on the CPU, so frame 1 is checked too. */
	for (int y = 0; y < H; y++)
		for (int x0 = 0; x0 < W; x0++) {
			uint32_t v4[4] = {1, 1, 1, 1}, out = 0;

			for (int i = 0; i < 3; i++) {
				uint32_t q = tex[((y + (v4[1] >> 5) + i * 37) & 1023) * 1024 +
						 ((x0 + (v4[0] >> 3)) & 1023)];

				for (int k = 0; k < 4; k++)
					v4[k] = (v4[k] ^ (q >> (8 * k) & 255)) * 16777619u + i;
			}
			for (int k = 0; k < 4; k++)
				out |= (v4[k] >> 8 & 255) << (8 * k);
			ref[y * W + x0] = out;
		}
	glGenTextures(2, tx);
	for (int i = 1; i >= 0; i--) {		/* tx[1] target, tx[0] source stays bound */
		glBindTexture(0x0DE1, tx[i]);
		glTexImage2D(0x0DE1, 0, 0x8D7C, 1024, 1024, 0, 0x8D99, 0x1401, i ? 0 : tex);
		glTexParameteri(0x0DE1, 0x2801, 0x2600);
		glTexParameteri(0x0DE1, 0x2800, 0x2600);
	}
	glGenFramebuffers(1, &fb);
	glBindFramebuffer(0x8D40, fb);
	glFramebufferTexture2D(0x8D40, 0x8CE0, 0x0DE1, tx[1], 0);
	if (glCheckFramebufferStatus(0x8D40) != 0x8CD5)
		return 4;
	glViewport(0, 0, W, H);
	end = now() + secs;
	do {
		glDrawArrays(4, 0, 3);
		glReadPixels(0, 0, W, H, 0x8D99, 0x1401, px);
		if (glGetError())
			return 5;
		frames++;
		if (memcmp(ref, px, sizeof(ref)))
			bad++;
	} while (now() < end);
	printf("{\"test\":\"gpu\",\"renderer\":\"%s\",\"frames\":%lu,\"bad_frames\":%lu,\"distinct\":%d}\n",
	       glGetString(0x1F01), frames, bad, ref[0] != ref[W * H / 2 + 5]);
	return bad != 0;
}

int main(int c, char **v)
{
	if (c == 5 && !strcmp(v[1], "ram"))
		return ram(atol(v[2]), atof(v[3]), strtoull(v[4], 0, 0));
	if (c == 6 && !strcmp(v[1], "sd"))
		return sd(v[2], strtoll(v[3], 0, 0), strtoull(v[4], 0, 0), atof(v[5]));
	if (c == 3 && !strcmp(v[1], "gpu"))
		return gpu(atof(v[2]));
	fprintf(stderr, "usage: see integrity.c\n");
	return 2;
}
