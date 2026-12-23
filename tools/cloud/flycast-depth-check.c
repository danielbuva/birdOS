/* Exact pinned modifier shaders, authored overlapping triangles. */
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include "depth-shaders.inc"

static GLuint shader(GLenum type,const char *src) {
    GLuint s=glCreateShader(type); glShaderSource(s,1,&src,0); glCompileShader(s);
    GLint ok; glGetShaderiv(s,GL_COMPILE_STATUS,&ok);
    if(!ok) {char log[4096]; glGetShaderInfoLog(s,sizeof(log),0,log); fprintf(stderr,"%s\n",log); assert(ok);}
    return s;
}
static GLuint program(const char *vert,const char *frag) {
    GLuint v=shader(GL_VERTEX_SHADER,vert),f=shader(GL_FRAGMENT_SHADER,frag),p=glCreateProgram();
    glAttachShader(p,v);glAttachShader(p,f);glBindAttribLocation(p,0,"in_pos");glLinkProgram(p);
    GLint ok; glGetProgramiv(p,GL_LINK_STATUS,&ok);assert(ok);
    glDeleteShader(v);glDeleteShader(f);return p;
}
static void draw(GLuint p, float z, float alpha) {
    const float v[]={-1,-1,z,1,3,-1,z,1,-1,3,z,1};
    glBufferData(GL_ARRAY_BUFFER,sizeof(v),v,GL_STREAM_DRAW);
    glUniform1f(glGetUniformLocation(p,"sp_ShaderColor"),alpha); glDrawArrays(GL_TRIANGLES,0,3);
    assert(glGetError()==GL_NO_ERROR);
}
static unsigned scenario(GLuint p, GLenum compare, float maxz, float a, float b) {
    static const float identity[]={1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1};
    glUseProgram(p);glUniformMatrix4fv(glGetUniformLocation(p,"normal_matrix"),1,GL_FALSE,identity);
    // Pinned RenderFrame clamps NaN/negative/>2^20 max to 10240; min is zero.
    union {float f;uint32_t i;} raw={.f=maxz};
    if((int32_t)raw.i<0 || raw.i>0x49800000)maxz=10240.0f;
    maxz*=1.001f;
    glUniform4f(glGetUniformLocation(p,"depth_scale"),2.0f/maxz,-1,0,0);
    glClearColor(0,0,0,0); glClearDepthf(0);glClear(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);
    glDepthFunc(compare);
    draw(p,a,0.25f);draw(p,b,0.75f);
    unsigned char pixels[4];glReadPixels(2,2,1,1,GL_RGBA,GL_UNSIGNED_BYTE,pixels);assert(glGetError()==GL_NO_ERROR);
    return pixels[3];
}
int main(void) {
    EGLDisplay d=eglGetDisplay(EGL_DEFAULT_DISPLAY);EGLint maj,min,n;
    if(d==EGL_NO_DISPLAY||!eglInitialize(d,&maj,&min))return 77;
    assert(eglBindAPI(EGL_OPENGL_ES_API));
    EGLint cfgattrs[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES3_BIT,EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_ALPHA_SIZE,8,EGL_NONE};
    EGLConfig cfg;assert(eglChooseConfig(d,cfgattrs,&cfg,1,&n)&&n==1);
    EGLint pa[]={EGL_WIDTH,4,EGL_HEIGHT,4,EGL_NONE},ca[]={EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE};
    EGLSurface surf=eglCreatePbufferSurface(d,cfg,pa);EGLContext ctx=eglCreateContext(d,cfg,EGL_NO_CONTEXT,ca);
    assert(surf!=EGL_NO_SURFACE&&ctx!=EGL_NO_CONTEXT&&eglMakeCurrent(d,surf,surf,ctx));
    printf("renderer=%s\n",glGetString(GL_RENDERER));
    GLuint control=program(old_vert,old_frag),trial=program(new_vert,new_frag);
    GLuint fb,tex,depth,vao,vbo;glGenFramebuffers(1,&fb);glBindFramebuffer(GL_FRAMEBUFFER,fb);
    glGenTextures(1,&tex);glBindTexture(GL_TEXTURE_2D,tex);glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,4,4,0,GL_RGBA,GL_UNSIGNED_BYTE,0);
    glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,tex,0);
    glGenRenderbuffers(1,&depth);glBindRenderbuffer(GL_RENDERBUFFER,depth);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER,GL_DEPTH_ATTACHMENT,GL_RENDERBUFFER,depth);
    glGenVertexArrays(1,&vao);glBindVertexArray(vao);glGenBuffers(1,&vbo);glBindBuffer(GL_ARRAY_BUFFER,vbo);glEnableVertexAttribArray(0);glVertexAttribPointer(0,4,GL_FLOAT,0,0,0);
    glViewport(0,0,4,4);glEnable(GL_DEPTH_TEST);glDepthMask(GL_TRUE);
    struct Case {const char* name;float max,a,b;} cases[]={
        {"far_then_near",100,1,5},{"near_then_far",100,5,1},{"equal",100,5,5},
        {"tight_near_far_range",1000000,.01f,.02f},{"tiny_gap",1000000,1,1.0001f},
        {"sanitized_max_outlier",2000000,1,20000},{"valid_max_boundary",100,1,100},
    };
    for(int bits=16;bits<=24;bits+=8){
        glFramebufferRenderbuffer(GL_FRAMEBUFFER,GL_DEPTH_ATTACHMENT,GL_RENDERBUFFER,0);
        glRenderbufferStorage(GL_RENDERBUFFER,bits==16?GL_DEPTH_COMPONENT16:GL_DEPTH24_STENCIL8,4,4);
        glFramebufferRenderbuffer(GL_FRAMEBUFFER,bits==16?GL_DEPTH_ATTACHMENT:GL_DEPTH_STENCIL_ATTACHMENT,GL_RENDERBUFFER,depth);
        assert(glGetError()==GL_NO_ERROR);
        assert(glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE);
        for(unsigned i=0;i<sizeof(cases)/sizeof(cases[0]);i++){
            struct Case t=cases[i];
            for(int eq=0;eq<2;eq++){
               GLenum cmp=eq?GL_GEQUAL:GL_GREATER;
               unsigned a=scenario(control,cmp,t.max,t.a,t.b),b=scenario(trial,cmp,t.max,t.a,t.b);
               printf("D%d %-7s %-23s control=%u candidate=%u %s\n",bits,eq?"GEQUAL":"GREATER",t.name,a,b,a==b?"match":"DIFF");
            }
        }
    }
    return 0;
}
