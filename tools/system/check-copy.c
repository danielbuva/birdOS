/* check-copy ROUNDS: the changed copies against the old ones, for check-copy.sh. Any length and alignment,
 * often up to the last byte before memory nobody may touch. Copies from and to a program also with a
 * page missing on the way. */
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <ucontext.h>
#include <unistd.h>
#define PAGE 4096
#define SIZE (6 * PAGE)

typedef void *copy(void *to, const void *from, size_t size);
typedef unsigned long user_copy(void *to, const void *from, size_t size);
#define FORMS(who) \
	copy memcpy_##who, memmove_##who; \
	user_copy __arch_copy_to_user_##who, __arch_copy_from_user_##who; \
	void __pi_copy_page_##who(void *, const void *), __pi_clear_page_##who(void *);
FORMS(old) FORMS(new) FORMS(read)
#ifdef LIBC
#define C(name) name
#else
#define C(name) 0
#endif
#define FORM(who) { C(memcpy_##who), C(memmove_##who), __arch_copy_to_user_##who, __arch_copy_from_user_##who, \
	__pi_copy_page_##who, __pi_clear_page_##who }
static const struct form {
	copy *memcpy, *memmove;
	user_copy *to_user, *from_user;
	void (*page)(void *, const void *), (*clear)(void *);
} old = FORM(old), forms[] = { FORM(new), FORM(read) };

/* What the kernel does at a fault in a user copy: go on where its table says. */
struct extable { int insn, fixup; short type, data; };
extern const struct extable __start___ex_table[], __stop___ex_table[];
static long faults;

static void fault(int number, siginfo_t *info, void *context)
{
	static const char text[] = "check-copy: touched memory outside the copy\n";
	ucontext_t *at = context;
	(void)number, (void)info;
	for (const struct extable *e = __start___ex_table; e < __stop___ex_table; e++)
		if ((uintptr_t)&e->insn + e->insn == at->uc_mcontext.pc) {
			at->uc_mcontext.pc = (uintptr_t)&e->fixup + e->fixup;
			faults++;
			return;
		}
	if (write(2, text, sizeof text - 1) < 0) _exit(2);
	_exit(1);
}

static char *room(void)
{
	char *p = mmap(0, SIZE + 2 * PAGE, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
	if (p == MAP_FAILED || mprotect(p + PAGE, SIZE, PROT_READ | PROT_WRITE)) exit(2);
	return p + PAGE;
}

static void open_page(char *page, int how)
{
	if (mprotect(page, PAGE, how)) exit(2);
}

static uint64_t seed = 88172645463325252ull;
static uint64_t any(uint64_t n)
{
	seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17;
	return seed % n;
}

int main(int argc, char **argv)
{
	struct sigaction action = { .sa_sigaction = fault, .sa_flags = SA_SIGINFO | SA_NODEFER };
	char *a = room(), *b = room(), *from = room();
	long rounds = argc > 1 ? atol(argv[1]) : 100000;

	sigaction(SIGSEGV, &action, 0);
	for (int i = 0; i < SIZE; i++) from[i] = any(256);
	for (long round = 0; round < rounds; round++) {
		const struct form *new = &forms[any(2)];
		size_t n = any(4) ? any(any(2) ? 700 : 9000) : any(SIZE);
		size_t s = any(3) ? any(SIZE - n + 1) : SIZE - n, d = any(3) ? any(SIZE - n + 1) : SIZE - n;
		unsigned long left = 0, left_old = 0;
		const char *what;
		int test = any(5);

		if (!any(8)) s &= ~63ul, d &= ~63ul;
		if (!old.memcpy && test < 2) test += 2;
		memset(a, round & 255, SIZE);
		memset(b, round & 255, SIZE);
		if (test == 0) {
			what = "memcpy";
			left = new->memcpy(b + d, from + s, n) != b + d;
			old.memcpy(a + d, from + s, n);
		} else if (test == 1) {
			what = "memmove";
			memcpy(a, from, SIZE);
			memcpy(b, from, SIZE);
			left = new->memmove(b + d, b + s, n) != b + d;
			old.memmove(a + d, a + s, n);
		} else if (test < 4) {
			/* A prefetch may name a missing page, a read may not. */
			long hole = new == &forms[0] && any(2) ? (long)any(SIZE / PAGE) * PAGE : -1;
			char *program[2] = { test == 2 ? a : from, test == 2 ? b : from };
			what = test == 2 ? "to a program" : "from a program";
			if (hole >= 0) for (int i = 0; i < 2; i++) open_page(program[i] + hole, PROT_NONE);
			left_old = (test == 2 ? old.to_user : old.from_user)(a + d, from + s, n);
			left = (test == 2 ? new->to_user : new->from_user)(b + d, from + s, n);
			if (hole >= 0) for (int i = 0; i < 2; i++) open_page(program[i] + hole, PROT_READ | PROT_WRITE);
			if (left > n || memcmp(b + d, from + s, n - left)) left_old = left + 1;
		} else {
			what = "a page";
			n = PAGE; s = any(6) * PAGE; d = any(6) * PAGE;
			old.page(a + d, from + s);
			new->page(b + d, from + s);
			left = memcmp(b + d, from + s, PAGE) || memcmp(a, b, SIZE);
			old.clear(a + d);
			new->clear(b + d);
		}
		if (left != left_old || memcmp(a, b, SIZE)) {
			fprintf(stderr, "check-copy: %s differs, %zu bytes from %zu to %zu, left %lu and %lu\n", what, n, s, d, left_old, left);
			return 1;
		}
	}
	printf("copies: %ld the same%s, %ld with a page missing\n", rounds, old.memcpy ? "" : " (Linux's only)", faults / 2);
	return 0;
}
