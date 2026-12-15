"""Disposable trial fixtures only, never for a live card."""
from pathlib import Path


def seed_data(data):
    for name in ("Bird/runtime", "Bird/state", "ROMS", "MEDIA", "Saves", "States"):
        (data/name).mkdir(parents=True, exist_ok=True)
    for name, value in (
        ("Bird/layout", b"bird-layout-v1-A\n"),
        ("Bird/namespace-v1.tsv", b"revision\tbird-canonical-namespace-v1\nstate\tcommitted\n"),
        ("Bird/state/save-profile", b"bird-saves-v1\n"),
    ):
        path = data/name
        if path.is_symlink() or (path.exists() and path.read_bytes() != value):
            raise ValueError("unexpected trial fixture marker")
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(value)


def save_script():
    """Use the actual RetroArch path producer with sentinel bytes, not game data."""
    script = (Path(__file__).resolve().parents[1]/"stock-root/run-content.sh").read_text()
    start = script.index("retroarch_save_profile() {")
    return script[start:script.index("\n}", start)+2] + r"""
RAD_DATA=$1 RAD_CORE=gambatte RAD_ROM=/storage/roms/GB/Trial.gb
retroarch_save_profile paths
printf '%s' "$2" >"$RAD_SAVE/Trial.srm"
printf '%s' "$3" >"$RAD_STATE/Trial.state.auto"
"""
