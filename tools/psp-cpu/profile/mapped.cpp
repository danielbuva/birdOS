// SPDX-License-Identifier: GPL-2.0-or-later
// Exercise the real GLMemory allocation and handoff code without a GL context.
// The fake driver poisons new storage, frees the old map immediately on unmap,
// and publishes only explicitly flushed bytes. Also run the real GLES check.
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <unordered_map>
#include <vector>

#define PPSSPP_PLATFORM(x) 0
#define USING_GLES2
#define GL_EXT_buffer_storage 1
#define _assert_ assert
#define _dbg_assert_ assert
#define _assert_msg_(cond, ...) assert(cond)
#define _dbg_assert_msg_(cond, ...) assert(cond)
#define WARN_LOG(...) abort()
#define ERROR_LOG(...) ++errors
using GLuint = unsigned;
using GLbitfield = unsigned;
enum { GL_TRUE = 1, GL_MAP_WRITE_BIT = 2, GL_MAP_INVALIDATE_BUFFER_BIT = 8,
       GL_MAP_FLUSH_EXPLICIT_BIT = 16, GL_ARRAY_BUFFER = 0x8892, GL_DYNAMIC_DRAW = 0x88e8 };
static struct {
    bool IsGLES = true, ARB_buffer_storage = true, EXT_buffer_storage = true, es3 = true;
    bool VersionGEThan(int, int, int) const { return es3; }
} gl_extensions;
struct GPUMemoryManager {
    virtual void GetDebugString(char *, size_t) const = 0;
    virtual const char *Name() const = 0;
};
static void RegisterGPUMemoryManager(void *) {}
static void UnregisterGPUMemoryManager(void *) {}
static void *AllocateAlignedMemory(size_t n, int a) { return aligned_alloc(a, n); }
static void FreeAlignedMemory(void *p) { free(p); }
static std::string NiceSizeFormat(size_t n) { return std::to_string(n); }

struct Store {
    std::vector<uint8_t> bytes;
    uint8_t *mapped = nullptr;
};
static std::unordered_map<unsigned, Store> stores;
static unsigned bound, created, errors, subBytes, directBytes, maps;
static bool drawing, fault;
enum Map { Good, Fail, Skew, Lost };
static Map nextMap;
static void glBindBuffer(GLuint, GLuint id) {
    assert(drawing && stores.count(id));
    bound = id;
}
static void glDeleteBuffers(int, GLuint *id) {
    free(stores.at(*id).mapped);
    stores.erase(*id);
}
static void glBufferStorageEXT(GLuint, size_t, void *, GLbitfield) { abort(); }
static void glBufferSubData(GLuint, size_t pos, size_t n, const void *p) {
    auto &b = stores.at(bound);
    assert(drawing && !b.mapped && !pos && n <= b.bytes.size());
    memcpy(b.bytes.data(), p, n);
    subBytes += n;
}
static void *glMapBufferRange(GLuint, int pos, size_t size, GLbitfield flags) {
    auto &b = stores.at(bound);
    assert(drawing && !pos && b.bytes.size() == size && !b.mapped);
    assert(flags == (GL_MAP_WRITE_BIT | GL_MAP_INVALIDATE_BUFFER_BIT | GL_MAP_FLUSH_EXPLICIT_BIT));
    ++maps;
    if (nextMap == Fail)
        return nullptr;
    b.mapped = (uint8_t *)aligned_alloc(16, size + 16);
    memset(b.mapped, 0xcd, size + 16);
    return b.mapped + (nextMap == Skew ? 1 : 0);
}
static void glFlushMappedBufferRange(GLuint, size_t pos, size_t n) {
    auto &b = stores.at(bound);
    assert(drawing && b.mapped && !pos && n <= b.bytes.size());
    memcpy(b.bytes.data(), b.mapped, n);
    directBytes += n;
}
static int glUnmapBuffer(GLuint) {
    auto &b = stores.at(bound);
    assert(drawing && b.mapped);
    free(b.mapped);
    b.mapped = nullptr;
    return nextMap != Lost;
}

