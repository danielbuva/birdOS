"""Only toolchain/runner details: launch an ordinary, freestanding 32-bit program."""
import errno
import os
import platform
import shutil
import subprocess


def tool(env, default):
    return shutil.which(os.environ.get(env, default))


def build_and_run(source, directory, target, steps, updates, timeout):
    binary = directory / "long32"
    clang = tool("BIRD_LONG32_CLANG", "clang")
    lld = tool("BIRD_LONG32_LLD", "ld.lld")
    qemu = tool("BIRD_LONG32_QEMU", "qemu-arm")
    gcc = tool("BIRD_LONG32_GCC", "gcc")
    qemu_i386 = tool("BIRD_LONG32_QEMU_I386", "qemu-i386")
    if target == "auto":
        target = "arm32" if clang and lld and qemu else "i386"
    common = ["-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
              "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
              "-fno-pie", "-nostdlib", "-static", "-Wl,-e,_start",
              "-Wl,--build-id=none", f"-DCHECKPOINTS={steps}",
              f"-DUPDATES={updates}", str(source), "-o", str(binary)]
    if target == "arm32":
        if not all((clang, lld, qemu)):
            raise FileNotFoundError("ARM32 needs clang, ld.lld and qemu-arm")
        compile_cmd = [clang, "--target=armv7-linux-gnueabi", "-march=armv7-a",
                       "-marm", "-mfloat-abi=soft", f"--ld-path={lld}", *common]
        run_cmd = [qemu, str(binary)]
    elif target == "i386":
        if not gcc:
            raise FileNotFoundError("i386 fallback needs gcc -m32 and Linux")
        if platform.machine() not in ("x86_64", "i386", "i686") and not os.getenv("BIRD_LONG32_GCC"):
            raise FileNotFoundError("i386 needs an explicit cross compiler on this host")
        compile_cmd = [gcc, "-m32", "-no-pie", *common]
        run_cmd = [str(binary)]
        if os.getenv("BIRD_LONG32_QEMU_I386"):
            if not qemu_i386:
                raise FileNotFoundError("configured qemu-i386 not available")
            run_cmd = [qemu_i386, str(binary)]
            target = "i386-qemu"
    else:
        raise ValueError(f"unknown target {target}")

    subprocess.run(compile_cmd, check=True, timeout=30)
    try:
        result = subprocess.run(run_cmd, capture_output=True, check=True, timeout=timeout)
    except OSError as exc:
        if exc.errno != errno.ENOEXEC or target != "i386":
            raise
        if not qemu_i386:
            raise FileNotFoundError("native i386 execution is unavailable; no qemu-i386") from exc
        target = "i386-qemu"
        result = subprocess.run([qemu_i386, str(binary)], capture_output=True,
                                check=True, timeout=timeout)
    return target, result.stdout, result.stderr
