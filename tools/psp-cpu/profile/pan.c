// SPDX-License-Identifier: GPL-2.0-or-later
// Host test for a linear vertex buffer, no GPU or kernel interfaces.
// check-pan.py supplies the GL, Gallium and Panfrost functions.
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { PIPE_BUFFER = 0, PIPE_RESOURCE_FLAG_MAP_PERSISTENT = 1,
       PAN_BO_SHARED = 1, PAN_BO_DELAY_MMAP = 2, PAN_DBG_TRACE = 1, PAN_DBG_SYNC = 2,
       PAN_DIRTY_STAGE_CONST = 1, PIPE_SHADER_VERTEX = 0, PIPE_SHADER_FRAGMENT = 1,
       DRM_FORMAT_MOD_LINEAR = 0, DRM_FORMAT_MOD_ARM_16X16_BLOCK_U_INTERLEAVED = 1 };
enum pipe_format { R8 };
enum { GL_TRUE = 1, GL_MAP_READ_BIT = 1, GL_MAP_WRITE_BIT = 2, GL_MAP_INVALIDATE_RANGE_BIT = 4,
       GL_MAP_INVALIDATE_BUFFER_BIT = 8, GL_MAP_FLUSH_EXPLICIT_BIT = 16,
       GL_MAP_UNSYNCHRONIZED_BIT = 32, GL_MAP_PERSISTENT_BIT = 64, GL_MAP_COHERENT_BIT = 128,
       MESA_MAP_NOWAIT_BIT = 256, MESA_MAP_THREAD_SAFE_BIT = 512, MESA_MAP_ONCE = 1024, MAP_USER = 0 };
typedef unsigned GLbitfield, GLboolean, gl_map_buffer_index;
typedef intptr_t GLintptrARB, GLsizeiptrARB, GLintptr, GLsizeiptr;

struct pipe_box { int x, y, z, width, height, depth; };
struct pipe_resource { unsigned target, width0, last_level, flags; };
struct pipe_transfer {
    unsigned level, usage, stride, layer_stride;
    struct pipe_box box;
    struct pipe_resource *resource;
};
struct pipe_context {
    void *(*buffer_map)(struct pipe_context *, struct pipe_resource *, unsigned, unsigned,
                        const struct pipe_box *, struct pipe_transfer **);
    void (*buffer_unmap)(struct pipe_context *, struct pipe_transfer *);
    void (*transfer_flush_region)(struct pipe_context *, struct pipe_transfer *, const struct pipe_box *);
    void (*buffer_subdata)(struct pipe_context *, struct pipe_resource *, unsigned, unsigned, unsigned, const void *);
};
struct gl_context {
    struct pipe_context *pipe;
    struct options { bool ignore_map_unsynchronized; } *st_opts;
    struct { bool ForceMapBufferSynchronized; } Const;
};
struct gl_buffer_object {
    intptr_t Size;
    struct pipe_resource *buffer;
    struct pipe_transfer *transfer[1];
    struct { void *Pointer; intptr_t Offset, Length; unsigned AccessFlags; } Mappings[1];
};
struct panfrost_transfer {
    struct pipe_transfer base;
    struct { struct pipe_resource *rsrc; struct pipe_box box; } staging;
    void *map;
};
struct panfrost_bo { struct { uint8_t *cpu; } ptr; unsigned flags; };
struct panfrost_resource {
    struct pipe_resource base;
    struct {
        struct { struct panfrost_bo *bo; } data;
        struct { unsigned modifier; enum pipe_format format; struct { int offset, row_stride; } slices[1]; } layout;
    } image;
    struct { bool data, crc; } valid;
    bool constants, constant_stencil, separate_stencil, index_cache;
    unsigned valid_buffer_range;
};
struct panfrost_context { unsigned dirty_shader[2]; };
struct panfrost_device { unsigned debug; };

