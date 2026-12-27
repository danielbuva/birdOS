/* SPDX-License-Identifier: GPL-2.0-or-later */
/* birdOS original procedural swarm. GTE face submission and double-buffer
 * approach adapted from ps1-bare-metal example 08:
 * Copyright (C) 2023-2026 spicyjpeg (MIT).
 *
 * Permission is hereby granted, free of charge, to any person obtaining
 * a copy of this software and associated documentation files (the
 * "Software"), to deal in the Software without restriction, including
 * without limitation the rights to use, copy, modify, merge, publish,
 * distribute, sublicense, and/or sell copies of the Software, and to
 * permit persons to whom the Software is furnished to do so, subject to
 * the following conditions:
 *
 * The above copyright notice and this permission notice shall be included
 * in all copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
 * EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
 * MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
 * IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY
 * CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT,
 * TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE
 * SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
 */
#include <stdint.h>
#include "common/gpu.h"
#include "common/trig.h"
#include "ps1/cop0.h"
#include "ps1/gte.h"
#include "world.h"

enum { W=320, H=240, FIX=4096, PITCH_S=2240, PITCH_C=3430,
       FLOOR_TILES=64, BOX_FACES=6 };
/* Six words per possible quad, plus fill and viewport packets.
 * Account for every face even if rounding prevents back-face culling. */
_Static_assert((AGENTS*BOX_FACES+GATES+FLOOR_TILES)*6+9
               < GPU_CHAIN_BUFFER_SIZE,"packet buffer capacity");

static OrderedGP0Allocator alloc;
static World world;

static int mul(int a,int b) { return (a*b)/FIX; }

static void matrix(int angle) {
    int c=icos(angle), s=isin(angle);
    gte_setRotationMatrix(c,0,-s,
        -mul(PITCH_S,s),PITCH_C,-mul(PITCH_S,c),
        mul(PITCH_C,s),PITCH_S,mul(PITCH_C,c));
}
static void position(int x,int y,int z,int camera) {
    int c=icos(camera),s=isin(camera);
    int lat=mul(x,c)-mul(z,s),fwd=mul(x,s)+mul(z,c);
    gte_setControlReg(GTE_TRX,lat);
    gte_setControlReg(GTE_TRY,12+mul(y,PITCH_C)-mul(fwd,PITCH_S));
    gte_setControlReg(GTE_TRZ,1350+mul(y,PITCH_S)+mul(fwd,PITCH_C));
}
static void quad(const GTEVector16 *v0,const GTEVector16 *v1,
                 const GTEVector16 *v2,const GTEVector16 *v3,
                 uint32_t color,int cull) {
    gte_loadV0(v0); gte_loadV1(v1); gte_loadV2(v2);
    gte_command(GTE_CMD_RTPT|GTE_SF);
    gte_command(GTE_CMD_NCLIP);
    if(cull && (int32_t)gte_getDataReg(GTE_MAC0)<=0) return;
    uint32_t xy0=gte_getDataReg(GTE_SXY0);
    gte_loadV0(v3); gte_command(GTE_CMD_RTPS|GTE_SF);
    gte_command(GTE_CMD_AVSZ4);
    unsigned z=gte_getDataReg(GTE_OTZ);
    if(z>=GPU_ORDERING_TABLE_SIZE-1) return;
    uint32_t *p=allocateOrderedGP0Packet(&alloc,z,5);
    p[0]=color|gp0_shadedQuad(false,false,false);
    p[1]=xy0;
    gte_storeDataReg(GTE_SXY0,p+2);
    gte_storeDataReg(GTE_SXY1,p+3);
    gte_storeDataReg(GTE_SXY2,p+4);
}
static const GTEVector16 vertices[]={
    {.x=-24,.y=-22,.z=-18},{.x=24,.y=-22,.z=-18},
    {.x=-24,.y=22,.z=-18},{.x=24,.y=22,.z=-18},
    {.x=-24,.y=-22,.z=18},{.x=24,.y=-22,.z=18},
    {.x=-24,.y=22,.z=18},{.x=24,.y=22,.z=18}
};
static const uint8_t faces[6][4]={
    {0,1,2,3},{6,7,4,5},{4,5,0,1},
    {7,6,3,2},{6,4,2,0},{5,7,1,3}
};
static const unsigned shades[]={5,7,8,4,6,7};
static void box(const Agent *a,unsigned i,int camera) {
    int spin=(int)((world.tick*(3u+i%5u)+i*79u)&4095u);
    matrix(camera+spin);
    position(a->x/16,-23,a->z/16,camera);
    unsigned r=(i&1)?54:245, b=(i&1)?239:64, g=94+22*(a->target%5u);
    for(unsigned f=0;f<6;f++) {
        const uint8_t *p=faces[f]; unsigned k=shades[f];
        quad(vertices+p[0],vertices+p[1],vertices+p[2],vertices+p[3],
             gp0_rgb(r*k/8,g*k/8,b*k/8),1);
    }
}
static void ground(int x,int z,int half,int y,uint32_t color,int camera) {
    GTEVector16 v[4]={
        {.x=-half,.y=0,.z=-half},{.x=half,.y=0,.z=-half},
        {.x=-half,.y=0,.z=half},{.x=half,.y=0,.z=half}
    };
    matrix(camera); position(x,y,z,camera);
    quad(v,v+1,v+2,v+3,color,0);
}
int main(void) {
    setupGPU(getCurrentVideoMode(),GP1_HRES_320,GP1_VRES_256,W,H);
    cop0_setReg(COP0_STATUS,cop0_getReg(COP0_STATUS)|COP0_STATUS_CU2);
    gte_setControlReg(GTE_OFX,W<<15);
    gte_setControlReg(GTE_OFY,H<<15);
    gte_setControlReg(GTE_H,230);
    gte_setControlReg(GTE_ZSF4,GPU_ORDERING_TABLE_SIZE/4);
    initOrderedGP0Allocator(&alloc);
    init(&world);
    for (;;) {
        step(&world);
        int camera=(int)((world.tick*3u)&4095u);
        for(int i=0;i<8;i++) for(int j=0;j<8;j++) {
            int q=((i+j)&1)?44:60;
            ground((i*160)-560,(j*160)-560,80,0,
                   gp0_rgb(q,q+12,q+24),camera);
        }
        for(unsigned i=0;i<GATES;i++) {
            int32_t x,z;
            gate(&world,i,&x,&z);
            ground(x/16,z/16,25,-2,gp0_rgb(255,175,40),camera);
        }
        for(unsigned i=0;i<AGENTS;i++) box(&world.a[i],i,camera);

        int back=(world.tick&1)?W:0, front=(world.tick&1)?0:W;
        uint32_t *p=allocateOrderedGP0Packet(&alloc,GPU_ORDERING_TABLE_SIZE-1,3);
        p[0]=gp0_rgb(14,21,35)|gp0_vramFill(); p[1]=gp0_xy(back,0);
        p[2]=gp0_xy(W,H);
        p=allocateOrderedGP0Packet(&alloc,GPU_ORDERING_TABLE_SIZE-1,4);
        p[0]=gp0_setPage(0,true,false); p[1]=gp0_fbOffset1(back,0);
        p[2]=gp0_fbOffset2(back+W-1,H-1); p[3]=gp0_fbOrigin(back,0);
        waitForGPUDMADone(); waitForVSync(); GPU_GP1=gp1_fbOffset(front,0);
        submitOrderedGP0Chain(&alloc);
    }
}