#include "stream.h"
class GLRenderManager {
    struct Segment { GLRBuffer *buf; const uint8_t *data; size_t size; };
    std::vector<Segment> queued;
public:
    void stream(GLPushBuffer &p) {
#ifdef BIRD_MAPPED
        p.streamVertices_ = true;
#else
        (void)p;
#endif
    }
    GLRBuffer *CreateBuffer(GLuint target, size_t size, int) {
        auto *b = new GLRBuffer(target, size);
        b->buffer_ = ++created;
        stores[created].bytes.resize(size);
        return b;
    }
    void DeleteBuffer(GLRBuffer *b) { delete b; }
    void BufferSubdata(GLRBuffer *b, int pos, size_t n, uint8_t *data, bool release) {
        assert(!drawing && !pos && !release);
        queued.push_back({b, data, n});
    }

    void submit(GLPushBuffer &p, std::initializer_list<int> sizes, bool sync, Map next = Good) {
        assert(!drawing);
        if (!p.IsReady())
            p.Begin();
        std::vector<std::pair<GLRBuffer *, std::vector<uint8_t>>> draws;
        for (int n : sizes) {
            std::vector<uint8_t> data(n);
            for (int i = 0; i < n; ++i)
                data[i] = i + n;
            GLRBuffer *buffer;
            assert(p.Push(data.data(), n, 4, &buffer) == 0);
            draws.emplace_back(buffer, data);
        }
        if (!sync)
            p.End();
        drawing = true;
        for (auto &q : queued) {
            glBindBuffer(q.buf->target_, q.buf->buffer_);
            glBufferSubData(q.buf->target_, 0, q.size, q.data);
        }
        queued.clear();
        p.Flush();
        p.UnmapDevice();
        for (const auto &draw : draws) {
            auto &b = stores.at(draw.first->buffer_);
            assert(!b.mapped && !draw.first->Mapped());
            if (fault)
                b.bytes[draw.second.size() - 1] ^= 1;
            if (!std::equal(draw.second.begin(), draw.second.end(), b.bytes.begin())) {
                fprintf(stderr, "stream mismatch\n");
                exit(1);
            }
        }
        nextMap = next;
        p.MapDevice(GLBufferStrategy::SUBDATA);
        nextMap = Good;
        drawing = false;
    }
};
#include "stream.inc"

int main(int argc, char **) {
    GLRenderManager gl;
    {
        GLPushBuffer p(&gl, GL_ARRAY_BUFFER, 256, 16, "game_vertex");
        gl.stream(p);
        gl.submit(p, {96}, false);
        fault = argc > 1;
        gl.submit(p, {124}, true, Fail);
        gl.submit(p, {64}, true, Skew);
        gl.submit(p, {72}, true);
        gl.submit(p, {112}, false);
        gl.submit(p, {160, 128}, false);
        gl.submit(p, {80}, false);
        gl.submit(p, {68}, false);
    }
    assert(stores.empty() && !errors);
    printf("%u local and %u mapped bytes\n", subBytes, directBytes);
    auto old = maps;
    for (int i = 0; i < 4; ++i) {
        gl_extensions.IsGLES = i != 0;
        gl_extensions.es3 = i != 1;
        GLPushBuffer p(&gl, i == 2 ? 0x8893 : GL_ARRAY_BUFFER, 256, 16, i == 3 ? "other" : "game_vertex");
        if (i != 3)
            gl.stream(p);
        gl.submit(p, {32}, false);
    }
    assert(maps == old && stores.empty());
#ifdef BIRD_MAPPED
    // GL_FALSE means that GL has lost the current buffer. Check the
    // error and recovery on subsequent submissions only.
    {
        GLPushBuffer p(&gl, GL_ARRAY_BUFFER, 256, 16, "game_vertex");
        gl.stream(p);
        gl.submit(p, {96}, false);
        nextMap = Lost;
        gl.submit(p, {128}, false);
        gl.submit(p, {144}, false);
    }
    assert(errors == 1 && maps == old + 1 && stores.empty());
#endif
}
