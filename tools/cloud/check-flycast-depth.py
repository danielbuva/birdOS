#!/usr/bin/env python3
"""Compare the exact locked GLES3 modifier shaders with a depth-only trial.

Reproduces a reason to HOLD the change, not a target performance benchmark.
Requires a host software EGL/GLES3 implementation and C compiler.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SHA = "8aa94bdd669bab05a10ff03c8a977eccd41a30063271da3f81a7a50b1a72f4ca"
MEMBER = "flycast-603814c9f73b773c455d9a497f389d2f93a257fd/core/rend/gles/gles.cpp"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--cc", default="cc")
    p.add_argument("--include", action="append", type=Path, default=[])
    a = p.parse_args()
    with a.archive.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != SHA:
            raise ValueError("not the locked Flycast source")
    with tarfile.open(a.archive, "r:gz") as t:
        text = t.extractfile(MEMBER).read().decode()
    def extract(name):
        if text.count(name + " =") != 1:
            raise ValueError(name)
        src = text.split(name + " =", 1)[1].split('R"(', 1)[1].split(')";', 1)[0]
        return src.replace("%s", "#version 300 es", 1).replace("%s", "1", 1).replace("%d", "1", 1)
    v, f = extract("VertexShaderSource"), extract("ModifierVolumeShader")
    old = ("#if TARGET_GL != GLES2\n   vpos.z = vpos.w;\n#else\n"
           "   fog_depth = vpos.z * sp_FOG_DENSITY;\n   vpos.z=depth_scale.x+depth_scale.y*vpos.w; \n#endif")
    new = ("#if TARGET_GL == GLES2\n   fog_depth = vpos.z * sp_FOG_DENSITY;\n#endif\n"
           "   vpos.z=depth_scale.x+depth_scale.y*vpos.w;")
    frag = ("#if TARGET_GL != GLES2\n   highp float w = gl_FragCoord.w * 100000.0;\n"
            "   gl_FragDepth = log2(1.0 + w) / 34.0;\n#endif\n")
    if v.count(old) != 1 or f.count(frag) != 1:
        raise ValueError("locked shader anchors changed")
    with tempfile.TemporaryDirectory(prefix="bird-flycast-depth-") as td:
        work = Path(td)
        variants = (("old_vert", v), ("old_frag", f), ("new_vert", v.replace(old, new)),
                    ("new_frag", f.replace(frag, "")))
        (work / "depth-shaders.inc").write_text("".join("const char *"+k+"="+json.dumps(s)+";\n" for k, s in variants))
        exe = work / "oracle"
        includes = [arg for path in a.include for arg in ("-I", str(path))]
        subprocess.run([a.cc, "-O2", "-I", str(work), *includes,
                        str(ROOT / "tools/cloud/flycast-depth-check.c"),
                        "-l:libEGL.so.1", "-l:libGLESv2.so.2", "-o", str(exe)], check=True)
        env = dict(os.environ, EGL_PLATFORM="surfaceless", LIBGL_ALWAYS_SOFTWARE="1",
                   LP_NUM_THREADS="1", MESA_SHADER_CACHE_DISABLE="true")
        result = subprocess.run([str(exe)], env=env, capture_output=True, text=True, timeout=30)
        if result.returncode == 77:
            raise SystemExit("software EGL unavailable")
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        print(result.stdout, end="")
        rows = [x for x in result.stdout.splitlines() if x.startswith(("D16 ", "D24 "))]
        if len(rows) != 28:
            raise ValueError("incomplete depth cohort")
        differences = [x for x in rows if x.endswith("DIFF")]
        # The exact observed software backend is a reproducible negative
        # result. Other backends may quantize differently; report their
        # observations rather than silently treating absence as acceptance.
        if "llvmpipe (LLVM 19.1.7," in result.stdout and len(differences) != 7:
            raise ValueError("known software backend changed its comparison")
        print(f"DEPTH_REVIEW cases={len(rows)} differing={len(differences)}; not target acceptance")


if __name__ == "__main__":
    main()
