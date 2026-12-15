"""Disposable split releases with real route binding and synthetic OS inputs."""
import importlib
import json
from pathlib import Path
import shutil
import tempfile

fixture = importlib.import_module("test-offline")
import offline as u
import payload


def split_fixture(bundle, options, *, providers=None, release="v6.23-cloud", inputs=u.REQUIRED_INPUTS):
    """Return this fixture's three test-only pins. The caller signs it separately."""
    bundle.mkdir()
    boot, runtime = bundle/"boot", bundle/"runtime"
    fixture.fixture(boot, runtime, release, options, inputs=inputs)
    runner = boot/"bird/run-content.sh"
    shutil.copyfile(Path(__file__).resolve().parents[1]/"stock-root/run-content.sh", runner)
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
        payload.bind_routes(boot, providers, release)
        shutil.copytree(providers, runtime, dirs_exist_ok=True)

    manifest = boot/"deploy-manifest.tsv"
    rows = [line.split("\t") for line in manifest.read_text().splitlines()]
    entry, = (r for r in rows if r[:2] == ["file", "bird/run-content.sh"])
    size, digest = u.record(runner)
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
            "bird-kiosk", "bird-scope", "bird-standby", "oga_controls")] +
            ["lib/inputfilter.so", "lib/koreader/luajit", "lib/ld-linux-aarch64.so.1", "lib/libc.so.6"]):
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


def check_pinned_languages(directory):
    """Opt-in, offline host replay. No image comes from the optional archives."""
    import hashlib
    import io
    import subprocess
    import tarfile
    import admission
    import languages
    import selection
    here = Path(__file__).resolve().parents[3] / "tools/system"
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
        subprocess.run(["make", "-j2", "BUILDMODE=static"], cwd=build, stdout=subprocess.DEVNULL, check=True)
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
                    elif name == "ppsspp.tgz" and path.startswith("assets/lang/") and path.endswith(".ini"):
                        target = "config/ppsspp/" + path
                    else:
                        continue
                    fixture.put(root / "usr", target, tar.extractfile(item).read())
        languages.check_repertoire(root / "usr")
        # Match reader.patch before catalog preparation (the main recipe
        # patches gettext in the independent reader build).
        gettext = root / "usr/lib/koreader/frontend/gettext.lua"
        marker = '    GetText.translation = {}\n    GetText.current_lang = "C"'
        text = gettext.read_text()
        if text.count(marker) != 1:
            raise ValueError("review pinned reader fallback")
        gettext.write_text(text.replace(marker, marker.replace("}\n", "}\n    GetText.getPlural = nil\n")))

        def compiler(ko, catalogs):
            if catalogs:
                # The pinned pure-Lua gettext parser; no GUI or device logger.
                command = [build / "src/luajit", "-e", "package.preload.logger=function() return {dbg=function()end} end",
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
                print(f"{tags}: {len(psp)} PSP INIs; locale fingerprint {checked['locales']}")
