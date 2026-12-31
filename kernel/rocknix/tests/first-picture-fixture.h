/* Test-only marker/capture helpers for existing ordinary app fixtures. */
#ifdef BIRD_FIRST_PICTURE
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include "guest-peak-rss.h"
static const char *first_picture_output;
#ifndef FIRST_PICTURE_EXISTING_MARKERS
__attribute__((noinline,used)) void measure_begin(void){__asm__ volatile("" ::: "memory");}
__attribute__((noinline,used)) void measure_end(void){__asm__ volatile("" ::: "memory");}
#endif
#ifdef KIT_FIRST_PICTURE_PIXELS
extern uint64_t kit_first_picture_pixels;
#endif
static void first_picture_begin(const char *output)
{
    first_picture_output=output;
#ifdef KIT_FIRST_PICTURE_PIXELS
    kit_first_picture_pixels=0;
#endif
    measure_begin();
}
static void first_picture_capture(void)
{
    guest_peak_rss();
#ifdef KIT_FIRST_PICTURE_PIXELS
    printf("pixels=%llu\n",(unsigned long long)kit_first_picture_pixels);
#endif
    FILE *out=fopen(first_picture_output,"wb");assert(out);
    assert(fwrite(kit_canvas(),4,(size_t)KIT_W*KIT_H,out)==(size_t)KIT_W*KIT_H);
    assert(!fclose(out));
}
#endif
