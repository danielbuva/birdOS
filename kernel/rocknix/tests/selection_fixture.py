"""Disposable split releases with real route binding and synthetic OS inputs."""
import importlib
import json
from pathlib import Path
import shutil
import tempfile

fixture = importlib.import_module("test-offline")
import offline as u
import payload


def split_fixture(bundle, options, *, providers=None, release="v6.23-cloud", system=None,
                  inputs=u.REQUIRED_INPUTS, native_routes=False):
    """Return this fixture's three test-only pins. The caller signs it separately."""
    bundle.mkdir()
    boot, runtime = bundle/"boot", bundle/"runtime"
    fixture.fixture(boot, runtime, release, options, system=system, inputs=inputs)
    runner = boot/"bird/run-content.sh"
    shutil.copyfile(Path(__file__).resolve().parents[1]/"stock-root/run-content.sh", runner)
    manifest = boot/"deploy-manifest.tsv"
    rows = [line.split("\t") for line in manifest.read_text().splitlines()]
    with tempfile.TemporaryDirectory(dir=bundle) as tmp:
        generated = Path(tmp)
        for name in ("components.json", "packs"):
            if (runtime/name).exists():
                (runtime/name).rename(generated/name)
        if providers is None:
            providers = generated
        elif (json.loads(u.regular(providers/"components.json").read_bytes()) !=
              json.loads((generated/"components.json").read_bytes())):
            raise ValueError("fixture and provider selection differ")
        payload.bind_routes(boot, providers, release, native_rows=rows if native_routes else None)
        shutil.copytree(providers, runtime, dirs_exist_ok=True)

    for entry in rows:
        if entry[:2] in (["file", "bird/run-content.sh"], ["file", "bird/core-routes.tsv"]):
            size, digest = u.record(boot/entry[1])
            entry[3:] = [str(size), digest]
    manifest.write_text("".join("\t".join(r)+"\n" for r in rows))
    (boot/".complete").write_text(u.record(manifest)[1])
    return tuple(u.record(p)[1] for p in (boot/"KERNEL", boot/"dtb.img", runtime/u.SYSTEM))


def require_readback():
    import unittest
    missing = [name for name in ("clang", "ld.lld", "nm", "mksquashfs", "unsquashfs")
               if shutil.which(name) is None]
    if missing:
        reason = "native readback needs " + ", ".join(missing)
        print("skip - " + reason)
        raise unittest.SkipTest(reason)


def shared_object(path, triple="aarch64-linux-gnu"):
    """A harmless stub for ELF checks. No provider, content or executable catalog."""
    import subprocess
    symbols = "api_version init deinit get_system_info load_game run serialize unserialize"
    code = 'const char note[] = "--bird-session fixture-000";\n'
    code += "".join(f"int retro_{s}(void) {{ return 0; }}\n" for s in symbols.split())
    subprocess.run(["clang", "--target=" + triple, "-fuse-ld=lld", "-fPIC", "-shared",
                    "-nostdlib", "-x", "c", "-", "-o", path], input=code, text=True, check=True)


def native_inputs(tree):
    """Capture independent test origins once, before projection and mutations."""
    import split
    paths = {f"cores/{pack}/{p}": p for p, pack in split.providers().items() if pack.startswith("core-")}
    for name in ("retroarch", "mpv", "bird-kiosk"):
        paths["apps/root/usr/bin/" + name] = "usr/bin/" + name
    media = "usr/lib/libretroarch-media.so"
    paths["apps/root/" + media] = media
    native = ["usr/bin/" + name for name in (
        "ppsspp", "OpenBOR", "oga_controls", "control-gen", "gptokeyb", "list-guid",
        "start_ppsspp.sh", "start_OpenBOR.sh")] + ["usr/lib/inputfilter.so"]
    native.extend(p.relative_to(tree).as_posix() for p in (tree / "usr/config/ppsspp/assets/lang").glob("*.ini"))
    paths.update({"native-apps/root/" + name: name for name in native})
    paths["reader/root/usr/lib/koreader/luajit"] = "usr/lib/koreader/luajit"
    (tree.parent / "inputs.sha256").write_text("".join(
        f"{u.record(tree / name)[1]}  {origin}\n" for origin, name in sorted(paths.items())))


