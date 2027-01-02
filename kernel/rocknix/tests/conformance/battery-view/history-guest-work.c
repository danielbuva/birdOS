#define NO_COUNT
#define REPORT_ONLY
#define main fixture_main
#include "kernel/rocknix/tests/battery-title-work-host.c"
#undef main
__attribute__((noinline,used)) void measure_begin(void) {__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void) {__asm__ volatile("" ::: "memory");}
int main(int argc,char **argv) {
    (void)argc;(void)argv;
    measure_begin();
    run_gaps();
    measure_end();
    return 0;
}
