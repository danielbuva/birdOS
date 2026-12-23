#!/usr/bin/env python3
"""Check independent PSP GL trial patches on exact prepared source.

No Buildroot, GPU, renderer execution, commercial game or card inputs.
Optionally syntax-check the touched GLES C++ units against host headers.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

REPO = Path(__file__).resolve().parents[2]
SYSTEM = REPO / "tools/system"
TRIALS = SYSTEM / "psp-gpu-trials"
LOCKS = {
    "ppsspp": "8938e3e947292c9ff592c70b489d5b5827174065ff30a62e8587df6d8eb669ad",
    "rocknix": "2f91938caf7e431e0668d7d6f27d5a883e6cd42cb74cb9335cd09786014ca5e8",
}
FILES = {
    "0002-index-range.patch": (
        "Common/GPU/OpenGL/GLQueueRunner.cpp", "Common/GPU/OpenGL/thin3d_gl.cpp",
        "GPU/GLES/DrawEngineGLES.cpp"),
    "0001-avoid-waits.patch": (
        "Common/GPU/OpenGL/GLFeatures.cpp", "Common/GPU/OpenGL/GLRenderManager.cpp",
        "Common/GPU/OpenGL/thin3d_gl.cpp"),
    "0003-fenced-push-reuse.patch": (
        "Common/GPU/OpenGL/GLFeatures.cpp", "Common/GPU/OpenGL/GLRenderManager.cpp",
        "Common/GPU/OpenGL/GLMemory.cpp"),
}
HEADERS = [f"bird-{h}.h" for h in ("save", "close", "psp", "psp-job", "psp-write", "psp-resume")]


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def run(*args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def text(root, path):
    return (root / path).read_text()


def between(source, left, right):
    start = source.index(left)
    end = source.index(right, start)
    return source[start:end]


def compile_run(work, cxx, label, code):
    src, binary = work / f"{label}.cpp", work / label
    src.write_text(code)
    run(cxx, "-std=c++17", "-Wall", "-Wextra", "-Werror", src, "-o", binary)
    run(binary)


def index_policy(root, work, cxx):
    queue = text(root, "Common/GPU/OpenGL/GLQueueRunner.cpp")
    code = between(queue, "if (c.draw.instances == 1 && c.draw.first >= 0 && gl_extensions.GLES3)",
                   "\n\t\t\t} else {\n\t\t\t\tglDrawArrays")
    header = text(root, "Common/GPU/OpenGL/GLRenderManager.h")
    draw = text(root, "GPU/GLES/DrawEngineGLES.cpp")
    assert "int instances = 1, int maxIndex = -1" in header
    assert "data.draw.first = maxIndex;" in header
    assert "GL_UNSIGNED_SHORT, 1, maxIndex - 1)" in draw
    assert "GL_UNSIGNED_SHORT, 1, numDecodedVerts_ - 1)" in draw
    compile_run(work, cxx, "index-policy", r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
struct { bool GLES3; } gl_extensions;
struct Command { struct { int instances, first, mode, count, indexType; uint32_t indexOffset; } draw; };
int call, last, count, instances;
void glDrawRangeElements(int, int start, int end, int n, int, const void*) {assert(start==0);call=1; last=end;count=n;}
void glDrawElements(int,int n,int,const void*) {call=2; count=n;}
void glDrawElementsInstanced(int,int n,int,const void*,int inst) {call=3; count=n;instances=inst;}
void dispatch(Command c) {
''' + code + r'''
}
int main() {
    Command c{{1,3,4,6,5123,0}};
    gl_extensions.GLES3=true; dispatch(c); assert(call==1 && last==3 && count==6);
    c.draw.first=-1; dispatch(c); assert(call==2 && count==6);
    c.draw.first=7; gl_extensions.GLES3=false; dispatch(c); assert(call==2);
    gl_extensions.GLES3=true; c.draw.instances=2; dispatch(c); assert(call==3 && instances==2);
    c.draw.instances=1;c.draw.first=0;dispatch(c);assert(call==1 && last==0);
    std::puts("0002 ordinary dispatch: known bound; unknown; GLES2; instanced; vertex zero");
}
''')


def wait_policy(root, work, cxx):
    gl = text(root, "Common/GPU/OpenGL/GLFeatures.cpp")
    predicate = between(gl, 'gl_extensions.isMesaPanfrost = vendor == "Mesa"', "\n")
    thin = text(root, "Common/GPU/OpenGL/thin3d_gl.cpp")
    caps = between(thin, "caps_.framebufferCopySupported = gl_extensions.OES_copy_image",
                   "\n\tcaps_.framebufferDepthBlitSupported")
    update = between(thin, "void OpenGLContext::UpdateBuffer(", "\n\nPipeline *OpenGLContext")
    manager = text(root, "Common/GPU/OpenGL/GLRenderManager.cpp")
    strategy = between(manager, "GLBufferStrategy strategy = bufferStrategy_;",
                       "\n\t\tfor (auto iter : frameData.activePushBuffers)")
    compile_run(work, cxx, "wait-policy", r'''
#include <cassert>
#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <string>
#include <vector>
#include <cstdio>
using std::size_t;
struct {bool isMesaPanfrost=false, IsGLES=true, GLES3=true, OES_copy_image=true,
NV_copy_image=false, EXT_copy_image=false, ARB_copy_image=false, NV_framebuffer_blit=false,
ARB_framebuffer_object=false;} gl_extensions;
struct {bool framebufferCopySupported, framebufferBlitSupported;} caps_;
void identify(std::string vendor, const char *renderer) {
''' + predicate + r'''
}
void capabilities() {
''' + caps + r'''
}
enum class GLBufferStrategy { SUBDATA, INVALIDATE_UNMAP, FRAME_UNMAP };
enum class GLRRunType { SUBMIT, SYNC };
GLBufferStrategy select(GLBufferStrategy bufferStrategy_, GLRRunType type) {
    struct { GLRRunType runType; } task{type};
''' + strategy + r'''
    return strategy;
}
enum UpdateBufferFlags { UPDATE_NONE=0, UPDATE_DISCARD=1 };
struct Buffer {};
struct OpenGLBuffer: Buffer { size_t totalSize_=288; int buffer_=0; };
void Crash() {std::abort();}
struct Recorder {
    size_t offset=0, size=0; std::vector<uint8_t> bytes;
    void BufferSubdata(int, size_t o, size_t n, uint8_t *p) {
        offset=o; size=n; bytes.assign(p,p+n); delete[] p;
    }
};
struct OpenGLContext {
    Recorder renderManager_;
    void UpdateBuffer(Buffer*,const uint8_t*,size_t,size_t,UpdateBufferFlags);
};
''' + update + r'''
int main(){
    identify("ARM","Mali-G31"); assert(!gl_extensions.isMesaPanfrost);
    identify("Mesa","llvmpipe"); assert(!gl_extensions.isMesaPanfrost);
    identify("Mesa","Mali-G31"); assert(gl_extensions.isMesaPanfrost);
    capabilities(); assert(!caps_.framebufferCopySupported && caps_.framebufferBlitSupported);
    gl_extensions.GLES3=false;capabilities();assert(caps_.framebufferCopySupported);
    gl_extensions.GLES3=true;gl_extensions.isMesaPanfrost=false;
    capabilities();assert(caps_.framebufferCopySupported);
    assert(select(GLBufferStrategy::INVALIDATE_UNMAP, GLRRunType::SYNC)==GLBufferStrategy::FRAME_UNMAP);
    assert(select(GLBufferStrategy::INVALIDATE_UNMAP, GLRRunType::SUBMIT)==GLBufferStrategy::INVALIDATE_UNMAP);
    assert(select(GLBufferStrategy::SUBDATA, GLRRunType::SYNC)==GLBufferStrategy::SUBDATA);
    OpenGLContext ctx; OpenGLBuffer buf;
    uint8_t data[288]; memset(data,0x4d,sizeof(data));
    gl_extensions.isMesaPanfrost=true;
    ctx.UpdateBuffer(&buf,data,0,96,UPDATE_DISCARD);
    assert(ctx.renderManager_.offset==0 && ctx.renderManager_.size==288);
    for (size_t i=0;i<288;++i) assert(ctx.renderManager_.bytes[i]==(i<96?0x4d:0));
    ctx.UpdateBuffer(&buf,data,0,288,UPDATE_DISCARD);assert(ctx.renderManager_.size==288 && ctx.renderManager_.bytes[287]==0x4d);
    ctx.UpdateBuffer(&buf,data,24,96,UPDATE_DISCARD);assert(ctx.renderManager_.offset==24 && ctx.renderManager_.size==96);
    ctx.UpdateBuffer(&buf,data,0,96,UPDATE_NONE);assert(ctx.renderManager_.size==96);
    gl_extensions.isMesaPanfrost=false;
    ctx.UpdateBuffer(&buf,data,0,96,UPDATE_DISCARD);assert(ctx.renderManager_.size==96);
    std::puts("0001 ordinary Mesa gate, blit fallback, partial/full discard, SYNC preserve");
}
''')


def fence_policy(root, work, cxx):
    manager = text(root, "Common/GPU/OpenGL/GLRenderManager.cpp")
    code = between(manager, "static GLBufferStrategy PanfrostPushMapStrategy",
                   "\n// Render thread. Returns true")
    sequenced = between(manager, "bool GLRenderManager::Run(", "\nvoid GLRenderManager::FlushSync")
    assert sequenced.index("queueRunner_.RunSteps") < sequenced.index("strategy = PanfrostPushMapStrategy")
    assert sequenced.index("strategy = PanfrostPushMapStrategy") < sequenced.index("iter->MapDevice(strategy)") < sequenced.index("syncDone_ = true")
    memory = text(root, "Common/GPU/OpenGL/GLMemory.cpp")
    assert "access |= GL_MAP_UNSYNCHRONIZED_BIT;" in memory
    assert "storageFlags = access & ~(GL_MAP_INVALIDATE_BUFFER_BIT | GL_MAP_FLUSH_EXPLICIT_BIT | GL_MAP_UNSYNCHRONIZED_BIT)" in memory
    compile_run(work, cxx, "fence-policy", r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#define USING_GLES2 1
enum class GLBufferStrategy { FRAME_UNMAP, INVALIDATE_UNMAP, FRAME_UNMAP_UNSYNCHRONIZED };
using GLsync=int*; using GLenum=unsigned; using GLbitfield=unsigned; using GLuint64=uint64_t;
constexpr GLenum GL_SYNC_GPU_COMMANDS_COMPLETE=1, GL_SYNC_FLUSH_COMMANDS_BIT=2,
GL_ALREADY_SIGNALED=3, GL_CONDITION_SATISFIED=4, GL_TIMEOUT_EXPIRED=5, GL_WAIT_FAILED=6;
int object, created, waited, deleted;
bool createOk=true;
GLenum waitResult=GL_TIMEOUT_EXPIRED;
GLsync create(GLenum cond,GLbitfield flags) {assert(cond==GL_SYNC_GPU_COMMANDS_COMPLETE && flags==0);created++;return createOk?&object:nullptr;}
GLenum wait(GLsync f,GLbitfield flags,GLuint64 timeout){assert(f==&object && flags==GL_SYNC_FLUSH_COMMANDS_BIT && timeout==0);waited++;return waitResult;}
void drop(GLsync f){assert(f==&object);deleted++;}
GLsync (*glFenceSync)(GLenum, GLbitfield)=create;
GLenum (*glClientWaitSync)(GLsync, GLbitfield, GLuint64)=wait;
void (*glDeleteSync)(GLsync)=drop;
''' + code + r'''
void counts(int c,int w,int d){assert(created==c && waited==w && deleted==d);}
int main(){
    using B=GLBufferStrategy;
    glFenceSync=nullptr;assert(PanfrostPushMapStrategy(false)==B::INVALIDATE_UNMAP);counts(0,0,0);
    glFenceSync=create;glClientWaitSync=nullptr;assert(PanfrostPushMapStrategy(true)==B::FRAME_UNMAP);counts(0,0,0);
    glClientWaitSync=wait;glDeleteSync=nullptr;assert(PanfrostPushMapStrategy(false)==B::INVALIDATE_UNMAP);counts(0,0,0);
    glDeleteSync=drop;createOk=false;assert(PanfrostPushMapStrategy(false)==B::INVALIDATE_UNMAP);counts(1,0,0);
    createOk=true;waitResult=GL_TIMEOUT_EXPIRED;assert(PanfrostPushMapStrategy(false)==B::INVALIDATE_UNMAP);
    assert(PanfrostPushMapStrategy(true)==B::FRAME_UNMAP);counts(3,2,2);
    waitResult=GL_WAIT_FAILED;assert(PanfrostPushMapStrategy(false)==B::INVALIDATE_UNMAP);
    assert(PanfrostPushMapStrategy(true)==B::FRAME_UNMAP);counts(5,4,4);
    waitResult=GL_ALREADY_SIGNALED;assert(PanfrostPushMapStrategy(false)==B::FRAME_UNMAP_UNSYNCHRONIZED);
    waitResult=GL_CONDITION_SATISFIED;assert(PanfrostPushMapStrategy(true)==B::FRAME_UNMAP_UNSYNCHRONIZED);counts(7,6,6);
    std::puts("0003 fence: missing functions/null/timeout/fail/confirmed signals; all valid syncs deleted");
}
''')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ppsspp_archive", type=Path)
    p.add_argument("rocknix_archive", type=Path)
    p.add_argument("--gles-headers", type=Path, help="host GLES2/KHR include root for syntax checks")
    p.add_argument("--work-parent", type=Path)
    args = p.parse_args()
    archives = {"ppsspp": args.ppsspp_archive.resolve(), "rocknix": args.rocknix_archive.resolve()}
    for name, path in archives.items():
        if not path.is_file() or sha(path) != LOCKS[name]:
            raise SystemExit(f"wrong {name} source archive digest")
    cxx = os.environ.get("CXX", "g++")
    with tempfile.TemporaryDirectory(prefix="bird-psp-gl-", dir=args.work_parent) as d:
        work = Path(d)
        vendor, original, prepared = work / "vendor", work / "original", work / "prepared"
        vendor.mkdir(); original.mkdir()
        run("tar", "-xf", archives["ppsspp"], "-C", original, "--strip-components=1")
        run("tar", "-xf", archives["rocknix"], "-C", vendor, "--strip-components=4", "--wildcards",
            "*/projects/ROCKNIX/packages/emulators/standalone/ppsspp-sa/*")
        env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(work)}
        def apply(root, patch, *flags):
            run("git", "apply", *flags, patch, cwd=root, env=env)
        for patch in sorted((vendor / "emulators/standalone/ppsspp-sa/patches").glob("*.patch")):
            apply(original, patch, *(("--recount",) if patch.name == "002-fullscreen-drm.patch" else ()))
        shutil.copytree(original, prepared)
        bird = SYSTEM / "ppsspp.patch"
        apply(prepared, bird, "--unidiff-zero")
        for h in HEADERS:
            shutil.copy2(SYSTEM / h, prepared / h)
        checks = (index_policy, wait_policy, fence_policy)
        for (name, files), policy in zip(FILES.items(), checks):
            patch = TRIALS / name
            variant, composed = work / "variant", work / "composed"
            shutil.copytree(prepared, variant)
            apply(variant, patch, "--check")
            apply(variant, patch)
            # Actual recipe accepts a single combined birdOS patch. Verify
            # the single-trial copy yields exactly the sequential trial source.
            merged = work / "merged.patch"
            merged.write_bytes(bird.read_bytes() + b"\n" + patch.read_bytes())
            shutil.copytree(original, composed)
            apply(composed, merged, "--unidiff-zero")
            for h in HEADERS:
                shutil.copy2(SYSTEM / h, composed / h)
            compare_files = set(files)
            for line in merged.read_text().splitlines():
                if line.startswith("diff --git a/"):
                    compare_files.add(line.split(" b/", 1)[1])
                elif line.startswith("+++ b/"):
                    compare_files.add(line[6:])
            for f in compare_files:
                if sha(variant / f) != sha(composed / f):
                    raise RuntimeError(f"combined recipe differs: {name}: {f}")
            if args.gles_headers:
                include = args.gles_headers.resolve()
                for f in files:
                    run(cxx, "-std=c++17", "-DUSING_GLES2", "-I.", "-ICommon", "-Iext",
                        "-I", include, "-fsyntax-only", f, cwd=variant)
            policy(variant, work, cxx)
            print(f"{name}: independent apply + combined recipe identical"
                  + (f" + {len(files)} GLES units syntax checked" if args.gles_headers else ""), flush=True)
            shutil.rmtree(variant)
            shutil.rmtree(composed)


if __name__ == "__main__":
    main()
