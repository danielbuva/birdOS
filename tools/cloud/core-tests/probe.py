#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Companion to core-try.py: independent A-only input and both audio callbacks.

Run one core in a fresh process; compare --no-press and press traces. A
change in a trace is not on its own a diagnosis of controller behaviour.
The original diagnostic program must provide a known, visible witness.
"""
import argparse
import ctypes as C
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import time

ENV = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
SAMPLE = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
BATCH = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
POLL = C.CFUNCTYPE(None)
INPUT = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)
# Libretro log callback is variadic. We deliberately consume only the two
# fixed arguments and never interpret a core format string or varargs.
LOG = C.CFUNCTYPE(None, C.c_int, C.c_char_p)
KEYBOARD = C.CFUNCTYPE(None, C.c_bool, C.c_uint, C.c_uint32, C.c_uint16)


class Var(C.Structure):
    _fields_ = [('key', C.c_char_p), ('value', C.c_void_p)]


class Game(C.Structure):
    _fields_ = [('path', C.c_char_p), ('data', C.c_void_p), ('size', C.c_size_t), ('meta', C.c_char_p)]


class Info(C.Structure):
    _fields_ = [('name', C.c_char_p), ('ver', C.c_char_p), ('ext', C.c_char_p),
                ('fullpath', C.c_bool), ('block', C.c_bool)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('core', type=Path)
    p.add_argument('content', type=Path)
    p.add_argument('--frames', type=int, default=600)
    p.add_argument('--press-frame', type=int, default=240)
    p.add_argument('--hold-frames', type=int, default=8)
    p.add_argument('--start-frame', action='append', type=int, default=[],
                   help='common Start pulses during boot, identical for both runs')
    p.add_argument('--no-press', action='store_true')
    p.add_argument('--f9-frame', type=int, help='common SAM F9 boot key (mapped host KP9) for explicit config route only')
    p.add_argument('--button', choices=('a', 'right'), default='a',
                   help='A by default; right only for an explicitly documented unsupported A route')
    p.add_argument('--var', action='append', default=[], metavar='KEY=VALUE')
    p.add_argument('--sys', type=Path, help='explicit user-supplied firmware directory (default empty)')
    p.add_argument('--frame-delay', type=float, default=0,
                   help='optional host pacing for a threaded core, not device timing')
    p.add_argument('--trace', type=Path)
    p.add_argument('--last-frame', type=Path, help='write last software frame as PPM')
    p.add_argument('--report-before-unload', action='store_true',
                   help='flush evidence before a core that exits during teardown; not a teardown pass')
    ns = p.parse_args()
    if not 0 <= ns.press_frame < ns.frames <= 100000 or not 1 <= ns.hold_frames <= 300:
        p.error('invalid frame count or input window')
    if not 0 <= ns.frame_delay <= 0.1:
        p.error('frame delay must be between 0 and 0.1 seconds')
    if any(not 0 <= n <= ns.press_frame - 4 for n in ns.start_frame):
        p.error('common Start pulses must precede independent A-only test')
    if ns.f9_frame is not None and not 0 <= ns.f9_frame <= ns.press_frame - 9:
        p.error('F9 boot key must precede independent input phase')
    choices = dict(x.split('=', 1) for x in ns.var)
    frame = -1
    fmt = 0
    picture = None
    last_pixels = None
    trace = []
    errors = []
    requested = {}
    accepted = set()
    keys = set()
    audio = {'pre': [0, 0, 0], 'post': [0, 0, 0]}  # frames, nonzero stereo frames, peak
    callback_counts = {'sample': 0, 'batch': 0}
    button_reads = 0
    button_id = 8 if ns.button == 'a' else 7
    keyboard = None
    boot_key_events = 0

    with tempfile.TemporaryDirectory(prefix='bird-core-') as d:
        root = Path(d)
        system = ns.sys.resolve(strict=True) if ns.sys else root / 'system'
        if not ns.sys:
            system.mkdir()
        saves = root / 'save'
        saves.mkdir()
        keep = {9: C.create_string_buffer(str(system).encode()),
                30: C.create_string_buffer(str(ns.content.resolve().parent).encode()),
                31: C.create_string_buffer(str(saves).encode())}
        values = {}
        log_callback = LOG(lambda level, fmt: None)

        def env(cmd, data):
            nonlocal fmt, keyboard
            cmd &= 0xffff
            try:
                if cmd in keep:
                    C.cast(data, C.POINTER(C.c_void_p))[0] = C.addressof(keep[cmd])
                    return True
                if cmd == 27:
                    C.cast(data, C.POINTER(C.c_void_p))[0] = C.cast(log_callback, C.c_void_p).value
                    return True
                if cmd == 10:
                    fmt = C.cast(data, C.POINTER(C.c_int))[0]
                    return fmt in (0, 1, 2)
                if cmd == 12:
                    pointer = C.cast(data, C.POINTER(C.c_void_p))[0]
                    keyboard = KEYBOARD(pointer) if pointer else None
                    return True
                if cmd == 16:  # legacy variables; advertise option version zero
                    items = C.cast(data, C.POINTER(Var))
                    i = 0
                    while items[i].key:
                        key = items[i].key.decode()
                        description = C.string_at(items[i].value).decode(errors='replace')
                        allowed = description.split('; ', 1)[-1].split('|')
                        value = choices.get(key, allowed[0])
                        if key in choices:
                            requested[key] = allowed
                            if value not in allowed:
                                errors.append('unsupported value for ' + key + ': ' + value)
                                value = allowed[0]
                            else:
                                accepted.add(key)
                        values[key] = C.create_string_buffer(value.encode())
                        i += 1
                    return True
                if cmd == 15:
                    var = C.cast(data, C.POINTER(Var))
                    key = var[0].key.decode()
                    keys.add(key)
                    if key not in values:
                        return False
                    var[0].value = C.addressof(values[key])
                    return True
                if cmd in (3, 17):
                    C.cast(data, C.POINTER(C.c_bool))[0] = cmd == 3
                    return True
                if cmd in (39, 47, 52, 59):
                    C.cast(data, C.POINTER(C.c_uint))[0] = 3 if cmd == 47 else 0
                    return True
                if cmd == 51:  # input bitmasks
                    return True
                if cmd in (11, 18, 35, 37):
                    return True
                return False
            except Exception as e:
                errors.append(f'environment {cmd}: {e}')
                return False

        def video(data, width, height, pitch):
            nonlocal picture, last_pixels
            if not data or data == C.c_void_p(-1).value:
                return
            step = 4 if fmt == 1 else 2
            if not (0 < width <= 4096 and 0 < height <= 4096 and width * step <= pitch <= 65536
                    and pitch * height <= 64 * 1024 * 1024):
                errors.append('unsupported video dimensions')
                return
            h = hashlib.sha256(struct.pack('<III', width, height, fmt))
            # Exclude stride padding; it need not be initialized by the core.
            rows = [] if ns.last_frame else None
            for y in range(height):
                row = C.string_at(data + y * pitch, width * step)
                h.update(row)
                if rows is not None:
                    rows.append(row)
            if rows is not None:
                last_pixels = (width, height, fmt, b''.join(rows))
            picture = h.hexdigest()

        def accumulate(samples):
            phase = audio['post' if frame >= ns.press_frame else 'pre']
            for left, right in samples:
                phase[0] += 1
                phase[1] += bool(left or right)
                phase[2] = max(phase[2], abs(left), abs(right))

        def sample(left, right):
            callback_counts['sample'] += 1
            accumulate(((left, right),))

        def batch(data, count):
            callback_counts['batch'] += 1
            if count and data and count <= 1048576:
                accumulate(struct.iter_unpack('=hh', C.string_at(data, count * 4)))
            return count

        def inp(port, device, index, ident):
            nonlocal button_reads
            if port != 0 or (device & 255) != 1:
                return 0
            active = not ns.no_press and ns.press_frame <= frame < ns.press_frame + ns.hold_frames
            start = any(n <= frame < n + 4 for n in ns.start_frame)
            if active and ident in (button_id, 256):
                button_reads += 1
            if ident == 256:
                return ((1 << button_id) if active else 0) | (8 if start else 0)
            return int((ident == button_id and active) or (ident == 3 and start))

        core = C.CDLL(str(ns.core.resolve(strict=True)))
        cbs = [ENV(env), VIDEO(video), SAMPLE(sample), BATCH(batch), POLL(lambda: None), INPUT(inp)]
        for name, cb in zip(('environment', 'video_refresh', 'audio_sample', 'audio_sample_batch',
                             'input_poll', 'input_state'), cbs):
            getattr(core, 'retro_set_' + name)(cb)
        info = Info()
        core.retro_get_system_info(C.byref(info))
        core.retro_init()
        core.retro_set_controller_port_device(0, 1)
        name = info.name.decode(errors='replace') if info.name else 'unknown'
        core.retro_load_game.restype = C.c_bool
        path = ns.content.resolve(strict=True)
        raw = None
        game = Game(str(path).encode(), None, 0, None)
        if not info.fullpath:
            raw = C.create_string_buffer(path.read_bytes())
            game.data = C.cast(raw, C.c_void_p)
            game.size = path.stat().st_size
        loaded = core.retro_load_game(C.byref(game))
        if loaded:
            for frame in range(ns.frames):
                if ns.f9_frame is not None and frame in (ns.f9_frame, ns.f9_frame + 8):
                    if keyboard is None:
                        errors.append('core did not register keyboard callback before F9')
                    else:
                        keyboard(frame == ns.f9_frame, 265, 0, 0)  # RETROK_KP9 maps to SAM F9
                        boot_key_events += 1
                core.retro_run()
                trace.append(picture)
                if ns.frame_delay:
                    time.sleep(ns.frame_delay)
        summary = {'core': name, 'loaded': bool(loaded),
                   'frames': len(trace), 'press_frame': ns.press_frame, 'press': not ns.no_press,
                   'button': ns.button, 'button_reads': button_reads, 'boot_key_events': boot_key_events,
                   'a_reads': button_reads if ns.button == 'a' else 0, 'callbacks': callback_counts,
                   'audio': {k: dict(zip(('frames', 'nonzero', 'peak'), v)) for k, v in audio.items()},
                   'before': trace[ns.press_frame-1] if loaded and ns.press_frame else None,
                   'last': trace[-1] if trace else None, 'distinct_pictures': len(set(trace) - {None}),
                   'accepted_options': sorted(accepted), 'read_options': sorted(keys & set(choices)),
                   'unmatched_options': sorted(set(choices) - accepted), 'errors': errors}
        if ns.trace:
            ns.trace.write_text(json.dumps(trace) + '\n')
        if ns.last_frame and last_pixels:
            width, height, pixel_fmt, buf = last_pixels
            rgb = bytearray()
            if pixel_fmt == 1:
                for (pixel,) in struct.iter_unpack('=I', buf):
                    rgb.extend(((pixel >> 16) & 255, (pixel >> 8) & 255, pixel & 255))
            else:
                for (pixel,) in struct.iter_unpack('=H', buf):
                    if pixel_fmt == 2:
                        rgb.extend(((pixel >> 11) * 255 // 31, ((pixel >> 5) & 63) * 255 // 63, (pixel & 31) * 255 // 31))
                    else:
                        rgb.extend((((pixel >> 10) & 31) * 255 // 31, ((pixel >> 5) & 31) * 255 // 31, (pixel & 31) * 255 // 31))
            ns.last_frame.write_bytes(f'P6\n{width} {height}\n255\n'.encode() + rgb)
        if ns.report_before_unload:
            summary['teardown'] = 'not verified (report before unload)'
            print(json.dumps(summary, sort_keys=True), flush=True)
        if loaded:
            core.retro_unload_game()
        core.retro_deinit()
        if not ns.report_before_unload:
            summary['teardown'] = 'returned'
            print(json.dumps(summary, sort_keys=True), flush=True)
        return 0 if loaded and not errors and not summary['unmatched_options'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