def native_stage(root, plan, *, source=None, compile_po=None):
    import languages
    import split
    shared_object(root / "stub.so")
    elf = (root / "stub.so").read_bytes()
    tree = root / "stage"
    for i, name in enumerate(sorted(split.providers())):
        if name.endswith(".info"):
            data = name.encode()
        else:
            data = elf.replace(b"fixture-000", f"fixture-{i:03}".encode())
        fixture.put(tree, name, data)
        (tree / name).chmod(0o755)
    for name in (["bin/" + app for app in (
            "retroarch", "ppsspp", "OpenBOR", "control-gen", "list-guid", "gptokeyb",
            "bird-kiosk", "bird-scope", "bird-gain", "bird-standby", "oga_controls")] +
            ["lib/libretroarch-media.so", "lib/inputfilter.so", "lib/koreader/luajit", "lib/ld-linux-aarch64.so.1", "lib/libc.so.6"]):
        fixture.put(tree / "usr", name, elf)
        (tree / "usr" / name).chmod(0o755)
    fixture.put(tree, "usr/bin/start_OpenBOR.sh", b"exit 1\n")
    fixture.put(tree, "usr/bin/start_ppsspp.sh", b'SOURCE_DIR="/usr/config/ppsspp"\n')
    for name in ("start_ppsspp.sh", "start_OpenBOR.sh"):
        (tree / "usr/bin" / name).chmod(0o755)
    defaults = tree / "usr/share/ppsspp-defaults/assets/lang"
    defaults.parent.mkdir(parents=True)
    defaults.symlink_to("/usr/config/ppsspp/assets/lang")
    ko = tree / "usr/lib/koreader"
    if source is not None:
        shutil.copytree(source, tree / "usr", dirs_exist_ok=True)
    else:
        reader, psp = languages.selection(",".join(languages.CATALOGS))
        for tag in psp:
            fixture.put(tree, "usr/config/ppsspp/assets/lang/" + tag + ".ini", tag.encode())
        visible = reader - languages.HIDDEN_READER | {"vi_VN"}
        fixture.put(ko, "frontend/ui/language.lua",
                    "".join(f'    self:genLanguageSubItem("{tag}"),\n' for tag in sorted(visible)).encode())
        fixture.put(ko, "reader.lua", b"    _.changeLang(lang_locale)\n")
        fixture.put(ko, "frontend/gettext.lua", b'    GetText.current_lang = "C"\n'
                    b'    local file = GetText.dirname .. "/" .. new_lang .. "/" .. GetText.textdomain .. ".po"\n')
        for tag in reader - {"C"} | languages.LEGACY_READER:
            fixture.put(ko, f"l10n/{tag}/koreader.po", tag.encode())
    native_inputs(tree)
    fixture.put(tree, "usr/bin/start_ppsspp.sh", b'SOURCE_DIR="/usr/share/ppsspp-defaults"\n')
    languages.compose(tree / "usr", plan["languages"])
    catalogs = sorted((ko / "l10n").glob("*/koreader.po"))
    if compile_po:
        compile_po(ko, catalogs)
    languages.compiled_reader(ko)
    for po in catalogs:
        if not compile_po:
            po.with_suffix(".lj").write_bytes(b"\x1bLJ\x02" + po.read_bytes())  # synthetic header only
        po.unlink()
    vi = ko / "l10n/vi/koreader.lj"
    if vi.exists():
        fixture.put(ko, "l10n/vi_VN/koreader.lj", vi.read_bytes())
    return tree


def native_image(tree, folder, plan):
    import subprocess
    folder.mkdir(exist_ok=True)
    shutil.copyfile(tree.parent / "inputs.sha256", folder / "provider-inputs.sha256")
    rows = [f"{u.record(path)[1]}  ./{path.relative_to(tree)}\n" for path in sorted(tree.rglob("*"))
            if not path.is_symlink() and path.is_file()]
    (folder / "manifest.sha256").write_text("".join(rows))
    (folder / "languages").write_text(plan["languages"] + "\n")
    subprocess.run(["mksquashfs", tree, folder / "SYSTEM", "-all-root", "-noappend", "-no-progress",
                    "-quiet", "-comp", "lz4", "-processors", "1"], check=True)