static struct panfrost_device dev_mock;
static struct panfrost_context ctx_mock;
static unsigned capacity;
static uint8_t *old, *fresh, *input;
static struct panfrost_bo original, replacement;
// Reads are pending in the current batch, or outstanding on a submitted
// batch with/without replacement storage. A new range has no previous use.
static enum { NEW, IDLE, READING, BUSY, NO_SPARE } state;
static unsigned uploads, shadows, waits, writer_waits, flushed, last_range;

#define pan_resource(p) ((struct panfrost_resource *)(p))
#define pan_transfer(p) ((struct panfrost_transfer *)(p))
#define pan_context(p) (&ctx_mock)
#define pan_device(s) (&dev_mock)
#define _mesa_bufferobj_mapped(obj, i) ((obj)->Mappings[i].Pointer != NULL)
#define unlikely(x) (x)
#define rzalloc(ctx, type) calloc(1, sizeof(type))
#define ralloc_free(p) free(p)
#define pipe_resource_reference(ptr, src) (*(ptr) = (src))
#define BITSET_TEST(bits, level) (bits)
#define BITSET_SET(bits, level) ((bits) = true)
#define util_format_get_blocksize(f) (assert((f) == R8), 1)
#define util_texrange_covers_whole_level(r, l, x, y, z, w, h, d) ((x) == 0 && (unsigned)(w) == (r)->width0)
#define u_box_pixels_to_blocks(dest, src, f) (*(dest) = *(src))
#define util_ranges_intersect(r, start, end) (*(r) > (unsigned)(start))
static void util_range_add(struct pipe_resource *res, unsigned *range, int start, unsigned end) {
    assert(start == 0 && end <= res->width0);
    last_range = end;
    if (end > *range)
        *range = end;
}
#define panfrost_get_layer_stride(layout, level) capacity
#define panfrost_minmax_cache_invalidate(cache, tr) assert(!(cache))
#define panfrost_bo_size(b) capacity
#define panfrost_bo_mmap(b) assert((b)->ptr.cpu)
#define panfrost_any_batch_reads_rsrc(ctx, r) (state == READING)
#define panfrost_dirty_state_all(ctx) ((void)(ctx))
#define panfrost_flush_writer(ctx, r, why) assert(state == READING)
#define panfrost_flush_batches_accessing_rsrc(ctx, r, why) ((void)(ctx))
#define panfrost_bo_create(d, n, flags, label) (assert(!(flags)), state == NO_SPARE ? NULL : &replacement)
#define panfrost_bo_unreference(b) assert((b) == &original)
// Non-buffer operations must never occur.
#define drm_is_afbc(m) (assert((m) == DRM_FORMAT_MOD_LINEAR), false)
#define pan_alloc_staging(...) (abort(), NULL)
#define panfrost_any_batch_writes_rsrc(...) (abort(), false)
#define pan_blit_to_staging(...) abort()
#define panfrost_resource_init_afbc_headers(...) abort()
#define panfrost_load_tiled_images(...) abort()
#define ralloc_size(...) (abort(), NULL)
#define pandecode_inject_mmap(...) abort()

static bool panfrost_bo_wait(struct panfrost_bo *bo, int64_t timeout, bool write) {
    if (!timeout)
        return state <= IDLE;
    if (write)
        ++waits;
    else
        ++writer_waits;
    return true;
}

static void u_box_1d(unsigned x, unsigned n, struct pipe_box *box) {
    assert(x == 0 && n && n <= capacity);
    *box = (struct pipe_box){0, 0, 0, n, 1, 1};
}

static void *counted(void *dst, const void *src, size_t n) {
    if (src == input) {
        assert(n < capacity && (dst == old || dst == fresh));
        uploads += n;
    } else {
        assert(n == capacity && src == old && dst == fresh);
        shadows += n;
    }
    return memcpy(dst, src, n);
}

#define memcpy counted
#include "driver.inc"
#undef memcpy

