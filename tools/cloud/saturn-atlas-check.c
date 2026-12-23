/* Isolated oracle of the exact pinned texture-manager functions; not a game. */
#define HAVE_LIBGL 1
#define _OGLES3_ 1
#define HAVE_STDINT_H 1
#include "ygl.h"
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include <stdint.h>
#include <string.h>
#define NUM_TEXTURE_BUFFER 1
#define YGLDEBUG(...) ((void)0)
u32 *YglGetColorRamPointer(void) { return NULL; }
void Vdp2RgbTextureSync(void) { }
#include "atlas-functions.inc"

static void check_gl(void) { assert(glGetError() == GL_NO_ERROR); }
static uint32_t pixel(unsigned g, unsigned x, unsigned y) {
    return 0xff000000u | (((g*17+x*7+y*3)&255u)<<16) |
        (((g*29+x*11+y*5)&255u)<<8) | ((g*41+x*13+y*19)&255u);
}
static void fill(YglTextureManager *tm, unsigned generation, unsigned from_y) {
    assert(tm->texture);
    for(unsigned y=from_y;y<tm->height;y++) for(unsigned x=0;x<tm->width;x++)
        tm->texture[y*tm->width+x]=pixel(generation,x,y);
    tm->yMax=tm->height;
}
static void current_pixels(YglTextureManager *tm, uint32_t *out, unsigned w, unsigned h) {
    GLuint fb; glGenFramebuffers(1,&fb); glBindFramebuffer(GL_FRAMEBUFFER,fb);
    glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,tm->textureID_in[tm->current],0);
    assert(glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE);
    glReadPixels(0,0,w,h,GL_RGBA,GL_UNSIGNED_BYTE,out); check_gl();
    glBindFramebuffer(GL_FRAMEBUFFER,0); glDeleteFramebuffers(1,&fb);
}
static GLuint shader(GLenum type,const char *code) {
    GLuint s=glCreateShader(type); glShaderSource(s,1,&code,NULL); glCompileShader(s);
    GLint ok; glGetShaderiv(s,GL_COMPILE_STATUS,&ok);
    if(!ok) { char log[2048]; glGetShaderInfoLog(s,sizeof(log),NULL,log); fprintf(stderr,"%s\n",log); abort(); }
    return s;
}
static void batch(YglTextureManager *tm) {
    enum {W=8,H=8,N=10}; uint32_t out[W*H*N];
    GLuint target,fb,vao; glGenTextures(1,&target); glBindTexture(GL_TEXTURE_2D,target);
    glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,W,H*N,0,GL_RGBA,GL_UNSIGNED_BYTE,NULL);
    glGenFramebuffers(1,&fb); glBindFramebuffer(GL_FRAMEBUFFER,fb);
    glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,target,0);
    assert(glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE);
    GLuint v=shader(GL_VERTEX_SHADER,"#version 300 es\nout vec2 uv; void main(){vec2 p=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2)); uv=p; gl_Position=vec4(p*2.0-1.0,0,1);}");
    GLuint f=shader(GL_FRAGMENT_SHADER,"#version 300 es\nprecision highp float; in vec2 uv; uniform sampler2D tex; out vec4 color; void main(){color=texture(tex,uv);}");
    GLuint program=glCreateProgram(); glAttachShader(program,v); glAttachShader(program,f); glLinkProgram(program);
    GLint ok; glGetProgramiv(program,GL_LINK_STATUS,&ok); assert(ok); glUseProgram(program);
    glUniform1i(glGetUniformLocation(program,"tex"),0); glGenVertexArrays(1,&vao); glBindVertexArray(vao);
    for(unsigned g=0;g<N;g++) {
        YglTmPull(tm,0); fill(tm,g+16,0); YglTmPush(tm); check_gl();
        glBindFramebuffer(GL_FRAMEBUFFER,fb); glViewport(0,g*H,W,H);
        glBindTexture(GL_TEXTURE_2D,tm->textureID_in[tm->current]); glDrawArrays(GL_TRIANGLES,0,3);
        check_gl();
    }
    /* Only one readback after multiple ring wraps, no per-upload fence. */
    glReadPixels(0,0,W,H*N,GL_RGBA,GL_UNSIGNED_BYTE,out); check_gl();
    for(unsigned g=0;g<N;g++) for(unsigned y=0;y<H;y++) for(unsigned x=0;x<W;x++)
        assert(out[(g*H+y)*W+x]==pixel(g+16,x,y));
    glUseProgram(0); glBindVertexArray(0); glDeleteVertexArrays(1,&vao); glDeleteProgram(program); glDeleteShader(v); glDeleteShader(f);
    glBindFramebuffer(GL_FRAMEBUFFER,0); glDeleteFramebuffers(1,&fb); glDeleteTextures(1,&target);
}
int main(void) {
    EGLDisplay display=eglGetDisplay(EGL_DEFAULT_DISPLAY); EGLint major,minor;
    if(display==EGL_NO_DISPLAY||!eglInitialize(display,&major,&minor)) { fprintf(stderr,"no EGL software display\n"); return 77; }
    assert(eglBindAPI(EGL_OPENGL_ES_API)); EGLConfig cfg; EGLint n;
    EGLint attrs[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES3_BIT,EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_ALPHA_SIZE,8,EGL_NONE};
    assert(eglChooseConfig(display,attrs,&cfg,1,&n)&&n==1);
    EGLint ps[]={EGL_WIDTH,16,EGL_HEIGHT,16,EGL_NONE}; EGLSurface surf=eglCreatePbufferSurface(display,cfg,ps);
    EGLint ctxa[]={EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE}; EGLContext ctx=eglCreateContext(display,cfg,EGL_NO_CONTEXT,ctxa);
    assert(surf!=EGL_NO_SURFACE&&ctx!=EGL_NO_CONTEXT&&eglMakeCurrent(display,surf,surf,ctx));
    printf("GL renderer: %s\n",glGetString(GL_RENDERER)); glPixelStorei(GL_UNPACK_ALIGNMENT,1);
    YglTextureManager *tm=YglTMInit(8,8); uint32_t out[16*16]; fill(tm,1,0); YglTmPush(tm); current_pixels(tm,out,8,8);
    for(unsigned y=0;y<8;y++) for(unsigned x=0;x<8;x++) assert(out[y*8+x]==pixel(1,x,y));
    int index=tm->current; YglTmPush(tm); assert(tm->current==index); check_gl();
    YglTmPull(tm,1); tm->texture[3]=pixel(2,3,0); YglTmPush(tm); current_pixels(tm,out,8,8);
    for(unsigned y=0;y<8;y++) for(unsigned x=0;x<8;x++) assert(out[y*8+x]==pixel(y==0&&x==3?2:1,x,y));
    YglTmPull(tm,0); fill(tm,3,0); YglTmPush(tm); current_pixels(tm,out,8,8);
    for(unsigned y=0;y<8;y++) for(unsigned x=0;x<8;x++) assert(out[y*8+x]==pixel(3,x,y));
    batch(tm); YglTmPull(tm,1); fill(tm,4,0); YglTMRealloc(tm,8,12); fill(tm,5,8); YglTmPush(tm); current_pixels(tm,out,8,12);
    for(unsigned y=0;y<12;y++) for(unsigned x=0;x<8;x++) assert(out[y*8+x]==pixel(y<8?4:5,x,y));
    YglTmPull(tm,1); fill(tm,6,0); YglTMRealloc(tm,12,12);
    for(unsigned y=0;y<12;y++) for(unsigned x=8;x<12;x++) tm->texture[y*12+x]=pixel(7,x,y);
    tm->yMax=12; YglTmPush(tm); current_pixels(tm,out,12,12); unsigned mismatch=0;
    for(unsigned y=0;y<12;y++) for(unsigned x=0;x<12;x++) mismatch+=out[y*12+x]!=pixel(x<8?6:7,x,y);
#ifdef YGL_TM_TEXTURES
    assert(!mismatch);
#endif
    printf("width growth differing pixels: %u\n",mismatch);
    YglTMDeInit(tm); check_gl(); tm=YglTMInit(8,8); fill(tm,8,0); YglTmPush(tm); current_pixels(tm,out,8,8);
    for(unsigned y=0;y<8;y++) for(unsigned x=0;x<8;x++) assert(out[y*8+x]==pixel(8,x,y));
    YglTMDeInit(tm); check_gl(); eglMakeCurrent(display,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT); eglDestroyContext(display,ctx); eglDestroySurface(display,surf); eglTerminate(display);
    puts("SATURN_ATLAS_OK"); return 0;
}
