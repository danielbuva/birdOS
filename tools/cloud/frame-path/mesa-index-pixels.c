/* Original ordinary GLES3 rendering oracle for the isolated GPU trial.
 * No title, save, display mode or card writes. Reference draws use vertex
 * arrays; test draws use the actual EBO and preserve normal synchronization. */
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <fcntl.h>
#include <gbm.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define SIDE 64
#define MAXV 1285
struct vertex { GLfloat p[2], c[4]; };
static struct vertex verts[MAXV];
static GLuint vbo, ebo;
static GLubyte got[SIDE * SIDE * 4], expected[sizeof(got)];
typedef void (GL_APIENTRYP base_draw_t)(GLenum, GLsizei, GLenum, const void *, GLint);
static base_draw_t draw_base;
static unsigned checked, wrong;

static void require(bool yes, const char *message)
{
   if (!yes) {
      fprintf(stderr, "mesa-index-pixels FAIL: %s\n", message);
      exit(1);
   }
}
static void gl_ok(void)
{
   require(glGetError() == GL_NO_ERROR, "GL error");
}
static GLuint shader(GLenum type, const char *src)
{
   GLuint sh = glCreateShader(type);
   GLint status;
   glShaderSource(sh, 1, &src, NULL);
   glCompileShader(sh);
   glGetShaderiv(sh, GL_COMPILE_STATUS, &status);
   require(status, "shader compile");
   return sh;
}
static void attributes(void)
{
   glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, sizeof(struct vertex), (void *)0);
   glVertexAttribPointer(1, 4, GL_FLOAT, GL_FALSE, sizeof(struct vertex),
                         (void *)(2 * sizeof(GLfloat)));
   glEnableVertexAttribArray(0);
   glEnableVertexAttribArray(1);
}
static void geometry(void)
{
   static const GLfloat points[6][2] = {
      {-.9f,-.7f},{-.1f,-.7f},{-.5f,.7f},
      {.1f,-.7f},{.9f,-.7f},{.5f,.7f}
   };
   for (unsigned i = 0; i < 6; ++i) {
      memcpy(verts[i].p, points[i], sizeof(points[i]));
      verts[i].c[i / 3] = 1;
      verts[i].c[3] = 1;
   }
   /* Same valid bytes can be used in U8 or U16 draws. The interpreted
    * indices refer to different, in-bounds ordinary triangles. */
   verts[256] = verts[3]; verts[770] = verts[4]; verts[1284] = verts[5];
}
static void begin(void)
{
   glClearColor(0, 0, 0, 1);
   glClear(GL_COLOR_BUFFER_BIT);
}
static void pixels(GLubyte *dst)
{
   glReadPixels(0, 0, SIDE, SIDE, GL_RGBA, GL_UNSIGNED_BYTE, dst);
   gl_ok();
}
static void indexed(GLenum type, unsigned count, unsigned byte_offset, int bias)
{
   if (bias) {
      require(draw_base != NULL, "base vertex not available");
      draw_base(GL_TRIANGLES, count, type, (const void *)(uintptr_t)byte_offset, bias);
   } else {
      glDrawElements(GL_TRIANGLES, count, type, (const void *)(uintptr_t)byte_offset);
   }
}
static void compare(const char *name, const unsigned *ref, unsigned n)
{
   pixels(got);
   /* Reference uses a separate vertex upload in known triangle order.
    * It cannot use the same element-list bounds path as the candidate. */
   struct vertex flat[12];
   require(n <= 12, "reference size");
   for (unsigned i = 0; i < n; ++i) {
      require(ref[i] < MAXV, "reference index");
      flat[i] = verts[ref[i]];
   }
   begin();
   glDisable(GL_PRIMITIVE_RESTART_FIXED_INDEX);
   glBindBuffer(GL_ARRAY_BUFFER, vbo);
   if (n) {
      glBufferData(GL_ARRAY_BUFFER, n * sizeof(flat[0]), flat, GL_STREAM_DRAW);
      attributes();
      glDrawArrays(GL_TRIANGLES, 0, n);
   }
   pixels(expected);
   bool same = !memcmp(got, expected, sizeof(got));
   wrong += !same;
   /* A synthetic GPU doing no draws cannot masquerade as correctness. */
   bool color = false;
   for (size_t i = 0; i < sizeof(expected); i += 4)
      color |= expected[i] || expected[i + 1] || expected[i + 2];
   require(color == (n != 0), "reference did not render expected geometry");
   ++checked;
   printf("mesa-index-pixels %s %s\n", same ? "PASS" : "WRONG", name);
   glBufferData(GL_ARRAY_BUFFER, sizeof(verts), verts, GL_STATIC_DRAW);
   attributes();
}

