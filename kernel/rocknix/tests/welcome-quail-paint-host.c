/* SPDX-License-Identifier: GPL-2.0-or-later */
/* X2: actual Welcome artwork; ordinary opaque and transparent run painting. */
#define main welcome_program_main
#include "../../../apps/welcome/welcome.c"
#undef main
#include <assert.h>

void quail_fixture_background(bool lazy);
void quail_fixture_spans(short *from, short *to, bool *rows, bool *changed);

static uint32_t expected[KIT_W * KIT_H];

static void reference(const uint32_t *runs, int count, int x, int y)
{
    /* The established decoder and actual shared kit image renderer. */
    static uint32_t pixels[QUAIL_SIZE * QUAIL_SIZE];
    int at = 0;
    for (int i = 0; i < count; i += 2)
        for (uint32_t n = 0; n < runs[i]; n++)
            pixels[at++] = runs[i + 1];
    assert(at == QUAIL_SIZE * QUAIL_SIZE);
    kit_image(x,y,QUAIL_SIZE,QUAIL_SIZE,pixels,QUAIL_SIZE,1);
}

int main(void)
{
    /* Original valid cross-row run also checks nonzero alpha semantics. */
    static const uint32_t crossing[] = {
        QUAIL_SIZE-4,0, 12,0x8042b089, QUAIL_SIZE*QUAIL_SIZE-QUAIL_SIZE-8,0
    };
    const struct { const uint32_t *runs; int count; } poses[] = {
        {quail_hello,COUNT(quail_hello)}, {quail_hello_talk,COUNT(quail_hello_talk)},
        {quail_excited,COUNT(quail_excited)}, {quail_excited_shut,COUNT(quail_excited_shut)},
        {crossing,COUNT(crossing)}
    };
    const int midx = (KIT_W-QUAIL_SIZE)/2, midy=(KIT_H-QUAIL_SIZE)/2;
    const int points[][2] = {
        {midx,midy}, {-60,midy}, {KIT_W-60,midy},
        {midx,-60}, {midx,KIT_H-60},
        {-QUAIL_SIZE,midy}, {KIT_W,midy},
        {midx,-QUAIL_SIZE}, {midx,KIT_H}
    };
    unsigned checks=0;
    for (unsigned lazy=0; lazy<2; lazy++)
        for (unsigned pose=0; pose<COUNT(poses); pose++)
            for (unsigned point=0; point<COUNT(points); point++) {
                short old_from[KIT_H],old_to[KIT_H],from[KIT_H],to[KIT_H];
                bool old_rows[KIT_H],rows[KIT_H],old_dirty,dirty;
                int x=points[point][0],y=points[point][1];
                quail_fixture_background(lazy);
                reference(poses[pose].runs,poses[pose].count,x,y);
                quail_fixture_spans(old_from,old_to,old_rows,&old_dirty);
                memcpy(expected,kit_canvas(),sizeof(expected));
                quail_fixture_background(lazy);
                bird(poses[pose].runs,poses[pose].count,x,y);
                quail_fixture_spans(from,to,rows,&dirty);
                assert(old_dirty==dirty);
                assert(!memcmp(old_from,from,sizeof(from)));
                assert(!memcmp(old_to,to,sizeof(to)));
                assert(!memcmp(old_rows,rows,sizeof(rows)));
                assert(!memcmp(expected,kit_canvas(),sizeof(expected)));
                checks++;
            }
    printf("PASS %u full raster, dirty spans and row-state comparisons at %dx%d\n",
           checks,KIT_W,KIT_H);
    return 0;
}
