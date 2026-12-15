"""Resolve the pinned udev profile against the frontend's own bind names."""
import hashlib
from pathlib import Path
import re
import sys


def generate(profile, configuration):
    # Review again on any change, including fields the joypad parser ignores
    # (mouse, indices and analog mode), labels, alternative IDs or sensors.
    if hashlib.sha256(profile).hexdigest() != "bda3275919f8f2066a9525d13fc8e4745adcb178480c0a8de0b9a39c30c801b6":
        raise ValueError("review H700 profile and overlay affinity")
    bindings = {}
    for name, token in re.findall(
            r"^\s*DECLARE_(?:META_BIND\(\d+,\s*|BIND\()(\w+),\s*(\w+),",
            configuration, re.M):
        if bindings.setdefault(name, token) != token:
            raise ValueError(f"ambiguous RetroArch binding {name}")

    fields = dict(re.findall(r'^input_(\w+) = "([^"]+)"$', profile.decode(), re.M))
    lines = [
        f'#define BIRD_PAD_NAME "{fields["device"]}"',
        f'#define BIRD_PAD_DISPLAY "{fields["device_display_name"]}"',
        f'#define BIRD_PAD_DRIVER "{fields["driver"]}"',
        f'#define BIRD_PAD_VID {int(fields["vendor_id"])}',
        f'#define BIRD_PAD_PID {int(fields["product_id"])}',
        '',
        'static void bird_bind_pad(unsigned port)',
        '{',
        '   struct retro_keybind *pad;',
        '   if (port >= MAX_USERS)',
        '      return;',
        '   pad = input_autoconf_binds[port];',
    ]
    count = 0
    for field, value in fields.items():
        name, _, kind = field.rpartition('_')
        if kind not in ('btn', 'axis') or value == 'nul':
            continue  # reset_autoconfig_binds already cleared these slots
        token = bindings[name]
        if kind == 'btn':
            assignment = f'joykey = {int(value)}'
        else:
            axis = {'+': 'AXIS_POS', '-': 'AXIS_NEG'}[value[0]]
            assignment = f'joyaxis = {axis}({int(value[1:])})'
        lines += [f'   pad[{token}].{assignment};', f'   pad[{token}].valid = true;']
        count += 1
    if count != 33:
        raise ValueError(f"unexpected number of active binds: {count}")
    return '\n'.join(lines + ['}', ''])


def session_defaults(profile, vendor):
    """Compile H700 paths, button policy and platform groups from their owners."""
    if hashlib.sha256(vendor).hexdigest() != "dfad070cd8c9b3cff3064354241b6901b9aa144c429439a63a1a5f63a398e8fd":
        raise ValueError("review settings generator and session policy")
    script = vendor.decode()
    fields = dict(re.findall(r'^(input_\w+) = "([^"]+)"$', profile.decode(), re.M))
    paths = re.findall(r'^(\w+) = "(/tmp/[\w/]+)"$', script.split("function configure_hotkeys()")[0], re.M)
    # Only the H700's button branch is valid for this generated profile.
    hotkeys = {"input_enable_hotkey_btn": fields["input_enable_hotkey_btn"]}
    for key, ref in re.findall(r'^(input_\w+) = "([^"]+)"$', script, re.M):
        if key not in hotkeys:
            hotkeys[key] = fields[ref[2:-1]] if ref.startswith("$") else ref
    if len(paths) != 9 or len(hotkeys) != 11 or not all(
            re.fullmatch(r"\d+|nul", v) for v in hotkeys.values()):
        raise ValueError("unexpected path or hotkey mapping")
    lines = []
    for name, table in (("paths", paths), ("hotkeys", hotkeys.items())):
        lines.append(f"static const char *const bird_{name}[][2] = {{")
        lines.extend(f'   {{"{k}", "{v}"}},' for k, v in table)
        lines.append("};")
    for name in ("NO_ANALOG", "NO_RUNAHEAD", "NO_REWIND", "CORE_RATIOS"):
        body, = re.findall(r"^declare -a " + name + r"=\(([^)]+)\)", script, re.M)
        words = body.split()
        if not all(re.fullmatch("[a-z0-9_/-]+", word) for word in words):
            raise ValueError(f"review {name}")
        if name == "CORE_RATIOS":
            if words.index("core") != 22:
                raise ValueError("review fallback aspect ratio")
            lines.append('static const char *const bird_ratios[] = {"' + '", "'.join(words) + '"};')
        else:
            lines.append(f'static const char bird_{name.lower()}[] = "{" ".join(words)}";')
    return "\n".join(lines) + "\n"


