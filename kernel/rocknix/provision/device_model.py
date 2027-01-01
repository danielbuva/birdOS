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


def display_tools(device):
    """Give the installer and the photo picker the geometry of the menu they ship with."""
    if not device:
        return {}
    import ast
    import runpy
    screen = runpy.run_path(str(ROOT/"tools/device/screen.py"))
    facts = screen["device"](device)
    width, height = (int(facts[f"framebuffer.{key}"][1]) for key in ("width", "height"))
    theme, _ = screen["theme"](width, height)
    regions = tuple(screen["launcher_theme"].visible_regions(theme))
    footer, = (item["rect"] for item in theme["restore"] if item["role"] == "footer")
    x, y, w, _ = footer
    # Shade from the help line through the bottom edge, including the margin.
    values = {"SCREEN": (width, height), "REGIONS": regions, "FOOTER": (x, y, w, height-y)}
    folder = Path(__file__).resolve().parent
    text = (folder/"themes.py").read_text()
    # REGIONS spans several lines. Only replace literal, top-level assignments.
    rows = text.splitlines(keepends=True)
    seen = set()
    for node in reversed(ast.parse(text).body):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in values:
                if name in seen or not isinstance(ast.literal_eval(node.value), tuple):
                    raise ValueError(f"unexpected {name} in themes.py")
                seen.add(name)
                rows[node.lineno-1:node.end_lineno] = [f"{name} = {values[name]!r}\n"]
    if seen != values.keys():
        raise ValueError(f"missing menu geometry in themes.py: {sorted(values.keys() - seen)}")
    handheld = (folder/"handheld.py").read_text()
    original = "WIDTH, HEIGHT, SCALE = 720, 480, 3"
    if handheld.count(original) != 1:
        raise ValueError("unexpected update screen in handheld.py")
    return {"themes.py": "".join(rows),
            "handheld.py": handheld.replace(original, f"WIDTH, HEIGHT, SCALE = {width}, {height}, 3")}


def adopt(offline, device):
    """What a computer checks and signs that handheld's build with."""
    if device:
        offline.CONTRACT["model"] = model(device)