def reader_command(machine, prefix, sysroot, binary):
    """Use only the requested glibc runtime, even if the host has ARM libraries."""
    import runpy
    import subprocess
    lib = (sysroot / "lib").resolve(strict=True)
    if not lib.is_relative_to(sysroot) or any(c in str(lib) for c in ":;$"):
        raise ValueError("expected an isolated guest library directory")
    loader = lib / "ld-linux-aarch64.so.1"
    names = {"/lib/" + loader.name, "libm.so.6", "libc.so.6"}
    if (lib / "libgcc_s.so.1").exists():
        names.add("libgcc_s.so.1")
    layout = Path(__file__).resolve().parents[3] / "tools/a53/layout.py"
    load_pages = runpy.run_path(str(layout))["load_pages"]
    for path in [binary, *(lib / Path(name).name for name in names)]:
        pages = load_pages(u.regular(path).read_bytes())
        if pages["bits"] != 64 or not pages["executable_pages"]:
            raise ValueError("expected AArch64 reader runtime")
    # -L alone permits host fallback. Check the exact guest loader's
    # resolution before passing the freshly compiled VM a script.
    command = [*machine, "-L", prefix, loader, "--inhibit-cache", "--library-path", lib]
    listed = subprocess.check_output([*command, "--list", binary], text=True, env={"LANG": "C", "LC_ALL": "C"})
    actual = {line.strip().split(" (0x")[0] for line in listed.splitlines()} - {"linux-vdso.so.1"}
    expected = {f"{name} => {lib / Path(name).name}" for name in names}
    gcc = f"libgcc_s.so.1 => {lib}/libgcc_s.so.1"
    if actual != expected and actual != expected - {gcc}:
        raise ValueError("reader dependency resolved outside expected guest libraries")
    return [*command, binary]


def reader_runtime(guest, binary, machine, sysroot):
    """Execute only our freshly built, verified VM and measured catalogs."""
    import subprocess
    import admission
    stage = guest / "tree"
    image = guest / "console-native/SYSTEM"
    subprocess.run(["unsquashfs", "-quiet", "-no-progress", "-no-xattrs", "-strict-errors", "-processors", "1",
                    "-d", stage, image, admission.KO], check=True)
    ko = stage / admission.KO
    trusted = guest / "stage" / admission.KO
    if u.inventory(ko) != u.inventory(trusted) or u.record(ko/"luajit") != u.record(binary):
        raise ValueError("reader payload differs from the verified local build")
    # QEMU's prefix supplies the absolute immutable catalog paths used by
    # the real patched gettext implementation, not a host installation.
    check = guest / "verify.lua"
    check.write_text('''assert(jit.arch == "arm64")
package.path = "frontend/?.lua"
package.preload.logger = function() return {dbg=function()end} end
local g = require("gettext")
local function english()
    assert(g.current_lang=="C" and rawget(g,"getPlural")==nil)
    assert(not next(g.translation) and not next(g.context))
    assert(g.ngettext("card","cards",1)=="card" and g.ngettext("card","cards",2)=="cards")
end
for _, id in ipairs(arg) do
    assert(g.changeLang(id)~=false and g.current_lang==id, id)
    assert(type(rawget(g,"getPlural"))=="function")
    -- Tagalog is PSP-only in this pin. A missing ID must clear the
    -- preceding language's plural rule, including after an alias.
    assert(g.changeLang("tl")==false)
    english()
    assert(g.changeLang(id)~=false)
    g.changeLang("en_US")
    english()
end
if #arg==0 then
    for _, id in ipairs({"be", "es", "he", "vi", "vi_VN"}) do
        assert(g.changeLang(id)==false)
        english()
    end
end
print("ARM64 readback:", #arg, "catalog IDs, missing and English fallback OK")
''')
    actual = sorted(p.parent.name for p in (ko/"l10n").glob("*/koreader.lj"))
    command = reader_command(machine, stage, sysroot, ko/"luajit")
    subprocess.run([*command, check, *actual],
                   cwd=ko, env={"LANG": "C", "LC_ALL": "C"}, check=True)


