"""Compare public graphics backend output against a precomputed 8x8 raster."""
from hashlib import sha256
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
# Coordinates are the row order of each backend's documented image readback,
# not physical screen coordinates. The expected raster is independent of the
# backend draw commands and of the actual result from either implementation.
ROWS = (
    "....PPPP",
    ".RR.PPPP",
    ".RR.PPPP",
    "....PPPP",
    "GGGGRGLL",
    "GGGGRGLL",
    "GGGGBWLL",
    "GGGGBWLL",
)
# Second-pass nearest samples rotate the original render target by 180
# degrees. Its lower-left pixel is then replaced by a half-red sample.
SECOND_PASS_ROWS = (
    "HLWBGGGG",
    "LLWBGGGG",
    "LLGRGGGG",
    "LLGRGGGG",
    "PPPP....",
    "PPPP.RR.",
    "PPPP.RR.",
    "PPPP....",
)
PALETTE = {
    ".": (0, 0, 0, 255),
    "R": (255, 0, 0, 255),
    "G": (0, 255, 0, 255),
    "B": (0, 0, 255, 255),
    "W": (255, 255, 255, 255),
    # RGB red-over-blue: 255/2, 0, 255/2. Source-over alpha stays RGBa8 255.
    # Centre sample of four texels: each RGB component has two 255 values.
    "P": (127.5, 0, 127.5, 255),
    "L": (127.5, 127.5, 127.5, 255),
    "H": (127.5, 0, 0, 255),
}


def check_raster(raw, rows=ROWS):
    if len(raw) != 8 * 8 * 4:
        raise RuntimeError(f"Expected 256 bytes, received {len(raw)}")
    for y, row in enumerate(rows):
        for x, symbol in enumerate(row):
            i = 4 * (y * 8 + x)
            actual = tuple(raw[i:i+4])
            target = PALETTE[symbol]
            # Midpoint values admit either neighbouring integer; endpoint
            # values, zero and alpha must match exactly.
            if any(abs(have - want) > .5 for have, want in zip(actual, target)):
                raise RuntimeError(f"pixel {x},{y}: expected {target}, got {actual}")


def compile_vulkan(tmp, env):
    cc = shlex.split(env.get("CC", "cc"))
    glslang = env.get("GLSLANG_VALIDATOR", "glslangValidator")
    includes = env.get("BIRD_GRAPHICS_VULKAN_INCLUDE")
    if not cc or not shutil.which(cc[0]) or not shutil.which(glslang):
        print("SKIP: C compiler or glslangValidator not available")
        return None
    flags = ["-I", includes] if includes else []
    probe = subprocess.run([*cc, *flags, "-E", "-x", "c", "-"], text=True,
                           input="#include <vulkan/vulkan.h>\n",
                           capture_output=True, timeout=20, env=env)
    if probe.returncode:
        if includes:
            raise RuntimeError(f"Supplied Vulkan headers unusable: {probe.stderr}")
        print("SKIP: Vulkan SDK headers unavailable")
        return None
    # The runtime loader can be installed without a development symlink.
    # Check library availability separately from compilation of the scene.
    loader = tmp / "loader"
    probe = subprocess.run([*cc, "-x", "c", "-", "-l:libvulkan.so.1", "-o", str(loader)],
                           text=True, input="int main(void){return 0;}\n",
                           capture_output=True, timeout=20, env=env)
    if probe.returncode:
        print("SKIP: Vulkan loader link unavailable")
        return None
    binary = tmp / "vulkan-scene"
    subprocess.run([*cc, "-std=c11", "-Wall", "-Wextra", "-Werror", *flags,
                    str(HERE / "vulkan.c"), "-l:libvulkan.so.1", "-o", str(binary)],
                   check=True, timeout=60, env=env)
    vert, frag = tmp / "vert.spv", tmp / "frag.spv"
    for filename, output in (("scene.vert", vert), ("scene.frag", frag)):
        subprocess.run([glslang, "-V", str(HERE / filename), "-o", str(output)],
                       check=True, timeout=60, env=env)
    return [str(binary), str(vert), str(frag)]


def run(backend):
    if not __debug__:
        raise RuntimeError("Do not disable assertions in this conformance test")
    env = os.environ.copy()
    env.setdefault("MESA_SHADER_CACHE_DISABLE", "true")
    with tempfile.TemporaryDirectory(prefix="bird-graphics-") as t:
        tmp = Path(t)
        if backend in ("gles", "gles-second-pass"):
            cmd = [sys.executable, "-B", str(HERE / "gles.py")]
        elif backend in ("vulkan", "vulkan-second-pass"):
            cmd = compile_vulkan(tmp, env)
            if cmd is None:
                return 77
        else:
            raise ValueError(backend)
        digests = []
        for i in range(2):
            output = tmp / f"cold-{i}.rgba"
            args = ["--second-pass"] if backend.endswith("-second-pass") else []
            got = subprocess.run([*cmd, str(output), *args], timeout=90, env=env)
            if got.returncode == 77 and i == 0:
                return 77
            got.check_returncode()
            raw = output.read_bytes()
            check_raster(raw, SECOND_PASS_ROWS if backend.endswith("-second-pass") else ROWS)
            digests.append(sha256(raw).hexdigest())
        # The independently calculated per-pixel result is the oracle, not
        # matching two potentially wrong backends. Both cold starts passed it.
        print(f"{backend}: 128 independently checked RGBA8 pixels (2 x 64); "
              f"sha256 {', '.join(digests)}")
    return 0
