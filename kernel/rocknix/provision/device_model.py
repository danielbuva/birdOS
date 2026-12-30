"""Another handheld's model in the updater's contract (devices/README.md). Host only.

A build for another handheld must never pass for an RG34XX-SP build, and the
RG34XX-SP's updater must stay the same file. So offline.py keeps the RG34XX-SP's
words, and the copy that goes into another handheld's build gets that handheld's.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OURS = "anbernic,rg34xx-sp"


def lines(device):
    """The device contract with that handheld's own lines put in."""
    text = (ROOT/"bird-device-contract.tsv").read_text()
    if not device:
        return text
    own = (ROOT/"devices"/device/"device.tsv").read_text().splitlines()
    over = {line.split("\t")[0]: line for line in own if line}
    keys = {line.split("\t")[0] for line in text.splitlines()}
    if set(over) - keys:
        raise ValueError(f"unknown keys for {device}: {sorted(set(over) - keys)}")
    return "".join(over.get(line.split("\t")[0], line) + "\n" for line in text.splitlines())


def model(device):
    if not device:
        return OURS
    row, = [line for line in lines(device).splitlines() if line.startswith("dtb.compatible\t")]
    return row.split("\t")[2]


def updater(text, device):
    """offline.py as that handheld's build carries it: the contract, and the board it
    knows itself by."""
    if not device:
        return text
    name = model(device)
    for old, new in ((f'model="{OURS}"', f'model="{name}"'), (f'return b"{OURS}" in ', f'return b"{name}" in ')):
        if text.count(old) != 1:
            raise ValueError(f"offline.py no longer says {old!r} once")
        text = text.replace(old, new)
    return text


def adopt(offline, device):
    """What a computer checks and signs that handheld's build with."""
    if device:
        offline.CONTRACT["model"] = model(device)