def identity(header):
    """Read only the shared launcher's generated integer and string literals."""
    defines = dict(re.findall(r'^#define BIRD_DEVICE_INPUT_(\w+) (.*)$', header, re.M))
    fields = {k: int(defines[k].rstrip("UL"), 0) for k in
              ("BUS", "VENDOR", "PRODUCT", "VERSION", "ABS_BITMAP", "EV_BITMAP")}
    for k in ("NAME", "MODULE"):
        fields[k] = defines[k].strip('"')
    words = re.findall(r'0x[0-9a-f]+', defines["KEY_BITMAP_WORDS"])
    fields["KEYS"] = sum(int(word, 16) << (64*i) for i, word in enumerate(words))
    return fields


def check_profile(profile, board):
    expected = {"device": board["NAME"], "vendor_id": str(board["VENDOR"]),
                "product_id": str(board["PRODUCT"]), "driver": "udev"}
    actual = dict(re.findall(r'^input_(\w+) = "([^"]+)"$', profile.decode(), re.M))
    for name, value in expected.items():
        if actual.get(name) != value:
            raise ValueError(f"profile disagrees with birdOS input {name}")


def check_board(dts, board):
    """Use only canonical output of the kernel's dtc on the pinned DTB."""
    node, = re.findall(r'^\tjoypad: ([^{}]+\{.*?)^\t\};$', dts, re.M | re.S)
    if (not node.startswith(board["MODULE"] + " {") or
            f'joypad-name = "{board["NAME"]}";' not in node or
            'compatible = "adc-keys";' in dts or "autorepeat;" in node or
            "amux-en-gpios" in node or "linux,input-type" in node):
        raise ValueError("review H700 gamepad wiring")
    props = dict(re.findall(r'^\t\t([\w-]+) = <([^>]+)>;', node, re.M))
    expected = {"joypad-product": board["PRODUCT"], "joypad-vendor": board["VENDOR"],
                "joypad-revision": board["VERSION"], "poll-interval": 10, "amux-count": 4,
                "button-adc-scale": 2, "button-adc-deadzone": 128, "button-adc-flat": 32,
                "button-adc-fuzz": 32, "rumble-boost-weak": 0, "rumble-boost-strong": 0}
    for axis in ("x", "y", "rx", "ry"):
        if f"invert-abs{axis};" not in node:
            raise ValueError(f"review H700 {axis} direction")
        for sign in ("n", "p"):
            expected[f"abs_{axis}-{sign}-tuning"] = 70
    for name, value in expected.items():
        if int(props[name], 0) != value:
            raise ValueError(f"review H700 {name}")
    if [int(v, 0) for v in props["amux-channel-mapping"].split()] != [0, 2, 1, 3]:
        raise ValueError("review H700 mux order")
    codes = [int(v, 0) for v in re.findall(r'linux,code = <(\w+)>;', node)]
    if (len(codes) != 17 or len(set(codes)) != 17 or max(codes) >= 768 or
            sum(1 << code for code in codes) != board["KEYS"]):
        raise ValueError("H700 keys disagree with the launcher")


if __name__ == '__main__':
    if sys.argv[1] == "--check-board":
        check_board(sys.stdin.read(), identity(Path(sys.argv[2]).read_text()))
        sys.exit(0)
    profile = Path(sys.argv[1]).read_bytes()
    if len(sys.argv) == 4:
        check_profile(profile, identity(Path(sys.argv[3]).read_text()))
    print(generate(profile, Path('configuration.c').read_text()), end='')
    if len(sys.argv) > 2:
        Path('bird_defaults.h').write_text(session_defaults(profile, Path(sys.argv[2]).read_bytes()))
