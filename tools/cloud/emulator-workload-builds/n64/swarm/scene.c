/* SPDX-License-Identifier: GPL-2.0-or-later */
/* birdOS original, silent, deterministic procedural scene. */
#include <stdint.h>
#include <stddef.h>

enum { AGENTS=96, GATES=16, LIMIT=40*256, SPEED=52 };
typedef struct { int32_t x,z,vx,vz; uint32_t target; } Agent;
typedef struct { Agent a[AGENTS]; uint32_t seed, tick, hits, goals; } World;
static uint32_t random_u32(World *w) {
    uint32_t x=w->seed;
    x^=x<<13; x^=x>>17; x^=x<<5;
    return w->seed=x;
}
static int32_t clamp(int32_t x,int32_t n) {
    return x>n?n:x< -n? -n:x;
}
static int32_t sign(int32_t x) { return (x>0)-(x<0); }
static void gate(const World *w, unsigned i, int32_t *x, int32_t *z) {
    unsigned side=i/4, pos=i%4;
    int32_t p=(int32_t)pos*18*256-27*256;
    int32_t sweep=(int32_t)((w->tick/90)%8);
    sweep=(sweep<4?sweep:8-sweep)*128;
    switch(side) {
    case 0: *x=p; *z=-32*256+sweep; break;
    case 1: *x=32*256-sweep; *z=p; break;
    case 2: *x=-p; *z=32*256-sweep; break;
    default: *x=-32*256+sweep; *z=-p; break;
    }
}
static void init(World *w) {
    *w=(World){.seed=0x6b3f032du};
    for(unsigned i=0;i<AGENTS;i++){
        Agent *a=&w->a[i];
        a->x=(int32_t)(random_u32(w)%18001u)-9000;
        a->z=(int32_t)(random_u32(w)%18001u)-9000;
        a->vx=(int32_t)(random_u32(w)%65u)-32;
        a->vz=(int32_t)(random_u32(w)%65u)-32;
        a->target=random_u32(w)%GATES;
    }
}
static void step(World *w) {
    for(unsigned i=0;i<AGENTS;i++) {
        Agent *a=&w->a[i];
        int32_t x,z; gate(w,a->target,&x,&z);
        int32_t dx=x-a->x, dz=z-a->z;
        if(dx*dx+dz*dz<768*768) {
            w->goals++;
            a->target=(a->target+1u+(i&1u))%GATES;
            gate(w,a->target,&x,&z); dx=x-a->x; dz=z-a->z;
        }
        a->vx=clamp(a->vx+sign(dx)*4,SPEED);
        a->vz=clamp(a->vz+sign(dz)*4,SPEED);
    }
    for(unsigned i=0;i<AGENTS;i++) for(unsigned j=i+1;j<AGENTS;j++) {
        Agent *a=&w->a[i], *b=&w->a[j];
        int32_t dx=a->x-b->x, dz=a->z-b->z;
        if(dx*dx+dz*dz<512*512) {
            int32_t sx=dx?sign(dx):((i&1u)?1:-1);
            int32_t sz=dz?sign(dz):((j&1u)?1:-1);
            a->vx=clamp(a->vx+sx*7,SPEED);
            b->vx=clamp(b->vx-sx*7,SPEED);
            a->vz=clamp(a->vz+sz*7,SPEED);
            b->vz=clamp(b->vz-sz*7,SPEED);
            w->hits++;
        }
    }
    for(unsigned i=0;i<AGENTS;i++) {
        Agent *a=&w->a[i];
        a->x+=a->vx; a->z+=a->vz;
        if(a->x>LIMIT || a->x< -LIMIT){ a->x=clamp(a->x,LIMIT); a->vx=-a->vx; }
        if(a->z>LIMIT || a->z< -LIMIT){ a->z=clamp(a->z,LIMIT); a->vz=-a->vz; }
    }
    w->tick++;
}
#ifdef HOST_TEST
#include <stdio.h>
#include <inttypes.h>
static uint64_t mix(uint64_t h,uint32_t v){ return (h^v)*UINT64_C(1099511628211); }
int main(void){
    World w; init(&w); uint64_t h=UINT64_C(1469598103934665603);
    for(unsigned t=0;t<4200;t++) {
        step(&w);
        for(unsigned i=0;i<AGENTS;i++){
            Agent *a=&w.a[i];
            if(a->x>LIMIT||a->x< -LIMIT||a->z>LIMIT||a->z< -LIMIT ||
               a->vx>SPEED||a->vx< -SPEED||a->vz>SPEED||a->vz< -SPEED||a->target>=GATES) return 1;
            h=mix(h,(uint32_t)a->x); h=mix(h,(uint32_t)a->z);
            h=mix(h,(uint32_t)a->vx); h=mix(h,(uint32_t)a->vz); h=mix(h,a->target);
        }
        h=mix(h,w.goals); h=mix(h,w.hits);
    }
    printf("ticks=%"PRIu32" agents=%d gates=%d goals=%"PRIu32" collisions=%"PRIu32" hash=%016"PRIx64"\n",
           w.tick,AGENTS,GATES,w.goals,w.hits,h);
    return !(w.goals && w.hits);
}
#else
#include <libdragon.h>
#include <math.h>
typedef struct { float x,y,z; } Vec;
static float cam_s,cam_c;
static void project(Vec v,float color[3],float out[7]){
    float x=v.x*cam_c-v.z*cam_s, z=v.x*cam_s+v.z*cam_c+110.0f;
    float y=v.y-46.0f, vz=z*0.91f-y*0.4146f, vy=y*0.91f+z*0.4146f;
    out[0]=160.0f+x*185.0f/vz; out[1]=120.0f-vy*185.0f/vz;
    out[2]=(vz-20.0f)/220.0f;
    out[3]=color[0]; out[4]=color[1]; out[5]=color[2]; out[6]=1.0f;
}
static void tri(Vec a,Vec b,Vec c,float r,float g,float bl) {
    float col[3]={r,g,bl}, av[7],bv[7],cv[7];
    project(a,col,av); project(b,col,bv); project(c,col,cv);
    rdpq_triangle(&TRIFMT_ZBUF_SHADE,av,bv,cv);
}
static void box(float x,float y,float z,float sx,float sy,float sz,float angle,float r,float g,float b) {
    static const uint8_t faces[12][3]={{0,2,1},{0,3,2},{4,5,6},{4,6,7},
       {0,1,5},{0,5,4},{1,2,6},{1,6,5},{2,3,7},{2,7,6},{3,0,4},{3,4,7}};
    static const int8_t coords[8][3]={{-1,-1,-1},{1,-1,-1},{1,1,-1},{-1,1,-1},
       {-1,-1,1},{1,-1,1},{1,1,1},{-1,1,1}};
    static const float shade[6]={0.75f,0.95f,0.55f,0.85f,1.0f,0.65f};
    Vec v[8]; float s=sinf(angle),c=cosf(angle);
    for(unsigned i=0;i<8;i++){
        float a=coords[i][0]*sx, d=coords[i][2]*sz;
        v[i]=(Vec){x+a*c-d*s,y+coords[i][1]*sy,z+a*s+d*c};
    }
    for(unsigned i=0;i<12;i++){
        float f=shade[i/2]; const uint8_t *j=faces[i];
        tri(v[j[0]],v[j[1]],v[j[2]],r*f,g*f,b*f);
    }
}
int main(void) {
    display_init(RESOLUTION_320x240,DEPTH_16_BPP,2,GAMMA_NONE,FILTERS_DISABLED);
    rdpq_init();
    surface_t depth=surface_alloc(FMT_RGBA16,320,240);
    World w; init(&w);
    for(;;) {
        step(&w);
        float angle=(float)(w.tick%720u)*0.00872664626f;
        cam_s=sinf(angle); cam_c=cosf(angle);
        rdpq_attach(display_get(),&depth);
        rdpq_clear(RGBA32(14,21,35,255)); rdpq_clear_z(ZBUF_MAX);
        rdpq_set_mode_standard();
        rdpq_mode_combiner(RDPQ_COMBINER_SHADE);
        rdpq_mode_zbuf(true,true);
        for(int i=0;i<8;i++) for(int j=0;j<8;j++){
            float x=-40.0f+i*10.0f,z=-40.0f+j*10.0f;
            float q=((i+j)&1)?0.20f:0.29f;
            tri((Vec){x,0,z},(Vec){x+10,0,z},(Vec){x+10,0,z+10},q,q*1.2f,q*1.4f);
            tri((Vec){x,0,z},(Vec){x+10,0,z+10},(Vec){x,0,z+10},q,q*1.2f,q*1.4f);
        }
        for(unsigned i=0;i<GATES;i++){
            int32_t x,z; gate(&w,i,&x,&z);
            box(x/256.0f,2.0f,z/256.0f,0.7f,2.0f,0.7f,angle,0.85f,0.53f,0.12f);
        }
        for(unsigned i=0;i<AGENTS;i++){
            Agent *a=&w.a[i];
            float yaw=(float)((w.tick*(1u+(i%5u))+i*13u)%360u)*0.01745329252f;
            float red=(i&1u)?0.24f:0.95f, blue=(i&1u)?0.91f:0.32f;
            float green=0.37f+0.1f*(float)(a->target%5u);
            box(a->x/256.0f,1.15f,a->z/256.0f,1.35f,0.9f,1.1f,yaw,red,green,blue);
        }
        rdpq_detach_show();
    }
}
#endif
