#!/usr/bin/env python3
"""The kernel recipe refuses a configuration with a bug checker on."""
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
recipe = (ROOT / "tools/system/kernel.sh").read_text()
guard = recipe[recipe.index("checkers='"):recipe.index('cp .config "$out/config"')]


def passes(config):
    with tempfile.TemporaryDirectory() as work:
        Path(work, ".config").write_text(config)
        return subprocess.run(["bash", "-euc", guard], cwd=work,
                              capture_output=True).returncode == 0


release = (ROOT / "kernel/rocknix/trim/expected/tier1-none.config").read_text()
assert passes(release)
assert passes("CONFIG_DEVMEM=y\n# CONFIG_KASAN is not set\nCONFIG_HAVE_ARCH_KASAN=y\n")

# Every checker the guest's kernels turn on is one the recipe refuses.
for name in ("asan.config", "kcsan.config"):
    lines = (ROOT / "tools/cloud/debug-kernel" / name).read_text().splitlines()
    checkers = [line for line in lines if line.startswith(
        ("CONFIG_KASAN=", "CONFIG_KCSAN=", "CONFIG_PROVE_", "CONFIG_DEBUG_ATOMIC",
         "CONFIG_DEBUG_LIST", "CONFIG_DEBUG_SG", "CONFIG_DEBUG_OBJECTS=",
         "CONFIG_DMA_API"))]
    assert checkers, name
    for line in checkers:
        assert not passes(release + line + "\n"), line

# The kernel with checkers takes the recipe's configuration part. A switch that stands above it has to be handed over.
build = (ROOT / "tools/cloud/debug-kernel/build.sh").read_text()
start = recipe.index("\ncp /integration/trim/expected/tier1-none.config")
above, part = recipe[:start], recipe[start:recipe.index('cp .config "$out/config"')]
handed = set(re.search(r"s/\^\\\((.*?)\\\)=", build)[1].split("\\|")) | set(re.findall(r"^    echo (\w+)=[01]$", build, re.M))
used = {name for name in re.findall(r"^(\w+)=[01]$", above, re.M) if re.search(r"\$" + name + r"\b", part)}
assert "hdmi_modules" in used and used <= handed, used - handed
print("PASS")
