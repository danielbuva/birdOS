"""Strict LZ4 frame reader for kernels, with block positions."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import struct

LZ4_MAGIC = 0x184D2204
XXH_PRIME32_1 = 0x9E3779B1
XXH_PRIME32_2 = 0x85EBCA77
XXH_PRIME32_3 = 0xC2B2AE3D
XXH_PRIME32_4 = 0x27D4EB2F
XXH_PRIME32_5 = 0x165667B1
MASK32 = 0xFFFFFFFF


class VerificationError(ValueError):
    """The candidate or one of its pinned authorities is invalid."""


@dataclass(frozen=True)
class FrameInfo:
    flags: int
    block_descriptor: int
    blocks: int
    compressed_block_bytes: int
    output: bytes
    # Exclusive input (including any block checksum) and output ends.
    block_ends: tuple[tuple[int, int], ...] = ()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rotl32(value: int, count: int) -> int:
    return ((value << count) | (value >> (32 - count))) & MASK32


def xxh32(data: bytes, seed: int = 0) -> int:
    """Small independent XXH32 implementation for LZ4 frame checksums."""

    def round32(accumulator: int, lane: int) -> int:
        accumulator = (accumulator + lane * XXH_PRIME32_2) & MASK32
        accumulator = rotl32(accumulator, 13)
        return (accumulator * XXH_PRIME32_1) & MASK32

    cursor = 0
    length = len(data)
    if length >= 16:
        lane1 = (seed + XXH_PRIME32_1 + XXH_PRIME32_2) & MASK32
        lane2 = (seed + XXH_PRIME32_2) & MASK32
        lane3 = seed & MASK32
        lane4 = (seed - XXH_PRIME32_1) & MASK32
        limit = length - 16
        while cursor <= limit:
            lane1 = round32(lane1, struct.unpack_from("<I", data, cursor)[0])
            lane2 = round32(lane2, struct.unpack_from("<I", data, cursor + 4)[0])
            lane3 = round32(lane3, struct.unpack_from("<I", data, cursor + 8)[0])
            lane4 = round32(lane4, struct.unpack_from("<I", data, cursor + 12)[0])
            cursor += 16
        result = (
            rotl32(lane1, 1)
            + rotl32(lane2, 7)
            + rotl32(lane3, 12)
            + rotl32(lane4, 18)
        ) & MASK32
    else:
        result = (seed + XXH_PRIME32_5) & MASK32

    result = (result + length) & MASK32
    while cursor + 4 <= length:
        lane = struct.unpack_from("<I", data, cursor)[0]
        result = (result + lane * XXH_PRIME32_3) & MASK32
        result = (rotl32(result, 17) * XXH_PRIME32_4) & MASK32
        cursor += 4
    while cursor < length:
        result = (result + data[cursor] * XXH_PRIME32_5) & MASK32
        result = (rotl32(result, 11) * XXH_PRIME32_1) & MASK32
        cursor += 1

    result ^= result >> 15
    result = (result * XXH_PRIME32_2) & MASK32
    result ^= result >> 13
    result = (result * XXH_PRIME32_3) & MASK32
    result ^= result >> 16
    return result & MASK32


def _extended_length(block: bytes, cursor: int, initial: int) -> tuple[int, int]:
    length = initial
    if initial != 15:
        return length, cursor
    while True:
        if cursor >= len(block):
            raise VerificationError("truncated LZ4 extended length")
        extension = block[cursor]
        cursor += 1
        length += extension
        if extension != 255:
            return length, cursor


def decode_lz4_block(block: bytes, maximum_output: int) -> bytes:
    """Decode one independent raw LZ4 block with strict bounds checks."""

    cursor = 0
    output = bytearray()
    while cursor < len(block):
        token = block[cursor]
        cursor += 1
        literal_length, cursor = _extended_length(block, cursor, token >> 4)
        literal_end = cursor + literal_length
        if literal_end > len(block):
            raise VerificationError("LZ4 literal exceeds its block")
        if len(output) + literal_length > maximum_output:
            raise VerificationError("LZ4 literal exceeds the advertised block output")
        output.extend(block[cursor:literal_end])
        cursor = literal_end
        if cursor == len(block):
            break
        if cursor + 2 > len(block):
            raise VerificationError("truncated LZ4 match offset")
        offset = struct.unpack_from("<H", block, cursor)[0]
        cursor += 2
        if offset == 0 or offset > len(output):
            raise VerificationError("invalid LZ4 match offset")
        match_length, cursor = _extended_length(block, cursor, token & 0x0F)
        match_length += 4
        if len(output) + match_length > maximum_output:
            raise VerificationError("LZ4 match exceeds the advertised block output")
        match_cursor = len(output) - offset
        remaining = match_length
        while remaining:
            available = len(output) - match_cursor
            if available <= 0:
                raise VerificationError("invalid overlapping LZ4 match")
            take = min(remaining, available)
            output.extend(output[match_cursor:match_cursor + take])
            remaining -= take
    return bytes(output)


def parse_lz4_frame(frame: bytes, *, output_limit: int | None = None,
                    record_blocks: bool = False) -> FrameInfo:
    """Parse and independently decode the U-Boot-compatible LZ4 frame."""

    if len(frame) < 11:
        raise VerificationError("LZ4 frame is too short")
    if struct.unpack_from("<I", frame, 0)[0] != LZ4_MAGIC:
        raise VerificationError("not a modern LZ4 frame")
    cursor = 4
    flags = frame[cursor]
    block_descriptor = frame[cursor + 1]
    cursor += 2
    if ((flags >> 6) & 0x03) != 1:
        raise VerificationError("unsupported LZ4 frame version")
    if not flags & 0x20:
        raise VerificationError("U-Boot requires independent LZ4 blocks")
    if flags & 0x03:
        raise VerificationError("U-Boot rejects LZ4 reserved/dictionary flags")
    if block_descriptor & 0x8F:
        raise VerificationError("invalid LZ4 block descriptor")
    block_code = (block_descriptor >> 4) & 0x07
    block_maximums = {4: 64 << 10, 5: 256 << 10, 6: 1 << 20, 7: 4 << 20}
    if block_code not in block_maximums:
        raise VerificationError("unsupported LZ4 maximum block size")
    block_maximum = block_maximums[block_code]

    descriptor = bytearray((flags, block_descriptor))
    declared_content_size = None
    if flags & 0x08:
        if cursor + 8 > len(frame):
            raise VerificationError("truncated LZ4 content size")
        declared_content_size = struct.unpack_from("<Q", frame, cursor)[0]
        descriptor.extend(frame[cursor:cursor + 8])
        cursor += 8
    header_checksum = frame[cursor]
    cursor += 1
    if ((xxh32(bytes(descriptor)) >> 8) & 0xFF) != header_checksum:
        raise VerificationError("LZ4 frame header checksum mismatch")

    output = bytearray()
    blocks = 0
    ends = []
    compressed_block_bytes = 0
    while True:
        if cursor + 4 > len(frame):
            raise VerificationError("missing LZ4 end marker")
        block_header = struct.unpack_from("<I", frame, cursor)[0]
        cursor += 4
        if block_header == 0:
            break
        raw_block = bool(block_header & 0x80000000)
        block_size = block_header & 0x7FFFFFFF
        if block_size == 0 or block_size > block_maximum:
            raise VerificationError("invalid LZ4 block size")
        block_end = cursor + block_size
        if block_end > len(frame):
            raise VerificationError("LZ4 block exceeds frame")
        block = frame[cursor:block_end]
        cursor = block_end
        compressed_block_bytes += block_size
        if raw_block:
            decoded = block
        else:
            decoded = decode_lz4_block(block, block_maximum)
        if len(decoded) > block_maximum:
            raise VerificationError("decoded LZ4 block exceeds its maximum")
        if output_limit is not None and len(output) + len(decoded) > output_limit:
            raise VerificationError("LZ4 output exceeds the staging window")
        output.extend(decoded)
        blocks += 1
        if flags & 0x10:
            if cursor + 4 > len(frame):
                raise VerificationError("truncated LZ4 block checksum")
            expected = struct.unpack_from("<I", frame, cursor)[0]
            cursor += 4
            if xxh32(block) != expected:
                raise VerificationError("LZ4 block checksum mismatch")
        if record_blocks:
            ends.append((cursor, len(output)))

    if flags & 0x04:
        if cursor + 4 > len(frame):
            raise VerificationError("truncated LZ4 content checksum")
        expected = struct.unpack_from("<I", frame, cursor)[0]
        cursor += 4
        if xxh32(bytes(output)) != expected:
            raise VerificationError("LZ4 content checksum mismatch")
    if cursor != len(frame):
        raise VerificationError("trailing data or a second LZ4 frame is not accepted")
    if declared_content_size is not None and declared_content_size != len(output):
        raise VerificationError("LZ4 declared content size mismatch")
    if blocks == 0:
        raise VerificationError("empty LZ4 frame")
    return FrameInfo(
        flags=flags,
        block_descriptor=block_descriptor,
        blocks=blocks,
        compressed_block_bytes=compressed_block_bytes,
        output=bytes(output),
        block_ends=tuple(ends),
    )