static void types(void)
{
   static const unsigned both[] = {0,1,2,3,4,5};
   static const unsigned left[] = {0,1,2};
   static const unsigned right[] = {3,4,5};
   static const unsigned mixed[] = {0,1,2,3,4,5};
   uint8_t a[] = {0,0,0,1,2,3,4,5};
   uint16_t b[] = {0,0,0,1,2,3,4,5};
   uint32_t c[] = {0,0,0,1,2,3,4,5};
   struct { GLenum type; void *data; unsigned bytes, width; const char *name; } cases[] = {
      {GL_UNSIGNED_BYTE,a,sizeof(a),1,"u8 nonzero-offset"},
      {GL_UNSIGNED_SHORT,b,sizeof(b),2,"u16 nonzero-offset"},
      {GL_UNSIGNED_INT,c,sizeof(c),4,"u32 nonzero-offset"}
   };
   for (unsigned i = 0; i < 3; ++i) {
      glBufferData(GL_ELEMENT_ARRAY_BUFFER,cases[i].bytes,cases[i].data,GL_DYNAMIC_DRAW);
      begin(); indexed(cases[i].type,6,2*cases[i].width,0);
      compare(cases[i].name,both,6);
   }
   /* Reinterpret ordinary bytes without changing the buffer. */
   uint8_t raw[] = {0,1,2,3,4,5};
   unsigned wide[] = {256,770,1284};
   glBufferData(GL_ELEMENT_ARRAY_BUFFER,sizeof(raw),raw,GL_DYNAMIC_DRAW);
   begin(); indexed(GL_UNSIGNED_BYTE,3,0,0); compare("same bytes u8",left,3);
   begin(); indexed(GL_UNSIGNED_SHORT,3,0,0); compare("same bytes u16",wide,3);

   /* Restart, including a draw containing no primitive at all. */
   uint8_t r8[] = {0,1,2,255,3,4,5}, e8[] = {255,255,255};
   uint16_t r16[] = {0,1,2,65535,3,4,5}, e16[] = {65535,65535,65535};
   uint32_t r32[] = {0,1,2,UINT32_MAX,3,4,5}, e32[] = {UINT32_MAX,UINT32_MAX,UINT32_MAX};
   void *r[] = {r8,r16,r32}, *e[] = {e8,e16,e32};
   for (unsigned i = 0; i < 3; ++i) {
      glBufferData(GL_ELEMENT_ARRAY_BUFFER,7*cases[i].width,r[i],GL_DYNAMIC_DRAW);
      glEnable(GL_PRIMITIVE_RESTART_FIXED_INDEX);
      begin(); indexed(cases[i].type,7,0,0); compare("restart both triangles",both,6);
      glBufferData(GL_ELEMENT_ARRAY_BUFFER,3*cases[i].width,e[i],GL_DYNAMIC_DRAW);
      glEnable(GL_PRIMITIVE_RESTART_FIXED_INDEX);
      begin(); indexed(cases[i].type,3,0,0); compare("restart only",NULL,0);
   }
   uint16_t l[] = {0,1,2}, rr[] = {3,4,5};
   glBufferData(GL_ELEMENT_ARRAY_BUFFER,sizeof(l),l,GL_DYNAMIC_DRAW);
   if (draw_base) {
      begin(); indexed(GL_UNSIGNED_SHORT,3,0,3); compare("positive base",right,3);
      glBufferSubData(GL_ELEMENT_ARRAY_BUFFER,0,sizeof(rr),rr);
      begin(); indexed(GL_UNSIGNED_SHORT,3,0,-3); compare("negative base",left,3);
   } else puts("mesa-index-pixels SKIP base vertex unsupported");

   /* Two distinct draws with an overlapping CPU rewrite in between; no
    * glFinish/readback until both are queued. Both triangles must appear. */
   glBufferData(GL_ELEMENT_ARRAY_BUFFER,sizeof(l),l,GL_DYNAMIC_DRAW);
   begin(); indexed(GL_UNSIGNED_SHORT,3,0,0);
   glBufferSubData(GL_ELEMENT_ARRAY_BUFFER,0,sizeof(rr),rr);
   indexed(GL_UNSIGNED_SHORT,3,0,0); compare("in-flight subdata",mixed,6);
   /* The same place, away from the buffer's start, gets other indices. Mesa 24.0.9 compares the byte
    * range written with the place in indices and keeps the old lowest and highest one. */
   uint16_t far16[] = {9,9,9,9,9,9,9,9,0,1,2}, near16[] = {3,4,5};
   glBufferData(GL_ELEMENT_ARRAY_BUFFER,sizeof(far16),far16,GL_DYNAMIC_DRAW);
   begin(); indexed(GL_UNSIGNED_SHORT,3,8*sizeof(uint16_t),0); compare("u16 before partial rewrite",left,3);
   glBufferSubData(GL_ELEMENT_ARRAY_BUFFER,8*sizeof(uint16_t),sizeof(near16),near16);
   begin(); indexed(GL_UNSIGNED_SHORT,3,8*sizeof(uint16_t),0); compare("u16 partial rewrite",right,3);
   uint32_t far32[] = {9,9,9,9,0,1,2}, near32[] = {3,4,5};
   glBufferData(GL_ELEMENT_ARRAY_BUFFER,sizeof(far32),far32,GL_DYNAMIC_DRAW);
   begin(); indexed(GL_UNSIGNED_INT,3,4*sizeof(uint32_t),0); compare("u32 before partial rewrite",left,3);
   glBufferSubData(GL_ELEMENT_ARRAY_BUFFER,4*sizeof(uint32_t),sizeof(near32),near32);
   begin(); indexed(GL_UNSIGNED_INT,3,4*sizeof(uint32_t),0); compare("u32 partial rewrite",right,3);
   /* A nonoverlapping rewrite must not change this slice. */
   uint16_t pair[] = {0,1,2,3,4,5};
   glBufferData(GL_ELEMENT_ARRAY_BUFFER,sizeof(pair),pair,GL_DYNAMIC_DRAW);
   glBufferSubData(GL_ELEMENT_ARRAY_BUFFER,3*sizeof(uint16_t),sizeof(l),l);
   begin(); indexed(GL_UNSIGNED_SHORT,3,0,0); compare("nonoverlap",left,3);

   glBufferData(GL_ELEMENT_ARRAY_BUFFER,sizeof(l),NULL,GL_DYNAMIC_DRAW);
   glBufferSubData(GL_ELEMENT_ARRAY_BUFFER,0,sizeof(rr),rr);
   begin(); indexed(GL_UNSIGNED_SHORT,3,0,0); compare("orphan/refill",right,3);
   void *mapped = glMapBufferRange(GL_ELEMENT_ARRAY_BUFFER,0,sizeof(l),GL_MAP_WRITE_BIT);
   require(mapped != NULL,"map");
   memcpy(mapped,l,sizeof(l)); require(glUnmapBuffer(GL_ELEMENT_ARRAY_BUFFER),"unmap");
   begin(); indexed(GL_UNSIGNED_SHORT,3,0,0); compare("map rewrite",left,3);
   mapped = glMapBufferRange(GL_ELEMENT_ARRAY_BUFFER,0,sizeof(rr),
                             GL_MAP_WRITE_BIT | GL_MAP_FLUSH_EXPLICIT_BIT);
   require(mapped != NULL,"explicit map");
   memcpy(mapped,rr,sizeof(rr));
   glFlushMappedBufferRange(GL_ELEMENT_ARRAY_BUFFER,0,sizeof(rr));
   require(glUnmapBuffer(GL_ELEMENT_ARRAY_BUFFER),"explicit unmap");
   begin(); indexed(GL_UNSIGNED_SHORT,3,0,0); compare("explicit flush",right,3);
   GLuint copy;
   glGenBuffers(1,&copy); glBindBuffer(GL_COPY_READ_BUFFER,copy);
   glBufferData(GL_COPY_READ_BUFFER,sizeof(l),l,GL_STATIC_DRAW);
   glCopyBufferSubData(GL_COPY_READ_BUFFER,GL_ELEMENT_ARRAY_BUFFER,0,0,sizeof(l));
   begin(); indexed(GL_UNSIGNED_SHORT,3,0,0); compare("copy rewrite",left,3);
   glDeleteBuffers(1,&copy);
}
static bool extension(const char *name)
{
   GLint count;
   glGetIntegerv(GL_NUM_EXTENSIONS,&count);
   for (GLint i = 0; i < count; ++i) {
      const GLubyte *ext = glGetStringi(GL_EXTENSIONS,i);
      if (ext && !strcmp((const char *)ext,name)) return true;
   }
   return false;
}
int main(int argc, char **argv)
{
   /* A crash must not take the lines before it along. */
   setvbuf(stdout,NULL,_IOLBF,0);
   int fd = open(argc == 2 ? argv[1] : "/dev/dri/renderD128", O_RDWR);
   require(fd >= 0 && argc <= 2,"render node");
   struct gbm_device *gbm = gbm_create_device(fd);
   require(gbm != NULL,"GBM");
   EGLDisplay display = eglGetPlatformDisplay(EGL_PLATFORM_GBM_KHR,gbm,NULL);
   require(display != EGL_NO_DISPLAY && eglInitialize(display,NULL,NULL),"EGL");
   require(eglBindAPI(EGL_OPENGL_ES_API),"bind GLES");
   EGLint want[] = {EGL_RENDERABLE_TYPE,EGL_OPENGL_ES3_BIT,EGL_NONE};
   EGLConfig cfg;
   EGLint n;
   EGLint context_attrs[] = {EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE};
   require(eglChooseConfig(display,want,&cfg,1,&n) && n == 1,"ES3 config");
   EGLContext context = eglCreateContext(display,cfg,EGL_NO_CONTEXT,context_attrs);
   require(context != EGL_NO_CONTEXT &&
           eglMakeCurrent(display,EGL_NO_SURFACE,EGL_NO_SURFACE,context),"ES3 context");
   GLint major, minor;
   glGetIntegerv(GL_MAJOR_VERSION,&major); glGetIntegerv(GL_MINOR_VERSION,&minor);
   require(major >= 3,"ES3 not negotiated");
   if (major > 3 || (major == 3 && minor >= 2))
      draw_base = (base_draw_t)eglGetProcAddress("glDrawElementsBaseVertex");
   else if (extension("GL_OES_draw_elements_base_vertex"))
      draw_base = (base_draw_t)eglGetProcAddress("glDrawElementsBaseVertexOES");
   else if (extension("GL_EXT_draw_elements_base_vertex"))
      draw_base = (base_draw_t)eglGetProcAddress("glDrawElementsBaseVertexEXT");
   printf("mesa-index-pixels renderer=%s version=%s\n",glGetString(GL_RENDERER),glGetString(GL_VERSION));
   GLuint vs = shader(GL_VERTEX_SHADER,"#version 300 es\nlayout(location=0) in vec2 p; layout(location=1) in vec4 c; out vec4 color; void main(){gl_Position=vec4(p,0,1);color=c;}");
   GLuint fs = shader(GL_FRAGMENT_SHADER,"#version 300 es\nprecision highp float; in vec4 color; out vec4 pixel; void main(){pixel=color;}");
   GLuint program = glCreateProgram(); GLint linked;
   glAttachShader(program,vs); glAttachShader(program,fs); glLinkProgram(program);
   glGetProgramiv(program,GL_LINK_STATUS,&linked); require(linked,"program link");
   glUseProgram(program);
   GLuint tex, fbo, vao;
   glGenTextures(1,&tex); glBindTexture(GL_TEXTURE_2D,tex);
   glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,SIDE,SIDE,0,GL_RGBA,GL_UNSIGNED_BYTE,NULL);
   glGenFramebuffers(1,&fbo); glBindFramebuffer(GL_FRAMEBUFFER,fbo);
   glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,tex,0);
   require(glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE,"FBO");
   glViewport(0,0,SIDE,SIDE); glDisable(GL_BLEND); glDisable(GL_DITHER);
   geometry();
   glGenVertexArrays(1,&vao); glBindVertexArray(vao);
   glGenBuffers(1,&vbo); glBindBuffer(GL_ARRAY_BUFFER,vbo);
   glBufferData(GL_ARRAY_BUFFER,sizeof(verts),verts,GL_STATIC_DRAW); attributes();
   glGenBuffers(1,&ebo); glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,ebo);
   gl_ok(); types();
   printf("mesa-index-pixels COMPLETE %u, %u wrong\n",checked,wrong);
   eglMakeCurrent(display,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);
   eglDestroyContext(display,context); eglTerminate(display); gbm_device_destroy(gbm); close(fd);
   return wrong != 0;
}
