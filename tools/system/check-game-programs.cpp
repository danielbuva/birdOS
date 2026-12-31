// SPDX-License-Identifier: GPL-2.0-or-later
// Include the changed RetroArch code on the builder. Compare what it sends to
// GL with and without the lookup, including one-shot failures on the first try.
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>
#include "spirv_glsl.hpp"
#include "bird-programs.h"
#ifdef NDEBUG
#error Host checks require assertions
#endif

#define HAVE_OPENGLES3 1
#define RARCH_ERR(...) ((void)0)
using GLuint = uint32_t;
using GLint = int;
enum { GL_VERTEX_SHADER = 1, GL_FRAGMENT_SHADER, GL_LINK_STATUS, GL_INFO_LOG_LENGTH };
static const GLuint GL_INVALID_INDEX = ~0u;
#include "locations.inc"

enum Failure { NONE, VERTEX, FRAGMENT, CREATE, LINK };
static Failure failure;
static unsigned version, calls, hits, live_shaders, live_programs;
static bool allow, persistent;
static std::vector<std::string> sent;

static bool fail(Failure at)
{
   if (at != failure)
      return false;
   if (!persistent)
      failure = NONE;
   return true;
}

static uint32_t gl3_get_cross_compiler_target_version() { return version; }
static GLuint gl3_compile_shader(unsigned stage, const char *text)
{
   ++calls;
   sent.emplace_back(text);
   if (fail(stage == GL_VERTEX_SHADER ? VERTEX : FRAGMENT))
      return 0;
   ++live_shaders;
   return stage;
}
static void glDeleteShader(GLuint id) { assert(id && live_shaders); --live_shaders; }
static GLuint glCreateProgram()
{
   if (fail(CREATE))
      return 0;
   assert(!live_programs);
   return ++live_programs;
}
static void glDeleteProgram(GLuint id) { assert(id && live_programs); --live_programs; }
static void glAttachShader(GLuint, GLuint) {}
static void glBindAttribLocation(GLuint, GLuint location, const char *name)
{
   sent.emplace_back(std::to_string(location) + name);
}
static void glLinkProgram(GLuint) {}
static void glGetProgramiv(GLuint, unsigned what, GLint *value)
{
   assert(what == GL_LINK_STATUS || what == GL_INFO_LOG_LENGTH);
   *value = what == GL_LINK_STATUS ? !fail(LINK) : 8;
}
static void glGetProgramInfoLog(GLuint, GLint size, GLint *used, char *text)
{
   assert(size == 8);
   *used = snprintf(text, size, "failed");
}
static void glUseProgram(GLuint) {}
static GLint glGetUniformLocation(GLuint, const char *name)
{
   sent.emplace_back(name);
   return int(std::strlen(name));
}
static GLuint glGetUniformBlockIndex(GLuint, const char *name)
{
   sent.emplace_back(name);
   return unsigned(std::strlen(name));
}
static void glUniform1i(GLint location, GLint binding)
{
   sent.emplace_back(std::to_string(location) + "=" + std::to_string(binding));
}

static const bird_gl_program *lookup(uint32_t target, const uint32_t *v, size_t nv,
      const uint32_t *f, size_t nf, bool flat)
{
   if (!allow)
      return nullptr;
   const auto *program = bird_gl_lookup(target, v, nv, f, nf, flat);
   hits += program != nullptr;
   return program;
}
#define bird_gl_lookup lookup
#include "program.inc"
#undef bird_gl_lookup

static void check(uint32_t target, const uint32_t *v, size_t nv,
      const uint32_t *f, size_t nf, bool flat)
{
   version = target;
   assert(bird_gl_lookup(target, v, nv, f, nf, flat));
   assert(!bird_gl_lookup(300, v, nv, f, nf, flat));
   assert(!bird_gl_lookup(target, v, nv + 1, f, nf, flat));
   assert(!bird_gl_lookup(target, v, nv, f, nf + 1, flat));
   assert(!bird_gl_lookup(target, v, nv - 4, f, nf, flat));
   assert(!bird_gl_lookup(target, v, nv, f, nf - 4, flat));
   assert(!bird_gl_lookup(target, nullptr, nv, f, nf, flat));
   assert(!bird_gl_lookup(target, v, nv, nullptr, nf, flat));
   std::vector<uint32_t> vert(v, v + nv / 4), frag(f, f + nf / 4);
   for (auto &word : vert)
   {
      word ^= 1;
      assert(!bird_gl_lookup(target, vert.data(), nv, f, nf, flat));
      word ^= 1;
   }
   for (auto &word : frag)
   {
      word ^= 1;
      assert(!bird_gl_lookup(target, v, nv, frag.data(), nf, flat));
      word ^= 1;
   }
   auto run = [&](bool prepared, Failure where, unsigned matches) {
      failure = where;
      allow = prepared;
      hits = calls = 0;
      sent.clear();
      gl3_buffer_locations loc = {};
      GLuint id = gl3_cross_compile_program(v, nv, f, nf, &loc, flat);
      assert(id && !live_shaders && live_programs == 1);
      glDeleteProgram(id);
      assert(!live_programs && hits == matches);
      assert(failure == NONE && calls == (where == NONE ? 2u : 4u));
      sent.push_back(std::to_string(loc.flat_ubo_vertex));
      sent.push_back(std::to_string(loc.flat_ubo_fragment));
      sent.push_back(std::to_string(loc.flat_push_vertex));
      sent.push_back(std::to_string(loc.flat_push_fragment));
      sent.push_back(std::to_string(loc.buffer_index_ubo_vertex));
      sent.push_back(std::to_string(loc.buffer_index_ubo_fragment));
      return sent;
   };
   const auto live = run(false, NONE, 0);
   assert(run(true, NONE, 1) == live);
   for (auto fault : { VERTEX, FRAGMENT, CREATE, LINK })
   {
      auto retried = run(true, fault, 1);
      assert(retried.size() > live.size() &&
             std::equal(live.rbegin(), live.rend(), retried.rbegin()));

      // A persistent failure must stop at two attempts and own no objects.
      failure = fault;
      persistent = true;
      hits = calls = 0;
      assert(!gl3_cross_compile_program(v, nv, f, nf, nullptr, flat));
      assert(hits == 1 && calls == 4 && !live_programs && !live_shaders);
      persistent = false;
      failure = NONE;
   }
}

int main()
{
#include "cases.inc"
}
