#!/usr/bin/env python3
"""Adapter: transfer a finite S16_LE stream through ALSA's public PCM API."""
import argparse
import ctypes as C
import json
import os
from pathlib import Path

P = C.c_void_p
I = C.c_int
U = C.c_uint
UL = C.c_ulong
L = C.c_long
CP = C.c_char_p

# Public snd_pcm_stream_t and snd_pcm_access_t enumerations:
PLAYBACK, CAPTURE = 0, 1
RW_INTERLEAVED = 3


def bind(library, name, returns, *args):
    fn = getattr(library, "snd_" + name)
    fn.argtypes = args
    fn.restype = returns
    return fn


def transfer(direction, rate, channels, frames, path):
    try:
        lib = C.CDLL("libasound.so.2")
    except OSError as exc:
        print(f"SKIP: ALSA library unavailable: {exc}")
        return 77

    error_text = bind(lib, "strerror", CP, I)

    def check(value, operation):
        if value < 0:
            raise RuntimeError(f"{operation}: {error_text(value).decode()}")
        return value

    open_pcm = bind(lib, "pcm_open", I, C.POINTER(P), CP, I, I)
    close_pcm = bind(lib, "pcm_close", I, P)
    set_params = bind(lib, "pcm_set_params", I, P, I, I, U, U, I, U)
    format_value = bind(lib, "pcm_format_value", I, CP)
    alloc = bind(lib, "pcm_hw_params_malloc", I, C.POINTER(P))
    free = bind(lib, "pcm_hw_params_free", None, P)
    current = bind(lib, "pcm_hw_params_current", I, P, P)
    get_rate = bind(lib, "pcm_hw_params_get_rate", I, P, C.POINTER(U), C.POINTER(I))
    get_channels = bind(lib, "pcm_hw_params_get_channels", I, P, C.POINTER(U))
    get_format = bind(lib, "pcm_hw_params_get_format", I, P, C.POINTER(I))
    get_access = bind(lib, "pcm_hw_params_get_access", I, P, C.POINTER(I))
    read_frames = bind(lib, "pcm_readi", L, P, P, UL)
    write_frames = bind(lib, "pcm_writei", L, P, P, UL)
    drain = bind(lib, "pcm_drain", I, P)
    drop = bind(lib, "pcm_drop", I, P)

    stream = P()
    playback = direction == "play"
    fmt = check(format_value(b"S16_LE"), "format lookup")
    size = channels * 2
    pcm = path.read_bytes() if playback else bytearray()
    if playback and len(pcm) != frames * size:
        raise ValueError("input length does not match frame count")
    # Only the explicit disposable PCM name in the test config is opened.
    check(open_pcm(C.byref(stream), b"bird_play" if playback else b"bird_capture",
                   PLAYBACK if playback else CAPTURE, 0), "open PCM")
    try:
        check(set_params(stream, fmt, RW_INTERLEAVED, channels, rate, 0, 50000),
              "configure PCM without resampling")
        params = P()
        check(alloc(C.byref(params)), "allocate parameter query")
        try:
            check(current(stream, params), "read actual PCM parameters")
            actual_rate, actual_channels = U(), U()
            actual_format, actual_access, rounding = I(), I(), I()
            check(get_rate(params, C.byref(actual_rate), C.byref(rounding)), "rate query")
            check(get_channels(params, C.byref(actual_channels)), "channel query")
            check(get_format(params, C.byref(actual_format)), "format query")
            check(get_access(params, C.byref(actual_access)), "access query")
            if (actual_rate.value, actual_channels.value, actual_format.value,
                    actual_access.value) != (rate, channels, fmt, RW_INTERLEAVED):
                raise RuntimeError("negotiated PCM parameters differ from request")
        finally:
            free(params)
        # Vary write/read sizes; use ALSA's returned frame count, not an
        # assumption that every request is fulfilled in a single call.
        chunks = (1, 17, 257, 1024, 63, 311)
        done = calls = 0
        while done < frames:
            n = min(chunks[calls % len(chunks)], frames - done)
            data = (C.c_ubyte * (n * size))()
            if playback:
                C.memmove(data, pcm[done * size:(done + n) * size], n * size)
            count = check((write_frames if playback else read_frames)(stream, data, n),
                          "transfer PCM frames")
            if count == 0 or count > n:
                raise RuntimeError(f"unexpected transfer count {count}/{n}")
            if not playback:
                pcm.extend(bytes(data)[:count * size])
            done += count
            calls += 1
        check((drain if playback else drop)(stream), "finish PCM stream")
    finally:
        check(close_pcm(stream), "close PCM")
    if not playback:
        path.write_bytes(pcm)
    print(json.dumps({"frames": done, "rate": actual_rate.value,
                      "channels": actual_channels.value, "format": "S16_LE",
                      "calls": calls}))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("direction", choices=("play", "capture"))
    parser.add_argument("rate", type=int)
    parser.add_argument("channels", type=int, choices=(1, 2))
    parser.add_argument("frames", type=int)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    if not os.environ.get("ALSA_CONFIG_PATH"):
        parser.error("an explicit disposable ALSA configuration is required")
    if args.rate <= 0 or args.frames <= 0:
        parser.error("rate and count must be positive")
    return transfer(args.direction, args.rate, args.channels, args.frames, args.path)


if __name__ == "__main__":
    raise SystemExit(main())
