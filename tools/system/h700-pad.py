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


if __name__ == '__main__':
    print(generate(Path(sys.argv[1]).read_bytes(), Path('configuration.c').read_text()), end='')
