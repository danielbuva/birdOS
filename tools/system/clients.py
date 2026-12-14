"""Private source-built client roots. Leave device and socket mounts to the lab."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "retroarch"))
from runtime import Bundle, FRONTEND, LIB, LOADER, MODULES


def tree(bundle, base, dest):
    if not base.is_dir():
        raise ValueError(f"missing {base}")
    for path in base.rglob("*"):
        if path.is_file():
            bundle.add(str(Path(dest) / path.relative_to(base)), path)


def build(work, name):
    target = work / "root/target"
    apps = work / "apps/root"
    b = Bundle(target)
    b.links.update({"lib": "usr/lib", "lib64": "lib", "usr/lib64": "lib"})
    b.sources.update({str(p.relative_to(apps)): p for p in (apps / "usr/lib").iterdir()})
    b.elf(LIB + LOADER)
    binary = "usr/bin/" + name
    b.sources[binary] = apps / binary
    b.elf(binary)
    # KMSRO and Panfrost are two names for the same Gallium object.
    display = LIB + "dri/sun4i-drm_dri.so"
    gpu = LIB + "dri/panfrost_dri.so"
    if not (target / display).samefile(target / gpu):
        raise ValueError("Mesa split render/display providers")
    b.elf(display)
    b.links[gpu] = Path(display).name
    for module in MODULES:
        if module not in ("libEGL_mesa.so.0", "gbm/dri_gbm.so"):
            b.elf(LIB + module)
    for item in ("alsa/alsa.conf", "pipewire/client.conf", "pipewire/client-rt.conf"):
        b.add("usr/share/" + item)
    for item in ("50-pipewire.conf", "99-pipewire-default.conf"):
        b.links["etc/alsa/conf.d/" + item] = "/" + b.add("usr/share/alsa/alsa.conf.d/" + item)
    # Mesa falls back to getpwuid_r when XDG_CACHE_HOME is unset.
    # Without it every process recompiles shaders, even with HOME set.
    b.add("etc/passwd", work / "clients/passwd")
    b.add("etc/group")
    tree(b, target / "usr/share/X11/xkb", "usr/share/X11/xkb")
    if binary == FRONTEND:
        core = "gambatte_libretro"
        folder = work / "cores/core-gambatte/usr/lib/libretro"
        lib = b.add("tmp/cores/" + core + ".so", folder / (core + ".so"))
        b.elf(lib)
        b.add("tmp/cores/" + core + ".info", folder / (core + ".info"))
        cfg = "H700 Gamepad.cfg"
        b.add("tmp/joypads/" + cfg, apps / "usr/share/libretro/autoconfig" / cfg)
        tree(b, apps / "usr/share/retroarch-assets/rgui", "tmp/assets/rgui")
    else:
        b.sources["usr/bin/bird-kiosk"] = apps / "usr/bin/bird-kiosk"
        b.elf("usr/bin/bird-kiosk")
        tree(b, target / "usr/share/libinput", "usr/share/libinput")
        b.add("usr/share/fonts/dejavu/DejaVuSans.ttf")
        b.add("etc/fonts/fonts.conf")
    b.write(work / "clients" / name)


if __name__ == "__main__":
    work = Path("/work")
    (work / "clients").mkdir()
    (work / "clients/passwd").write_text("root:x:0:0:root:/storage:/bin/bash\n")
    for provider in ("mpv", "retroarch"):
        build(work, provider)