def check_pinned_languages(directory, *, sysroot=None):
    """Opt-in, offline host replay. No image comes from the optional archives."""
    import hashlib
    import io
    import subprocess
    import tarfile
    import admission
    import languages
    import selection
    here = Path(__file__).resolve().parents[3] / "tools/system"
    region = None
    locked = {}
    for name in ("reader.sources", "providers.sources"):
        for line in (here / name).read_text().splitlines():
            digest, filename, _ = line.split()
            locked[filename] = digest

    def archive(name):
        path = directory / "providers" / name
        data = u.regular(path).read_bytes()
        if hashlib.sha256(data).hexdigest() != locked[name]:
            raise ValueError("incorrect pinned source: " + name)
        return tarfile.open(fileobj=io.BytesIO(data))

    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        vm = root / "vm"
        # The common app VM does not implement deterministic string.dump.
        with archive("reader-luajit.tar") as tar:
            tar.extractall(vm, filter="data")
        build, = vm.iterdir()
        make = ["make", "-j2", "BUILDMODE=static"]
        machine = []
        if sysroot is not None:
            sysroot = sysroot.resolve(strict=True)
            # QEMU user mode can fall through to absolute host paths
            # when a prefixed file is absent. Never load a host catalog.
            import os
            if os.path.lexists("/usr/lib/koreader/l10n"):
                raise ValueError("use an isolated host without installed KOReader catalogs")
            qemu = shutil.which("qemu-aarch64")
            if not qemu or not (sysroot / "lib/ld-linux-aarch64.so.1").is_file():
                raise ValueError("need qemu-aarch64 and the trusted AArch64 libc sysroot")
            machine = [str(Path(qemu).resolve()), "-cpu", "cortex-a53"]
            make.extend(["HOST_CC=gcc", "CROSS=aarch64-linux-gnu-", "TARGET_SYS=Linux", "TARGET_FLAGS=-mcpu=cortex-a53"])
        subprocess.run(make, cwd=build, stdout=subprocess.DEVNULL, check=True)
        binary = build / "src/luajit"
        for name in ("ko.tgz", "koreader-translations.tgz", "ppsspp.tgz"):
            with archive(name) as tar:
                for item in tar:
                    path = item.name.partition("/")[2]
                    if not item.isfile() or ".." in Path(path).parts or Path(path).is_absolute():
                        continue
                    if name == "ko.tgz" and path in ("reader.lua", "frontend/gettext.lua", "frontend/ui/language.lua"):
                        target = "lib/koreader/" + path
                    elif name == "koreader-translations.tgz" and path.count("/") == 1 and path.endswith("/koreader.po"):
                        target = "lib/koreader/l10n/" + path
                    elif name == "ppsspp.tgz" and path == "assets/langregion.ini":
                        region = tar.extractfile(item).read().decode("utf-8-sig").splitlines()
                        continue
                    elif name == "ppsspp.tgz" and path.startswith("assets/lang/") and path.endswith(".ini"):
                        target = "config/ppsspp/" + path
                    else:
                        continue
                    fixture.put(root / "usr", target, tar.extractfile(item).read())
        if not region or 'tg_PH = "Tagalog"' not in region:
            raise ValueError("review the pinned Tagalog resource ID")
        languages.check_repertoire(root / "usr")
        # Match reader.patch before catalog preparation (the main recipe
        # patches gettext in the independent reader build).
        gettext = root / "usr/lib/koreader/frontend/gettext.lua"
        marker = '    GetText.translation = {}\n    GetText.current_lang = "C"'
        text = gettext.read_text()
        if text.count(marker) != 1:
            raise ValueError("review pinned reader fallback")
        gettext.write_text(text.replace(marker, marker.replace("}\n", "}\n    GetText.getPlural = nil\n")))

        if machine:
            shutil.copy2(binary, root / "usr/lib/koreader/luajit")
            print(f"AArch64 VM SHA-256: {u.record(binary)[1]}", flush=True)

        def compiler(ko, catalogs):
            if catalogs:
                # The pinned pure-Lua gettext parser; no GUI or device logger.
                prefix = reader_command(machine, sysroot, sysroot, binary) if machine else [binary]
                command = [*prefix, "-e", "package.preload.logger=function() return {dbg=function()end} end",
                           here / "reader-catalogs.lua", *(p.parent.name for p in catalogs)]

                def run():
                    subprocess.run(command, cwd=ko, env={"LANG": "C", "LC_ALL": "C"}, check=True)
                    return [u.record(p.with_suffix(".lj")) for p in catalogs]
                if run() != run():
                    raise ValueError("compiled catalogs differ across fresh reader processes")
            print(f"{len(catalogs)} PO: {sum(p.stat().st_size for p in catalogs)} -> "
                  f"{sum(p.with_suffix('.lj').stat().st_size for p in catalogs)} compiled bytes")

        for tags in ("all", "be,en,es,he,tl,vi", "en"):
            with tempfile.TemporaryDirectory(dir=root) as stage:
                plan = dict(schema=selection.SCHEMA, profile="native", options=[], languages=tags)
                tree = native_stage(Path(stage), plan, source=root / "usr", compile_po=compiler)
                folder = Path(stage) / "console-native"
                native_image(tree, folder, plan)
                checked = admission.measure(folder, plan)
                psp = list((tree / admission.PSP).glob("*.ini"))
                print(f"{tags}: {len(psp)} PSP INIs; locale fingerprint {checked['locales']}", flush=True)
                if machine:
                    reader_runtime(Path(stage), binary, machine, sysroot)
