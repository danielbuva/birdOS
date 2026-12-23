/* Actual pinned adapted dispatch function, authored resource descriptors.
 * Mock calls verify fallback, order and arguments, not GPU pixels. */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
enum pipe_format {PIPE_FORMAT_R32G32B32A32_FLOAT,PIPE_FORMAT_R8G8B8A8_SNORM,PIPE_FORMAT_R8G8_SNORM,PIPE_FORMAT_R8G8B8A8_UNORM,PIPE_FORMAT_B8G8R8A8_UNORM,PIPE_FORMAT_RGBA8_SRGB,PIPE_FORMAT_ASTC,PIPE_FORMAT_R8_UNORM};
enum target {PIPE_BUFFER,PIPE_TEXTURE_2D,PIPE_TEXTURE_2D_ARRAY};
enum { PAN_BO_SHARED=16, PAN_BIND_SHARED_MASK=7, PAN_RENDER_BLIT=7 };
struct pipe_context { unsigned id; };
struct pipe_resource { enum target target;enum pipe_format format;unsigned bind,nr_samples;};
struct pipe_box { int x,y,z,width,height,depth; };
struct panfrost_bo {unsigned flags;};
struct panfrost_resource {struct pipe_resource base;struct {struct {struct panfrost_bo *bo;}data;}image;bool modifier_constant;};
struct panfrost_context {struct pipe_context base;void*blitter;};
static struct panfrost_context ctx;
static struct panfrost_resource d,s;
static struct panfrost_bo dbo,sbo;
static struct pipe_box box;
static bool support;
static char calls[16];static unsigned n;
static void emit(char c){assert(n+1<sizeof calls);calls[n++]=c;calls[n]=0;}
static struct panfrost_context *pan_context(struct pipe_context*p){assert(p==&ctx.base);return &ctx;}
static struct panfrost_resource *pan_resource(struct pipe_resource*p){return (struct panfrost_resource*)p;}
static enum pipe_format util_format_linear(enum pipe_format f){return f;}
static bool util_blitter_is_copy_supported(void*b,const struct pipe_resource*dst,const struct pipe_resource*src){
    assert(b==ctx.blitter&&dst==&d.base&&src==&s.base);emit('C');return support;
}
static void pan_legalize_afbc_format(struct panfrost_context*c,struct panfrost_resource*r,enum pipe_format f,bool write,bool discard){
    assert(c==&ctx&&r==(write?&d:&s)&&f==r->base.format&&!discard);emit(write?'D':'S');
}
static void panfrost_blitter_save(struct panfrost_context*c,unsigned op){assert(c==&ctx&&op==PAN_RENDER_BLIT);emit('B');}
static struct pipe_resource *expected_src;
static void args(struct pipe_resource*dst,unsigned dl,unsigned dx,unsigned dy,unsigned dz,struct pipe_resource*src,unsigned sl,const struct pipe_box*b){
    assert(dst==&d.base&&dl==2&&dx==3&&dy==4&&dz==0&&src==expected_src&&sl==1&&b==&box);
}
static void util_blitter_copy_texture(void*blitter,struct pipe_resource*dst,unsigned dl,unsigned dx,unsigned dy,unsigned dz,struct pipe_resource*src,unsigned sl,const struct pipe_box*b){
    assert(blitter==ctx.blitter);args(dst,dl,dx,dy,dz,src,sl,b);emit('G');
}
static void util_resource_copy_region(struct pipe_context*p,struct pipe_resource*dst,unsigned dl,unsigned dx,unsigned dy,unsigned dz,struct pipe_resource*src,unsigned sl,const struct pipe_box*b){
    assert(p==&ctx.base);args(dst,dl,dx,dy,dz,src,sl,b);emit('F');
}
#include "copy-function.inc"
static void init(void){
    dbo=(struct panfrost_bo){0};sbo=(struct panfrost_bo){0};
    d=(struct panfrost_resource){.base={PIPE_TEXTURE_2D,PIPE_FORMAT_R8G8B8A8_UNORM,0,1},.image.data.bo=&dbo};
    s=d;s.image.data.bo=&sbo;box=(struct pipe_box){1,2,0,7,9,1};
    support=true;expected_src=&s.base;
    n=0;calls[0]=0;
}
static unsigned cases,gpu,cpu;
static void check(const char *name,const char*expected){
    panfrost_resource_copy_region(&ctx.base,&d.base,2,3,4,0,expected_src,1,&box);
    if(strcmp(calls,expected)){fprintf(stderr,"%s actual %s expected %s\n",name,calls,expected);assert(false);}
    ++cases;if(strchr(calls,'G'))++gpu;else ++cpu;
}
int main(void){
    init();check("RGBA8","CDSBG");
    init();d.base.format=s.base.format=PIPE_FORMAT_B8G8R8A8_UNORM;check("BGRA8","CDSBG");
    init();support=false;check("unsupported by actual blitter capability","CF");
    init();expected_src=&d.base;check("same resource","F");
    init();s.image.data.bo=d.image.data.bo;check("same underlying BO","F");
    init();sbo.flags=PAN_BO_SHARED;check("shared source","F");
    init();dbo.flags=PAN_BO_SHARED;check("shared destination","F");
    init();s.base.bind=1;check("shared/display source bind","F");
    init();d.base.bind=2;check("shared/display destination bind","F");
    init();s.modifier_constant=true;check("fixed source layout","F");
    init();d.modifier_constant=true;check("fixed destination layout","F");
    init();s.base.target=d.base.target=PIPE_BUFFER;check("buffer","F");
    init();s.base.target=d.base.target=PIPE_TEXTURE_2D_ARRAY;check("array","F");
    init();s.base.nr_samples=d.base.nr_samples=4;check("multisample","F");
    init();box.depth=2;check("multi layer","F");
    init();box.width=0;check("zero width","F");
    init();box.height=-1;check("negative height","F");
    init();s.base.format=PIPE_FORMAT_B8G8R8A8_UNORM;check("mixed channel order","F");
    init();d.base.format=s.base.format=PIPE_FORMAT_RGBA8_SRGB;check("sRGB","F");
    init();d.base.format=s.base.format=PIPE_FORMAT_ASTC;check("compressed","F");
    init();d.base.format=s.base.format=PIPE_FORMAT_R8_UNORM;check("outside first cohort","F");
    for(int f=PIPE_FORMAT_R32G32B32A32_FLOAT;f<=PIPE_FORMAT_R8G8_SNORM;f++){
        init();d.base.format=s.base.format=f;check("upstream omitted format","F");
        init();d.base.format=f;check("mixed omitted destination","F");
        init();s.base.format=f;check("mixed omitted source","F");
    }
    printf("GPU_COPY_ROUTE_OK cases=%u gpu=%u fallback=%u (mock blitter; no GPU)\n",cases,gpu,cpu);
}
