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
