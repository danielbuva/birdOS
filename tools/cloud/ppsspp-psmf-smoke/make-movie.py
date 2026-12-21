#!/usr/bin/env python3
"""Generate original PSMF fixtures; no firmware or game assets."""
import argparse
import re
import struct
import subprocess

SECTOR = 2048
WIDTH, HEIGHT, FRAMES = 160, 96, 60
FIRST, STEP = 90000, 3003

def pack_header(scr):
    # MPEG-2 pack header with zero stuffing and a constant program mux rate.
    fields = [(1, 2), (scr >> 30, 3), (1, 1),
              ((scr >> 15) & 32767, 15), (1, 1), (scr & 32767, 15),
              (1, 1), (0, 9), (1, 1), (4800, 22), (3, 2), (31, 5), (0, 3)]
    data = size = 0
    for value, bits in fields:
        data, size = (data << bits) | value, size + bits
    return b'\0\0\1\xba' + data.to_bytes(size // 8, 'big')

def encode_pts(pts):
    return bytes((0x21 | ((pts >> 29) & 0x0e), (pts >> 22) & 255,
                  1 | ((pts >> 14) & 0xfe), (pts >> 7) & 255,
                  1 | ((pts << 1) & 0xfe)))

def make_sector(stream_id, pts, payload):
    pes = b'\x80\x80\x05' + encode_pts(pts) + payload
    sector = pack_header(pts - FIRST) + b'\0\0\1' + bytes((stream_id,)) + struct.pack('>H', len(pes)) + pes
    pad = SECTOR - len(sector) - 6
    if pad < 0:
        raise ValueError("access unit must fit in one fixture sector")
    return sector + b'\0\0\1\xbe' + struct.pack('>H', pad) + b'\xff' * pad


def make_movie(gap=False):
    video = subprocess.check_output([
        'ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i',
        f'color=red:s={WIDTH}x{HEIGHT}:r=30000/1001,'
        f'drawbox=x=0:y=0:w=40:h={HEIGHT}:color=blue:t=fill:enable=gte(n\\,{FRAMES // 2})',
        '-frames:v', str(FRAMES), '-c:v', 'libx264', '-profile:v', 'baseline',
        '-pix_fmt', 'yuv420p', '-x264-params', 'aud=1:keyint=15:min-keyint=15:scenecut=0:threads=1',
        '-an', '-f', 'h264', 'pipe:1'])
    boundaries = [m.start() for m in re.finditer(rb'\x00\x00(?:\x00)?\x01\x09', video)]
    assert len(boundaries) == FRAMES and boundaries[0] == 0
    packets = [(FIRST + i * STEP, 0xe0, video[start:end])
               for i, (start, end) in enumerate(zip(boundaries, boundaries[1:] + [len(video)]))]
    sectors = [make_sector(stream, pts, data) for pts, stream, data in sorted(packets)]
    if gap:
        # 1.5 MiB of legal padding between two access units is larger than
        # the player's whole video ring. No frame is removed or corrupted.
        pos = FRAMES // 2
        pad = pack_header(pos * STEP)
        size = SECTOR - len(pad) - 6
        sectors[pos:pos] = [pad + b'\0\0\1\xbe' + struct.pack('>H', size) + b'\xff' * size] * 768
    payload = b''.join(sectors)
    header = bytearray(SECTOR)
    struct.pack_into('>4s4sII', header, 0, b'PSMF', b'0015', SECTOR, len(payload))
    struct.pack_into('>I', header, 0x50, len(payload))
    header[0x54:0x60] = FIRST.to_bytes(6, 'big') + (FIRST + FRAMES * STEP).to_bytes(6, 'big')
    struct.pack_into('>H', header, 0x80, 1)
    header[0x82] = 0xe0
    header[0x8e:0x90] = bytes((WIDTH // 16, HEIGHT // 16))
    return header + payload

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    parser.add_argument("--gap", action="store_true", help="force a mid-movie refill with legal padding")
    args = parser.parse_args()
    with open(args.output, 'wb') as out:
        out.write(make_movie(args.gap))