static void run(unsigned mapped, unsigned n, const char *fault) {
    struct pipe_context pipe = {panfrost_ptr_map, panfrost_ptr_unmap, panfrost_ptr_flush_region,
                                u_default_buffer_subdata};
    struct options opts = {0};
    struct gl_context gl = {.pipe = &pipe, .st_opts = &opts};
    struct panfrost_resource r = {.base = {.target = PIPE_BUFFER, .width0 = capacity},
                                  .valid_buffer_range = state == NEW ? 0 : capacity};
    r.image.data.bo = &original;
    struct gl_buffer_object obj = {.Size = capacity, .buffer = &r.base};
    unsigned access = GL_MAP_WRITE_BIT | GL_MAP_INVALIDATE_BUFFER_BIT | GL_MAP_FLUSH_EXPLICIT_BIT;
    memset(old, 0x5a, capacity);
    memset(fresh, 0xbc, capacity);
    uploads = shadows = waits = writer_waits = flushed = last_range = 0;
    assert(n && n < capacity && mapped <= 1);
    if (mapped) {
        uint8_t *p = _mesa_bufferobj_map_range(&gl, 0, capacity, access, &obj, MAP_USER);
        assert(p && p == r.image.data.bo->ptr.cpu);
        assert(obj.transfer[0]->usage == (PIPE_MAP_WRITE | PIPE_MAP_DISCARD_WHOLE_RESOURCE |
                                         PIPE_MAP_FLUSH_EXPLICIT));
        for (unsigned i = 0; i < n; ++i)
            p[i] = (uint8_t)(i * 37 + (i >> 8));
        _mesa_bufferobj_flush_mapped_range(&gl, 0, n, &obj, MAP_USER);
        flushed = last_range;
        assert(flushed == n);
        assert(_mesa_bufferobj_unmap(&gl, &obj, MAP_USER) == GL_TRUE);
    } else {
        _mesa_bufferobj_subdata(&gl, 0, n, input, &obj);
    }
    uint8_t *bytes = r.image.data.bo->ptr.cpu;
    if (fault && !strcmp(fault, "fault"))
        bytes[n - 1] ^= 1;
    if (fault && !strcmp(fault, "shadow") && shadows)
        bytes[n] ^= 1;
    if (memcmp(bytes, input, n)) {
        fputs("wrong vertex byte\n", stderr);
        exit(1);
    }
    assert(uploads == (mapped ? 0 : n));
    assert(shadows == (!mapped && state == READING ? capacity : 0));
    assert(writer_waits == (state == READING));
    assert(waits == (state == NO_SPARE || (!mapped && (state == IDLE || state == BUSY))));
    assert((bytes == fresh) == (state == READING || (mapped && state == BUSY)));
    // A range update must preserve the rest. Invalidated storage is unspecified.
    if (!mapped && (bytes[n] != 0x5a || bytes[capacity - 1] != 0x5a)) {
        fputs("changed trailing byte\n", stderr);
        exit(1);
    }
}

int main(int argc, char **argv) {
    unsigned mapped, n, size, calls = 0;
    unsigned long long total = 0, copied = 0, direct = 0, pending = 0;
    while (scanf("%u %u %u", &mapped, &n, &size) == 3) {
        assert(size && size <= (512u << 20) && !(size & 63));
        if (size != capacity) {
            free(input);
            free(fresh);
            free(old);
            capacity = size;
            input = aligned_alloc(64, capacity);
            replacement.ptr.cpu = fresh = aligned_alloc(64, capacity);
            original.ptr.cpu = old = aligned_alloc(64, capacity);
            assert(input && fresh && old);
            for (unsigned i = 0; i < capacity; ++i)
                input[i] = (uint8_t)(i * 37 + (i >> 8));
        }
        for (state = NEW; state <= NO_SPARE; ++state) {
            run(mapped, n, argc > 1 ? argv[1] : NULL);
            if (state == READING)
                pending += shadows;
        }
        ++calls;
        total += n;
        copied += uploads;
        direct += flushed;
    }
    free(input);
    free(fresh);
    free(old);
    assert(calls && feof(stdin) && copied + direct == total);
    printf("%u ranges, %llu subdata bytes, %llu direct bytes, %llu shadow bytes with pending reads\n",
           calls, copied, direct, pending);
}
